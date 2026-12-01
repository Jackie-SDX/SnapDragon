# HFX (mobile) package inventory + extraction results

Secondary target, kept physically and logically separate from HF PC
(`sources/hfx/`, `extracted/hfx/`). The APK was never modified, re-signed, repackaged or installed.

## 1. Package

| Field | Value |
|---|---|
| File | `sources/hfx/HeroFighterX_FullVer-armv8.apk` |
| Size | 58,084,189 bytes |
| SHA-256 | `2c77513f9f7a27595f4cf985a37363c038b025eacc89c7e2374df7ca8adf290a` |
| Provenance | official HFE site → forum thread `tid=380` → MediaFire (see `source-register.md` §B); community repack by MangaD, "Last update: 2025.12.1" |
| Entries | 320 |

### 1.1 Structure (top level)

| Path | Entries | Notes |
|---|---:|---|
| `assets/` | 35 | **`HeroFighterX_FullVer.swf` — 35,001,258 B (the game)**, plus AIR ANE folders (`com.adobe.ane.social`, `chartboost`, `milkmangames`, `AdColony`, … 32 `*ANE*` entries, mostly small `library.swf`) |
| `lib/arm64-v8a/` | 2 | `libCore.so` 21,849,904 B, `libysshared.so` 334,376 B (Adobe AIR runtime) |
| `res/` | 274 | 220 `.png` (mostly 9-patch) + XML/other |
| `META-INF/` | 5 | `MANIFEST.MF`, `CERT.SF`, `CERT.RSA` (signature), gradle `app-metadata.properties` (AGP 8.9.1), `version-control-info.textproto` → `generate_error_reason: NO_SUPPORTED_VCS_FOUND` |
| root | 4 | `AndroidManifest.xml` (binary, 9,556 B), `resources.arsc` (185,348 B), `classes.dex` (3,154,520 B), `androidsupportmultidexversion.txt` |

Extension histogram: 220 `.png`, 56 `.xml`, 27 `.swf`, 56 others (dex/so/arsc/signature…).

### 1.2 Game SWF

Extracted **without modifying the APK** (raw `unzip` of one member) to
`extracted/hfx/apk-assets/HeroFighterX_FullVer.swf`:

| Field | Value |
|---|---|
| Size | 35,001,258 bytes |
| SHA-256 | `e02c8ae77ccbcf846dcc51c716e63ff706eff1d0d425cda297816f98f6c7ab97` |
| Header | `FWS` (**uncompressed**), **SWF version 28** (matches HFW's "Hero Fighter X detected" rule: version ≥ 28) |
| Total tags | 1,262 |
| DefineBinaryData | 88 — all symbol-tagged: 8 stage (`Data.Global_story0*`) + 80 data (`*Spt`/`*Lmi`/`*_globalDat`/`*_bg0Bgi`), **0 unclassified** |
| DefineSound | 132 |
| DefineBitsLossless2 (36) / DefineBitsJPEG3 (35) | 153 / 15 |
| DefineBitsJPEG2 (21) | 88 |
| DoABC (ActionScript 3 bytecode) | 1 |

No plaintext obfuscation guard was encountered: the SWF is plain `FWS`, exactly as HFW's
METHODOLOGY document describes for HFX ("unlike HF v0.7, this one is not encrypted").

## 2. HFW trial 1 — official 2019 release binary (compatibility test)

Command: `HFWorkshop_x64.bin` ← `extracted/hfx/apk-assets/HeroFighterX_FullVer.swf`
(log: artifact `reports/hfw-logs/log_hfx_data.txt`)

| Step | Result |
|---|---|
| Opening the file | **succeeded** — main menu shown, no "Hero Fighter X detected" banner (that banner does not exist in this build) |
| `5 → 1` List data files | **failed**: HFW's data-ID table is the HF v0.7 table; every HF ID reports `Data file with ID=NNN not found inside the game.` Only 4 HFX-local IDs (277, 280, 295, 316) matched and printed **empty symbol names** |
| `5 → 2 → all` Export | **failed**: 4 attempted exports, each `Error for data file with ID=NNN: No such Tag ID: NNN`; **0 files written** (`extracted/hfx/hfw2019-try/` is empty) |
| Stage/image/sound menus | not usable in this state (same symbol-name/tag tables) |

**Documented limitation (exact):** the official 17-Aug-2019 HF Workshop release binary opens the HFX
SWF but cannot enumerate or export HFX resources — its data index is HF-v0.7-specific and its
AMF handling predates HFX's `limbInfoO`/`SptO`/`BgO` formats. It produces **0 outputs and no
partial files**. This matches the forum reports in thread `tid=441` ("How to change HFX using HFW?")
and the release thread's note that HFX support arrived later.

## 3. HFW trial 2 — source build of HF Workshop master (success)

Tool: `tools/hf-workshop/HFWorkshop_build_f9d84931_linux_x64`
(built from `MangaD/hf-workshop` @ `f9d849319139128277a8dbbd73b7a2ec3537fd54`, 2026-11-20 —
the revision that contains HFX/APK support; build steps in `toolchain.md`).

Input: the original APK path directly (HFW master also accepts an APK and reads
`assets/HeroFighterX*.swf` itself). It printed **"Hero Fighter X detected!"**.

| Output folder | Files | Type | Total bytes | Menu path |
|---|---:|---|---:|---|
| `extracted/hfx/swf/` | 1 | SWF | 33,087,362 | `6 Export SWF` (zlib) → `HeroFighterX_extracted.swf` (`CWS` v28, same 1,262 tags as the source) |
| `extracted/hfx/data/` | 80 | `.zip` | 25,460,542 | `5 → 2 → all` (HFX types `limbInfoO`/`SptO`/`BgO`/`gdat`) |
| `extracted/hfx/stages/` | 8 | `.xml` | 617,057 | `2 → 2 → all` |
| `extracted/hfx/images/` | 154 | `.png` | 4,401,013 | `4 → 2 → all` |
| `extracted/hfx/sounds/` | 132 | `.mp3` | 5,798,395 | `3 → 2 → all` |

All runs exited 0 with **zero error lines**. Outputs are byte-for-byte separable from HF PC outputs
by directory.

`extracted/hfx/swf/HeroFighterX_extracted.swf` SHA-256:
`cc046fac82a8c20b8a12534f7bf50072cdae178666ab3d38b0ba311d77d45431`

## 4. Scope note

Per the issue, HFX was only mined for **object-related leftovers** (code, data, sprites, animations,
references). The 80 `Spt`/`Lmi`/`gdat` bundles and 132 sounds are exactly the classes of artefact
that later phases need. HFX was **not** used to define PC behaviour, and no HFX files were merged
into `extracted/hf-pc/`.
