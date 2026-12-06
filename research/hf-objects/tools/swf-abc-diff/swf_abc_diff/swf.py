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


@dataclass
class SwfTag:
    code: int
    offset: int  # offset of RECORDHEADER in decompressed stream
    data: bytes

    @property
    def name(self) -> str:
        return TAG_NAMES.get(self.code, f"Tag{self.code}")


@dataclass
class DoAbcBlock:
    index: int
    tag_code: int
    tag_offset: int
    flags: int
    name: str
    abc_bytes: bytes
    abc_sha256: str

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

    @property
    def tag_histogram(self) -> Dict[int, int]:
        hist: Dict[int, int] = {}
        for t in self.tags:
            hist[t.code] = hist.get(t.code, 0) + 1
        return hist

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


def _find_swf_in_bytes(data: bytes) -> Tuple[int, str]:
    """Locate FWS/CWS/ZWS signature. Returns (offset, signature)."""
    for sig in (b"FWS", b"CWS", b"ZWS"):
        off = data.find(sig)
        if off >= 0 and off + 8 <= len(data):
            # Prefer the first plausible occurrence with a sane version byte
            ver = data[off + 3]
            if 1 <= ver <= 50:
                return off, sig.decode("ascii")
    # Fallback: any occurrence
    for sig in (b"FWS", b"CWS", b"ZWS"):
        off = data.find(sig)
        if off >= 0:
            return off, sig.decode("ascii")
    raise SwfError("no SWF signature found (FWS/CWS/ZWS)")


def load_swf(path: str | Path) -> SwfFile:
    path = Path(path)
    raw = path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if len(raw) < 12:
        raise SwfError(f"file too small: {path}")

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

    version = header[3]
    (file_length,) = struct.unpack_from("<I", header, 4)

    if signature == "FWS":
        body = raw[body_start:]
        uncompressed_size = len(body)
    elif signature == "CWS":
        body = zlib.decompress(raw[body_start:])
        uncompressed_size = len(body)
    elif signature == "ZWS":
        # ZWS: 4-byte compressed length + LZMA props (5) + uncompressed size (8) + data
        # Adobe layout: after signature+version+fileLength, LZMA: props(5) + dictSize(4) + uncompSize(8) + data
        # Actually SWF ZWS: [sig ver len] [compressed_len u32] [lzma props 5 bytes] [lzma data]
        # Per SWF spec: ZWS body = LZMA header: 1 byte props? Let's follow common layout used by Ruffle/ffdec:
        # After 8-byte header: uint32 compressed_length, then 5-byte LZMA properties, then LZMA data with size = file_length-8-9?...
        # Simpler approach used widely:
        #   lzma_data starts after: 8 (hdr) + 4 (compressed_len) + 5 (props)
        #   uncompressed size is in file_length field (SWF total uncompressed including header)
        comp_len = struct.unpack_from("<I", raw, offset + 8)[0]
        props = raw[offset + 12 : offset + 17]
        lzma_data = raw[offset + 17 : offset + 17 + comp_len]
        # Build raw LZMA1 header for python lzma: props(5) + uncompressed_size(8 LE) + data
        uncomp_size = file_length - 8  # body only
        filters = [{"id": lzma.FILTER_LZMA1, "dict_size": struct.unpack_from("<I", props, 1)[0]}]
        # python lzma decompress with FORMAT_ALONE needs props + 8-byte size
        alone = props + struct.pack("<Q", uncomp_size) + lzma_data
        body = lzma.decompress(alone, format=lzma.FORMAT_ALONE)
        uncompressed_size = len(body)
    else:
        raise SwfError(f"unknown signature {signature}")

    pos = 0
    frame_size, pos = _parse_rect(body, pos)
    if pos + 4 > len(body):
        raise SwfError("truncated frame header")
    # FrameRate: 8.8 fixed
    fr_raw = struct.unpack_from("<H", body, pos)[0]
    frame_rate = fr_raw / 256.0
    frame_count = struct.unpack_from("<H", body, pos + 2)[0]
    pos += 4

    tags: List[SwfTag] = []
    while pos + 2 <= len(body):
        rec = struct.unpack_from("<H", body, pos)[0]
        tag_code = rec >> 6
        short_len = rec & 0x3F
        hdr_len = 2
        if short_len == 0x3F:
            if pos + 6 > len(body):
                break
            long_len = struct.unpack_from("<I", body, pos + 2)[0]
            data_len = long_len
            hdr_len = 6
        else:
            data_len = short_len
        data_start = pos + hdr_len
        data_end = data_start + data_len
        if data_end > len(body):
            # tolerate truncated final tag
            data = body[data_start:]
            tags.append(SwfTag(code=tag_code, offset=pos, data=data))
            break
        tags.append(SwfTag(code=tag_code, offset=pos, data=body[data_start:data_end]))
        pos = data_end
        if tag_code == TAG_END:
            break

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
