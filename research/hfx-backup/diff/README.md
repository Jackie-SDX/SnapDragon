# r11 vs Hero Fighter Empire baseline — diff evidence

## Inputs and reproducibility

Compared with **swf-abc-diff 1.2.0** (its 117-test suite passed) directly on the two APKs:

- **Baseline:** the community Android release linked from [Hero Fighter Empire's HFX thread](https://hf-empire.com/forum/showthread.php?tid=380), preserved in the Phase-1 payload as `sources/hfx/HeroFighterX_FullVer-armv8.apk`.
  APK SHA-256: `2c77513f9f7a27595f4cf985a37363c038b025eacc89c7e2374df7ca8adf290a`.
- **Candidate:** `HeroFighterX_RouteA-test-r11.apk` from the r11 release.
  APK SHA-256: `c3457d390101b05269229f7416a03a1df10b54446692371a9b9d7b53f7d732b4`.

```sh
python3 -m swf_abc_diff diff \
  HeroFighterX_HFE-original.apk HeroFighterX_RouteA-test-r11.apk \
  -o diff --basename r11-vs-hfe-original \
  --formats text,html,json --max-unified 100 --max-body-lines 40
```

The differ is **not** included in the ship bundle. Its source remains in the repository at `research/hf-objects/tools/swf-abc-diff/`.

## Result

The analysis is **complete**: `analysis_complete=true`, no incomplete reasons, and **0 ambiguous methods**.

| Area | Baseline → r11 |
|---|---|
| Classes added / removed / changed | **3 / 0 / 2** |
| Methods added / removed / changed / ambiguous / unchanged | **75 / 0 / 1 / 0 / 5,569** |
| Constant-pool strings added / removed | **235 / 0** |
| Changed SWF tags | **1** (the game DoABC) |
| APK members added / removed / changed | **2 / 2 / 3** |
| Android manifest/signing fields changed | **3** (signer subject, issuer, certificate hash) |

The three added classes are `hfxbackup::HFXBackup`, `HFXFormat`, and `HFXEntry`. The changed game method is `MainTimeline.onEnterFrame`; its original body remains available as `onEnterFrame_orig`. The large unified diff therefore represents the hook wiring, not deletion of the original frame-handler behavior.

Container changes are the expected re-signing files, `META-INF/MANIFEST.MF`, the patched game SWF, and `lib/arm64-v8a/libCore.so` (the existing AIR content-license gate described in the build manifest). The baseline and r11 signer certificates differ; export progress before replacing an installed build.

## The 105+ damage fix needs the supplemental JSON

`r11-damage-slot-verification.json` independently re-read both packaged ABCs and records:

- `Game::World.hpDeducted`: **`int` zero → `Number` `0.0`**;
- World instance 17 and slot id 0 unchanged;
- all **5,099** pre-existing method code bodies byte-identical;
- no damage-contract problems;
- build-manifest reverse byte identity `true`.

swf-abc-diff 1.2.0's class/method report does not expose this trait slot's type/default-value change, so `hpDeducted` does not appear in the ordinary JSON/HTML/text reports. The supplemental JSON is intentional, not a missing analysis. The owner reported that a level-200 hit killed the enemy rather than healing it; that is owner-reported gameplay, not an independent HP trace or proof of every combat path.

## Heuristic warnings — read them correctly

The verdict is `complete / suspicious_changes_detected`, and `is_verified_safe=false`. This is **not a malware verdict and not a safety certification**.

There are **45 confirmed-fact heuristic findings**: 4 critical, 22 high, 8 medium, 8 low, and 3 informational. They comprise:

- 28 `api_reference` and 7 `api_increase` findings for the new file, save, timer, and UI code;
- 3 signing-field changes;
- the 3 new backup classes;
- the frame-hook logic change;
- the expected `exportPayload` / `importPayload` strings and 235 added strings;
- the container inventory and DoABC tag changes.

These categories match the documented backup/export/import feature and necessary repackaging. They do not prove safety, and the baseline itself is not evaluated. Review the full JSON/HTML rather than treating the counts as a trust score.

## Files

- `r11-vs-hfe-original.json` — complete structured result, including every finding and container member.
- `r11-vs-hfe-original.html` — offline human-readable report.
- `r11-vs-hfe-original.txt` — plain-text report.
- `r11-damage-slot-verification.json` — the level-105+ trait fix proof missing from the method-centric report.
- `r11-vs-hfe-original-diff.zip` — the reports, this README, the supplemental damage proof, and the differ's execution log in one smaller archive.
- `diff-run.log` — exact differ progress and final verdict.

Static comparison only: no execution, sandboxing, behavioral monitoring, or assertion that either APK is safe.

## R11a update

R11a preserves the identical game SWF and damage fix while changing native `classes.dex` to repair document imports. See **`r11a/README.md`** for the r11→R11a comparison, updated R11a→HFE reports, the actual `AIRFileUtils.OpenFile` native diff, Box provenance, and the owner-reported arbitrary-folder result.
