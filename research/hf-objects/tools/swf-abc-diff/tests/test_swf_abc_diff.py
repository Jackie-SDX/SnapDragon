"""Tests for swf-abc-diff (stdlib unittest, no external deps).

Every test creates and removes its own temporary directory — no test depends
on a pre-existing path, a developer's machine, or leftover files from an
earlier run.
"""

from __future__ import annotations

import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

# Allow running from repo root or package dir
PKG_PARENT = Path(__file__).resolve().parents[1]
if str(PKG_PARENT) not in sys.path:
    sys.path.insert(0, str(PKG_PARENT))

from swf_abc_diff.abc import ByteReader, parse_abc  # noqa: E402
from swf_abc_diff.disasm import disassemble, disassemble_lines  # noqa: E402
from swf_abc_diff.diff import diff_swfs  # noqa: E402
from swf_abc_diff.opcodes import OPCODES, opcode_name  # noqa: E402
from swf_abc_diff.report import render_html, render_text, result_to_json  # noqa: E402
from swf_abc_diff.swf import load_swf  # noqa: E402


class TempDirMixin:
    """Gives each test class a private temp dir that is always cleaned up."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()  # type: ignore[misc]
        cls._tmpdir = tempfile.TemporaryDirectory(prefix="swf-abc-diff-")
        cls.tmpdir = Path(cls._tmpdir.name)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmpdir.cleanup()
        super().tearDownClass()  # type: ignore[misc]



def _u30(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            break
    return bytes(out)


def _build_minimal_abc() -> bytes:
    """Build a tiny valid ABC with one string, one method body (pushbyte/returnvalue)."""
    parts = bytearray()
    # version 46.0 (common for AVM2)
    parts += struct.pack("<HH", 0, 46)

    # constant pool
    # ints count=0, uints=0, doubles=0
    parts += _u30(0)  # int_count
    parts += _u30(0)  # uint_count
    parts += _u30(0)  # double_count
    # strings: count = 2 -> ["", "hello"]
    parts += _u30(2)
    parts += _u30(5) + b"hello"
    # namespaces: count=1 -> [None] only (count includes slot 0 =>1 means only None)
    # Spec: count is number of entries + 1 (index 0 unused). So count=1 => 0 real ns.
    parts += _u30(1)
    # ns_sets count=1
    parts += _u30(1)
    # multinames count=1
    parts += _u30(1)

    # methods: 1 method, no params, return *, name="", flags=0
    parts += _u30(1)  # method_count
    parts += _u30(0)  # param_count
    parts += _u30(0)  # return_type = *
    parts += _u30(0)  # name_index
    parts += bytes([0])  # flags

    # metadata count=0
    parts += _u30(0)
    # class count=0
    parts += _u30(0)
    # script count=0
    parts += _u30(0)

    # method bodies: 1 body for method 0
    # code: pushbyte 42; returnvalue  => 0x24 0x2A 0x48
    code = bytes([0x24, 42, 0x48])
    parts += _u30(1)  # body count
    parts += _u30(0)  # method index
    parts += _u30(1)  # max_stack
    parts += _u30(1)  # local_count
    parts += _u30(0)  # init_scope
    parts += _u30(1)  # max_scope
    parts += _u30(len(code)) + code
    parts += _u30(0)  # exception_count
    parts += _u30(0)  # trait_count

    return bytes(parts)


def _build_minimal_swf(abc: bytes, *, cws: bool = True) -> bytes:
    """Build a minimal SWF containing one DoABC tag with the given ABC."""
    # RECT: nbits=15, all zeros => simple
    # Use a known-good tiny RECT: 0x00 0x00 0x00 0x00 0x00 (nbits=0 is invalid-ish)
    # Standard minimal: nbits=15, xmin=xmax=ymin=ymax=0
    # bits: 11111 (nbits=15) + 4*15 zeros = 65 bits => 9 bytes (with pad)
    rect = bytes.fromhex("780005000000000000")  # often used placeholder; we'll craft properly
    # Craft RECT with nbits=1, values 0:
    # 00001 (nbits=1) + 00 00 00 00 (4 one-bit fields) = 9 bits -> 2 bytes
    # byte0: 00001000 = 0x08, byte1: 00000000 = 0x00  => xmin=0,xmax=0,ymin=0,ymax=0
    rect = bytes([0x08, 0x00])

    frame_rate = struct.pack("<H", 0x0C00)  # 12.0 fps as 8.8
    frame_count = struct.pack("<H", 1)
    body = rect + frame_rate + frame_count

    # DoABC tag 82: flags(4) + name\0 + abc
    abc_payload = struct.pack("<I", 0) + b"\x00" + abc
    # End tag
    end_payload = b""

    def tag(code: int, data: bytes) -> bytes:
        rec = (code << 6) | (len(data) if len(data) < 0x3F else 0x3F)
        if len(data) < 0x3F:
            return struct.pack("<H", rec) + data
        return struct.pack("<H", (code << 6) | 0x3F) + struct.pack("<I", len(data)) + data

    body += tag(82, abc_payload)
    body += tag(0, end_payload)

    # File header after signature
    # uncompressed length = 8 + len(body)  (signature+version+len field count in file_length)
    file_length = 8 + len(body)
    version = 10

    if cws:
        compressed = zlib.compress(body)
        header = b"CWS" + bytes([version]) + struct.pack("<I", file_length)
        return header + compressed
    else:
        header = b"FWS" + bytes([version]) + struct.pack("<I", file_length)
        return header + body


class TestOpcodes(unittest.TestCase):
    def test_known_opcodes(self):
        self.assertEqual(opcode_name(0x02), "nop")
        self.assertEqual(opcode_name(0x47), "returnvoid")
        self.assertEqual(opcode_name(0x48), "returnvalue")
        self.assertEqual(opcode_name(0x24), "pushbyte")
        self.assertEqual(opcode_name(0x5D), "findpropstrict")
        self.assertEqual(opcode_name(0x60), "getlex")
        self.assertEqual(opcode_name(0x4F), "callpropvoid")

    def test_table_has_essentials(self):
        for code in (0x03, 0x10, 0x1B, 0x2C, 0x46, 0x55, 0x66, 0xD0, 0xEF):
            self.assertIn(code, OPCODES)


class TestByteReader(unittest.TestCase):
    def test_u30_roundtrip(self):
        for n in (0, 1, 127, 128, 300, 16383, 16384, (1 << 20) - 1):
            buf = _u30(n)
            r = ByteReader(buf)
            self.assertEqual(r.read_u30(), n, n)

    def test_s24(self):
        # -1 as s24
        r = ByteReader(bytes([0xFF, 0xFF, 0xFF]))
        self.assertEqual(r.read_s24(), -1)
        r = ByteReader(bytes([0x00, 0x00, 0x01]))  # 0x010000 = 65536
        self.assertEqual(r.read_s24(), 65536)


class TestAbcParse(unittest.TestCase):
    def test_minimal_abc(self):
        abc = parse_abc(_build_minimal_abc())
        self.assertEqual(abc.major_version, 46)
        self.assertEqual(len(abc.methods), 1)
        self.assertEqual(len(abc.bodies), 1)
        self.assertEqual(abc.constant_pool.strings[1], "hello")
        self.assertEqual(abc.bodies[0].code, bytes([0x24, 42, 0x48]))

    def test_disasm_minimal(self):
        abc = parse_abc(_build_minimal_abc())
        ins = disassemble(abc.bodies[0].code, abc)
        self.assertEqual([i.name for i in ins], ["pushbyte", "returnvalue"])
        self.assertEqual(ins[0].operands, (42,))
        lines = disassemble_lines(abc.bodies[0].code, abc)
        self.assertIn("pushbyte 42", lines[0])
        self.assertIn("returnvalue", lines[1])


class TestSwf(TempDirMixin, unittest.TestCase):
    def test_minimal_cws(self):
        abc = _build_minimal_abc()
        data = _build_minimal_swf(abc, cws=True)
        path = self.tmpdir / "test_min.swf"
        path.write_bytes(data)
        swf = load_swf(path)
        self.assertEqual(swf.signature, "CWS")
        blocks = swf.doabc_blocks()
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0].abc_bytes, abc)
        parsed = parse_abc(blocks[0].abc_bytes)
        self.assertEqual(len(parsed.bodies), 1)


class TestDiff(TempDirMixin, unittest.TestCase):
    def test_identical_and_mutated(self):
        abc1 = _build_minimal_abc()
        # Mutate: change pushbyte 42 -> 43 and add an extra string + nop
        abc2 = bytearray(abc1)
        # find code sequence 0x24 0x2A 0x48 and change 42->43
        idx = abc2.find(bytes([0x24, 42, 0x48]))
        self.assertGreaterEqual(idx, 0)
        abc2[idx + 1] = 43
        abc2 = bytes(abc2)

        p1 = self.tmpdir / "diff_a.swf"
        p2 = self.tmpdir / "diff_b.swf"
        p1.write_bytes(_build_minimal_swf(abc1, cws=True))
        p2.write_bytes(_build_minimal_swf(abc2, cws=True))

        # Identical
        r_same = diff_swfs(p1, p1)
        self.assertEqual(r_same.summary_counts()["methods_changed"], 0)
        self.assertTrue(any(f.category == "identical" for f in r_same.risks))

        # Mutated
        r = diff_swfs(p1, p2)
        counts = r.summary_counts()
        # method body changed => changed method somewhere (orphan/script)
        self.assertGreaterEqual(
            counts["methods_changed"] + counts["methods_added"] + counts["methods_removed"]
            + counts["classes_added"] + counts["classes_removed"] + counts["classes_changed"],
            1,
        )
        # strings identical in this mutation
        text = render_text(r)
        self.assertIn("DIFF REPORT", text)
        html = render_html(r)
        self.assertIn("<!DOCTYPE html>", html)
        js = result_to_json(r)
        self.assertEqual(js["tool"], "swf-abc-diff")
        self.assertIn("summary", js)

    def test_label_offset_normalization_unchanged(self):
        """Offset/label shifts from constant-pool width must not count as changes."""
        from swf_abc_diff.diff import _normalize_body_lines, _sig_for_compare

        a = [
            "0000: getlocal_0",
            "0001: ifne label_000a",
            "0005: returnvoid",
            "000a: pushscope",
        ]
        b = [
            "0000: getlocal_0",
            "0001: ifne label_0010",
            "0005: returnvoid",
            "0010: pushscope",
        ]
        self.assertEqual(_normalize_body_lines(a), _normalize_body_lines(b))

        # Distinct logic must remain distinct
        c = a[:3] + ["000a: pushbyte 1", "000c: pushscope"]
        self.assertNotEqual(_normalize_body_lines(a), _normalize_body_lines(c))

        # anonymous_<index> is structural noise across recompiles
        self.assertEqual(
            _sig_for_compare("anonymous_2568(String) -> void"),
            _sig_for_compare("anonymous_948(String) -> void"),
        )
        self.assertNotEqual(
            _sig_for_compare("foo(int) -> void"),
            _sig_for_compare("foo(String) -> void"),
        )

    def test_identical_self_diff_counts_unchanged(self):
        """Vanilla self-comparison must report unchanged methods, not zero."""
        p = self.tmpdir / "self.swf"
        p.write_bytes(_build_minimal_swf(_build_minimal_abc(), cws=True))
        r = diff_swfs(p, p)
        counts = r.summary_counts()
        self.assertEqual(counts["methods_changed"], 0)
        self.assertEqual(counts["methods_added"], 0)
        self.assertEqual(counts["methods_removed"], 0)
        # The sole method body must be counted as unchanged via block counters.
        self.assertEqual(counts["methods_unchanged"], 1)
        js = result_to_json(r)
        self.assertTrue(js["blocks"])
        self.assertEqual(js["blocks"][0]["methods_unchanged"], 1)
        self.assertEqual(js["summary"]["methods_unchanged"], 1)

    def test_equal_body_different_anonymous_index_unchanged(self):
        """Same body + structural sig (only anonymous_N differs) => unchanged."""
        from swf_abc_diff.diff import (
            MethodRecord,
            _compare_records,
            _diff_method_records,
        )

        lines = ["0000: getlocal_0", "0001: returnvoid"]
        rb = MethodRecord(
            name="fn",
            base_name="",
            sig="anonymous_1() -> void",
            lines=list(lines),
            body_sha="x",
            method_index=1,
            param_count=0,
            return_type=0,
            match_key="#1/0",
        )
        ra = MethodRecord(
            name="fn",
            base_name="",
            sig="anonymous_99() -> void",
            lines=list(lines),
            body_sha="x",
            method_index=99,
            param_count=0,
            return_type=0,
            match_key="#99/0",
        )
        md = _compare_records(rb, ra, "<orphan>", 3)
        self.assertEqual(md.status, "unchanged")

        # Real body change still detected despite anonymous noise in sig
        ra2 = MethodRecord(
            name="fn",
            base_name="",
            sig="anonymous_99() -> void",
            lines=["0000: getlocal_0", "0001: pushbyte 1", "0003: returnvoid"],
            body_sha="y",
            method_index=99,
            param_count=0,
            return_type=0,
            match_key="#99/0",
        )
        md2 = _compare_records(rb, ra2, "<orphan>", 3)
        self.assertEqual(md2.status, "changed")

        # Orphan with rewritten body matches as changed (not added+removed)
        diffs = _diff_method_records([rb], [ra2], "<orphan>")
        statuses = sorted(d.status for d in diffs)
        self.assertEqual(statuses, ["changed"])

    def test_orphan_match_not_body_hash_keyed(self):
        """Orphan match_keys must not embed body hashes (false add/remove)."""
        from swf_abc_diff.diff import MethodRecord, _diff_method_records

        def rec(idx: int, body: str) -> MethodRecord:
            return MethodRecord(
                name=f"fn_{idx}",
                base_name="",
                sig=f"anonymous_{idx}() -> void",
                lines=[body],
                body_sha=body,
                method_index=idx,
                param_count=0,
                return_type=0,
                match_key="",
            )

        # Simulate match_key assignment path via _extract would be heavy;
        # verify pass-3 pairing by method_index yields one changed, not 1+1.
        rb, ra = rec(10, "A"), rec(10, "B")
        rb.match_key, ra.match_key = "#10/0", "#10/0"
        diffs = _diff_method_records([rb], [ra], "<orphan>")
        self.assertEqual([d.status for d in diffs], ["changed"])


def _build_nested_abc(child_code: bytes) -> bytes:
    """ABC with class Hero{tick} whose body does newfunction <child>.

    Methods: m0 iinit/cinit, m1 tick (trait), m2 nested child,
    m3 genuinely unreferenced orphan.
    """
    parts = bytearray()
    parts += struct.pack("<HH", 0, 46)
    parts += _u30(0) + _u30(0) + _u30(0)  # int/uint/double
    parts += _u30(3)  # strings: "", "Hero", "tick"
    parts += _u30(4) + b"Hero"
    parts += _u30(4) + b"tick"
    parts += _u30(2)  # namespaces: None + Namespace(0x08, "")
    parts += bytes([0x08]) + _u30(0)
    parts += _u30(1)  # ns_sets: empty
    parts += _u30(3)  # multinames: None + qname(Hero) + qname(tick)
    parts += bytes([0x07]) + _u30(1) + _u30(1)
    parts += bytes([0x07]) + _u30(1) + _u30(2)
    parts += _u30(4)  # 4 methods
    for _ in range(4):
        parts += _u30(0) + _u30(0) + _u30(0) + bytes([0])
    parts += _u30(0)  # metadata
    parts += _u30(1)  # one class
    # instance: name=Hero, super=*, flags=0, iinit=m0, one TRAIT_METHOD tick->m1
    parts += _u30(1) + _u30(0) + bytes([0x00])
    parts += _u30(0)  # interfaces
    parts += _u30(0)  # iinit
    parts += _u30(1)  # trait count
    parts += _u30(2) + bytes([0x01]) + _u30(0) + _u30(1)
    parts += _u30(0) + _u30(0)  # class_info: cinit=m0, no traits
    parts += _u30(0)  # scripts

    def body(idx: int, code: bytes) -> bytes:
        b = bytearray()
        b += _u30(idx)
        b += _u30(1) + _u30(1) + _u30(0) + _u30(1)
        b += _u30(len(code)) + code
        b += _u30(0) + _u30(0)
        return bytes(b)

    parts += _u30(4)
    parts += body(0, bytes([0x47]))  # returnvoid
    parts += body(1, bytes([0x40, 0x02, 0x48]))  # newfunction 2; returnvalue
    parts += body(2, child_code)
    parts += body(3, bytes([0x24, 0x2B, 0x48]))  # pushbyte 43; returnvalue
    return bytes(parts)


class TestNestedFunctionMatching(unittest.TestCase):
    """Regression: newfunction-reachable methods must not be treated as
    unreferenced <orphan> bodies paired by cross-file method index."""

    def test_scan_newfunction_targets(self):
        from swf_abc_diff.diff import _scan_newfunction_targets

        self.assertEqual(_scan_newfunction_targets(bytes([0x40, 0x03, 0x47])), [3])
        # lookupswitch (case_count=0) before newfunction 5 — operand skip must
        # land on the real instruction boundary.
        sw = bytes([0x1B, 0, 0, 0, 0, 0, 0, 0]) + bytes([0x40, 0x05, 0x47])
        self.assertEqual(_scan_newfunction_targets(sw), [5])
        # truncated newfunction operand: best-effort, no crash, no bogus target
        self.assertEqual(_scan_newfunction_targets(bytes([0x40])), [])
        # unknown opcode stops the scan
        self.assertEqual(_scan_newfunction_targets(bytes([0xFF, 0x40, 0x01])), [])

    def test_nested_attributed_to_owner_class(self):
        from swf_abc_diff.diff import _extract_class_methods
        from swf_abc_diff.abc import parse_abc

        abc = parse_abc(_build_nested_abc(bytes([0x24, 0x2A, 0x48])))
        cls = _extract_class_methods(abc)
        self.assertIn("Hero", cls)
        keys = {r.match_key for r in cls["Hero"]}
        self.assertIn("tick/0", keys)
        self.assertIn("tick::<nested fn 0>/0", keys)
        # only the genuinely unreferenced body stays orphaned
        orphan_keys = {r.match_key for r in cls.get("<orphan>", [])}
        self.assertEqual(orphan_keys, {"#3/0"})
        nested = next(r for r in cls["Hero"] if "nested" in r.match_key)
        self.assertTrue(nested.base_name.startswith("tick::"))

    def test_nested_body_change_pairs_as_changed(self):
        from swf_abc_diff.abc import parse_abc
        from swf_abc_diff.diff import _diff_method_records, _extract_class_methods

        b = parse_abc(_build_nested_abc(bytes([0x24, 0x2A, 0x48])))
        a = parse_abc(_build_nested_abc(bytes([0x24, 0x2B, 0x48])))
        diffs = _diff_method_records(
            _extract_class_methods(b)["Hero"],
            _extract_class_methods(a)["Hero"],
            "Hero",
        )
        by_key = {d.key: d.status for d in diffs}
        # nested identity comes from the matched parent, so a rewritten child
        # body is ONE change — not a phantom add+remove pair.
        self.assertEqual(by_key.get("Hero.tick::<nested fn 0>/0"), "changed")
        self.assertEqual(by_key.get("Hero.tick/0"), "unchanged")


class TestCli(TempDirMixin, unittest.TestCase):
    def test_info_and_diff_cli(self):
        from swf_abc_diff.__main__ import main

        abc = _build_minimal_abc()
        p1 = self.tmpdir / "cli_a.swf"
        p2 = self.tmpdir / "cli_b.swf"
        p1.write_bytes(_build_minimal_swf(abc, cws=True))
        p2.write_bytes(_build_minimal_swf(abc, cws=False))  # same ABC, FWS container
        rc = main(["info", str(p1)])
        self.assertEqual(rc, 0)
        out_dir = self.tmpdir / "cli_out"
        rc = main(["diff", str(p1), str(p2), "-o", str(out_dir), "--formats", "text,json"])
        self.assertIn(rc, (0, 1))
        self.assertTrue((out_dir / "diff.txt").exists())
        self.assertTrue((out_dir / "diff.json").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)


class TestAbcLayout(unittest.TestCase):
    """Regression: AVM2 stores all instance_info before all class_info."""

    def test_instance_before_class_layout(self):
        """Two classes: instances must be parsed as a block, then classes."""
        # Build ABC with 2 classes (instance+class pairs written as
        # instance[0], instance[1], class[0], class[1] per spec).
        parts = bytearray()
        parts += struct.pack("<HH", 0, 46)
        parts += _u30(0) + _u30(0) + _u30(0)  # int/uint/double
        parts += _u30(1)  # strings: only implicit ""
        parts += _u30(1)  # ns
        parts += _u30(1)  # nsset
        parts += _u30(1)  # multiname
        parts += _u30(0)  # methods
        parts += _u30(0)  # metadata
        parts += _u30(2)  # class_count = 2

        def instance(name_idx: int, super_idx: int, flags: int, iinit: int) -> bytes:
            b = bytearray()
            b += _u30(name_idx) + _u30(super_idx) + bytes([flags])
            if flags & 0x08:
                b += _u30(1)
            b += _u30(0)  # interfaces
            b += _u30(iinit)
            b += _u30(0)  # trait_count
            return bytes(b)

        def class_info(cinit: int) -> bytes:
            return _u30(cinit) + _u30(0)  # cinit + 0 traits

        # instances first (spec order)
        parts += instance(1, 0, 0x01, 10)
        parts += instance(1, 1, 0x00, 11)
        # then classes
        parts += class_info(20)
        parts += class_info(21)

        parts += _u30(0)  # scripts
        parts += _u30(0)  # bodies

        abc = parse_abc(bytes(parts))
        self.assertEqual(len(abc.instances), 2)
        self.assertEqual(len(abc.classes), 2)
        self.assertEqual(abc.instances[0].iinit, 10)
        self.assertEqual(abc.instances[1].iinit, 11)
        self.assertEqual(abc.classes[0].cinit, 20)
        self.assertEqual(abc.classes[1].cinit, 21)

    def test_option_detail_value_then_kind(self):
        """AVM2 option_detail is { u30 val; u8 kind } — value first."""
        parts = bytearray()
        parts += struct.pack("<HH", 0, 46)
        parts += _u30(0) + _u30(0) + _u30(0)
        parts += _u30(1)  # strings
        parts += _u30(1)  # ns
        parts += _u30(1)  # nsset
        parts += _u30(1)  # multiname
        parts += _u30(1)  # 1 method
        parts += _u30(1) + _u30(0) + _u30(0) + _u30(0)  # 1 param, ret*, param*, name*
        parts += bytes([0x08])  # HAS_OPTIONAL
        parts += _u30(1)  # option_count
        parts += _u30(3) + bytes([0x0B])  # val=3, kind=true (0x0B)
        parts += _u30(0)  # metadata
        parts += _u30(0)  # classes
        parts += _u30(0)  # scripts
        parts += _u30(0)  # bodies
        abc = parse_abc(bytes(parts))
        opt = abc.methods[0].options[0]
        self.assertEqual(opt.val, 3)
        self.assertEqual(opt.kind, 0x0B)
