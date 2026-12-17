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

## If r5 is still red
Then the killer is inside transform's 5 edited files (mass recompile exonerated).
Bisect order: (1) drop IAP+Limb+Bg edits (keep MainTimeline+G); (2) if still red,
stock MainTimeline + G-only (diagnostic); MainTimeline constructor-time ANE reflection
(`G.aneCls`) is the prime suspect.
