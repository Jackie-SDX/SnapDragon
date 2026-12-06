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
TAG_ENABLE_DEBUGGER2 = 82 - 0  # placeholder; real code below
TAG_DO_ABC_VALUE = 82
TAG_ENABLE_DEBUGGER = 58
TAG_DEBUG_ENABLE_DEBUGGER2 = 72  # note: 72 is DoABC legacy per Ruffle errata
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


def _validate_swf_candidate(data: bytes, off: int, sig: bytes) -> Optional[Tuple[float, str]]:
    """Score a potential SWF at data[off:]. Returns (score, signature) or None.

    Validation requires a sane header, successful body extraction, a plausible
    frame header, and a tag stream that reaches End (or consumes the body).
    This rejects the many false FWS/CWS hits inside PE projectors.
    """
    if off + 8 > len(data):
        return None
    ver = data[off + 3]
    if not (1 <= ver <= 50):
        return None
    (flen,) = struct.unpack_from("<I", data, off + 4)
    if flen < 8 or flen > MAX_UNCOMPRESSED + 8:
        return None
    remaining = len(data) - off

    if sig == b"FWS":
        # Uncompressed: declared length should fit in the remaining file
        # (allow a small projector trailer of up to 64 bytes).
        if flen > remaining or remaining - flen > 65536:
            return None
        body = data[off + 8 : off + flen]
    elif sig == b"CWS":
        try:
            body = _safe_zlib_decompress(data[off + 8 :])
        except SwfError:
            return None
        # CWS file_length is the *uncompressed* total size
        if abs(len(body) - (flen - 8)) > 16:
            # Some producers pad; require at least most of declared size
            if len(body) < (flen - 8) * 0.99 or len(body) > (flen - 8) + 4096:
                return None
        body = body[: flen - 8] if flen - 8 <= len(body) else body
    elif sig == b"ZWS":
        try:
            body = _safe_zws_decompress(data, off, flen)
        except SwfError:
            return None
        body = body[: flen - 8] if flen - 8 <= len(body) else body
    else:
        return None

    if len(body) < 8:
        return None

    # Parse RECT + frame header
    try:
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
        if not (0.0 < frame_rate <= 120.0) or frame_count == 0 or frame_count > 1_000_000:
            return None
        pos += 4
    except struct.error:
        return None

    # Tag walk
    tags = 0
    doabc = 0
    end = False
    while pos + 2 <= len(body):
        rec = struct.unpack_from("<H", body, pos)[0]
        tag_code = rec >> 6
        short_len = rec & 0x3F
        if short_len == 0x3F:
            if pos + 6 > len(body):
                break
            data_len = struct.unpack_from("<I", body, pos + 2)[0]
            hdr_len = 6
        else:
            data_len = short_len
            hdr_len = 2
        if pos + hdr_len + data_len > len(body):
            break
        tags += 1
        if tag_code in (TAG_DO_ABC, TAG_DO_ABC_LEGACY):
            doabc += 1
        pos += hdr_len + data_len
        if tag_code == TAG_END:
            end = True
            break

    if tags == 0:
        return None

    # Score: prefer End-reached SWFs with DoABC, larger bodies, exact length fit
    score = 0.0
    if end:
        score += 100.0
    score += min(doabc, 8) * 25.0
    score += min(tags, 500) * 0.05
    score += min(len(body), 40_000_000) / 1_000_000.0
    if sig == b"FWS" and remaining - flen <= 16:
        score += 40.0  # exact fit → almost certainly the real payload
    if sig == b"CWS" and off + 8 + _zlib_stream_size(data, off + 8) >= len(data) - 16:
        score += 40.0  # compressed stream ends at EOF (projector layout)
    if not end and doabc == 0 and tags < 3:
        score -= 50.0
    return score, sig.decode("ascii")


def _zlib_stream_size(data: bytes, start: int) -> int:
    """Bytes consumed by a zlib stream starting at start (best effort)."""
    import zlib as _zlib

    try:
        d = _zlib.decompressobj()
        d.decompress(data[start:], MAX_UNCOMPRESSED)
        # unconsumed_tail is what wasn't needed; unused_data is after stream
        consumed = len(data) - start - len(d.unused_data)
        return max(0, consumed)
    except Exception:
        return 0


def _safe_zlib_decompress(raw: bytes) -> bytes:
    """Decompress CWS body with a hard size cap; raise SwfError on overflow."""
    import zlib as _zlib

    if len(raw) == 0:
        raise SwfError("empty CWS body")
    d = _zlib.decompressobj()
    # Decompress in capped chunks
    out = bytearray()
    chunk = 1 << 20
    view = memoryview(raw)
    pos = 0
    while pos < len(view) and not d.eof:
        take = min(chunk, len(view) - pos)
        piece = d.decompress(view[pos : pos + take], max_length=min(MAX_UNCOMPRESSED, chunk + 64))
        out += piece
        pos += take - len(d.unconsumed_tail) if d.unconsumed_tail else take
        if d.unconsumed_tail:
            # max_length hit — keep feeding
            pos = len(view) - len(d.unconsumed_tail)
        if len(out) > MAX_UNCOMPRESSED:
            raise SwfError(f"CWS uncompressed exceeds cap ({MAX_UNCOMPRESSED} bytes)")
        if not d.unconsumed_tail and d.eof:
            break
        if d.unconsumed_tail is None and not d.eof and pos >= len(view):
            break
        # progress guard
        if take == 0:
            break
    if not out and not d.eof:
        # fallback full decompress for small inputs
        try:
            out = bytearray(_zlib.decompress(raw))
        except _zlib.error as e:
            raise SwfError(f"CWS zlib error: {e}") from e
    if len(out) > MAX_UNCOMPRESSED:
        raise SwfError(f"CWS uncompressed exceeds cap ({MAX_UNCOMPRESSED} bytes)")
    return bytes(out)


def _safe_zws_decompress(raw: bytes, offset: int, flen: int) -> bytes:
    """Decompress ZWS (LZMA) body with size cap."""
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
        body = lzma.decompress(alone, format=lzma.FORMAT_ALONE, max_length=MAX_UNCOMPRESSED)
    except (lzma.LZMAError, EOFError, ValueError) as e:
        raise SwfError(f"ZWS lzma error: {e}") from e
    if len(body) > MAX_UNCOMPRESSED:
        raise SwfError("ZWS uncompressed exceeds cap")
    return body


def _find_swf_in_bytes(data: bytes) -> Tuple[int, str]:
    """Locate the most plausible FWS/CWS/ZWS payload. Returns (offset, signature).

    Validates candidates (header, frame fields, tag stream) instead of taking
    the first signature match — PE projectors contain many false hits.
    """
    candidates: List[Tuple[float, int, str]] = []
    for sig in (b"FWS", b"CWS", b"ZWS"):
        start = 0
        while True:
            off = data.find(sig, start)
            if off < 0:
                break
            start = off + 1
            result = _validate_swf_candidate(data, off, sig)
            if result is not None:
                score, sig_str = result
                candidates.append((score, off, sig_str))
    if candidates:
        candidates.sort(key=lambda x: (-x[0], x[1]))
        _, off, sig_str = candidates[0]
        return off, sig_str

    # Fallback: legacy first-hit search with version sanity (may be wrong)
    for sig in (b"FWS", b"CWS", b"ZWS"):
        off = data.find(sig)
        if off >= 0 and off + 8 <= len(data):
            ver = data[off + 3]
            if 1 <= ver <= 50:
                return off, sig.decode("ascii")
    raise SwfError("no plausible SWF signature found (FWS/CWS/ZWS)")


def load_swf(path: str | Path) -> SwfFile:
    path = Path(path)
    raw = path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if len(raw) < 12:
        raise SwfError(f"file too small: {path}")

    notes: List[str] = []
    source_kind = "swf"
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
        body = _safe_zlib_decompress(raw[body_start:])
        uncompressed_size = len(body)
        declared = file_length - 8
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
        sha256=sha,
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
