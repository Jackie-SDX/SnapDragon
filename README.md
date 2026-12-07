# Hero Fighter / Hero Fighter X — mod audit bundle

Self-contained download of the structural mod audit: analysis tool, baseline
reports, per-file diffs, and source registers.

## Contents

| Path | What it is |
|------|------------|
| [`research/hf-objects/README-HF.md`](research/hf-objects/README-HF.md) | **PC summary** — 74 Hero Fighter mods vs browser `HFv0.7_unencrypted.swf` (full table, verdicts, risk notes) |
| [`research/hf-objects/README-HFX.md`](research/hf-objects/README-HFX.md) | **Android summary** — 34 unique HFX APKs vs MangaD `HeroFighterX_FullVer-armv8.apk` |
| [`research/hf-objects/mod-collection/`](research/hf-objects/mod-collection/) | Per-file reports (`diff.txt` / `diff.html` / `diff.json.gz`), `INDEX.csv`/`INDEX.json`, source URL+SHA-256 registers |
| [`research/hf-objects/tools/swf-abc-diff/`](research/hf-objects/tools/swf-abc-diff/) | Analysis tool (Python package, CLI, unit tests, validation suite) |
| [`research/hf-objects/tools/swf-abc-diff/batch-validation/`](research/hf-objects/tools/swf-abc-diff/batch-validation/) | Earlier full-run against downloadable `HF_v0.7+.swf` (channel-comparison baseline) |
| [`research/hf-objects/boss-duel-swf-probe/`](research/hf-objects/boss-duel-swf-probe/) | Boss Duel v0.14 lineage probe (browser v0.7 vs downloadable builds) |
| [`research/hf-objects/hfx-mod-audit/`](research/hf-objects/hfx-mod-audit/) | Prior 11-APK HFX audit deliverables |

## Baselines

- **PC:** browser Hero Fighter **v0.7** unencrypted SWF  
  `sha256 25f5a1d935d8733417e801e07c66ef6edf1d979d326dadcf83a06024d54ca4f9`
- **Android:** MangaD **HeroFighterX FullVer armv8**  
  `sha256 2c77513f9f7a27595f4cf985a37363c038b025eacc89c7e2374df7ca8adf290a`  
  package `air.com.martialstudio.herofighterx1` v1.091

## Tool quick start

```bash
cd research/hf-objects/tools/swf-abc-diff
python3 -m unittest discover -s tests    # 86 tests
python3 -m swf_abc_diff diff BASELINE.swf CANDIDATE.swf -o out/
python3 -m swf_abc_diff apk-info mod.apk
```

Accepts raw SWF, Flash projector EXE, ZIP/APK (including nested projector members),
and MochiCrypt browser builds.

## Notes

- Static structural comparison only — risk labels are review priorities, not safety
  certifications. See disclaimers in each README.
- Full SHA-256 digests for every audited file are in the `sources/` CSVs and each
  report folder’s metadata files.
