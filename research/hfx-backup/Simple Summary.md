# HFX Backup — Simple Summary (R11a)

## What happened

Hero Fighter X normally keeps progress in one local file. This project added **EXPORT SAVE / IMPORT SAVE** to the game and created **hfxsave.py** for decoding, editing, validating, and rebuilding saves.

**R11a** keeps r11's numbered, byte-verified exports and adds Codex's native document-import fix. The owner reports that saves now import **from any folder**. R11a also retains the damage patch: `Game::World.hpDeducted` changes from signed `int` to `Number`, preventing high-level damage from wrapping negative and healing the enemy. The owner confirmed a level-200 hit now kills instead of healing.

## What is in the R11a ship ZIP

- Patched **R11a APK**.
- Final **hfxsave.py** editor, tests, and example decoded save.
- **Tutorial-complete max save**: all heroes unlocked at level 50, all 20 card counts at 500, and all stored stages cleared. `intro_done=true` and `tutorial_done=10`; the older `intro_done=false` proof is not shipped.
- Full documentation and automated test evidence.
- HFE-original-vs-R11a and r11-vs-R11a reports in **JSON, HTML, text, and a separate diff ZIP**, including the actual native import fix and specific proof of the level-105+ fix.

The diff tool itself is not included.

## Quick start

1. **Export your current save before installing.** R11a uses another test signing key; Android may require uninstalling the old build, which can erase progress.
2. Open **Options → EXPORT SAVE**. Keep the generated `.hfxsave` files.
3. Select your save with **IMPORT SAVE**, then restart. The owner confirms arbitrary folders now work; using `Download/` also remains fine.
4. Optional: import the included max save for a maxed test profile. **It replaces current progress**, so keep your own backup first.

## Editor in one minute

```sh
python3 hfxsave.py decode my.hfxsave -o my.txt
# Edit my.txt, then:
python3 hfxsave.py encode my.txt -o edited.hfxsave
python3 hfxsave.py verify edited.hfxsave
```

The editor checks structure, repairs supported inconsistencies, preserves high levels, and avoids overwriting outputs by default.

## Evidence and limits

Final editor checks passed **517/517** (**518/518** with Ruffle); Route A passed **6/6**; save acceptance passed **6/6**. The original-vs-R11a analysis completed with **0 ambiguous methods**. R11a's game SWF is unchanged, and the import fix is in native `classes.dex`; arbitrary-folder success is owner-reported, not an independent emulator test by the packaging agent.

Read `README.md` for the complete chronicle and `diff/r11a/README.md` for the native change and updated comparisons. This remains a community test build, not an official Marti Wong release.
