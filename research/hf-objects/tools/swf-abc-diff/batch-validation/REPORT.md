# HF Forum Mod Batch Validation (fid=37)

**Date:** 2026-12-06  
**Tool:** `swf-abc-diff` @ `oc/session-198`  
**Budget:** ~30 minutes wall-clock (well under the 50-minute cap)  
**Baseline:** official HF v0.7+ (`HFv0.7+.zip` → `HFv0.7+.exe` → vanilla SWF)

## Baseline verification

| Artifact | SHA-256 | Match |
|----------|---------|-------|
| `HFv0.7+.zip` | `4dcb2fce28d5a83cbe15a81ad537a6565dc2685438e148d0e37c8fe5593fc9f4` | ✓ pinned |
| vanilla SWF (tool-extracted) | `42aec5e683bdcabd5caf6181be5fe74618afe536ec62030734d9536fab1852a8` | ✓ pinned |

Unit tests: **51/51 OK**.

## Coverage

- **43 threads** scraped from `forumdisplay.php?fid=37` (3 pages).
- **21 MediaFire PC downloads** resolved and fetched (20 valid PE EXEs + 1 ZIP→EXE).
- **Skipped:** 6 mobile APKs (out of scope for this PC tool), 1 dead MediaFire link (404), 1 non-PE text download (`tid=372`), HF Workshop installers (tools, not mods), Mega/Google Drive links (not fetched this run — time-boxed).
- **20/20 PE mods analyzed** end-to-end: extract SWF → diff vs vanilla → text+JSON reports.

## Results summary

| Verdict | Count |
|---------|------:|
| `partial/suspicious_changes_detected` | 19 |
| `complete/suspicious_changes_detected` | 1 (Epic Mode) |
| `identical` / clean | **0** |

**Every tested mod differs from vanilla.** None is “verified safe” (`is_verified_safe` is always false by design).

### Per-mod table (see CSV/JSON for full hashes)

| TID | Mod | changed | ambiguous | risks | verdict |
|----:|-----|--------:|----------:|------:|---------|
| 242 | War_HFv0.7 | 7822 | 2260 | 3 | partial/suspicious |
| 322 | (Playable soldiers) | 7824 | 2260 | 3 | partial/suspicious |
| 326 | 7DN_v0.007b | 7824 | 2260 | 3 | partial/suspicious |
| 328 | HFE_v0.7.9_BDE | 7825 | 2260 | 6 | partial/suspicious |
| 328 | HFEv0.7_BD_Skin | 7824 | 2260 | 4 | partial/suspicious |
| 328 | HFE_v0.65_BD_Skin | 7824 | 2260 | 4 | partial/suspicious |
| 328 | HFE_v0.3_BD_Skin | 7824 | 2260 | 4 | partial/suspicious |
| 328 | HFE0.1.5_BD_Skin_Beach | 7824 | 2260 | 3 | partial/suspicious |
| 330 | HFE_v0.3_Azreal+ | 7824 | 2260 | 4 | partial/suspicious |
| 337 | HFZ | 7822 | 2260 | 4 | partial/suspicious |
| 370 | Promised Mystery 1.5.6 | 7826 | 2260 | 4 | partial/suspicious |
| 370 | Promised Mystery 1.5.6 (简洁) | 7826 | 2260 | 4 | partial/suspicious |
| 370 | Promised Mystery 1.7.0 | 7826 | 2260 | 4 | partial/suspicious |
| 370 | Promised Mystery 1.8.5 | 7826 | 2260 | 4 | partial/suspicious |
| 382 | HF-EX V0.2.5 | 7827 | 2260 | 8 | partial/suspicious |
| 459 | ASL_v1.4.7 | 7823 | 2260 | 3 | partial/suspicious |
| 460 | Shining_Shooting_Star_v1.9.6 | 7822 | 2260 | 3 | partial/suspicious |
| 472 | HF-_Lunar_gravity | 7827 | 2260 | 10 | partial/suspicious |
| 473 | HFE_Random_Version_V0.1.1 | 7836 | 2260 | 20 | partial/suspicious |
| 498 | HFv0.7+_Epic_Mode_3.9 | **34** | 0 | 32 | **complete**/suspicious |

`ambiguous` = 2260 unreferenced-method correspondences the matcher refuses to force-pair (reported honestly, excluded from confirmed counts). This is expected for full HF rebuilds vs vanilla.

## Recurring findings (evidence-backed)

1. **`allowDomain` / `allowInsecureDomain` bytecode changes** in `_Console_mx_managers_SystemManager` — present in essentially every mod (~5231 modified methods). Common across the HF modding ecosystem; still requires manual review (cross-origin SWF loading).
2. **Added URL `http://ztage.com/forum`** — medium finding on almost every mod (community forum link baked into Console/UI strings).
3. **`http://hf-empire.top/forum` (+ variants, incl. `:8081`)** — high findings on: HFE BDE, HF-EX, Lunar Gravity, HFE Random. Legitimate-looking community hosts, but non-official domain + nonstandard port warrants review.
4. **`https://hf-empire.com/forum/showthread.php?tid=315`** — HFZ only (official domain; low concern).
5. **Epic Mode (498)** is the structural outlier: only **34** changed methods, `analysis_complete=true`, `SharedObject` API reference, 983 added strings. Its 6 “critical C2” hits on `_loc2_`…`_loc24_` are **false positives** (AS local-variable names matched a too-broad keyword heuristic) — known tool limitation, not malware evidence.

## Extraction limitations hit (and workarounds)

| Issue | Mods affected | Workaround used |
|-------|---------------|-----------------|
| Tool refuses CWS >128 MiB (`CANDIDATE_MAX_UNCOMPRESSED`) → fell back to 132 KB stub SWF | HFEv0.7 BD Skin | Manual zlib extract of real 145,437,068-byte CWS; `load_swf` OK; re-diffed |
| Tool candidate scan fails to accept ZWS (LZMA) containers | HFZ, Promised Mystery 1.5.6 ×2 | Manual LZMA extract of real ZWS payloads; re-diffed |
| MediaFire 404 | HFBEr2 (`5wc4c0oxmfrpt34`) | not tested |
| tid=372 download was text, not PE | — | excluded |

These are **tool limitations documented for follow-up** (ZWS validation path; optional raise of decompress cap for trusted local inputs). Analyses above used correctly extracted game SWFs, not the stubs.

## What is NOT claimed

- No mod is “verified safe.” Static heuristics only.
- `partial` verdicts mean correspondence ambiguity remains (2260 methods), not that changes are unreviewable — confirmed changed counts and risk findings are still valid.
- PE/loader behaviour outside the embedded SWF is out of scope.
- Mega/Google Drive/HF-attachment mods were not fetched this run.

## Artifacts

- `mod-batch-results.csv` — one row per mod (hashes, counts, risks, URLs)
- `mod-batch-results.json` — full structured results incl. risk details
- Full text/JSON diff reports: regenerate per mod with:

```bash
python3 -m swf_abc_diff diff \
  /path/to/HF_v0.7plus_vanilla.swf \
  /path/to/mod.swf \
  -o OUT_DIR --formats text,json,html
```

## Verdict for the employer

**The tool works as planned on real forum mods:** it extracts SWFs from HF projectors, diffs AVM2 bytecode against vanilla, and produces consistent text/JSON reports with severity-ranked, evidence-backed findings. Across 20 real mods it correctly flagged universal ecosystem patterns (allowDomain, forum URLs) and surfaced genuine outliers (Epic Mode’s small diff surface; Lunar Gravity/HFE Random’s `hf-empire.top:8081`). Two extraction gaps (oversized CWS, ZWS) were proven, worked around manually, and should be fixed in the tool next — they did not block this batch.
