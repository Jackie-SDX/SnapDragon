# HFX Backup Ship Bundle — Contents & Usage

Release: `hfx-backup-ship-2026-12-18`  
Start with **`Simple Summary.md`** for the short version. This file describes the complete package.

## Package layout

| Path | Contents |
|---|---|
| `apk/` | Signed **r11 APK** and its canonical build manifest |
| `tool/` | Final `hfxsave.py`, its 517-check regression suite, fresh decoded example, final test evidence, and the small public fixtures needed to rerun those checks |
| `saves/` | Tutorial-complete max save, its decoded text, and independent verification output |
| `docs/` | Feasibility report, level-105+ damage analysis, and AIR directory-import limitation review |
| `diff/` | HFE-original-vs-r11 **JSON, HTML, text**, separate diff ZIP, execution log, and supplemental damage-slot proof |
| `evidence/` | r11 automated build/test logs and this bundle's validation output |
| `README.md` | Complete project chronicle, including every phase through final packaging |
| `MANIFEST.json` | Machine-readable inventory, source identities, and package metadata |
| `SHA256SUMS.txt` | SHA-256 for every bundled file |

The **swf-abc-diff tool is not bundled**. Only its reports and the separate damage-slot verification are included.

## Install and back up

1. **EXPORT SAVE first.** r11 is signed with a disposable test certificate, different from previous builds. Android can refuse an in-place upgrade; uninstalling can erase local progress.
2. Install `apk/HeroFighterX_RouteA-test-r11.apk` and open **Options**.
3. **EXPORT SAVE** creates `HeroFighterX_save.hfxsave`, then `-2`, `-3`, etc., with automatic extensions and full byte-for-byte read-back verification.
4. To import, **copy** the desired `.hfxsave` or `.sol` into `Download/`, choose **IMPORT SAVE**, and restart.

**Owner-confirmed known bug:** direct import from some other directories still fails. The `Download/` copy is the supported workaround; it is not claimed as fixed. Other r11 behavior was reported working.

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

r11 retains `Game::World.hpDeducted: int → Number` with explicit `0.0`. All **5,099** original method code bodies remain byte-identical and the structural patch is reversible. The owner reported a level-200 hit killing rather than healing; no independent claim is made for every move, level, guarded/lethal hit, or healing path.

The general differ does not display this trait type/default change, so `diff/r11-damage-slot-verification.json` is included specifically to document it.

## Diff and verification boundaries

The HFE baseline SHA-256 is `2c77513f9f7a27595f4cf985a37363c038b025eacc89c7e2374df7ca8adf290a`; r11 is `c3457d390101b05269229f7416a03a1df10b54446692371a9b9d7b53f7d732b4`. swf-abc-diff 1.2.0 completed with 3 added classes, 75 added methods, one changed method, **0 ambiguous methods**, and no incomplete reasons.

Its 45 heuristic findings are review indicators associated with the new backup/file APIs, classes, hook, strings, container, and signing changes. They are **not** a malware verdict or safety certification. See `diff/README.md` and the full JSON/HTML.

Run `sha256sum -c SHA256SUMS.txt` from the extracted bundle root to verify file integrity. No emulator or gameplay was run by the agent during packaging; owner-reported outcomes are labeled as such.
