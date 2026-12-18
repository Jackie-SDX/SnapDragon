#!/usr/bin/env python3
"""Extract or patch the exact published r8 SWF. Does not modify/sign an APK."""
import argparse
import hashlib
import struct
import sys
import zipfile
from pathlib import Path

APK_SHA = "b299d6c0dded590f7873d6ffd4deaaf5f5bb1b32556cd7cbd2873e62691765ca"
ABC_SHA = "80087e89dc59d3bc97f21b714bcb257d30a84873f208fffe85da04fd8c7bf152"
SWF_MEMBER = "assets/HeroFighterX_FullVer.swf"

def require(ok, message):
    if not ok:
        raise ValueError(message)

def digest(blob):
    return hashlib.sha256(blob).hexdigest()

def self_test():
    def signed32(n):
        return (int(n) + 2**31) % 2**32 - 2**31
    base = 1.177502
    d104 = 100 * base**103
    d105 = 100 * base**104
    require(signed32(d104) == 2037278049, "104 control failed")
    require(signed32(d105) == -1896068319, "105 overflow model failed")
    hp = 3_000_000_000
    require(hp - signed32(d105) > hp and 0 < hp - d105 < hp,
            "damage direction check failed")
    print("Arithmetic checks passed; not an AVM or Android play test")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--route-a", type=Path, required=True,
                        help="Existing checkout's research/hfx-backup/route-a directory")
    parser.add_argument("apk", type=Path, help="Unmodified published r8 APK")
    parser.add_argument("output", type=Path, help="New SWF file; never overwritten")
    args = parser.parse_args()
    require(all((args.route_a / (x + ".py")).is_file()
                for x in ("abcpack", "swfpatch")), "Missing the existing Route A tools")
    sys.path.insert(0, str(args.route_a.resolve()))
    import abcpack as ab
    import swfpatch as sw

    self_test()
    require(args.output.suffix.lower() == ".swf", "Output must be a new .swf file")
    require(digest(args.apk.read_bytes()) == APK_SHA, "Not the published r8 APK")
    with zipfile.ZipFile(args.apk) as archive:
        original = archive.read(SWF_MEMBER)
    abc, flags, name = sw.extract_doabc(original)
    require(digest(abc) == ABC_SHA, "Unexpected game DoABC digest")
    a = ab.parse_abc(abc)
    require(ab.serialize(a) == abc, "Original ABC did not round-trip")
    world, = (i for i in a.instances if a.multiname_str(i.v.name_index) == "Game::World")
    slot, = (t for t in world.v.traits if a.multiname_str(t.v.name_index) == "hpDeducted")
    t = slot.v
    require((t.kind, t.type_name, t.vindex, t.vkind) == (0, 14, 2, 3)
            and a.ints[t.vindex].v == 0 and a.multiname_str(17) == "Number",
            "Unexpected slot definition")
    original_raw = world.raw, slot.raw
    original_fields = t.type_name, t.vindex, t.vkind
    originals = [e.raw for e in a.bodies]
    count = a.counts["doubles"]
    require(count == len(a.doubles), "Unexpected double constant pool size")
    a.doubles.append(ab.Entry(struct.pack("<d", 0.0), struct.pack("<d", 0.0)))
    a.counts["doubles"] += 1
    t.type_name, t.vindex, t.vkind = 17, count, 6
    slot.raw = world.raw = None
    updated = ab.serialize(a)

    # Restore in-memory edits and prove byte-for-byte reconstruction.
    t.type_name, t.vindex, t.vkind = original_fields
    world.raw, slot.raw = original_raw
    a.doubles.pop()
    a.counts["doubles"] = count
    require(ab.serialize(a) == abc, "Original reconstruction failed")
    # Independently reparse emitted bytes and verify all method bodies unchanged.
    b = ab.parse_abc(updated)
    w, = (i for i in b.instances if b.multiname_str(i.v.name_index) == "Game::World")
    n, = (t.v for t in w.v.traits if b.multiname_str(t.v.name_index) == "hpDeducted")
    require(b.multiname_str(n.type_name) == "Number" and n.vkind == 6 and
            struct.unpack("<d", b.doubles[n.vindex].v)[0] == 0.0, "Emitted slot verification failed")
    require(originals == [e.raw for e in b.bodies], "Unexpected method body change")
    # Reverse the parsed patched artifact, not just the in-memory edits.
    n.type_name, n.vindex, n.vkind = original_fields
    w.raw = None
    match, = (e for e in w.v.traits if e.v is n)
    match.raw = None
    b.doubles.pop()
    b.counts["doubles"] = count
    require(ab.serialize(b) == abc, "Patch changed more than the slot and zero constant")
    patched = sw.replace_doabc(original, updated)
    require(sw.extract_doabc(patched) == (updated, flags, name), "SWF reparse failed")
    require(sw.replace_doabc(patched, abc) == original, "SWF did not round-trip")
    with args.output.open("xb") as f:
        f.write(patched)
    print("Verified all", len(originals), "method bodies are unchanged")
    print("Patched SWF SHA-256:", digest(patched))

if __name__ == "__main__":
    main()
