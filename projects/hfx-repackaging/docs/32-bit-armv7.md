# r13 for 32-bit ARM phones · armeabi-v7a

**Built:** 2026-12-20 · **Game version:** 1.091 · **Package:** `air.com.martialstudio.herofighterx1`

[Download the armv7 APK from GitHub](https://github.com/Jackie-SDX/SnapDragon/releases/tag/hfx-r13-armv7-2026-12-20) · [Box APK](https://app.box.com/s/fd0y5eqcrzx22fr0hsofmvspgs9ko0f9) · [Box evidence ZIP](https://app.box.com/s/b1a2cgbn8e46cwrjog69vsykh3hjqhm7) · [Installation guide](../README.md)

> **Back up first.** This 32-bit build is signed with a fresh test key, different from the ARM64 r13 build and the stock APK. Use **Options → Export Save** in your current game, then uninstall the old copy before installing. Uninstalling clears app data, so do not skip the export.

## APK

| Field | Value |
| --- | --- |
| File | `HeroFighterX-r13-armv7.apk` |
| Size | 51,589,903 bytes (49.2 MiB) |
| SHA-256 | `17b11ec2f086457c518e42064607298fb70e214b3a1e1305f9dbacc43346a6bb` |
| Package | `air.com.martialstudio.herofighterx1` |
| Version | `1.091` (versionCode `1091002`) |
| SDK | minSdk 21 (Android 5.0), targetSdk 36 |
| Native ABI | `armeabi-v7a` only (`libCore.so`, `libysshared.so`) |
| Signing cert SHA-256 | `1a74a7434de6c095bcb9d3280f88d0ddcccd5304dd2e60e2eca0ca0a1b0987bf` |
| Signing key | Fresh disposable test key, `CN=HFX Route A Test Build, OU=Research, O=SnapDragon` |
| Signatures | v1, v2, v3 verified; `zipalign -c -p 4` passed |

## What is inside

The armv7 APK starts from HF Empire's official 32-bit stock APK, `HeroFighterX_FullVer-armv7.apk` (51,554,303 bytes, SHA-256 `45d1b125a132f3a8ca79166eba0f728f5e9feb4ed560b28c23e166a7fdf8edd2`), and applies the same r13 pipeline as the ARM64 build.

| Payload | armv7 build SHA-256 | Matches ARM64 r13 |
| --- | --- | --- |
| Game SWF (`assets/HeroFighterX_FullVer.swf`) | `1eddb71524bc3e629604f404c25879ad100f1d5374a2f11e7e22413b1f47a17f` | Byte-identical |
| Primary DEX (`classes.dex`) | `2c1e013cb5927d9e723d2698cb58c916bdd32f0eb4eef893dffd2e96e3282b41` | Byte-identical |
| Restart bridge (`classes2.dex`) | `0b24897b4d1cdebe2b6d9a3061f96770262837aa26ba94fc4860c04850e80d64` | Byte-identical |
| Patched `lib/armeabi-v7a/libCore.so` | `2510a862bbb2be77eb89075c7c7e7f5406ac5d71f5c7acddcd1f38dae7c65d62` | ARMv7 ABI (same airgate patch as r6 armv7) |
| `lib/armeabi-v7a/libysshared.so` | `e726cfbed2d2406210ac6961123649e55cb19321f47083e7e4f8622efbfdd7a2` | Stock, unchanged |
| `AndroidManifest.xml` | `dd63c45fa86ff592f3c354f1320bfe2bcef98106988f998040035e6547091516` | r13 versionCode + RestartActivity; keeps stock armv7 `uniqueappversionid` |

Only four stock members change (`AndroidManifest.xml`, game SWF, `classes.dex`, `lib/armeabi-v7a/libCore.so`) and one member is added (`classes2.dex`). All other 313 stock members are byte-identical. No `arm64-v8a` libraries are present.

The r13 feature set is included: save export/import through Android's document picker, the automatic restart bridge, the Training → Fight `act_reached` fix, and the damage-overflow fix. The ABC verifier passes: 5,652 methods, 5,181 bodies, 0 new body problems against the stock baseline, hook contract passed, damage candidate passed.

## Emulator launch check

Tested on **2026-12-20** with redroid `15.0.0-latest` (Android 15, SDK 35) on the Ubuntu ARM64 runner, software/guest GPU (no KVM), 1280×720 landscape. The emulator exposes `arm64-v8a,armeabi-v7a,armeabi`; Android installed the APK with `primaryCpuAbi=armeabi-v7a`, so it ran as a 32-bit app.

| Check | Result |
| --- | --- |
| Fresh install | `adb install -r` succeeded; versionCode 1091002, versionName 1.091 |
| Cold launch | `am start -W .../.AIRAppEntry` → `Status: ok`, `TotalTime: 147 ms` (first launch); a second cold start after force-stop took `206 ms` |
| Adobe AIR extensions | 6/6 loaded on `Android-ARM`: CoreMobile, social, Chartboost, AirAdColony, GoViral, AndroidIAB |
| Title screen | Rendered at 1280×720: "HERO FIGHTER X — Tap to start" (v1.09) |
| Stability | Process alive and focused at 60 s and after the cold relaunch (65 s); no crash, ANR, `FATAL EXCEPTION`, `VerifyError`, or AS3 `Error #` lines |
| Restart bridge | Private `files/hfx-restart/ready` ticket created at launch |
| Gameplay / import | Not tested (launch-only check as requested) |

**Android 15 system dialogs.** The first launch showed the one-time "Viewing full screen" hint and Android's 32-bit deprecation warning ("This app isn't compatible with the latest version of Android. Check for an update or contact the app's developer."). Both are system dialogs, not game errors. Tapping through them leaves the game on its title screen; the second cold start went straight to the title screen with no dialog. Older Android versions may not show either dialog.

**Non-fatal log lines.** The bundled Chartboost ad SDK logs `WRITE_EXTERNAL_STORAGE`/initialization errors because Android 15 does not grant the legacy storage permission to a targetSdk 36 app. An extension reflection path logs `NoSuchFieldException: sAndroidActivityWrapper`, and the software GPU logs SwiftShader Vulkan warnings. None stopped the game or produced AS3 errors.

### Limits

- Launch was verified on an Android 15 arm64 emulator with 32-bit ABI support, not on a physical 32-bit phone or on Android 5–11. The build keeps minSdk 21 and uses the official armv7 stock base, but older-phone runtime testing is still a hands-on check.
- The restart bridge and save import/export paths were not exercised beyond loading at startup (a ready ticket was written). Gameplay was not tested.
- The build uses a fresh test signing key; uninstall any previous copy after exporting your save.

## Rebuild

Requirements: Linux, Python 3.12 (3.11+ works), JDK 17, Apache Flex 4.16.1 + playerglobal 11.1, Apktool 2.12.1, Android API 30 `android.jar`, Android Build Tools 35.0.0 (`zipalign`, `apksigner`, `d8`), `aapt` (for inspection), and adb for emulator checks. Run from the repository's `projects/hfx-repackaging/source/route-a` directory:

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

The script pins the stock input hash and checks every expected payload hash before assembling the APK. Rebuilds with a different key or archive timestamps will differ at the APK byte level.

## Evidence

Attached to the [GitHub release](https://github.com/Jackie-SDX/SnapDragon/releases/tag/hfx-r13-armv7-2026-12-20) and Box ([APK](https://app.box.com/s/fd0y5eqcrzx22fr0hsofmvspgs9ko0f9), [evidence ZIP](https://app.box.com/s/b1a2cgbn8e46cwrjog69vsykh3hjqhm7)) as `HeroFighterX-r13-armv7-evidence.zip`:

- `screenshots/01-fullscreen-hint.png`, `02-deprecated-abi-warning.png`, `03-title-screen.png`
- `logs/build.log`, `verify.txt`, `apk-check.txt`, `apksigner.txt`, `badging.txt`, `manifest.txt`
- `logs/logcat-first-launch.txt`, `logcat-cold-launch.txt`, `logcat-summary.txt`, `emulator-info.txt`
- Build script: `projects/hfx-repackaging/source/route-a/build_r13_armv7.py`
