# Phase 1 report — HF object mechanics: source acquisition & inventory

**Issue:** [#198 HF Objects Research — Phase 1](https://github.com/Jackie-SDX/SnapDragon/issues/198)
**Date:** 2026-12-01 (UTC) · **Branch:** `oc/session-198` (base `main`, no changes to `main`)
**Status: complete — stopping here, awaiting direction for Phase 2.**

---

## 1. What was acquired

| Source | Official route | Size | SHA-256 (first 16) |
|---|---|---:|---|
| HF for PC v0.7+ — `HFv0.7+.zip` | hf-empire.com/downloads → forum `tid=316` → MediaFire | 30,634,560 B | `4dcb2fce28d5a83c…` |
| └ `HFv0.7+.exe` (only member, untouched original) | ZIP member timestamp **2021-10-11 13:03** | 33,256,864 B | `84df45225ccb8ee7f…` |
| HFX — `HeroFighterX_FullVer-armv8.apk` | hf-empire.com/hfx-empire/download → forum `tid=380` → MediaFire | 58,084,189 B | `2c77513f9f7a2759…` |
| HF Workshop (official binaries, 17 Aug 2019) | forum `tid=317` → hf-empire.com/downloads/hf-workshop/ | 731,624 / 795,384 / 4,891,357 B | `a21232ee…` / `60278b4c…` / `d55a7387…` |
| HF Workshop (source build) | github.com/MangaD/hf-workshop @ `f9d84931` (2026-11-20) | 2,279,880 B | `8cd4bafd1d6224b4…` |

Full URL/register: [`source-register.md`](../source-register.md). Full per-file hashes (776 files,
299,336,467 B): [`manifests/file-manifest.csv`](../manifests/file-manifest.csv) /
[`file-manifest.json`](../manifests/file-manifest.json).

**Version evidence.** HF PC = **v0.7+**: official downloads page card "v0.7+ · 2021.10.11", forum
thread `tid=316` "Download: (11 October 2021)", ZIP member timestamp 2021-10-11, and the thread's
v0.7+ changelog — all agree. A negative result is recorded honestly: **no plaintext version string
exists in the exported SWF** (0 matches for `Hero Fighter`/`0.7`), so the claim rests on site +
thread + archive timestamps, not on an in-binary string. HFX: the APK carries no readable
version label through the tools used (`META-INF/version-control-info.textproto` →
`NO_SUPPORTED_VCS_FOUND`); the only stated value is the official thread's "Last update: 2025.12.1".

## 2. HFW extraction

Procedure, tool versions, exact menu paths and the pexpect driver: [`toolchain.md`](../toolchain.md).
Console transcripts: [`reports/hfw-logs/`](hfw-logs/).

**HF PC — full success with the official 2019 release binary** (all exit 0, zero errors):

| Output | Files | Bytes |
|---|---:|---:|
| `extracted/hf-pc/swf/HF_v0.7+.swf` (CWS v10) | 1 | 28,138,103 |
| `extracted/hf-pc/data/*.zip` | 78 | 27,506,262 |
| `extracted/hf-pc/stages/*.xml` | 8 | 614,981 |
| `extracted/hf-pc/images/*.png` | 181 | 2,023,792 |
| `extracted/hf-pc/sounds/*.mp3` | 100 | 4,308,338 |

Cross-check against the SWF tag histogram: 181 tag-36 images = 181 exports ✔, 100 `DefineSound` =
100 exports ✔, 164 `DefineBinaryData` = 8 stage + 78 data + 78 not offered by HFW (69 localization
XMLs + 9 Flex shader blobs — documented, not an error).

**HFX — compatibility limitation found and documented:**

* **Official 2019 release binary on the HFX SWF: fails.** It *opens* the file, but its data index is
  the HF-v0.7 table → every HF ID reports `Data file with ID=NNN not found inside the game.`, four
  partial matches (`277/280/295/316`) print empty symbol names, export emits
  `Error for data file with ID=NNN: No such Tag ID: NNN`, and **0 files are written**
  (evidence: `reports/hfw-logs/log_hfx_data.txt`, `log_hfx_try.txt`). Root cause: pre-HFX AMF schema
  and ID table; matches forum report `tid=441`.
* **Source build of HF Workshop master (`f9d84931`) succeeds** — prints `Hero Fighter X detected!`
  when given the APK itself:

| Output | Files | Bytes |
|---|---:|---:|
| `extracted/hfx/swf/HeroFighterX_extracted.swf` (CWS v28) | 1 | 33,087,362 |
| `extracted/hfx/data/*.zip` | 80 | 25,460,542 |
| `extracted/hfx/stages/*.xml` | 8 | 617,057 |
| `extracted/hfx/images/*.png` | 154 | 4,401,013 |
| `extracted/hfx/sounds/*.mp3` | 132 | 5,798,395 |

HF PC and HFX outputs are kept in strictly separate directories; the APK was never modified,
re-signed, repackaged or installed.

## 3. Retained documentation

25 copies (~1.7 MB) in `documentation/`, each with URL, date and a **primary-official vs
historical-lead** classification in [`historical-documentation.md`](../historical-documentation.md).
This includes the requested **"[Old documents] Mechanics for HF 0.70"** (forum `tid=180`,
Dragon5, 2016) with its 40-point guard gauge / base-damage tables, "D5's HF Mechanics Guide"
(`tid=34`), the 2019 full damage/guard-break table (`tid=298`), official change logs
(`log_en.html`, `log_b5.html`, forum archive `tid=280`), official move/control guides, and the
HFW documentation (README/METHODOLOGY/BUILD @ `f9d84931`). **All numeric values from the
historical rows are marked unverified until Phase 2 checks them against the v0.7+ build.**

## 4. Storage of large binaries (Git policy)

* **Nothing large or proprietary is committed to Git.** `sources/`, `extracted/` and the HFW
  binaries are excluded by `research/hf-objects/phase-1/.gitignore`; manifests, hashes, docs,
  logs, scripts and this report are committed as text.
* The payload (original downloads + all HFW outputs + the four HFW binaries, 770 entries) is
  published as a **repository-supported download** — GitHub Release
  **`hf-objects-phase1-2026-12-01`**:
  * <https://github.com/Jackie-SDX/SnapDragon/releases/download/hf-objects-phase1-2026-12-01/hf-objects-phase1-payload.tar.gz>
  * SHA-256 `66737b03838b27a5ee39ad1e689e92b68cbbf60fa40f7e9ac1b75783226892e0` (258 MB,
    see `.sha256` asset next to it)
  * Every file inside it is also hashed in `manifests/file-manifest.{csv,json}`.
* Session checkpoint commits had temporarily staged these binaries; they were removed from the
  branch before this report (branch history contains no proprietary payloads).

## 5. Known gaps / blockers (carried forward)

1. HFX `AndroidManifest.xml` is binary and no `aapt`/`apkanalyzer` was available → APK
   `versionName` unread; only the site's "Last update 2025.12.1" is asserted.
2. No in-binary version string for HF PC (see §1) — constant-pool/AS3 inspection deferred.
3. HFW cannot export 69 localization XML blobs and 9 Flex shader blobs (outside its menus) — a
   generic tag extractor would be needed if they ever matter.
4. ActionScript (`DoABC`: 2 tags PC / 1 tag HFX) not decompiled — JPEXS not needed for Phase 1.
5. Nothing here is verified gameplay behaviour; no mechanics conclusions were drawn.

## 6. Deliverables (all under `research/hf-objects/phase-1/`)

`source-register.md` · `hf-pc-inventory.md` · `hfx-inventory.md` · `historical-documentation.md` ·
`toolchain.md` · `reports/phase-1-report.md` · `manifests/file-manifest.{csv,json}` ·
`documentation/` (25 files) · `reports/hfw-logs/` (13 transcripts) · `tools/` (HFW driver,
configs, manifest generator) · `.gitignore`

**Phase 2 (object mechanics, JPEXS/AS3, damage tables, website article) has not been started.**
