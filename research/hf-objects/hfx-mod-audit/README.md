# HFX Android Mod APK Audit

**Date:** 2026-12-07 · **Branch:** `oc/session-198` · **Tool:** `research/hf-objects/tools/swf-abc-diff`

Objective, reproducible bytecode-level audit of every genuine HFX (Hero Fighter X)
Android mod APK found this session, diffed against the official repackaged HFX
baseline. No result in this directory claims a mod is "safe"; `is_verified_safe`
is always false by design.

## Contents

| File | What it is |
|------|------------|
| `inventory.csv` / `inventory.json` | One row per APK: hashes, package, signer, game SWF, dedup group, diff counts, source URL |
| `REPORT.md` | Findings: per-mod verdict table, dedup, risk themes, notable hits |
| `PROOF.md` | Commands + verbatim key outputs proving the results |
| `SOURCES.md` | Provenance: where each APK was downloaded from |
| `LIMITATIONS.md` | Honest gap list — read before drawing conclusions |
| `reports/<mod>/` | Per-mod evidence: `diff.txt` (full method diff), `summary.json` (compact verdict/counts/risks), `apk-info.txt`, `sha256.txt` |

## Baseline (pinned)

| Artifact | SHA-256 |
|----------|---------|
| `HFX-FullVer-armv8.apk` (diff baseline) | `2c77513f9f7a27595f4cf985a37363c038b025eacc89c7e2374df7ca8adf290a` |
| `HFX-FullVer-armv7.apk` | `45d1b125a132f3a8ca79166eba0f728f5e9feb4ed560b28c23e166a7fdf8edd2` |
| baseline game SWF `assets/HeroFighterX_FullVer.swf` (FWS, 35,001,258 B) | `e02c8ae77ccbcf846dcc51c716e63ff706eff1d0d425cda297816f98f6c7ab97` |
| `HFv0.7+.zip` (PC v0.7+ baseline) | `4dcb2fce28d5a83cbe15a81ad537a6565dc2685438e148d0e37c8fe5593fc9f4` |

Baseline = official repackaged `HFX-FullVer` APK (Martial Studio Limited
SelfSign, package `air.com.martialstudio.herofighterx1`, v1.091). All 11 mods
are diffed against the armv8 baseline APK.

## Scope

- **11 mod APKs** acquired and analyzed (see `inventory.csv`).
- **9 unique game SWFs** after sha256 dedup (armv7/armv8 twins are identical).
- Every APK: `apk-info` + `extract-swf` + full `diff` vs baseline, reports in
  `reports/`.
- PC-side v0.7 work (container fixes, encrypted-PE handling, PC batch) lives in
  `../tools/swf-abc-diff/batch-validation/` — not duplicated here.

## Reproduce

```bash
cd research/hf-abc-diff 2>/dev/null || cd research/hf-objects/tools/swf-abc-diff
python -m unittest discover -s tests          # 84 tests, must be OK
python -m swf_abc_diff.cli apk-info <mod.apk>
python -m swf_abc_diff.cli extract-swf --entry <game.swf> <mod.apk> -o out.swf
python -m swf_abc_diff.cli diff HFX-FullVer-armv8.apk <mod.apk>
```

APKs and extracted SWFs are intentionally **not** committed (multi-hundred-MB);
hashes are in `inventory.csv` / `reports/*/sha256.txt`.
