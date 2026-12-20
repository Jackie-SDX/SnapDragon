# SWF ABC diff reports — index

This folder collects the reports and evidence produced with `swf-abc-diff` **v1.2.0** (2026-12-12 refresh unless noted), plus the r13 repackaging diff package (2026-12-18). Raw game files, mod executables and APKs are not stored here; per-file inputs are identified by URL and SHA-256 in the registers below.

| Folder / file | What it covers | Baseline |
|---|---|---|
| [`README-HF.md`](README-HF.md) | Hero Fighter PC mod collection summary — 74 mods | Unencrypted browser build of HF v0.7 |
| [`README-HFX.md`](README-HFX.md) | Hero Fighter X Android mod collection summary — 34 unique APKs (43 acquisition attempts) | MangaD repacked `HeroFighterX_FullVer-armv8.apk` (v1.091) |
| [`mod-collection/`](mod-collection/) | Per-file diff reports (`diff.txt`, `diff.html`, `diff.json.gz`), `INDEX.csv`/`INDEX.json`, projector index, and source URL/SHA-256 registers for both platforms | Same as above |
| [`hfx-mod-audit/`](hfx-mod-audit/) | Prior 11-APK HFX audit deliverables — inventory, per-APK reports, limitations and proof | Same HFX Full baseline |
| [`boss-duel-swf-probe/`](boss-duel-swf-probe/) | Boss Duel v0.14 lineage probe across browser and downloadable SWF channels (5 comparisons) | Browser v0.7 and downloadable v0.7/v0.7+ variants |
| [`batch-validation/`](batch-validation/) | Full HF Forum (`fid=37`) PC batch: 74 entries analyzed, 63 analyzed reports + vanilla self-diff control, CSV/JSON results, proof and limitations | Official HF v0.7+ (`HFv0.7+.zip` → `HFv0.7+.exe`) |
| [`hfx-r13-diff-2026-12-18/`](hfx-r13-diff-2026-12-18/) | r13 repackaging evidence package: r13 vs original HFE APK and r13 vs r11a, with signature, save, damage-slot and provenance checks | Original HFE and r11a APKs |

## How to read a report

- `verdict.status`: `complete` means every method matched unambiguously; `partial` means ambiguous correspondences remain (`analysis_complete=false`).
- `verdict.category`: `identical` | `suspicious_changes_detected` | failure states.
- `is_verified_safe` is always `false`: the tool never certifies safety. Risk labels are heuristic review priorities, not malware verdicts.
- `diff.json` is gzipped in the mod collections and batch results to keep the archive small; decompress with `gzip -dc diff.json.gz > diff.json`.
- Regenerate a report from the tool root with:

```bash
python3 -m swf_abc_diff diff /path/to/baseline.swf /path/to/candidate.swf \
  -o OUT_DIR --formats text,html,json
```

## Historical paths

These reports were originally produced inside `research/hf-objects/`. References in older report READMEs map as follows:

- `research/hf-objects/tools/swf-abc-diff` → `projects/swf-abc-diff`
- `../tools/swf-abc-diff/batch-validation/` (from `hfx-mod-audit/`) → `../batch-validation/`
- `research/hf-objects/mod-collection` → `projects/swf-abc-diff/reports/mod-collection`
- `research/hf-objects/hfx-mod-audit` → `projects/swf-abc-diff/reports/hfx-mod-audit`
- `research/hf-objects/boss-duel-swf-probe` → `projects/swf-abc-diff/reports/boss-duel-swf-probe`

The HF Objects phase 1–3 research notes and website guide are a separate deliverable and remain on the preserved `oc/session-198` branch; they are not part of this three-project package.
