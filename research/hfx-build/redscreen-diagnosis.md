# r4 red-screen diagnosis (2026-12-16/17 cycle)

## Facts
- r4 release (`route-a-test-build-2026-12-16-r4`, sha256 41e40104…) renders a **pure red
  screen** in the redroid:15 emulator (reproduced 3x, incl. fresh install): 6/6 AdobeAIR
  extensions load, pid persists, 0% CPU, no AS3 errors in logcat, `.sol` created, taps inert,
  audio never opens. Matches the user's on-device report.
- r3 release reaches the full title screen in the **same container minutes apart** —
  environment, libCore, manifest, and AIR runtime are exonerated.
- Inner SWF/libCore of r4 are byte-identical to a build that previously reached
  title+tutorial+battle in the *prior* container, so the difference is build content, not
  packaging.

## 3-way script diff (stock / r3 / r4, FFDec 26.6 exports)
- **r3 (boots) differs from stock in exactly ONE file**: `HeroFighterX_fla/MainTimeline.as`
  (+3 new `scripts/hfxbackup/*.as`). Route A patched surgically (ABC-level, no recompile).
- **r4 (red) differs from stock in 41 files**: transform's 5 edited files
  (MainTimeline, G, IAP, LimbInfoFile, BgInfoFile) **plus 36 files it never touched**
  (Global, World, Spt, Bg, HTTP, GamePlay, mx/* …) — because the r4 pipeline used
  `ffdec -importScript <in> <out> <FULL DIR>`, which **recompiles every script in the dir**.
  Sampled diffs of those 36 were benign normalizations (`Number(NaN)`, temp renumbering,
  `+=`, var hoisting), but recompilation of 36 untouched scripts is an unbounded risk surface
  (FFDec ABC-writer edge cases in unexamined code).
- `flash.desktop.Clipboard` **is implemented** in this runtime:
  `com.adobe.air.AndroidClipboardManager`, `flash.desktop:Clipboard`,
  `Clipboard.generalClipboard`, `ClipboardFormats` present in libCore.so — not the cause.

## Fix applied this cycle (build r5)
Surgical rebuild: stock SWF + `ffdec -importScript` with a **partial dir containing only the
5 transform-edited scripts** → all other 38 scripts keep their original Adobe-built ABC.

Verified so far:
- exported r5 SWF differs from stock in exactly the 5 target files; nothing missing/added;
- feature markers present: HFXSAVE1 ×2, BuildSaveCode/Export/Import/Restore/aneCls ×5,
  EXPORT SAVE/IMPORT SAVE/RESTORE LAST labels wired into OptionsRun (`i==160/161`);
- libCore = airgate(stock) sha256 f5a929c061962d1e… = proven bytes;
- transform.py output sizes match proven pipeline exactly
  (MainTimeline 1152189→1162209, G 44271→53684, IAP 12142→13801).

## r5 RESULT (2026-12-17 00:13): FIXED ✅
- Screenshot at t+15s and t+60s: **full title screen** ("HERO FIGHTER X … Tap to start",
  v1.09) — 1,670,190 B vs 5,338 B red-screen bytes; pid stable, 6/6 extensions, 0 errors.
- Navigation verified: title → first-run tutorial ("How to Control", "Status Bars" pages)
  renders and responds to taps. (Stopped before tutorial battle per no-gameplay scope;
  Options-menu buttons verified at source level: labels wired in OptionsRun `i==160/161`.)
- **Root cause confirmed**: r4's full-dir `ffdec -importScript` recompiled 36 untouched
  scripts; keeping original Adobe ABC for all non-edited scripts fixes the boot.
- r5 artifact: `hfx5.apk` sha256 8d3dbd7543bf2ac6c2ce25dcbf67d38612bf93b4b59ec6dcc0331d68552f8693,
  58133786 B, inner SWF sha256 5d32948e30fa5ad0372825d0b00f0096d63243405c865508eece92028f84a1c9,
  libCore sha256 f5a929c061962d1e… (airgate), v1/v2/v3 verify true, .so 4/16KB-aligned.

## Build recipe (r5, reproducible)
```
cp -r <stock-export> swfsrc && cp -r swfsrc swfmod && python3 transform.py   # 5 files edited
mkdir swfimp/{scripts/HeroFighterX_fla,scripts/Data,scripts/_Android}
cp swfmod/scripts/{HeroFighterX_fla/MainTimeline.as,Data/G.as,Data/LimbInfoFile.as,Data/BgInfoFile.as,_Android/IAP.as} into matching swfimp paths
java -jar ffdec-cli.jar -air -onerror ignore -importScript stockx/assets/HeroFighterX_FullVer.swf swf_w.swf swfimp
cp swf_w.swf tree/assets/HeroFighterX_FullVer.swf
python3 airgate.py stock.apk -o tree/lib/arm64-v8a/libCore.so
java -jar apktool.jar b -d tree -o hfx5u.apk
zipalign -f -P 16 4 hfx5u.apk hfx5.apk   # needs libc6:amd64 for x86_64 zipalign on aarch64
java -jar apksigner.jar sign --ks hfx.jks --ks-pass file:hfx.jks.pass hfx5.apk
```
