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
     default-localPath fix — the pre-fix ``localPath="/"`` sees 0) and that
     ``applyImport`` rewrites and restores it losslessly.  Run twice: run A
     against the seeded fixture, run B against the ``.sol`` run A flushed
     back — the content fingerprint must match across processes (the ``.sol``
     bytes themselves are not canonical: key order changes on re-encode).
     Emits ``HFXFIX: PASS|FAIL <name>`` per check.
  4. Game regression (optional) — the real grafted game must produce the
     same *set* of runtime errors as the unhooked control build.
  5. Marked boot — the marker-instrumented treatment must positively show
     HFXBACKUP_TICK -> onEnterFrame_orig -> HFXEntry.frame -> update
     executing once per frame inside the real game ABC, with the original
     handler's exceptions rethrown unchanged and no VerifyError.
     Emits a PASS|FAIL line per property.
  6. Verifier mutation test — re-introduce the original VerifyError #1107
     defect (one method reachable from two classes) on an in-memory copy
     of the patched ABC and prove the one-owner-per-method guard flags it.

The marker-instrumented SWF used by stage 5 is produced by
``tests/make_stubbed_game.py`` (stage 5 skips when it is missing).

Stages 1-3 run their checks in the document class constructor and report
through trace(), which Ruffle writes to stdout/stderr as ``avm_trace`` log
lines; stage 5 asserts on the markers the instrumented game itself traces
while it plays.

Exit status is 0 only when every test passes.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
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


def build_save_fixture_test() -> str:
    out = os.path.join(_BUILD, "save_fixture_test.swf")
    mxmlc(
        [os.path.join(_HERE, "SaveFixture.as")],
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
            stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
        )
        try:
            proc.wait(timeout=seconds)
        except subprocess.TimeoutExpired:
            # xvfb-run launches both Xvfb and Ruffle. Stop the entire group
            # so neither child keeps writing into the next fixture run.
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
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
# bug #4: the real save must be readable and round-trip
# ---------------------------------------------------------------------------


def sharedobject_dir(swf: str) -> str:
    """Where Ruffle stores ``swf``'s SharedObjects (mirrors the player).

    Measured with strace: ``SharedObject.getLocal(name)`` resolves to
    ``$XDG_DATA_HOME/ruffle/SharedObjects/localhost/<swf path>/<name>.sol``
    -- the leading ``/`` of the absolute SWF path is dropped and the rest is
    appended to ``localhost``.
    """
    data_home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser(
        "~/.local/share"
    )
    return os.path.join(
        data_home, "ruffle", "SharedObjects", "localhost" + os.path.abspath(swf)
    )


def _seed_save(so_dir: str, sol_bytes: bytes) -> None:
    os.makedirs(so_dir, exist_ok=True)
    with open(os.path.join(so_dir, "heroFighterX.sol"), "wb") as fh:
        fh.write(sol_bytes)


def _read_sol(so_dir: str) -> bytes:
    path = os.path.join(so_dir, "heroFighterX.sol")
    with open(path, "rb") as fh:
        return fh.read()


def _hfxfix_info(lines: List[str]) -> Dict[str, str]:
    info: Dict[str, str] = {}
    for t in traces(lines):
        if not t.startswith("HFXFIX: INFO "):
            continue
        for kv in t[len("HFXFIX: INFO "):].split():
            if "=" in kv:
                k, v = kv.split("=", 1)
                info[k] = v
    return info


def save_fixture_roundtrip(ruffle: str) -> Tuple[bool, List[str]]:
    """Bug #4: ``openSave()``/``applyImport()`` against the real game save.

    Run A starts from the committed 3594-byte fixture (52 keys) and must
    prove the save is readable through the *fixed* localPath, that a mutated
    import really rewrites it, that the original is restored exactly, and
    that malformed imports are rejected without touching the save.  Run B
    then starts from the ``.sol`` run A flushed back: the content
    fingerprint must be identical, i.e. the whole export -> import -> flush
    cycle is lossless across processes.
    """
    notes: List[str] = []
    fixture = os.path.join(_HERE, "fixtures", "heroFighterX.sol")
    if not os.path.exists(fixture):
        return False, [f"missing fixture: {fixture}"]
    with open(fixture, "rb") as fh:
        seed = fh.read()
    notes.append(f"fixture: {len(seed)} bytes, seeded as heroFighterX.sol")

    swf = build_save_fixture_test()
    so_dir = sharedobject_dir(swf)

    # --- run A: seeded with the committed fixture -------------------------
    _seed_save(so_dir, seed)
    lines_a = run_ruffle(swf, ruffle, 10)
    ok_a, checks_a = check_trace_report(lines_a, "HFXFIX")
    info_a = _hfxfix_info(lines_a)
    notes.append("run A: " + " | ".join(checks_a))
    notes.append(
        "run A: defaultKeys="
        + info_a.get("defaultKeys", "?")
        + " slashKeys="
        + info_a.get("slashKeys", "?")
        + " (Bug #4 control: '/' must see 0)"
    )

    # --- run B: seeded with run A's flushed save -------------------------
    try:
        flushed = _read_sol(so_dir)
    except OSError as exc:
        return False, notes + [f"FAIL run A did not flush a save: {exc}"]
    notes.append(f"run A flushed {len(flushed)} bytes")
    _seed_save(so_dir, flushed)
    lines_b = run_ruffle(swf, ruffle, 10)
    ok_b, checks_b = check_trace_report(lines_b, "HFXFIX")
    info_b = _hfxfix_info(lines_b)
    notes.append("run B: " + " | ".join(checks_b))

    ok = ok_a and ok_b
    if info_a.get("slashKeys") != "0":
        ok = False
        notes.append(
            "FAIL discriminating control: localPath='/' saw "
            + str(info_a.get("slashKeys")) + " keys, expected 0"
        )
    if info_a.get("defaultKeys") != "52":
        ok = False
        notes.append(
            "FAIL openSave() saw " + str(info_a.get("defaultKeys"))
            + " keys, expected 52"
        )
    fp_a, fp_b = info_a.get("fingerprint"), info_b.get("fingerprint")
    if not fp_a or fp_a != fp_b:
        ok = False
        notes.append(f"FAIL fingerprint mismatch across runs: {fp_a} != {fp_b}")
    else:
        notes.append(f"PASS content fingerprint stable across runs: {fp_a}")
    return ok, notes


def marked_boot(ruffle: str) -> Tuple[bool, List[str]]:
    """Positive proof that the hook chain executes in the real game ABC.

    Runs the marker-instrumented treatment (``tests/make_stubbed_game.py``)
    and requires, per frame, the sequence

        HFXBACKUP_TICK -> onEnterFrame_orig -> HFXEntry.frame -> update

    with the original handler's exceptions rethrown unchanged
    (``RETHROW`` count == ``ORIG_ERR`` count), the overlay never breaking
    the loop (``NO_TL``/``UPDATE_ERR`` == 0) and no ``VerifyError``.
    """
    notes: List[str] = []
    swf = os.path.join(_BUILD, "HeroFighterX_stubbed_marked.swf")
    if not os.path.exists(swf):
        return True, ["SKIP (python3 tests/make_stubbed_game.py)"]

    lines = run_ruffle(swf, ruffle, GAME_SECONDS)
    raw = "\n".join(lines)
    # Markers that appear as a whole line, and markers whose line carries a
    # dynamic suffix (``<marker> <value>``).  ``HFXBACKUP_UPDATE`` is matched
    # exactly because the instrumented source also emits
    # ``HFXBACKUP_UPDATE TLNULL=...``.
    exact = (
        "HFXBACKUP_TICK", "HFXBACKUP_ORIG_OK", "HFXBACKUP_RETHROW",
        "HFXBACKUP_NO_TL", "HFXBACKUP_UPDATE", "HFXBACKUP_ENTRYPRE",
        "HFXBACKUP_ENTRYPOST",
    )
    suffixed = ("HFXBACKUP_ORIG_ERR", "HFXBACKUP_UPDATE_ERR")
    counts: Dict[str, int] = {}
    for t in traces(lines):
        if t in exact:
            counts[t] = counts.get(t, 0) + 1
        else:
            for m in suffixed:
                if t.startswith(m + " "):
                    counts[m] = counts.get(m, 0) + 1
    notes.append("markers: " + json.dumps(counts, sort_keys=True))

    ok = True

    def need(cond: bool, msg: str) -> None:
        nonlocal ok
        notes.append(("PASS " if cond else "FAIL ") + msg)
        if not cond:
            ok = False

    tick = counts.get("HFXBACKUP_TICK", 0)
    need(tick > 0, f"tick entered ({tick} frames)")
    need(
        counts.get("HFXBACKUP_ENTRYPRE", 0) == tick
        and counts.get("HFXBACKUP_ENTRYPOST", 0) == tick,
        "HFXEntry.frame ran for every tick",
    )
    need(counts.get("HFXBACKUP_UPDATE", 0) == tick, "update() ran for every tick")
    orig = counts.get("HFXBACKUP_ORIG_OK", 0) + counts.get("HFXBACKUP_ORIG_ERR", 0)
    need(orig == tick, f"original onEnterFrame ran for every tick ({orig}/{tick})")
    need(
        counts.get("HFXBACKUP_RETHROW", 0) == counts.get("HFXBACKUP_ORIG_ERR", 0),
        "game-side errors rethrown unchanged",
    )
    need(
        counts.get("HFXBACKUP_NO_TL", 0) == 0
        and counts.get("HFXBACKUP_UPDATE_ERR", 0) == 0,
        "overlay never broke the game loop",
    )
    need("VerifyError" not in raw, "no VerifyError in the marked run")
    notes.append("error signatures: " + json.dumps(error_signatures(lines), sort_keys=True))
    return ok, notes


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
    print("[1/6] HFXFormatTest (save format)")
    swf = build_format_test()
    ok, checks = check_trace_report(
        run_ruffle(swf, args.ruffle, 12), "HFXFMT"
    )
    for c in checks:
        print("      " + c)
    print(f"      -> {'PASS' if ok else 'FAIL'}")
    rc |= 0 if ok else 1

    print("[2/6] HookTest (hook + overlay contract)")
    swf = build_hook_test()
    ok, checks = check_trace_report(
        run_ruffle(swf, args.ruffle, 12), "HOOKT"
    )
    for c in checks:
        print("      " + c)
    print(f"      -> {'PASS' if ok else 'FAIL'}")
    rc |= 0 if ok else 1

    print("[3/6] SaveFixture (Bug #4: real save open + import round trip)")
    ok, notes = save_fixture_roundtrip(args.ruffle)
    for n in notes:
        print("      " + n)
    print(f"      -> {'PASS' if ok else 'FAIL'}")
    rc |= 0 if ok else 1

    print("[4/6] game regression (control vs treatment)")
    if args.skip_game:
        print("      SKIP (--skip-game)")
    else:
        ok, notes = game_regression(args.ruffle)
        for n in notes:
            print("      " + n)
        print(f"      -> {'PASS' if ok else 'FAIL'}")
        rc |= 0 if ok else 1

    print("[5/6] marked boot (hook chain in the real game ABC)")
    ok, notes = marked_boot(args.ruffle)
    for n in notes:
        print("      " + n)
    print(f"      -> {'PASS' if ok else 'FAIL'}")
    rc |= 0 if ok else 1

    print("[6/6] verifier mutation test (one-owner guard)")
    ok, notes = verifier_mutation_test()
    for n in notes:
        print("      " + n)
    print(f"      -> {'PASS' if ok else 'FAIL'}")
    rc |= 0 if ok else 1

    print("TESTS:", "PASS" if rc == 0 else "FAIL")
    return rc


if __name__ == "__main__":
    sys.exit(main())
