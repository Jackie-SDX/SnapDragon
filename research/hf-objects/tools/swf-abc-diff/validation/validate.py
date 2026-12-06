#!/usr/bin/env python3
"""Re-run #198 validation: hash inputs, self-diff, mod-diff, assert counts.

Usage (from tools/swf-abc-diff):
    python3 validation/validate.py

Requires the sample SWFs at the paths in manifest.json (or SAMPLES_DIR).
Exits 0 on success; 1 on assertion/hash failure.
"""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MANIFEST = json.loads((HERE / "manifest.json").read_text())
SAMPLES = Path(__import__("os").environ.get("SAMPLES_DIR", "/tmp/opencode/samples"))


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    sys.path.insert(0, str(ROOT))
    from swf_abc_diff.diff import diff_swfs
    from swf_abc_diff.report import result_to_json

    failures: list[str] = []

    def check(cond: bool, msg: str) -> None:
        if cond:
            print(f"  OK  {msg}")
        else:
            print(f"FAIL  {msg}")
            failures.append(msg)

    vanilla = SAMPLES / "HF_v0.7plus_vanilla.swf"
    mod = SAMPLES / "Iczzy_VS_Heater.swf"

    print("== input hashes ==")
    for key, path in (("vanilla_swf", vanilla), ("mod_swf", mod)):
        expected = MANIFEST["inputs"][key]["sha256"]
        actual = sha256(path) if path.is_file() else None
        check(actual == expected, f"{path.name} sha256 {actual} == {expected}")

    print("== vanilla self-diff ==")
    self_run = MANIFEST["runs"]["vanilla_self"]
    r_self = diff_swfs(vanilla, vanilla)
    s_self = r_self.summary_counts()
    check(r_self.analysis_complete, "self analysis_complete")
    check(r_self.verdict.category == "identical", f"self category {r_self.verdict.category}")
    for k, v in self_run["summary"].items():
        if k in s_self:
            check(s_self[k] == v, f"self summary[{k}]={s_self[k]} == {v}")
    js_self = result_to_json(r_self, include_unified=False)
    check(
        all("methods_unchanged" in b for b in js_self["blocks"]),
        "self JSON blocks have methods_unchanged",
    )

    print("== vanilla vs mod ==")
    mod_run = MANIFEST["runs"]["vanilla_vs_mod"]
    r_mod = diff_swfs(vanilla, mod)
    s_mod = r_mod.summary_counts()
    check(r_mod.analysis_complete, "mod analysis_complete")
    check(
        r_mod.verdict.category == "suspicious_changes_detected",
        f"mod category {r_mod.verdict.category}",
    )
    for k, v in mod_run["summary"].items():
        if k in s_mod:
            check(s_mod[k] == v, f"mod summary[{k}]={s_mod[k]} == {v}")
    check(s_mod["methods_unchanged"] > 0, "mod methods_unchanged > 0")
    check(s_mod["methods_added"] == 0 and s_mod["methods_removed"] == 0, "mod no phantom add/remove")
    js_mod = result_to_json(r_mod, include_unified=False)
    check(
        all("methods_unchanged" in b for b in js_mod["blocks"]),
        "mod JSON blocks have methods_unchanged",
    )
    risk0 = r_mod.risks[0].message if r_mod.risks else ""
    check("<orphan>.<orphan>" not in risk0, "risk example not double-prefixed")

    print()
    if failures:
        print(f"{len(failures)} check(s) failed")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
