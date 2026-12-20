# Release notes · r13

[Installation and recovery](../README.md) · [Editor guide](../../hfx-save-editor/README.md)

## 32-bit ARM build (2026-12-20)

`HeroFighterX-r13-armv7.apk` brings the r13 feature set to older 32-bit ARM phones. It starts from HF Empire's official `armeabi-v7a` stock APK and applies the same overlay, primary-DEX patches, manifest patch and restart bridge as the ARM64 build. The game SWF, `classes.dex` and `classes2.dex` are byte-identical to the ARM64 r13 build; `libCore.so` is the patched ARMv7 library.

- **APK:** `HeroFighterX-r13-armv7.apk`, 51,589,903 bytes, SHA-256 `17b11ec2f086457c518e42064607298fb70e214b3a1e1305f9dbacc43346a6bb`
- **ABI:** `armeabi-v7a` only; minSdk 21, targetSdk 36; package `air.com.martialstudio.herofighterx1`, versionCode `1091002`
- **Signing:** fresh disposable test key (certificate SHA-256 `1a74a7434de6c095bcb9d3280f88d0ddcccd5304dd2e60e2eca0ca0a1b0987bf`). Back up with **Options → Export Save**, then uninstall any previous copy before installing. It cannot update the ARM64 build in place.
- **Emulator check:** Android 15 arm64 emulator (redroid, 32-bit ABI), fresh install, 6/6 AIR extensions loaded on `Android-ARM`, title screen rendered, process alive and focused past 60 s on two cold launches, no crash or AS3 errors. Gameplay and import were not tested.
- **Details and checksums:** [32-bit ARMv7 build](32-bit-armv7.md) · [Box APK](https://app.box.com/s/fd0y5eqcrzx22fr0hsofmvspgs9ko0f9) · [Box evidence ZIP](https://app.box.com/s/b1a2cgbn8e46cwrjog69vsykh3hjqhm7)

## Training after an import

The previous level-50 example had a valid binary structure and an invalid story count. Its generator wrote `act_reached = 40` because the save reserves 40 rows of stage data. The older editor used that storage size as its limit, so the example passed validation.

The game has seven playable story acts. Its Training loader reads option tables from index zero through the saved count, including the last index. Each table ends at index 7. With the old count, index 8 returned no array. Reading its length raised error #1009 after **Fight**, leaving the screen black while the music continued.

The corrected example changes one byte at zero-based offset 1824 from decimal 40 to 7. The other 3,601 bytes are identical, including all 40 stage rows. The 22 heroes retain level 50 and cap 255. The profile keeps 500 copies of each card, 300 gems, `intro_done = true` and `tutorial_done = 10`.

- **Game** — After validating an imported file, r13 sets a legacy count of 8 through 40 to 7 in the working copy. It rejects negative, fractional or larger counts. The file selected in the picker stays intact. The change applies to both supported formats when imported.
- **Editor** — Verification flags unsafe counts. Normal encoding repairs them, strict encoding refuses repairs, and stage inference ignores reserved rows. Explicit story completion accepts 0 through 7. The bundled tests reproduce the old count in temporary copies of both formats.

## Save handling

**Export.** The game selects the first unused backup name, writes the file and reads it back for comparison. The system save dialog remains available when the direct write cannot complete.

**Import from other folders.** Android grants access to a selected document. The reader now opens that document directly. Previously, an encoded slash in a nested document ID could trigger an unnecessary lookup of its parent folder and fail even with permission to read the file.

**Validation.** The importer examines the file contents and recognizes both the `HFXSAVE1` wrapper and raw SharedObjects. It checks the act count and the hero, cap, card and stage data used by the game. It distinguishes an empty file, an unrelated document, a damaged save and a provider read failure. Size checks apply before reading when the size is known and again on the returned bytes. The limit is 1 MiB. An unresponsive read expires after 20 seconds of active runtime. Late callbacks are ignored.

**Write protection.** The game snapshots the active entries, verifies the replacement and requires the storage system to confirm the write. If a write fails or remains pending, it attempts to restore the previous entries and save them again. It reports a successful restoration only after confirmation. A power loss or storage failure can still interrupt recovery. Keep a separate export.

**Automatic restart.** After a confirmed import, the game sends Android a single-use signal through private app storage. The signal contains no save data. Android starts the one-second countdown and gives the picker time to return focus. Duplicate or stale requests are ignored. A helper waits for the old game process to exit before reopening the game. Canceled imports, invalid files and unconfirmed writes skip the countdown.

### Manual restart codes

If a confirmed import ends with one of these codes, close the game completely and reopen it once. Check your progress before importing again.

| Code | Meaning |
| --- | --- |
| `R13-A` | The current restart session could not be read. |
| `R13-W` | The game could not write the restart request. Check available storage. |
| `R13-L` | Android could not complete the launch. Keep the game in the foreground during import. |
| `R13-T` | The old game process was still active after 15 seconds. The panel unlocks without retrying. |

## Combat at high levels

Older builds could turn a large hit into healing when the damage value overflowed a signed integer. The game retains the fix that stores `Game::World.hpDeducted` as a floating-point `Number` initialized to zero. A level-200 hit was confirmed to defeat an enemy in a device test of this fix. The editor continues to warn at level 105 and above for compatibility with older builds.

## Verification

| Check | Result |
| --- | --- |
| REDMI 15C 4G, ARM64 | The tester confirmed automatic restart after import and successful loading of **Training → Fight** with the corrected save. |
| Training and Mission loading | The four option-building loops and table initialization matched the signed APK. In an isolated runtime test, all four loops reproduced #1009 with the old count and all four completed with the corrected count. |
| Bundled Python suite | 539 checks passed, including damaged input, cross-format conversion, named edits, sparse arrays, progress, filename protection and sample repair. Run `python3 test_hfxsave.py` from `hfx-save-editor` to repeat them. |
| Save format and import panel | 39 format checks and 60 panel and game integration checks passed in Ruffle. Nine additional runtime checks covered SharedObjects, mixed arrays and saved values. |
| Android restart | An isolated Android test rejected a mismatched request and handled two valid signals during a delayed return to the foreground with a single restart. |
| Android 15 arm64 emulator (32-bit ABI) | Fresh install of the armv7 build launched to the title screen with 6/6 extensions loaded; alive and focused past 60 s on two cold starts; no crash or AS3 errors. |
| Installer | ZIP alignment and Android v1, v2 and v3 signature verification passed. The v1 verifier warns about two unprotected build metadata entries. The signed APK is unchanged from the phone test. |

The automated runtime tests exercise selected game code. The device result covers the reported phone and workflow. Other Android versions, document providers and extreme level combinations can behave differently.

The package uses a community test certificate. The consolidated archive's top-level `MANIFEST.json` records the package ID, Android version code and certificate fingerprint. Use its `SHA256SUMS.txt` to compare an extracted copy with this release; see also the [package verification summary](../../README.md).
