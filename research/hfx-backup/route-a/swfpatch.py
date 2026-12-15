#!/usr/bin/env python3
"""SWF tag-stream surgery: extract/replace the DoABC block, rebuild the file.

The game SWF is FWS (uncompressed) v28. Rebuilding walks the tag list,
keeps every tag byte-identical except the DoABC tag (code 82), whose
payload is replaced with flags + name + new ABC bytes, and rewrites the
file-length header.
"""

from __future__ import annotations

import struct
import zlib
from typing import List, Tuple


class SwfError(Exception):
    pass


def _read_rect(body: bytes) -> int:
    """Bytes consumed by the frame RECT (incl. padding to whole bytes)."""
    if not body:
        raise SwfError("empty SWF body")
    nbits = body[0] >> 3
    return (5 + 4 * nbits + 7) // 8


def _walk_tags(body: bytes, pos: int) -> List[Tuple[int, int, int]]:
    """Return [(tag_code, content_offset, content_length)]."""
    tags: List[Tuple[int, int, int]] = []
    n = len(body)
    while pos + 2 <= n:
        hdr = struct.unpack("<H", body[pos : pos + 2])[0]
        code = hdr >> 6
        length = hdr & 0x3F
        pos += 2
        if length == 0x3F:
            if pos + 4 > n:
                raise SwfError("truncated long tag header")
            length = struct.unpack("<I", body[pos : pos + 4])[0]
            pos += 4
        if pos + length > n:
            raise SwfError(f"tag {code} truncated: need {length}, have {n - pos}")
        tags.append((code, pos, length))
        pos += length
        if code == 0:  # End tag
            break
    return tags


def extract_doabc(data: bytes) -> Tuple[bytes, int, bytes]:
    """Return (abc_bytes, flags, name) of the first DoABC tag."""
    sig = data[:3]
    if sig not in (b"FWS", b"CWS"):
        raise SwfError(f"bad signature {sig!r}")
    if sig == b"CWS":
        body = zlib.decompress(data[8:])
    else:
        body = data[8:]
    header_len = _read_rect(body) + 4  # RECT + frameRate + frameCount
    for code, off, length in _walk_tags(body, header_len):
        if code == 82:
            content = body[off : off + length]
            flags = struct.unpack("<I", content[:4])[0]
            z = content.index(b"\0", 4)
            name = content[4:z]
            abc = content[z + 1 :]
            return abc, flags, name
    raise SwfError("DoABC tag not found")


def replace_doabc(data: bytes, new_abc: bytes) -> bytes:
    """Rebuild the SWF with the first DoABC tag's ABC replaced."""
    sig = data[:3]
    if sig not in (b"FWS", b"CWS"):
        raise SwfError(f"bad signature {sig!r}")
    version = data[3]
    if sig == b"CWS":
        body = bytearray(zlib.decompress(data[8:]))
        compressed = True
    else:
        body = bytearray(data[8:])
        compressed = False

    header_len = _read_rect(body) + 4
    replaced = False
    out = bytearray(body[:header_len])
    pos = header_len
    n = len(body)
    while pos + 2 <= n:
        hdr_start = pos
        hdr = struct.unpack("<H", body[pos : pos + 2])[0]
        code = hdr >> 6
        length = hdr & 0x3F
        pos += 2
        long_form = length == 0x3F
        if long_form:
            length = struct.unpack("<I", body[pos : pos + 4])[0]
            pos += 4
        hdr_bytes = bytes(body[hdr_start:pos])  # original header, as written
        content = bytes(body[pos : pos + length])
        pos += length

        if code == 82 and not replaced:
            old_flags = struct.unpack("<I", content[:4])[0]
            z = content.index(b"\0", 4)
            name = content[4:z]
            new_content = (
                struct.pack("<I", old_flags) + name + b"\0" + new_abc
            )
            content = new_content
            replaced = True
            # Re-encode ONLY this tag's header (its length changed). The
            # original game SWF writes long-form headers even for tiny tags
            # (1254 of 1262); re-encoding untouched tags to minimal form
            # made Adobe AIR reject the file at launch (reproduced under
            # redroid Android 15: control build with byte-identical tag
            # payloads but minimal headers dies instantly, original lives).
            new_len = len(content)
            if new_len < 0x3F and not long_form:
                out += struct.pack("<H", (code << 6) | new_len)
            else:
                out += struct.pack("<H", (code << 6) | 0x3F)
                out += struct.pack("<I", new_len)
        else:
            out += hdr_bytes  # untouched tag: keep original header bytes
        out += content
    if not replaced:
        raise SwfError("DoABC tag not found during rebuild")

    if compressed:
        packed = zlib.compress(bytes(out), 9)
        out_swf = b"CWS" + bytes([version]) + struct.pack(
            "<I", 8 + len(packed)
        ) + packed
    else:
        out_swf = b"FWS" + bytes([version]) + struct.pack(
            "<I", 8 + len(out)
        ) + bytes(out)

    declared = struct.unpack("<I", out_swf[4:8])[0]
    if declared != len(out_swf):
        raise SwfError(f"bad file length: declared {declared}, actual {len(out_swf)}")
    return out_swf
