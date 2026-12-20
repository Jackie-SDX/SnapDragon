# Hero Fighter X · Route A r13 · ARM64 test build

[Download the r13 APK from Box](https://app.box.com/s/tqcuuou5d8vzdg8yds8v7dvpfp9irssp) · [32-bit ARMv7 build](../docs/32-bit-armv7.md) · [Published r11 input](https://github.com/Jackie-SDX/SnapDragon/releases/tag/route-a-test-build-2026-12-18-r11) · [Corrected level-50 save](https://app.box.com/s/kefijzqtbt23lel0ppeilcmshk1n0s82) · [Updated save editor](https://app.box.com/s/urb16ttpnxh572ycaps5rrib6nti25em)

**Export a backup before updating or importing.** A successful import replaces the active save. Keep a separate copy of your last known good export somewhere outside the app. Box may say it cannot preview an APK. Use **Download** on that page. The link allows downloads without signing in.

### What the REDMI test established

On a **REDMI 15C 4G** the r12 build showed the one-second announcement followed by the manual restart prompt. The imported level-50 save with 500 cards appeared after closing and reopening the game. That confirms the write worked in this case. The earlier Android probe called the restart helper directly and missed the step connecting the game to Android. The old manual message covered several failure paths, so it cannot identify a single exception on that phone.

**r13 replaces that connection.** Android now handles the countdown and can wait for the document picker to give the game focus again. The save decoder, write confirmation and rollback behavior are unchanged. There is one compatibility correction to the act counter during import. The initial r13 build is ARM64 only; a 32-bit ARMv7 variant for older phones is documented below. A full r13 run on the REDMI is still needed.

### Fixing the black screen after Training → Fight

**If the affected save is already installed, export it first, update over r12 and import that export once.** This keeps newer play progress. Installing r13 alone leaves existing data untouched. You can also import the corrected example linked above if you want exactly the level-50, 500-card, tutorial-complete state. Importing an older example replaces any progress made since then.

The old tutorial-complete sample was structurally valid. The editor accepted 40 as the completed-act count because the save reserves 40 rows of stage data. This game has seven playable story acts. The Training loader uses the act count as an inclusive array index. After a player taps Fight it can read past the end of the options table and throw error #1009 while the music continues.

The sample repair changes **one byte** at zero-based offset 1824, from decimal 40 to 7. The remaining 3,601 bytes are identical. All 22 hero levels, 20 card counts, tutorial and intro flags, currencies, 40 stage rows and other fields are preserved. The supplied sample matched the repository's previous `HeroFighterX_maxed_phase9.hfxsave` exactly. The public correction was generated from that repository fixture.

| Training check | Result |
| --- | --- |
| Game tables | The Global initializer, method 178, creates three option tables of eight arrays each. The last row is empty. The map uses indices 0 through 6 for playable acts and progress 7 after completing them. |
| Failing instructions | In MainTimeline.LoadGamePlay, method 4708, the three Training loops and one Mission loop each iterate from zero through `act_reached`, inclusive. Index 8 yields no array. Reading its length after an Array cast raises a null-reference error. |
| Runtime reproduction | `route-a/tests/training_loader.py` runs the original table initialization instructions and four original loop bodies in an isolated Ruffle harness. It uses the game constant pool, with small stand-ins for the surrounding classes. The old file triggered #1009 in all four tests. The corrected file completed all four, collecting 22 enemies, 4 allies, 13 soldiers and 13 mission soldiers. This isolates the loading fault. The harness does not render a fight. |
| Import behavior | After validation, r13 changes only `act_reached` values 8 through 40 to 7 in the decoded working copy before saving. Both SOL and HFXSAVE1 take this path. The selected source file is never edited. Out-of-range or malformed inputs rejected by the existing checks still fail. |
| Editor behavior | The editor now distinguishes the 40 storage rows from the maximum completed-act count of 7. Verify flags unsafe counts and returns a failure status. Normal encoding repairs the count, strict encoding refuses it, and progress inference ignores reserved rows. Explicit story completion accepts 0 through 7. The proof generator and stored examples use 7. |

To repair an old export on a computer, run the following commands on a copy from `projects/hfx-save-editor` (or the archive's `projects/hfx-save-editor` folder). Normal encoding also applies the existing consistency checks. Read the reported changes before importing. On the old tutorial-complete sample the editor produced the exact corrected file linked above.

```sh
python3 hfxsave.py decode old.hfxsave -o old.txt
python3 hfxsave.py encode old.txt -o repaired.hfxsave
python3 hfxsave.py verify repaired.hfxsave
```

## Updating and using it

1. In the existing game open **Options → Export Save**. Confirm the saved filename and nonzero byte count. Keep the exported file even after a successful update.
2. Open `HeroFighterX_RouteA-r13-arm64.apk` and choose **Update**. It uses the same package and signing certificate as both r12 and the r11 document-import APK shared via Box. There is no need to uninstall r12, clear game data or repeat the opening skip. Its Android version code increases by one. The displayed game version stays at 1.091.
3. If Android reports a signature conflict, stop and check the installed build. Another r11 release can use a different key. **Uninstalling or clearing app data can erase your progress.** An older version code may also prevent an in-place downgrade.
4. Open **Options → Import Save**. Use Android's picker to choose one readable `.sol` or `.hfxsave` file. Documents, nested folders and Downloads are supported when the provider grants a readable file descriptor.
5. After a confirmed write, the panel shows **Save imported! Restarting in 1 second...** Keep the game in front. The one second is the minimum delay before requesting a fresh start. Android may need additional time to launch the game.
6. Check a known detail such as a hero level or unlocked act. If prompted to restart manually, close the game fully and open it again before playing. There is no need to import the same file twice.

Export still tries `Download/HeroFighterX_save.hfxsave` and then numbered names such as `HeroFighterX_save-1.hfxsave`. The existing path verifies the saved file by reading it back. The existing export dialogs remain available if direct writing fails. Import does not write to the chosen document.

## What each result means

| Situation | Feedback or behavior | What to do |
| --- | --- | --- |
| Empty byte stream | Invalid save. File is empty (0 bytes). | Recover a nonempty backup. Moving an empty file cannot restore it. |
| Provider reports zero bytes and reading fails | Invalid save. File is empty or unreadable. | Check file size and whether the provider has downloaded the file. |
| PDF or unrelated file | Not an HFX save. Choose .sol or .hfxsave. | Select a game save. A PDF header is recognized even after renaming the file. |
| Recognizable save header or save filename, failed decoding or missing game data | Invalid or damaged HFX save. | Verify a copy with the editor. Use a known good export if necessary. |
| File over 1 MiB | File too large for an HFX save | Check the selected file. The included examples are about 3.5 KiB. |
| Provider refuses access or fails to deliver data | Import read failed. Try a local copy. | Download a cloud file locally or use another provider. No particular folder is required. |
| No response to the read for 20 seconds of active runtime | Import timed out. Try a local copy. | Reopen the picker. The abandoned read cannot apply a save through its old listeners. |
| Picker canceled or unavailable | Cancellation or an open error | The current save remains in use. |
| Write pending or failed | Previous save restored, or a warning to check storage and the backup | No automatic restart. A restoration is reported only after its own confirmed flush. |
| R13-A | The private session file was missing or unreadable. | Reopen manually. Report this code if it repeats. |
| R13-W | AIR could not write its reply to the private directory. | Check free storage and reopen manually. |
| R13-L | Android could not complete the launch. | Make sure the game stays in front and reopen it manually. |
| R13-T | The original game is still running 15 seconds after the request. | The panel unlocks without automatically retrying. Reopen manually. |
| Game closes but stays closed | Android did not complete the launcher step. | Launch it normally. A confirmed import does not require another import. |

Recognition uses the actual bytes first. A valid save can still work under a different filename. A filename is only a hint for classifying failure. A provider can report zero when the length is unknown, so r13 still attempts the read and accepts nonempty valid bytes. The size guard runs before loading when size is available and again on the returned bytes. A provider that withholds size can still cause AIR to buffer data before that second check.

## What changed and why

### 1. Reading a document outside Downloads

Android grants read access to the selected document. A provider may encode a document ID like `primary%3ADocuments%2FSaves%2Fslot.sol`. The old AIR reader split such an ID at an encoded slash and tried to look up its parent. Some providers deny that lookup even when the selected file is readable. The app could then report error #3003 or suggest moving the file to Downloads.

The previous fix in `fix_document_import.py` keeps the exact selected URI for single-document reads in mode `r` and passes it to AIR's existing file-descriptor open. Tree and write paths keep their existing behavior. r13 retains that method. It does not request general storage access or try to turn a provider URI into a guessed filesystem path. See [the Android reader test](route-a/tests/document_import/README.md) for the original investigation and controls.

### 2. Validation and callbacks

The existing `HFXFormat.as` decoder already handles the HFXSAVE1 wrapper and raw Flash SharedObject containers. r13 reuses its AMF3 structure checks, rejects trailing wrapper bytes and adds a small game-data check before replacement. It checks an integer act from 0 through 40, hero arrays, 20 card counts, and 40 stage rows of 16 finite numeric entries. It checks up to 22 stored hero levels and requires at least 22 cap entries. A short `pow_c` array can represent locked heroes. Optional fields and named array properties remain supported.

This is a compatibility check for this game build. It cannot guarantee that every value combination will play correctly. Older or unusual saves with shorter stage or cap tables can be refused. The separate Python tool still handles detailed checking, editing and repair. Run it on a copy from the parent directory.

```sh
python3 hfxsave.py verify backup.hfxsave
python3 hfxsave.py info backup.sol
```

`HFXBackup.as` holds the selected FileReference until completion, rejects stale callbacks, removes listeners on cleanup and handles exceptions, I/O errors, security errors and timeouts. The import and export buttons ignore taps while a read or the restart is pending. On failure there is no call to the restart bridge.

### 3. Protecting the active save

The old code enumerated names and values separately, checked only the first value, and used a truthiness test for `SharedObject.flush()`. Both `"pending"` and `"flushed"` are nonempty strings.

r13 reads each key and its value together, snapshots the live top-level entries, replaces values, drops stale keys and checks the count and every assigned value. Replacement does not mutate nested objects. Only `SharedObjectFlushStatus.FLUSHED` allows success. A pending result, exception or mismatch triggers a best-effort restoration of the original entries and a second flush. If that also fails, the app warns instead of claiming recovery. No successful import is announced until the first flush is confirmed.

This is an in-memory rollback with a persistence attempt. It cannot guarantee recovery after power loss, storage failure or an Android process interruption during a write. There is no second durable backup created automatically. Keep the manual export.

### 4. Restart after success

The r12 overlay called a second CoreMobile extension context from AIR. That depended on extension lookup, context creation, native function dispatch and the window having focus exactly when the timer fired. r13 removes the added CoreMobile dispatch and returns the extension to its r11 implementation. This release uses AIR's local file API and an Android FileObserver. The existing file-picker code remains separate.

1. The actual launcher class, `AIRAppEntry`, calls the original AIR activity creation method and then attaches `RestartSignal`. The observer is held for the lifetime of the launcher and detached before its original destroy method.
2. Android discards any stale request and writes a fresh random 36-byte session identifier to `files/hfx-restart/ready` inside its private app directory. The observer listens only for a completed write or rename of the sibling file `request`. It never watches the user's folders or the save itself.
3. When the imported save has passed verification and the flush reports success, ActionScript copies exactly those 36 bytes to `request`. It uses the profile-specific directory from AIR's application storage path when available and supports the conventional Android package path. The marker contains no save data, file URI or player identifier. A failed or canceled import leaves it alone.
4. Android compares the bytes with the current session and ignores mismatched, duplicate or incomplete replies. A match consumes both files and starts a 1,000 ms main-thread timer. If the game window still lacks focus, the timer checks every 150 ms for up to 4.5 additional seconds. It expires instead of launching unexpectedly later.
5. The private, non-exported activity in `:hfx_restart` resolves the game's own launcher, registers for Binder death notification and uses a short-lived Messenger callback to ask the original process to close itself. No external process ID is accepted. Once Android confirms the old runtime has ended, the helper opens a fresh task. The new launcher creates a different session ticket, so a previous request cannot cause a reboot loop.
6. If Android declines the request, the UI can return to manual recovery. A helper message or toast can appear first. An active old overlay reports R13-T at 15 seconds and releases its button lock. The game does not attempt a second restart by itself. Android logging uses the tag `HFXRestart` and never prints the ticket.

The process callback expires after seven seconds. There are no new permissions, exported restart entry points, background services or alarms. A successful Android launch still depends on the device's foreground and lifecycle behavior.

## Build and audit

The package is `air.com.martialstudio.herofighterx1`. Version code **1091002** replaces r12’s 1091001. Minimum SDK 21 and target SDK 36 are unchanged. The only native ABI is `arm64-v8a`.

| Artifact | SHA-256 |
| --- | --- |
| Published r11 APK | `c3457d390101b05269229f7416a03a1df10b54446692371a9b9d7b53f7d732b4` |
| Phone-tested r11 document-import APK used for this build | `3bcedaf8a9fd413083c1820dd62ae73b027eb244754277053ccfc82d84511a36` |
| **r13 APK, 58,123,019 bytes** | `1064e4a2422328e679e39162be054bc50edd9cb71737353e2eaf070bbf2e36c4` |
| r11 document-import, r12 and r13 signing certificate | `daa7c54c0ab5d976da64a40a6ff36dd364bf1f9a8a089e4f4325336f3088d876` |
| r13 game SWF | `1eddb71524bc3e629604f404c25879ad100f1d5374a2f11e7e22413b1f47a17f` |
| Corrected level-50 save | `e36291b039e9a98677480621253292ee7fc4d39db67160ef89cd9ff85d74e714` |
| r13 bridge DEX | `0b24897b4d1cdebe2b6d9a3061f96770262837aa26ba94fc4860c04850e80d64` |

The build script accepts only the two exact r11 inputs above. It removes the known appended r11 overlay and checks the SHA-256 of the recovered damage-patched bytecode. It reverses the documented slot change in memory and checks the original bytecode hash against the release manifest. It then uses the existing compiler, graft, hook and verification path to apply the same `hpDeducted` Number fix once and attach the new overlay. This avoids stacking two frame hooks. It never rewrites a native library.

Relative to the r11 document-import APK the three changed payloads are the game SWF, `classes.dex` and the binary Android manifest. The new payload is `classes2.dex`. Signatures and ZIP metadata are regenerated. Comparing the primary DEX after disassembly with that r11 build showed changes only in `AIRAppEntry`. The second DEX contains the observer, restart activity and generated callbacks. Relative to r12, the same four payloads changed and the set of ZIP entries stayed the same. No native library changed.

### Rebuild from the repository or source bundle

Preserve the project layout under `projects/`: the route-a source imports the shared `swf-abc-diff` modules from `projects/swf-abc-diff` and the save editor from `projects/hfx-save-editor`. Use Linux, Python 3.12, JDK 17, Apache Flex 4.16.1, playerglobal 11.1, Apktool 2.12.1, Android API 30 android.jar, Android Build Tools 35.0.0 and platform-tools. Put Java and the Android build tools on PATH. The `../tools/provision_runtime.sh` script records the Flex, playerglobal and Ruffle downloads and the minimal Flex XML used by CI. Its installation steps assume a GitHub runner. For local use set the paths below to your installations.

```sh
cd projects/hfx-repackaging/source/route-a
export FLEX_HOME=/path/to/flex
export HFX_CONF=/path/to/minconf.xml
export APKTOOL=/path/to/apktool_2.12.1.jar
export ANDROID_JAR="$ANDROID_HOME/platforms/android-30/android.jar"
export PATH="$ANDROID_HOME/build-tools/35.0.0:$ANDROID_HOME/platform-tools:$PATH"
python3 build_r13.py /path/to/HeroFighterX_RouteA-test-r11.apk \
  --keystore /path/to/your-route-a-testkey.jks
zipalign -c -p 4 build/HeroFighterX_RouteA-r13-arm64.apk
apksigner verify --verbose --print-certs build/HeroFighterX_RouteA-r13-arm64.apk
```

For an independent test key use the existing helper `python3 -c 'import patch_apk; patch_apk.ensure_keystore("testkey.jks")'` and pass that file to the build. The repository test-key settings are for disposable builds only. The key used for the distributed APK is excluded. A different key changes signatures and prevents an in-place update over this build. Rebuilds can differ at the APK byte level due to signing and archive timestamps.

### 32-bit (armeabi-v7a) build

The 32-bit variant starts from HF Empire's official 32-bit stock APK, `HeroFighterX_FullVer-armv7.apk` (SHA-256 `45d1b125a132f3a8ca79166eba0f728f5e9feb4ed560b28c23e166a7fdf8edd2`). Its inner SWF and `classes.dex` are byte-identical to the ARM64 stock inputs, so the same overlay and DEX patches apply. The script patches the armv7 `libCore.so`, applies the manifest patch and adds the same bridge DEX, then signs with the supplied key.

```sh
export FLEX_HOME=/path/to/flex
export HFX_CONF=/path/to/minconf.xml
export APKTOOL=/path/to/apktool_2.12.1.jar
export ANDROID_JAR="$ANDROID_HOME/platforms/android-30/android.jar"
export PATH="$ANDROID_HOME/build-tools/35.0.0:$ANDROID_HOME/platform-tools:$PATH"
python3 -c 'import patch_apk; patch_apk.ensure_keystore("build/r13-armv7-testkey.jks")'
python3 build_r13_armv7.py /path/to/HeroFighterX_FullVer-armv7.apk \
  --keystore build/r13-armv7-testkey.jks
zipalign -c -p 4 build/HeroFighterX_RouteA-r13-armv7.apk
apksigner verify --verbose --print-certs build/HeroFighterX_RouteA-r13-armv7.apk
```

The published armv7 build is 51,589,903 bytes with SHA-256 `17b11ec2f086457c518e42064607298fb70e214b3a1e1305f9dbacc43346a6bb`. Its SWF, `classes.dex` and `classes2.dex` match the ARM64 r13 hashes above; `lib/armeabi-v7a/libCore.so` is `2510a862bbb2be77eb89075c7c7e7f5406ac5d71f5c7acddcd1f38dae7c65d62`. See [32-bit ARMv7 build](../docs/32-bit-armv7.md) for the emulator launch evidence; download it from the [GitHub release](https://github.com/Jackie-SDX/SnapDragon/releases/tag/hfx-r13-armv7-2026-12-20) or [Box](https://app.box.com/s/fd0y5eqcrzx22fr0hsofmvspgs9ko0f9).

### Test commands

Use an isolated emulator for the Android probes. The restart script clears only its own `hfx.restart.test13` package. Ensure the emulator is awake and unlocked.

```sh
export RUFFLE=/path/to/ruffle
python3 tests/make_stubbed_game.py
python3 tests/run_tests.py --ruffle "$RUFFLE"
python3 tests/training_loader.py
python3 ../tools/hfx_runtime_lab.py
python3 ../../../hfx-save-editor/test_hfxsave.py
bash tests/restart/run.sh
```

## Evidence and limits

| Check | Observed result |
| --- | --- |
| Android reader in the previous fix | The controlled provider returned 3,602 identical HFXSAVE1 bytes and 3,594 identical SOL bytes, including encoded nested IDs. Android's real document picker also returned matching bytes. The owner then confirmed the fix on the REDMI 15C 4G. |
| Overlay and format | 39 format checks and 60 hook checks passed in Ruffle. Cases included empty completion, zero-size I/O failure, PDF under a save name, unrelated AMF, trailing bytes, oversized metadata, hung reads, repeated taps, manual fallback and write failures. |
| Persistence | The 3,594-byte, 52-field fixture survived two Ruffle sessions. Its measured content fingerprint remained `c171f66c`. A pending write restored the previous values. A throwing write restored memory and reported the failure. |
| Real fixture and editor | All nine runtime checks passed, including the raw SOL, Python proof save, named array properties and independent decoding of the flushed file. The editor suite passed 528 checks with zero failures. |
| Bytecode and game hook | Verification passed with 5,652 methods and 5,181 bodies. Four original verifier quirks remained, with zero additional ones. All 350 measured frames reached the original handler and the overlay. The mutation test caught an intentionally shared method. |
| Ruffle limitations | Control and modified runs both hit the existing orientation and null-text errors #1069 and #2007 in the stubbed game. The comparison found no new error signature. These tests do not establish full native gameplay. |
| Android 11 x86-64 emulator | The test used the disassembled launcher lifecycle from the build and its exact second DEX. A test superclass stands in for ARM64 AIR and writes the ticket. The wrong ticket was ignored. Two matching requests with focus withheld for 1.6 seconds triggered one countdown. The process changed from 3340 to 3518, and the saved test value remained. The final Training update changed only the SWF and signatures compared with this probe input. The test cannot confirm actual AIR file access or HyperOS behavior on the phone. |
| Package and delivery | ZIP integrity, alignment, v1, v2 and v3 signatures passed. The signer reports two inherited v1 metadata warnings for Gradle app metadata and version-control info. The downloaded Box APK matched the signed local file byte for byte in a signed-out browser. |

### Phone acceptance checklist

- Export a backup and update directly over r12. Confirm the old progress is still present.
- Pick a PDF, an empty SOL, an empty HFXSAVE1 file, a truncated copy and a canceled selection. Check the messages and confirm there is no restart or progress change.
- Pick a good save from a nested folder. Look for the one-second message, a single relaunch and the expected progress. Repeat with the other format.
- Choose Training, select heroes and tap Fight. Verify the scene loads, the first opponent appears and you can move. Check the other modes you normally play.
- Return to Options, export again and confirm the earlier backup remains present. Reopen the game once more to confirm persistence.
- If restart is blocked, reopen manually. Record the exact screen message, Android and HyperOS versions, provider and file size if reporting a problem. Include any R13 code you saw and whether reopening manually loaded the imported save. Keep personal saves private.

### Source map

- `src/hfxbackup/HFXBackup.as` handles picker state, status messages, replacement, rollback and restart timing.
- `src/hfxbackup/HFXFormat.as` contains the two decoders and lightweight game-data checks.
- `fix_document_import.py` and `tests/document_import/` contain the original Android reader fix and probes.
- `build_r13.py`, `verify.py`, `android/restart_manifest.py` and `android/build_bridge.sh` rebuild and verify this release.
- `android/hfx/restart/` contains the session observer and private Android helper.
- `tests/HookTest.as`, `tests/SaveFixture.as`, `tests/flash/net/TestFileReference.as` and `../tools/hfx_runtime_lab.py` cover file selection, fixture compatibility, write behavior and persistence. The headless runner now stops its child processes together after each run.
- `tests/training_loader.py` reproduces the old save fault and checks the corrected example. The CLI and its tests are in `projects/hfx-save-editor/hfxsave.py` and `projects/hfx-save-editor/test_hfxsave.py`.
- `tests/restart/` contains the isolated Android restart probe. Its test code is excluded from the game.
