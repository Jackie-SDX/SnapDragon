# Toolchain — HF Objects Research, Phase 1

Everything below was executed on 2026-12-01 (UTC) on the /oc runner (Ubuntu 26.04, g++ 15.2.0,
CMake 4.5.1). No tool was installed from outside the OS package manager / the project's own
published releases; nothing was paid for.

## 1. Tool inventory

| Artifact | Path | Bytes | SHA-256 | Origin |
|---|---|---:|---|---|
| `HFWorkshop_x64.bin` | `tools/hf-workshop/` | 731,624 | `a21232eed3b9e83f034170fca983f6e8dbec0a67d23f1130bb5764ffabb82100` | official binary page, forum `tid=317`, "17 August 2019" |
| `HFWorkshop_x86.bin` | `tools/hf-workshop/` | 795,384 | `60278b4cee7ccd44d944e2841d65f7bac7d266599c136a05836f53c2428e509a` | same |
| `HFWorkshop_x64.exe` | `tools/hf-workshop/` | 4,891,357 | `d55a7387eb30f54259b24b81c1450e387d425e21a894e7faa10f27d678a4aad6` | same (Windows; kept for cross-check, not run) |
| `HFWorkshop_build_f9d84931_linux_x64` | `tools/hf-workshop/` | 2,279,880 | `8cd4bafd1d6224b46ec47331b1d1d9aaef18b16eb3392dd4428e13f96ec3a55b` | **built here** from `MangaD/hf-workshop` @ `f9d84931` (see §3) |

Project sources are MIT-licensed (`MangaD/hf-workshop`).

## 2. Runtime dependencies (release binary)

```bash
sudo apt-get update
sudo apt-get install -y libminizip1 gettext libminizip-dev libedit-dev liblzma-dev zlib1g-dev
```

On this image `libminizip1t64` provides the required `libminizip.so.1`. Without it the 2019
`HFWorkshop_x64.bin` fails at load time with a missing shared library.

## 3. Building HF Workshop from source (needed for HFX)

```bash
git clone https://github.com/MangaD/hf-workshop.git /tmp/opencode/hfw-src
cd /tmp/opencode/hfw-src
git checkout f9d849319139128277a8dbbd73b7a2ec3537fd54   # master @ 2026-11-20
git submodule update --init --recursive                # libswf @86e2c51, rlutil @587bded, lodepng
mkdir build && cd build
cmake .. -DCMAKE_POLICY_VERSION_MINIMUM=3.5            # CMake 4.x refuses the old cmake_minimum_required
```

Two build issues were found and fixed locally:

1. **CMake 4 policy error** → `-DCMAKE_POLICY_VERSION_MINIMUM=3.5`.
2. **Undefined `inflateEnd` / minizip symbols at link time** → append one line to `CMakeLists.txt`
   after `target_link_libraries(HFWorkshop lodepng) # LodePNG`:

   ```cmake
   target_link_libraries(HFWorkshop ${ZLIB_LIBRARIES}) # repeat zlib so symbols resolve after minizip
   ```

   (link order: minizip pulls zlib; zlib must be linked again after it.)

```bash
cmake --build . --parallel
cp HFWorkshop <repo>/research/hf-objects/phase-1/tools/hf-workshop/HFWorkshop_build_f9d84931_linux_x64
```

The resulting binary reports `Hero Fighter X detected!` when given the HFX APK, and reads HF PC
files identically to the 2019 release. **Only the local patch (one linker line) differs from
upstream `f9d84931`.**

## 4. Extraction procedure (console automation)

HFW is a readline console app: it prompts `File path:` then a numbered menu tree, and **if it is
left without input it loops forever on `Invalid option`** — which can generate multi-GB logs. It is
therefore driven by a `pexpect` script instead of a manual/pipe session:

* Driver: `/tmp/opencode/hfw_run.py` — reads a JSON config `{cwd, hfw, file, steps[], final_timeout}`,
  spawns HFW with its **cwd set to the output folder** (HFW writes outputs relative to its own cwd),
  waits for each `expect` pattern, sends the reply, logs everything, and always exits through
  `0. Exit` so no EOF loop occurs.
* Configs: `/tmp/opencode/hfw/cfg_*.json` (one per run).
* Logs: `/tmp/opencode/hfw/log_*.txt`, copies of which are stored in the phase artifact
  (`reports/hfw-logs/`).

### 4.1 Menu paths used

| Output | Config | Keystrokes after `File path:` |
|---|---|---|
| HF PC SWF | `cfg_swf.json` | `6` → `1` (zlib) → type path `HF_v0.7+.swf` → `0` → `0` |
| HF PC data | `cfg_data.json` | `5` → `1` → `2` → `all` → `0` → `0` |
| HF PC stages | `cfg_stages.json` | `2` → `1` → `2` → `all` → `0` → `0` |
| HF PC images | `cfg_images.json` | `4` → `1` → `2` → `all` → `0` → `0` |
| HF PC sounds | `cfg_sounds.json` | `3` → `1` → `2` → `all` → `0` → `0` |
| HFX (2019 binary) | `cfg_hfx_try.json`, `cfg_hfx_data.json` | same as data/stages against `extracted/hfx/apk-assets/HeroFighterX_FullVer.swf` — **failed, §5** |
| HFX (build `f9d84931`) | `cfg_hfx_swf/stages/data/images/sounds.json` | identical keystrokes, but `hfw` = the build, `file` = the **APK itself** (`sources/hfx/HeroFighterX_FullVer-armv8.apk`) |

Representative config (`cfg_data.json`):

```json
{"cwd": "extracted/hf-pc/data",
 "file": ".../sources/hf-pc/work-copy/HFv0.7+.exe",
 "steps": [{"expect": "What do you wish to do", "send": "5"},
           {"expect": "What do you wish to do", "send": "1"},
           {"expect": "What do you wish to do", "send": "2"},
           {"expect": "Type 'all'", "send": "all", "timeout": 600},
           {"expect": "What do you wish to do", "send": "0"},
           {"expect": "What do you wish to do", "send": "0"}]}
```

### 4.2 Rule: never let HFW hit EOF

If HFW is terminated mid-menu it prints `?` repeatedly. Every run above ends with explicit `0`
(Back) → `0` (Exit); all successful runs log `EXITSTATUS: 0 signal: None`.

## 5. Compatibility matrix (what actually worked)

| Input | Tool | Result |
|---|---|---|
| `HFv0.7+.exe` (copy) | 2019 `HFWorkshop_x64.bin` | **full success** — 78 data, 8 stages, 181 images, 100 sounds, 1 SWF, exit 0, no errors |
| `HFv0.7+.exe` | build `f9d84931` | also opens it (78 data IDs) — cross-checked |
| `extracted/hfx/apk-assets/HeroFighterX_FullVer.swf` | 2019 `HFWorkshop_x64.bin` | **failure** (see below) |
| `sources/hfx/HeroFighterX_FullVer-armv8.apk` | build `f9d84931` | **full success** — `Hero Fighter X detected!`, 80 data, 8 stages, 154 images, 132 sounds, 1 SWF, exit 0 |

### 5.1 Exact 2019-binary failure on HFX (evidence)

Log `log_hfx_data.txt`:

* the file **opens** (menu reachable — this build predates the "Hero Fighter X detected!" banner);
* `5 → 1` prints for every HF PC data ID:
  `Data file with ID=136 not found inside the game.` … (all 78 IDs);
* only four IDs matched anything: `277`, `280`, `295`, `316` — with **empty symbol names**;
* `5 → 2 → all` then emits:
  `Error for data file with ID=277: No such Tag ID: 277`, `… ID=280 …`, `… ID=295 …`, `… ID=316 …`;
* **0 files written**; `extracted/hfx/hfw2019-try/` is empty;
* log `log_hfx_try.txt` shows the same menu state before the run was terminated
  (`EXITSTATUS: None signal: 1`).

Root cause: the 2019 release hard-codes the **HF v0.7 data-ID/symbol table** and the pre-HFX AMF
schema; HFX's `limbInfoO`/`SptO`/`BgO` payloads (and its own ID space, 783+) arrive with the
`f9d84931` source build. This matches the forum report in thread `tid=441`.

## 6. Other tooling

| Tool | Used for | Notes |
|---|---|---|
| `python3` + `zlib`/`struct` | SWF tag histograms, `SymbolClass` id→name map, ZIP entry sizes, SHA-256 | ad-hoc scripts, no third-party packages |
| `unzip` | APK and HF PC ZIP inspection (on copies) | APK never re-signed or repackaged |
| `file`, `xxl`, `strings` | PE/UPX and SWF header checks | |
| **JPEXS / FFDec** | **not used in Phase 1** | HFW already covers every resource class the issue asks for (data/stages/images/sounds/SWF). JPEXS is only needed to decompile `DoABC` ActionScript (2 tags in HF PC, 1 in HFX) — that belongs to Phase 2 |
| Paid APIs / gameplay capture | **none** | |

## 7. Known constraints to carry into later phases

* HFW cannot export the 69 localization XML blobs (`Data.Global_<lang><nn>_xml`) or the 9 Flex
  `mx.graphics.shaderClasses.*` blobs — they are `DefineBinaryData` tags outside HFW's menus; a
  generic tag extractor (or JPEXS) would be required if they ever matter.
* Browser-original SWFs are MochiCrypt-encrypted (see `documentation/hf-workshop-METHODOLOGY.md`);
  only unencrypted builds are HFW-editable.
* "Not all HF exe files work with HF Workshop. The official HF exe from HF installer won't work"
  (`tid=317`) — the v0.7+ portable build acquired here **does** work.
* HFW export paths are relative to HFW's cwd — outputs are placed deliberately per run (see §4).
