# HF PC build inventory + HFW extraction output

Target: official HF for PC package `HFv0.7+.zip` (see `source-register.md` §A).
All work performed on a copy; the original ZIP/EXE under `sources/hf-pc/` were never modified.

## 1. As-delivered contents

```
sources/hf-pc/
├── HFv0.7+.zip            30,634,560 B   sha256 4dcb2fce…3fc9f4   (original, untouched)
└── work-copy/
    └── HFv0.7+.exe        33,256,864 B   sha256 84df4522…ff92f   (copy extracted for work)
```

The ZIP contains **one** file. The EXE is a Windows Flash Player projector (UPX-compressed PE32)
with the game SWF appended; the projector footer `56 34 12 FA` + SWF length is present at EOF, which
is the structure HFW's EXE→SWF path expects.

## 2. HFW extraction outputs

Tool: official release binary `HFWorkshop_x64.bin` (17 Aug 2019 build).
Exact procedure and the scripted console transcript are in `toolchain.md`;
per-run logs are kept in the phase artifact (`reports/hfw-logs/`).

| Output folder | Files | Type | Total bytes | Produced by HFW menu path |
|---|---:|---|---:|---|
| `extracted/hf-pc/swf/` | 1 | SWF | 28,138,103 | Main → `6 Export SWF` (zlib) → `HF_v0.7+.swf` |
| `extracted/hf-pc/data/` | 78 | `.zip` (JSON + PNG inside) | 27,506,262 | Main → `5 Edit data` → `2 Export data file(s)` → `all` |
| `extracted/hf-pc/stages/` | 8 | `.xml` | 614,981 | Main → `2 Edit stages` → `2 Export stage file(s)` → `all` |
| `extracted/hf-pc/images/` | 181 | `.png` | 2,023,792 | Main → `4 Edit images` → `2 Export image(s)` → `all` |
| `extracted/hf-pc/sounds/` | 100 | `.mp3` | 4,308,338 | Main → `3 Edit sounds` → `2 Export sound(s)` → `all` |

**All five operations completed with exit status 0 and zero error lines in the logs.**

### 2.1 Exported SWF

| Property | Value |
|---|---|
| File | `extracted/hf-pc/swf/HF_v0.7+.swf` |
| Size | 28,138,103 bytes |
| SHA-256 | `eb9293616e15008ffd0a02cd0e31e08f6bc82066161807ebb798becc7d26b56c` |
| Header | `CWS` (zlib-compressed), **SWF version 10**, declared uncompressed body 30,626,192 bytes |
| Tag histogram (top) | 181 × tag 36 (DefineBitsLossless2), 164 × tag 87 (DefineBinaryData), 100 × tag 14 (DefineSound), 12 × tag 39 (DefineSprite), 8 × tag 32, 4 × tag 78 (DefineFont4), 2 × tag 82 (DoABC/AS3), 2 × tag 76 (SymbolClass) |
| Total tags parsed | 489 |

The decrypted/decompressed SWF is the primary object-mechanics artefact for later phases.

### 2.2 Data files (LMI / SPT / Bg / gdat)

78 zips, each named `<ID> - <SymbolName>.zip` (e.g. `142 - Data.Global_globalDat.zip`,
`141 - Data.Global_sawsLmi.zip`, `136 - Data.Global_sinanSpt.zip`, `150 - Data.Global_bg0Bgi.zip`).
Inside each zip HFW places the converted JSON (AMF → JSON) and embedded PNGs, per file type:

* `limbInfo` → `LimbPic_<n>.json`, `<n>.png`, `Limb_<n>.json`
* `Spt` → `Spt.json`
* `Bg` → `BgInfoFile.json`
* `gdat` → `Attack_<n>.json`, `PtWithName_<n>.json`

Full per-file listing with sizes and SHA-256 is in `manifests/file-manifest.csv`
(filter `category = hf-pc-extraction`).

### 2.3 Stage/story files (XML)

8 files, IDs 170, 219, 226, 234, 299, 305, 398, 454 →
`Data.Global_story01…07_xml.xml` and `Data.Global_storylist_xml.xml`.

### 2.4 Images and sounds

* 181 PNGs (symbol names such as `Web_misc.*`, `Game.World.*`, `Console.*`)
* 100 MP3s (`Console_mp3_*`, `Data.Global_bgm_*`, voice/SFX `Data.Global_*`)

## 3. Inventory cross-check (SWF tag counts vs exported files)

| Resource class | SWF tag count | HFW exports | Match |
|---|---:|---:|---|
| DefineBinaryData (symbol-tagged blobs) | 164 (all 164 carry a symbol name) | 8 stage (`Data.Global_story0*`/`storylist`) + 78 data (`*Spt`, `*Lmi`, `*_globalDat`, `*_bg0Bgi`) = 86 | remaining **78** tags are 69 localization strings (`Data.Global_<lang><nn>_xml`, e.g. `fr01`, `de05`, `id06`) + 9 `mx.graphics.shaderClasses.*` Flex runtime shader blobs — no gameplay XML outside the 8 story/stage files; HFW deliberately does not offer them |
| DefineBitsLossless/2 | 181 (tag 36) | 181 | ✔ |
| DefineSound | 100 | 100 | ✔ |

## 4. What is NOT available / not done

* The original **installer** version (HF v0.7 installer with bundled toolbar) was not downloaded;
  only the community v0.7+ portable build linked by the official site was acquired.
* No gameplay capture, no damage/mechanics analysis (Phase 2 scope).
* ActionScript (`DoABC`) bodies were not decompiled; JPEXS was not required for Phase 1
  (see `toolchain.md` §JPEXS).
* Version string could not be read out of the binary (see `source-register.md` §A).
