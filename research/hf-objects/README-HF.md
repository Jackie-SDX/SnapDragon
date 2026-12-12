# Hero Fighter (PC) Mod Collection — Structural Diff Report

**Scope.** Every downloadable Hero Fighter PC mod collected for this audit (74 files),
each structurally compared against a single pinned baseline: the **unencrypted
browser build of Hero Fighter v0.7** (`HFv0.7_unencrypted.swf`).

**Why this baseline.** The earlier collection was compared against the *downloadable*
`HF_v0.7+.swf`. That baseline is a different distribution channel of the same release
family: methods could not be paired reliably (~2,260 ambiguous correspondences per
file, ~7,800 changed methods even for light mods). The browser v0.7 build — the SWF
family that ships inside HF Portable and that community tooling (HF Workshop) edits —
is the base the mod authors actually work from. Re-running the full collection against
it collapses ambiguity to **0** for every complete analysis and reduces typical
“changed methods” to a few hundred (median **309**), which is the signature of a real
mod-on-base relationship rather than a channel mismatch.

A separate probe of **Boss Duel v0.14** (see `Boss-Duel-Probe/`) confirms the same
lineage: 302 changed / 15,677 unchanged / 0 ambiguous against browser v0.7, versus
7,827 changed / 2,260 ambiguous against downloadable v0.7+.

## Collection summary

| Metric | Value |
|--------|------:|
| Files in collection | 74 |
| SHA-256 verified vs source register | 74 / 74 |
| Full structural analysis (complete) | **60** |
| Partial alignment (few or many ambiguous pairs) | 3 |
| No recoverable game SWF (asset packs / protected PE) | 11 |
| Median changed methods among complete analyses | 309 |
| Max ambiguous method pairs among complete analyses | **0** |
| Complete analyses that previously showed >1,000 ambiguous pairs under v0.7+ | **60 / 60** |

**Risk labels** in the table are heuristic review priorities from the diff engine
(`Elevated` = ≥5 high/critical findings such as added URLs, modified core logic,
or new classes; `Moderate` = 1–4; `Low`/`Minimal` = none or near-identical control).
They are **not** a safety certification. Static comparison cannot prove a file is safe.

## Per-file results

¹ First 12 hex characters of the full SHA-256 recorded in `sources/pc-sources.csv`
and `work/…/INDEX.csv` (the complete 64-character digests are in those CSVs and in
each report folder’s `source.txt`).
SWF column: first 10 hex characters of the extracted game SWF’s SHA-256 plus its
signature/version after container handling (projector/ZIP/MochiCrypt as applicable).
Methods column: `+` added / `−` removed / `~` changed / `?` ambiguous method pairs
relative to the browser v0.7 baseline.

| # | File | Source | File SHA-256¹ | SWF | Methods +/−/~/? | vs browser v0.7 | Risk |
|---:|------|--------|----------------|-----|-----------------|-----------------|------|
| 1 | `褚英调色配件包-BEBD.zip` | HFE tid=373 | `5f62b117638a` | — | — | asset pack / no game SWF — n/a | n/a |
| 2 | `龙介的奇妙冒险.exe` | HFE tid=383 | `d672b2e1ad0e` | — | +0/−0/~296/?0 | browser v0.7 base — moderate mod | Low |
| 3 | `灰暗小恶魔.zip` | HFE tid=373 | `cdec60bf8bce` | — | — | asset pack / no game SWF — n/a | n/a |
| 4 | `射击版0.2.exe` | HFE tid=466 | `0f4447558916` | — | +0/−0/~316/?0 | browser v0.7 base — moderate mod | Elevated |
| 5 | `贴图显示范围扩充工具2.exe` | HFE tid=373 | `d87c47464415` | — | — | protected PE — SWF not recoverable | n/a |
| 6 | `恶搞56魔改23.exe` | HFE tid=375 | `a882c3085c5d` | — | +0/−0/~5/?0 | ≈ browser v0.7 (vanilla/near-identical) | Low |
| 7 | `7DN v0.007b.exe` | HFE tid=326 | `af72adfe2f91` | — | +0/−0/~301/?0 | browser v0.7 base — moderate mod | Moderate |
| 8 | `7dnV0.007b.exe` | HFE tid=371 | `202a8a4cf910` | — | +0/−0/~301/?0 | browser v0.7 base — moderate mod | Moderate |
| 9 | `ASL v1.4.7.exe` | HFE tid=459 | `3330bea999fe` | — | +0/−0/~292/?0 | browser v0.7 base — moderate mod | Low |
| 10 | `Amalgam Advantrue in SSS.exe` | HFE tid=422 | `126fb7d45c6f` | — | +0/−0/~7/?0 | ≈ browser v0.7 (vanilla/near-identical) | Low |
| 11 | `BD SKIN 0.7.exe` | HFE tid=328 | `4a291ccaa6e4` | — | +0/−0/~524/?0 | browser v0.7 base — heavy mod | Moderate |
| 12 | `Boss Duel v0.14.exe` | HFE tid=375 | `198e66d5a009` | — | +0/−0/~302/?0 | browser v0.7 base — moderate mod | Moderate |
| 13 | `Coronation Wars 0.82.exe` | HFE tid=375 | `ce0d1385b7da` | — | +0/−0/~17/?0 | browser v0.7 base — light mod | Low |
| 14 | `Coronation Wars v1.1.zip` | HFE tid=375 | `f4cd077ced5f` | — | +0/−0/~312/?0 | browser v0.7 base — moderate mod | Moderate |
| 15 | `HF-EX 0.2.5 - Esdeath SKIN.exe` | HFE tid=439 | `0271828a165f` | — | +0/−0/~309/?0 | browser v0.7 base — moderate mod | Moderate |
| 16 | `HF-EX V0.2.5.zip` | HFE tid=382 | `2a45a29bd1e1` | — | +0/−0/~309/?0 | browser v0.7 base — moderate mod | Moderate |
| 17 | `HF- Lunar gravity.exe` | HFE tid=339 | `7ee9b07796a6` | — | +0/−0/~308/?0 | browser v0.7 base — moderate mod | Elevated |
| 18 | `HFE0.1.5 (BD Skin Beach).exe` | HFE tid=328 | `0c683a94f517` | — | +0/−0/~293/?0 | browser v0.7 base — moderate mod | Low |
| 19 | `HFET 1.3.2b BDskin_2025_5_22 (2).exe` | HFE tid=481 | `f6e862320d0b` | — | — | protected PE — SWF not recoverable | n/a |
| 20 | `HFE Random Version V0.1.1.exe` | HFE tid=339 | `5913c3518226` | — | +6/−0/~398/?0 | browser v0.7 base — moderate mod | Elevated |
| 21 | `HFE·T 1.3.8.exe` | HFE tid=481 | `8dabfa0604e8` | — | — | protected PE — SWF not recoverable | n/a |
| 22 | `HFE·T v1.3.2b.exe` | HFE tid=481 | `435d3d607ec1` | — | +32/−0/~401/?0 | browser v0.7 base — moderate mod | Elevated |
| 23 | `HFE·T v1.4.3.exe` | HFE tid=481 | `541b5b5d26a3` | — | — | protected PE — SWF not recoverable | n/a |
| 24 | `HFE V1_BDskin_2023_8_5.exe` | HFE tid=439 | `509013b08d6e` | — | +6/−0/~397/?0 | browser v0.7 base — moderate mod | Elevated |
| 25 | `HFE V1_BDskin_2024_1_14.exe` | HFE tid=439 | `845e99e7494a` | — | +6/−0/~397/?0 | browser v0.7 base — moderate mod | Elevated |
| 26 | `HFE v0.3 (Azreal+).exe` | HFE tid=330 | `9165f6280d70` | — | +0/−0/~295/?0 | browser v0.7 base — moderate mod | Low |
| 27 | `HFE v0.3 (BD Skin).exe` | HFE tid=328 | `382002f2abbb` | — | +0/−0/~297/?0 | browser v0.7 base — moderate mod | Low |
| 28 | `HFE v0.65 (BD Skin).exe` | HFE tid=328 | `4904cc1ff3f4` | — | +0/−0/~295/?0 | browser v0.7 base — moderate mod | Low |
| 29 | `HFE v0.7.9 BD-skin 8p.exe` | HFE tid=439 | `8d91642e4b6f` | — | +0/−0/~302/?0 | browser v0.7 base — moderate mod | Moderate |
| 30 | `HFE v0.7.9  BDE.exe` | HFE tid=328 | `c160c6e5b276` | — | +0/−0/~298/?0 | browser v0.7 base — moderate mod | Moderate |
| 31 | `HFE v0.8.3.exe` | HFE tid=339 | `835a7cda4539` | — | +0/−0/~307/?0 | browser v0.7 base — moderate mod | Moderate |
| 32 | `HFE v0.8.3 BED.exe` | HFE tid=339 | `a5f1c620e562` | — | +0/−0/~307/?0 | browser v0.7 base — moderate mod | Moderate |
| 33 | `HFE v0.8.4.exe` | HFE tid=339 | `ca39d4366d34` | — | +0/−0/~310/?0 | browser v0.7 base — moderate mod | Elevated |
| 34 | `HFE v0.8.5a BD_skin.exe` | HFE tid=439 | `cb9947dc7998` | — | +0/−0/~311/?0 | browser v0.7 base — moderate mod | Elevated |
| 35 | `HFE v0.8.5a BD_skin2_hhg_laugh.exe` | HFE tid=439 | `c79e3bf13e1a` | — | +0/−0/~311/?0 | browser v0.7 base — moderate mod | Elevated |
| 36 | `HFE v0.8.7.exe` | HFE tid=339 | `cba4c2a681c3` | — | +0/−0/~312/?0 | browser v0.7 base — moderate mod | Elevated |
| 37 | `HFE v0.8.9.exe` | HFE tid=339 | `53f5b6442738` | — | +0/−0/~315/?0 | browser v0.7 base — moderate mod | Elevated |
| 38 | `HFE v0.8.9 细米版 (1).exe` | HFE tid=439 | `aa2556b30129` | — | +30/−0/~326/?0 | browser v0.7 base — moderate mod | Elevated |
| 39 | `HFE v0.8.9_BD_22_5_23.exe` | HFE tid=439 | `516cb4887037` | — | +0/−0/~315/?0 | browser v0.7 base — moderate mod | Elevated |
| 40 | `HFE v0.8.9_BD_22_9_22.exe` | HFE tid=439 | `249c40034db0` | — | +0/−0/~315/?0 | browser v0.7 base — moderate mod | Elevated |
| 41 | `HFE v0.8.9_BD_22_9_8.exe` | HFE tid=439 | `a19b86341847` | — | +0/−0/~315/?0 | browser v0.7 base — moderate mod | Elevated |
| 42 | `HFE v0.8.9 Dark.exe` | HFE tid=439 | `6f0ec29f1b11` | — | +0/−0/~315/?0 | browser v0.7 base — moderate mod | Elevated |
| 43 | `HFE v0.8.9 NL.exe` | HFE tid=439 | `77458b30018b` | — | +0/−0/~315/?0 | browser v0.7 base — moderate mod | Elevated |
| 44 | `HFE v1.0.2.exe` | HFE tid=339 | `b74e724d7898` | — | +6/−0/~399/?0 | browser v0.7 base — moderate mod | Elevated |
| 45 | `HFE v1.exe` | HFE tid=339 | `a1b2cbc2f16c` | — | +6/−0/~397/?0 | browser v0.7 base — moderate mod | Elevated |
| 46 | `HFEv0.2.6 SSS&ASL (BD Skin).exe` | HFE tid=439 | `988b964317ac` | — | +0/−0/~299/?0 | browser v0.7 base — moderate mod | Low |
| 47 | `HFSv2(playable_soldiers).exe` | HFE tid=322 | `90a433aa5c0c` | — | +0/−0/~293/?0 | browser v0.7 base — moderate mod | Low |
| 48 | `HFT V0.3.0.zip` | HFE tid=383 | `887392f7e147` | — | +3/−1/~418/?0 | browser v0.7 base — moderate mod | Moderate |
| 49 | `HFT V0.3.2.zip` | HFE tid=383 | `8c530b24dc55` | — | +5/−1/~419/?0 | browser v0.7 base — moderate mod | Moderate |
| 50 | `HFT V0.3.6.zip` | HFE tid=383 | `45b0b2eeb7b4` | — | +112/−8/~641/?2 | near-complete match (few ambiguous) | Elevated |
| 51 | `HFZ(2).exe` | HFE tid=337 | `77f3c818afca` | — | +0/−0/~19/?0 | browser v0.7 base — light mod | Moderate |
| 52 | `HF Eyja 0.1.6(千佂令 奥尔冈).exe` | HFE tid=463 | `19ef33ea3ced` | — | +43/−43/~442/?2 | near-complete match (few ambiguous) | Elevated |
| 53 | `HF Story Editor Setup 1.0.0.exe` | HFE tid=242 | `625bec6d270f` | — | — | protected PE — SWF not recoverable | n/a |
| 54 | `HF 球王争霸 V1.2.0.exe` | HFE tid=461 | `7ad26e54a161` | — | +4/−0/~379/?0 | browser v0.7 base — moderate mod | Elevated |
| 55 | `HF 爬塔版 V1.zip` | HFE tid=465 | `905251f8c6c1` | — | +6/−0/~305/?0 | browser v0.7 base — moderate mod | Moderate |
| 56 | `HF 爬塔版 V666.exe` | HFE tid=465 | `34465d0eaa71` | — | +6/−0/~305/?0 | browser v0.7 base — moderate mod | Moderate |
| 57 | `HF v0.7+.exe` | HFE tid=252 | `89e4778178ba` | — | +0/−0/~292/?0 | browser v0.7 base — moderate mod | Low |
| 58 | `HF with Soldier v1（新HFS）.exe` | HFE tid=462 | `e75c1b464316` | — | +3/−0/~17/?0 | browser v0.7 base — light mod | Moderate |
| 59 | `HFv0.7+ Epic Mode 3.9.exe` | HFE tid=498 | `925662dd3dd8` | — | +206/−0/~7823/?2261 | different build (not browser v0.7) | Moderate |
| 60 | `HLF_01.05.21 fixed.zip` | HFE tid=371 | `18e6b1f2cbf8` | — | +4/−1/~233/?0 | browser v0.7 base — moderate mod | Moderate |
| 61 | `Iczzy VS Heater.exe` | HFE tid=375 | `583702fd84c6` | — | +0/−0/~2/?0 | ≈ browser v0.7 (vanilla/near-identical) | Low |
| 62 | `Promised Mystery of Moisture V-1.5.6.exe` | HFE tid=370 | `8f98385ad3cf` | — | +0/−0/~312/?0 | browser v0.7 base — moderate mod | Moderate |
| 63 | `Promised Mystery of Moisture V-1.5.6(简洁版).exe` | HFE tid=370 | `1636f0b499f5` | — | +0/−0/~312/?0 | browser v0.7 base — moderate mod | Moderate |
| 64 | `Promised Mystery of Moisture V-1.7.0.exe` | HFE tid=370 | `df16cbac840a` | — | +0/−0/~312/?0 | browser v0.7 base — moderate mod | Moderate |
| 65 | `Promised Mystery of Moisture V-1.8.5.exe` | HFE tid=370 | `7506c8ce863c` | — | +0/−0/~312/?0 | browser v0.7 base — moderate mod | Moderate |
| 66 | `SW v0.20 bdskin.exe` | HFE tid=439 | `3838c64f041d` | — | +0/−0/~323/?0 | browser v0.7 base — moderate mod | Elevated |
| 67 | `Shining Shooting Star v1.9.6.exe` | HFE tid=460 | `e6f758989df2` | — | +0/−0/~5/?0 | ≈ browser v0.7 (vanilla/near-identical) | Low |
| 68 | `Vinax skins pack A.zip` | HFE tid=320 | `314de5d4e197` | — | — | asset pack / no game SWF — n/a | n/a |
| 69 | `Vinax skins pack B.zip` | HFE tid=320 | `eca9b18cca34` | — | — | asset pack / no game SWF — n/a | n/a |
| 70 | `Vinax skins pack C.zip` | HFE tid=320 | `a3e060aa74da` | — | — | asset pack / no game SWF — n/a | n/a |
| 71 | `War HFv0.7.exe` | HFE tid=242 | `8b5adc3cc35c` | — | +0/−0/~2/?0 | ≈ browser v0.7 (vanilla/near-identical) | Low |
| 72 | `XJDL 0.11.exe` | HFE tid=466 | `a4f8ae4fee31` | — | +30/−0/~326/?0 | browser v0.7 base — moderate mod | Elevated |
| 73 | `艾斯德斯-BEBD.zip` | HFE tid=373 | `53269789430d` | — | — | asset pack / no game SWF — n/a | n/a |
| 74 | `funny skin.exe` | HFE tid=439 | `cccd87157e17` | — | +0/−0/~293/?0 | browser v0.7 base — moderate mod | Low |

## Notable findings

- **Baseline fit.** All 60 complete analyses pair every method against browser v0.7
  (ambiguous = 0). Under the downloadable v0.7+ baseline the same files showed
  ~2,260 ambiguous pairs each — the channel gap, not mod complexity.
- **Near-vanilla controls.** `War HFv0.7.exe` (2 methods changed), `Iczzy VS Heater.exe`
  (2), `恶搞56魔改23.exe` (5), `Shining Shooting Star v1.9.6.exe` (5) are essentially
  the browser v0.7 build with trivial edits — useful positive controls for the method.
- **Heavy mods** (changed ≥400) concentrate in the HFE skin/variant family
  (`BD SKIN 0.7`, `HFT V0.3.x`, `HFE·T` / `HFE v1.x` series) and still resolve cleanly
  against v0.7 with zero ambiguity.
- **URLs seen across the collection** (added string constants) are dominated by
  community surfaces already known from the forum ecosystem: `hf-empire.com` /
  `hf-empire.top` forum links, `herofighter.com`, Adobe runtime namespaces, and a
  handful of update/version endpoints (e.g. a Gitee raw `HFTver.txt`). No bulk
  novel C2 patterns appeared in the PC set; per-file URL lists are in each
  `diff.txt` / `diff.json.gz`.
- **SWF generation.** Complete mods resolve as Flash **v10** SWFs (`FWS`/`CWS` v10),
  matching the v0.7 era. That is a useful sanity check: a “mod” shipping a v28 SWF
  would be a different product generation.

## Projector identity & Flash Player version

Every PE input in the collection is fingerprinted with
`swf-abc-diff projector-info`: a two-tier identity of the Flash
projector image (PE headers + section raw data, with the appended
game SWF excluded from the hash) plus the runtime view (machine +
per-section content hashes, `.rsrc` excluded), together with the
embedded **Flash Player** version read from the `VERSIONINFO`
resource. Machine-readable rollup: `PROJECTOR-INDEX.csv`.

| Metric | Value |
|--------|------:|
| PE files fingerprinted | 61 |
| Flash projectors (embedded SWF recovered) | **56** |
| Non-projector PEs (protected/encrypted, no SWF) | 5 |
| Distinct runtime fingerprints | 14 |
| PE machine types | amd64 (0x8664) ×4, i386 (0x014c) ×57 |

**Embedded Flash Player versions** (from the projector's
`VERSIONINFO`):

| Flash Player | Files | Note |
|--------------|------:|------|
| 11.4.402.278 | 50 | the stock Adobe projector most HF mods are built on |
| 30.0.0.113 | 4 | modern re-published projector (64-bit-era player) |
| 10.3.183.11 | 1 | older player kept by one offline build |
| 11.1.102.55 | 1 | older player kept by one offline build |

The dominant runtime fingerprint `70d969aacabd9f23…` (34 files) is the same
Adobe projector binary shared across the HFE/BD-skin family; the
remaining 13 fingerprints are repackaged or tool-specific
projector images (e.g. the 4 files on Flash Player 30).

The 5 PEs that report **no** embedded SWF are exactly the
protected/encrypted executables listed under
*Failures* below — their identity is recorded
(`PE machine`, COFF timestamp, runtime fingerprint, version
resource) even though no game payload is recoverable.

## Failures (11) — expected, not silent

| Class | Files | Reason |
|-------|-------|--------|
| Asset packs (ZIP of PNGs only) | `褚英调色配件包-BEBD.zip`, `灰暗小恶魔.zip`, `艾斯德斯-BEBD.zip`, `Vinax skins pack A/B/C.zip` | No `*.swf` / PE payload — texture or UI resource packs, not game builds |
| Protected / non-recoverable PE | `贴图显示范围扩充工具2.exe`, `HFET 1.3.2b BDskin_2025_5_22 (2).exe`, `HFE·T 1.3.8.exe`, `HFE·T v1.4.3.exe`, `HF Story Editor Setup 1.0.0.exe` | No recoverable FWS/CWS/ZWS inside the executable (encrypted projector, installer wrapper, or non-game tool). Same outcome as the prior v0.7+ batch (`extract-failed` / `no-container`). |

Three ZIPs that ship a **nested projector EXE** instead of a raw `.swf`
(`HF-EX V0.2.5.zip`, `HF 爬塔版 V1.zip`, `HLF_01.05.21 fixed.zip`) are handled by a
nested-member fallback in the analysis tool and complete successfully in this batch.

## Provenance and registers

- `sources/pc-sources.csv` — one row per file: name, HFE thread id (where applicable),
  thread title, download URL, byte length, SHA-256. **No missing URLs.**
- Each report directory under the batch output contains `source.txt`
  (path/size/sha256), `diff.txt`, `diff.html`, `diff.json.gz`, and `diff-run.log`.
- `INDEX.csv` / `INDEX.json` — machine-readable rollup of all 74 rows including
  method counts, categories, high-risk kinds, added URLs, and the prior v0.7+
  comparison metrics (`old_*` columns).

## Tool

Analysis was produced by `swf-abc-diff` (Python package under
`research/hf-objects/tools/swf-abc-diff/`): SWF container parsing (FWS/CWS/ZWS,
Flash projector EXE, ZIP/APK with nested-projector fallback, MochiCrypt browser
builds), ABC extraction, method-level structural diff, heuristic risk findings,
and **Flash projector identity/version** (`projector-info`: two-tier PE-image
fingerprint with the game SWF excluded + embedded Flash Player version from the
`VERSIONINFO` resource). Unit tests: **117 / 117 OK**.

## Limitations

- Static, method-level comparison only — no dynamic execution, no network sandbox.
- “No suspicious changes detected” is **not** “verified safe”; the tool’s verdict
  disclaimer applies to every row.
- Risk counts depend on heuristics (added URLs, modified core methods, new classes,
  tag stream changes) and will under-report obfuscated or data-driven changes.
- Encrypted original `HF.exe` builds cannot be recovered statically; memory dump or
  an unencrypted build is required (documented in the tool’s error path).
