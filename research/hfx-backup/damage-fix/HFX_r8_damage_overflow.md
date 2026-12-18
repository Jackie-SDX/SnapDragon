# HFX r8: hits can heal at high levels
## Verified from the published r8 bytes
Release asset SHA-256:
b299d6c0dded590f7873d6ffd4deaaf5f5bb1b32556cd7cbd2873e62691765ca.
Game DoABC SHA-256:
80087e89dc59d3bc97f21b714bcb257d30a84873f208fffe85da04fd8c7bf152.

- Data::Global.CalcObjLevel, ABC method 215: in the scaled-level branches, strength is 1.177502^(level - 1) (e.g. offsets 01a6–01b5), assigned to the Number field str at 0238. The normalized VS/battle branch is separate.
- Game::World.ImplementAttack, method 445: the ordinary damage product is assigned to hpDeducted at 1c68 (other branches at other offsets); a non-horse victim's HP is updated by subtraction at 1eae–1eb6.
- Game::World.SetVictimCounters, method 451: the same scratch slot is used, e.g. damage product at 0545–0552 and a non-horse HP subtraction at 11b3–11b7.
- Game::World.hpDeducted is an int slot initialized to zero. Game::Obj.hp and Game::World.effStr are Number. A positive damage product above the signed 32-bit maximum can wrap negative when stored; subtracting the wrapped value increases HP. This is a combat calculation, not a save-editor field or save-format error.

Numerical example for an unmodified 100-base hit with equal effective strength and no damage modifiers: at level 104 the product is 2,037,278,049.388 and narrows to 2,037,278,049; at 105 it is 2,398,898,977.710 and narrows to -1,896,068,319. This is a calculation from the bytecode, not an observed in-game move or a universal threshold. The actual crossover varies with move, effective strength, target and mode.

ActionScript int reference: https://airsdk.dev/reference/actionscript/3.0/int.html

## Candidate fix
Change only the combat scratch slot hpDeducted from signed int to Number and initialize it with explicit Number zero. This preserves formulas, branches, indexed control flow, and save data. It prevents signed narrowing but does retain fractional damage that r8 truncated at each assignment. It does not change intentional healing pathways; do not replace signed values with absolute values or blanket-clamp all HP updates.

The patch utility checks the exact APK and DoABC checksums, verifies every one of the 5,165 method bodies is byte-identical, and reverses the structural change to recover the original ABC and SWF byte-for-byte. It passed arithmetic checks and produced this candidate SWF:
a1e39d80e5e2ad06cfb4bcb4bd35a314c495029a812e51fade1d75e6ce306465

From an existing checkout with the Route A tools:
```sh
python3 hfx_r8_damage_fix.py --route-a research/hfx-backup/route-a HeroFighterX_RouteA-test-r8.apk HeroFighterX_damage_candidate.swf
```
The script will not overwrite an existing output. It does not sign or rebuild an APK and does not change the published r8 or GitHub.

## Acceptance still outstanding
Before publishing, assemble a separately identified test APK through the existing project build process; keep the verified r8 as rollback. Check a low-level baseline, hits on both sides of the signed boundary with the same move and target, guarded hits, a lethal hit, intentional healing or lifesteal, and save export/import. Record HP before and after, not just the bar animation. No Android runtime or gameplay confirmation was performed here.

## Final r11 integration and owner confirmation (2026-12-18)

The candidate is now integrated and published in **r11**, built from the pristine HFE baseline (`2c77513f9f7a27595f4cf985a37363c038b025eacc89c7e2374df7ca8adf290a`) with `--damage-overflow-fix`. r11 APK SHA-256 is `c3457d390101b05269229f7416a03a1df10b54446692371a9b9d7b53f7d732b4`.

- `Game::World.hpDeducted`: signed `int` zero → `Number` explicit `0.0` (World instance 17, slot id 0, double index 275).
- All **5,099 pristine method code bodies** are byte-identical; the build's reverse structural patch recovers the original ABC byte-for-byte.
- Final `verify.py --damage-overflow-fix`: **PASS**, with no new body problems and no damage-contract problems.
- The general swf-abc-diff report is method-centric and does not show this trait type/default change. See `../diff/r11-damage-slot-verification.json` for the independently re-read baseline/r11 slot values and `../diff/README.md` for the complete comparison.

The owner subsequently reported that a **level-200 hit killed the enemy instead of healing it**, and that everything else works except the separately documented direct-import-from-other-folders bug. This is valuable owner-run gameplay confirmation, but not an independent HP trace and not proof of every move, level, guarded/lethal hit, or intentional-healing path. The detailed acceptance matrix above remains available for anyone who wants broader combat coverage.

Release: https://github.com/Jackie-SDX/SnapDragon/releases/tag/route-a-test-build-2026-12-18-r11
Ship bundle: https://github.com/Jackie-SDX/SnapDragon/releases/tag/hfx-backup-ship-2026-12-18

## R11a native-import update

R11a (`3bcedaf8a9fd413083c1820dd62ae73b027eb244754277053ccfc82d84511a36`) leaves the game SWF **byte-identical to r11**, including `hpDeducted: Number 0.0`. Its arbitrary-folder import fix is in native `com.adobe.air.AIRFileUtils.OpenFile`, not in combat or ActionScript code. The updated proof is `../diff/r11a/r11a-damage-slot-verification.json`; the native import diff and updated HFE comparison are in `../diff/r11a/`. The owner reports both arbitrary-folder import and the previous level-200 damage outcome. The agent did not rerun gameplay.

R11a ship bundle: https://github.com/Jackie-SDX/SnapDragon/releases/tag/hfx-backup-ship-r11a-2026-12-18
