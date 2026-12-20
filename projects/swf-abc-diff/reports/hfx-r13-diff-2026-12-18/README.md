# Hero Fighter X R13 — diff-only evidence package

This archive contains **only comparison reports and verification evidence**. It does **not** contain the R13 APK, the original R13 ship ZIP, the HFE APK, the editor, a max save, or another full ship bundle.

## Final source

The owner supplied [HeroFighterX-Backup-r13.zip](https://app.box.com/s/kcngszxwncztzhs4q6zypc44lkjrr9y9).

- Box file id: `2663681331874`
- ZIP size: **58,188,280 bytes**
- Box SHA-1: `7d4787896a72e393276c254bd90c845d51d142c3` — matched after download
- ZIP SHA-256: `dc334f2d3fa1a5632915605581121f5fd4aacacfe1245fd6adf284b3ead9a1db`
- Inner APK: `HeroFighterX-r13-arm64.apk`, **58,123,019 bytes**
- APK SHA-256: `1064e4a2422328e679e39162be054bc50edd9cb71737353e2eaf070bbf2e36c4`
- Signer certificate SHA-256: `daa7c54c0ab5d976da64a40a6ff36dd364bf1f9a8a089e4f4325336f3088d876`

The outer R13 ZIP and inner APK passed CRC checks. The APK passed zipalign and Android **v1, v2, and v3** signature verification.

## R13 versus HFE original

`r13-vs-hfe-original/` contains JSON, HTML, text, and the execution log.

The analysis is **complete**, with no incomplete reasons and **0 ambiguous methods**:

- classes added / removed / changed: **3 / 0 / 2**;
- methods added / removed / changed / unchanged: **82 / 0 / 1 / 5,569**;
- strings added / removed: **268 / 0**;
- one changed DoABC tag;
- APK members added / removed / changed: **3 / 2 / 5**;
- manifest changes: version code `1091000 → 1091002`, three signing fields, and `hfx.restart.RestartActivity` added.

There are **53 heuristic findings** (5 critical, 26 high, 9 medium, 10 low, 3 informational). They concern the documented backup/file APIs, new classes, frame hook, import/restart logic, strings, signing, and container changes. They are not a malware verdict or safety certification.

## R13 versus R11a

`r13-vs-r11a/` contains JSON, HTML, text, and the execution log.

This analysis is also **complete**, with **0 ambiguous methods**:

- classes added / removed / changed: **0 / 0 / 2**;
- methods added / removed / changed / unchanged: **8 / 1 / 12 / 5,632**;
- strings added / removed: **56 / 23**;
- one changed DoABC tag;
- APK members added / removed / changed: **1 / 0 / 6**;
- version code `1091000 → 1091002` and `hfx.restart.RestartActivity` added;
- `classes2.dex` added for the native restart flow.

New/changed ActionScript includes import validation and rollback helpers, size/error handling, `requestRestart`, and format validation. This matches the supplied R13 release notes. There are **11 heuristic findings** (1 critical, 3 high, 3 medium, 2 low, 2 informational), again review indicators rather than proof of safety or malware.

## Level-105+ damage fix

`r13-damage-slot-verification.json` independently re-read the HFE and R13 ABCs and confirms:

- `Game::World.hpDeducted`: **`int` zero → `Number` `0.0`**;
- no damage-contract problems;
- all **5,099** original method code bodies remain byte-identical.

The general differ does not expose trait slot type/default-value changes, so this separate file is required. R13 retains the fix; no new combat behavior is inferred from the diff.

## Corrected example save

`r13-save-verification.json` records the static checks made with R13's bundled editor: `act_reached=7`, `intro_done=true`, `tutorial_done=10`, all 22 real heroes at level 50 with cap 255, and all 20 card counts at 500. This documents the corrected seven-act profile and avoids treating the reserved 40 stage rows as 40 playable acts. It is not a gameplay test.

## Tool and limits

Reports were generated with **swf-abc-diff 1.2.0**; its **117 tests passed**. `diff-tool-tests.log` is included. The tool itself is not bundled.

Static comparison only: no execution, sandboxing, behavioral monitoring, emulator, or gameplay was performed by the diff agent. `is_verified_safe=false` remains in the reports. The owner supplied R13 and its release notes; those device results are not independently re-claimed here.

`r13-provenance.json` records exact source and verification identities. `r13-signature.log` and `r13-member-diff.log` preserve the installer and member-comparison evidence.
