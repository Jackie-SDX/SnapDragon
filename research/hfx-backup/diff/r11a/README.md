# R11a evidence — native document import fix and updated diffs

## Source and owner result

The candidate came from the owner-provided [Box shared file](https://app.box.com/s/t7yn8lqev12s95axlxilf8cvyj0peloj):

- Original filename: `HeroFighterX_RouteA-r11-document-import.apk`
- Box file id: `2663356400698`
- Size: **58,114,769 bytes**
- Box SHA-1: `8d55b3f684f9af4cd620870bafd4694527a51a2b` — matched after download
- APK SHA-256: `3bcedaf8a9fd413083c1820dd62ae73b027eb244754277053ccfc82d84511a36`
- Signer certificate SHA-256: `daa7c54c0ab5d976da64a40a6ff36dd364bf1f9a8a089e4f4325336f3088d876`

The owner reports that this Codex build **imports saves from any folder**. This is recorded as owner-reported device evidence. The agent did not rerun an emulator or claim an independent Android UI test.

Composio MCP was attempted first but returned **401: API key required**. No unrelated token was reused. The exact APK was instead obtained through Box's public shared-file endpoint and checked against Box's published SHA-1. The public ChatGPT backend-api share JSON was also retrieved; its shared history reaches the final editor handoff but does not describe this newer native fix. `chat-assessment.json` records that boundary without bundling private save material.

## R11a versus our r11

The game SWF is **byte-identical**:

`3fc5289daa6f837ed333de0bdb56bfe6b42b08de40037d9310a19192f67d246f`

Only these common APK members changed:

- `classes.dex`
- `META-INF/MANIFEST.MF`
- `META-INF/HFXROUTE.SF`
- `META-INF/HFXROUTE.RSA` (new test signature)

There are no added or removed APK members. The r11→R11a swf-abc-diff result is complete with **0 class changes, 0 method changes, 0 string changes, and 0 SWF tag changes**. Its two heuristic findings concern the container inventory and new signing certificate.

This means the backup/export/import ActionScript, numbered exports, and `hpDeducted` damage fix did not change. Previous SWF gates still describe the same bytecode, but they are **not** evidence that the native DEX change was executed.

## Actual native fix

Targeted JADX comparison identifies the substantive change in `com.adobe.air.AIRFileUtils.OpenFile`:

- r11 performs a parent `FileIsDir` precheck before opening a selected document. Some valid `content://` selections fail there, producing the directory-dependent import behavior.
- R11a detects **read mode + `content://` + `/document/` path** and bypasses that precheck, opening the picker-granted URI directly with `ContentResolver.openFileDescriptor`.

This is a narrow native document-read fix, not a broad permission change and not another AS3 picker rewrite. The complete targeted source diff is `AIRFileUtils.OpenFile.r11-r11a.diff`. `r11a-provenance.json` records exact APK/DEX/SWF hashes and the member comparison.

Both whole-DEX JADX runs reported five decompiler errors, so clean whole-DEX decompilation is not claimed. The relevant class was available in both outputs. This static review does not certify the whole DEX or either APK as safe.

## R11a versus the HFE baseline

A second swf-abc-diff run compared the preserved HFE original with R11a. It is complete with no incomplete reasons and **0 ambiguous methods**:

- classes +3 / −0 / changed 2;
- methods +75 / −0 / changed 1 / unchanged 5,569;
- strings +235 / −0;
- one changed DoABC tag;
- APK members +2 / −2 / changed 4 (the three r11 changes plus `classes.dex`).

The 45 heuristic findings are the same expected backup/file API, class, hook, string, signing, and container indicators documented for r11. They are not a malware verdict or safety certification.

`r11a-damage-slot-verification.json` independently confirms that R11a retains `Game::World.hpDeducted: Number` with explicit `0.0` and no damage-contract problems. The game ABC is unchanged from r11.

## Files

- `r11-vs-r11a.json` / `.html` / `.txt` — native-candidate comparison.
- `r11a-vs-hfe-original.json` / `.html` / `.txt` — updated original-baseline comparison.
- `AIRFileUtils.OpenFile.r11-r11a.diff` — the actual targeted native source change.
- `r11a-provenance.json` — Box identity, hashes, changed members, signature and owner-result boundary.
- `r11a-damage-slot-verification.json` — the level-105+ fix proof for R11a.
- `chat-assessment.json` — shared-chat coverage and Composio limitation.
- `*-run.log` — exact differ progress and verdicts.
- `r11a-diff-evidence.zip` — all of the above in one archive.

Static analysis and owner-reported device results are kept separate throughout.
