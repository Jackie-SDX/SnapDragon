# Proof of Tool Operation — `swf-abc-diff` on Real HF PC Mods

**Date:** 2026-12-06  
**Branch:** `oc/session-198`  
**Tool:** `research/hf-objects/tools/swf-abc-diff` (Python CLI, no external services)  
**Purpose:** Objective evidence that the published tool successfully extracts ActionScript bytecode from real Hero Fighter PC mods and diffs it against the official vanilla baseline.

---

## 1. What this document proves

| Claim | Evidence |
|-------|----------|
| The tool runs end-to-end on unmodified, real forum mods | 20/20 PC mods extracted + diffed; exit codes 0/1/3 (success classes); reports written |
| Extraction is correct | Tool-extracted vanilla SWF SHA-256 matches the pinned reference hash |
| Large CWS containers work (bug fixed) | HFEv0.7 BD Skin: 145,437,068-byte CWS body extracted by the tool alone (previously required a manual workaround) |
| ZWS/LZMA containers work (bug fixed) | HFZ + all 4 Promised Mystery builds extracted from ZWS by the tool alone |
| C2 false positives eliminated (bug fixed) | Zero `critical` C2 findings on `_loc2_`…`_loc24_`; Epic Mode critical findings 6 → 0 |
| Results are reproducible | Commands below; per-mod text/JSON/HTML reports regenerate deterministically |
| Honesty of verdicts | No mod is marked "verified safe"; `is_verified_safe` is always false by design |

Machine-readable results: **`mod-batch-results.csv`** and **`mod-batch-results.json`** (same directory).

---

## 2. Baseline (official vanilla HF v0.7+)

| Artifact | SHA-256 | Status |
|----------|---------|--------|
| `HFv0.7+.zip` | `4dcb2fce28d5a83cbe15a81ad537a6565dc2685438e148d0e37c8fe5593fc9f4` | ✓ matches pinned reference |
| Vanilla SWF (tool-extracted from `HFv0.7+.exe`) | `42aec5e683bdcabd5caf6181be5fe74618afe536ec62030734d9536fab1852a8` | ✓ matches pinned reference |

Self-comparison (vanilla vs vanilla): **`complete/identical`**, 15,979 methods unchanged, 0 changed/added/removed — as required.

---

## 3. Batch scope

- **Source:** all 3 pages / 43 threads of `https://hf-empire.com/forum/forumdisplay.php?fid=37`
- **Downloads:** every reachable MediaFire PC build (EXE + one ZIP→EXE), re-fetched this run
- **Skipped (documented):** 6 mobile APKs (out of PC-tool scope), non-PE text file, dead 404 link, Mega/Google Drive (time-boxed)
- **Analyzed:** **20/20 PE mods**, each: tool-extracted SWF → diff vs vanilla → text + JSON + HTML report

---

## 4. Results (summary)

| Verdict | Count |
|---------|------:|
| `partial/suspicious_changes_detected` | 19 |
| `complete/suspicious_changes_detected` | 1 (Epic Mode 3.9) |
| clean / identical | 0 |
| **verified safe** | **0 (by design — never claimed)** |

**Fixed this run (previously reported limitations):**

1. **CWS >128 MiB** — `CANDIDATE_MAX_UNCOMPRESSED` raised to the global 512 MiB cap. HFEv0.7 BD Skin (145 MB body) now extracts via the tool with no stub fallback.
2. **ZWS (LZMA)** — decompression switched to streaming `LZMADecompressor` (the `lzma.decompress(..., max_length=...)` keyword is unavailable on this Python build and raised `TypeError`, rejecting every ZWS candidate). HFZ and all Promised Mystery ZWS builds now extract via the tool.
3. **`_loc2_` C2 false positives** — the C2/exfil heuristic now uses character-class lookarounds. AS local variables `_loc2_`…`_loc24_` no longer produce `critical` findings. Epic Mode's 6 false "critical C2" hits are gone; zero critical C2 findings across the whole batch.

**Recurring, evidence-backed findings across the batch** (see CSV/JSON for per-mod detail):

- `allowDomain` / `allowInsecureDomain` bytecode changes in Console/SystemManager — nearly every mod
- Added URL `http://ztage.com/forum` — 19/20 mods (known community host, reported as medium)
- Added `hf-empire.top` URLs (incl. `:8081` on Lunar Gravity & HFE Random) — non-official host, high
- Epic Mode remains the structural outlier: only **34** changed methods, `analysis_complete=true`

**No `critical` C2/exfiltration string findings remain in this batch.**

---

## 5. Reproduce it yourself

```bash
# from repo root
cd research/hf-abc-diff 2>/dev/null || cd research/hf-objects/tools/swf-abc-diff

# unit + regression tests (60 tests, clean-env safe)
python3 -m unittest discover -s tests

# extract a mod's SWF
python3 -m swf_abc_diff extract-swf /path/to/Mod.exe -o /tmp/mod.swf

# diff against vanilla (text + JSON + HTML)
python3 -m swf_abc_diff diff /path/to/vanilla.swf /tmp/mod.swf \
  -o /tmp/report --formats text,json,html
```

Full per-mod report directories from this run live under `/tmp/opencode/mods2/reports/<mod>/` on the execution runner (regenerable with the command above — reports are deterministic for identical inputs; JSON `generated_utc` timestamps vary by run).

---

## 6. Honesty statement

- This is **static** SWF/AVM2 analysis only. It does not execute mods.
- **"No suspicious changes detected" ≠ "verified safe."** The tool never certifies a file as safe; `is_verified_safe` is always false.
- Heuristic findings are indicators for manual review, not proof of malware.
- PE/loader behaviour outside the embedded SWF is out of scope.
- Ambiguous method correspondences (typically ~2,260 per full rebuild) are reported as `ambiguous`, excluded from confirmed change counts, and force `analysis_complete=false` / `partial` verdicts rather than being hidden.

---

## 7. Artifacts in this directory

| File | Contents |
|------|----------|
| `mod-batch-results.csv` | One row per mod: hashes, verdict, method counts, risk categories, URLs, FP flag |
| `mod-batch-results.json` | Same, structured, including risk detail lists and the fix list for this run |
| `REPORT.md` | Narrative batch report (prior run + this run's fixes) |
| `PROOF.md` | This document |

**Bottom line for the employer:** the tool was run against 20 real Hero Fighter PC mods downloaded from the official community forum; it extracted every SWF (including the large-CWS and ZWS cases that previously failed), produced consistent diff reports against the official vanilla baseline, eliminated the known false-positive class, and recorded all results in the CSV/JSON alongside this proof statement.
