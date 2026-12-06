# HF Forum Mod Batch Validation (fid=37)

**Date:** 2026-12-06 (re-run after bug fixes)  
**Tool:** `swf-abc-diff` @ `oc/session-198`  
**Budget:** ~35 minutes wall-clock (under the 50-minute cap)  
**Baseline:** official HF v0.7+ (`HFv0.7+.zip` → `HFv0.7+.exe` → vanilla SWF)

> **See `PROOF.md` in this directory for the employer-facing proof statement.**  
> Machine-readable results: `mod-batch-results.csv` / `mod-batch-results.json`.

## Baseline verification

| Artifact | SHA-256 | Match |
|----------|---------|-------|
| `HFv0.7+.zip` | `4dcb2fce28d5a83cbe15a81ad537a6565dc2685438e148d0e37c8fe5593fc9f4` | ✓ pinned |
| vanilla SWF (tool-extracted) | `42aec5e683bdcabd5caf6181be5fe74618afe536ec62030734d9536fab1852a8` | ✓ pinned |

Unit + regression tests: **60/60 OK**.

## Bug fixes verified in this re-run

| Prior limitation | Fix | Real-sample proof |
|------------------|-----|-------------------|
| CWS >128 MiB candidate cap → stub fallback | `CANDIDATE_MAX_UNCOMPRESSED` raised to global 512 MiB cap | HFEv0.7 BD Skin: tool alone extracted the **145,437,068-byte** CWS body |
| ZWS (LZMA) candidate scan always failed | Streaming `LZMADecompressor` (`lzma.decompress` has no `max_length` kwarg here → `TypeError` escaped handlers) | HFZ + 4 Promised Mystery ZWS builds extracted by the tool alone |
| `_loc2_`…`_loc24_` critical "C2" false positives | Word/character-class lookaround on the C2 heuristic | Epic Mode critical C2 hits **6 → 0**; zero critical C2 findings batch-wide |

## Coverage

- **43 threads** scraped from `forumdisplay.php?fid=37` (3 pages).
- **All reachable MediaFire PC builds** re-downloaded this run (20 PE EXEs + 1 ZIP→EXE; baseline zip re-fetched and hash-verified).
- **Skipped (documented):** 6 mobile APKs (out of scope), 1 dead MediaFire link (404), 1 non-PE text download, Mega/Google Drive (time-boxed).
- **20/20 PE mods analyzed** end-to-end **with the tool alone** — no manual SWF extraction workarounds needed this run.

## Results summary

| Verdict | Count |
|---------|------:|
| `partial/suspicious_changes_detected` | 19 |
| `complete/suspicious_changes_detected` | 1 (Epic Mode) |
| `identical` / clean | **0** |
| `verified safe` | **0 (never claimed — by design)** |

### Notable per-mod results

| TID | Mod | changed | ambiguous | risks | verdict | notes |
|----:|-----|--------:|----------:|------:|---------|-------|
| 328 | HFEv0.7 BD Skin | 7824 | 2260 | 4 | partial/suspicious | **large CWS now tool-extracted** |
| 337 | HFZ | 7822 | 2260 | 4 | partial/suspicious | **ZWS now tool-extracted** |
| 370 | Promised Mystery ×4 | 7826 | 2260 | 4 | partial/suspicious | **ZWS now tool-extracted** |
| 498 | Epic Mode 3.9 | **34** | 0 | 26 | **complete**/suspicious | **no more critical C2 FPs**; `analysis_complete=true` |
| 473 | HFE Random | 7836 | 2260 | 20 | partial/suspicious | `hf-empire.top:8081` present |
| 472 | Lunar Gravity | 7827 | 2260 | 10 | partial/suspicious | `hf-empire.top:8081` present |

`ambiguous` = unreferenced-method correspondences the matcher refuses to force-pair (reported honestly, excluded from confirmed counts). Expected for full HF rebuilds vs vanilla.

## Recurring findings (evidence-backed)

1. **`allowDomain` / `allowInsecureDomain` bytecode changes** in `_Console_mx_managers_SystemManager` — essentially every mod. Common across the HF modding ecosystem; still requires manual review (cross-origin SWF loading).
2. **Added URL `http://ztage.com/forum`** — 19/20 mods (community forum link; reported medium via benign-host hint).
3. **`http(s)://hf-empire.top`** (incl. `:8081` on Lunar Gravity & HFE Random) — high; non-official domain + nonstandard port warrants review.
4. **Epic Mode (498)** remains the structural outlier: only **34** changed methods, `analysis_complete=true`, `SharedObject` API reference. Its previous 6 “critical C2” hits on `_loc2_`…`_loc24_` are **gone** after the heuristic fix.

## What is NOT claimed

- No mod is “verified safe.” Static heuristics only; `is_verified_safe` is always false.
- `partial` verdicts mean correspondence ambiguity remains (~2260 methods), not that changes are unreviewable — confirmed changed counts and risk findings are still valid.
- PE/loader behaviour outside the embedded SWF is out of scope.
- Mega/Google Drive mods were not fetched (time-boxed).

## Artifacts

- `PROOF.md` — dedicated proof that the tool worked and was used to diff the mods
- `mod-batch-results.csv` — one row per mod (hashes, counts, risks, URLs, FP flag)
- `mod-batch-results.json` — full structured results incl. risk details and this run's fix list
- Full text/JSON/HTML diff reports: regenerate per mod with:

```bash
python3 -m swf_abc_diff diff \
  /path/to/vanilla.swf \
  /path/to/mod.swf \
  -o OUT_DIR --formats text,json,html
```

## Verdict for the employer

**The tool works as planned on real forum mods, now without the previously documented extraction gaps.** It extracts SWFs from HF projectors (FWS, large CWS, and ZWS), diffs AVM2 bytecode against vanilla, and produces consistent text/JSON/HTML reports with severity-ranked, evidence-backed findings. Across 20 real mods it correctly flagged universal ecosystem patterns (allowDomain, forum URLs), surfaced genuine outliers (Epic Mode’s small diff surface; Lunar Gravity/HFE Random’s `hf-empire.top:8081`), and produced zero critical C2 false positives after the heuristic fix. See `PROOF.md`.
