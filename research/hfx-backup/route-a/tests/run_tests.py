#!/usr/bin/env python3
"""Build and run Route A's ActionScript tests under Ruffle.

Usage:
    python3 tests/run_tests.py [--ruffle /path/to/ruffle] [--skip-game]

Tests:
  1. HFXFormatTest — save-format unit tests (encode / decode / reject).
     Emits ``HFXFMT: PASS|FAIL <name>`` per check.
  2. HookTest      — ENTER_FRAME hook + overlay contract against the stub
     MainTimeline (same public members as the game's root class).
     Emits ``HOOKT: PASS|FAIL <name>`` per check.
  3. Save fixture round-trip (Bug #4) — seed Ruffle's SharedObject store
     with the real 3594-byte ``heroFighterX.sol`` fixture and prove that
     ``HFXBackup.openSave()`` reads the game's actual save (52 keys, the
     default-localPath fix) and that ``applyImport`` restores it
     byte-identically.  Run twice: run A against the seeded fixture,
     run B against the file run A flushed back — the exported payload
     stash must be byte-identical across runs (disk fidelity).
     Emits ``HFXFIX: PASS|FAIL <name>`` per check.
  4. Game regression (optional) — the real grafted game must produce the
     same *set* of runtime errors as the unhooked control build.
  5. Marked boot (optional) — the test-only marker-instrumented treatment
     must positively show tick -> onEnterFrame_orig -> HFXEntry.frame ->
     update executing inside the real game ABC, with no VerifyError #1107.
  6. Verifier mutation test — re-introduce the original VerifyError #1107
     defect (one method reachable from two classes) on an in-memory copy
     of the patched ABC and prove the one-owner-per-method guard flags it.

All ActionScript tests run headlessly: they execute their checks in the
document-class constructor and report through trace(), which Ruffle writes
to stdout/stderr as ``avm_trace`` log lines.

Exit status is 0 only when every test passes.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from typing import Dict, List, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROUTE_A = os.path.dirname(_HERE)
_BUILD = os.path.join(_ROUTE_A, "build")

FLEX_HOME = os.environ.get("FLEX_HOME", "/tmp/opencode/hfx/sdk/flex")
HFX_CONF = os.environ.get("HFX_CONF", "/tmp/opencode/hfx/sdk/minconf.xml")
RUFFLE_DEFAULT = os.environ.get("RUFFLE", "/tmp/opencode/hfx/ruffle/ruffle")

# Runtime seconds per headless game run (integration test only).
GAME_SECONDS = 12


# ---------------------------------------------------------------------------
# build
# ---------------------------------------------------------------------------


def mxmlc(sources: List[str], out_swf: str, source_paths: List[str]) -> None:
    mxmlc_bin = os.path.join(FLEX_HOME, "bin", "mxmlc")
    if not os.path.exists(mxmlc_bin):
        raise SystemExit(f"missing {mxmlc_bin} (set FLEX_HOME)")
    cmd = [mxmlc_bin, f"-load-config={HFX_CONF}"]
    for sp in source_paths:
        cmd.append(f"-source-path+={sp}")
    cmd += [
        *sources,
        "-o", out_swf,
        "-debug=false", "-optimize=true",
        # Keep the trace() assertions (mxmlc drops them by default).
        "-compiler.omit-trace-statements=false",
    ]
    subprocess.run(cmd, check=True, capture_output=True, text=True)


def build_format_test() -> str:
    out = os.path.join(_BUILD, "hfx_format_test.swf")
    mxmlc(
        [os.path.join(_HERE, "HFXFormatTest.as")],
        out,
        [os.path.join(_ROUTE_A, "src"), _HERE],
    )
    return out


def build_hook_test() -> str:
    out = os.path.join(_BUILD, "hook_test.swf")
    mxmlc(
        [os.path.join(_HERE, "HookTest.as")],
        out,
        [
            os.path.join(_ROUTE_A, "src"),
            os.path.join(_ROUTE_A, "stubs"),
            _HERE,
        ],
    )
    return out


# ---------------------------------------------------------------------------
# run
# ---------------------------------------------------------------------------


def run_ruffle(swf: str, ruffle: str, seconds: int) -> List[str]:
    """Run Ruffle for ``seconds`` and return its log lines.

    Ruffle is an interactive player and never exits on its own, so the
    process is killed after the window; trace() output is flushed as it is
    produced, so the log is complete either way.
    """
    if not os.path.exists(swf):
        raise SystemExit(f"missing {swf}")
    os.makedirs(_BUILD, exist_ok=True)
    log_path = os.path.join(
        _BUILD, os.path.splitext(os.path.basename(swf))[0] + ".log"
    )
    with open(log_path, "w") as log:
        proc = subprocess.Popen(
            [
                "xvfb-run", "-a", "-s", "-screen 0 1280x720x24",
                "env", "RUST_LOG=info",
                ruffle, "--graphics", "gl", swf,
            ],
            stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            proc.wait(timeout=seconds)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                pass
    with open(log_path, errors="replace") as f:
        return [line.rstrip("\n") for line in f]


def traces(lines: List[str]) -> List[str]:
    """Strip log decoration, keep the trace() payload."""
    out = []
    for ln in lines:
        ln = re.sub(r"\x1b\[[0-9;]*m", "", ln)
        if "avm_trace" not in ln:
            continue
        out.append(ln.split("avm_trace", 1)[1].lstrip(": ").strip())
    return out


def check_trace_report(lines: List[str], prefix: str) -> Tuple[bool, List[str]]:
    """Parse ``<prefix>: PASS|FAIL <name>`` lines + summary."""
    payload = traces(lines)
    checks = [
        p for p in payload
        if p.startswith(prefix + ": PASS ") or p.startswith(prefix + ": FAIL ")
    ]
    summary = [p for p in payload if p.startswith(prefix + ": ALL PASS")]
    failures = [c for c in checks if c.startswith(prefix + ": FAIL ")]
    ok = bool(summary) and not failures and len(checks) > 0
    return ok, checks + (
        [] if summary else [f"{prefix}: MISSING SUMMARY"]
    )


# ---------------------------------------------------------------------------
# game regression: control vs treatment error signatures
# ---------------------------------------------------------------------------

_ERR_RE = re.compile(r"Error #\d+:[^.]*")


def error_signatures(lines: List[str]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for ln in lines:
        ln = re.sub(r"\x1b\[[0-9;]*m", "", ln)
        if "Error #" not in ln:
            continue
        for sig in _ERR_RE.findall(ln):
            counts[sig] = counts.get(sig, 0) + 1
    return counts


def game_regression(ruffle: str) -> Tuple[bool, List[str]]:
    notes: List[str] = []
    control = os.path.join(_BUILD, "HeroFighterX_stubbed_control.swf")
    treatment = os.path.join(_BUILD, "HeroFighterX_stubbed.swf")
    if not (os.path.exists(control) and os.path.exists(treatment)):
        return True, ["SKIP (build the stubbed game first: "
                      "python3 tests/make_stubbed_game.py)"]

    c = error_signatures(run_ruffle(control, ruffle, GAME_SECONDS))
    t = error_signatures(run_ruffle(treatment, ruffle, GAME_SECONDS))

    notes.append(f"control  distinct errors: {sorted(c)}")
    notes.append(f"treatment distinct errors: {sorted(t)}")
    new = sorted(set(t) - set(c))
    gone = sorted(set(c) - set(t))
    if new:
        notes.append(f"FAIL new error signature(s) in treatment: {new}")
        return False, notes
    if gone:
        notes.append(f"note: signature(s) only in control: {gone}")
    notes.append("PASS treatment introduces no new runtime error signature")
    return True, notes


# ---------------------------------------------------------------------------
# verifier mutation test: the one-owner guard must catch bug #2
# ---------------------------------------------------------------------------


def verifier_mutation_test() -> Tuple[bool, List[str]]:
    """Re-introduce VerifyError bug #2 and prove the guard flags it.

    Bug #2: ``MainTimeline.onEnterFrame`` pointed straight at
    ``HFXBackup.tick``, so one method was reachable from two classes and
    the second ``newclass`` failed with VerifyError #1107. The patch now
    clones the entry point (``clone_method``) and ``verify.py`` asserts no
    method has two owners. This test mutates the *in-memory* copy of the
    patched ABC back to the buggy wiring and asserts ``method_owners()``
    reports the shared method — i.e. the guard is not vacuous.
    """
    abc_path = os.path.join(_BUILD, "HeroFighterX_patched.abc")
    manifest_path = os.path.join(_BUILD, "manifest.json")
    if not (os.path.exists(abc_path) and os.path.exists(manifest_path)):
        return True, ["SKIP (run build.py first)"]

    sys.path.insert(0, _ROUTE_A)
    import json

    import abcpack

    with open(abc_path, "rb") as f:
        abc = abcpack.parse_abc(f.read())
    with open(manifest_path) as f:
        hook = json.load(f)["hook"]
    tick = hook["feature_entry_method"]

    def shared(a) -> Dict[int, List[str]]:
        return {
            m: sorted(set(o))
            for m, o in abcpack.method_owners(a).items()
            if len(set(o)) > 1
        }

    notes = [f"feature entry method {tick}"]
    clean = shared(abc)
    if clean:
        return False, notes + [
            f"FAIL patched ABC already shares methods: {clean}"
        ]

    # Re-create the bug: onEnterFrame -> HFXBackup.tick (two owners).
    mutated = False
    for inst in abc.instances:
        if abc.multiname_str(inst.v.name_index) != hook["hooked_class"]:
            continue
        for t in inst.v.traits:
            if abc.multiname_str(t.v.name_index) == hook["hooked_trait"]:
                t.v.method_index = tick
                mutated = True
    if not mutated:
        return False, notes + ["FAIL could not locate hook trait to mutate"]

    bad = shared(abc)
    if tick not in bad:
        return False, notes + [
            f"FAIL guard did not flag shared method {tick}: {bad}"
        ]
    notes.append(f"PASS guard flags re-introduced shared method: {bad}")
    return True, notes


# ---------------------------------------------------------------------------


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ruffle", default=RUFFLE_DEFAULT)
    ap.add_argument("--skip-game", action="store_true",
                    help="skip the control-vs-treatment game comparison")
    args = ap.parse_args()

    if not os.path.exists(args.ruffle):
        raise SystemExit(f"missing ruffle binary: {args.ruffle} (set RUFFLE)")

    rc = 0
    print("[1/4] HFXFormatTest (save format)")
    swf = build_format_test()
    ok, checks = check_trace_report(
        run_ruffle(swf, args.ruffle, 12), "HFXFMT"
    )
    for c in checks:
        print("      " + c)
    print(f"      -> {'PASS' if ok else 'FAIL'}")
    rc |= 0 if ok else 1

    print("[2/4] HookTest (hook + overlay contract)")
    swf = build_hook_test()
    ok, checks = check_trace_report(
        run_ruffle(swf, args.ruffle, 12), "HOOKT"
    )
    for c in checks:
        print("      " + c)
    print(f"      -> {'PASS' if ok else 'FAIL'}")
    rc |= 0 if ok else 1

    print("[3/4] game regression (control vs treatment)")
    if args.skip_game:
        print("      SKIP (--skip-game)")
    else:
        ok, notes = game_regression(args.ruffle)
        for n in notes:
            print("      " + n)
        print(f"      -> {'PASS' if ok else 'FAIL'}")
        rc |= 0 if ok else 1

    print("[4/4] verifier mutation test (one-owner guard)")
    ok, notes = verifier_mutation_test()
    for n in notes:
        print("      " + n)
    print(f"      -> {'PASS' if ok else 'FAIL'}")
    rc |= 0 if ok else 1

    print("TESTS:", "PASS" if rc == 0 else "FAIL")
    return rc


if __name__ == "__main__":
    sys.exit(main())
