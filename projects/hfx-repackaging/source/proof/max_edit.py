#!/usr/bin/env python3
"""Proof-of-work edits on a decoded hfxsave text:
all cards -> 500, all real heroes -> level 50 (pow_c=50000) with cap 255,
mark all 40 stored rows (stages=17), cap act_reached at 7 for Training.
Only lines whose comments identify real entities are touched."""
import re, sys

src, dst = sys.argv[1], sys.argv[2]
lines = open(src).read().splitlines(keepends=True)

block = None
counts = {"pow_c": 0, "pow_lc": 0, "cards_num": 0, "stages": 0, "act_reached": 0}
out = []
for line in lines:
    m = re.match(r'^  "(pow_c|pow_lc|cards_num|stages)": \[$', line.rstrip("\n"))
    if m:
        block = m.group(1)
        out.append(line)
        continue
    if block and line.rstrip("\n") == "  ],":
        block = None
        out.append(line)
        continue

    if block == "pow_c":
        m = re.match(r'^(    )(\d+)(,?)(  # hero (\d+) \((\w+)\)).*$',
                     line.rstrip("\n"))
        if m and int(m.group(5)) <= 22:
            out.append(f"{m.group(1)}50000{m.group(3)}  # hero {m.group(5)} "
                       f"({m.group(6)}): level 50\n")
            counts["pow_c"] += 1
            continue
    elif block == "pow_lc":
        m = re.match(r'^(    )(-?\d+)(,?)(  # hero (\d+) \((\w+)\)).*$',
                     line.rstrip("\n"))
        if m and int(m.group(5)) <= 22:
            out.append(f"{m.group(1)}255{m.group(3)}  # hero {m.group(5)} "
                       f"({m.group(6)}): level cap 255\n")
            counts["pow_lc"] += 1
            continue
    elif block == "cards_num":
        m = re.match(r'^(    )(\d+)(,?)(  # card id (\d+):).*$',
                     line.rstrip("\n"))
        if m:
            out.append(f"{m.group(1)}500{m.group(3)}  # card id {m.group(5)}: "
                       f"500 owned\n")
            counts["cards_num"] += 1
            continue
    elif block == "stages":
        m = re.match(r'^(    )\[([0-9, ]+)\](,?)(  # act (\d+):).*$',
                     line.rstrip("\n"))
        if m:
            row = ", ".join(["17"] * 16)
            out.append(f"{m.group(1)}[{row}]{m.group(3)}  # act {m.group(5)}: "
                       f"all 16 modes cleared (unlocked)\n")
            counts["stages"] += 1
            continue
    elif block is None:
        m = re.match(r'^(  "act_reached": )(\d+)(,.*)$', line.rstrip("\n"))
        if m:
            out.append(f"{m.group(1)}7{m.group(3)}\n")
            counts["act_reached"] += 1
            continue
    out.append(line)

open(dst, "w").write("".join(out))
print("edited:", counts)
expected = {"pow_c": 22, "pow_lc": 22, "cards_num": 20, "stages": 40,
            "act_reached": 1}
if counts != expected:
    sys.exit(f"UNEXPECTED counts (want {expected})")
print("OK: all expected fields transformed")
