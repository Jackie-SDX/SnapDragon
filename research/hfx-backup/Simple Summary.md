# HFX Backup — Simple Summary

## What happened

Hero Fighter X normally keeps progress in one local file. This project added **EXPORT SAVE / IMPORT SAVE** to the game and created **hfxsave.py** for decoding, editing, validating, and rebuilding saves.

The final **r11 APK** also creates numbered backups (`save`, `save-2`, …) and verifies every exported byte. Its damage patch changes `Game::World.hpDeducted` from signed `int` to `Number`, preventing high-level damage from wrapping negative and healing the enemy. The owner confirmed a level-200 hit now kills instead of healing.

## What is in the ship ZIP

- Patched **r11 APK**.
- Final **hfxsave.py** editor, tests, and example decoded save.
- **Tutorial-complete max save**: all heroes unlocked at level 50, all 20 card counts at 500, and all stored stages cleared. `intro_done=true` and `tutorial_done=10`; the older `intro_done=false` proof is not shipped.
- Full documentation and automated test evidence.
- HFE-original-vs-r11 reports in **JSON, HTML, text, and a separate diff ZIP**, plus specific proof of the level-105+ fix.

The diff tool itself is not included.

## Quick start

1. **Export your current save before installing.** r11 uses a test signing key; Android may require uninstalling the old build, which can erase progress.
2. Open **Options → EXPORT SAVE**. Keep the generated `.hfxsave` files.
3. To import, copy the save into **`Download/`**, select it with **IMPORT SAVE**, then restart.
4. **Known bug:** importing directly from some other folders still does not work on the owner's device. Use the `Download/` copy. Everything else was reported working.
5. Optional: import the included max save for a maxed test profile. **It replaces current progress**, so keep your own backup first.

## Editor in one minute

```sh
python3 hfxsave.py decode my.hfxsave -o my.txt
# Edit my.txt, then:
python3 hfxsave.py encode my.txt -o edited.hfxsave
python3 hfxsave.py verify edited.hfxsave
```

The editor checks structure, repairs supported inconsistencies, preserves high levels, and avoids overwriting outputs by default.

## Evidence and limits

Final editor checks passed **517/517** (**518/518** with Ruffle); Route A passed **6/6**; save acceptance passed **6/6**. The original-vs-r11 analysis completed with **0 ambiguous methods**. Its warnings are heuristic review notes, not a safety guarantee.

Read `README.md` for the complete chronicle and `diff/README.md` for the comparison. This remains a community test build, not an official Marti Wong release.
