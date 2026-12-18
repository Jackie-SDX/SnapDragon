#!/usr/bin/env python3
"""Runtime proof for the proof-of-work maxed save (proof/ files).

Seeds Route A's SaveFixture harness -- the real HFXBackup/HFXFormat game
code, run headless under Ruffle -- with the maxed .sol and checks:

  1. fixture baseline opens with 52 keys (harness sanity)
  2. maxed save opens with 52 keys -> game loader accepts it
  3. maxed fingerprint != fixture fingerprint -> values really differ
  4. full HFXFIX suite green on the maxed save: HFXSAVE1 export magic,
     export->import->applyImport round trip (53 keys w/ sentinel),
     malformed-import rejection, flush to disk

Usage (toolchain env from README):
  export FLEX_HOME=... HFX_CONF=... RUFFLE=...
  python3 proof/maxed_ruffle.py
"""
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROUTE_A = os.path.join(REPO, "route-a")
sys.path.insert(0, ROUTE_A)
sys.path.insert(0, os.path.join(ROUTE_A, "tests"))

import run_tests as rt  # noqa: E402

RUFFLE = os.environ.get("RUFFLE", "/tmp/opencode/hfx/ruffle/ruffle")
FIXTURE = os.path.join(ROUTE_A, "tests", "fixtures", "heroFighterX.sol")
MAXED_SOL = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "HeroFighterX_maxed.sol")
SWF = rt.build_save_fixture_test()


def run(sol_path):
    rt._seed_save(rt.sharedobject_dir(SWF), open(sol_path, "rb").read())
    lines = rt.run_ruffle(SWF, RUFFLE, 12)
    ok, checks = rt.check_trace_report(lines, "HFXFIX")
    info = rt._hfxfix_info(lines)
    return ok, checks, info


def main() -> int:
    ok_a, _, info_a = run(FIXTURE)
    print("[baseline fixture]")
    print("  keys:", info_a.get("defaultKeys"),
          "| fp:", info_a.get("fingerprint"),
          "| suite:", "PASS" if ok_a else "FAIL")

    ok_b, checks_b, info_b = run(MAXED_SOL)
    print("[MAXED proof save]")
    print("  keys:", info_b.get("defaultKeys"),
          "| fp:", info_b.get("fingerprint"),
          "| suite:", "PASS" if ok_b else "FAIL")
    for c in checks_b:
        print("   ", c)

    fails = []
    if info_a.get("defaultKeys") != "52":
        fails.append("fixture did not open with 52 keys")
    if info_b.get("defaultKeys") != "52":
        fails.append(f"maxed save opened with {info_b.get('defaultKeys')} "
                     "keys, expected 52")
    if not ok_b:
        fails.append("HFXFIX suite failed on maxed save")
    fp_a, fp_b = info_a.get("fingerprint"), info_b.get("fingerprint")
    if not fp_a or fp_a == fp_b:
        fails.append("maxed fingerprint equals fixture - values unchanged")

    if fails:
        print("\nRESULT: FAIL")
        for f in fails:
            print("  -", f)
        return 1
    print(f"\nRESULT: PASS - maxed save loads through real game code "
          f"(fingerprint {fp_a} -> {fp_b}), full HFXFIX suite green")
    return 0


if __name__ == "__main__":
    sys.exit(main())
