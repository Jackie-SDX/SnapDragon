# HFX Save Export/Import — Complete Project Report

**Repository:** `Jackie-SDX/SnapDragon` · **Tracking:** issue [#156](https://github.com/Jackie-SDX/SnapDragon/issues/156) (this implementation line) · **Branch:** `oc/session-156` · **Latest build from this line:** r6 (`route-a-test-build-2026-12-17-r6`) · **Report date:** 2026-12-17

> This document records **everything**: the original spec, target-app analysis, every code patch (file by file, with the exact assertions that guard it), the full build pipeline with verbatim commands, every release r1→r7, every failure with its root cause and fix/workaround, every test performed with its evidence, what was deliberately *not* tested, the complete save-format mechanics reference, and the cross-phone portability guide.

---

## Contents

1. [Objective & constraints](#1-objective--constraints)
2. [Target application analysis](#2-target-application-analysis)
3. [How the game stores progress (save-system model)](#3-how-the-game-stores-progress-save-system-model)
4. [Feature design — the `HFXSAVE1:` save code](#4-feature-design--the-hfxsave1-save-code)
5. [Every code change, file by file](#5-every-code-change-file-by-file)
6. [Build pipeline (exact commands)](#6-build-pipeline-exact-commands)
7. [Toolchain & environment](#7-toolchain--environment)
8. [Release history r1 → r7](#8-release-history-r1--r7)
9. [Failures, root causes & fixes](#9-failures-root-causes--fixes)
10. [Workarounds & developer shortcuts](#10-workarounds--developer-shortcuts)
11. [Test matrix & evidence](#11-test-matrix--evidence)
12. [What was NOT tested (honest scope)](#12-what-was-not-tested-honest-scope)
13. [How the save works (mechanics reference)](#13-how-the-save-works-mechanics-reference)
14. [Cross-phone portability — moving your save to a different phone](#14-cross-phone-portability--moving-your-save-to-a-different-phone)
15. [Security & privacy notes](#15-security--privacy-notes)
16. [Evidence index](#16-evidence-index)
17. [Appendix A — ADB file-level backup (alternative path)](#7-appendix-a--adb-file-level-backup-alternative-path)
18. [Appendix B — Reproducible build recipe](#8-appendix-b--reproducible-build-recipe)

---

## 1. Objective & constraints

Give the stock Android build of **Hero Fighter X** a first-class local save backup system, in-game:

- **Export** the full save as a text code on the clipboard.
- **Import** it back — after a data wipe, an uninstall, or on another install.
- **Restore** the pre-import snapshot (undo a bad import).
- Rebuilt and re-signed APK (the stock app has no such feature; its manifest is not debuggable and its signature prevents in-place patching).

Constraints honored throughout:

- **Minimal verification only** — launch to game screen and exercise the feature UI; no gameplay loops, no redundant infinite test rounds. Playing/testing stays with the user.
- **Honest reporting** — every unverifiable claim is marked as such (see §12).
- **Surgical patching** — only the scripts the feature touches may be recompiled; everything else must keep its original Adobe-built bytecode (this rule was written in blood — see §9.1, the r4 red screen).
- Standing user directive: no "unnearrived redundant infinite testing loop", no playing the game.

## 2. Target application analysis

| Property | Value |
|---|---|
| APK | `HeroFighterX_FullVer-armv8.apk` (HF Empire thread tid 380, MediaFire) |
| Stock sha256 | `2c77513f9f7a27595f4cf985a37363c038b025eacc89c7e2374df7ca8adf290a` (58,084,189 B, verified on every fresh download) |
| Package | `air.com.martialstudio.herofighterx1`, versionName `1.091`, versionCode `1091000` |
| Runtime | Adobe AIR 51.2, targetSdk 36, all game code inside `assets/HeroFighterX_FullVer.swf` (35,001,258 B; 893 classes; document class `MainTimeline`) |
| Native | `lib/arm64-v8a/libCore.so` (21,849,904 B) — AIR runtime + ANE glue; contains the license gate |
| Why a rebuild is required | manifest not debuggable, default backup flags; on Android 12+ `adb backup` excludes app data unless `android:debuggable=true`; stock signature prevents overlay installs |

Key findings from the analysis phase (spec comment: [#7760778055](https://github.com/Jackie-SDX/SnapDragon/issues/156#issuecomment-7760778055)):

- All progress flows through **one Flash `SharedObject`**: `SharedObject.getLocal('heroFighterX')`, opened in `MainTimeline.frame1` and held as `Global.so`. Every `Global.Save*()` does `so.data[key] = …; so.flush()` — **83 flush sites**.
- Observed keys: `act_reached, stages, cards_num, pow_c, gem, energy_date, training_date, player_id, invite_code, full_version` (plus more across the 83 sites).
- `ham` is derived from `gem` and behaves like an **integrity field** → saves are restored *verbatim*, never hand-edited.
- A second SO — `getLocal('heroFighterX','/')` — holds settings: language, player names, network settings.
- Nothing else hides state: **no** `EncryptedLocalStore`, no `FileReference`, no clipboard use in stock; `File` appears only in data-authoring helpers.
- The **Options screen is drawn entirely in code** (`MainTimeline.OptionsRun`), so new entries fit cleanly alongside the existing `sfx_on`/`music_on` toggles.

## 3. How the game stores progress (save-system model)

```
Device storage (app-private)
├── SharedObject "heroFighterX"            → .sol file — ALL gameplay progress (Global.so)
├── SharedObject "heroFighterX" @ path "/" → .sol file — settings (language, names, network)
└── SharedObject "heroFighterXSnap"        → .sol file — OUR snapshot history (added by this feature)

In memory
├── Global.so            — live handle to the main SO (frame1 opens it)
└── Global.stages etc.   — working copies; Save*() writes back + flush()
```

- On Android these `.sol` files live under the app's private data (`…/Local Store/#SharedObjects/` — expected path, confirmed indirectly by `run-as` availability; see §12).
- The game only reads them **at boot** (`frame1`) — which is why import must exit and reload (§13).
- `Global.saved_hold` / `SaveHoldPageRefresh()` is the game's own save-hold/reload machinery (relevant to §9.7).

## 4. Feature design — the `HFXSAVE1:` save code

A save code is **self-contained plain text**:

```
HFXSAVE1: <Base64( zlib( AMF3-object ) )>
```

| Stage | Operation |
|---|---|
| Export | merge `Global.so.data` + `'/'` SO data (main SO wins on key collision) → `ByteArray.writeObject` (AMF3) → `ByteArray.compress()` (zlib, Adler-32 checksum) → custom Base64 → prefix `HFXSAVE1:` → `Clipboard.generalClipboard.setData(TEXT_FORMAT, code)` |
| Import | read clipboard text → require prefix → strip 9 chars → Base64-decode (whitespace/newline tolerant) → `uncompress()` (checksum = integrity check) → `readObject()` → type-check (must be a plain Object) → sanity-check `player_id` / `act_reached` / key-count → **snapshot current save** → wipe + apply + `flush()` both SOs → alert → scheduled exit → game reloads fresh |
| Restore | read last entry of `heroFighterXSnap.history` → decode → apply verbatim → alert → scheduled exit |
| Snapshots | taken on `NativeApplication.DEACTIVATE` (app goes to background) and immediately before every import apply; history capped at **5**, deduplicated against the previous code |

Why this design:

- **Clipboard as transport** — zero new permissions, zero UI text fields, works with the user's existing copy/paste habits, and the code survives app-data clears and uninstalls (system-level clip — see the Q1 answer in [#7798951492](https://github.com/Jackie-SDX/SnapDragon/issues/156#issuecomment-7798951492)).
- **zlib inside** — corruption is caught for free by the checksum; no custom CRC needed.
- **AMF3 inside** — the game's native serialization; nested types (arrays/objects/numbers/strings/booleans) round-trip exactly.
- **Sanity checks before apply** — a random/foreign clipboard string can never wipe a save: prefix, decode, type, and `player_id`/`act_reached`/≥5-keys gates all must pass first.
- **Snapshot before apply** — every import is undoable via RESTORE LAST (until the 5-deep history rotates it out).

## 5. Every code change, file by file

All source edits live in one auditable script: **`research/hfx-build/transform.py`** (691 lines). It runs on FFDec-exported ActionScript source and is **assert-driven**: every patch asserts the exact expected occurrence count, so if the stock export ever differs, the build fails loudly instead of silently mis-patching.

Exactly **5 files** are edited; the surgical import rule (§6) guarantees the other **~868 scripts keep their original Adobe ABC**.

### 5.1 `scripts/HeroFighterX_fla/MainTimeline.as` (document class)

**(E1) ANE instance declarations → untyped** — asserts ×1 each:

```as3
public var chartboost:Chartboost;   → public var chartboost:*;
public var AdColony:AirAdColony;    → public var AdColony:*;
public var socialUI:SocialUI;       → public var socialUI:*;
```

**(E2) Closure parameter types → untyped** — asserts: `param2:CBLoadError` ×4, `param2:CBClickError` ×1 → `param2:*`.

**(E3) `new ANEClass(...)` → dynamic construction** — asserts: SocialUI constructors ×3 (TWITTER / FACEBOOK / SINAWEIBO), `new AirAdColony()` ×1. Rewritten to:

```as3
var _aneT1:* = G.aneCls("com.adobe.ane.social.SocialUI");
this.socialUI = new _aneT1(G.aneCls("com.adobe.ane.social.SocialServiceType").TWITTER);
```

**(E4) Static ANE class access → runtime lookup** — 8 patterns, applied only *outside string literals* (string-aware line splitter): `Chartboost.getInstance()`, `Chartboost.`, `GVSocialServiceType.`, `SocialServiceType.`, `ChartboostEvent.`, `CBLocation.`, `CoreMobile.`, `GoViral.` → `G.aneCls("<fqcn>").…`. Followed by a **leftover-token scan** that prints any surviving ANE type token.

**(E6) Options menu — Export / Import / Restore buttons** — inserted after the announcement-button block (anchor asserted ×1: `…visible = false… this.i = 50;`). A `while(this.i <= 162)` loop creates buttons **160/161/162** with labels `EXPORT SAVE` / `IMPORT SAVE` / `RESTORE LAST` (drawn into `box_orange_short_button` via `GenTextA`, auto-fit), then handles presses (guarded by `alertmsg.length == 0`, sfx `_sfx_click2`):

- **160 →** `G.ExportSaveToClipboard()` → alert `Save code copied to clipboard.\nPaste it somewhere safe.` (or `Export failed`)
- **161 →** `G.ImportSaveFromClipboard()` → `ok` = alert `Save imported!\nThe game will restart now.` + `G.ScheduleExit()`; `noclip` / `baddata` / corrupt each have their own alert
- **162 →** `G.RestoreLastSnapshot()` → `ok` = alert `Last snapshot restored!\nThe game will restart now.` + `G.ScheduleExit()`; `none` / corrupt alerts otherwise

**r6 layout (the UI rework):** placement lines are

```as3
this.buttons_x[this.i] = this.stageW * 0.88;
this.buttons_y[this.i] = this.stageH * (0.26 + (this.i - 160) * 0.10);
```

i.e. a compact right-column stack at x = 88 % stage width, rows at 26/36/46 % stage height (verified tap targets on the 720p emulator: `(1126,164)`, `(1126,228)`, `(1126,292)`). This replaced r5's sprawling layout (`x = 0.2/0.5/0.8 × stageW`, y anchored under `ui_texts[121]`, colliding with the blue Game Website / Game Group row). The r6 edit shrank the transform output by 382 chars (MainTimeline `1152189 → 1161827` in r6 vs `→ 1162209` in r5).

**(imports)** — asserts ×1 each: remove 3 ANE imports that FFDec cannot resolve (`com.adobe.ane.social.SocialServiceType`, `com.adobe.ane.social.SocialUI`, `com.jirbo.airadc.AirAdColony`); expand 5 wildcard imports FFDec does not widen to airglobal classes:

```as3
flash.desktop.*   → + NativeApplication
flash.display.*   → + StageOrientation
flash.events.*    → + StageOrientationEvent
flash.media.*     → + AudioPlaybackMode
flash.text.*      → + ReturnKeyLabel, StageText
```

**(E7) Snapshot-on-background hook** — asserted ×1 after the frame1 anchor `this.so = SharedObject.getLocal("heroFighterX"); Global.so = this.so;`:

```as3
NativeApplication.nativeApplication.addEventListener(Event.DEACTIVATE,
    function(param1:Event):void{ G.SaveSnapshot(); });
```

### 5.2 `scripts/Data/G.as` (the SaveIO surface)

Imports added (asserted as one exact block ×1): `flash.desktop.Clipboard`, `flash.desktop.ClipboardFormats`, `flash.desktop.NativeApplication`, `flash.events.TimerEvent`, `flash.net.SharedObject`, `flash.utils.ByteArray`, `flash.utils.Timer`.

Methods appended before the closing braces (tail asserted):

| Method | Purpose |
|---|---|
| `aneCls(fqcn)` | memoized `getDefinitionByName` with try/catch → null; the dynamic ANE lookup used by E3/E4/IAP patches |
| `BuildSaveCode()` | merge main SO + `'/'` SO → `writeObject` → `compress()` → `"HFXSAVE1:" + Base64Encode(...)` |
| `Base64Encode/Decode` | hand-rolled (AS3 has no built-in Base64); decoder skips `=`, `\n`, `\r`, spaces and throws `bad base64 char` otherwise |
| `DecodeSaveCode` | `substr(9)` → decode → `uncompress()` → `readObject()`; returns null on any error or if the result is not a plain Object (rejects Array/String/Number/Boolean) |
| `ApplySaveObject` | **delete every key** in `Global.so.data` → copy imported keys in → `flush()` → open + `flush()` the `'/'` SO |
| `SaveSnapshot` | push `BuildSaveCode()` onto `heroFighterXSnap.history`; skip if identical to last; cap 5 (`shift()` overflow); no-op while `_exitTimer` runs or `Global.so == null` |
| `ExportSaveToClipboard` | build + `Clipboard.generalClipboard.setData(TEXT_FORMAT, code)`; `""` on any error |
| `ImportSaveFromClipboard` | the full import gate (§13); returns `ok` / `noclip` / `baddata` / `bad` |
| `RestoreLastSnapshot` | last history entry → decode → apply; `none` / `bad` / `ok` |
| `ScheduleExit` / `ExitNow` | one-shot `Timer(1400 ms)` → `NativeApplication.nativeApplication.exit()` (guarded: re-entry while timer pending is ignored) |

> Design note vs the original spec: the spec proposed a new class `Data.SaveIO`; implementation appends **static methods to the existing `Data.G`** instead — one fewer new ABC class to graft, and `G` already hosts game-wide utilities. Everything else matches the spec (clipboard export, DEACTIVATE snapshots, sanity checks, Options entries, exit-to-reload).

### 5.3 `scripts/_Android/IAP.as`

ANE neutralization so the recompile resolves (all asserts ×N): `param1:AndroidBillingEvent` ×6 → `param1:*`; `param1:AndroidBillingErrorEvent` ×5 → `param1:*`; `_loc2_:AndroidItemDetails` ×1 → `*`; `_loc2_:AndroidPurchase` ×1 → `*`. Static access → `G.aneCls(...)` for 4 patterns (`AndroidBillingErrorID.`, `AndroidBillingErrorEvent.`, `AndroidBillingEvent.`, `AndroidIAB.`), then a leftover-token scan.

### 5.4 `scripts/Data/LimbInfoFile.as` and `scripts/Data/BgInfoFile.as`

Wildcard `import flash.filesystem.*;` (asserted ×1 each) → explicit `File`, `FileMode`, `FileStream` imports — FFDec does not expand wildcards for these AIR classes during recompile.

### 5.5 `lib/arm64-v8a/libCore.so` (native, via `airgate.py`)

Binary patches for the AIR **license gate** (`needsLicenseFile` / `validateLaunch` checks) so the rebuilt package boots without the original license file. Output must hash to the proven bytes: sha256 `f5a929c061962d1e6c76f87469aa1dc078d3baf3982e25916621b9d29c3c3de6` (21,849,904 B) — the build fails if it doesn't. **This patch is inherited from the earlier Route A line (r3 onward) and is identical across r4/r5/r6.**

### 5.6 `AndroidManifest.xml` (via apktool)

- `android:debuggable = 0xffffffff` (set by `apktool b -d`) — required for the `run-as` ADB safety net (Appendix A) and emulator forensics.
- versionCode `1091000`, versionName `1.091` (observed in `aapt dump badging` for r4–r6).
- All other manifest content untouched; dex untouched (`apktool d` keeps classes*.dex as-is; only assets/SWF + lib are replaced).

### 5.7 Patch inventory (assert summary)

| File | Patches | Guard asserts |
|---|---|---|
| MainTimeline.as | E1 decls, E2 param types, E3 constructors, E4 static access, E6 button block + r6 layout, import fixes ×8, E7 DEACTIVATE hook | 3×1, 4+1, 3+1, anchor×1, imports×1 each, hook×1, leftover scan |
| G.as | imports block, 12 appended methods | imports×1, tail-ends-with assertion |
| IAP.as | 4 untyped replacements, 4 static-access patterns | 6/5/1/1, leftover scan |
| LimbInfoFile.as, BgInfoFile.as | filesystem import expansion | ×1 each |
| libCore.so | airgate license-gate patch | output sha256 pinned |
| manifest | debuggable | `xmltree` check `0xffffffff` |

Final transform gate: prints `OK` only if every assert passed; expected size deltas `MainTimeline 1152189→1161827` (r6), `G 44271→53684`, `IAP 12142→13801`.

## 6. Build pipeline (exact commands)

Working dir `/tmp/opencode/hfx`. Verbatim sequence (r6 cycle; r5 identical modulo names — also recorded in `redscreen-diagnosis.md`):

```bash
# 0. sources: FFDec export of the STOCK swf → swfsrc (873 .as files)
java -jar ffdec/ffdec-cli.jar -export script swfsrc tree/assets/HeroFighterX_FullVer.swf

# 1. transform (asserts must all pass → "OK")
rm -rf swfmod && cp -r swfsrc swfmod && python3 transform.py

# 2. PARTIAL import dir — only the 5 edited scripts (THE r5 fix, §9.1)
mkdir -p swfimp/scripts/HeroFighterX_fla swfimp/scripts/Data swfimp/scripts/_Android
cp swfmod/scripts/HeroFighterX_fla/MainTimeline.as swfimp/scripts/HeroFighterX_fla/
cp swfmod/scripts/Data/{G,LimbInfoFile,BgInfoFile}.as swfimp/scripts/Data/
cp swfmod/scripts/_Android/IAP.as swfimp/scripts/_Android/

# 3. surgical script import into the stock SWF
java -jar ffdec/ffdec-cli.jar -air -onerror ignore \
     -importScript tree/assets/HeroFighterX_FullVer.swf swf_w.swf swfimp

# 4. SURGICALITY PROOF — re-export and diff against stock: must be exactly 5, 0 added/removed
java -jar ffdec/ffdec-cli.jar -onerror ignore -export script swfout swf_w.swf
diff -rq swfsrc swfout     # → exactly the 5 target files differ; "Only in" count = 0

# 5. stage SWF + patch native lib (hash must equal the proven f5a929c0…)
cp swf_w.swf tree/assets/HeroFighterX_FullVer.swf
python3 airgate.py stock.apk -o tree/lib/arm64-v8a/libCore.so

# 6. rebuild APK ( -d = debuggable manifest )
java -jar apktool.jar b -d tree -o hfx6u.apk

# 7. align (16-byte for .so per Android 15 requirements) + sign + verify
./dl/android-16/zipalign -f -P 16 4 hfx6u.apk hfx6.apk
./dl/android-16/zipalign -c -P 16 4 hfx6.apk                       # must pass
java -jar dl/android-16/lib/apksigner.jar sign --ks hfx.jks --ks-pass file:hfx.jks.pass hfx6.apk
java -jar dl/android-16/lib/apksigner.jar verify --verbose hfx6.apk # v1/v2/v3 = true

# 8. metadata checks
unzip -p hfx6.apk assets/HeroFighterX_FullVer.swf | sha256sum      # inner SWF hash
aapt dump badging hfx6.apk                                          # versionCode 1091000
aapt dump xmltree hfx6.apk AndroidManifest.xml | grep -i debuggable # 0xffffffff
```

Install (fresh-key rule): `pm uninstall air.com.martialstudio.herofighterx1` first when the signing key changed, then `pm install …`.

### 6b. armv7 (32-bit) variant build — 2026-12-17 (added for the friend's older phone)

Same recipe, three deltas — no ffdec/transform re-run needed because **the official armv7 stock's inner SWF is byte-identical to the armv8 stock's** (`e02c8ae7…`), so r6's already-transformed SWF applies as-is:

```bash
# 1. stock: HF Empire's official 32-bit APK
#    https://www.mediafire.com/file/tzlxwfckd5ep9l4/HeroFighterX_FullVer-armv7.apk/file
#    51,554,303 B, sha256 45d1b125a132f3a8ca79166eba0f728f5e9feb4ed560b28c23e166a7fdf8edd2
#    (verify: unzip -p … assets/HeroFighterX_FullVer.swf | sha256sum == armv8 stock's)

# 2. decode + drop r6's patched SWF in place (identical bytes, no transform)
java -jar dl/apktool.jar d dl/HeroFighterX_FullVer-armv7.apk -o tree7 -f
cp patched/HeroFighterX_FullVer.swf tree7/assets/ # r6's 435313e7… SWF

# 3. airgate license patch — patterns are ABI-portable (same AIR 51.2.2.6 ABC);
#    patched the 32-bit lib/armeabi-v7a/libCore.so cleanly → 2510a862bbb2be77…
#    (repo airgate.py hardcodes lib/arm64-v8a/ — used a driver script instead)
python3 airgate_driver7.py tree7/assets/lib/armeabi-v7a/libCore.so

# 4. build + align + sign  (same flags as §6; NEW keystore: DN CN=HFX Save Export Build ARM7)
java -jar dl/apktool.jar b tree7 -o hfx7.apk
dl/android-16/zipalign -f -P 16 4 hfx7.apk hfx7-aligned.apk
java -jar dl/android-16/lib/apksigner.jar sign --ks hfx.jks … # v1/v2/v3 = true

# 5. artifact: 51,604,766 B, sha256 6c417e8178a37c53b8b43adfccead7d15f6bbf21eb764d003a74b14eeaef54ba
#    shipped as hfx6-armv7.apk on the r6 release (alongside hfx6.apk)
```

**Verification (redroid Android 15, 32-bit profile `armeabi-v7a,armeabi`):** install → boot (6/6 AdobeAIR extensions "Loading … on Android-ARM", zero AS3 errors) → cover → music-cheat → map (mean RGB 169,145,118 = known map class) → Options (194,176,119) → EXPORT alert (130,112,83) → IMPORT → **app scheduled its exit to the launcher** (pid gone, focus = QuickstepLauncher) → relaunch → straight to the map with progress (no fresh-install onboarding battle = imported `stages` present). Emulator quirks hit en route: a one-time Android **`DeprecatedAbiDialog`** ("built for an older version…") over 32-bit apps — dismiss with Back; and redroid's `vulkan.pastel.so` present-queue hang froze frames once (main thread stuck in `eglSwapBuffers → vkQueueWaitIdle`) — force-stop + relaunch recovered; both are emulator artifacts, not APK defects.

## 7. Toolchain & environment

| Tool | Version / detail |
|---|---|
| apktool | 2.12.0 (`apktool.jar`) |
| JPEXS FFDec | 26.6.0 (`ffdec-cli.jar`) |
| Android build-tools | r36 (`dl/android-16/`: `zipalign`, `lib/apksigner.jar`, `aapt`) — x86_64 binaries run on the aarch64 host via **qemu-user binfmt + `libc6:amd64`** |
| JDK / python3 | host defaults (apksigner prints benign "restricted method" native-access warnings — verification still true) |
| Emulator | `redroid/redroid:15.0.0-latest` container (Android 15, arm64 host), binderfs mounted (`sudo modprobe binder_linux` + `mount -t binder binder /dev/binderfs` — host kernel lacks binder by default), `wm size` 720×1280 physical / landscape 1280×720; adb works after registering qemu-x86_64 binfmt (`:qemu-x86_64:…:/usr/bin/qemu-x86_64:PF` in `/proc/sys/fs/binfmt_misc/register` + `libc6:amd64`) — earlier cycles fell back to `docker exec … input tap/screencap` + `docker cp` |
| Keystore | `hfx.jks` + `hfx.jks.pass` regenerated each wipe cycle; DN `CN=HFX Save Export Build, OU=Research, O=SnapDragon` (armv8 line) / **`CN=HFX Save Export Build ARM7`** (armv7 build — fresh key ⇒ switching versions needs uninstall-first); passphrase never printed |
| Source APK | stock.apk re-downloaded per cycle (MediaFire fresh links; Composio sandboxes reset) and sha256-verified before use |

## 8. Release history r1 → r7

| # | Released (UTC) | Tag | Asset | Size | What it was / known state |
|---|---|---|---|---|---|
| r1 | 2026-12-15 20:01 | `route-a-test-build-2026-12-15` | `HeroFighterX_RouteA-test.apk` | 58,090,193 | First "Route A" export/import build (early ABC-level patch line, new `scripts/hfxbackup/*.as`). **Did not launch correctly.** |
| r2 | 2026-12-15 23:03 | `route-a-test-build-2026-12-15-r2` | `HeroFighterX_RouteA-test.apk` | 58,094,289 | "launch fixed" |
| r3 | 2026-12-16 05:11 | `route-a-test-build-2026-12-16-r3` | `HeroFighterX_RouteA-test.apk` | 58,094,289 | "Error #3800 + settings overlay fit". Per the 3-way diff: **differs from stock in exactly 1 file** (`MainTimeline.as` +3 new `hfxbackup` scripts) — ABC-level, no recompile; **boots**. |
| r4 | 2026-12-16 22:28 | `route-a-test-build-2026-12-16-r4` | `hfx-signed.apk` | 58,199,322 (sha256 `41e40104…`) | First **transform.py** build: full `HFXSAVE1:` clipboard feature (spec [#7760778055](https://github.com/Jackie-SDX/SnapDragon/issues/156#issuecomment-7760778055)). **Red screen on boot** (user device + emulator, §9.1) |
| r5 | 2026-12-17 00:20 | `route-a-test-build-2026-12-17-r5` | `hfx5.apk` | 58,133,786 (sha256 `8d3dbd7543bf2ac6c2ce25dcbf67d38612bf93b4b59ec6dcc0331d68552f8693`) | **Red-screen fix** (surgical 5-script import). User-tested on device: export → clear data → import → uninstall/reinstall → import all worked ([feedback](https://github.com/Jackie-SDX/SnapDragon/issues/156#issuecomment-7795871439)) |
| r6 | 2026-12-17 07:40 | `route-a-test-build-2026-12-17-r6` | `hfx6.apk` **+ `hfx6-armv7.apk`** | 58,133,786 (sha256 `dfe56a77d5e3324286872ba0e9dd53e7cca1cc7b4679c4dfa1c189328ffa7244`) / 51,604,766 (sha256 `6c417e8178a37c53b8b43adfccead7d15f6bbf21eb764d003a74b14eeaef54ba`) | **Compact save UI** (right-column stack) + Q1 clipboard-mechanics answer ([evidence](https://github.com/Jackie-SDX/SnapDragon/issues/156#issuecomment-7798951492)). Inner SWF `435313e7…`. The **armv7 (32-bit) sibling build was added later the same day** (2026-12-17, based on HF Empire's official `HeroFighterX_FullVer-armv7.apk` stock, sha256 `45d1b125a132f3a8ca79166eba0f728f5e9feb4ed560b28c23e166a7fdf8edd2`; same SWF byte-for-byte, airgate-patched 32-bit `libCore.so` sha256 `2510a862…`) — see §14 device compatibility |
| r7 | 2026-12-17 08:12 | `route-a-test-build-2026-12-17-r7` | `HeroFighterX_RouteA-test-r7.apk` + `start-screen-r7.png` | — | **Parallel session's build for issue #217** (different pipeline: `abcpack.graft()` ABC-merge with the #1081 `RTQName*`/`MultinameL*` operand-remap fix; gates: build.py 5161 ABC bodies, verify.py, 6/6 tests, emulator start-screen proof; sha256 `cd199aec…`). Cross-referenced here for completeness — **not built by this line**; r7's own note says tags r4–r6 belong to the #156 session. |

Shared artifacts across r4–r6: debuggable `0xffffffff`, versionCode `1091000`, zipalign `-P 16 4`, signed v1/v2/v3 (v3.1/v4 false — expected), airgate `libCore` `f5a929c0…`.

## 9. Failures, root causes & fixes

### 9.1 r4 red screen — the central failure (root-caused, fixed in r5)

**Symptom** (user device + reproduced 3× in the emulator, incl. fresh install): pure red screen, never reaches the cover/title. 6/6 AdobeAIR extensions load, pid persists, 0 % CPU, **no AS3 errors** in logcat, `.sol` created, taps inert, audio never opens. r3 reached the full title screen *in the same container minutes apart* → environment, libCore, manifest, AIR runtime all exonerated; inner SWF/libCore byte-identical to a previously-booting build → difference is **build content**.

**Diagnosis — 3-way script diff (stock / r3 / r4, FFDec 26.6 exports):**

- r3 (boots): differs from stock in **1** file (+3 new `hfxbackup` scripts) — ABC-level patch, no recompile.
- r4 (red): differs in **41** files = transform's 5 edited files **+ 36 files it never touched** (`Global`, `World`, `Spt`, `Bg`, `HTTP`, `GamePlay`, `mx/*` …). Cause: the r4 pipeline ran `ffdec -importScript <in> <out> <FULL DIR>`, which **recompiles every script in the directory**. Sampled diffs of the 36 were "benign" normalizations (`Number(NaN)`, temp renumbering, `+=`, var hoisting) — but recompiling 36 untouched scripts is an unbounded risk surface (FFDec ABC-writer edge cases in unexamined code), and boot hangs before the cover renders.
- Ruled out along the way: `flash.desktop.Clipboard` **is** implemented in this runtime (`AndroidClipboardManager`, `Clipboard.generalClipboard` present in libCore.so); `AutoEnterTest` (sets `keyPressed[13]` but is never set true — dead flag).

**Fix (r5):** import through a **partial dir containing only the 5 edited scripts** (§6 step 2) so all other scripts keep original Adobe ABC. Verified: re-export differs from stock in exactly those 5 files, 0 added/removed; feature markers present (`HFXSAVE1` ×2, method names ×5, labels wired at `i==160/161`); libCore = proven airgate bytes. r5 booted to full title at t+15 s, stable t+60 s, zero errors — then passed the user's on-device feature tests.

**Lesson encoded:** the surgicality proof (§6 step 4) is now a mandatory build gate.

### 9.2 Operational / process failures (honest record)

- Multiple controller-budget **timeout checkpoints** during the long haul; one workflow **stalled and was cancelled by the user** (2026-12-16 23:05) — recovery resumed from durable branch/session state rather than restarting.
- A ~10-hour stretch with no tangible result (user complaint 2026-12-16 21:36) — much of it lost to stalled runs and the r4 red-screen hunt; resolved once the 3-way diff isolated the full-dir import.
- Earlier controller-history runs showed repeated "final response not captured" / "did not complete" results — fixed in the control plane before this task; every step of this task was checkpointed to the durable branch (`db9397c` pipeline artifacts, `ae84774` diagnosis, `5cf8472` UI, `8b3dd8a` evidence).

### 9.3 Build-time failures handled inside transform.py

- **ANE types unresolvable on recompile** (Chartboost/AdColony/social/IAB live in ANE SWFs, not the main SWF) → E1–E4 + IAP neutralization to `G.aneCls()` dynamic lookup; leftover-token scans gate completion.
- **FFDec wildcard imports don't expand** to airglobal/filesystem classes → explicit import lists (5 in MainTimeline, 3-file filesystem imports).
- **CRLF line endings** in FFDec-exported scripts confirmed; transform normalizes/handles them (noted during the r4 investigation).
- **G.as tail anchoring** — methods are spliced before the exact closing-brace tail (asserted), so a malformed export can't silently truncate the class.

### 9.4 Signing-key churn

A fresh keystore is generated every wipe cycle → `INSTALL_FAILED_UPDATE_INCOMPATIBLE` when installing r6 over r5 (hit live in the emulator). **Fix/workaround:** uninstall previous rX first; documented in every release note. Consequence for users: switching builds requires a reinstall — which is harmless here because the save travels as a clipboard code (§14).

### 9.5 Fresh-install navigation blocker (not a bug — stock onboarding)

On a fresh save, `GameMapRun` head runs `if(Global.stages[0][C.mode_duel] < 4) → SetPage(c_gamesetup)` and `GameSetupRun` then auto-fires `SetPage(c_to_play)` when `stages[0][mode_duel] < 4 && gamesetup_hero.length == 1` — i.e. **any cover tap forces the onboarding duel battle**, position-independent. This is the stock new-player ramp. Bypass for testing via the music-button cheat (§10.1); alternatively `sol` patching (`tutorial_done` 2→10, `intro_done` 02→03 via `run-as`) was proven **insufficient alone** (stages still <4).

### 9.6 Emulator input quirks (scripted-tap only; not seen on device)

- **Stuck touch-edge** (3 occurrences): after rapid scripted tap sequences, `input tap` stops registering until `am force-stop` + restart. Static analysis: press edges are `(touchcount != 0 && touchcount0 == 0)` with a 2-frame deferred zero (`touch_to_be_up` 1→2→0) and dual touch+mouse event streams per injected tap; a lost/duplicated end-event leaves the edge un-rearmed. Stock code, shared with r5 (which the user played on-device without this issue). Workaround: restart the app; pace taps ≥1 s apart.
- **Announcement OK taps not registering** (identical consecutive screenshots) — same class; restart cleared it.
- **One unexplained alert auto-close** (r6 testing): an Options alert vanished and the page returned to the map within ~0.5 s with no tap queued. Exhaustive static analysis established the *possible* dismissers (only `AlertRun`'s press-edge at the OK region, or `keyPressed[13]` — whose sole writer `AutoEnterTest` is never true; the after-alert bounce belongs to `SaveHoldPageRefresh`, not `OptionsRun`; the map renders alerts too, so the queue was genuinely emptied) — no code path fits, so the working hypothesis is **phantom input from redroid's dual touch+mouse injection**. Not reproducible on demand; feature re-verified afterwards; **not observed on device**. Recorded here as unresolved-but-benign.
- Occasionally an isolated **eaten tap** (one-off, next tap works).

### 9.7 Evidence-capture failures and workarounds

- **Image viewer served stale/incorrect images** (parallel reads swapped; a 1280×720 file displayed as a portrait launcher). Workaround: trust bytes — `file`/IHDR dimensions, md5, file-size classes (table below), and a **pure-Python PNG decoder** (zlib + per-scanline unfilter) for mean-RGB ground truth.
- Screenshot byte-size classification (1280×720 landscape unless noted) became the primary screen-state oracle:

| State | Size |
|---|---|
| red screen (failure) | 5,338 B |
| title screen | ~1,670,190 B |
| loading | ~15 KB |
| tutorial battle | ~780–840 KB |
| map + banner ad | ~707–713 KB |
| map settled (no banner) | ~70–95 KB |
| Options page | ~174–184 KB |
| Options + alert (dim flattens texture) | ~69–100 B→KB |
| Android launcher (portrait 720×1280) | ~674 KB |

- Mean-RGB spot checks: title `(99,88,50)`, map `(170,146,120)` — confirmed the post-import relaunch landed on a healthy map, not red screen or launcher.

### 9.8 Minor

- `apksigner` prints JDK "restricted method / native access" warnings — cosmetic; verification results unaffected.
- MediaFire links go stale / Composio sandboxes reset between cycles → re-download + sha256-verify the stock APK each cycle.

## 10. Workarounds & developer shortcuts

### 10.1 Music-button dev cheat (skip onboarding on a fresh save)

On the cover screen, tap the **music icon** (2nd bottom-left, ≈`(135,670)` at 720p landscape) **13×** while `Global.pow["shawn"].state != "a"`: `begin_skip_count` (never reset) passes 12 → sets `Global.stages[0] = [0,4,3,0,…]`, `SaveStages`, `SetIntro_done()`, `SetTutorial_done(10)`, grants heroes `drew` + `shawn` → the force-battle path dies and the map (and Options) are reachable immediately. This is a stock debug shortcut; it is how both the tester and the user reach Settings on a fresh install.

### 10.2 Canonical navigation recipe (emulator, 720p)

```
force-stop → start → wait 16–17 s → tap (135,670) ×13 → tap (640,60) → wait 4–5 s → MAP
→ dismiss announcements: OK (640,473), OK (640,448), OK (640,483) → tap gear (1145,600) → Options
→ export (1126,164) · import (1126,228) · restore (1126,292)
```

### 10.3 Others

- Stuck input → `am force-stop` + restart (§9.6).
- Surgical partial `swfimp` dir + `diff -rq` proof (§6) — the r4 lesson made mechanical.
- qemu-user binfmt to run x86_64 build-tools on the aarch64 host.
- `run-as` `sol` byte patching (tried; insufficient alone — §9.5) and the `run-as` tar backup (Appendix A).
- Fresh-keystore → uninstall-first rule.
- Byte-size + mean-RGB screenshot classification when the image viewer lies (§9.7).

## 11. Test matrix & evidence

| # | What | How | Result |
|---|---|---|---|
| 1 | Stock APK integrity | sha256 of every fresh download | ✅ `2c77513f…` matches spec |
| 2 | Transform correctness | assert inventory (§5.7) + printed size deltas | ✅ `OK`, sizes as expected |
| 3 | Surgicality | `ffdec -export script` re-export → `diff -rq` vs stock | ✅ exactly 5 differ, 0 added/removed (r5 and r6) |
| 4 | Feature markers in SWF | string scan | ✅ `HFXSAVE1` ×2, Build/Export/Import/Restore/aneCls ×5, labels at `i==160/161` |
| 5 | Native patch | airgate output sha256 | ✅ `f5a929c0…` (proven bytes) |
| 6 | Packaging | `zipalign -c -P 16 4`, `apksigner verify` | ✅ v1/v2/v3 true; `.so` 16 KB-aligned; DN `CN=HFX Save Export Build…` |
| 7 | Metadata | `aapt dump badging` / `xmltree` | ✅ `versionCode 1091000`, `versionName 1.091`, debuggable `0xffffffff` |
| 8 | Boot (r5, r6) | redroid Android 15, screenshots t+15 s/t+60 s | ✅ full title (~1,670,190 B), stable, 6/6 ANE extensions, 0 AS3 errors, no `wm_finish_activity` |
| 9 | r6 UI render | Options screenshots before/after | ✅ compact right-column stack, zero collisions ([before](https://raw.githubusercontent.com/Jackie-SDX/SnapDragon/oc/session-156/research/hfx-build/evidence/r6-ui-before-r5.png) / [after](https://raw.githubusercontent.com/Jackie-SDX/SnapDragon/oc/session-156/research/hfx-build/evidence/r6-ui-after-compact.png)) |
| 10 | Export (r6) | tap at new position → screenshot | ✅ `Save code copied to clipboard.` + live `HFXSAVE1:` code in Android clipboard bubble ([evidence](https://raw.githubusercontent.com/Jackie-SDX/SnapDragon/oc/session-156/research/hfx-build/evidence/r6-export-alert-clipboard.png)) |
| 11 | Import (r6) | tap import with valid code → rapid screenshots | ✅ `Save imported! The game will restart now.` alert ([evidence](https://raw.githubusercontent.com/Jackie-SDX/SnapDragon/oc/session-156/research/hfx-build/evidence/r6-import-alert-restart.png)) → scheduled exit to launcher (portrait 720×1280 screenshot) |
| 12 | Import round-trip (r6) | relaunch after exit | ✅ healthy title (mean RGB `99,88,50`) → Act 1 map (713,126 B, mean `170,146,120`), progress intact, no force-battle |
| 13 | **User device tests (r5)** | export → clear data → import; clipboard text deleted → import; uninstall+reinstall → import | ✅ all restored to the exact stopping point — prompted the Q1 clipboard-mechanics answer ([feedback](https://github.com/Jackie-SDX/SnapDragon/issues/156#issuecomment-7795871439), [answer](https://github.com/Jackie-SDX/SnapDragon/issues/156#issuecomment-7798951492)) |
| 14 | UI regression (r6) | export **and** import exercised at repositioned buttons | ✅ both handlers fire at the new coordinates |
| 15 | Release hygiene | asset upload → download-back hash | ✅ sizes/hashes recorded in §8 and release notes |
| 16 | **armv7 build integrity** | stock SWF hash vs armv8 stock; zipalign/apksigner/metadata; inner SWF + libCore hashes | ✅ stock SWFs byte-identical (`e02c8ae7…`); hfx7.apk `6c417e81…` v1/v2/v3 true, minSdk 21/target 36, only `lib/armeabi-v7a/`; SWF `435313e7…` (= r6), libCore `2510a862…` |
| 17 | **armv7 end-to-end (redroid 32-bit profile)** | install → boot → cheat → map → Options → EXPORT alert → IMPORT → exit → relaunch | ✅ 6/6 ANE extensions on `Android-ARM`, 0 AS3 errors; import scheduled exit to launcher; relaunch went straight to the map with progress (imported `stages` present) |

## 12. What was NOT tested (honest scope)

- **Gameplay** — no battles/progression loops (standing directive: the user plays).
- ~~Physical second phone~~ — **NOW VERIFIED (2026-12-17)**: the user exported on their phone, sent the code to a friend via WhatsApp, the friend copied it and imported it on their own phone — the level loaded ([report](https://github.com/Jackie-SDX/SnapDragon/issues/156#issuecomment-7801722604)). Cross-phone transfer is no longer just structural.
- **RESTORE LAST on device** — the restore path shares the exact decode/apply code proven by import, and its snapshot source is exercised by the DEACTIVATE hook, but the user has not yet reported a device run of restore specifically.
- **On-device `.sol` absolute path** — inferred (`Local Store/#SharedObjects/`); not printed from a device.
- **Emulator quirks §9.6** — never reproduced on a physical device; treated as harness artifacts.
- **r7 / issue #217 line** — different pipeline; its claims are quoted from its own release notes, not re-verified here.
- **Forward-compat of future save keys** — see §14 caveat 4.

## 13. How the save works (mechanics reference)

### Export (Options → EXPORT SAVE)

```
Global.so.data ─┐
                ├─ merge (main wins) ─► Object ─► ByteArray.writeObject (AMF3)
'/'-SO data ────┘                                └─► compress()  [zlib + Adler-32]
                                                  └─► Base64Encode()
                                                  └─► "HFXSAVE1:" + …
                                                  └─► Clipboard (TEXT_FORMAT)
alert: "Save code copied to clipboard.\nPaste it somewhere safe."
```

Failure modes → `Export failed` (any exception → `""`).

### Import (Options → IMPORT SAVE)

```
Clipboard.getData(TEXT) ─► prefix == "HFXSAVE1:" ? ─ no ─► "noclip" alert
        │ yes
        ▼
Base64Decode(substr(9)) ─► uncompress()  [checksum] ─► readObject() ─ fail ─► "bad" → "Save code is corrupted."
        │ ok
        ▼
result is plain Object? ─ no ─► "bad"
        │ yes
        ▼
sanity: (act_reached present) OR (player_id present) OR (≥5 keys)
        │ fail ─► "baddata" → "Clipboard data is not a valid HFX save."
        │ pass
        ▼
SaveSnapshot()   ← current save pushed to heroFighterXSnap.history (cap 5, dedup)
        ▼
ApplySaveObject(): delete ALL current keys → copy imported keys → flush main SO → open+flush '/' SO
        ▼
alert "Save imported!\nThe game will restart now."  +  ScheduleExit()  [Timer 1400 ms → NativeApplication.exit()]
        ▼
user relaunches → frame1 reopens the SOs → imported progress live
```

### Restore (Options → RESTORE LAST)

`heroFighterXSnap.history` last entry → decode (same pipeline) → `ApplySaveObject` → alert + scheduled exit. `none` if no snapshot yet (snapshots are taken when the game goes to the background, and immediately before every import).

### Alert catalog

| Trigger | Message |
|---|---|
| export ok | `Save code copied to clipboard.\nPaste it somewhere safe.` |
| export error | `Export failed` |
| import ok | `Save imported!\nThe game will restart now.` |
| import, no code | `No HFXSAVE1 save code found in the clipboard.` |
| import, wrong data | `Clipboard data is not a valid HFX save.` |
| import, corrupt | `Save code is corrupted.` |
| restore ok | `Last snapshot restored!\nThe game will restart now.` |
| restore, none | `No snapshot yet. Snapshots are made when the game goes to the background.` |
| restore, corrupt | `Snapshot data is corrupted.` |

### Why import must restart the game

The game reads the SharedObjects once at boot (`frame1` → `Global.so`). Applying keys in place would desynchronize the live statics (`Global.stages`, `Global.gem`, …), so the feature flushes, alerts, and exits after 1.4 s; the next launch loads the imported state cleanly. (Same reason the original spec chose exit-to-reload.)

## 14. Cross-phone portability — moving your save to a different phone

**Yes — this is exactly what the save code is for.** The `HFXSAVE1:` string is *plain text containing only your save data*: there is no device id, no account binding, no phone-specific field anywhere in it (the SO keys — `act_reached, stages, cards_num, pow_c, gem, energy_date, training_date, player_id, invite_code, full_version`, names, language — are all portable values; the analysis found no `android_id`/IMEI-style state anywhere in the save system). Your own uninstall→reinstall→import test is the strongest same-device proof of the same property.

### Recipe: old phone → new phone

1. **Old phone** (any feature build, r5/r6): Options → **EXPORT SAVE** → the code lands on the clipboard → **paste the text somewhere that crosses devices**: a note-to-self in Telegram/WhatsApp/Discord, email, cloud notes, etc.
   - The clipboard itself does **not** sync between phones — you transfer the *text*, not the clipboard.
2. **New phone**: install **the same build** (e.g. `hfx6.apk` from [r6](https://github.com/Jackie-SDX/SnapDragon/releases/tag/route-a-test-build-2026-12-17-r6); both phones must run a *feature* build — a stock HF Empire APK has no import).
   - If the new phone has a different rX build installed, note the fresh-keystore rule: builds are signed with different keys, so **uninstall first** — harmless, because you import right afterwards.
3. On the new phone, **copy the received text** (long-press → Select all → Copy) so the `HFXSAVE1:…` string is the clipboard's primary clip.
4. In-game on the new phone, open **Options → IMPORT SAVE** → `Save imported! The game will restart now.` → let it exit → relaunch → your progress is there.
   - Fresh install stuck in the onboarding duel? Use the music-button cheat (§10.1) to reach Options without playing the tutorial.

### Scenario matrix

| Scenario | Works? | Note |
|---|---|---|
| Same phone: export → clear data → import | ✅ | user-verified on r5 |
| Same phone: export → uninstall → reinstall → import | ✅ | user-verified on r5 (uninstall wipes data, **not** the system clipboard) |
| Delete the pasted text, then import | ✅ | deleting text ≠ copying; the clip still holds the last *copied* string (Q1 answer) |
| **Old phone → new phone (same build)** | ✅ (structurally; §12) | transfer the text, copy it on the new phone, import |
| r5 code → r6 install (same line) | ✅ | identical format and key set across this line's builds |
| Import after a *different* rX build replaced yours | ✅ | export **before** uninstalling the old build; the code survives the reinstall |
| Snapshot history (RESTORE LAST) across phones | ❌ by design | `heroFighterXSnap` is device-local and dies with uninstall — it's an in-place undo net, not part of the portable code |
| Codes hand-edited | ❌ | `ham` integrity field travels verbatim; structure checks will reject mangled codes — never edit, only copy whole |
| Older code into a *future* build that added new save keys | ⚠️ caveat | import replaces the whole key set; keys the old code never had would be left unset (the game re-initializes them, but progress in *new* systems wouldn't be in an old code) — keep codes from the build line you actually play |

### Device compatibility — why one phone refused to install (and the fix)

Two facts govern installability:

| | `hfx6.apk` (arm64) | `hfx6-armv7.apk` (armv7) |
|---|---|---|
| CPU required | **64-bit ARM** (arm64-v8a) | **32-bit ARM** (armeabi-v7a) — also runs on 64-bit phones |
| Android required | 5.0+ (minSdk 21) | 5.0+ (minSdk 21) |
| Stock base | HF Empire `…armv8.apk` (`2c77513f…`) | HF Empire `…armv7.apk` (`45d1b125…`) |

The stock APK itself ships in these two official variants ([HF Empire thread tid 380](https://hf-empire.com/forum/showthread.php?tid=380): *"64-bit (armv8) – Recommended for most users (Android 7.0+, 2017+)"* / *"32-bit (armv7) – Use only if the above doesn't install or crashes"*). Our first builds only patched the armv8 variant, so a phone with a **32-bit-only CPU** (common on older/budget devices) failed with `INSTALL_FAILED_NO_MATCHING_ABIS` / "App not installed" — that's almost certainly what happened on the friend's other phone. The armv7 build solves it: same game, same `HFXSAVE1:` feature (byte-identical inner SWF), 32-bit runtime.

Two install caveats still to check on any refusing phone:
1. **A stock HFX install already present** → signature mismatch → "App not installed". Fix: uninstall stock first (export/progress note: stock progress can't cross over — import a save code instead).
2. On the armv7 build Android shows a one-time **"DeprecatedAbiDialog"** ("app was built for an older version…") — that's the OS nagging about 32-bit apps; dismiss with Back/OK. It is not an error.

Since every build in this line is signed with a fresh key, **switching versions = uninstall first, then install** — export your save code before switching, import after.

### Field FAQ (plain English)

**Q — What happens if I hand-edit a save code and import it?**
Most edits get caught and nothing happens: the code is Base64(zlib(data)), so flipping a random character usually either breaks Base64, trips zlib's checksum, or leaves a plain object that fails the `player_id`/`act_reached` sanity gate → you get *"Save code is corrupted."* or *"Clipboard data is not a valid HFX save."* and **your current save is untouched** (the snapshot + gates run before anything is applied). To actually load an edited save you'd have to re-encode a valid zlib/Base64 payload with consistent fields — possible in principle, but then the game's own `ham` integrity field (derived from `gem`) travels mismatched, and what the game does with that is untested (worst case: weird gem/energy behaviour, not a crash — the data is inert text, it cannot harm the phone). Net: casual edits = safe rejection; deliberate forgeries = loaded, but the game may notice. Don't edit codes; treat them like a save file you copy whole.

**Q — Does it read the normal clip stored in my Gboard clipboard?**
Yes — same clipboard. The game asks Android for "the current clipboard text", which is exactly the primary clip Gboard shows and the one its clipboard-history entries become when you tap them. Gboard's *history* is Gboard's own private diary of past copies; the game doesn't read Gboard directly — it reads the OS clipboard. So: copy the code (from history or anywhere) → it's the current clip → import works. Deleting text you pasted elsewhere doesn't change the current clip; copying other text over it does.

**Q — Where does RESTORE LAST restore from?**
Not the clipboard — from a private snapshot file inside the game's own storage (`heroFighterXSnap` SharedObject). The game automatically snapshots itself every time it goes to the background and right before every import; RESTORE LAST applies the newest of up to 5 stored snapshots. It's device-local: uninstalling or clearing data wipes it (export before wiping). Codes you receive from friends never touch it.

**Q — (Ethics, no action needed) People could share an "all stages cleared" code and skip the whole game — thoughts?**
Nothing to worry about, and nothing we should bolt on. Save sharing is as old as gaming (Game Genie, save files, save editors) and this is a single-player, offline experience: a shared code only affects the person who imports it — it can't touch anyone else's game, there's no leaderboard or competitive surface being polluted, and the code is inert text (sanity-gated, snapshot-before-apply) so it carries no risk to devices. Some players want the journey; some want to try the endgame or recover from a broken save — a shared code serves the second group without harming the first. Adding checks or friction to prevent it would only punish legitimate backup/transfer use (the very thing the feature exists for) and would be trivially bypassable anyway (the format is documented right here). If HFX ever gains online rankings, THAT would be the moment to care about save authenticity — until then, sharing clear-codes is just friends trading save files.

### Alternative: file-level backup (ADB)

The debuggable build also allows copying the raw `.sol` files between devices with adb (Appendix A). The clipboard code is the primary, PC-free path; the tar method is the power-user fallback.

## 15. Security & privacy notes

- **The code is plaintext in the clipboard** — anything with clipboard access on the device (keyboard/clipboard managers, apps you paste into) can read it. It contains game progress only (no credentials), but treat it like a save file you'd rather not share.
- **`android:debuggable=0xffffffff`** — anyone with adb access to the device can `run-as` read/modify the save. Kept because the safety net (Appendix A) and emulator forensics need it; a "daily" build could drop `-d` — in-game export/import does not depend on it (original spec's own note).
- **Integrity, not authenticity** — zlib's checksum catches corruption; the sanity gates catch foreign data. There is no cryptographic signature inside a save: a *crafted* code could contain arbitrary values (it's your own device and your own code, so this is accepted; `ham` travels verbatim so the game's own consistency checks still see what they expect).
- **License-gate bypass** (`libCore` airgate) is unrelated to the save feature but present in all rebuilt APKs (r3→r7 line).
- Keystore passphrases and tokens are never printed or committed; a new key DN is generated per cycle and documented in release notes.

## 16. Evidence index

**Issue #156 comments**

- Original spec + analysis: [#7760778055](https://github.com/Jackie-SDX/SnapDragon/issues/156#issuecomment-7760778055)
- User red-screen report (r4): [#7788685894](https://github.com/Jackie-SDX/SnapDragon/issues/156#issuecomment-7788685894)
- r5 release evidence: [#7790332517](https://github.com/Jackie-SDX/SnapDragon/issues/156#issuecomment-7790332517)
- User on-device test feedback + the two questions: [#7795871439](https://github.com/Jackie-SDX/SnapDragon/issues/156#issuecomment-7795871439)
- r6 release + Q1/Q2 answers: [#7798951492](https://github.com/Jackie-SDX/SnapDragon/issues/156#issuecomment-7798951492)
- **armv7 (32-bit) build + Q1–Q4 plain-English answers (both APK links)**: [#7803219842](https://github.com/Jackie-SDX/SnapDragon/issues/156#issuecomment-7803219842)

**Releases:** [r1](https://github.com/Jackie-SDX/SnapDragon/releases/tag/route-a-test-build-2026-12-15) · [r2](https://github.com/Jackie-SDX/SnapDragon/releases/tag/route-a-test-build-2026-12-15-r2) · [r3](https://github.com/Jackie-SDX/SnapDragon/releases/tag/route-a-test-build-2026-12-16-r3) · [r4](https://github.com/Jackie-SDX/SnapDragon/releases/tag/route-a-test-build-2026-12-16-r4) · [r5](https://github.com/Jackie-SDX/SnapDragon/releases/tag/route-a-test-build-2026-12-17-r5) · [r6](https://github.com/Jackie-SDX/SnapDragon/releases/tag/route-a-test-build-2026-12-17-r6) · [r7 (parallel #217 line)](https://github.com/Jackie-SDX/SnapDragon/releases/tag/route-a-test-build-2026-12-17-r7)

**Repository files (branch `oc/session-156`)**

- `research/hfx-build/transform.py` — every source patch (§5)
- `research/hfx-build/airgate.py` — libCore license-gate patch
- `research/hfx-build/redscreen-diagnosis.md` — r4 root cause + r5 recipe
- `research/hfx-build/session-commands-log.txt` — full command/tool/link log (407 KB)
- `research/hfx-build/evidence/` — screenshots: `r5-title-screen.png`, `r5-tutorial.png`, `r6-ui-before-r5.png`, `r6-ui-after-compact.png`, `r6-export-alert-clipboard.png`, `r6-import-alert-restart.png`
- `research/hfx-build/HFX-SAVE-PROJECT.md` — this document

**Commits:** `db9397c` (pipeline artifacts) → `ae84774` (diagnosis + recipe) → `5cf8472` (r6 compact UI) → `8b3dd8a` (r6 evidence)

**Raw screenshot URLs** (branch `oc/session-156`):

```
https://raw.githubusercontent.com/Jackie-SDX/SnapDragon/oc/session-156/research/hfx-build/evidence/r5-title-screen.png
https://raw.githubusercontent.com/Jackie-SDX/SnapDragon/oc/session-156/research/hfx-build/evidence/r6-ui-before-r5.png
https://raw.githubusercontent.com/Jackie-SDX/SnapDragon/oc/session-156/research/hfx-build/evidence/r6-ui-after-compact.png
https://raw.githubusercontent.com/Jackie-SDX/SnapDragon/oc/session-156/research/hfx-build/evidence/r6-export-alert-clipboard.png
https://raw.githubusercontent.com/Jackie-SDX/SnapDragon/oc/session-156/research/hfx-build/evidence/r6-import-alert-restart.png
```

## Appendix A — ADB file-level backup (alternative path)

The debuggable build exposes raw save files (expected under `…/Local Store/#SharedObjects/` inside the app data):

```bash
# locate .sol files
adb shell "run-as air.com.martialstudio.herofighterx1 find . -name '*.sol'"

# EXPORT (on Windows use cmd.exe — PowerShell 5.1 mangles ">");
adb exec-out "run-as air.com.martialstudio.herofighterx1 tar -cf - -C com.martialstudio.herofighterx1 'Local Store'" > hfx-backup.tar

# IMPORT (same or another debuggable install)
adb shell am force-stop air.com.martialstudio.herofighterx1
adb push hfx-backup.tar /data/local/tmp/hfx.tar
adb shell "run-as air.com.martialstudio.herofighterx1 rm -rf 'com.martialstudio.herofighterx1/Local Store'"
adb shell "cat /data/local/tmp/hfx.tar | run-as air.com.martialstudio.herofighterx1 tar -xf - -C com.martialstudio.herofighterx1"
```

Works phone-to-phone as well (both installs must be debuggable builds); requires a PC + cable — the in-game `HFXSAVE1:` code is the PC-free primary path.

## Appendix B — Reproducible build recipe (condensed)

```bash
cp -r <stock-ffdec-export> swfsrc && cp -r swfsrc swfmod && python3 transform.py   # 5 files edited, asserts pass
mkdir -p swfimp/scripts/{HeroFighterX_fla,Data,_Android}                          # ONLY the 5 edited scripts
cp swfmod/scripts/HeroFighterX_fla/MainTimeline.as swfimp/scripts/HeroFighterX_fla/
cp swfmod/scripts/Data/{G,LimbInfoFile,BgInfoFile}.as swfimp/scripts/Data/
cp swfmod/scripts/_Android/IAP.as swfimp/scripts/_Android/
java -jar ffdec-cli.jar -air -onerror ignore -importScript <stock.swf> swf_w.swf swfimp
# proof gate: re-export swf_w.swf and diff vs swfsrc → exactly 5 differ, 0 added/removed
cp swf_w.swf tree/assets/HeroFighterX_FullVer.swf
python3 airgate.py stock.apk -o tree/lib/arm64-v8a/libCore.so                     # must hash f5a929c0…
java -jar apktool.jar b -d tree -o hfxu.apk
zipalign -f -P 16 4 hfxu.apk hfx.apk && zipalign -c -P 16 4 hfx.apk
java -jar apksigner.jar sign --ks hfx.jks --ks-pass file:hfx.jks.pass hfx.apk
java -jar apksigner.jar verify --verbose hfx.apk                                  # v1/v2/v3 = true
```

---

*End of report. Built on issue #156 / branch `oc/session-156`. r5 and r6 are user-verified on device; all other claims are backed by the evidence linked above.*
