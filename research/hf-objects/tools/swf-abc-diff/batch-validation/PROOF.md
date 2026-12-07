# Proof of Tool Operation — `swf-abc-diff` on Real HF PC Mods (Full Run)

**Date:** 2026-12-07
**Branch:** `oc/session-198`
**Tool:** `research/hf-objects/tools/swf-abc-diff` (Python CLI, no external services)
**Purpose:** Objective evidence that the published tool successfully extracts
ActionScript bytecode from real Hero Fighter PC mods and diffs it against the
official vanilla baseline — across **every reachable downloadable PC mod** on
the forum, not a cherry-picked sample.

---

## 1. What this document proves

| Claim | Evidence |
|-------|----------|
| The tool runs end-to-end on unmodified, real forum mods | **63/74** downloaded entries extracted + diffed + reported; the other 11 are individually documented failures (`LIMITATIONS.md`, per-dir `NOT_ANALYZED.md`), never silently dropped |
| Extraction is correct | Tool-extracted vanilla SWF SHA-256 matches the pinned reference hash |
| Large CWS containers work (bug fixed) | HFEv0.7 BD Skin: 145,437,068-byte CWS body extracted by the tool alone |
| ZWS/LZMA containers work (bug fixed) | HFZ + all 4 Promised Mystery builds extracted from ZWS by the tool alone |
| C2 false positives eliminated (bug fixed) | **Zero** critical C2 findings across all 63 analyzed mods (Epic Mode's previous 6 → 0) |
| Results are reproducible | Commands below; reports deterministic for identical inputs (except `generated_utc`) |
| Honesty of verdicts | No mod is marked "verified safe"; `is_verified_safe` is always false by design |
| Failures are honest | 6 `extract-failed` (packed/protected builds, investigated) + 5 `no-container` (data packs) = 11 rows in CSV/JSON + `NOT_ANALYZED.md` in each report dir |

Machine-readable results: **`mod-batch-results.csv`** and
**`mod-batch-results.json`** (same directory).

---

## 2. Baseline (official vanilla HF v0.7+)

| Artifact | SHA-256 | Status |
|----------|---------|--------|
| `HFv0.7+.zip` | `4dcb2fce28d5a83cbe15a81ad537a6565dc2685438e148d0e37c8fe5593fc9f4` | ✓ matches pinned reference |
| Vanilla SWF (tool-extracted from `HFv0.7+.exe`) | `42aec5e683bdcabd5caf6181be5fe74618afe536ec62030734d9536fab1852a8` | ✓ matches pinned reference |

Self-comparison control (`results/000_vanilla_self_diff/`):
**`complete/identical`**, 15,979 methods unchanged, 0 changed/added/removed,
`analysis_complete=true`.

`python3 validation/validate.py` (pinned hashes + expected counts):
**all checks passed**.

---

## 3. Batch scope

- **Source:** all 3 pages / 43 threads of
  `https://hf-empire.com/forum/forumdisplay.php?fid=37` (latest-first),
  1,249 resolved file links inventoried.
- **Downloads:** every unique planned PC build (MediaFire sha256-verified) +
  reachable Mega/Google-Drive files — 75 plan entries, 69 files + 6 extras.
- **Classified inventory-only (documented):** 1,111 BEBD/data packs (3.8 GB),
  8 APKs (mobile), 54 dead/non-PC links, 15 failed Mega links, 2
  permission-restricted Drive files.
- **Analyzed:** **63 entries diffed end-to-end with the tool alone**;
  **11 documented non-analyses**; **74 total rows** in the CSV/JSON.

---

## 4. Results (summary)

| Verdict | Count |
|---------|------:|
| `partial/suspicious_changes_detected` | 62 |
| `complete/suspicious_changes_detected` | 1 (Epic Mode 3.9) |
| clean / identical | 0 |
| **verified safe** | **0 (by design — never claimed)** |

- `methods_changed` range: 34 (Epic Mode) … 7,860; `methods_ambiguous`:
  0 … 2,269; **564 risk findings** total.
- Full narrative + fix table: **`REPORT.md`**; every gap: **`LIMITATIONS.md`**.

**Recurring, evidence-backed findings across the batch:**

- `allowDomain` / `allowInsecureDomain` bytecode changes in Console/SystemManager — nearly every mod
- Added URL `http://ztage.com/forum` — 62/63 analyzed mods (known community host, medium)
- Added `hf-empire.top` URLs (incl. `:8081`) — 34/63 analyzed mods (non-official host, high)
- Epic Mode is the structural outlier: only 34 changed methods, `analysis_complete=true`

**No `critical` C2/exfiltration string findings remain in this batch.**

---

## 5. Reproduce it yourself

```bash
# from repo root
cd research/hf-objects/tools/swf-abc-diff

# unit + regression tests (84 tests, clean-env safe)
python3 -m unittest discover -s tests

# end-to-end assertions vs pinned sample hashes
python3 validation/validate.py

# extract a mod's SWF
python3 -m swf_abc_diff extract-swf /path/to/Mod.exe -o /tmp/mod.swf

# diff against vanilla (text + JSON + HTML)
python3 -m swf_abc_diff diff /path/to/vanilla.swf /tmp/mod.swf \
  -o /tmp/report --formats text,json,html
```

Committed per-mod reports from this run live in **`results/`** (see
`results/README.md`; JSON is gzipped — `gzip -dc diff.json.gz` to read).

---

## 6. Honesty statement

- This is **static** SWF/AVM2 analysis only. It does not execute mods.
- **"No suspicious changes detected" ≠ "verified safe."** The tool never
  certifies a file as safe; `is_verified_safe` is always false.
- Heuristic findings are indicators for manual review, not proof of malware.
- PE/loader behaviour outside the embedded SWF is out of scope.
- Ambiguous method correspondences (typically ~2,260 per full rebuild) are
  reported as `ambiguous`, excluded from confirmed change counts, and force
  `analysis_complete=false` / `partial` verdicts rather than being hidden.

---

## 7. Artifacts in this directory

| File | Contents |
|------|----------|
| `mod-batch-results.csv` | One row per entry: hashes, verdict, method counts, risk categories, URLs, FP flag |
| `mod-batch-results.json` | Same, structured, incl. risk detail lists and `not_analyzed_detail` |
| `REPORT.md` | Full-run narrative report (coverage, findings, fix table) |
| `LIMITATIONS.md` | Every gap and limitation of this run |
| `PROOF.md` | This document |
| `results/` | Per-mod `diff.txt` / `diff.html` / `diff.json.gz` (+ `NOT_ANALYZED.md` for failures) |

**Bottom line:** the tool was run against every reachable downloadable PC mod
from the official community forum (63 analyzed, 11 honestly documented
failures), extracted every recoverable SWF — including the large-CWS and ZWS
cases that previously failed — produced consistent diff reports against the
official vanilla baseline, eliminated the known false-positive class, and
recorded everything in the CSV/JSON alongside this proof statement.
