"""Regression tests: ZIP/APK containers, MochiCrypt, block pairing, APK metadata.

Everything is built in-process (no pre-existing paths, no external fixtures):

* ZIP/APK  — game-SWF selection, ``load_swf``/``extract-swf``/``diff`` on APKs,
             ``info:`` provenance notes never marking an analysis incomplete;
* MochiCrypt — encrypt/decrypt round-trip with an *independent* RC4 in the
             test, plus the failed-decryption hard-finding path;
* block pairing — class-name-overlap pass, DoABC name pass, positional
             fallback (the old index-only pairing mis-paired HFX APK blocks);
* APK metadata — synthetic binary AndroidManifest (AXML) round-trip and the
             ``apk-info`` CLI;
* encrypted PE — actionable error message for the unrecoverable HFv0.7 exe.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import struct
import sys
import unittest
import zipfile
import zlib
from pathlib import Path

PKG_PARENT = Path(__file__).resolve().parents[1]
_TESTS_DIR = Path(__file__).resolve().parent
for _p in (str(_TESTS_DIR), str(PKG_PARENT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from swf_abc_diff.__main__ import main  # noqa: E402
from swf_abc_diff.apkmeta import (  # noqa: E402
    apk_metadata,
    format_apk_meta,
    parse_axml,
)
from swf_abc_diff.container import (  # noqa: E402
    MIN_GAME_SWF_BYTES,
    list_zip_swfs,
    select_game_swf,
    select_zip_nested_swf,
)
from swf_abc_diff.diff import diff_swfs  # noqa: E402
from swf_abc_diff.swf import SwfError, load_swf  # noqa: E402

from test_swf_abc_diff import (  # noqa: E402
    TempDirMixin,
    _build_minimal_abc,
    _build_minimal_swf,
    _u30,
)


# ---------------------------------------------------------------------------
# Fixture builders
# ---------------------------------------------------------------------------


def _tag(code: int, data: bytes) -> bytes:
    if len(data) < 0x3F:
        return struct.pack("<H", (code << 6) | len(data)) + data
    return struct.pack("<H", (code << 6) | 0x3F) + struct.pack("<I", len(data)) + data


def _doabc_payload(name: str, abc: bytes) -> bytes:
    return struct.pack("<I", 0) + name.encode("utf-8") + b"\x00" + abc


def _build_swf_file(tags, *, cws: bool = False) -> bytes:
    """FWS/CWS from (tag_code, payload) pairs; frame header + End included."""
    body = bytes([0x08, 0x00]) + struct.pack("<H", 0x0C00) + struct.pack("<H", 1)
    for code, data in tags:
        body += _tag(code, data)
    body += _tag(0, b"")
    flen = 8 + len(body)
    if cws:
        return b"CWS" + bytes([10]) + struct.pack("<I", flen) + zlib.compress(body)
    return b"FWS" + bytes([10]) + struct.pack("<I", flen) + body


def _write_swf(path: Path, blocks) -> Path:
    """Write an FWS containing one DoABC block per (name, abc) pair."""
    path.write_bytes(
        _build_swf_file([(82, _doabc_payload(name, abc)) for name, abc in blocks])
    )
    return path


def _abc_with_classes(names) -> bytes:
    """Minimal valid ABC declaring one empty class per name.

    Each class ``i`` owns two methods (``iinit=2i``, ``cinit=2i+1``) so every
    class appears in ``_extract_class_methods`` output.  One shared method
    serves as the script init.  No method bodies (abstract methods).
    """
    n = len(names)
    parts = bytearray()
    parts += struct.pack("<HH", 0, 46)
    parts += _u30(0)  # int pool
    parts += _u30(0)  # uint pool
    parts += _u30(0)  # double pool
    parts += _u30(1 + n)  # strings: slot 0 = "" + one per class
    for name in names:
        raw = name.encode("utf-8")
        parts += _u30(len(raw)) + raw
    parts += _u30(2)  # namespaces: slot 0 + one package ns (empty name)
    parts += bytes([0x05]) + _u30(0)
    parts += _u30(1)  # ns_sets: slot 0 only
    parts += _u30(1 + n)  # multinames: slot 0 + one QName per class
    for i in range(n):
        parts += bytes([0x07]) + _u30(1) + _u30(i + 1)
    parts += _u30(2 * n)  # methods: iinit/cinit per class
    for _ in range(2 * n):
        parts += _u30(0)  # param_count
        parts += _u30(0)  # return type *
        parts += _u30(0)  # name idx
        parts += bytes([0])  # flags
    parts += _u30(0)  # metadata
    parts += _u30(n)  # class count
    for i in range(n):
        parts += _u30(i + 1)  # instance name (multiname idx)
        parts += _u30(0)  # super = none
        parts += bytes([0])  # flags
        parts += _u30(0)  # interfaces
        parts += _u30(2 * i)  # iinit
        parts += _u30(0)  # traits
    for i in range(n):
        parts += _u30(2 * i + 1)  # cinit
        parts += _u30(0)  # traits
    parts += _u30(1)  # one script
    parts += _u30(0)  # script init = method 0
    parts += _u30(0)  # script traits
    parts += _u30(0)  # no method bodies
    return bytes(parts)


def _padded_game_swf(abc: bytes) -> bytes:
    """FWS large enough to pass ``MIN_GAME_SWF_BYTES`` selection (padded tag)."""
    tags = [(82, _doabc_payload("", abc))]
    base = _build_swf_file(tags)
    target = MIN_GAME_SWF_BYTES + 4096
    if len(base) < target:
        need = target - len(base)
        # long-form tag header = 6 bytes; deliberate slight overshoot
        tags.append((77, b"\x00" * (need + 6)))
    return _build_swf_file(tags)


def _apk_members(abc: bytes, extra=()):
    game = _padded_game_swf(abc)
    # The stub carries a *different* ABC so entry selection is observable.
    stub = _build_minimal_swf(_abc_with_classes(["AirStub"]), cws=False)
    members = [
        ("assets/game.swf", game),
        ("assets/tiny.swf", stub),
        ("META-INF/AIR/extensions/x/library.swf", stub),
    ]
    members.extend(extra)
    return members


def _write_apk(path: Path, members) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in members:
            zf.writestr(name, data)
    return path


def _mutate_abc(abc: bytes) -> bytes:
    """pushbyte 42 -> 43 (the fixture's sole method body)."""
    idx = abc.find(bytes([0x24, 42, 0x48]))
    assert idx >= 0, "fixture ABC missing pushbyte/returnvalue sequence"
    return abc[: idx + 1] + bytes([43]) + abc[idx + 2 :]


# ---------------------------------------------------------------------------
# MochiCrypt fixtures (independent RC4 — deliberately not the module's)
# ---------------------------------------------------------------------------


def _rc4(data: bytes, key: bytes) -> bytes:
    s = list(range(256))
    j = 0
    for i in range(256):
        j = (j + s[i] + key[i % len(key)]) & 0xFF
        s[i], s[j] = s[j], s[i]
    out = bytearray(data)
    i = j = 0
    for k in range(len(out)):
        i = (i + 1) & 0xFF
        j = (j + s[i]) & 0xFF
        s[i], s[j] = s[j], s[i]
        out[k] ^= s[(s[i] + s[j]) & 0xFF]
    return bytes(out)


def _mochicrypt_payload(inner: bytes, key: bytes) -> bytes:
    plain = zlib.compress(inner)
    n = min(len(plain), 131072)
    cipher = bytearray(plain)
    cipher[:n] = _rc4(plain[:n], key)
    return bytes(cipher) + key


def _mochicrypt_loader(inner: bytes, *, symbol: str = "mochicrypt.Payload",
                       corrupt: bool = False) -> bytes:
    key = bytes(range(32))
    if corrupt:
        payload = b"not-a-zlib-stream-xxxxxxxxxxxxxxxx" + key
    else:
        payload = _mochicrypt_payload(inner, key)
    bin_data = struct.pack("<H", 1) + b"\x00\x00\x00\x00" + payload
    sym = struct.pack("<H", 1) + struct.pack("<H", 1) + symbol.encode() + b"\x00"
    return _build_swf_file([(76, sym), (87, bin_data)])


# ---------------------------------------------------------------------------
# Synthetic binary AndroidManifest.xml (AXML)
# ---------------------------------------------------------------------------


def _axml_string_pool(strings) -> bytes:
    offsets = []
    data = bytearray()
    for s in strings:
        offsets.append(len(data))
        data += struct.pack("<H", len(s)) + s.encode("utf-16-le") + b"\x00\x00"
    header_size = 28
    strings_start = header_size + 4 * len(strings)
    chunk_size = strings_start + len(data)
    out = struct.pack("<HHI", 0x0001, header_size, chunk_size)
    out += struct.pack("<IIIII", len(strings), 0, 0, strings_start, 0)
    out += b"".join(struct.pack("<I", o) for o in offsets)
    out += bytes(data)
    return out


def _axml_start_element(name_idx: int, attrs) -> bytes:
    """attrs: [(name_idx, typed_type, typed_data)] — 20-byte attributes."""
    n = len(attrs)
    ext = struct.pack("<IIHHHHHH", 0xFFFFFFFF, name_idx, 20, 20, n, 0, 0, 0)
    body = b""
    for nm, v_type, v_data in attrs:
        body += struct.pack("<III", 0xFFFFFFFF, nm, 0xFFFFFFFF)
        body += struct.pack("<HBBI", 8, 0, v_type, v_data)
    chunk_size = 8 + 8 + 20 + 20 * n
    out = struct.pack("<HHI", 0x0102, 16, chunk_size)
    out += struct.pack("<II", 1, 0xFFFFFFFF)
    out += ext + body
    return out


def _build_manifest_axml() -> bytes:
    strings = [
        "manifest",
        "package",
        "com.example.test",
        "versionName",
        "1.2.3",
        "versionCode",
        "uses-permission",
        "name",
        "android.permission.INTERNET",
        "uses-sdk",
        "minSdkVersion",
        "targetSdkVersion",
        "activity",
        ".MainActivity",
    ]
    s = {name: i for i, name in enumerate(strings)}
    chunks = [
        _axml_string_pool(strings),
        _axml_start_element(
            s["manifest"],
            [
                (s["package"], 0x03, s["com.example.test"]),
                (s["versionName"], 0x03, s["1.2.3"]),
                (s["versionCode"], 0x10, 1091000),
            ],
        ),
        _axml_start_element(
            s["uses-permission"],
            [(s["name"], 0x03, s["android.permission.INTERNET"])],
        ),
        _axml_start_element(
            s["uses-sdk"],
            [
                (s["minSdkVersion"], 0x10, 21),
                (s["targetSdkVersion"], 0x10, 36),
            ],
        ),
        _axml_start_element(
            s["activity"], [(s["name"], 0x03, s[".MainActivity"])]
        ),
    ]
    body = b"".join(chunks)
    return struct.pack("<HHI", 0x0003, 8, 8 + len(body)) + body


# ---------------------------------------------------------------------------
# ZIP/APK container
# ---------------------------------------------------------------------------


class TestZipContainer(TempDirMixin, unittest.TestCase):
    def test_list_and_select_game_swf(self):
        apk = self.tmpdir / "sel.apk"
        _write_apk(apk, _apk_members(_build_minimal_abc()))
        entries = list_zip_swfs(apk)
        names = [e.name for e in entries]
        self.assertIn("assets/game.swf", names)
        self.assertIn("META-INF/AIR/extensions/x/library.swf", names)
        # largest first — the padded game SWF wins
        self.assertEqual(entries[0].name, "assets/game.swf")
        self.assertGreaterEqual(entries[0].size, MIN_GAME_SWF_BYTES)
        self.assertEqual(select_game_swf(entries), "assets/game.swf")
        by_name = {e.name: e for e in entries}
        self.assertFalse(
            by_name["META-INF/AIR/extensions/x/library.swf"].is_game_candidate
        )
        self.assertFalse(by_name["assets/tiny.swf"].is_game_candidate)

    def test_stub_only_container_is_rejected(self):
        apk = self.tmpdir / "stubs_only.apk"
        stub = _build_minimal_swf(_build_minimal_abc(), cws=False)
        _write_apk(
            apk,
            [("META-INF/AIR/extensions/x/library.swf", stub)],
        )
        entries = list_zip_swfs(apk)
        with self.assertRaises(SwfError) as ctx:
            select_game_swf(entries)
        self.assertIn("no plausible game SWF", str(ctx.exception))
        with self.assertRaises(SwfError):
            load_swf(apk)
        buf = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
            rc = main(["info", str(apk)])
        self.assertEqual(rc, 2)
        self.assertIn("no plausible game SWF", err.getvalue())

    def test_nested_projector_member_in_zip(self):
        """ZIP with a PE projector (no raw *.swf) still loads via nested scan."""
        game = _padded_game_swf(_build_minimal_abc())
        pe = b"MZ" + b"\x00" * 64 + game
        if len(pe) < MIN_GAME_SWF_BYTES:
            pe = pe + b"\x00" * (MIN_GAME_SWF_BYTES - len(pe))
        zpath = self.tmpdir / "nested.zip"
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("mod exe.exe", pe)
            zf.writestr("notes.txt", "asset pack only")
        self.assertEqual(list_zip_swfs(zpath), [])
        self.assertEqual(select_zip_nested_swf(zpath), "mod exe.exe")
        swf = load_swf(zpath)
        self.assertEqual(swf.signature, "FWS")
        self.assertIn("projector", swf.source_kind)
        self.assertTrue(
            any("nested projector member" in n for n in swf.notes)
        )

    def test_zip_without_swf_or_pe_still_rejected(self):
        zpath = self.tmpdir / "assets_only.zip"
        with zipfile.ZipFile(zpath, "w") as zf:
            zf.writestr("skin.png", b"\x89PNG\r\n\x1a\n" + b"x" * 4096)
        self.assertIsNone(select_zip_nested_swf(zpath))
        with self.assertRaises(SwfError) as ctx:
            load_swf(zpath)
        self.assertIn("no plausible game SWF", str(ctx.exception))

    def test_load_swf_from_apk(self):
        abc = _build_minimal_abc()
        apk = self.tmpdir / "load.apk"
        _write_apk(apk, _apk_members(abc))
        swf = load_swf(apk)
        self.assertEqual(swf.source_kind, "apk+swf")
        self.assertEqual(
            swf.sha256, hashlib.sha256(apk.read_bytes()).hexdigest()
        )
        self.assertTrue(any(n.startswith("info: container=zip") for n in swf.notes))
        blocks = swf.doabc_blocks()
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0].abc_bytes, abc)

    def test_load_swf_explicit_entry(self):
        abc = _build_minimal_abc()
        apk = self.tmpdir / "entry.apk"
        _write_apk(apk, _apk_members(abc))
        swf = load_swf(apk, entry="assets/tiny.swf")
        self.assertEqual(swf.source_kind, "apk+swf")
        blocks = swf.doabc_blocks()
        self.assertEqual(len(blocks), 1)
        # stub entry, not the padded game SWF
        self.assertIn(b"AirStub", blocks[0].abc_bytes)
        self.assertNotEqual(blocks[0].abc_bytes, abc)
        self.assertLess(swf.uncompressed_size, MIN_GAME_SWF_BYTES)

    def test_extract_swf_cli(self):
        abc = _build_minimal_abc()
        apk = self.tmpdir / "x.apk"
        _write_apk(apk, _apk_members(abc))
        game = next(
            d for n, d in _apk_members(abc) if n == "assets/game.swf"
        )
        out = self.tmpdir / "x.swf"
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(
            io.StringIO()
        ):
            rc = main(["extract-swf", str(apk), "-o", str(out)])
        self.assertEqual(rc, 0)
        self.assertTrue(out.exists())
        self.assertTrue(out.read_bytes().startswith(b"FWS"))
        self.assertEqual(out.read_bytes(), game)

        out2 = self.tmpdir / "tiny.swf"
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(
            io.StringIO()
        ):
            rc = main(
                [
                    "extract-swf",
                    str(apk),
                    "-o",
                    str(out2),
                    "--entry",
                    "assets/tiny.swf",
                ]
            )
        self.assertEqual(rc, 0)
        self.assertTrue(out2.read_bytes().startswith(b"FWS"))

    def test_info_cli_on_apk(self):
        apk = self.tmpdir / "info.apk"
        _write_apk(apk, _apk_members(_build_minimal_abc()))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(["info", str(apk)])
        self.assertEqual(rc, 0)
        text = buf.getvalue()
        self.assertIn("container    : zip/apk", text)
        self.assertIn("source=apk+swf", text)
        self.assertIn("game SWF (selected)", text)

    def test_diff_identical_apks_is_complete(self):
        abc = _build_minimal_abc()
        apk1 = self.tmpdir / "a1.apk"
        apk2 = self.tmpdir / "a2.apk"
        _write_apk(apk1, _apk_members(abc))
        _write_apk(apk2, _apk_members(abc, extra=[("extra/notes.txt", b"hi")]))
        r = diff_swfs(str(apk1), str(apk2))
        # container provenance notes are informational: never a defect
        self.assertEqual(r.incomplete_reasons, [])
        self.assertTrue(r.analysis_complete)
        self.assertTrue(any("container=zip" in n for n in r.notes))
        self.assertEqual(r.verdict.status, "complete")
        self.assertEqual(r.verdict.category, "no_suspicious_changes")
        counts = r.summary_counts()
        self.assertEqual(counts["methods_changed"], 0)
        self.assertEqual(counts["methods_added"], 0)
        self.assertEqual(counts["methods_removed"], 0)
        self.assertEqual(counts["methods_ambiguous"], 0)

    def test_diff_mutated_apk_end_to_end(self):
        abc1 = _build_minimal_abc()
        abc2 = _mutate_abc(abc1)
        apk1 = self.tmpdir / "m1.apk"
        apk2 = self.tmpdir / "m2.apk"
        _write_apk(apk1, _apk_members(abc1))
        _write_apk(apk2, _apk_members(abc2))
        r = diff_swfs(str(apk1), str(apk2))
        counts = r.summary_counts()
        self.assertEqual(counts["blocks"], 1)
        self.assertEqual(counts["methods_changed"], 0)
        self.assertEqual(counts["methods_ambiguous"], 2)
        # info: container notes must NOT leak into structural incompleteness
        self.assertEqual(r.incomplete_reasons, [])
        self.assertFalse(r.analysis_complete)
        self.assertEqual(r.verdict.status, "partial")
        self.assertNotEqual(r.verdict.category, "analysis_incomplete")


# ---------------------------------------------------------------------------
# MochiCrypt
# ---------------------------------------------------------------------------


class TestMochiCrypt(TempDirMixin, unittest.TestCase):
    def test_decrypt_roundtrip_via_load_swf(self):
        abc = _build_minimal_abc()
        inner = _build_minimal_swf(abc, cws=False)
        outer = self.tmpdir / "mc.swf"
        outer.write_bytes(_mochicrypt_loader(inner))
        swf = load_swf(outer)
        self.assertEqual(swf.source_kind, "swf+mochicrypt")
        self.assertEqual(
            swf.sha256, hashlib.sha256(outer.read_bytes()).hexdigest()
        )
        self.assertTrue(
            any("mochicrypt decrypted" in n for n in swf.notes), swf.notes
        )
        blocks = swf.doabc_blocks()
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0].abc_bytes, abc)

    def test_case_insensitive_symbol_match(self):
        inner = _build_minimal_swf(_build_minimal_abc(), cws=False)
        outer = self.tmpdir / "mc_case.swf"
        outer.write_bytes(_mochicrypt_loader(inner, symbol="MochiCrypt.Payload"))
        swf = load_swf(outer)
        self.assertEqual(swf.source_kind, "swf+mochicrypt")
        self.assertEqual(len(swf.doabc_blocks()), 1)

    def test_extract_cli_decrypts(self):
        abc = _build_minimal_abc()
        inner = _build_minimal_swf(abc, cws=False)
        outer = self.tmpdir / "mc_x.swf"
        outer.write_bytes(_mochicrypt_loader(inner))
        out = self.tmpdir / "mc_inner.swf"
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(
            io.StringIO()
        ):
            rc = main(["extract-swf", str(outer), "-o", str(out)])
        self.assertEqual(rc, 0)
        self.assertEqual(out.read_bytes(), inner)

    def test_failed_decryption_marks_analysis_incomplete(self):
        inner = _build_minimal_swf(_build_minimal_abc(), cws=False)
        bad = self.tmpdir / "mc_bad.swf"
        bad.write_bytes(_mochicrypt_loader(inner, corrupt=True))
        swf = load_swf(bad)
        self.assertTrue(
            any("decryption FAILED" in n for n in swf.notes), swf.notes
        )
        # Self-diff: byte-identical inputs, but the payload was never
        # decrypted — completeness must still be partial, never "complete".
        r_self = diff_swfs(str(bad), str(bad))
        self.assertTrue(r_self.incomplete_reasons)
        self.assertFalse(r_self.analysis_complete)
        self.assertEqual(r_self.verdict.status, "partial")
        # Against a different input the category must be analysis_incomplete.
        good = self.tmpdir / "mc_good_ref.swf"
        good.write_bytes(_build_minimal_swf(_build_minimal_abc(), cws=False))
        r = diff_swfs(str(bad), str(good))
        self.assertTrue(r.incomplete_reasons)
        self.assertFalse(r.analysis_complete)
        self.assertEqual(r.verdict.category, "analysis_incomplete")
        self.assertEqual(r.verdict.status, "partial")


# ---------------------------------------------------------------------------
# DoABC block pairing
# ---------------------------------------------------------------------------


class TestBlockPairing(TempDirMixin, unittest.TestCase):
    def test_pairs_by_class_overlap_not_index(self):
        """Baseline block must pair with the candidate sharing its classes.

        Candidate block 0 is a decoy at the same index; index-only pairing
        (the old behaviour) would pair baseline with the decoy and report
        every real class as removed.
        """
        abc_base = _abc_with_classes(["Hero", "Enemy", "Stage"])
        abc_noise = _abc_with_classes(["Zebra"])
        p1 = _write_swf(self.tmpdir / "bp_base.swf", [("", abc_base)])
        p2 = _write_swf(
            self.tmpdir / "bp_mod.swf",
            [("noise", abc_noise), ("main", abc_base)],
        )
        r = diff_swfs(str(p1), str(p2))
        self.assertEqual(len(r.blocks), 2)
        paired = [b for b in r.blocks if b.name_after == "main"]
        self.assertEqual(len(paired), 1)
        bd = paired[0]
        self.assertEqual(bd.name_before, "")
        self.assertTrue(bd.identical)
        self.assertEqual(bd.methods_unchanged, 6)  # 3 classes x 2 methods
        self.assertEqual(bd.methods_added, 0)
        self.assertEqual(bd.methods_removed, 0)
        added = [b for b in r.blocks if b.name_after == "noise"]
        self.assertEqual(len(added), 1)
        self.assertEqual(added[0].sha_before, "")
        self.assertEqual(added[0].methods_added, 2)
        counts = r.summary_counts()
        self.assertEqual(counts["methods_removed"], 0)
        self.assertEqual(counts["methods_ambiguous"], 0)
        self.assertTrue(r.analysis_complete)

    def test_pairs_by_doabc_name(self):
        """Pass 1: identical non-empty DoABC names win over position."""
        abc_x = _abc_with_classes(["Alpha"])
        abc_y = _abc_with_classes(["Beta"])
        p1 = _write_swf(
            self.tmpdir / "nm_base.swf",
            [("frame1", abc_x), ("", _build_minimal_abc())],
        )
        p2 = _write_swf(
            self.tmpdir / "nm_mod.swf",
            [("noise", _build_minimal_abc()), ("frame1", abc_y)],
        )
        r = diff_swfs(str(p1), str(p2))
        by_pair = {(b.name_before, b.name_after) for b in r.blocks}
        # Pass 1 must pair frame1 with frame1 (not with the positional
        # decoy "noise"); the leftover baseline block becomes a removed
        # block and "noise" an added block.
        self.assertEqual(
            by_pair, {("frame1", "frame1"), ("", ""), ("", "noise")}
        )
        named = next(b for b in r.blocks if b.name_before == "frame1")
        self.assertEqual(named.name_after, "frame1")
        counts = r.summary_counts()
        # Alpha (2 methods) + the dropped baseline orphan vs Beta (2) +
        # the added noise orphan — never a frame1<->noise mis-pairing
        # (which would report Alpha removed against the decoy *and*
        # leave Beta unaccounted for at the wrong index).
        self.assertEqual(counts["methods_removed"], 3)
        self.assertEqual(counts["methods_added"], 3)
        self.assertEqual(counts["methods_ambiguous"], 0)
        self.assertTrue(r.analysis_complete)

    def test_positional_fallback_when_no_signals(self):
        """Pass 3: unnamed, class-less blocks still pair by index."""
        abc = _build_minimal_abc()
        p1 = _write_swf(self.tmpdir / "pos_base.swf", [("", abc)])
        p2 = _write_swf(self.tmpdir / "pos_mod.swf", [("", abc)])
        r = diff_swfs(str(p1), str(p2))
        self.assertEqual(len(r.blocks), 1)
        bd = r.blocks[0]
        self.assertEqual(bd.name_before, "")
        self.assertEqual(bd.name_after, "")
        self.assertTrue(bd.identical)
        self.assertEqual(bd.methods_unchanged, 1)
        self.assertEqual(bd.methods_added, 0)
        self.assertTrue(r.analysis_complete)


# ---------------------------------------------------------------------------
# Encrypted PE diagnostic
# ---------------------------------------------------------------------------


class TestEncryptedPe(TempDirMixin, unittest.TestCase):
    def _fake_exe(self) -> Path:
        p = self.tmpdir / "HF.exe"
        # MZ header + junk with no recoverable FWS/CWS/ZWS payload anywhere
        p.write_bytes(b"MZ" + bytes(4096) + b"NOTASWFPAYLOAD" + bytes(4096))
        return p

    def test_mz_without_swf_raises_actionable_error(self):
        with self.assertRaises(SwfError) as ctx:
            load_swf(self._fake_exe())
        msg = str(ctx.exception)
        self.assertIn("encrypted", msg)
        self.assertIn("HFv0.7", msg)

    def test_cli_returns_2_with_the_same_message(self):
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf), contextlib.redirect_stdout(
            io.StringIO()
        ):
            rc = main(["info", str(self._fake_exe())])
        self.assertEqual(rc, 2)
        msg = buf.getvalue()
        self.assertIn("encrypted", msg)
        self.assertIn("HFv0.7", msg)


# ---------------------------------------------------------------------------
# APK metadata (AXML + CLI)
# ---------------------------------------------------------------------------


class TestApkMeta(TempDirMixin, unittest.TestCase):
    def _apk(self) -> Path:
        apk = self.tmpdir / "meta.apk"
        _write_apk(
            apk,
            _apk_members(
                _build_minimal_abc(),
                extra=[
                    ("AndroidManifest.xml", _build_manifest_axml()),
                    ("lib/arm64-v8a/libAdobeAIR.so", b"\x7fELF-fake"),
                ],
            ),
        )
        return apk

    def test_parse_axml_synthetic(self):
        parsed = parse_axml(_build_manifest_axml())
        self.assertEqual(parsed["package"], "com.example.test")
        self.assertEqual(parsed["version_name"], "1.2.3")
        self.assertEqual(parsed["version_code"], "1091000")
        self.assertEqual(parsed["min_sdk"], "21")
        self.assertEqual(parsed["target_sdk"], "36")
        self.assertEqual(parsed["permissions"], ["android.permission.INTERNET"])
        self.assertEqual(parsed["activities"], [".MainActivity"])

    def test_apk_metadata_synthetic(self):
        apk = self._apk()
        meta = apk_metadata(apk)
        self.assertEqual(meta.package, "com.example.test")
        self.assertEqual(meta.version_name, "1.2.3")
        self.assertEqual(meta.version_code, "1091000")
        self.assertEqual(meta.min_sdk, "21")
        self.assertEqual(meta.target_sdk, "36")
        self.assertEqual(meta.permissions, ["android.permission.INTERNET"])
        self.assertEqual(meta.abis, ["arm64-v8a"])
        self.assertEqual(meta.native_libs, ["lib/arm64-v8a/libAdobeAIR.so"])
        self.assertTrue(meta.manifest_present)
        self.assertEqual(meta.warnings, [])
        self.assertEqual(meta.signer_sha256, "")
        self.assertEqual(meta.signature_files, [])
        swf_names = [n for n, _s in meta.swf_entries]
        self.assertIn("assets/game.swf", swf_names)
        self.assertEqual(meta.sha256, hashlib.sha256(apk.read_bytes()).hexdigest())
        text = format_apk_meta(meta)
        self.assertIn("com.example.test", text)
        self.assertIn("assets/game.swf", text)

    def test_parse_axml_rejects_non_xml(self):
        with self.assertRaises(SwfError):
            parse_axml(b"PK\x03\x04 definitely not xml")

    def test_apk_info_cli(self):
        apk = self._apk()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(["apk-info", str(apk)])
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("com.example.test", out)
        self.assertIn("1.2.3", out)
        self.assertIn("android.permission.INTERNET", out)
        self.assertIn("assets/game.swf", out)


# ---------------------------------------------------------------------------
# Container-level diff (ZIP inventory + manifest, PE sections, string usage)
# ---------------------------------------------------------------------------


class TestContainerDiff(TempDirMixin, unittest.TestCase):
    def test_detect_kind(self):
        from swf_abc_diff.container_diff import detect_container_kind

        z = self.tmpdir / "k.zip"
        _write_apk(z, [("a.txt", b"x")])
        self.assertEqual(detect_container_kind(z), "zip")
        p = self.tmpdir / "k.exe"
        p.write_bytes(b"MZ" + b"\x00" * 64)
        self.assertEqual(detect_container_kind(p), "pe")
        s = self.tmpdir / "k.swf"
        s.write_bytes(b"FWS" + b"\x00" * 32)
        self.assertEqual(detect_container_kind(s), "raw")

    def test_zip_inventory_added_removed_changed(self):
        from swf_abc_diff.container_diff import diff_zip_containers

        abc = _build_minimal_abc()
        a = self.tmpdir / "inv_a.apk"
        b = self.tmpdir / "inv_b.apk"
        _write_apk(
            a,
            _apk_members(
                abc,
                extra=[
                    ("keep.txt", b"same"),
                    ("change.txt", b"old-content"),
                    ("gone.txt", b"bye"),
                ],
            ),
        )
        _write_apk(
            b,
            _apk_members(
                abc,
                extra=[
                    ("keep.txt", b"same"),
                    ("change.txt", b"new-content-longer"),
                    ("fresh.txt", b"hello"),
                ],
            ),
        )
        cd = diff_zip_containers(a, b)
        self.assertEqual(cd.kind, "zip")
        by = {f.name: f for f in cd.files}
        self.assertEqual(by["fresh.txt"].kind, "added")
        self.assertEqual(by["gone.txt"].kind, "removed")
        self.assertEqual(by["change.txt"].kind, "changed")
        self.assertEqual(by["change.txt"].size_before, len(b"old-content"))
        self.assertEqual(by["change.txt"].size_after, len(b"new-content-longer"))
        self.assertTrue(by["change.txt"].sha_before)
        self.assertTrue(by["change.txt"].sha_after)
        self.assertNotEqual(by["change.txt"].sha_before, by["change.txt"].sha_after)
        self.assertNotIn("keep.txt", by)
        self.assertEqual(cd.files_added, 1)
        self.assertEqual(cd.files_removed, 1)
        self.assertEqual(cd.files_changed, 1)

    def test_zip_manifest_field_delta(self):
        from swf_abc_diff.container_diff import diff_zip_containers

        abc = _build_minimal_abc()

        def _manifest(version: str, perm: str) -> bytes:
            strings = [
                "manifest",
                "package",
                "com.example.test",
                "versionName",
                version,
                "versionCode",
                "uses-permission",
                "name",
                perm,
            ]
            s = {n: i for i, n in enumerate(strings)}
            chunks = [
                _axml_string_pool(strings),
                _axml_start_element(
                    s["manifest"],
                    [
                        (s["package"], 0x03, s["com.example.test"]),
                        (s["versionName"], 0x03, s[version]),
                        (s["versionCode"], 0x10, 1091000),
                    ],
                ),
                _axml_start_element(
                    s["uses-permission"],
                    [(s["name"], 0x03, s[perm])],
                ),
            ]
            body = b"".join(chunks)
            return struct.pack("<HHI", 0x0003, 8, 8 + len(body)) + body

        a = self.tmpdir / "mf_a.apk"
        b = self.tmpdir / "mf_b.apk"
        _write_apk(
            a,
            _apk_members(
                abc,
                extra=[
                    ("AndroidManifest.xml", _manifest("1.0.0", "android.permission.INTERNET"))
                ],
            ),
        )
        _write_apk(
            b,
            _apk_members(
                abc,
                extra=[
                    (
                        "AndroidManifest.xml",
                        _manifest("2.0.0", "android.permission.CAMERA"),
                    )
                ],
            ),
        )
        cd = diff_zip_containers(a, b)
        fields = {d.field: d for d in cd.manifest}
        self.assertIn("version_name", fields)
        self.assertEqual(fields["version_name"].before, "1.0.0")
        self.assertEqual(fields["version_name"].after, "2.0.0")
        self.assertIn("permissions+", fields)
        self.assertIn("android.permission.CAMERA", fields["permissions+"].after)
        self.assertIn("permissions-", fields)
        self.assertIn("android.permission.INTERNET", fields["permissions-"].before)

    def test_pe_sections_and_overlay(self):
        from swf_abc_diff.container_diff import diff_pe_containers, parse_pe

        def _mini_pe(section_raw: bytes, overlay: bytes) -> bytes:
            # Minimal PE32: DOS + PE signature + COFF + optional(0xE0) + 1 section
            dos = bytearray(0x80)
            dos[0:2] = b"MZ"
            struct.pack_into("<I", dos, 0x3C, 0x80)
            pe = bytearray(dos)
            pe += b"PE\x00\x00"
            # machine, nsections, ts, ptrsym, nsym, optsize, chars
            pe += struct.pack("<HHIIIHH", 0x14C, 1, 0, 0, 0, 0xE0, 0x0102)
            opt = bytearray(0xE0)
            struct.pack_into("<H", opt, 0, 0x10B)  # PE32 magic
            pe += opt
            # section header: .text
            raw_ptr = len(pe) + 40  # after this section header
            # Actually section table comes right after optional; raw data after headers
            # Rebuild properly: headers end after section table (40 bytes)
            # We already appended opt; next 40 bytes are section header, then raw.
            name = b".text\x00\x00\x00"
            vsize = len(section_raw)
            va = 0x1000
            raw_size = len(section_raw)
            # raw_ptr must point past the section header we're about to write
            # Current len(pe) is start of section header; header is 40 bytes.
            raw_ptr = len(pe) + 40
            pe += name + struct.pack(
                "<IIIIIIHHI", vsize, va, raw_size, raw_ptr, 0, 0, 0, 0, 0x60000020
            )
            # pad to raw_ptr if needed (should be exact)
            if len(pe) < raw_ptr:
                pe += b"\x00" * (raw_ptr - len(pe))
            pe += section_raw
            pe += overlay
            return bytes(pe)

        # Real minimal FWS (frame header + End) so the PE SWF scan can validate it.
        swf = _build_swf_file([])
        a_path = self.tmpdir / "pe_a.exe"
        b_path = self.tmpdir / "pe_b.exe"
        a_path.write_bytes(_mini_pe(b"AAAA" * 10, swf + b"ovl-old"))
        b_path.write_bytes(_mini_pe(b"BBBB" * 10, swf + b"ovl-new-changed"))

        secs_a, ov_a, sha_a = parse_pe(a_path.read_bytes())
        self.assertEqual(len(secs_a), 1)
        self.assertEqual(secs_a[0].name, ".text")
        self.assertEqual(secs_a[0].raw_size, 40)
        self.assertTrue(secs_a[0].sha256)
        self.assertGreater(ov_a, 0)

        cd = diff_pe_containers(a_path, b_path)
        self.assertEqual(cd.kind, "pe")
        self.assertEqual(len(cd.sections_before), 1)
        self.assertEqual(len(cd.sections_after), 1)
        self.assertNotEqual(cd.sections_before[0].sha256, cd.sections_after[0].sha256)
        self.assertNotEqual(cd.overlay_sha_before, cd.overlay_sha_after)
        self.assertGreaterEqual(cd.swf_offset_before, 0)
        self.assertGreaterEqual(cd.swf_offset_after, 0)

    def test_raw_swf_container_is_none(self):
        from swf_abc_diff.container_diff import diff_containers

        abc = _build_minimal_abc()
        s1 = self.tmpdir / "r1.swf"
        s2 = self.tmpdir / "r2.swf"
        _write_swf(s1, [("", abc)])
        _write_swf(s2, [("", abc)])
        cd = diff_containers(s1, s2)
        self.assertEqual(cd.kind, "none")
        self.assertTrue(cd.is_empty() or not cd.files)

    def test_mixed_container_kinds(self):
        from swf_abc_diff.container_diff import diff_containers

        abc = _build_minimal_abc()
        z = self.tmpdir / "mix.zip"
        _write_apk(z, _apk_members(abc))
        s = self.tmpdir / "mix.swf"
        _write_swf(s, [("", abc)])
        cd = diff_containers(z, s)
        self.assertEqual(cd.kind, "mismatch")
        self.assertTrue(any("kinds differ" in n for n in cd.notes))

    def test_end_to_end_apk_diff_has_container_section(self):
        from swf_abc_diff.report import render_text, result_to_json

        abc = _build_minimal_abc()
        a = self.tmpdir / "e2e_a.apk"
        b = self.tmpdir / "e2e_b.apk"
        _write_apk(a, _apk_members(abc, extra=[("gone.txt", b"x")]))
        _write_apk(b, _apk_members(abc, extra=[("fresh.txt", b"y")]))
        r = diff_swfs(str(a), str(b))
        self.assertIsNotNone(r.container)
        self.assertEqual(r.container.kind, "zip")
        self.assertEqual(r.container.files_added, 1)
        self.assertEqual(r.container.files_removed, 1)
        text = render_text(r)
        self.assertIn("CONTAINER DIFF (zip)", text)
        self.assertIn("fresh.txt", text)
        data = result_to_json(r)
        self.assertEqual(data["container"]["kind"], "zip")
        self.assertEqual(data["container"]["files_added"], 1)
        names = {f["name"] for f in data["container"]["files"]}
        self.assertIn("fresh.txt", names)
        self.assertIn("gone.txt", names)
        # container risk findings are present (inventory changed)
        self.assertTrue(any(f.category == "container_files" for f in r.risks))

    def test_container_risk_findings_signer_and_permission(self):
        from swf_abc_diff.container_diff import (
            ContainerDiff,
            ManifestDelta,
            container_risk_findings,
        )

        cd = ContainerDiff(kind="zip", before_path="a", after_path="b")
        cd.manifest = [
            ManifestDelta("signer_sha256", "aa", "bb"),
            ManifestDelta("permissions+", "", "android.permission.CAMERA"),
            ManifestDelta("version_name", "1.0", "1.1"),
        ]
        findings = container_risk_findings(cd)
        cats = {f.category for f in findings}
        self.assertIn("manifest_change", cats)
        signer = next(f for f in findings if "signer" in f.message)
        self.assertEqual(signer.severity, "high")
        perm = next(f for f in findings if "Permission" in f.message)
        self.assertEqual(perm.severity, "medium")


class TestStringUsageAttribution(TempDirMixin, unittest.TestCase):
    def _abc_with_pushstring(self, url: str) -> bytes:
        import struct as _struct

        parts = bytearray()
        parts += _struct.pack("<HH", 0, 46)
        parts += _u30(0) + _u30(0) + _u30(0)
        ub = url.encode("utf-8")
        parts += _u30(2) + _u30(len(ub)) + ub
        parts += _u30(1) + _u30(1) + _u30(1)  # ns, nsset, multiname counts
        parts += _u30(1)  # method count
        parts += _u30(0) + _u30(0) + _u30(0) + bytes([0])  # params, ret, name, flags
        parts += _u30(0) + _u30(0) + _u30(0)  # metadata, class, script counts
        code = bytes([0x2C, 0x01, 0x47])  # pushstring #1; returnvoid
        parts += _u30(1)  # body count
        parts += _u30(0) + _u30(1) + _u30(1) + _u30(0) + _u30(1)
        parts += _u30(len(code)) + code
        parts += _u30(0) + _u30(0)  # exceptions, traits
        return bytes(parts)

    def test_pushstring_site_is_reported(self):
        from swf_abc_diff.abc import parse_abc
        from swf_abc_diff.risk import attribute_string_usage

        url = "http://1403522656-0dednc0rga.ap-shanghai.tencentscf.com/"
        abc = parse_abc(self._abc_with_pushstring(url))
        usage = attribute_string_usage([(0, abc)], [url])
        hits = usage.get(url, [])
        self.assertTrue(hits)
        self.assertTrue(any("pushstring" in h for h in hits))
        self.assertTrue(any("block 0" in h for h in hits))

    def test_pool_only_string_reports_empty_usage(self):
        from swf_abc_diff.abc import parse_abc
        from swf_abc_diff.risk import attribute_string_usage, _usage_note

        url = "http://1403522656-0dednc0rga.ap-shanghai.tencentscf.com/"
        abc = parse_abc(self._abc_with_pushstring(url))
        usage = attribute_string_usage([(0, abc)], ["http://never-referenced.example/"])
        hits = usage.get("http://never-referenced.example/", [])
        self.assertEqual(hits, [])
        note = _usage_note(hits, "x")
        self.assertIn("constant-pool-only", note)

    def test_scan_strings_uses_usage_map_in_detail(self):
        from swf_abc_diff.risk import _scan_strings_for_risk

        url = "http://evil.example/payload"
        usage = {url: ["block 1: method Foo.bar() -> * @pushstring string#7"]}
        findings = _scan_strings_for_risk(
            [url],
            "added constant pool string",
            string_usage=usage,
        )
        self.assertEqual(len(findings), 1)
        self.assertIn("used at:", findings[0].detail)
        self.assertIn("Foo.bar", findings[0].detail)
        self.assertIn("pushstring", findings[0].evidence)

    def test_scan_strings_pool_only_detail(self):
        from swf_abc_diff.risk import _scan_strings_for_risk

        url = "http://evil.example/unused"
        findings = _scan_strings_for_risk(
            [url],
            "added constant pool string",
            string_usage={},
        )
        self.assertEqual(len(findings), 1)
        self.assertIn("constant-pool-only", findings[0].detail)


if __name__ == "__main__":
    unittest.main()
