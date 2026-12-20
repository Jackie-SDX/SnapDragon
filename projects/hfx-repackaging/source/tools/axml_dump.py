#!/usr/bin/env python3
"""Dump all elements/attributes of a binary AndroidManifest.xml (AXML).

Dependency-free parser adapted from swf_abc_diff/apkmeta.py (session 198),
extended to print *every* element and attribute — notably <application>
(allowBackup, fullBackupContent, dataExtractionRules, debuggable, ...).
"""
from __future__ import annotations

import struct
import sys
import zipfile

_RES_STRING_POOL = 0x0001
_RES_XML_START_ELEMENT = 0x0102
_RES_XML_END_ELEMENT = 0x0103
_TYPE_STRING = 0x03
_TYPE_INT_BOOL = 0x12
_TYPE_INT_DEC = 0x10
_TYPE_INT_HEX = 0x11


def u16(b, o): return struct.unpack_from("<H", b, o)[0]
def u32(b, o): return struct.unpack_from("<I", b, o)[0]


def string_pool(b, off):
    if u16(b, off) != _RES_STRING_POOL:
        raise ValueError("AXML: expected string pool chunk")
    header_size = u16(b, off + 2)
    string_count = u32(b, off + 8)
    flags = u32(b, off + 16)
    strings_start = u32(b, off + 20)
    utf8 = bool(flags & (1 << 8))
    base = off + strings_start
    offsets = [u32(b, off + header_size + i * 4) for i in range(string_count)]
    out = []
    for so in offsets:
        p = base + so
        try:
            if utf8:
                n = b[p]; p += 1
                if n & 0x80:
                    n = ((n & 0x7F) << 8) | b[p]; p += 1
                ln = b[p]; p += 1
                if ln & 0x80:
                    ln = ((ln & 0x7F) << 8) | b[p]; p += 1
                out.append(b[p:p + ln].decode("utf-8", errors="replace"))
            else:
                n = u16(b, p); p += 2
                if n & 0x8000:
                    n = ((n & 0x7FFF) << 16) | u16(b, p); p += 2
                raw = b[p:p + n * 2]
                out.append(raw.decode("utf-16-le", errors="replace"))
        except (IndexError, struct.error, UnicodeDecodeError):
            out.append("")
    return out


def fmt_val(v_type, v_data, raw_idx, strings):
    if v_type == _TYPE_STRING:
        return strings[v_data] if v_data < len(strings) else ""
    if v_type == _TYPE_INT_BOOL:
        return "true" if v_data else "false"
    if v_type in (_TYPE_INT_DEC, _TYPE_INT_HEX):
        return hex(v_data) if v_type == _TYPE_INT_HEX else str(v_data)
    if raw_idx != 0xFFFFFFFF and raw_idx < len(strings):
        return strings[raw_idx]
    return str(v_data)


def dump(data: bytes) -> None:
    if len(data) < 8 or u16(data, 0) != 0x0003:
        raise ValueError("not a binary XML document")
    strings = []
    pos = u16(data, 2)
    end = min(len(data), u32(data, 4))
    depth = 0
    while pos + 8 <= end:
        ctype = u16(data, pos)
        csize = u32(data, pos + 4)
        if csize < 8 or pos + csize > end:
            break
        if ctype == _RES_STRING_POOL:
            strings = string_pool(data, pos)
        elif ctype == _RES_XML_START_ELEMENT and strings:
            name_idx = u32(data, pos + 20)
            attr_count = u16(data, pos + 28)
            attr_start = u16(data, pos + 24)
            elem = strings[name_idx] if name_idx < len(strings) else "?"
            attrs = []
            a0 = pos + 16 + attr_start
            for k in range(attr_count):
                ao = a0 + k * 20
                if ao + 20 > pos + csize:
                    break
                a_ns = u32(data, ao)
                a_name = u32(data, ao + 4)
                a_raw = u32(data, ao + 8)
                v_type = data[ao + 15]
                v_data = u32(data, ao + 16)
                key = strings[a_name] if a_name < len(strings) else "?"
                ns = strings[a_ns] if a_ns < len(strings) and a_ns != 0xFFFFFFFF else ""
                prefix = "android:" if "android" in ns or ns.endswith("{android}") else (ns + ":" if ns else "")
                attrs.append(f'{prefix}{key}="{fmt_val(v_type, v_data, a_raw, strings)}"')
            print("  " * depth + "<" + elem + (" " + " ".join(attrs) if attrs else ""))
            depth += 1
        elif ctype == _RES_XML_END_ELEMENT and strings:
            depth = max(0, depth - 1)
        pos += csize


def main():
    src = sys.argv[1]
    if src.endswith(".apk") or src.endswith(".zip"):
        with zipfile.ZipFile(src) as zf:
            data = zf.read("AndroidManifest.xml")
    else:
        data = open(src, "rb").read()
    dump(data)


if __name__ == "__main__":
    main()
