# Hero Fighter X · Save Backup & Restore

**r13 · Android ARM64 · Game version 1.091**

> In the consolidated archive the APK is included at `apk/HeroFighterX-r13-arm64.apk`. In the Git repository it is attached to the release/Box links instead of being committed as a binary.

Export progress from the game, restore a backup through Android’s file picker, or edit a copy on a computer. The installer and example save are included. Python is optional.

**Back up your current game before updating or importing.** Import replaces the active profile. Keep a separate copy of your last good export outside the app.

## Install or update

1. Extract the ZIP. If your current game has **Options → Export Save**, use it first. Check that the exported file has a nonzero size.
2. On a phone running 64-bit Android for ARM, install `HeroFighterX-r13-arm64.apk` — included in the consolidated archive at `projects/hfx-repackaging/apk/HeroFighterX-r13-arm64.apk`, or [download the r13 APK from Box](https://app.box.com/s/tqcuuou5d8vzdg8yds8v7dvpfp9irssp). If Android asks, allow installation from your file manager for this install. You can disable that permission afterward.
3. Choose **Update** if offered, or **Install** for a new installation. Open the game and check your progress.

An in-place update requires the same Android package and signing key. If Android reports a conflicting signature, stop and secure your progress before removing anything. Uninstalling or clearing app data can erase local saves. The APK requires `arm64-v8a`. A phone with a 32-bit Android system cannot run it.

## Export a backup

Open **Options → Export Save** and wait for the filename and byte count. The game first tries `Download/HeroFighterX_save.hfxsave`. If that name exists, it tries `HeroFighterX_save-2.hfxsave`, then `-3`, and so on. It reads the file back to check the bytes. If the phone opens a save dialog, keep the `.hfxsave` extension.

Copy important exports to a second location. A dated folder or a short note about the last act you cleared makes it easier to choose the right backup later.

## Restore progress

1. Open **Options → Import Save**. Choose a single `.hfxsave` or `.sol` file using the Android picker. Documents, Downloads and nested folders work when the provider grants read access.
2. Once the game confirms the write, it shows **Save imported! Restarting in 1 second...** Keep the game in front. Android may take a few more seconds to reopen it.
3. Check a known hero level or act. If the game asks for a manual restart, close it fully and open it once. A confirmed import is already saved.

The picker reads the selected file without changing it. Canceling or selecting an invalid file does not start a restart.

### Recover an older save that freezes at Training → Fight

If the music plays over a black screen after **Fight**, export your **current progress**, install r13 and import that export once. Installing the update alone leaves existing data untouched. The importer corrects the affected act counter as it loads the file. After the restart, retry Training and make a fresh export.

Use your own export to keep progress made since the original import. The example below replaces your profile.

## Included level-50 profile

Import [HeroFighterX-Level50.hfxsave](saves/HeroFighterX-Level50.hfxsave) to start with the intro and tutorial complete, all seven story acts cleared, 22 heroes at level 50, 500 copies of each of the 20 card types and 300 gems. The [matching text file](saves/HeroFighterX-Level50.txt) is for editing on a computer. Only the binary save goes into the game.

## If something goes wrong

| What you see | What to do |
| --- | --- |
| Empty file or 0 bytes | Recover another export. An empty file contains no progress. |
| Not an HFX save | Check the file you selected. Renaming a PDF or a text file cannot convert it. |
| Invalid or damaged HFX save | Check a copy with the editor’s `verify` command. Use an earlier backup if the file is truncated. |
| File too large | Choose a single save up to 1 MiB. Extract it first if it is inside a ZIP. |
| Read failed, empty or unreadable, or timed out | Make sure the file has finished downloading. Try a local copy or another document provider. |
| Write failed or pending | Check available storage and the recovery message. Keep your last good backup until you have verified the active profile. |
| Game closed after a successful import | Open the game once. Check the imported profile before trying another import. |

## Further reading

- [Save editor guide](../hfx-save-editor/README.md) covers the optional Python tool, automatic filenames, named edits, stage planning and recovery.
- [Technical build guide](source/README-r13.md) covers the r13 source, rebuild steps and verification details.
- [Release notes and verification](docs/Release-notes.md) cover the fixes, restart codes and test results.
- [R13 diff evidence](../swf-abc-diff/reports/hfx-r13-diff-2026-12-18/README.md) records the structural comparison and verification logs.
- The consolidated archive's top-level `MANIFEST.json` and `SHA256SUMS.txt` list every file and checksum.

Hero Fighter X was created by **Marti Wong**. The base Android package came from [HF Empire](https://hf-empire.com/). This is an unofficial community modification. The original game and artwork belong to their respective rights holders.
