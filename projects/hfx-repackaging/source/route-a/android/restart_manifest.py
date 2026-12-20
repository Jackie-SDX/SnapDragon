"""Edit the known UTF-16 r11 AXML without recompiling any app resources."""
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from axml_dump import string_pool, u16, u32

NONE = 0xffffffff


def patch(axml):
    strings = string_pool(axml, 8)
    count = len(strings)
    if (count, u16(axml, 10), u32(axml, 20), u32(axml, 24)) != (95, 28, 0, 0):
        raise ValueError("unexpected string pool")
    pool_end = 8 + u32(axml, 12)
    map_end = pool_end + u32(axml, pool_end + 4)
    if u16(axml, pool_end) != 0x180 or map_end - pool_end != 112:
        raise ValueError("unexpected attribute map")
    # Preserve every existing index and append the framework process name,
    # the fully qualified helper class and the app-private process name.
    offsets = bytearray(axml[36:8 + u32(axml, 28)])
    data = bytearray(axml[8 + u32(axml, 28):pool_end])
    for name in ("process", "hfx.restart.RestartActivity", ":hfx_restart"):
        offsets.extend(struct.pack("<I", len(data)))
        data.extend(struct.pack("<H", len(name)) + name.encode("utf-16le") + b"\0\0")
        strings.append(name)
    data.extend(bytes(-len(data) % 4))
    base = 28 + len(offsets)
    pool = struct.pack("<HH6I", 1, 28, base + len(data), len(strings), 0,
                       0, base, 0) + offsets + data
    resources = axml[pool_end + 8:map_end].ljust(4 * count, b"\0")
    resources += struct.pack("<I", 0x01010011)  # android.R.attr.process
    mapping = struct.pack("<HHI", 0x180, 8, len(resources) + 8) + resources
    ns = strings.index("http://schemas.android.com/apk/res/android")

    def attr(key, kind, value):
        raw = value if kind == 3 else NONE
        return struct.pack("<IIIHBBI", ns, strings.index(key), raw, 8, 0, kind, value)

    attrs = (attr("theme", 1, 0x0103000a) + attr("name", 3, count + 1)
             + attr("exported", 0x12, 0) + attr("process", 3, count + 2))
    tag = strings.index("activity")
    start = struct.pack("<HH5I6H", 0x102, 16, 36 + len(attrs), 1, NONE,
                        NONE, tag, 20, 20, 4, 0, 0, 0)
    end = struct.pack("<HH5I", 0x103, 16, 24, 1, NONE, NONE, tag)
    nodes = bytearray(axml[map_end:])
    pos = 0
    version = False
    while pos < len(nodes):
        kind = u16(nodes, pos)
        if kind == 0x102 and strings[u32(nodes, pos + 20)] == "manifest":
            for i in range(u16(nodes, pos + 28)):
                at = pos + 36 + 20 * i
                if strings[u32(nodes, at + 4)] == "versionCode":
                    if u32(nodes, at + 16) != 1091000:
                        raise ValueError("unexpected version")
                    struct.pack_into("<I", nodes, at + 16, 1091002)
                    version = True
        if kind == 0x103 and strings[u32(nodes, pos + 20)] == "application":
            break
        pos += u32(nodes, pos + 4)
    if not version or pos >= len(nodes):
        raise ValueError("missing manifest hooks")
    nodes[pos:pos] = start + attrs + end
    body = pool + mapping + nodes
    return struct.pack("<HHI", 3, 8, len(body) + 8) + body
