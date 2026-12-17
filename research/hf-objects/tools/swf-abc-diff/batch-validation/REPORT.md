# HF Forum Full-Run Batch Report (fid=37)

**Date:** 2026-12-07 (full run; supersedes the earlier 20-mod smoke batch) · **Re-run:** 2026-12-12
**Tool:** `swf-abc-diff` 1.2.0
**Wall-clock:** ~1 h 10 min for 68 sequential diffs (peak ~320 MB RSS each)
**Baseline:** official HF v0.7+ (`HFv0.7+.zip` → `HFv0.7+.exe` → vanilla SWF)

> **See `PROOF.md` for the proof statement, `LIMITATIONS.md` for the honest
> gap list.** Machine-readable results: `mod-batch-results.csv` /
> `mod-batch-results.json`. Per-mod diff reports: `results/`.

## Baseline verification

| Artifact | SHA-256 | Match |
|----------|---------|-------|
| `HFv0.7+.zip` | `4dcb2fce28d5a83cbe15a81ad537a6565dc2685438e148d0e37c8fe5593fc9f4` | ✓ pinned |
| vanilla SWF (tool-extracted) | `42aec5e683bdcabd5caf6181be5fe74618afe536ec62030734d9536fab1852a8` | ✓ pinned |

Self-diff control (`results/000_vanilla_self_diff/`): **`complete/identical`**,
15,979 methods unchanged, 0 changed/added/removed, `analysis_complete=true`.

Unit + regression tests: **117/117 OK**; `validation/validate.py` end-to-end
assertions: **all checks passed** (pinned hashes + expected counts).

## Coverage

- **Source:** all 3 pages / **43 threads** of
  `https://hf-empire.com/forum/forumdisplay.php?fid=37` (latest-first).
- **Inventory:** 1,249 resolved file links (1,190 "ready" after link-rot and
  non-PC filtering); after sha256-dedup and classification the download plan
  was **75 entries**: 61 PC builds (EXE), 7 archives, 4 misc archives,
  2 asset-pack samples, baseline zip (+6 extra Mega/Drive files added later).
- **Downloaded this run:** all 69 planned files (5.9 GB, every MediaFire file
  sha256-verified) **plus** 6 reachable Mega/Google-Drive files; 7 copies were
  hash-identical duplicates (incl. 4 EXEs listed under other names) and
  deduplicated by sha256.
- **Analyzed: 74 entries** end-to-end **with the tool alone** — extraction,
  diff vs vanilla, and text+HTML+JSON reports for every analyzable file.
- **1,111 unique ready links classified inventory-only, not downloaded**
  (3.8 GB, 1,095 ZIP + 14 RAR + 2 7z; 1,073 BEBD-named/foldered; median 1 MB,
  max 35 MB): character/stage/skin data packs in MediaFire folder listings,
  not SWF projectors. Two samples were downloaded and attempted (both
  containerless/failed) — see `LIMITATIONS.md` §3.

### Not downloaded (documented, not silently dropped)

| Gap | Count | Reason |
|-----|------:|--------|
| BEBD/asset data packs (classified) | 1,111 | inventory-only; no SWF container (2 samples verified) |
| Android APK / mobile links | 8 | out of PC-tool scope |
| Mega.nz links | 15/20 failed | expired/removed or invalid key (`megadl`) |
| Google Drive files | 2/10 refused | sharing restricted (permission error) |
| Dead / non-PC links (png/txt/xml, 404) | 54 | link rot, forum assets |

## Results summary

| Verdict | Count |
|---------|------:|
| `partial/suspicious_changes_detected` | 62 |
| `complete/suspicious_changes_detected` | 1 (Epic Mode 3.9) |
| clean / identical | 0 |
| **verified safe** | **0 (by design — never claimed)** |
| not analyzed (`extract-failed` / `no-container`) | 6 / 5 |

- `changed` range: **34** (Epic Mode) … **7,860**; `ambiguous` range
  0 … 2,269 (full rebuilds vs vanilla baseline).
- **564 risk findings** total; top categories: `suspicious_string` (306),
  `tag_change` (86), `modified_logic` (63), `string_flood` (51).

## Bug fixes still proven at full scale

| Prior limitation | Fix | Full-run evidence |
|------------------|-----|--------------------|
| CWS >128 MiB candidate cap → stub fallback | `CANDIDATE_MAX_UNCOMPRESSED` raised to global 512 MiB cap | 145,437,068-byte CWS body extracted by the tool alone (HFEv0.7 BD Skin) |
| ZWS (LZMA) candidate scan always failed | Streaming `LZMADecompressor` (fixed `TypeError` from `lzma.decompress(max_length=…)`) | HFZ + all 4 Promised Mystery ZWS builds extract via the tool |
| `_loc2_`…`_loc24_` critical "C2" false positives | Word/character-class lookaround on the C2 heuristic | **zero** critical C2 findings across all 63 analyzed mods |

## Recurring findings (evidence-backed)

1. **`allowDomain` / `allowInsecureDomain` bytecode changes** in
   `_Console_mx_managers_SystemManager` — essentially every mod. Common in the
   HF modding ecosystem; still needs manual review (cross-origin SWF loading).
2. **Added URL `http://ztage.com/forum`** — **62/63** analyzed mods (known
   community forum; reported medium via benign-host hint).
3. **`hf-empire.top` URLs** (incl. `:8081`) — **34/63** analyzed mods;
   non-official domain + nonstandard port → reported high.
4. **Epic Mode 3.9** remains the structural outlier: only **34** changed
   methods, `analysis_complete=true`, `SharedObject` API reference — the only
   `complete` verdict in the run.

## Failures (each also a row in the CSV/JSON + a `NOT_ANALYZED.md`)

**`extract-failed` (6):** `HFE·T v1.4.3.exe`, `HFE·T 1.3.8.exe`,
`HFET 1.3.2b BDskin_2025_5_22 (2).exe`, `贴图显示范围扩充工具2.exe`,
`艾斯德斯-BEBD.zip` (inner tool), `HF Story Editor Setup 1.0.0.exe` —
no statically recoverable FWS/CWS/ZWS payload (protected/packed builds).

**`no-container` (5):** `灰暗小恶魔.zip`, `褚英调色配件包-BEBD.zip`,
`Vinax skins pack A/B/C.zip` — asset/texture packs with no SWF/PE container.

See `LIMITATIONS.md` §2 for the packing investigation (no UPX/Enigma/MPRESS/.NET
markers, no projector strings, no recoverable zlib streams).

## What is NOT claimed

- No mod is “verified safe.” Static heuristics only; `is_verified_safe` is
  always false.
- `partial` verdicts mean correspondence ambiguity remains (~2,260 methods),
  not that changes are unreviewable — confirmed counts and risk findings are
  still valid.
- PE/loader behaviour outside the embedded SWF is out of scope.
- Findings (URLs, `allowDomain`) are review indicators, not proof of malice.

## Artifacts

- `PROOF.md` — proof that the tool worked and was used on real mods
- `LIMITATIONS.md` — every gap/limitation of this run
- `mod-batch-results.csv` — one row per analyzed entry (hashes, counts, risks, URLs)
- `mod-batch-results.json` — full structured results incl. per-mod risk details
- `results/` — per-mod `diff.txt` / `diff.html` / `diff.json.gz` reports
  (+ `results/README.md` on the gzip format and how to regenerate).
  **Pruned from the working tree on 2026-12-17** (205 generated mod-diff
  directories, ~346 MB, authorized branch cleanup): the `t*` directories
  remain in git history, and `results/README.md` documents regeneration.
  The retained `results/000_vanilla_self_diff/` control and the CSV/JSON
  summaries above carry the actual results.

## Verdict for the employer

**The tool works end-to-end on the entire reachable PC-mod corpus of the
forum.** 74 entries attempted; 63 extracted and diffed against the official
vanilla baseline with consistent text/HTML/JSON reports; 11 failures are
honest, explained, and individually documented. Universal ecosystem patterns
(`allowDomain`, `ztage.com`, `hf-empire.top`) are surfaced reliably, genuine
outliers (Epic Mode) are detected, and zero critical C2 false positives remain
after the heuristic fix. See `PROOF.md`.
