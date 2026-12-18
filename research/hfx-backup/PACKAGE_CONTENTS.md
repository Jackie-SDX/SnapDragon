# HFX Backup Ship Bundle R11a — Contents & Usage

Release: `hfx-backup-ship-r11a-2026-12-18`  
Start with **`Simple Summary.md`** for the short version. This file describes the complete package.

## Package layout

| Path | Contents |
|---|---|
| `apk/` | Signed **R11a APK**, its provenance, and the previous r11 build manifest for the byte-identical SWF |
| `tool/` | Final `hfxsave.py`, its 517-check regression suite, fresh decoded example, final test evidence, and the small public fixtures needed to rerun those checks |
| `saves/` | Tutorial-complete max save, its decoded text, and independent verification output |
| `docs/` | Feasibility report, level-105+ damage analysis, and AIR directory-import limitation review |
| `diff/` | Original r11-vs-HFE reports plus the `r11a/` native-import evidence and updated comparisons |
| `evidence/` | r11 automated build/test logs, R11a static checks, and this bundle's validation output |
| `README.md` | Complete project chronicle, including every phase through R11a packaging |
| `MANIFEST.json` | Machine-readable inventory, source identities, and package metadata |
| `SHA256SUMS.txt` | SHA-256 for every bundled file |

The **swf-abc-diff tool is not bundled**. Only its reports, the targeted native source diff, and separate damage-slot verification are included.

## Install and back up

1. **EXPORT SAVE first.** R11a uses another disposable test certificate, different from previous builds. Android can refuse an in-place upgrade; uninstalling can erase local progress.
2. Install `apk/HeroFighterX_RouteA-test-r11a.apk` and open **Options**.
3. **EXPORT SAVE** creates `HeroFighterX_save.hfxsave`, then `-2`, `-3`, etc., with automatic extensions and full byte-for-byte read-back verification.
4. Select the desired `.hfxsave` or `.sol` with **IMPORT SAVE**, then restart.

**R11a import update:** the owner confirms arbitrary folders now work. `Download/` remains supported too. The fix is in native `com.adobe.air.AIRFileUtils.OpenFile`: read-mode `content://…/document/…` selections open directly through the granted content resolver instead of failing AIR's parent-directory precheck. This is owner-reported device evidence, not an emulator test performed during packaging.

## Included max save

`HeroFighterX_maxed_tutorial-complete.hfxsave` is the Phase-9 proof, not the older tutorial-incomplete file:

- `intro_done=true`, `tutorial_done=10`;
- all 22 real hero slots unlocked at level 50 (`50000` raw XP), caps 255;
- every one of the 20 card counts = 500;
- `act_reached=40`, and all 640 stored stage cells = 17;
- 52 keys, valid HFXSAVE1 structure, byte-identical re-encode, and **no consistency notes**.

Importing it **replaces the current profile**. Export your real save first. It is a demonstration profile, not a genuine played-through save.

## Editor quick use

From `tool/`:

```sh
python3 hfxsave.py decode ../saves/HeroFighterX_maxed_tutorial-complete.hfxsave -o my.txt
# Edit my.txt, then:
python3 hfxsave.py encode my.txt -o edited.hfxsave
python3 hfxsave.py verify edited.hfxsave
python3 test_hfxsave.py
```

The final editor supports sparse saves, high levels, cap synchronization, hero/card comments, safe numbered outputs, dry-run, and validation. Its expected plain regression result is **517 passed, 0 failed**; the Ruffle-inclusive result is **518/518**.

## Level-105+ damage fix

R11a retains `Game::World.hpDeducted: int → Number` with explicit `0.0`. Its game SWF is byte-identical to r11, and all **5,099** original method code bodies remain byte-identical to the HFE baseline. The structural patch is reversible. The owner reported a level-200 hit killing rather than healing; no independent claim is made for every move, level, guarded/lethal hit, or healing path.

The general differ does not display this trait type/default change, so `diff/r11a/r11a-damage-slot-verification.json` is included specifically to document it.

## R11a source and diff evidence

The Codex candidate came from the owner's Box link. Its original filename is `HeroFighterX_RouteA-r11-document-import.apk`; Box SHA-1 is `8d55b3f684f9af4cd620870bafd4694527a51a2b`, and APK SHA-256 is `3bcedaf8a9fd413083c1820dd62ae73b027eb244754277053ccfc82d84511a36`. The download matched Box's SHA-1 and passed APK CRC, zipalign, and v1/v2/v3 signature verification.

R11a versus r11: **identical game SWF**, changed `classes.dex` and signing files only. R11a versus HFE: 3 added classes, 75 added methods, one changed method, **0 ambiguous methods**, and no incomplete reasons. The 45 heuristic findings are review indicators, not a malware verdict or safety certification. See `diff/r11a/README.md`, the complete JSON/HTML reports, and the actual `AIRFileUtils.OpenFile` source diff.

Composio MCP returned 401 because no usable API key was available. The public Box endpoint and public ChatGPT share JSON were used instead; the shared chat does not describe this newer native fix. Those boundaries are recorded in the provenance files.

Run `sha256sum -c SHA256SUMS.txt` from the extracted bundle root to verify file integrity. No emulator or gameplay was run by the agent during packaging; owner-reported outcomes are labeled as such.
