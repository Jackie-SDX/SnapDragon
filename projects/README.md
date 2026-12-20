# SnapDragon Projects — HFX Consolidated Package

**Consolidated: 2026-12-20** · [SnapDragon issue #225](https://github.com/Jackie-SDX/SnapDragon/issues/225)

This folder groups the three active Hero Fighter X projects in one place, using the latest verified versions:

| Project | Path | Latest |
|---|---|---|
| **HFX repackaging** (Route A save export/import) | [`hfx-repackaging/`](hfx-repackaging/) | **r13** — ARM64 + 32-bit ARMv7 APKs, source, tests, evidence, level-50 save |
| **Save editor** (`hfxsave.py`) | [`hfx-save-editor/`](hfx-save-editor/) | **r13 backup-bundle build** — 539/539 tests passing |
| **SWF ABC diff tool + reports** | [`swf-abc-diff/`](swf-abc-diff/) | **v1.2.0** — 117/117 tests passing, full report archive |

The same tree is shipped in the consolidated ZIP on Box and in the GitHub release, with the r13 APK added at `projects/hfx-repackaging/apk/HeroFighterX-r13-arm64.apk` (binary APKs stay out of Git).

---

## 1. HFX repackaging — Route A r13

- **APK (ARM64):** `HeroFighterX-r13-arm64.apk` — 58,123,019 bytes
  - SHA-256: `1064e4a2422328e679e39162be054bc50edd9cb71737353e2eaf070bbf2e36c4`
  - Package `air.com.martialstudio.herofighterx1`, version name `1.091`, version code `1091002`, ABI `arm64-v8a`
  - Signing certificate SHA-256: `daa7c54c0ab5d976da64a40a6ff36dd364bf1f9a8a089e4f4325336f3088d876`
- **APK (32-bit ARMv7, older phones):** `HeroFighterX-r13-armv7.apk` — 51,589,903 bytes
  - SHA-256: `17b11ec2f086457c518e42064607298fb70e214b3a1e1305f9dbacc43346a6bb`
  - Package `air.com.martialstudio.herofighterx1`, version name `1.091`, version code `1091002`, ABI `armeabi-v7a` only
  - Signing certificate SHA-256: `1a74a7434de6c095bcb9d3280f88d0ddcccd5304dd2e60e2eca0ca0a1b0987bf` (fresh test key; export your save, then uninstall any previous copy before installing)
  - [GitHub release `hfx-r13-armv7-2026-12-20`](https://github.com/Jackie-SDX/SnapDragon/releases/tag/hfx-r13-armv7-2026-12-20) · [Box APK](https://app.box.com/s/fd0y5eqcrzx22fr0hsofmvspgs9ko0f9) · [Box evidence ZIP](https://app.box.com/s/b1a2cgbn8e46cwrjog69vsykh3hjqhm7) · [build and emulator report](hfx-repackaging/docs/32-bit-armv7.md)
- **User guide:** [`hfx-repackaging/README.md`](hfx-repackaging/README.md) (install/update, export/import, recovery)
- **Technical guide:** [`hfx-repackaging/source/README-r13.md`](hfx-repackaging/source/README-r13.md)
- **32-bit ARMv7 report:** [`hfx-repackaging/docs/32-bit-armv7.md`](hfx-repackaging/docs/32-bit-armv7.md)
- **Release notes:** [`hfx-repackaging/docs/Release-notes.md`](hfx-repackaging/docs/Release-notes.md)
- **Included save:** `hfx-repackaging/saves/HeroFighterX-Level50.hfxsave` — SHA-256 `e36291b039e9a98677480621253292ee7fc4d39db67160ef89cd9ff85d74e714` (plus editable `.txt`)
- **Source/tests:** `hfx-repackaging/source/route-a/` (ActionScript, Android restart bridge, Python patch/build/verify scripts, tests), `source/evidence/` (build and runtime logs), `source/proof/`, `source/tools/`

The r13 build fixes the Training → Fight black screen caused by the old `act_reached = 40` save count, adds the Android restart bridge and document-provider import handling, and keeps the damage-overflow fix. Path references were updated from the old `research/` layout to `projects/` and syntax-checked; the full Ruffle/Android suites require external toolchains (Flex, Ruffle, Apktool, Android SDK/emulator) not installed in the packaging runner.

## 2. Save editor — `hfxsave.py`

- **Latest build:** from `HeroFighterX-Backup-r13.zip` (2026-12-18 19:24 UTC), 106,523 bytes
  - SHA-256: `9823307209f090558141eb8e23fcfc32834a198fcb7f7368cc8c58223604a048`
  - Supersedes the older 109,571-byte Box root copy (2026-12-18 18:43 UTC); behaviour is equivalent, with r13-era wording and the 539-test suite.
- **Files:** [`hfx-save-editor/hfxsave.py`](hfx-save-editor/hfxsave.py), [`README.md`](hfx-save-editor/README.md), `test_hfxsave.py`, `tests/fixtures/heroFighterX.sol`, sample saves under `saves/`
- **Verified:** `python3 test_hfxsave.py` → **539 passed, 0 failed** (run in the packaged folder).

## 3. SWF ABC diff tool — v1.2.0 + reports

- **Tool:** [`swf-abc-diff/`](swf-abc-diff/) — `swf_abc_diff/` source, `tests/`, `validation/`, [`README.md`](swf-abc-diff/README.md), [`DISTRIBUTION.md`](swf-abc-diff/DISTRIBUTION.md)
- **Verified:** `python3 -m unittest discover -s tests` → **117 tests, OK**
- **Reports:** [`swf-abc-diff/reports/README.md`](swf-abc-diff/reports/README.md)
  - **PC mod collection:** 74 mods vs browser v0.7 — per-file reports + INDEX + sources (`reports/mod-collection/HF - PC/`)
  - **HFX mobile mod collection:** 34 unique APKs vs MangaD Full 1.091 — per-file reports + INDEX + sources (`reports/mod-collection/HFX - Mobile/`)
  - **HFX mod audit:** 11 APK audits (`reports/hfx-mod-audit/`)
  - **Boss Duel probe:** 5 comparisons (`reports/boss-duel-swf-probe/`)
  - **Full-forum batch validation:** 74-entry PC batch, 63 analyzed + vanilla self-diff control, CSV/JSON + per-mod results (`reports/batch-validation/`)
  - **r13 repackaging diff:** r13 vs original HFE and vs r11a, verification logs and manifests (`reports/hfx-r13-diff-2026-12-18/`)
  - Human-readable summaries: `reports/README-HF.md`, `reports/README-HFX.md`

Reports are the 2026-12-12 refresh generated with `swf-abc-diff` 1.2.0, plus the 2026-12-18 r13 diff package. Path references and reproduction commands in the bundled guides and report READMEs were updated from the old `research/` layout to `projects/` and `reports/`; report data and logs were left unchanged.

---

## Repository cleanup — 2026-12-20

- Deleted stale merged branches `OpenCode-Update` and `oc/session-210`.
- Moved the contact email (`naylacruz1303@gmail.com`) into the root `README.md` and deleted the stray `Contact-Author` file.
- Fixed the stale model sentence in `README.md` (`opencode/deepseek-v4.1-flash-free#max`).
- Removed workflows `ballondor-watch.yml`, `video-puppet.yml`, `video-short.yml`, `pandoc-pdf.yml` and `docs/pandoc-demo/`; no video files existed on `main`.
- Kept all `oc/session-*` branches and `oc/ledger`; old releases and download links were left untouched.
- Closed superseded/unneeded PRs and removed old distribution branches after consolidating their content here (see the issue reply for the exact PR list).
- The HF Objects phase 1–3 research and website remain on `oc/session-198`; this package covers the three projects requested in #225 and all `swf-abc-diff` reports.

## Verification summary

| Check | Result |
|---|---|
| `hfxsave.py` suite | **539 passed, 0 failed** |
| `swf-abc-diff` unit/regression suite | **117 tests, OK** |
| Python syntax for `hfx-repackaging` route-a/tools | compiled cleanly; path imports resolve to `projects/swf-abc-diff` and `projects/hfx-save-editor` |
| APK SHA-256 / size (ARM64) | matches Box and r13 manifest (`1064e4a2…e36c4`, 58,123,019 bytes) |
| APK SHA-256 / size (ARMv7) | matches local build (`17b11ec2…a6bb`, 51,589,903 bytes); SWF, `classes.dex` and `classes2.dex` byte-identical to ARM64 r13 |
| Android 15 arm64 emulator (32-bit ABI) | Fresh install launched to title screen with 6/6 AIR extensions, stable past 60 s on two cold starts, no crash or AS3 errors (launch-only) |
| Save SHA-256 | matches r13 manifest (`e36291b0…74e714`, 3,602 bytes) |
| Consolidated ZIP | tested with `unzip -t`; extracted-copy test suites re-run; under Box's 250 MB per-file limit |
| Box upload | verified by read-back / file metadata |
| GitHub release asset | verified by download and SHA-256 comparison |

### Known limits

- The Ruffle and Android runtime tests for `route-a` need Flex 4.16.1, Ruffle, Apktool and an Android SDK/emulator; they were not run in the original packaging runner. Their scripts and paths were updated and syntax-checked. The ARMv7 build was compiled, verified and launch-tested in an Android 15 emulator with 32-bit ABI support; gameplay, save import/restart and older-Android/physical-32-bit-phone testing were not performed.
- `swf-abc-diff/validation/validate.py` needs the pinned sample SWFs (not bundled; listed in `validation/manifest.json`).
- `hfxsave.py` was tested with Python 3.14 in this runner (the manual states testing with Python 3.12).

## Provenance

- Box source backup (`HeroFighterX-Backup-r13.zip`): <https://app.box.com/s/kcngszxwncztzhs4q6zypc44lkjrr9y9>
- Box r13 artifacts: `HeroFighterX-Backup-r13.zip`, `HeroFighterX-r13-source-and-tests.zip`, `HeroFighterX_RouteA-r13-arm64.apk`, `HeroFighterX-level50-training-fixed.hfxsave`, `README-r13.md`
- GitHub release reports: `hfx-r13-diff-2026-12-18`, `hfxsave-tool-2026-12-17`
- 32-bit ARMv7 r13 release: `hfx-r13-armv7-2026-12-20` (APK, evidence ZIP, report, SHA-256 sums)
- Full report refresh: issue #198 (2026-12-12, `swf-abc-diff` 1.2.0)
