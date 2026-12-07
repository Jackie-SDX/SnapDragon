"""SWF container parser: FWS/CWS/ZWS headers, tag stream, DoABC extraction.

Supports:
  * uncompressed FWS
  * zlib-compressed CWS (Flash standard)
  * lzma-compressed ZWS (SWF 13+)
  * Flash projector EXE with an appended/embedded SWF (HF PC HFv0.7+.exe)
"""

from __future__ import annotations

import hashlib
import lzma
import struct
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

# Tag codes of interest
TAG_END = 0
TAG_SHOW_FRAME = 1
TAG_FILE_ATTRIBUTES = 69
TAG_SYMBOL_CLASS = 76
TAG_METADATA = 77
TAG_DO_ABC_LEGACY = 72  # undocumented DoABC (ABC only, no name/flags)
TAG_DO_ABC = 82  # documented DoABC
TAG_ENABLE_DEBUGGER = 58
TAG_ENABLE_DEBUGGER2 = 64
TAG_SCRIPT_LIMITS = 65
TAG_DEFINE_BINARY_DATA = 87

TAG_NAMES: Dict[int, str] = {
    0: "End",
    1: "ShowFrame",
    2: "DefineShape",
    4: "PlaceObject",
    5: "RemoveObject",
    6: "DefineBits",
    7: "DefineButton",
    8: "JPEGTables",
    9: "SetBackgroundColor",
    10: "DefineFont",
    11: "DefineText",
    12: "DoAction",
    13: "DefineFontInfo",
    14: "DefineSound",
    15: "StartSound",
    17: "DefineButtonSound",
    18: "SoundStreamHead",
    19: "SoundStreamBlock",
    20: "DefineBitsLossless",
    21: "DefineBitsJPEG2",
    22: "DefineShape2",
    23: "DefineButtonCxform",
    24: "Protect",
    26: "PlaceObject2",
    28: "RemoveObject2",
    29: "DefineShape3",
    32: "DefineShape4",
    33: "DefineText2",
    34: "DefineButton2",
    35: "DefineBitsJPEG3",
    36: "DefineBitsLossless2",
    37: "DefineEditText",
    39: "DefineSprite",
    43: "FrameLabel",
    45: "SoundStreamHead2",
    46: "DefineMorphShape",
    48: "DefineFont2",
    56: "ExportAssets",
    57: "ImportAssets",
    58: "EnableDebugger",
    59: "DoInitAction",
    60: "DefineVideoStream",
    61: "VideoFrame",
    62: "DefineFontInfo2",
    64: "EnableDebugger2",
    65: "ScriptLimits",
    69: "FileAttributes",
    70: "PlaceObject3",
    71: "ImportAssets2",
    72: "DoABCDefine",  # legacy / undocumented
    73: "DefineFontAlignZones",
    74: "CSMTextSettings",
    75: "DefineFont3",
    76: "SymbolClass",
    77: "Metadata",
    78: "DefineScalingGrid",
    82: "DoABC",
    83: "DefineShape4",
    84: "DefineMorphShape2",
    86: "DefineSceneAndFrameData",
    87: "DefineBinaryData",
    88: "DefineFontName",
    89: "StartSound2",
    90: "DefineBitsJPEG4",
    91: "DefineFont4",
}


class SwfError(Exception):
    """Raised when a file cannot be parsed as SWF."""


# Safety caps for malformed / hostile inputs
MAX_UNCOMPRESSED = 512 * 1024 * 1024  # 512 MiB body cap
MAX_ZLIB_WINDOW = 1 << 24  # zlib decompressobj max_length chunks
DECOMPRESS_CHUNK = 1 << 20  # input bytes fed per decompress() call
LENGTH_SLACK = 1 << 20  # tolerated overshoot past a declared SWF length
# Candidate-scan limits (applied while searching a container for SWF payloads)
# Real HF projector builds embed CWS bodies well above 128 MiB (e.g. 145 MB),
# so the per-candidate cap must match the global MAX_UNCOMPRESSED bound.
# Hostile inputs are still constrained by the declared-length check
# (flen <= MAX_UNCOMPRESSED + 8) and the cheap stage-one probe below.
CANDIDATE_MAX_UNCOMPRESSED = MAX_UNCOMPRESSED
CANDIDATE_STAGE_ONE = 1 << 20  # cheap first-stage decompression probe
MAX_CANDIDATE_POSITIONS = 100_000  # signature positions examined per scan


@dataclass
class SwfTag:
    code: int
    offset: int  # offset of RECORDHEADER in decompressed stream
    data: bytes
    truncated: bool = False  # true if declared length ran past end of stream

    @property
    def name(self) -> str:
        return TAG_NAMES.get(self.code, f"Tag{self.code}")

    @property
    def content_sha256(self) -> str:
        return hashlib.sha256(self.data).hexdigest()


@dataclass
class DoAbcBlock:
    index: int
    tag_code: int
    tag_offset: int
    flags: int
    name: str
    abc_bytes: bytes
    abc_sha256: str
    tag_truncated: bool = False  # DoABC tag itself was cut short

    @property
    def lazy(self) -> bool:
        return bool(self.flags & 1)


@dataclass
class SwfFile:
    path: Path
    signature: str  # FWS | CWS | ZWS | PE+SWF
    version: int
    file_length: int  # declared uncompressed length
    frame_size: Tuple[int, int, int, int]  # RECT as bits: xmin,xmax,ymin,ymax in twips
    frame_rate: float
    frame_count: int
    tags: List[SwfTag] = field(default_factory=list)
    source_kind: str = "swf"  # swf | projector | raw
    compressed_size: int = 0
    uncompressed_size: int = 0
    sha256: str = ""
    # Integrity / completeness
    swf_offset: int = 0  # offset of SWF signature within original file (0 if pure SWF)
    truncated_tags: bool = False  # tag stream ended mid-tag
    declared_length_mismatch: bool = False
    notes: List[str] = field(default_factory=list)

    @property
    def tag_histogram(self) -> Dict[int, int]:
        hist: Dict[int, int] = {}
        for t in self.tags:
            hist[t.code] = hist.get(t.code, 0) + 1
        return hist

    def tag_sequence(self) -> List[Tuple[int, int, str]]:
        """(code, len, content_sha) per tag — for content-level tag diffs."""
        return [(t.code, len(t.data), t.content_sha256) for t in self.tags]

    def doabc_blocks(self) -> List[DoAbcBlock]:
        blocks: List[DoAbcBlock] = []
        idx = 0
        for t in self.tags:
            if t.code == TAG_DO_ABC:
                if len(t.data) < 4:
                    continue
                flags = struct.unpack_from("<I", t.data, 0)[0]
                # null-terminated name
                end = t.data.find(b"\x00", 4)
                if end < 0:
                    name = ""
                    abc = t.data[4:]
                else:
                    name = t.data[4:end].decode("utf-8", errors="replace")
                    abc = t.data[end + 1 :]
                blocks.append(
                    DoAbcBlock(
                        index=idx,
                        tag_code=t.code,
                        tag_offset=t.offset,
                        flags=flags,
                        name=name,
                        abc_bytes=abc,
                        abc_sha256=hashlib.sha256(abc).hexdigest(),
                        tag_truncated=t.truncated,
                    )
                )
                idx += 1
            elif t.code == TAG_DO_ABC_LEGACY:
                # Undocumented: pure ABC payload, no flags/name
                blocks.append(
                    DoAbcBlock(
                        index=idx,
                        tag_code=t.code,
                        tag_offset=t.offset,
                        flags=0,
                        name="",
                        abc_bytes=t.data,
                        abc_sha256=hashlib.sha256(t.data).hexdigest(),
                        tag_truncated=t.truncated,
                    )
                )
                idx += 1
        return blocks

    def symbol_class_map(self) -> Dict[int, str]:
        """Parse SymbolClass (tag 76) into {characterId: className}."""
        result: Dict[int, str] = {}
        for t in self.tags:
            if t.code != TAG_SYMBOL_CLASS:
                continue
            if len(t.data) < 2:
                continue
            (count,) = struct.unpack_from("<H", t.data, 0)
            pos = 2
            for _ in range(count):
                if pos + 2 > len(t.data):
                    break
                (char_id,) = struct.unpack_from("<H", t.data, pos)
                pos += 2
                end = t.data.find(b"\x00", pos)
                if end < 0:
                    break
                name = t.data[pos:end].decode("utf-8", errors="replace")
                pos = end + 1
                result[char_id] = name
        return result


def _read_u30(buf: bytes, pos: int) -> Tuple[int, int]:
    result = 0
    shift = 0
    while True:
        if pos >= len(buf):
            raise SwfError("truncated u30")
        b = buf[pos]
        pos += 1
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            break
        shift += 7
        if shift > 35:
            raise SwfError("u30 too long")
    return result, pos


def _parse_rect(buf: bytes, pos: int) -> Tuple[Tuple[int, int, int, int], int]:
    """Parse a RECT; return ((xmin,xmax,ymin,ymax) in twips, new_pos)."""
    if pos >= len(buf):
        raise SwfError("truncated RECT")
    nbits = buf[pos] >> 3
    total_bits = 5 + nbits * 4
    total_bytes = (total_bits + 7) // 8
    if pos + total_bytes > len(buf):
        raise SwfError("truncated RECT body")
    # Unpack bit fields
    bit_pos = pos * 8 + 5
    values = []
    for _ in range(4):
        val = 0
        for _b in range(nbits):
            byte_i = bit_pos // 8
            bit_i = 7 - (bit_pos % 8)
            bit = (buf[byte_i] >> bit_i) & 1
            val = (val << 1) | bit
            bit_pos += 1
        # sign-extend
        if nbits and (val & (1 << (nbits - 1))):
            val -= 1 << nbits
        values.append(val)
    return (values[0], values[1], values[2], values[3]), pos + total_bytes


def _parse_frame_header(body: bytes) -> Optional[Tuple[float, int, int]]:
    """Parse RECT + frame header from a decompressed SWF body.

    Returns (frame_rate, frame_count, pos_after) or None when malformed.
    Never raises.
    """
    try:
        if len(body) < 6:
            return None
        nbits = body[0] >> 3
        if nbits > 31:
            return None
        total_bytes = (5 + nbits * 4 + 7) // 8
        if total_bytes > len(body):
            return None
        pos = total_bytes
        if pos + 4 > len(body):
            return None
        fr_raw = struct.unpack_from("<H", body, pos)[0]
        frame_rate = fr_raw / 256.0
        frame_count = struct.unpack_from("<H", body, pos + 2)[0]
        if not (0.0 < frame_rate <= 1000.0) or frame_count > 1_000_000:
            return None
        return frame_rate, frame_count, pos + 4
    except struct.error:
        return None


def _walk_tags(body: bytes, pos: int) -> Tuple[int, int, bool, bool]:
    """Walk the tag stream starting at pos.

    Returns (tag_count, doabc_count, end_reached, truncated). Never raises.
    """
    tags = 0
    doabc = 0
    end = False
    truncated = False
    while pos + 2 <= len(body):
        rec = struct.unpack_from("<H", body, pos)[0]
        tag_code = rec >> 6
        short_len = rec & 0x3F
        if short_len == 0x3F:
            if pos + 6 > len(body):
                truncated = True
                break
            data_len = struct.unpack_from("<I", body, pos + 2)[0]
            hdr_len = 6
        else:
            data_len = short_len
            hdr_len = 2
        if pos + hdr_len + data_len > len(body):
            truncated = True
            break
        tags += 1
        if tag_code in (TAG_DO_ABC, TAG_DO_ABC_LEGACY):
            doabc += 1
        pos += hdr_len + data_len
        if tag_code == TAG_END:
            end = True
            break
    return tags, doabc, end, truncated


class _DecompressLimit(SwfError):
    """Raised when decompression would exceed the configured output cap.

    Distinguishes "this stream produces more output than allowed" from a
    genuinely malformed stream, so candidate scanning can fall back cleanly.
    """


def _zlib_stream(
    raw: bytes, *, max_output: int = MAX_UNCOMPRESSED, allow_truncated: bool = False
) -> Tuple[bytes, int, bool]:
    """Streaming zlib decompression with correct input-position tracking.

    Returns ``(output, input_consumed, end_of_stream_reached)``.

    Correctness rules (the previous implementation violated several):

    * ``decompressobj.unconsumed_tail`` is always a suffix of the byte string
      passed to *that* ``decompress()`` call — input the decoder could not
      consume because ``max_length`` was reached.  The cursor therefore
      advances by ``len(fed) - len(unconsumed_tail)``.  Measuring the tail
      against the whole remaining buffer (as the old code did) recomputes the
      position from the wrong base and silently skips input, which surfaces as
      spurious "invalid block type" errors on legitimate files.
    * ``unused_data`` is input *after* the zlib stream ended; it must never be
      fed back into the same stream.
    * Every malformed-input failure surfaces as :class:`SwfError` — raw
      ``zlib.error`` never escapes, so an invalid candidate cannot crash a
      candidate scan.
    * Output is hard-capped by ``max_output`` so a hostile stream cannot
      decompress without bound.
    """
    if not raw:
        raise SwfError("empty compressed stream")
    if max_output <= 0:
        raise SwfError("decompression limit must be positive")
    d = zlib.decompressobj()
    out = bytearray()
    pos = 0
    total = len(raw)
    try:
        while pos < total and not d.eof:
            take = min(DECOMPRESS_CHUNK, total - pos)
            budget = max_output - len(out)
            if budget <= 0:
                raise _DecompressLimit(
                    f"uncompressed output exceeds limit ({max_output} bytes)"
                )
            fed = raw[pos : pos + take]
            piece = d.decompress(fed, min(budget, MAX_ZLIB_WINDOW))
            if piece:
                out += piece
            consumed = take - len(d.unconsumed_tail)
            if consumed <= 0:
                # No input consumed and no stream end: would spin forever.
                raise SwfError("zlib decompression made no progress")
            pos += consumed
    except _DecompressLimit:
        raise
    except zlib.error as e:
        raise SwfError(f"invalid zlib stream: {e}") from e
    if len(out) > max_output:
        raise _DecompressLimit(
            f"uncompressed output exceeds limit ({max_output} bytes)"
        )
    if not d.eof and not allow_truncated:
        raise SwfError("truncated zlib stream (no end-of-stream marker)")
    return bytes(out), pos, d.eof


def _safe_zlib_decompress(
    raw: bytes, *, max_output: int = MAX_UNCOMPRESSED, allow_truncated: bool = False
) -> bytes:
    """Decompress a CWS body under a hard size cap; raise SwfError on any defect."""
    out, _consumed, _eof = _zlib_stream(
        raw, max_output=max_output, allow_truncated=allow_truncated
    )
    return out


def _candidate_decompress_limit(flen: int) -> int:
    """Output cap when decompressing a *candidate* CWS body inside a container.

    Respects the declared SWF length (+ slack) but is additionally capped so a
    hostile header claiming a huge length cannot force unbounded work while
    scanning for candidates.
    """
    declared = max(flen - 8, 0) + LENGTH_SLACK
    return min(MAX_UNCOMPRESSED, CANDIDATE_MAX_UNCOMPRESSED, declared)


def _validate_swf_candidate(
    data: bytes, off: int, sig: bytes, *, strict: bool = True
) -> Optional[Tuple[float, str]]:
    """Score a potential SWF at ``data[off:]``. Returns ``(score, signature)`` or None.

    Never raises: malformed / decoy candidates fail validation so the caller can
    keep scanning and still find a genuine SWF that occurs later in the file.

    Validation requires a sane header, a successfully extracted body (under
    declared-length limits), a plausible frame header, and a tag stream with at
    least one tag.  ``strict=True`` additionally enforces container length
    agreement (projector trailer tolerance for FWS, size tolerance for CWS) and
    tolerates a stream that simply runs out of data; the relaxed tier requires a
    structurally closed tag stream instead.
    """
    try:
        return _validate_swf_candidate_inner(data, off, sig, strict=strict)
    except Exception:  # noqa: BLE001 — a candidate scan must never crash
        return None


def _validate_swf_candidate_inner(
    data: bytes, off: int, sig: bytes, *, strict: bool
) -> Optional[Tuple[float, str]]:
    if off + 8 > len(data):
        return None
    ver = data[off + 3]
    if not (1 <= ver <= 50):
        return None
    (flen,) = struct.unpack_from("<I", data, off + 4)
    if flen < 8 or flen > MAX_UNCOMPRESSED + 8:
        return None
    remaining = len(data) - off
    stream_consumed = 0

    if sig == b"FWS":
        if flen > remaining:
            return None
        if strict and remaining - flen > 65536:
            # Real projector layouts end at (or near) the declared size.
            return None
        body = data[off + 8 : off + flen]
    elif sig == b"CWS":
        limit = _candidate_decompress_limit(flen)
        # Stage 1: cheap probe bounded to CANDIDATE_STAGE_ONE bytes. Genuine
        # garbage dies here immediately (bad block type / truncated stream)
        # instead of attempting a full decompression per signature hit.
        try:
            body, stream_consumed, _eof = _zlib_stream(
                data[off + 8 :],
                max_output=min(limit, CANDIDATE_STAGE_ONE),
                allow_truncated=False,
            )
        except _DecompressLimit:
            body, stream_consumed, _eof = _zlib_stream(
                data[off + 8 :], max_output=limit, allow_truncated=False
            )
        except SwfError:
            return None
        if flen - 8 <= len(body):
            body = body[: flen - 8]
        elif strict:
            return None
    elif sig == b"ZWS":
        body = _safe_zws_decompress(data, off, flen)
        body = body[: flen - 8] if flen - 8 <= len(body) else body
    else:
        return None

    if len(body) < 8:
        return None

    hdr = _parse_frame_header(body)
    if hdr is None:
        return None
    _frame_rate, _frame_count, pos = hdr

    tags, doabc, end, truncated = _walk_tags(body, pos)
    if tags == 0:
        return None
    if strict:
        if truncated and not end:
            return None
    else:
        if truncated or not end:
            return None

    score = 0.0
    if end:
        score += 100.0
    score += min(doabc, 8) * 25.0
    score += min(tags, 500) * 0.05
    score += min(len(body), 40_000_000) / 1_000_000.0
    if sig == b"FWS" and remaining - flen <= 16:
        score += 40.0  # exact fit → almost certainly the real payload
    if sig == b"CWS" and off + 8 + stream_consumed >= len(data) - 16:
        score += 40.0  # compressed stream ends at EOF (projector layout)
    if sig == b"ZWS" and remaining - flen <= 16:
        score += 40.0
    if not end and doabc == 0 and tags < 3:
        score -= 50.0
    if not strict:
        score -= 25.0  # relaxed matches rank below strict ones
    return score, sig.decode("ascii")


def _safe_zws_decompress(raw: bytes, offset: int, flen: int) -> bytes:
    """Decompress ZWS (LZMA) body with a hard output cap.

    Uses ``lzma.LZMADecompressor`` (streaming) rather than
    ``lzma.decompress(..., max_length=...)``: the latter keyword is not
    available on all supported Python builds and raised ``TypeError``,
    which escaped the ``LZMAError`` handlers and caused every ZWS
    candidate to be rejected during scanning.
    """
    if offset + 17 > len(raw):
        raise SwfError("truncated ZWS header")
    comp_len = struct.unpack_from("<I", raw, offset + 8)[0]
    props = raw[offset + 12 : offset + 17]
    if comp_len <= 0 or offset + 17 + comp_len > len(raw) + 16:
        # tolerate slight overrun by taking what's available
        lzma_data = raw[offset + 17 :]
        if len(lzma_data) < 1:
            raise SwfError("truncated ZWS data")
    else:
        lzma_data = raw[offset + 17 : offset + 17 + comp_len]
    uncomp_size = flen - 8
    if uncomp_size <= 0 or uncomp_size > MAX_UNCOMPRESSED:
        raise SwfError(f"ZWS declared size invalid: {uncomp_size}")
    alone = props + struct.pack("<Q", uncomp_size) + lzma_data
    try:
        d = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE)
        body = d.decompress(alone, max_length=MAX_UNCOMPRESSED)
    except (lzma.LZMAError, EOFError, ValueError, TypeError, OSError) as e:
        raise SwfError(f"ZWS lzma error: {e}") from e
    if len(body) > MAX_UNCOMPRESSED:
        raise SwfError("ZWS uncompressed exceeds cap")
    if not d.eof and len(body) < uncomp_size:
        # Hit the cap before the declared size, or stream ended early.
        if len(body) >= MAX_UNCOMPRESSED:
            raise SwfError("ZWS uncompressed exceeds cap")
        raise SwfError(
            f"truncated ZWS stream: got {len(body)} of {uncomp_size} bytes"
        )
    return body


def _find_swf_in_bytes(data: bytes) -> Tuple[int, str]:
    """Locate the most plausible FWS/CWS/ZWS payload. Returns ``(offset, signature)``.

    Every candidate is *validated* (header, declared length, frame header, tag
    stream) instead of taking the first signature match — PE projectors contain
    many false FWS/CWS hits, and a decoy or malformed candidate must neither
    crash the scan nor hide a genuine SWF that occurs later in the file.

    Two tiers:
      1. strict validation (container length agreement enforced);
      2. relaxed validation (length agreement waived, structurally closed tag
         stream required) — used only when no strict candidate exists.

    The number of signature positions examined is capped so a hostile file
    full of signature look-alikes cannot make the scan unbounded.
    """
    strict_hits: List[Tuple[float, int, str]] = []
    relaxed_hits: List[Tuple[float, int, str]] = []
    positions = 0
    budget_exhausted = False
    for sig in (b"FWS", b"CWS", b"ZWS"):
        start = 0
        while True:
            off = data.find(sig, start)
            if off < 0:
                break
            start = off + 1
            positions += 1
            if positions > MAX_CANDIDATE_POSITIONS:
                budget_exhausted = True
                break
            result = _validate_swf_candidate(data, off, sig, strict=True)
            if result is not None:
                strict_hits.append((result[0], off, result[1]))
                continue
            if not relaxed_hits:
                result = _validate_swf_candidate(data, off, sig, strict=False)
                if result is not None:
                    relaxed_hits.append((result[0], off, result[1]))
        if budget_exhausted:
            break

    hits = strict_hits or relaxed_hits
    if hits:
        hits.sort(key=lambda x: (-x[0], x[1]))
        _, off, sig_str = hits[0]
        return off, sig_str
    if budget_exhausted:
        raise SwfError(
            "SWF candidate scan aborted: examined more than "
            f"{MAX_CANDIDATE_POSITIONS} signature positions without finding a "
            "valid SWF"
        )
    if data[:2] == b"MZ":
        # PE container with no recoverable SWF payload.  Known real case:
        # the original Hero Fighter v0.7 HF.exe (MediaFire HF_Archive) is a
        # protected build whose game SWF is encrypted inside the image —
        # hf-workshop's METHODOLOGY.md documents that a memory dump (or an
        # unencrypted build) is required; static scanning cannot recover it.
        raise SwfError(
            "no plausible SWF signature found (FWS/CWS/ZWS) inside a PE "
            "executable — the payload is not stored in any recoverable "
            "FWS/CWS/ZWS form, which means the SWF is protected/encrypted "
            "(known example: original Hero Fighter v0.7 HF.exe; its SWF is "
            "encrypted and only recoverable via a memory dump). "
            "Use an unencrypted build instead (e.g. HFv0.7_unencrypted.swf, "
            "HF_v0.7.swf or the HF Portable projector), or the browser build "
            "which this tool can decrypt automatically (MochiCrypt)."
        )
    raise SwfError("no plausible SWF signature found (FWS/CWS/ZWS)")


def validate_swf_payload(payload: bytes) -> Tuple[str, int, bool]:
    """Structurally validate a complete SWF payload.

    Returns ``(signature, declared_length, end_tag_reached)`` and raises
    :class:`SwfError` when the signature, declared length, frame header, or tag
    stream is structurally invalid.
    """
    if len(payload) < 8:
        raise SwfError(f"SWF payload too small ({len(payload)} bytes)")
    sig = payload[:3]
    if sig not in (b"FWS", b"CWS", b"ZWS"):
        raise SwfError(f"not a SWF payload: {sig!r}")
    ver = payload[3]
    if not (1 <= ver <= 50):
        raise SwfError(f"implausible SWF version {ver}")
    (flen,) = struct.unpack_from("<I", payload, 4)
    if flen < 8 or flen > MAX_UNCOMPRESSED + 8:
        raise SwfError(f"implausible declared length {flen}")

    if sig == b"FWS":
        if len(payload) < flen:
            raise SwfError(f"truncated FWS: declared {flen}, have {len(payload)}")
        body = payload[8:flen]
    elif sig == b"CWS":
        body = _safe_zlib_decompress(
            payload[8:],
            max_output=min(MAX_UNCOMPRESSED, flen - 8 + LENGTH_SLACK),
        )
        if len(body) < flen - 8:
            raise SwfError(
                f"truncated CWS body: declared {flen - 8}, decompressed {len(body)}"
            )
        body = body[: flen - 8]
    else:  # ZWS
        body = _safe_zws_decompress(payload, 0, flen)
        if len(body) < flen - 8:
            raise SwfError(
                f"truncated ZWS body: declared {flen - 8}, decompressed {len(body)}"
            )
        body = body[: flen - 8]

    hdr = _parse_frame_header(body)
    if hdr is None:
        raise SwfError("malformed SWF frame header (RECT/frame rate/frame count)")
    _rate, _count, pos = hdr
    tags, _doabc, end, truncated = _walk_tags(body, pos)
    if tags == 0:
        raise SwfError("no tags in SWF body")
    if truncated and not end:
        raise SwfError("SWF tag stream is truncated (missing End tag)")
    return sig.decode("ascii"), flen, end


def load_swf(path: str | Path, entry: Optional[str] = None) -> SwfFile:
    """Load a SWF from a raw file, a projector, a ZIP/APK or a MochiCrypt build.

    ``entry`` selects a specific member when ``path`` is a ZIP/APK container
    (e.g. an Android APK); by default the largest non-stub ``*.swf`` member
    is chosen (see :mod:`swf_abc_diff.container`).
    """
    path = Path(path)
    raw = path.read_bytes()
    file_sha = hashlib.sha256(raw).hexdigest()
    if len(raw) < 4:
        raise SwfError(f"file too small: {path}")

    notes: List[str] = []
    container_prefix = ""
    if raw[:4] == b"PK\x03\x04":
        from .container import (
            list_zip_swfs,
            read_zip_entry,
            select_game_swf,
            select_zip_nested_swf,
            zip_container_note,
        )

        entries = list_zip_swfs(path)
        if entry is not None:
            chosen = entry
        elif entries:
            chosen = select_game_swf(entries)
        else:
            nested = select_zip_nested_swf(path)
            if nested is None:
                raise SwfError(
                    "ZIP/APK contains no plausible game SWF (entries seen: none)"
                )
            chosen = nested
            notes.append(
                f"info: no raw *.swf member; using nested projector member {chosen!r}"
            )
        payload = read_zip_entry(path, chosen)
        notes.append(zip_container_note(path, chosen, payload))
        if entry is None and len(entries) > 1:
            others = ", ".join(e.name for e in entries if e.name != chosen)
            notes.append(
                f"info: zip also contains other SWF entries (not analyzed): {others}"
            )
        container_prefix = "apk+"
        raw = payload

    if len(raw) < 12:
        raise SwfError(f"file too small: {path}")

    swf = _parse_swf_bytes(raw, path, file_sha, notes, container_prefix)

    from .container import mochicrypt_payload_swf

    status, inner = mochicrypt_payload_swf(swf)
    if status == "decrypted" and inner is not None:
        inner_sha = hashlib.sha256(inner).hexdigest()
        inner_notes = list(swf.notes)
        inner_notes.append(
            f"info: mochicrypt decrypted payload -> swf_sha256={inner_sha} "
            f"bytes={len(inner)}"
        )
        inner_swf = _parse_swf_bytes(inner, path, file_sha, inner_notes, "")
        # The decrypted payload is a raw SWF; report provenance as the *outer*
        # kind plus "+mochicrypt" (e.g. "swf+mochicrypt", "apk+swf+mochicrypt")
        # instead of prepending a prefix that would yield "swf+mochicryptswf".
        inner_swf.source_kind = swf.source_kind + "+mochicrypt"
        return inner_swf
    if status == "failed":
        swf.notes.append(
            "mochicrypt: payload symbol present but decryption FAILED — "
            "analysis is incomplete"
        )
    return swf


def _parse_swf_bytes(
    raw: bytes,
    path: Path,
    file_sha: str,
    notes: List[str],
    container_prefix: str = "",
) -> SwfFile:
    """Parse an SWF payload (FWS/CWS/ZWS, projector or container slice)."""
    sig = raw[:3]
    if sig not in (b"FWS", b"CWS", b"ZWS"):
        offset, sig_str = _find_swf_in_bytes(raw)
        source_kind = "projector" if offset > 0 else "raw"
        header = raw[offset : offset + 8]
        signature = sig_str
        body_start = offset + 8
    else:
        signature = sig.decode("ascii")
        header = raw[:8]
        body_start = 8
        offset = 0
        source_kind = "swf"
    if container_prefix:
        source_kind = f"{container_prefix}{source_kind}"

    version = header[3]
    (file_length,) = struct.unpack_from("<I", header, 4)
    if file_length < 8:
        raise SwfError(f"invalid file_length {file_length}")
    if file_length > MAX_UNCOMPRESSED + 8:
        raise SwfError(f"file_length {file_length} exceeds safety cap {MAX_UNCOMPRESSED + 8}")

    if signature == "FWS":
        # Cap body to declared length; tolerate small trailer after
        end = min(len(raw), body_start + max(0, file_length - 8))
        body = raw[body_start:end]
        uncompressed_size = len(body)
        if body_start + file_length - 8 > len(raw):
            notes.append(
                f"FWS truncated: declared body {file_length - 8}, have {len(body)}"
            )
    elif signature == "CWS":
        # Respect the declared uncompressed length (+ slack): decompression is
        # never unbounded, and a stream that overruns the declaration fails
        # loudly instead of silently allocating.
        declared = file_length - 8
        limit = min(MAX_UNCOMPRESSED, max(declared, 0) + LENGTH_SLACK)
        body = _safe_zlib_decompress(raw[body_start:], max_output=limit)
        uncompressed_size = len(body)
        if abs(len(body) - declared) > 16:
            notes.append(
                f"CWS size mismatch: declared body {declared}, decompressed {len(body)}"
            )
        if len(body) > declared:
            body = body[:declared]
            uncompressed_size = len(body)
    elif signature == "ZWS":
        body = _safe_zws_decompress(raw, offset, file_length)
        uncompressed_size = len(body)
        declared = file_length - 8
        if len(body) > declared:
            body = body[:declared]
            uncompressed_size = len(body)
    else:
        raise SwfError(f"unknown signature {signature}")

    pos = 0
    frame_size, pos = _parse_rect(body, pos)
    if pos + 4 > len(body):
        raise SwfError("truncated frame header")
    fr_raw = struct.unpack_from("<H", body, pos)[0]
    frame_rate = fr_raw / 256.0
    frame_count = struct.unpack_from("<H", body, pos + 2)[0]
    if not (0.0 < frame_rate <= 1000.0):
        raise SwfError(f"implausible frame rate {frame_rate}")
    if frame_count == 0:
        notes.append("frame_count is 0 (degenerate timeline)")
    pos += 4

    tags: List[SwfTag] = []
    truncated_tags = False
    while pos + 2 <= len(body):
        rec = struct.unpack_from("<H", body, pos)[0]
        tag_code = rec >> 6
        short_len = rec & 0x3F
        hdr_len = 2
        if short_len == 0x3F:
            if pos + 6 > len(body):
                truncated_tags = True
                break
            long_len = struct.unpack_from("<I", body, pos + 2)[0]
            data_len = long_len
            hdr_len = 6
        else:
            data_len = short_len
        data_start = pos + hdr_len
        data_end = data_start + data_len
        if data_end > len(body):
            # tolerate truncated final tag but FLAG it — never pretend complete
            tags.append(
                SwfTag(code=tag_code, offset=pos, data=body[data_start:], truncated=True)
            )
            truncated_tags = True
            break
        tags.append(SwfTag(code=tag_code, offset=pos, data=body[data_start:data_end]))
        pos = data_end
        if tag_code == TAG_END:
            break
    else:
        if pos < len(body):
            # trailing bytes without End tag
            if tags and tags[-1].code != TAG_END:
                truncated_tags = True
                notes.append("tag stream ended without End tag")

    if truncated_tags:
        notes.append("tag stream is truncated — analysis of this file is incomplete")
    if not tags:
        raise SwfError("no tags parsed from SWF body (structural validation failed)")

    declared_length_mismatch = any("mismatch" in n or "truncated" in n for n in notes)

    return SwfFile(
        path=path,
        signature=signature,
        version=version,
        file_length=file_length,
        frame_size=frame_size,
        frame_rate=frame_rate,
        frame_count=frame_count,
        tags=tags,
        source_kind=source_kind,
        compressed_size=len(raw),
        uncompressed_size=8 + uncompressed_size,
        sha256=file_sha,
        swf_offset=offset,
        truncated_tags=truncated_tags,
        declared_length_mismatch=declared_length_mismatch,
        notes=notes,
    )


def extract_abc_from_projector(path: str | Path, out_path: str | Path) -> Path:
    """Extract the embedded SWF from a Flash projector EXE to out_path."""
    swf = load_swf(path)
    # Re-read and slice out the SWF portion
    raw = Path(path).read_bytes()
    off, _ = _find_swf_in_bytes(raw)
    out = Path(out_path)
    out.write_bytes(raw[off:])
    return out
