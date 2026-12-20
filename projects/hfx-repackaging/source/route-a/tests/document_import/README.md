# Read a selected save from another directory

This patch takes the [published Route A r11 APK](https://github.com/Jackie-SDX/SnapDragon/releases/tag/route-a-test-build-2026-12-18-r11) as input. The source tag resolves to `b07cbcb948ed764e046f4b16ea8cd8b6ff2c43e0`. The patch rejects other APKs by SHA-256.

Android grants access to the document selected in the system picker. A document ID can contain encoded slashes, as in `primary%3ADocuments%2FSaves%2Fslot.sol`. AIR splits that ID at the last `%2F`, tries to identify the parent as a directory, and can return error 3003 before opening the selected file. A provider can withhold the parent metadata even when the file is readable.

For mode `r` and a single `content://…/document/…` URI, the patch passes the exact URI into AIR's existing `ContentResolver.openFileDescriptor` call. This covers both the size check and the read. Android still enforces the grant. Tree URIs, local paths, and write modes keep their existing behavior. No storage permissions are added.

## Build a test APK

Use Python 3, a JDK, [Apktool 2.12.1](https://github.com/iBotPeaches/Apktool/releases/tag/v2.12.1), and Android SDK Build Tools 35.0.0 on PATH. Run from `projects/hfx-repackaging/source/route-a`.

```sh
python3 fix_document_import.py /path/to/HeroFighterX_RouteA-test-r11.apk --apktool /path/to/apktool_2.12.1.jar
```

The script aligns and signs the APK under `build/document-import/`, checks the ZIP payloads against r11, then disassembles the signed APK to confirm that only `AIRFileUtils.OpenFile` changed. It reuses or creates a local disposable test key in that directory.

**Export your current save and keep a separate copy before changing builds.** A different certificate prevents an in-place update. Uninstalling the previous build can erase local progress. In the test build, choose **IMPORT SAVE**, select a copy of a known-good save in Documents, and restart after the success message. Check the restored progress. The original Download workaround still applies to providers that cannot supply a usable file descriptor.

## Exercise the Android reader

Use a clean test emulator. The probes package the actual DEX from each input APK alongside the same small test activity. They supply an Android activity in place of starting the ARM64 engine and use a private test provider that exposes only individual documents. They check file size and all bytes, reject a missing document and a write attempt, and distinguish the r11 failure from the expected fixed behavior. A pass for the baseline means the original failure was reproduced.

```sh
export ANDROID_JAR="$ANDROID_HOME/platforms/android-30/android.jar"
bash tests/document_import/build_probes.sh /path/to/HeroFighterX_RouteA-test-r11.apk build/document-import/*.apk
for variant in baseline fixed; do
    adb install -r "build/probes/$variant.apk"
    adb shell am start -n "hfx.probe.$variant/hfx.probe.Probe"
done
adb logcat -s HfxProbe
```

For an Android picker test, place the included fixtures in a new folder on the emulator. Select the named fixture each time. The activity forwards Android's result through the APK's `FileChooserStub.onActivityResult` and then calls the same file reader used for the provider checks.

```sh
adb shell mkdir -p /sdcard/Documents/HfxTest/Slot
adb push build/probes/assets/save.hfxsave /sdcard/Documents/HfxTest/Slot/
adb push build/probes/assets/save.sol /sdcard/Documents/HfxTest/Slot/
adb shell am start -n hfx.probe.fixed/hfx.probe.Probe --es folder Documents/HfxTest/Slot --es fixture save.hfxsave
```

Repeat with `save.sol` and with `hfx.probe.baseline`. The probes do not execute the game, parse the save in ActionScript, or verify restored progress after a restart. This patch does not change the original picker's persistent grant handling or add buffering for providers that supply only a non-seekable stream.
