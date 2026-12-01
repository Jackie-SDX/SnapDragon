# Phase 2 — class map of the HF PC v0.7+ client

Derived from `decompilation/exports/pc/scripts` with
`hfdata.scan_sources()` (1,128 `.as` files). Line/method/field counts are
measured on the FFDec 26.6.0 export described in
[`../decompilation/README.md`](../decompilation/README.md).

## 1. Package inventory

| Package | Classes | Lines | Role |
| --- | ---: | ---: | --- |
| `Game` | 58 | 26,992 | Runtime: entities, world, hit resolution |
| `Data` | 207 | 21,067 | Schemas + serialised tables (`Spt`, `Attack`, …) |
| `Page` | 55 | 40,971 | Flex screens (menus, lobby, battle setup) |
| `Web_misc` | 104 | 13,286 | Flex gadgets/panels |
| `Story` | 10 | 781 | Cutscene/drama scripting |
| `NetworkData` | 2 | 179 | Socket client, roster entry |
| root (`Console*`, `_Console*`) | 162 | ~13,000 | App shell + compile-time asset stubs |
| `mx.*`, `spark.*` | 489+ | — | Flex framework stubs — **not game logic** |
| `flashx`, `mochi` | 6 | — | Ad/analytics stubs — **not game logic** |

Only `Game`, `Data`, `Story`, `NetworkData` and `Page` carry object mechanics.
`mx`, `spark`, `flashx`, `mochi` and the `Console*_mp3_*` / `Console_banC*`
stubs are excluded from the rest of this document.

## 2. Entity hierarchy

```
Obj                                   (Game/Obj.as, 778 L, 20 m, 171 f)
├── ObjH   — fighter / horse owner    (Game/ObjH.as, 10,993 L, 171 m, 392 f)
├── ObjI   — scene object / item      (Game/ObjI.as,  2,472 L,  31 m,  79 f)
├── ObjE   — effect                   (Game/ObjE.as,    372 L,   6 m,  18 f)
└── ObjBg  — background element       (Game/ObjBg.as,    94 L,   5 m,   8 f)

World                                (Game/World.as, 10,355 L, 86 m, 644 f)
C        — constant namespace         (Game/C.as,      1,131 L,  1 m, 183 f)
Sfx      — sound helpers              (Game/Sfx.as,       47 L)
```

`Obj` carries **every** field object mechanics depend on: pose triple
`ag/agi/ati/ai/f/a/dur/fi` (`Obj.as:122-136`), combat accumulators
`stun/selfStun/fall/brk/brkin/brkin0/dizzy/g0/g1` (`Obj.as:170-190`),
collision registers `aList/iList/aedList/aedListT/aEnd` (`Obj.as:160-168`),
and per-sprite physics flags `standable/reboundable/repelable/landBreak/
blastBreak/hitable/obstacle` (`Obj.as:146-158`). Object state fields live on
`ObjI` (`hdr`, `ite`, `ite_type`, `dura`, `body`, `ab`, `useAb`, `funcs`).

## 3. Data schemas (`Data/`)

| Class | Lines | Extends | Purpose |
| --- | ---: | --- | --- |
| `Global` | 7,850 | — | Table registry (`attack[]`, `attackHash`, `sptHash`, `iteHash`, `defaultKeys`), key→action plumbing, RPC helpers |
| `Spt` | 5,984 | — | One sprite: `id/type/weight`, `action[]`, `actionGroup[]`, `frame[]`, `attack`, `lmiFiles`, speed/HP constants |
| `Bg` | 1,151 | — | Background/stage schema |
| `Attack` | 137 | — | One attack record + `effect` enum |
| `Frame` | 617 | — | One animation frame: `body[]`, `attack[]`, `ite`, `cre`, `piece`, `sfx`, `duration`, `last` |
| `Action` | 76 | — | One action: `frameIndex`, `nextAi/nextAti/nextAgi`, `land*`, `a_keyTgr[]`, `mpBurn` |
| `ActionGroup` | 80 | — | One pose set (AGI): `actionIndex[][]`, `shield*`, `speed*Rate`, `ite_*` physics/damage |
| `A_KeyTgr` | 66 | — | Special-move key trigger: `k/kl/kr/atf/rkt/mp/hp/agi/ati/ai` |
| `AttackingInfo` | 38 | — | One queued hit: `a1/a2/o/hx/hy/hz` |
| `Pt` / `PtWithName` | 59 / 18 | `Pt` | Held-item anchor (`x,y,z,o,ai,facing,vx,vy,vz,int1..3,ref`) |
| `Body` / `Box` | 42 / 67 | — | Collision body / attack-and-pickup box |
| `Limb`, `LimbInfoFile` | 258 / 511 | — | Paper-doll limb rendering |

> **Name collision:** `Data.Box` (hit box) and `mx.containers.Box` (Flex
> layout) are different classes. Cite the package.

## 4. Where the object mechanics live

Every Phase 2 claim traces to one of these entry points.

| Mechanic | Symbol | Location |
| --- | --- | --- |
| Constants (keys, AGI, ATI, AI, item types, ObjI states) | `C.*` | `Game/C.as:16-320` |
| Pose transition | `Obj.SetA` / `ObjH.IfLandSetATo` | `Game/Obj.as:559` / `Game/ObjH.as:3140` |
| Per-frame fighter update, check order | `ObjH.Run` | `Game/ObjH.as:5929+` |
| Attack / pickup / throw decision | `ObjH.CheckAttack` | `Game/ObjH.as:2285` |
| Guard key handling | `ObjH.CheckGuard`, `CheckReleaseGuard` | `Game/ObjH.as:2629`, `2593` |
| Whirlwind rotate entry | `ObjH.CheckRotate` | `Game/ObjH.as:2607` |
| Rotate tick + 20 MP cost | `ObjH.A_rotate` | `Game/ObjH.as:4218` |
| Rotate exit | `ObjH.A_rotate_end` | `Game/ObjH.as:3755` |
| Pickup action → `atk_pick` | `ObjH.A_pick_item` | `Game/ObjH.as:3836` |
| Holding pose | `ObjH.A_picked_item` | `Game/ObjH.as:3852` |
| Held-item anchor + throw release | `ObjH.PosItem` | `Game/ObjH.as:7747` |
| Special-move key triggers | `ObjH.Run` keyTgr block | `Game/ObjH.as:7108-7150` |
| Ground object state machine | `ObjI.AssignFunc` | `Game/ObjI.as:2405` |
| Grounded pickup box | `ObjI.Run` | `Game/ObjI.as:899-913` |
| Throw spin | `ObjI.A_throw` | `Game/ObjI.as:1394` |
| Attack-box ↔ body collision → `aList` | `World.CheckAttackBody*` | `Game/World.as:8283-8567` |
| Hit resolution dispatch | `World.ImplementAttack` | `Game/World.as:6229` |
| `effectCanBePicked` (sets `victim.ite_t`) | `World.ImplementAttack` | `Game/World.as:6556` |
| `effectPick` (grab / drink potion) | `World.ImplementAttack` | `Game/World.as:6645` |
| Item durability / blast | `World.AttackItemVictim` | `Game/World.as:7644` |
| Fighter damage / guard break | `World.AttackHumanVictim` | `Game/World.as:7867` |
| Horse damage | `World.AttackHorseVictim` | `Game/World.as:8195` |
| Proximity grab (dizzy / walkGrab) | `World.CheckCatch` | `Game/World.as:8854` |
| Mount | `World.CheckRide` | `Game/World.as:8841` |
| Combat constants (`brkGuard`, `brkStart*`, `fall*`, `defVy`) | `World.*` | `Game/World.as:425-455` |

## 5. Not part of the object model

* `Page/*`, `Web_misc/*` — Flex UI only; they read `Global.*` but never mutate
  object state.
* `Story/*` — cutscene triggers (`StoryObj`, `DramaObj`) can spawn objects via
  `<obj>` script tags; spawning itself still goes through `World.AddObjI`.
* `NetworkData/ManList` — roster/latency entry; holds the 10-slot key history
  strings (`keyS`) used by `World.OnKeyDown`.
