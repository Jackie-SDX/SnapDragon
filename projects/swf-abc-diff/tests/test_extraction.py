"""Regression tests for SWF extraction / decompression safety.

Covers the defects found in the independent audit of the extraction path:

* ``_safe_zlib_decompress`` mis-tracked the input position when
  ``decompressobj.unconsumed_tail`` was non-empty (it recomputed the position
  from the length of the *whole* buffer), which skipped input and surfaced as
  ``zlib.error: invalid block type`` on legitimate files.
* Malformed / decoy SWF signatures inside a container crashed the candidate
  scan with a raw ``zlib.error`` instead of a controlled ``SwfError``.
* Extraction did not respect declared lengths or structural validation.

Tests are self-contained: they build their own inputs in temporary
directories and never depend on a pre-existing path.
"""

from __future__ import annotations

import random
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

PKG_PARENT = Path(__file__).resolve().parents[1]
if str(PKG_PARENT) not in sys.path:
    sys.path.insert(0, str(PKG_PARENT))

try:  # works under `python3 -m unittest tests.test_...` and under discover
    from tests.test_swf_abc_diff import _build_minimal_abc, _build_minimal_swf
except ImportError:  # pragma: no cover
    from test_swf_abc_diff import _build_minimal_abc, _build_minimal_swf  # type: ignore

from swf_abc_diff import swf as swf_mod  # noqa: E402
from swf_abc_diff.__main__ import main  # noqa: E402
from swf_abc_diff.swf import (  # noqa: E402
    SwfError,
    _find_swf_in_bytes,
    _safe_zlib_decompress,
    _validate_swf_candidate,
    _zlib_stream,
    load_swf,
    validate_swf_payload,
)


def _tag(code: int, data: bytes) -> bytes:
    if len(data) < 0x3F:
        return struct.pack("<H", (code << 6) | len(data)) + data
    return struct.pack("<H", (code << 6) | 0x3F) + struct.pack("<I", len(data)) + data


def _frame_header() -> bytes:
    rect = bytes([0x08, 0x00])  # nbits=1, all zero
    return rect + struct.pack("<H", 0x0C00) + struct.pack("<H", 1)


def _swf_body(payload_tags: bytes) -> bytes:
    return _frame_header() + payload_tags


def _make_fws(body: bytes, version: int = 10) -> bytes:
    return b"FWS" + bytes([version]) + struct.pack("<I", 8 + len(body)) + body


def _make_cws(body: bytes, version: int = 10) -> bytes:
    return b"CWS" + bytes([version]) + struct.pack("<I", 8 + len(body)) + zlib.compress(body)


def _big_body(total: int, seed: int = 7) -> bytes:
    """Frame header + incompressible padding tags + End, >= ``total`` bytes."""
    rng = random.Random(seed)
    out = bytearray(_frame_header())
    while len(out) < total:
        chunk = rng.randbytes(60000)
        out += _tag(87, chunk)  # DefineBinaryData-shaped padding
    out += _tag(0, b"")
    return bytes(out)


class TempDirMixin:
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()  # type: ignore[misc]
        cls._tmpdir = tempfile.TemporaryDirectory(prefix="swf-abc-diff-ext-")
        cls.tmpdir = Path(cls._tmpdir.name)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmpdir.cleanup()
        super().tearDownClass()  # type: ignore[misc]


class TestZlibSafety(unittest.TestCase):
    def test_multi_chunk_input_position_tracking(self):
        """Regression: unconsumed_tail must advance from the *fed* chunk.

        The old implementation set ``pos = len(buffer) - len(unconsumed_tail)``
        which is wrong as soon as ``pos != 0``: it silently skipped input and
        later fed mid-stream bytes to the decoder (``invalid block type``).
        A tiny MAX_ZLIB_WINDOW forces a non-empty unconsumed_tail on every
        call while the input spans several decompression chunks.
        """
        rng = random.Random(1234)
        payload = rng.randbytes(3 * (1 << 20) + 12345)  # incompressible
        compressed = zlib.compress(payload, 6)
        self.assertGreater(
            len(compressed), swf_mod.DECOMPRESS_CHUNK, "input must span >1 chunk"
        )

        original_window = swf_mod.MAX_ZLIB_WINDOW
        swf_mod.MAX_ZLIB_WINDOW = 8192  # force unconsumed_tail on every call
        try:
            out, consumed, eof = _zlib_stream(compressed, max_output=1 << 24)
        finally:
            swf_mod.MAX_ZLIB_WINDOW = original_window

        self.assertEqual(out, payload)
        self.assertEqual(consumed, len(compressed))
        self.assertTrue(eof)

    def test_garbage_raises_swf_error_not_zlib_error(self):
        """The audit failure: zlib.error escaped the decompressor."""
        garbage = b"\x78\x9c\xde\xad\xbe\xef" * 16
        with self.assertRaises(SwfError):
            _safe_zlib_decompress(garbage)
        with self.assertRaises(SwfError):
            _safe_zlib_decompress(b"")

    def test_output_limit_enforced(self):
        body = b"\x00" * (4 << 20)  # 4 MiB of zeros (compresses ~1000:1)
        compressed = zlib.compress(body, 9)
        with self.assertRaises(SwfError) as ctx:
            _safe_zlib_decompress(compressed, max_output=1 << 20)
        self.assertIn("exceeds limit", str(ctx.exception))

    def test_truncated_stream_rejected(self):
        body = b"hello world" * 1000
        compressed = zlib.compress(body)
        with self.assertRaises(SwfError) as ctx:
            _safe_zlib_decompress(compressed[: len(compressed) // 2])
        self.assertIn("truncated", str(ctx.exception))
        # ...unless the caller explicitly allows it
        out, _consumed, eof = _zlib_stream(
            compressed[: len(compressed) // 2], allow_truncated=True
        )
        self.assertTrue(len(out) > 0)
        self.assertFalse(eof)

    def test_allow_truncated_empty_input(self):
        with self.assertRaises(SwfError):
            _safe_zlib_decompress(b"", allow_truncated=True)


class TestLargeSwf(unittest.TestCase):
    def test_cws_body_larger_than_decompress_chunk(self):
        """A compressed SWF whose body exceeds the streaming chunk size."""
        body = _big_body(3 * (1 << 20) + 999)  # ~3 MiB
        cws = _make_cws(body)
        self.assertGreater(len(cws) - 8, 0)

        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "big.swf"
            p.write_bytes(cws)
            parsed = load_swf(p)

        self.assertEqual(parsed.signature, "CWS")
        self.assertEqual(parsed.file_length, 8 + len(body))
        self.assertFalse(parsed.truncated_tags)
        # Round-trip: decompressing again must reproduce the body exactly.
        again = _safe_zlib_decompress(cws[8:], max_output=len(body) + (1 << 20))
        self.assertEqual(again, body)


class TestCandidateScan(unittest.TestCase):
    def test_empty_and_tiny_inputs(self):
        with self.assertRaises(SwfError):
            _find_swf_in_bytes(b"")
        with self.assertRaises(SwfError):
            _find_swf_in_bytes(b"FW")

    def test_decoy_cws_signature_does_not_crash_scan(self):
        """Regression: a bogus CWS header raised zlib.error and aborted the scan."""
        real = _make_fws(_swf_body(_tag(82, struct.pack("<I", 0) + b"\x00" + _build_minimal_abc())))
        decoy = b"CWS" + bytes([10]) + struct.pack("<I", 4096) + b"\xde\xad\xbe\xef" * 32
        container = b"MZ" + b"\x00" * 512 + decoy + b"\x00" * 100 + real + b"\x00" * 64

        # Candidate validation must fail closed, not raise.
        self.assertIsNone(_validate_swf_candidate(container, 2 + 512, b"CWS", strict=True))
        off, sig = _find_swf_in_bytes(container)
        self.assertEqual(sig, "FWS")
        self.assertEqual(container[off : off + len(real)], real)

    def test_valid_swf_found_after_invalid_candidates(self):
        """Later valid SWF must still be discovered after several bad hits."""
        real = _make_fws(_swf_body(_tag(82, struct.pack("<I", 0) + b"\x00" + _build_minimal_abc())))
        parts = [
            b"CWS" + bytes([99]) + struct.pack("<I", 16) + b"\x01\x02\x03\x04",  # bad version? no: 99 > 50
            b"CWS" + bytes([10]) + struct.pack("<I", 0x7FFFFFFF) + b"\xff\xff\xff\xff",  # bad zlib + huge length
            b"FWS" + bytes([77]) + struct.pack("<I", 100),  # implausible version
            b"FWS" + bytes([10]) + struct.pack("<I", 9),  # length too small for a frame header
        ]
        blob = b"\x00" * 333
        for i, decoy in enumerate(parts):
            blob += decoy + bytes([i]) * 17
        blob += real + b"\x00" * 32

        off, sig = _find_swf_in_bytes(blob)
        self.assertEqual(sig, "FWS")
        self.assertEqual(blob[off : off + len(real)], real)

    def test_no_swf_raises(self):
        with self.assertRaises(SwfError):
            _find_swf_in_bytes(b"A" * 4096)


class TestValidatePayload(unittest.TestCase):
    def test_valid_fws_and_cws(self):
        # Valid SWFs must terminate with an End tag (0) per spec.
        body = _swf_body(
            _tag(82, struct.pack("<I", 0) + b"\x00" + _build_minimal_abc())
            + _tag(0, b"")
        )
        for payload in (_make_fws(body), _make_cws(body)):
            sig, flen, end = validate_swf_payload(payload)
            self.assertIn(sig, ("FWS", "CWS"))
            self.assertEqual(flen, len(payload) if sig == "FWS" else 8 + len(body))
            self.assertTrue(end)

    def test_rejects_garbage(self):
        for bad in (b"", b"FWS", b"FWS\x10\x00\x00\x00\x00", b"XXXX" + b"\x00" * 32,
                    b"CWS\x0a" + struct.pack("<I", 100) + b"\xff\xff\xff\xff"):
            with self.assertRaises(SwfError, msg=repr(bad)):
                validate_swf_payload(bad)

    def test_rejects_truncated_tag_stream(self):
        body = _frame_header() + struct.pack("<H", (87 << 6) | 0x3F) + struct.pack("<I", 5000) + b"abc"
        payload = _make_fws(body)
        with self.assertRaises(SwfError):
            validate_swf_payload(payload)


class TestExtractCli(TempDirMixin, unittest.TestCase):
    def test_extract_fws_is_byte_identical(self):
        abc = _build_minimal_abc()
        swf = _build_minimal_swf(abc, cws=False)
        exe = self.tmpdir / "proj with spaces.exe"
        exe.write_bytes(b"MZ" + b"\x90" * 4096 + swf + b"\x00" * 16)

        out = self.tmpdir / "out dir" / "extracted.swf"
        rc = main(["extract-swf", str(exe), "-o", str(out)])
        self.assertEqual(rc, 0)
        self.assertEqual(out.read_bytes(), swf)

        # Round-trips through the loader with the same ABC content.
        parsed = load_swf(out)
        blocks = parsed.doabc_blocks()
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0].abc_bytes, abc)

    def test_extract_cws_normalises_to_fws_and_respects_length(self):
        abc = _build_minimal_abc()
        cws = _build_minimal_swf(abc, cws=True)
        src = self.tmpdir / "container.swf"
        src.write_bytes(b"PAD" * 100 + cws)
        out = self.tmpdir / "norm.swf"
        rc = main(["extract-swf", str(src), "-o", str(out)])
        self.assertEqual(rc, 0)
        data = out.read_bytes()
        self.assertTrue(data.startswith(b"FWS"))
        (declared,) = struct.unpack_from("<I", data, 4)
        self.assertEqual(declared, len(data))
        # Expected FWS = header + same decompressed body
        body = zlib.decompress(cws[8:])
        self.assertEqual(data, b"FWS" + cws[3:8] + body)

    def test_extract_reports_errors_as_exit_2(self):
        junk = self.tmpdir / "not a swf.bin"
        junk.write_bytes(b"\x00" * 4096)
        rc = main(["extract-swf", str(junk), "-o", str(self.tmpdir / "x.swf")])
        self.assertEqual(rc, 2)

        missing = self.tmpdir / "missing file.exe"
        rc = main(["extract-swf", str(missing)])
        self.assertEqual(rc, 2)

    def test_extract_rejects_decoy_without_hiding_valid_payload(self):
        real = _build_minimal_swf(_build_minimal_abc(), cws=False)
        decoy = b"CWS" + bytes([10]) + struct.pack("<I", 4096) + b"\x00\x01\x02\x03" * 64
        container = self.tmpdir / "decoy container.exe"
        container.write_bytes(decoy + b"\x00" * 64 + real)
        out = self.tmpdir / "decoy out.swf"
        rc = main(["extract-swf", str(container), "-o", str(out)])
        self.assertEqual(rc, 0)
        self.assertEqual(out.read_bytes(), real)

    def test_load_sws_cws_garbage_is_controlled_error(self):
        """A file *named* .swf starting with CWS must fail as SwfError."""
        bad = self.tmpdir / "garbage.swf"
        bad.write_bytes(b"CWS" + bytes([10]) + struct.pack("<I", 64) + b"\xde\xad\xbe\xef" * 8)
        with self.assertRaises(SwfError):
            load_swf(bad)


def _make_zws(body: bytes, version: int = 13) -> bytes:
    """Build a minimal ZWS (LZMA) SWF payload."""
    import lzma

    # FORMAT_ALONE output = props(5) + uncomp_size(8) + data.
    # The size field may be 0xFFFFFFFFFFFFFFFF (unknown); SWF stores the
    # real declared length in its own header, so we re-anchor it there.
    compressed = lzma.compress(body, format=lzma.FORMAT_ALONE, filters=[
        {"id": lzma.FILTER_LZMA1, "dict_size": 1 << 16}
    ])
    props, rest = compressed[:5], compressed[5:]
    lzma_data = rest[8:]  # skip the (possibly unknown) size field
    flen = 8 + len(body)
    return (
        b"ZWS"
        + bytes([version])
        + struct.pack("<I", flen)
        + struct.pack("<I", len(lzma_data))
        + props
        + lzma_data
    )


class TestZwsExtraction(unittest.TestCase):
    """ZWS must decompress via LZMADecompressor (lzma.decompress has no
    max_length kwarg on all supported builds — TypeError used to reject
    every ZWS candidate during scanning)."""

    def test_safe_zws_decompress_roundtrip(self):
        from swf_abc_diff.swf import _safe_zws_decompress

        body = _swf_body(_tag(0, b""))
        zws = _make_zws(body)
        out = _safe_zws_decompress(zws, 0, 8 + len(body))
        self.assertEqual(out, body)

    def test_zws_candidate_validated_in_scan(self):
        from swf_abc_diff.swf import _find_swf_in_bytes

        body = _swf_body(_tag(82, struct.pack("<I", 0) + b"\x00" + _build_minimal_abc()))
        zws = _make_zws(body)
        # Embed in a container with junk before it (projector-like)
        container = b"\x00" * 64 + zws
        off, sig = _find_swf_in_bytes(container)
        self.assertEqual(sig, "ZWS")
        self.assertEqual(off, 64)

    def test_zws_load_swf(self):
        body = _swf_body(_tag(82, struct.pack("<I", 0) + b"\x00" + _build_minimal_abc()))
        zws = _make_zws(body)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "t.swf"
            p.write_bytes(zws)
            swf = load_swf(p)
        self.assertEqual(swf.signature, "ZWS")
        self.assertEqual(swf.file_length, 8 + len(body))

    def test_truncated_zws_raises_swf_error(self):
        from swf_abc_diff.swf import _safe_zws_decompress

        body = _swf_body(_tag(0, b""))
        zws = _make_zws(body)
        with self.assertRaises(SwfError):
            _safe_zws_decompress(zws[: len(zws) // 2], 0, 8 + len(body))

    def test_garbage_zws_header_raises_swf_error(self):
        from swf_abc_diff.swf import _safe_zws_decompress

        # Invalid LZMA properties byte (lc/lp/pb must satisfy lc+lp<=4).
        garbage = b"ZWS" + bytes([13]) + struct.pack("<I", 100) + b"\xff" * 64
        with self.assertRaises(SwfError):
            _safe_zws_decompress(garbage, 0, 100)


class TestLargeCandidateCap(unittest.TestCase):
    """CANDIDATE_MAX_UNCOMPRESSED must admit real HF CWS bodies >128 MiB."""

    def test_candidate_limit_admits_145mb_declared_body(self):
        from swf_abc_diff.swf import _candidate_decompress_limit

        # Real case: HFEv0.7 BD Skin embeds a 145,437,068-byte CWS body.
        declared_body = 145_437_068
        flen = declared_body + 8
        limit = _candidate_decompress_limit(flen)
        self.assertGreaterEqual(limit, declared_body)

    def test_candidate_limit_still_bounded_by_global_cap(self):
        from swf_abc_diff.swf import MAX_UNCOMPRESSED, _candidate_decompress_limit

        # Hostile header claiming more than the global cap is still capped.
        limit = _candidate_decompress_limit(MAX_UNCOMPRESSED + 8 + 1_000_000)
        self.assertLessEqual(limit, MAX_UNCOMPRESSED)


if __name__ == "__main__":  # pragma: no cover
    unittest.main(verbosity=2)
