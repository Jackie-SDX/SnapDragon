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
