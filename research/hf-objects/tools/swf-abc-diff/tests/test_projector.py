"""Regression tests: Flash projector identity + Flash Player version detection.

Everything is built in-process (no pre-existing paths, no external fixtures):

* PE fixture        — synthetic PE32 with ``.text``/``.rsrc`` sections, a real
                      ``VERSIONINFO`` resource (VS_FIXEDFILEINFO +
                      StringFileInfo) and an appended FWS game SWF;
* version parsing   — StringFileInfo + fixed-info versions, fallback string
                      scan when no version resource exists, honest "unknown";
* identity          — same projector + different game SWF ⇒ identical
                      fingerprint; changed projector bytes ⇒ different;
                      overlay padding never affects the fingerprint;
* reporting         — ``diff`` text/HTML/JSON carry the projector block and
                      ``projector_identical``;
* CLI               — ``projector-info`` (alias ``pe-info``) and the
                      projector block inside ``info``.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import struct
import sys
import unittest
from pathlib import Path

PKG_PARENT = Path(__file__).resolve().parents[1]
_TESTS_DIR = Path(__file__).resolve().parent
for _p in (str(_TESTS_DIR), str(PKG_PARENT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from swf_abc_diff.__main__ import main  # noqa: E402
from swf_abc_diff.container_diff import (  # noqa: E402
    container_risk_findings,
    diff_pe_containers,
)
from swf_abc_diff.diff import diff_swfs  # noqa: E402
from swf_abc_diff.projector import (  # noqa: E402
    format_projector_info,
    projector_info,
)
from swf_abc_diff.report import render_html, render_text, result_to_json  # noqa: E402
from swf_abc_diff.swf import SwfError  # noqa: E402

from test_container_support import (  # noqa: E402
    _abc_with_classes,
    _build_swf_file,
    _doabc_payload,
)
from test_swf_abc_diff import TempDirMixin, _build_minimal_abc  # noqa: E402


# ---------------------------------------------------------------------------
# Fixture builders
# ---------------------------------------------------------------------------


def _ver_pair(ver: str) -> tuple:
    """``"11.1.202.550"`` → ``(FileVersionMS, FileVersionLS)`` dwords."""
    parts = [int(p) for p in ver.replace(",", ".").split(".")]
    while len(parts) < 4:
        parts.append(0)
    return (parts[0] << 16) | parts[1], (parts[2] << 16) | parts[3]


def _vs_block(key: str, value, children, w_type: int = 1) -> bytes:
    """One VS_VERSIONINFO-family block (wLength patched last)."""
    body = bytearray()
    body += struct.pack("<HHH", 0, len(value) if value else 0, w_type)
    body += key.encode("utf-16-le") + b"\x00\x00"
    while len(body) % 4:
        body += b"\x00"
    if value:
        body += value
    while len(body) % 4:
        body += b"\x00"
    for child in children:
        body += child
    struct.pack_into("<H", body, 0, len(body))
    return bytes(body)


def _version_blob(
    *,
    file_version: str = "11.1.202.550",
    product_version: str = "11.1.202.550",
    fixed_file_version: str = None,
    fixed_product_version: str = None,
    product_name: str = "Adobe Flash Player",
    file_description: str = "Adobe Flash Player",
    company_name: str = "Adobe Inc.",
    original_filename: str = "FlashPlayer.exe",
    with_strings: bool = True,
) -> bytes:
    fms, fls = _ver_pair(fixed_file_version or file_version)
    pms, pls = _ver_pair(fixed_product_version or product_version)
    fixed = struct.pack(
        "<13I",
        0xFEEF04BD,  # dwSignature
        0x00010000,  # dwStrucVersion
        fms,
        fls,
        pms,
        pls,
        0x3F,  # dwFileFlagsMask
        0,  # dwFileFlags
        0x00040004,  # dwFileOS (VOS_NT_WINDOWS32)
        1,  # dwFileType (VFT_APP)
        0,  # dwFileSubtype
        0,  # dwFileDateMS
        0,  # dwFileDateLS
    )
    children = []
    if with_strings:
        entries = [
            _vs_block(k, v.encode("utf-16-le") + b"\x00\x00", [])
            for k, v in (
                ("FileVersion", file_version),
                ("ProductVersion", product_version),
                ("ProductName", product_name),
                ("FileDescription", file_description),
                ("CompanyName", company_name),
                ("OriginalFilename", original_filename),
            )
        ]
        table = _vs_block("040904B0", None, entries)
        children.append(_vs_block("StringFileInfo", None, [table]))
    children.append(
        _vs_block(
            "VarFileInfo",
            None,
            [_vs_block("Translation", struct.pack("<HH", 0x0409, 1200), [])],
        )
    )
    return _vs_block("VS_VERSION_INFO", fixed, children)


def _rsrc_section(rsrc_rva: int, version_blob) -> bytes:
    """.rsrc raw data: root → RT_VERSION → name → lang → data entry → blob."""
    if version_blob is None:
        return b"\x00" * 16

    def hdr(n_ids: int) -> bytes:
        return struct.pack("<IIHHHH", 0, 0, 0, 0, 0, n_ids)

    def entry(eid: int, off: int, is_sub: bool) -> bytes:
        return struct.pack("<II", eid, off | (0x80000000 if is_sub else 0))

    # Layout (offsets from the resource root):
    #   0 root dir (16 + 8) | 24 lvl1 (16 + 8) | 48 lvl2 (16 + 8)
    #   72 data entry (16)  | 88 version blob
    blob_off = 88
    root = hdr(1) + entry(16, 24, True)  # RT_VERSION = 16
    lvl1 = hdr(1) + entry(0x0409, 48, True)
    lvl2 = hdr(1) + entry(0, 72, False)
    data_entry = struct.pack(
        "<IIII", rsrc_rva + blob_off, len(version_blob), 0, 0
    )
    assert len(root) == 24 and len(lvl1) == 24 and len(lvl2) == 24
    return root + lvl1 + lvl2 + data_entry + version_blob


def _build_pe(sections, overlay: bytes, *, timestamp: int = 0x61500000, resource=None):
    """Minimal PE32: DOS + COFF + optional(0xE0) + section table + raw + overlay.

    ``sections``: ``[(name, virtual_address, raw_bytes)]``.
    ``resource``: ``(rsrc_rva, size)`` written into data-directory slot 2.
    """
    dos = bytearray(0x80)
    dos[0:2] = b"MZ"
    struct.pack_into("<I", dos, 0x3C, 0x80)
    out = bytearray(dos)
    out += b"PE\x00\x00"
    out += struct.pack(
        "<HHIIIHH", 0x14C, len(sections), timestamp, 0, 0, 0xE0, 0x0102
    )
    opt = bytearray(0xE0)
    struct.pack_into("<H", opt, 0, 0x10B)  # PE32 magic
    struct.pack_into("<I", opt, 92, 16)  # NumberOfRvaAndSizes
    if resource:
        struct.pack_into("<II", opt, 96 + 16, resource[0], resource[1])
    out += opt

    header_end = len(out) + 40 * len(sections)
    ptrs = []
    cur = header_end
    for _name, _va, raw in sections:
        ptrs.append(cur)
        cur += len(raw)
    for (name, va, raw), ptr in zip(sections, ptrs):
        nm = name.encode("ascii")[:8].ljust(8, b"\x00")
        out += nm + struct.pack(
            "<IIIIIIHHI", len(raw), va, len(raw), ptr, 0, 0, 0, 0, 0x40000040
        )
    out += b"\x00" * max(0, header_end - len(out))
    for (_n, _v, raw) in sections:
        out += raw
    out += overlay
    return bytes(out)


def _projector_exe(
    *,
    game_abc=None,
    text: bytes = None,
    version_blob=_version_blob,
    version_kwargs=None,
    overlay_prefix: bytes = b"",
    timestamp: int = 0x61500000,
    with_rsrc: bool = True,
) -> bytes:
    """Synthetic Flash projector: `.text` + `.rsrc` (VERSIONINFO) + appended FWS."""
    if text is None:
        text = b"\x90" * 64  # NOP slide stand-in for projector code
    if version_kwargs is None:
        version_kwargs = {}
    blob = None
    if version_blob is not None:
        blob = version_blob(**version_kwargs) if callable(version_blob) else version_blob
    rsrc = _rsrc_section(0x2000, blob) if with_rsrc else b"\x00" * 16
    if game_abc is None:
        game_abc = _build_minimal_abc()
    swf = _build_swf_file([(82, _doabc_payload("", game_abc))])
    sections = [
        (".text", 0x1000, text),
        (".rsrc", 0x2000, rsrc),
    ]
    resource = (0x2000, len(rsrc)) if with_rsrc else None
    return _build_pe(
        sections,
        overlay_prefix + swf,
        timestamp=timestamp,
        resource=resource,
    )


# ---------------------------------------------------------------------------
# Version resource parsing
# ---------------------------------------------------------------------------


class TestProjectorVersion(TempDirMixin, unittest.TestCase):
    def _write(self, name: str, data: bytes) -> Path:
        p = self.tmpdir / name
        p.write_bytes(data)
        return p

    def test_version_resource_parsed(self):
        exe = _projector_exe()
        pi = projector_info(exe, path="game.exe")
        self.assertTrue(pi.is_pe)
        self.assertTrue(pi.is_projector)
        self.assertEqual(pi.machine, "i386")
        self.assertEqual(pi.coff_timestamp, 0x61500000)
        self.assertTrue(pi.timestamp_utc.endswith("UTC"))
        # version resource
        self.assertTrue(pi.has_version_resource)
        self.assertEqual(pi.flash_version, "11.1.202.550")
        self.assertIn("ProductVersion", pi.version_source)
        self.assertEqual(pi.file_version, "11.1.202.550")
        self.assertEqual(pi.product_version, "11.1.202.550")
        self.assertEqual(pi.fixed_file_version, "11.1.202.550")
        self.assertEqual(pi.fixed_product_version, "11.1.202.550")
        self.assertEqual(pi.product_name, "Adobe Flash Player")
        self.assertEqual(pi.file_description, "Adobe Flash Player")
        self.assertEqual(pi.company_name, "Adobe Inc.")
        self.assertEqual(pi.original_filename, "FlashPlayer.exe")
        self.assertEqual(pi.flash_marker, "adobe flash player")
        # embedded SWF + fingerprint
        self.assertEqual(pi.swf_signature, "FWS")
        self.assertGreaterEqual(pi.swf_offset, 0)
        self.assertTrue(pi.projector_sha256)
        self.assertIn("overlay", pi.fingerprint_method)
        self.assertEqual(pi.file_size, len(exe))
        self.assertEqual(pi.file_sha256, hashlib.sha256(exe).hexdigest())
        self.assertEqual(pi.notes, [])
        self.assertEqual(pi.version_label, "11.1.202.550")
        # dict round-trip for JSON reporting
        d = pi.to_dict()
        self.assertEqual(d["flash_version"], "11.1.202.550")
        self.assertTrue(d["projector_sha256"])

    def test_comma_separated_version_is_normalised(self):
        exe = _projector_exe(
            version_kwargs={"file_version": "10,1,53,64", "product_version": "10,1,53,64"}
        )
        pi = projector_info(exe)
        self.assertEqual(pi.flash_version, "10.1.53.64")

    def test_stringless_resource_falls_back_to_fixed_info(self):
        exe = _projector_exe(
            version_kwargs={
                "file_version": "9.0.124.0",
                "product_version": "9.0.124.0",
                "with_strings": False,
            }
        )
        pi = projector_info(exe)
        self.assertTrue(pi.has_version_resource)
        self.assertEqual(pi.flash_version, "9.0.124.0")
        self.assertIn("VS_FIXEDFILEINFO", pi.version_source)
        self.assertEqual(pi.product_name, "")

    def test_no_version_resource_falls_back_to_file_scan(self):
        text = b"\x90" * 32 + b"Macromedia Flash Player 10.1.53.64" + b"\x90" * 32
        exe = _projector_exe(text=text, version_blob=None)
        pi = projector_info(exe)
        self.assertFalse(pi.has_version_resource)
        self.assertEqual(pi.flash_version, "10.1.53.64")
        self.assertIn("scan", pi.version_source)
        self.assertTrue(pi.is_projector)
        self.assertTrue(pi.projector_sha256)

    def test_unknown_version_is_reported_honestly(self):
        exe = _projector_exe(text=b"\x90" * 64, version_blob=None)
        pi = projector_info(exe)
        self.assertEqual(pi.flash_version, "")
        self.assertIn("unknown", pi.version_source)
        self.assertEqual(pi.version_label, "unknown version")

    def test_game_owned_version_resource_uses_fixed_info(self):
        """HFv0.7+.exe pattern: the game overwrites the string table.

        ProductName/ProductVersion describe the game ("Hero Fighter" 0.7.1)
        while the runtime version lives in VS_FIXEDFILEINFO — the fixed-info
        version must win, not the game's.
        """
        exe = _projector_exe(
            version_kwargs={
                "file_version": "0.7.1",
                "product_version": "0.7.1",
                "fixed_file_version": "10.3.183.11",
                "fixed_product_version": "10.3.183.11",
                "product_name": "Hero Fighter",
                "file_description": "Hero Fighter v0.7+",
                "company_name": "Martial Studio",
                "original_filename": "HeroFighter.exe",
            }
        )
        pi = projector_info(exe)
        self.assertEqual(pi.product_version, "0.7.1")  # the game's own claim
        self.assertEqual(pi.fixed_product_version, "10.3.183.11")
        self.assertEqual(pi.flash_version, "10.3.183.11")
        self.assertIn("VS_FIXEDFILEINFO", pi.version_source)
        self.assertNotEqual(pi.flash_marker, "adobe")  # no Flash identity

    def test_non_pe_raises(self):
        with self.assertRaises(SwfError) as ctx:
            projector_info(_build_swf_file([]))
        self.assertIn("not a PE", str(ctx.exception))

    def test_root_wtype0_real_world_layout(self):
        """Real projector toolchains write wType=0 on the VS_VERSION_INFO root.

        The spec says wType=0 → length in words; these builds mean bytes.
        Both the fixed-info versions and the string table must survive.
        """
        blob = bytearray(_version_blob())
        struct.pack_into("<H", blob, 4, 0)  # wType := 0 (as in HF/Boss Duel)
        exe = _projector_exe(version_blob=bytes(blob))
        pi = projector_info(exe)
        self.assertEqual(pi.flash_version, "11.1.202.550")
        self.assertEqual(pi.fixed_product_version, "11.1.202.550")
        self.assertEqual(pi.product_name, "Adobe Flash Player")
        self.assertEqual(pi.file_version, "11.1.202.550")


# ---------------------------------------------------------------------------
# Projector identity
# ---------------------------------------------------------------------------


class TestProjectorIdentity(TempDirMixin, unittest.TestCase):
    def _write(self, name: str, data: bytes) -> Path:
        p = self.tmpdir / name
        p.write_bytes(data)
        return p

    def test_same_projector_new_game_swf_is_identical(self):
        p1 = self._write("a.exe", _projector_exe(game_abc=_build_minimal_abc()))
        p2 = self._write(
            "b.exe", _projector_exe(game_abc=_abc_with_classes(["OtherGame"]))
        )
        pi1 = projector_info(p1.read_bytes(), path=str(p1))
        pi2 = projector_info(p2.read_bytes(), path=str(p2))
        # the game SWFs really differ …
        self.assertNotEqual(pi1.swf_offset, -1)
        self.assertNotEqual(hashlib.sha256(p1.read_bytes()).hexdigest(),
                            hashlib.sha256(p2.read_bytes()).hexdigest())
        # … but the projector runtime is the same bytes
        self.assertEqual(pi1.projector_sha256, pi2.projector_sha256)
        self.assertEqual(pi1.flash_version, pi2.flash_version)

        cd = diff_pe_containers(p1, p2)
        self.assertEqual(cd.kind, "pe")
        self.assertIs(cd.projector_identical, True)
        findings = container_risk_findings(cd)
        ident = [f for f in findings if f.category == "projector_identity"]
        self.assertEqual(len(ident), 1)
        self.assertEqual(ident[0].severity, "info")
        self.assertIn("11.1.202.550", ident[0].message)
        self.assertTrue(ident[0].confirmed)

    def test_overlay_padding_does_not_affect_identity(self):
        p1 = self._write("pad0.exe", _projector_exe())
        p2 = self._write("pad32.exe", _projector_exe(overlay_prefix=b"\x00" * 32))
        cd = diff_pe_containers(p1, p2)
        self.assertIsNotNone(cd.swf_offset_before)
        self.assertNotEqual(cd.swf_offset_before, cd.swf_offset_after)
        self.assertIs(cd.projector_identical, True)

    def test_changed_projector_bytes_detected(self):
        p1 = self._write("v_stock.exe", _projector_exe(text=b"\x90" * 64))
        p2 = self._write(
            "v_patched.exe", _projector_exe(text=b"\x90" * 63 + b"\xCC")
        )
        cd = diff_pe_containers(p1, p2)
        self.assertIs(cd.projector_identical, False)
        findings = container_risk_findings(cd)
        change = [f for f in findings if f.category == "projector_change"]
        self.assertEqual(len(change), 1)
        self.assertEqual(change[0].severity, "low")
        self.assertIn(
            "baseline 11.1.202.550 vs candidate 11.1.202.550", change[0].message
        )
        self.assertTrue(change[0].confirmed)
        self.assertIn("fp ", change[0].evidence)

    def test_different_flash_versions_are_reported(self):
        p1 = self._write(
            "old.exe",
            _projector_exe(
                text=b"\x90" * 64,
                version_kwargs={
                    "file_version": "10.1.53.64",
                    "product_version": "10.1.53.64",
                },
            ),
        )
        # A different Flash Player build ships different runtime code, so the
        # fixture varies the section bytes as well as the version resource.
        p2 = self._write("new.exe", _projector_exe(text=b"\x91" * 64))
        pi1 = projector_info(p1.read_bytes())
        pi2 = projector_info(p2.read_bytes())
        self.assertEqual(pi1.flash_version, "10.1.53.64")
        self.assertEqual(pi2.flash_version, "11.1.202.550")
        cd = diff_pe_containers(p1, p2)
        self.assertIs(cd.projector_identical, False)
        findings = container_risk_findings(cd)
        change = [f for f in findings if f.category == "projector_change"]
        self.assertEqual(len(change), 1)
        self.assertIn(
            "baseline 10.1.53.64 vs candidate 11.1.202.550", change[0].message
        )

    def test_same_runtime_different_stamped_resources_is_identical(self):
        """Iczzy VS Heater vs Boss Duel: identical runtime code, different .rsrc.

        Both real EXEs carry byte-identical Flash 11.4 sections and differ
        only in the game-stamped resource section — that is the *same*
        runtime, not a projector change.
        """
        p1 = self._write("stamped_a.exe", _projector_exe())
        p2 = self._write(
            "stamped_b.exe",
            _projector_exe(
                version_kwargs={"product_name": "Some Other Game"},
            ),
        )
        pi1 = projector_info(p1.read_bytes())
        pi2 = projector_info(p2.read_bytes())
        # full image differs (section table / .rsrc bytes) …
        self.assertNotEqual(pi1.projector_sha256, pi2.projector_sha256)
        # … but the runtime tier matches
        self.assertTrue(pi1.projector_runtime_sha256)
        self.assertEqual(pi1.projector_runtime_sha256, pi2.projector_runtime_sha256)
        self.assertIn(".rsrc", pi1.runtime_fingerprint_method)

        cd = diff_pe_containers(p1, p2)
        self.assertIs(cd.projector_identical, True)
        self.assertIs(cd.projector_resources_differ, True)
        findings = container_risk_findings(cd)
        ident = [f for f in findings if f.category == "projector_identity"]
        self.assertEqual(len(ident), 1)
        self.assertIn("stamped resources differ", ident[0].message)
        self.assertFalse(
            any(f.category == "projector_change" for f in findings)
        )

        r = diff_swfs(str(p1), str(p2))
        text = render_text(r)
        self.assertIn("projector: IDENTICAL", text)
        self.assertIn("same runtime code", text)
        self.assertIs(
            result_to_json(r)["container"]["projector_resources_differ"], True
        )

    def test_pe_without_swf_is_unknown_identity(self):
        bare = self._write(
            "bare.exe",
            _build_pe([(".text", 0x1000, b"\x90" * 64)], b"", resource=None),
        )
        pi = projector_info(bare.read_bytes())
        self.assertFalse(pi.is_projector)
        self.assertTrue(pi.projector_sha256)  # image fingerprint still computed
        cd = diff_pe_containers(bare, bare)
        self.assertIsNone(cd.projector_identical)  # honest "unknown"
        findings = container_risk_findings(cd)
        self.assertFalse(
            any(f.category in ("projector_identity", "projector_change")
                for f in findings)
        )
        # formatter must not crash on the unknown case
        self.assertIn("flash projector   : no", format_projector_info(pi))


# ---------------------------------------------------------------------------
# Reporting + CLI
# ---------------------------------------------------------------------------


class TestProjectorReporting(TempDirMixin, unittest.TestCase):
    def _write(self, name: str, data: bytes) -> Path:
        p = self.tmpdir / name
        p.write_bytes(data)
        return p

    def test_diff_reports_projector_identity_end_to_end(self):
        abc = _build_minimal_abc()
        p1 = self._write("base.exe", _projector_exe(game_abc=abc))
        p2 = self._write("mod.exe", _projector_exe(game_abc=abc))
        r = diff_swfs(str(p1), str(p2))
        self.assertIsNotNone(r.container)
        self.assertEqual(r.container.kind, "pe")
        self.assertIs(r.container.projector_identical, True)

        text = render_text(r)
        self.assertIn("CONTAINER DIFF (pe)", text)
        self.assertIn("projector: IDENTICAL", text)
        self.assertIn("Flash Player 11.1.202.550", text)

        html = render_html(r)
        self.assertIn("projector", html)
        self.assertIn("IDENTICAL", html)

        data = result_to_json(r)
        cont = data["container"]
        self.assertIs(cont["projector_identical"], True)
        self.assertEqual(cont["projector_flash_version_before"], "11.1.202.550")
        self.assertEqual(cont["projector_flash_version_after"], "11.1.202.550")
        self.assertEqual(
            cont["projector_before"]["projector_sha256"],
            cont["projector_after"]["projector_sha256"],
        )
        self.assertTrue(
            any(f.category == "projector_identity" for f in r.risks)
        )
        # info-level projector evidence must not distort the verdict
        self.assertTrue(r.analysis_complete)
        self.assertIn(
            r.verdict.category, ("no_suspicious_changes", "identical")
        )

    def test_diff_reports_different_projector_end_to_end(self):
        abc = _build_minimal_abc()
        p1 = self._write("stock.exe", _projector_exe(game_abc=abc, text=b"\x90" * 64))
        p2 = self._write("repack.exe", _projector_exe(game_abc=abc, text=b"\x91" * 64))
        r = diff_swfs(str(p1), str(p2))
        self.assertIs(r.container.projector_identical, False)

        text = render_text(r)
        self.assertIn("projector: DIFFERENT", text)
        self.assertIn("baseline", text)
        self.assertIn("candidate", text)

        data = result_to_json(r)
        self.assertIs(data["container"]["projector_identical"], False)
        change = [f for f in r.risks if f.category == "projector_change"]
        self.assertEqual(len(change), 1)
        self.assertTrue(r.analysis_complete)
        # a low packaging finding never flips the verdict to "suspicious"
        self.assertNotEqual(r.verdict.category, "suspicious_changes_detected")

    def test_projector_info_cli(self):
        exe = self._write("cli.exe", _projector_exe())
        for cmd in ("projector-info", "pe-info"):
            buf, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
                rc = main([cmd, str(exe)])
            self.assertEqual(rc, 0, err.getvalue())
            out = buf.getvalue()
            self.assertIn("flash projector   : yes", out)
            self.assertIn("Flash Player ver. : 11.1.202.550", out)
            self.assertIn("projector sha256  :", out)
            self.assertIn("Adobe Flash Player", out)
            self.assertIn("version resource  : present", out)

    def test_projector_info_cli_rejects_non_pe(self):
        swf = self._write("plain.swf", _build_swf_file([]))
        buf, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
            rc = main(["projector-info", str(swf)])
        self.assertEqual(rc, 2)
        self.assertIn("not a PE", err.getvalue())

    def test_info_cli_includes_projector_block(self):
        exe = self._write("info.exe", _projector_exe())
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            rc = main(["info", str(exe)])
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("PROJECTOR (Flash Player runtime)", out)
        self.assertIn("Flash Player ver. : 11.1.202.550", out)
        self.assertIn("projector sha256  :", out)


if __name__ == "__main__":
    unittest.main()
