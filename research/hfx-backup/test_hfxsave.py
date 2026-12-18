#!/usr/bin/env python3
"""test_hfxsave.py -- test battery for hfxsave.py (the HFX save editor).

Run:  python3 test_hfxsave.py

Covers, against the real 3594-byte heroFighterX.sol fixture:
  1. decode -> encode byte-identity (.sol and .hfxsave, incl. cross-convert)
  2. annotated text parse: comments/trailing commas ignored, types preserved
  3. corrupt-input rejection (12 binary cases + 5 text cases)
  4. U29 / AMF3 int codec fuzz over boundary + random values
     (the 3-byte U29 branch is NOT exercised by the fixture; it is here)
  5. edit simulation: gem/ham pair, hero unlock (pow_c/pow_lc),
     stages/act_reached, tutorial flag -- re-encode, re-decode, values hold
  6. auto-fix gates (bad gem/ham pair, demo level-cap clamp, act/stages
     mismatch get repaired + reported), warn-only cases (unknown key,
     wrong row length, all-17 rows above act), --strict escape hatch
  7. adversarial break-file battery: structural errors (missing key,
     wrong types, short arrays) refuse to write a file, cross-field
     mismatches auto-repair, verify reports a structure gate
  8. optional: --ruffle, seeds an hfxsave.py-produced save through the
     Route A SaveFixture harness (skipped when the toolchain is absent)

Exit code 0 = all pass.
"""

from __future__ import annotations

import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "hfxsave.py")
FIXTURE = os.path.join(HERE, "route-a", "tests", "fixtures", "heroFighterX.sol")

PASS = FAIL = 0


def check(name: str, cond: bool, detail: str = "") -> bool:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS {name}" + (f"  ({detail})" if detail else ""))
    else:
        FAIL += 1
        print(f"  FAIL {name}" + (f"  ({detail})" if detail else ""))
    return cond


def tool(*args: str) -> subprocess.CompletedProcess:
    # Historical suite intentionally reuses explicit output paths.
    if args and args[0] in ("encode", "decode") and "-o" in args:
        dest = args[args.index("-o")+1]
        if os.path.exists(dest):
            args = (*args, "--overwrite")
    return subprocess.run([sys.executable, TOOL, *args],
                          capture_output=True, text=True)


def main() -> int:
    import hfxsave as H
    if not os.path.exists(FIXTURE):
        print(f"missing fixture: {FIXTURE}")
        return 1
    tmp = tempfile.mkdtemp(prefix="hfxsave-test-")
    fixture_bytes = open(FIXTURE, "rb").read()

    # ---------------------------------------------------------------- 1
    print("[1] round-trip byte-identity")
    txt = os.path.join(tmp, "fix.txt")
    r = tool("decode", FIXTURE, "-o", txt)
    check("decode fixture", r.returncode == 0, r.stderr.strip()[:80])
    rt = os.path.join(tmp, "fix_rt.sol")
    r = tool("encode", txt, "-o", rt)
    check("encode decoded text", r.returncode == 0, r.stderr.strip()[:80])
    check("sol re-encode byte-identical to fixture",
          os.path.exists(rt) and open(rt, "rb").read() == fixture_bytes)
    # .hfxsave round trip + cross-convert
    hfx = os.path.join(tmp, "fix.hfxsave")
    r = tool("encode", txt, "--format", "hfxsave", "-o", hfx)
    check("encode .hfxsave", r.returncode == 0, r.stderr.strip()[:80])
    txt2 = os.path.join(tmp, "fix2.txt")
    r = tool("decode", hfx, "-o", txt2)
    check("decode .hfxsave", r.returncode == 0, r.stderr.strip()[:80])
    body = lambda p: [l for l in open(p, encoding="utf-8").read().splitlines()
                      if not l.startswith("#")]
    check("text identical across containers", body(txt) == body(txt2))
    rt2 = os.path.join(tmp, "fix_from_hfx.sol")
    r = tool("encode", txt2, "-o", rt2)
    check("cross-convert byte-identical",
          r.returncode == 0 and open(rt2, "rb").read() == fixture_bytes)
    r = tool("verify", FIXTURE)
    check("verify: round-trip OK", "round-trip decode->encode->decode : OK"
          in r.stdout)
    check("verify: byte-identical yes",
          "byte-identical re-encode          : yes" in r.stdout)

    # ---------------------------------------------------------------- 2
    print("[2] text format")
    edited = open(txt, encoding="utf-8").read()
    # comments + trailing commas ignored; a comment inside a value line kept
    mangled = edited.replace('"gem": 300,',
                             '"gem": 300,   # a trailing comment', 1)
    mangled = mangled.replace('"tutorial_done": 0,',
                              '"tutorial_done": 0,  # trailing comma next\n'
                              '  "zz_probe": 1,', 1)
    p = os.path.join(tmp, "mangled.txt")
    open(p, "w", encoding="utf-8").write(mangled)
    r = tool("encode", p, "-o", os.path.join(tmp, "mangled.sol"))
    check("comments/trailing commas parsed", r.returncode == 0,
          r.stderr.strip()[:80])
    # duplicate key rejected
    dup = edited.replace('"gem": 300,', '"gem": 1, "gem": 2,', 1)
    p = os.path.join(tmp, "dup.txt")
    open(p, "w", encoding="utf-8").write(dup)
    r = tool("encode", p, "-o", os.path.join(tmp, "dup.sol"))
    check("duplicate key rejected", r.returncode != 0)
    # out-of-range int rejected (with hint)
    big = edited.replace('"act_reached": 0,', '"act_reached": 99999999999,', 1)
    p = os.path.join(tmp, "big.txt")
    open(p, "w", encoding="utf-8").write(big)
    r = tool("encode", p, "-o", os.path.join(tmp, "big.sol"))
    check("int out of AMF3 range rejected", r.returncode != 0
          and "outside AMF3 int range" in r.stderr)
    # no output file left behind on failure
    check("failed encode writes no file",
          not os.path.exists(os.path.join(tmp, "big.sol")))

    # ---------------------------------------------------------------- 3
    print("[3] corrupt-input rejection")
    bad_cases = {}
    bad_cases["truncated"] = fixture_bytes[:3000]
    b = bytearray(fixture_bytes); b[1] = 0x00
    bad_cases["bad-header"] = bytes(b)
    i = fixture_bytes.find(b"\x00\x0denergy")   # sep + u29(13) "energy"
    assert i > 0
    b = bytearray(fixture_bytes); b[i] = 0x99
    bad_cases["bad-separator"] = bytes(b)
    nb = b"invite_code"
    i = fixture_bytes.find(bytes([len(nb) << 1 | 1]) + nb)
    vs = i + 1 + len(nb)                        # value marker offset
    assert fixture_bytes[vs] == 0x06
    b = bytearray(fixture_bytes); b[vs + 2] = 0xFF   # invalid UTF-8 in string
    bad_cases["bad-utf8"] = bytes(b)
    nb = b"gem"
    i = fixture_bytes.find(bytes([len(nb) << 1 | 1]) + nb)
    vs = i + 1 + len(nb)
    assert fixture_bytes[vs] == 0x04
    b = bytearray(fixture_bytes); b[vs] = 0x42       # unknown AMF3 marker
    bad_cases["unknown-marker"] = bytes(b)
    bad_cases["hfx-bad-magic"] = b"HFXSAVE2" + fixture_bytes[:50]
    bad_cases["hfx-truncated"] = b"HFXSAVE1\x0a\x0b"
    # dangling string reference (#63, table far smaller)
    nb = b"player_name"
    i = fixture_bytes.find(bytes([len(nb) << 1 | 1]) + nb)
    vs = i + 1 + len(nb)
    assert fixture_bytes[vs:vs + 2] == b"\x06\x01"
    b = bytearray(fixture_bytes); b[vs + 1] = 0x7E
    bad_cases["dangling-strref"] = bytes(b)
    bad_cases["dangling-objref"] = b"HFXSAVE1\x0a\x00"
    # type-consistent cycle {a: <ref to root>}
    bad_cases["cyclic-graph"] = b"HFXSAVE1" + bytes([
        0x0A, 0x0B, 0x01, 0x03, ord("a"), 0x0A, 0x00, 0x01])
    # associative (string-keyed) array section
    assoc_sample = b"HFXSAVE1" + bytes([
        0x0A, 0x0B, 0x01, 0x03, ord("a"),
        0x09, 0x03, 0x03, ord("k"), 0x04, 0x01, 0x01, 0x04, 0x02, 0x01])
    # Valid associative arrays must survive binary -> text -> binary.
    sample = H.decode_hfxsave(assoc_sample)
    check("associative array decoded", isinstance(sample["a"], H.AmfArray)
          and sample["a"].assoc == {"k": 1} and list(sample["a"]) == [2])
    text_sample = H.render_text(sample, "mixed.hfxsave", "hfxsave", None)
    check("associative array text preserves both sections",
          H.deep_equal(sample, H.parse_text(text_sample)))
    check("associative array binary round-trip",
          H.deep_equal(sample, H.decode_hfxsave(H.encode_hfxsave(sample))))
    bad_cases["assoc-truncated"] = assoc_sample[:-2]
    # sealed-class object
    bad_cases["sealed-object"] = b"HFXSAVE1" + bytes([
        0x0A, 0x13, 0x01, 0x03, ord("x"), 0x04, 0x01])
    for name, blob in bad_cases.items():
        p = os.path.join(tmp, f"bad_{name}.bin")
        open(p, "wb").write(blob)
        r = tool("info", p)
        check(f"reject {name}", r.returncode != 0,
              r.stderr.strip().splitlines()[0][:70] if r.stderr else "")
    # text-level errors
    for name, mutate in {
        "unclosed": lambda s: s.replace('"gem": 300,', '"gem": 300', 1),
        "bad-token": lambda s: s.replace('"gem": 300,',
                                         '"gem": undefinedd,', 1),
        "trailing": lambda s: s + "junk",
    }.items():
        p = os.path.join(tmp, f"bad_{name}.txt")
        open(p, "w", encoding="utf-8").write(mutate(edited))
        r = tool("encode", p, "-o", os.path.join(tmp, "bad_out.sol"))
        check(f"reject text {name}", r.returncode != 0,
              r.stderr.strip().splitlines()[0][:70] if r.stderr else "")

    # ---------------------------------------------------------------- 4
    print("[4] U29 / int codec fuzz (incl. 3-byte branch)")
    sys.path.insert(0, HERE)
    import hfxsave as H
    vals = [0, 1, 127, 128, 16383, 16384, 16385, 0x1FFFFF, 0x200000,
            0x1FFFFFFF]
    vals += [random.randrange(0, 0x20000000) for _ in range(20000)]
    bad = [v for v in vals
           if (lambda b: H.u29_read(b, 0)[0] != v)(H.u29_write(v))]
    check(f"u29 round-trip {len(vals)} values", not bad, f"bad={bad[:3]}")
    ivals = [0, 1, -1, H.INT_MIN, H.INT_MAX, 99000, -99000]
    ivals += [random.randrange(H.INT_MIN, H.INT_MAX + 1) for _ in range(20000)]
    bad = [v for v in ivals
           if H.int_read(H.u29_read(H.int_write(v), 0)[0]) != v]
    check(f"amf3 int round-trip {len(ivals)} values", not bad,
          f"bad={bad[:3]}")

    # ---------------------------------------------------------------- 5
    print("[5] edit simulation (unlock-everything scenario)")
    edited = open(txt, encoding="utf-8").read()
    # gems 300 -> 1000000 (even -> ham = G + 9777)
    edited = edited.replace('"gem": 300,', '"gem": 1000000,', 1)
    m = re.search(r'"ham": (\d+),', edited)
    edited = edited.replace(f'"ham": {m.group(1)},', '"ham": 1009777,', 1)
    # 22 heroes -> level 50 (50000 = the game's own ceiling, SavePow_C_All50;
    # still a 3-byte U29), cap -> 255
    out, state, idx = [], None, 0
    for line in edited.splitlines():
        s = line.strip()
        if s.startswith('"pow_c":'):
            state, idx = "c", 0
        elif s.startswith('"pow_lc":'):
            state, idx = "l", 0
        elif state == "c" and re.match(r"\d+,", s):
            if idx < 22:
                line = re.sub(r"\d+,", "50000,", line, count=1)
            idx += 1
        elif state == "l" and re.match(r"-?\d+,", s):
            if idx < 22:
                line = re.sub(r"-?\d+,", "255,", line, count=1)
            idx += 1
        elif state == "c" and s.startswith('"energy"'):
            state = None
        elif state == "l" and s.startswith('"'):
            state = None
        out.append(line)
    edited = "\n".join(out) + "\n"
    # act_reached -> 6, first 6 stages rows -> all 17
    edited = edited.replace('"act_reached": 0,', '"act_reached": 6,', 1)
    edited = re.sub(
        r"^    \[(0, ){15}0\],  # act (\d+): untouched$",
        lambda m: ("    [" + ", ".join(["17"] * 16)
                   + "],  # act " + m.group(2) + ": cleared")
        if int(m.group(2)) <= 6 else m.group(0),
        edited, flags=re.M)
    edited = edited.replace('"tutorial_done": 0,', '"tutorial_done": 1,', 1)
    p = os.path.join(tmp, "edited.txt")
    open(p, "w", encoding="utf-8").write(edited)
    edited_sol = os.path.join(tmp, "edited.sol")
    r = tool("encode", p, "-o", edited_sol)
    check("encode edited save", r.returncode == 0,
          r.stderr.strip().splitlines()[0][:70] if r.stderr else "")
    r = tool("verify", edited_sol)
    check("edited save round-trips", "OK" in r.stdout and "yes" in r.stdout,
          r.stdout.splitlines()[3:5][0] if len(r.stdout.splitlines()) > 4 else "")
    def only_tutorial_warning(result):
        notes = [line.strip() for line in result.stdout.splitlines()
                 if line.startswith("  - ")]
        return (result.returncode == 0 and len(notes) == 1 and
                "advanced story progress with unfinished intro/tutorial flags" in notes[0])
    check("edited save: only expected tutorial warning", only_tutorial_warning(r))
    p2 = os.path.join(tmp, "edited_rt.txt")
    tool("decode", edited_sol, "-o", p2)
    d = re.sub(r"#[^\n]*", "", open(p2, encoding="utf-8").read())

    def scalar(key):
        m = re.search(rf'"{key}": (-?\d+|true|false),', d)
        return m.group(1) if m else None

    for key, want in (("gem", "1000000"), ("ham", "1009777"),
                      ("act_reached", "6"), ("tutorial_done", "1")):
        check(f"edited {key} == {want}", scalar(key) == want,
              f"got {scalar(key)}")
    m = re.search(r'"pow_c": \[(.*?)\]', d, re.S)
    nums = [int(x) for x in re.findall(r"-?\d+", m.group(1))]
    check("pow_c[0:22]=50000, rest 0",
          len(nums) == 100 and all(x == 50000 for x in nums[:22])
          and all(x == 0 for x in nums[22:]), f"n={len(nums)}")
    m = re.search(r'"pow_lc": \[(.*?)\]', d, re.S)
    nums = [int(x) for x in re.findall(r"-?\d+", m.group(1))]
    check("pow_lc[0:22]=255, rest 10",
          len(nums) == 100 and all(x == 255 for x in nums[:22])
          and all(x == 10 for x in nums[22:]), f"n={len(nums)}")
    m = re.search(r'"stages": \[(.*?)\n  \],', d, re.S)
    rows = re.findall(r"\[([0-9, ]+)\]", m.group(1))
    check("stages rows 0-5 all 17, rest all 0", len(rows) == 40
          and all(all(int(x) == 17 for x in rows[i].split(","))
                  for i in range(6))
          and all(all(int(x) == 0 for x in rows[i].split(","))
                  for i in range(6, 40)), f"rows={len(rows)}")
    # byte-stability: decode -> encode again == first encode
    p3 = os.path.join(tmp, "edited_rt2.sol")
    tool("encode", p2, "-o", p3)
    check("edited re-encode byte-stable",
          open(edited_sol, "rb").read() == open(p3, "rb").read())

    # ---------------------------------------------------------------- 6
    print("[6] auto-fix gates (encode repairs, verify reports)")
    # 6a: bad gem/ham pair is repaired on encode (game formula, method#314)
    bad = re.sub(r'"ham": 1009777,', '"ham": 5,', d, count=1)
    p = os.path.join(tmp, "badpair.txt")
    open(p, "w", encoding="utf-8").write(bad)
    pair_sol = os.path.join(tmp, "badpair.sol")
    r = tool("encode", p, "-o", pair_sol)
    check("bad gem/ham pair auto-fixed",
          r.returncode == 0 and "fixed:" in r.stdout
          and "gem/ham" in r.stdout,
          r.stderr.strip()[:80] if r.returncode else "")
    r = tool("verify", pair_sol)
    check("repaired gem/ham verifies, only tutorial warning remains",
          only_tutorial_warning(r),
          r.stdout.splitlines()[-1][:70])
    # 6b: demo level-cap clamp is repaired (full_version=false)
    bad = re.sub(r'"full_version": true,',
                 '"full_version": false,', d, count=1)
    # pow_lc renders one entry per line: force the first two caps to 1
    m = re.search(r'"pow_lc": \[\n((?:\s+-?\d+,\s*\n){2})', bad)
    check("setup: pow_lc head found", m is not None)
    if m:
        bad = bad[:m.start(1)] + "    1,\n    1,\n" + bad[m.end(1):]
    p = os.path.join(tmp, "clamp.txt")
    open(p, "w", encoding="utf-8").write(bad)
    clamp_sol = os.path.join(tmp, "clamp.sol")
    r = tool("encode", p, "-o", clamp_sol)
    check("demo level-cap clamp auto-fixed",
          r.returncode == 0 and "fixed:" in r.stdout
          and "pow_lc" in r.stdout,
          r.stderr.strip()[:80] if r.returncode else "")
    r = tool("verify", clamp_sol)
    check("raised caps verify, only tutorial warning remains", only_tutorial_warning(r),
          r.stdout.splitlines()[-1][:70])
    # 6c: act_reached/stages mismatch is repaired on encode; rows that are
    # all 17 ABOVE act_reached stay a warning (act not reached, game agrees)
    bad = re.sub(r'"act_reached": 6,', '"act_reached": 3,', d, count=1)
    zero_row = "    [" + ", ".join(["0"] * 16) + "],"
    m = re.search(r"    \[17, 17, 17, 17, 17, 17, 17, 17, 17, 17, 17, 17, "
                  r"17, 17, 17, 17\],", bad)
    check("setup: cleared act-1 row found", m is not None)
    if m:
        bad = bad[:m.start()] + zero_row + bad[m.end():]
    p = os.path.join(tmp, "actmis.txt")
    open(p, "w", encoding="utf-8").write(bad)
    actmis_sol = os.path.join(tmp, "actmis.sol")
    r = tool("encode", p, "-o", actmis_sol)
    check("act/stages mismatch auto-fixed",
          r.returncode == 0 and "fixed:" in r.stdout
          and "stages" in r.stdout,
          r.stderr.strip()[:80] if r.returncode else "")
    check("all-17 rows above act_reached still warned",
          "all 17 but act_reached=3" in r.stderr, r.stderr.strip()[:90])
    # 6d: unknown key warns but does not block
    bad = d.replace('"gem": 1000000,',
                    '"gem": 1000000,\n  "zz_extra": 5,', 1)
    p = os.path.join(tmp, "extra.txt")
    open(p, "w", encoding="utf-8").write(bad)
    extra_sol = os.path.join(tmp, "extra.sol")
    r = tool("encode", p, "-o", extra_sol)
    check("unknown key warned",
          r.returncode == 0 and "unknown key" in r.stderr
          and "zz_extra" in r.stderr, r.stderr.strip()[:90])
    # 6e: wrong-length stages row warns (but does not block)
    bad = re.sub(r"    \[17, 17, 17, 17, 17, 17, 17, 17, 17, 17, 17, 17, "
                 r"17, 17, 17, 17\],", "    [17, 17, 17, 17, 17],",
                 d, count=1)
    p = os.path.join(tmp, "shortrow.txt")
    open(p, "w", encoding="utf-8").write(bad)
    r = tool("encode", p, "-o", os.path.join(tmp, "shortrow.sol"))
    check("wrong-length stages row warned",
          r.returncode == 0 and "stages[0] has 5 cells" in r.stderr,
          r.stderr.strip()[:90])
    # 6f: --strict refuses a save that needs fixing (and writes nothing)
    strict_sol = os.path.join(tmp, "strict.sol")
    r = tool("encode", os.path.join(tmp, "badpair.txt"),
             "-o", strict_sol, "--strict")
    check("--strict refuses fix-needed save",
          r.returncode != 0 and "--strict" in r.stderr
          and not os.path.exists(strict_sol), r.stderr.strip()[:90])
    # 6g: --strict accepts a save that is already consistent
    clean_sol = os.path.join(tmp, "clean_strict.sol")
    r = tool("encode", txt, "-o", clean_sol, "--strict")
    check("--strict accepts clean save",
          r.returncode == 0 and os.path.exists(clean_sol),
          r.stderr.strip()[:80])

    # ---------------------------------------------------------------- 7
    print("[7] adversarial break-file battery (error vs auto-fix)")

    def build(name, mutate):
        """Render a deliberately broken .txt from the clean fixture text."""
        r0 = H.parse_text(open(txt, encoding="utf-8").read())
        mutate(r0)
        pth = os.path.join(tmp, name + ".txt")
        open(pth, "w", encoding="utf-8").write(
            H.render_text(r0, source=pth, fmt="sol", name="heroFighterX"))
        return pth

    def run(name, mutate, strict=False):
        pth = build(name, mutate)
        outp = os.path.join(tmp, name + ".sol")
        args = ["encode", pth, "-o", outp] + (["--strict"] if strict else [])
        return tool(*args), outp

    def decoded(outp):
        return H.decode(open(outp, "rb").read(), "sol")[1]

    # -- auto-fix: repaired, file written, values now consistent --------
    r, outp = run("a_swap", lambda s: (s.__setitem__("gem", 10077),
                                       s.__setitem__("ham", 300)))
    check("gem/ham swap repaired",
          r.returncode == 0 and "gem/ham" in r.stdout
          and decoded(outp)["ham"] == 40308
          and decoded(outp)["gem"] == 10077)
    r, outp = run("a_act99", lambda s: s.__setitem__("act_reached", 99))
    g = decoded(outp)
    check("act 99 clamped to 40 + all rows cleared",
          r.returncode == 0 and g["act_reached"] == 40
          and len(g["stages"]) == 40
          and all(all(c == 17 for c in row) for row in g["stages"]))
    r, outp = run("a_actneg", lambda s: s.__setitem__("act_reached", -5))
    g = decoded(outp)
    check("act -5 clamped to 0 (rows untouched)",
          r.returncode == 0 and g["act_reached"] == 0
          and all(c == 0 for c in g["stages"][0]))
    r, outp = run("a_act2", lambda s: s.__setitem__("act_reached", 2))
    g = decoded(outp)
    check("rows below act_reached filled with 17",
          r.returncode == 0
          and all(c == 17 for c in g["stages"][0])
          and all(c == 17 for c in g["stages"][1])
          and all(c == 0 for c in g["stages"][2]))
    r, outp = run("a_act40", lambda s: s.__setitem__("act_reached", 40))
    g = decoded(outp)
    check("story act alone does not fabricate star-tier hero rewards",
          r.returncode == 0 and g["pow_c"][1:22] == [0]*21)
    r, outp = run("a_rev", lambda s: (s.__setitem__("act_reached", 1),
                                      s["pow_c"].__setitem__(4, 50000)))
    g = decoded(outp)
    check("reverse coherence: premium-path hero kept, no unlock note",
          r.returncode == 0 and "unlocked" not in r.stdout
          and g["pow_c"][4] == 50000 and g["pow_c"][3] == 0)
    r, outp = run("a_clamp", lambda s: (s["pow_c"].__setitem__(0, 50500),
                                        s["pow_c"].__setitem__(1, -1000),
                                        s["pow_c"].__setitem__(2, 999999)))
    g = decoded(outp)
    check("pow_c positive values preserved; negative values locked",
          r.returncode == 0 and g["pow_c"][0] == 50500
          and g["pow_c"][1] == 0 and g["pow_c"][2] == 999999)
    r, outp = run("a_demo", lambda s: (s.__setitem__("full_version", False),
                                       s["pow_lc"].__setitem__(0, 1),
                                       s["pow_c"].__setitem__(0, 50000)))
    g = decoded(outp)
    check("demo cap raised to hero level",
          r.returncode == 0 and "pow_lc" in r.stdout
          and g["pow_lc"][0] == 50 and g["pow_c"][0] == 50000)
    r, outp = run("a_intfloat", lambda s: s.__setitem__("gem", 300.0))
    g = decoded(outp)
    check("integral double coerced to int",
          r.returncode == 0 and "coerced" in r.stdout
          and g["gem"] == 300 and isinstance(g["gem"], int))
    r, outp = run("a_shortstages",
                  lambda s: s.__setitem__("stages", s["stages"][:30]))
    g = decoded(outp)
    check("short stages padded back to 40 rows",
          r.returncode == 0 and "padded" in r.stdout
          and len(g["stages"]) == 40 and g["stages"][35] == [0] * 16)

    # -- schema errors: refused, nothing written ------------------------
    r, outp = run("e_nogem", lambda s: s.pop("gem"))
    check("missing key rejected",
          r.returncode != 0 and "missing key 'gem'" in r.stderr
          and not os.path.exists(outp), r.stderr.strip()[:80])
    for idx, (label, key, val, needle) in enumerate((
            ("str at int field", "gem", "100", "expected int"),
            ("int at str field", "player_name", 123, "expected str"),
            ("bool at int field", "energy", True, "expected int"),
            ("int at bool field", "full_version", 1, "expected bool"),
            ("fractional double at int field", "gem", 1.5,
             "not a whole number"))):
        r, outp = run(f"e_type{idx}",
                      lambda s, k=key, v=val: s.__setitem__(k, v))
        check(f"reject {label}",
              r.returncode != 0 and needle in r.stderr
              and not os.path.exists(outp), r.stderr.strip()[:80])
    r, outp = run("e_shortpow",
                  lambda s: s.__setitem__("pow_c", s["pow_c"][:5]))
    g = H.decode(open(outp, "rb").read(), "sol")[1] if r.returncode == 0 else {}
    check("short pow_c normalized with locked zeros",
          r.returncode == 0 and len(g["pow_c"]) >= H.HERO_SLOTS
          and g["pow_c"][5:22] == [0]*17, r.stderr.strip()[:80])
    r, outp = run("e_shortcards",
                  lambda s: s.__setitem__("cards_num", s["cards_num"][:10]))
    check("short cards_num rejected",
          r.returncode != 0 and "cards_num" in r.stderr
          and not os.path.exists(outp), r.stderr.strip()[:80])
    r, outp = run("e_shortstages",
                  lambda s: s.__setitem__("stages", [["x"]]))
    check("bad stages cell rejected",
          r.returncode != 0 and "stages[0]" in r.stderr
          and not os.path.exists(outp), r.stderr.strip()[:80])

    # -- warn-only: file written, verify still reports -------------------
    r, outp = run("w_extra", lambda s: s.__setitem__("zz_extra", 5))
    check("extra key: written + warned",
          r.returncode == 0 and os.path.exists(outp)
          and "zz_extra" in r.stderr, r.stderr.strip()[:80])
    r, outp = run("w_rowlen", lambda s: s["stages"].__setitem__(5, [0] * 5))
    check("wrong row length: written + warned",
          r.returncode == 0 and os.path.exists(outp)
          and "stages[5] has 5 cells" in r.stderr, r.stderr.strip()[:80])

    # -- verify: structure gate -----------------------------------------
    r = tool("verify", FIXTURE)
    check("verify: structure OK on fixture", "structure : OK" in r.stdout)
    r0 = H.parse_text(open(txt, encoding="utf-8").read())
    r0["gem"] = "oops"                     # structurally bad save on disk
    badstruct = os.path.join(tmp, "badstruct.sol")
    open(badstruct, "wb").write(H.encode(r0, "sol", "heroFighterX"))
    r = tool("verify", badstruct)
    check("verify: flags structure errors, exit 1",
          r.returncode != 0 and "structure : 1 error(s)" in r.stdout
          and "expected int" in r.stdout,
          r.stdout.splitlines()[3][:70] if len(r.stdout.splitlines()) > 3
          else "")

    # Compact hero arrays and real fractional gameplay/UI fields.
    import copy
    compact = copy.deepcopy(H.decode(fixture_bytes, "sol")[1])
    compact["pow_c"] = [2101, 2643, 2661]
    compact["tutorial_done"] = 10
    compact["intro_done"] = True
    compact["dir_s"] = 0.8796835129500264
    compact["buttons_s"] = 0.8128447743370869
    compact["total_min"] = 3.006060606060606
    compact_in = os.path.join(tmp, "compact.hfxsave")
    compact_txt = os.path.join(tmp, "compact.txt")
    compact_out = os.path.join(tmp, "compact-edited.hfxsave")
    open(compact_in, "wb").write(H.encode(compact, "hfxsave"))
    r = tool("verify", compact_in)
    check("compact genuine-style save verifies", r.returncode == 0, r.stderr)
    r = tool("decode", compact_in, "-o", compact_txt)
    displayed = open(compact_txt, encoding="utf-8").read()
    check("compact decode shows 100 editable slots",
          r.returncode == 0 and H.parse_text(displayed)["pow_c"] == [2101,2643,2661]+[0]*97)
    check("compact decode labels three unlocked, nineteen locked and 78 spare",
          displayed.count("): level 2 (+") == 3 and displayed.count("): locked") == 19 and displayed.count("# spare slot (no hero)") == 78)
    check("annotated rendering does not mutate source", len(compact["pow_c"]) == 3)
    raw_txt = os.path.join(tmp, "compact-raw.txt")
    open(raw_txt, "w", encoding="utf-8").write(H.render_text(compact, compact_in, "hfxsave", None, notes=False))
    r = tool("encode", raw_txt, "--no-progress-inference", "--set-hero", "azrael=25", "-o", compact_out)
    check("named edit extends a short hero array", r.returncode == 0, r.stderr)
    if r.returncode == 0:
        c = H.decode(open(compact_out, "rb").read(), "hfxsave")[1]
        check("named edit preserves existing raw XP and other locked slots",
              c["pow_c"] == [2101,2643,2661]+[0]*18+[25000]+[0]*78)
        check("three fractional numeric fields preserved",
              all(H.deep_equal(c[k], compact[k]) for k in ("dir_s","buttons_s","total_min")))
        check("named hero cap raised", c["pow_lc"][21] >= 25)
    for key in ("dir_s","buttons_s","total_min"):
        broken = copy.deepcopy(compact)
        broken[key] = True
        check("reject bool for "+key, any(key in e for e in H.validate_schema(broken)))

    # ---------------------------------------------------------------- 9
    print("[9] Phase 9 compatibility regressions")
    from pathlib import Path
    import copy
    base = H.decode(fixture_bytes, "sol")[1]
    def phase9_text(label, obj, fmt="sol"):
        path = Path(tmp) / (label + ".txt")
        path.write_text(H.render_text(obj, label, fmt, "heroFighterX"),
                        encoding="utf-8")
        return str(path)
    def check_blob(label, result, output, fmt, expected):
        ok = result.returncode == 0 and output.exists()
        if ok:
            blob = output.read_bytes()
            ok = H.detect_format(blob) == fmt and H.deep_equal(
                H.decode(blob, fmt)[1], expected)
        check(label, ok, result.stderr[:110])
    p9 = Path(tmp)
    edited = copy.deepcopy(base)
    edited["pow_c"][16] = 1000  # Raye
    edited["cards_num"][0] = 300
    src = phase9_text("phase9-raye-card", edited)
    dst = p9 / "phase9-raye-card.hfxsave"
    r = tool("encode", src, "-o", str(dst))
    check_blob("extension selects HFXSAVE1 (Raye/card edit)", r, dst,
               "hfxsave", edited)
    check("HFXSAVE1 magic independent of decoder", dst.read_bytes()[:8] == b"HFXSAVE1")
    r = tool("verify", str(dst))
    check("HFXSAVE1 verify succeeds", r.returncode == 0)
    dst2 = p9 / "wrong-extension.hfxsave"
    dst2.write_bytes(fixture_bytes)
    r = tool("verify", str(dst2))
    check("verify rejects mislabeled SOL", r.returncode != 0
          and "disagrees with actual sol" in r.stdout)
    dst3 = p9 / "conflict.hfxsave"
    r = tool("encode", src, "--format", "sol", "-o", str(dst3))
    check("explicit conflicting format rejected", r.returncode != 0 and not dst3.exists())
    src2 = phase9_text("phase9-source-hfx", base, "hfxsave")
    r = tool("encode", src2)
    check_blob("default output follows decoded source format", r,
               p9 / "phase9-source-hfx.hfxsave", "hfxsave", base)
    for missing in (("ann",), ("iha",), ("ann", "iha")):
        variant = copy.deepcopy(base)
        for k in missing: variant.pop(k)
        label = "without-" + "-".join(missing)
        vin = p9 / (label + ".hfxsave")
        vin.write_bytes(H.encode_hfxsave(variant))
        vtxt = p9 / (label + ".txt")
        r = tool("decode", str(vin), "-o", str(vtxt))
        check("decode " + label, r.returncode == 0)
        vout = p9 / (label + "-out.hfxsave")
        r = tool("encode", str(vtxt), "--strict", "-o", str(vout))
        check_blob("preserve absence " + label, r, vout, "hfxsave", variant)
    mixed = copy.deepcopy(base)
    mixed["referrals"] = H.AmfArray([1, H.UNDEFINED], {"friend": "x", "nested": H.AmfArray([3], {"name": True})})
    mixed["new_field"] = {"a": [1, 2]}
    src = phase9_text("phase9-mixed", mixed, "hfxsave")
    dst = p9 / "phase9-mixed.hfxsave"
    r = tool("encode", src, "--strict", "-o", str(dst))
    check_blob("mixed arrays, unknown keys and undefined preserved", r, dst,
               "hfxsave", mixed)
    check("unknown field warning is honest", "game behavior unverified" in r.stderr)
    # Hand-assembled AMF3 vectors: reused trait and reused string.
    trait = bytes.fromhex("0a0b0103610a0b01036b04010103620a050204020101")
    try:
        v = H.decode_hfxsave(b"HFXSAVE1" + trait)
        trait_ok = v == {"a": {"k": 1}, "b": {"k": 2}}
    except H.SaveError:
        trait_ok = False
    check("anonymous object trait and string references decoded", trait_ok)
    # Test a reference in the associative-name table directly.
    raw = bytes.fromhex("0905036b04010109030004020104030404")
    try:
        v = H.Reader(raw).value()
        refs_ok = v.assoc == {"k": 1} and isinstance(v[0], H.AmfArray) and v[0].assoc == {"k": 2} and list(v[0]) == [3] and v[1] == 4
    except H.SaveError:
        refs_ok = False
    check("associative string reference decoded", refs_ok)
    try:
        v = H.decode_hfxsave(b"HFXSAVE1" + bytes.fromhex("0a0b0103610901036b09020101"))
        H.check_acyclic(v)
        cyclic = False
    except H.SaveError:
        cyclic = True
    check("cycle in associative array rejected", cyclic)
    # Advance deliberately rather than inferring story completion from a
    # hero that might have been unlocked via another game path.
    src = phase9_text("phase9-advanced", base)
    dst = p9 / "phase9-advanced.hfxsave"
    r = tool("encode", src, "--complete-through-act", "7", "-o", str(dst))
    g = H.decode_hfxsave(dst.read_bytes()) if dst.exists() else {}
    check("explicit completion updates act, stage rows and tutorial",
          r.returncode == 0 and g["act_reached"] == 7
          and all(row == [17]*16 for row in g["stages"][:7])
          and g["tutorial_done"] == 10 and g["intro_done"] is True
          and g["pow_c"][1:3] == [1000,1000] and g["pow_c"][4] == 0)
    dst = p9 / "phase9-tutorial.hfxsave"
    r = tool("encode", src, "--finish-tutorial", "-o", str(dst))
    g = H.decode_hfxsave(dst.read_bytes()) if dst.exists() else {}
    check("finish tutorial without modifying act progress",
          r.returncode == 0 and g["act_reached"] == 0
          and g["tutorial_done"] == 10 and g["intro_done"] is True)
    dst = p9 / "phase9-invalid-act.hfxsave"
    r = tool("encode", src, "--complete-through-act", "41", "-o", str(dst))
    check("invalid completion rejected", r.returncode != 0 and not dst.exists())
    src = phase9_text("phase9-hero-choice", edited)
    dst = p9 / "phase9-hero-choice.hfxsave"
    r = tool("encode", src, "-o", str(dst))
    g = H.decode_hfxsave(dst.read_bytes()) if dst.exists() else {}
    check("explicit Raye unlock does not invent act progress",
          r.returncode == 0 and g["act_reached"] == 0 and g["pow_c"][16] == 1000)
    proof = Path(HERE) / "proof" / "HeroFighterX_maxed.hfxsave"
    if proof.exists():
        pb = proof.read_bytes()
        pr = H.decode_hfxsave(pb)
        check("existing maxed proof is byte-identical", H.encode_hfxsave(pr) == pb)
        check("existing maxed proof needs no repairs", H.auto_fix(pr) == [])
        check("existing proof verify succeeds", tool("verify", str(proof)).returncode == 0)
    else:
        print("  SKIP proof file absent (standalone distribution)")

    # ---------------------------------------------------------------- 10
    print("[10/12] Named heroes and verified r8 stage policy")
    src = phase9_text("phase10-source", base)
    dst = p9 / "phase10-battle.hfxsave"
    # Column 4 and N+1 encoding independently verified in Phase 11.
    r = tool("encode", src, "--complete-through-battle", "5:3",
             "--battle-column", "4", "-o", str(dst))
    g = H.decode_hfxsave(dst.read_bytes()) if dst.exists() else {}
    check("battle 5:3 completes earlier acts and selected counter",
          r.returncode == 0 and g["act_reached"] == 4
          and g["stages"][:4] == [[17]*16]*4
          and g["stages"][4] == [0,6,4,0,4,0,6,1]+[0]*8
          and g["stages"][5:] == [[0]*16]*35)
    check("battle completion applies known hero and tutorial consistency",
          g["pow_c"][1:3] == [1000,1000] and g["pow_c"][3:22] == [0]*19
          and g["tutorial_done"] == 10 and g["intro_done"] is True
          and g["need_hard_beat"] == 2)
    check("battle output verifies", tool("verify", str(dst)).returncode == 0)
    source2 = phase9_text("phase10-raw", g, "hfxsave")
    dest2 = p9 / "phase10-lower.hfxsave"
    r = tool("encode", source2, "--complete-through-battle", "5:1",
             "--complete-through-battle", "2:1", "--battle-column", "4",
             "-o", str(dest2))
    check("earlier or lower targets cannot regress existing progress",
          r.returncode == 0 and dest2.read_bytes() == dst.read_bytes())
    # Manual edit of a verified counter is auto-filled by default.
    changed = copy.deepcopy(base)
    changed["stages"][4][4] = 4
    changed["stages"][4][6] = 2
    source3 = phase9_text("phase10-manual", changed)
    dest3 = p9 / "phase10-inferred.hfxsave"
    r = tool("encode", source3, "--infer-battle-progress", "--battle-column", "4",
             "-o", str(dest3))
    h = H.decode_hfxsave(dest3.read_bytes()) if dest3.exists() else {}
    check("manual later counter infers four prerequisite acts",
          r.returncode == 0 and h["act_reached"] == 4 and
          h["stages"][:4] == [[17]*16]*4 and h["stages"][4][4] == 4)
    check("inference fills cross-mode prerequisites and tutorial flags",
          h["stages"][4] == [0,6,4,0,4,0,6,1]+[0]*8 and h["tutorial_done"] == 10)
    dest4 = p9 / "phase10-default.hfxsave"
    r = tool("encode", source3, "-o", str(dest4))
    check("default encode infers verified layout",
          r.returncode == 0 and H.decode_hfxsave(dest4.read_bytes())["act_reached"] == 4)
    r = tool("encode", source3, "--no-progress-inference", "-o", str(dest4))
    check("raw opt-out preserves manual cells without act inference",
          r.returncode == 0 and H.decode_hfxsave(dest4.read_bytes())["act_reached"] == 0)
    strict_dest = p9 / "phase10-strict.hfxsave"
    r = tool("encode", source3, "--infer-battle-progress", "--battle-column", "4",
             "--strict", "-o", str(strict_dest))
    check("strict mode refuses implicit prerequisite repair",
          r.returncode != 0 and not strict_dest.exists() and "--strict" in r.stderr)
    complete_row = copy.deepcopy(base)
    complete_row["stages"][4] = [17]*16
    r = tool("encode", phase9_text("phase10-full-row", complete_row),
             "--infer-battle-progress", "--battle-column", "4", "-o", str(dest3))
    h = H.decode_hfxsave(dest3.read_bytes())
    check("full marked row advances cleared-act count through that row",
          r.returncode == 0 and h["act_reached"] == 5 and h["stages"][:5] == [[17]*16]*5)
    r = tool("encode", phase9_text("phase10-full-row-only", complete_row),
             "--infer-completed-acts", "-o", str(dest3))
    h = H.decode_hfxsave(dest3.read_bytes())
    check("completed-act inference works without any battle column",
          r.returncode == 0 and h["act_reached"] == 5 and
          h["stages"][:5] == [[17]*16]*5)
    partial = copy.deepcopy(base)
    partial["stages"][4][4] = 17
    r = tool("encode", phase9_text("phase10-partial-row-only", partial),
             "--infer-completed-acts", "-o", str(dest3))
    h = H.decode_hfxsave(dest3.read_bytes())
    check("one value of 17 does not imply complete act",
          r.returncode == 0 and h["act_reached"] == 0 and h["stages"][4][4] == 17)
    before = dest3.read_bytes()
    for label, flags in (
        ("dynamic act", ["--complete-through-battle","8:1"]),
        ("column too high", ["--complete-through-battle","5:3","--battle-column","16"]),
        ("zero act", ["--complete-through-battle","0:3","--battle-column","4"]),
        ("invalid battle", ["--complete-through-battle","5:10","--battle-column","4"]),
        ("malformed target", ["--complete-through-battle","five:3","--battle-column","4"]),
        ("column without command", ["--battle-column","4"]),
        ("unknown hero", ["--set-hero","unknown=1"]),
        ("out of range hero level", ["--set-hero","raye=268436"]),
        ("duplicate hero aliases", ["--set-hero","heater=1","--set-hero","hester=2"]),
    ):
        r = tool("encode", src, *flags, "-o", str(dest3))
        check("reject " + label + " without replacing existing file",
              r.returncode != 0 and dest3.read_bytes() == before)
    weird = copy.deepcopy(base)
    weird["stages"][4][4] = 99
    r = tool("encode", phase9_text("phase10-invalid-counter", weird),
             "--infer-battle-progress", "--battle-column", "4", "-o", str(dest3))
    check("reject counter outside explicit policy", r.returncode != 0
          and "r8 round bounds" in r.stderr and dest3.read_bytes() == before)
    short = copy.deepcopy(base)
    short["stages"][4] = [0]*5
    r = tool("encode", phase9_text("phase10-short-row", short),
             "--complete-through-battle", "5:3", "--battle-column", "4", "-o", str(dest3))
    check("reject ambiguous short row under counter policy",
          r.returncode != 0 and dest3.read_bytes() == before)
    heroes_out = p9 / "phase10-heroes.hfxsave"
    r = tool("encode", src, "--set-hero", "Azrael=50", "--set-hero", "Raye=1",
             "--set-hero", "Hester=12", "-o", str(heroes_out))
    h = H.decode_hfxsave(heroes_out.read_bytes()) if heroes_out.exists() else {}
    check("named heroes unlock independently with correct indices and caps",
          r.returncode == 0 and h["act_reached"] == 0
          and h["pow_c"][21] == 50000 and h["pow_c"][16] == 1000
          and h["pow_c"][15] == 12000 and h["pow_lc"][21] == 50
          and h["pow_lc"][15] == 12)
    check("named edit preserves unrelated hero and card values",
          h["pow_c"][0] == base["pow_c"][0] and h["cards_num"] == base["cards_num"])
    r = tool("encode", src, "--set-hero", "azrael=50", "--dry-run",
             "-o", str(dest3))
    check("dry run validates but does not replace existing save",
          r.returncode == 0 and "dry run" in r.stdout and dest3.read_bytes() == before)
    r = tool("progress-diff", FIXTURE, str(dst))
    check("progress-diff reports exact raw cell and act changes",
          r.returncode == 0 and "act_reached: 0 -> 4" in r.stdout
          and "stages[4][4] (act slot 5, raw column 4): 0 -> 4" in r.stdout)
    r = tool("progress-diff", FIXTURE, str(heroes_out))
    check("progress-diff names changed heroes",
          r.returncode == 0 and "pow_c[21] (azrael): 0 -> 50000" in r.stdout)
    r = tool("progress-diff", FIXTURE, FIXTURE)
    check("progress-diff identical saves reports no changes",
          r.returncode == 0 and r.stdout.strip().endswith("none"))
    r = tool("progress-diff", FIXTURE, str(p9 / "does-not-exist.hfxsave"))
    check("progress-diff rejects unreadable save", r.returncode != 0)

    print("[12] Verified r8 stage graph")
    counts = [[6,3,3,1,3,0,0,1],[0,6,4,1,4,1,6,1],
              [0,12,6,1,6,1,12,1],[0,16,12,1,8,1,16,1],
              [0,16,12,1,9,1,16,1],[0,16,12,1,12,1,16,1],
              [0,16,16,1,16,1,16,1]]
    check("316 actual rounds across seven static acts",
          [[len(m) for m in a] for a in H.R8_STAGES] == counts
          and sum(map(sum, counts)) == 316)
    for a, modes in enumerate(H.R8_STAGES):
        for m, rounds in enumerate(modes):
            for rn in range(1,len(rounds)+1):
                try:
                    cl = H.r8_closure(a, [(m,rn)])
                    ok = (m,rn) in cl and all(
                        (rm,rr) in cl for pm,pr in cl
                        for rm,rr in H.r8_dependencies(a,pm,pr))
                    ok = ok and all((pm,pr-1) in cl for pm,pr in cl if pr>1)
                    v=copy.deepcopy(base)
                    H.r8_progress(v, [(a,m,rn)])
                    H.auto_fix(v)
                    orig_v=copy.deepcopy(v)
                    H.r8_progress(v)
                    H.auto_fix(v)
                    ok=ok and H.deep_equal(v,orig_v)
                    ok=ok and all(v["stages"][a][pm]>=pr+1 for pm,pr in cl)
                    ok=ok and v["stages"][a+1:]==[[0]*16]*(39-a)
                except (H.SaveError, AssertionError, IndexError):
                    ok=False
                check(f"r8 Act {a+1} {H.MODES[m]} {rn} closure/idempotence",ok)
    r=tool("stage-plan","5:battle:3")
    check("stage plan exposes duel 5 mission 3 vs 5",
          r.returncode==0 and all(x in r.stdout for x in ("duel 5","mission 3","vs 5","battle 3"))
          and "battle 4" not in r.stdout)
    r=tool("stage-plan","7:story:1")
    check("story gate includes all competitive modes and tier 6 reward",
          r.returncode==0 and all(x in r.stdout for x in
             ("duel 16","mission 16","battle 16","tournament 1","vs 16","story 1 (reward tier 6)")))
    r=tool("encode",src,"--complete-through-stage","5:story:1","-o",str(dest4))
    h=H.decode_hfxsave(dest4.read_bytes())
    check("story completion advances act and leaves later rows alone",
          r.returncode==0 and h["act_reached"]==5 and h["stages"][:5]==[[17]*16]*5
          and h["stages"][5:]==[[0]*16]*35)
    r=tool("encode",src,"--complete-through-stage","5:battle:9","-o",str(dest4))
    h=H.decode_hfxsave(dest4.read_bytes())
    check("final battle does not itself clear story act",
          r.returncode==0 and h["act_reached"]==4 and h["stages"][4][4]==10
          and h["stages"][4][3]<=1)
    r=tool("encode",src,"--complete-through-stage","5:battle:10","-o",str(dest4))
    check("bounds reflect actual nine battles",r.returncode!=0)
    r=tool("encode",src,"--complete-through-battle","5:3","--set-hero","Azrael=50",
           "-o",str(dest4))
    h=H.decode_hfxsave(dest4.read_bytes())
    check("independent hero selection survives prerequisite completion",
          r.returncode==0 and h["pow_c"][21]==50000 and h["act_reached"]==4)

    # ---------------------------------------------------------------- 15
    print("[15] Final editor: sparse indexed arrays, editable comments and safe filenames")
    # Synthetic equivalents of user-reported exports; no account data or
    # private saves are required. Keep nested non-gameplay arrays untouched.
    gp = Path(tmp) / "final-editor"
    gp.mkdir()
    def guard_cli(*args):
        # Unlike the historical helper, NEVER add --overwrite automatically.
        return subprocess.run([sys.executable, TOOL, *map(str, args)],
                              capture_output=True, text=True)
    def get_save(path):
        return H.decode_hfxsave(path.read_bytes())
    sparse = copy.deepcopy(base)
    sparse["pow_c"] = H.AmfArray([2604, 2643, 2661, 12000],
                                  {"18": 120000, "21": 200000})
    sparse["pow_lc"] = [-1, 5, 6] + [10]*97
    sparse["cards_num"] = [1,1,1,1,0,0,0,2]+[0]*12
    sparse["full_version"] = True
    sparse["tutorial_done"] = 10
    sparse["intro_done"] = True
    sparse["act_reached"] = 0
    sparse["stages"] = [[0]*16 for _ in range(40)]
    sparse["current_lang"] = "en"
    sparse["music_on"] = True
    sparse["dir_s"] = 0.8796835129500264
    sparse["buttons_s"] = 0.8128447743370869
    sparse["total_min"] = 5.832323232323233
    sparse["stage_lv"] = [H.AmfArray([], {"1": H.AmfArray([], {"1": 58845})})]
    source = gp / "fresh.hfxsave"
    source.write_bytes(H.encode_hfxsave(sparse))
    original_bytes = source.read_bytes()
    r = guard_cli("decode", source)
    fresh = gp / "fresh.txt"
    check("default decode creates text", r.returncode == 0 and fresh.exists(), r.stderr)
    txt = fresh.read_text(encoding="utf-8")
    view = H.parse_text(txt)
    check("sparse numeric keys restored to correct hero slots",
          len(view["pow_c"]) == 100 and view["pow_c"][18] == 120000
          and view["pow_c"][21] == 200000 and not getattr(view["pow_c"], "assoc", {}))
    check("all 22 hero labels, 78 spare slots and 100 caps displayed",
          txt.count("# spare slot (no hero)") == 78 and len(view["pow_lc"]) == 100
          and "hero 22 (azrael): level 200" in txt
          and "hero 19 (livermore): level 120" in txt
          and "hero 5 (taylor): locked" in txt)
    check("fractional XP and settings retained on decode",
          view["pow_c"][:3] == [2604,2643,2661] and
          all(H.deep_equal(view[k], sparse[k]) for k in ("dir_s","buttons_s","total_min","stage_lv")))
    r = guard_cli("decode", source)
    check("default decode collision uses numbered output",
          r.returncode == 0 and (gp/"fresh(1).txt").read_bytes() == fresh.read_bytes())
    # The previous decoder produced this mixed padded representation and stale labels.
    old = copy.deepcopy(sparse)
    old["pow_c"] = H.AmfArray(list(sparse["pow_c"])+[0]*96, dict(sparse["pow_c"].assoc))
    for idx, value in ((14,10000),(15,60000),(18,50000),(20,400000),(21,30000)):
        old["pow_c"][idx] = value
    # Render raw associative structure without the new normalization/baseline.
    oldtxt = H.render_text(old, "synthetic.hfxsave", "hfxsave", None, notes=False)
    # Replace only the raw pow_c and card blocks with old annotated syntax.
    def replace_vector(text, key, lines):
        import re
        pat = r'(?ms)^  "'+key+r'": (?:array\(\{.*?^  \]\)|\[.*?^  \]|\[[^\n]*\]),'
        result, n = re.subn(pat, lambda _: lines, text, count=1)
        assert n == 1, key
        return result
    lines = ['  "pow_c": array({', '    "18": 120000,', '    "21": 200000,', '  }, [']
    for i,v in enumerate(old["pow_c"]):
        note = H._note_pow_c(i, v if i < 4 else 0)
        lines.append(f"    {v}"+("," if i<99 else "")+f"  # {note}")
    lines.append("  ]),")
    oldtxt = replace_vector(oldtxt, "pow_c", "\n".join(lines))
    wants = {9:90,11:90,12:90,14:30,17:5460,18:990,19:90}
    lines = ['  "cards_num": [']
    for i,v in enumerate(old["cards_num"]):
        lines.append(f"    {v}"+("," if i<19 else "")+f"  # card id {i}: {wants.get(i,v)} owned")
    lines.append("  ],")
    oldtxt = replace_vector(oldtxt, "cards_num", "\n".join(lines))
    edited_text = gp/"legacy.txt"; edited_text.write_text(oldtxt,encoding="utf-8")
    r = guard_cli("encode",edited_text)
    result = gp/"legacy.hfxsave"
    check("legacy mixed-array and card-comment edit encodes",r.returncode==0 and result.exists(),r.stderr)
    fixed = get_save(result)
    check("legacy duplicate numeric hero keys collapsed; higher values retained",
          [fixed["pow_c"][i] for i in (14,15,18,20,21)] == [10000,60000,120000,400000,200000]
          and not getattr(fixed["pow_c"],"assoc",{}))
    check("all seven comment-only card edits stored in binary",
          all(fixed["cards_num"][i] == n for i,n in wants.items()))
    check("hero caps synchronized including uncapped sentinel above 255",
          [fixed["pow_lc"][i] for i in (3,15,18,20,21)] == [12,60,120,255,200])
    check("all other keys preserved including nested associative caches",
          all(H.deep_equal(v,fixed[k]) for k,v in old.items()
              if k not in ("pow_c","pow_lc","cards_num")))
    r = guard_cli("decode",result)
    actual = gp/"legacy(1).txt"
    refreshed = actual.read_text(encoding="utf-8")
    check("redecode displays restored heroes and cards",
          r.returncode==0 and "200000,  # hero 22 (azrael): level 200" in refreshed
          and "5460,  # card id 17: 5460 owned" in refreshed)
    r = guard_cli("encode",actual)
    check("second encode byte-identical after recovery",
          r.returncode==0 and (gp/"legacy(1).hfxsave").read_bytes()==result.read_bytes())
    check("verify recovered save",guard_cli("verify",result).returncode==0)
    # Test edit-aware comments with their original-value baselines.
    def edit_guard(label, old_line, new_line, key, index, expected, flags=(), valid=True):
        inp=gp/(label+".txt"); out=gp/(label+".hfxsave")
        assert old_line in refreshed, old_line
        inp.write_text(refreshed.replace(old_line,new_line,1),encoding="utf-8")
        run=guard_cli("encode",inp,*flags)
        if not valid:
            check(label,run.returncode!=0 and not out.exists(),run.stderr)
            return
        check(label,run.returncode==0 and out.exists() and get_save(out)[key][index]==expected,run.stderr)
        run=guard_cli("decode",out)
        decoded=H.parse_text((gp/(label+"(1).txt")).read_text(encoding="utf-8"))
        check(label+" persists after decode",run.returncode==0 and decoded[key][index]==expected)
    cardline="30,  # card id 14: 30 owned"
    edit_guard("card-comment",cardline,"30,  # card id 14: 70 owned","cards_num",14,70)
    edit_guard("card-number",cardline,"80,  # card id 14: 30 owned","cards_num",14,80)
    edit_guard("card-zero",cardline,"30,  # card id 14: 0 owned","cards_num",14,0)
    edit_guard("card-higher",cardline,"40,  # card id 14: 75 owned","cards_num",14,75)
    edit_guard("card-strict-conflict",cardline,"40,  # card id 14: 75 owned","cards_num",14,0,("--strict",),False)
    edit_guard("card-invalid-fraction",cardline,"30,  # card id 14: 12.5 owned","cards_num",14,0,(),False)
    edit_guard("card-invalid-negative",cardline,"30,  # card id 14: -1 owned","cards_num",14,0,(),False)
    edit_guard("card-explicit-override",cardline,cardline,"cards_num",14,0,("--set-card","14=0"))
    hero="200000,  # hero 22 (azrael): level 200"
    edit_guard("hero-comment",hero,"200000,  # hero 22 (azrael): level 300","pow_c",21,300000)
    edit_guard("hero-number",hero,"120000,  # hero 22 (azrael): level 200","pow_c",21,120000)
    edit_guard("hero-shortcut",hero,"300,  # hero 22 (azrael): level 200","pow_c",21,300000)
    edit_guard("hero-higher",hero,"100000,  # hero 22 (azrael): level 300","pow_c",21,300000)
    edit_guard("hero-lock",hero,"200000,  # hero 22 (azrael): locked","pow_c",21,0)
    edit_guard("hero-invalid-fraction",hero,"200000,  # hero 22 (azrael): level 12.5","pow_c",21,0,(),False)
    edit_guard("hero-strict-conflict",hero,"100000,  # hero 22 (azrael): level 300","pow_c",21,0,("--strict",),False)
    edit_guard("hero-explicit-override",hero,hero,"pow_c",21,300000,("--set-hero","azrael=300"))
    # Mixed associative properties unrelated to numeric indexing survive.
    mixed = copy.deepcopy(fixed)
    mixed["cards_num"] = H.AmfArray([1,1,1,1],{"17":5460,"18":990,"19":90,"custom":True})
    mixed["pow_c"] = H.AmfArray([2604,2643,2661,12000],{"18":120000,"21":200000,"custom":"keep"})
    mi=gp/"mixed-sparse.hfxsave";mi.write_bytes(H.encode_hfxsave(mixed))
    r=guard_cli("decode",mi)
    mt=gp/"mixed-sparse.txt"
    mr=H.parse_text(mt.read_text(encoding="utf-8"))
    check("sparse cards and heroes keep nonnumeric associative properties",
          r.returncode==0 and mr["cards_num"][17:20]==[5460,990,90]
          and mr["pow_c"][21]==200000 and mr["cards_num"].assoc=={"custom":True}
          and mr["pow_c"].assoc=={"custom":"keep"})
    mt.write_text(mt.read_text(encoding="utf-8").replace(
        "5460,  # card id 17: 5460 owned","5460,  # card id 17: 500 owned").replace(
        hero,"200000,  # hero 22 (azrael): level 300"),encoding="utf-8")
    r=guard_cli("encode",mt)
    mg=get_save(gp/"mixed-sparse(1).hfxsave")
    check("mixed arrays support both comment edits",
          r.returncode==0 and mg["cards_num"][17]==500 and mg["pow_c"][21]==300000
          and mg["cards_num"].assoc=={"custom":True} and mg["pow_c"].assoc=={"custom":"keep"})
    # Filename protection and dry runs.
    r=guard_cli("encode",actual,"-o",gp/"wrong.txt")
    check("wrong binary suffix corrected",r.returncode==0 and (gp/"wrong.txt.hfxsave").exists() and not (gp/"wrong.txt").exists())
    r=guard_cli("decode",result,"-o",gp/"wrong.hfxsave")
    check("wrong text suffix corrected",r.returncode==0 and (gp/"wrong.hfxsave.txt").exists())
    target=gp/"repeat.hfxsave"
    guard_cli("encode",actual,"-o",target); saved=target.read_bytes()
    r=guard_cli("encode",actual,"-o",target)
    check("explicit output collision numbered without overwrite",
          r.returncode==0 and target.read_bytes()==saved and (gp/"repeat(1).hfxsave").exists())
    r=guard_cli("encode",actual,"-o",target,"--dry-run")
    check("dry run creates neither output nor backup",
          r.returncode==0 and not (gp/"repeat(2).hfxsave").exists() and not (gp/"repeat.hfxsave.bak").exists())
    r=guard_cli("encode",actual,"-o",target,"--overwrite")
    check("explicit overwrite backs up destination",r.returncode==0 and (gp/"repeat.hfxsave.bak").read_bytes()==saved)
    check("original binary never modified",source.read_bytes()==original_bytes)
    r=guard_cli("decode",source,"--stdout")
    check("stdout option preserved",r.returncode==0 and '"pow_c"' in r.stdout)
    # Published max proof is a test fixture, never a source of injected progress.
    proof_file=Path(HERE)/"proof"/"HeroFighterX_maxed.hfxsave"
    if proof_file.exists():
        maxbin=gp/"max.hfxsave"; maxbin.write_bytes(proof_file.read_bytes())
        r=guard_cli("decode",maxbin)
        s2=guard_cli("encode",gp/"max.txt")
        check("max proof full CLI round-trip byte-identical",
              r.returncode==s2.returncode==0 and (gp/"max(1).hfxsave").read_bytes()==maxbin.read_bytes())

    # ---------------------------------------------------------------- 8
    if "--ruffle" in sys.argv:
        print("[8] Ruffle import-compat (hfxsave output -> SaveFixture)")
        ok, notes = ruffle_import_check(tmp, edited_sol, fixture_bytes)
        for n in notes:
            print("      " + n)
        check("ruffle import-compat", ok)

    shutil.rmtree(tmp, ignore_errors=True)
    print(f"\nTESTS: {PASS} passed, {FAIL} failed")
    return 0 if FAIL == 0 else 1


def ruffle_import_check(tmp: str, edited_sol: str,
                        fixture_bytes: bytes):
    """Seed Route A's SaveFixture harness with hfxsave.py output.

    Stage 3 of route-a/tests/run_tests.py builds SaveFixture.as (openSave /
    applyImport against the real SharedObject path) and reports the key
    count + a content fingerprint.  We re-implement just enough of it:
    encode the fixture with the tool (byte-identical), open it (expect 52
    keys), then open an *edited* save (expect 52 keys again + stable
    fingerprint across two runs) and finally prove a tool-encoded save
    round-trips byte-identically through the harness's own flush.
    """
    notes = []
    route_a = os.path.join(HERE, "route-a")
    ruffle = os.environ.get("RUFFLE", "/tmp/opencode/hfx/ruffle/ruffle")
    if not os.path.exists(ruffle):
        return True, ["SKIP (no ruffle binary; set RUFFLE)"]
    flex = os.environ.get("FLEX_HOME", "/tmp/opencode/hfx/sdk/flex")
    mxmlc = os.path.join(flex, "bin", "mxmlc")
    if not os.path.exists(mxmlc):
        return True, [f"SKIP (no mxmlc at {mxmlc}; set FLEX_HOME)"]

    # build SaveFixture.as through the route-a helper
    sys.path.insert(0, route_a)
    sys.path.insert(0, os.path.join(route_a, "tests"))
    try:
        import run_tests as rt
    except Exception as exc:                       # pragma: no cover
        return False, [f"cannot import route-a tests: {exc}"]
    swf = rt.build_save_fixture_test()
    so_dir = rt.sharedobject_dir(swf)

    # run 1: tool-encoded byte-identical fixture
    rt._seed_save(so_dir, fixture_bytes)
    lines = rt.run_ruffle(swf, ruffle, 10)
    ok_a, checks = rt.check_trace_report(lines, "HFXFIX")
    info_a = rt._hfxfix_info(lines)
    notes.append("fixture via tool: " + " | ".join(checks))
    if info_a.get("defaultKeys") != "52":
        return False, notes + [
            f"FAIL tool-encoded fixture opened with "
            f"{info_a.get('defaultKeys')} keys, expected 52"]

    # run 2: hfxsave.py EDITED save -- must open with 52 keys
    rt._seed_save(so_dir, open(edited_sol, "rb").read())
    lines = rt.run_ruffle(swf, ruffle, 10)
    ok_b, checks_b = rt.check_trace_report(lines, "HFXFIX")
    info_b = rt._hfxfix_info(lines)
    notes.append("edited via tool: " + " | ".join(checks_b))
    if info_b.get("defaultKeys") != "52":
        return False, notes + [
            f"FAIL edited save opened with "
            f"{info_b.get('defaultKeys')} keys, expected 52"]
    fp_a, fp_b = info_a.get("fingerprint"), info_b.get("fingerprint")
    if not fp_a or fp_a == fp_b:
        return False, notes + [
            f"FAIL fingerprints should differ (edited): {fp_a} == {fp_b}"]
    # run 3: stability of the edited save across processes
    lines = rt.run_ruffle(swf, ruffle, 10)
    info_c = rt._hfxfix_info(lines)
    if info_b.get("fingerprint") != info_c.get("fingerprint"):
        return False, notes + [
            "FAIL edited fingerprint unstable across runs: "
            f"{info_b.get('fingerprint')} != {info_c.get('fingerprint')}"]
    notes.append(
        f"PASS edited save opens (52 keys), fingerprints "
        f"{fp_a} -> {fp_b} stable")
    return True, notes


if __name__ == "__main__":
    sys.exit(main())
