# Hero Fighter X · Save Backup & Restore

**r13 · Android ARM64 + 32-bit ARMv7 · Game version 1.091**

> In the consolidated archive the ARM64 APK is included at `apk/HeroFighterX-r13-arm64.apk`. The 32-bit ARMv7 APK is attached to the [r13 armv7 GitHub release](https://github.com/Jackie-SDX/SnapDragon/releases/tag/hfx-r13-armv7-2026-12-20) and Box ([APK](https://app.box.com/s/fd0y5eqcrzx22fr0hsofmvspgs9ko0f9), [evidence ZIP](https://app.box.com/s/b1a2cgbn8e46cwrjog69vsykh3hjqhm7)). In the Git repository APKs are attached to release/Box links instead of being committed as binaries.

Export progress from the game, restore a backup through Android’s file picker, or edit a copy on a computer. The installer and example save are included. Python is optional.

**Back up your current game before updating or importing.** Import replaces the active profile. Keep a separate copy of your last good export outside the app.

## Install or update

1. Extract the ZIP. If your current game has **Options → Export Save**, use it first. Check that the exported file has a nonzero size.
2. Choose the APK that matches your phone:
   - **64-bit Android for ARM (normal):** install `HeroFighterX-r13-arm64.apk` — included in the consolidated archive at `projects/hfx-repackaging/apk/HeroFighterX-r13-arm64.apk`, or [download the r13 ARM64 APK from Box](https://app.box.com/s/tqcuuou5d8vzdg8yds8v7dvpfp9irssp).
   - **Older 32-bit ARM phone (`armeabi-v7a`):** install `HeroFighterX-r13-armv7.apk` — [GitHub release `hfx-r13-armv7-2026-12-20`](https://github.com/Jackie-SDX/SnapDragon/releases/tag/hfx-r13-armv7-2026-12-20) · [Box APK](https://app.box.com/s/fd0y5eqcrzx22fr0hsofmvspgs9ko0f9) · [Box evidence ZIP](https://app.box.com/s/b1a2cgbn8e46cwrjog69vsykh3hjqhm7) · [build and emulator report](docs/32-bit-armv7.md). This build uses a fresh test signing key: **export your save first, then uninstall the old copy before installing it.** The ARM64 and ARMv7 builds cannot update each other in place.

   If Android asks, allow installation from your file manager for this install. You can disable that permission afterward.
3. Choose **Update** if offered, or **Install** for a new installation. Open the game and check your progress.

An in-place update requires the same Android package and signing key. If Android reports a conflicting signature, stop and secure your progress before removing anything. Uninstalling or clearing app data can erase local saves. The ARM64 APK requires `arm64-v8a`; the ARMv7 APK requires `armeabi-v7a` and is intended for older 32-bit phones. A phone with a 64-bit Android system should use the ARM64 build.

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
- [32-bit ARMv7 build](docs/32-bit-armv7.md) covers the older-phone APK, emulator launch check and SHA-256 checksums.
- [Release notes and verification](docs/Release-notes.md) cover the fixes, restart codes and test results.
- [R13 diff evidence](../swf-abc-diff/reports/hfx-r13-diff-2026-12-18/README.md) records the structural comparison and verification logs.
- The consolidated archive's top-level `MANIFEST.json` and `SHA256SUMS.txt` list every file and checksum.

Hero Fighter X was created by **Marti Wong**. The base Android package came from [HF Empire](https://hf-empire.com/). This is an unofficial community modification. The original game and artwork belong to their respective rights holders.
