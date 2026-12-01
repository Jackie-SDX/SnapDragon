# Phase 2 — object taxonomy (HF PC v0.7+)

Machine-generated tables live next to this file:

* [`object-taxonomy.csv`](object-taxonomy.csv) — 86 rows: 5 non-human sprite
  records + 81 ActionGroups (78 items + 3 horse poses).
* [`object-damage-values.csv`](object-damage-values.csv) — 152 rows: the
  `ite_atk1` / `ite_atk2` slot of 76 item ActionGroups resolved against the
  151-entry `Global.attack` table.
* [`character-object-matrix.csv`](character-object-matrix.csv) — 38 human
  sprites; who can hold, catch, mount, rotate and throw.

Regenerate with `python3 research/hf-objects/phase-2/scripts/build_analysis.py`.

## 1. Sprite-level taxonomy (`Data.Spt.type`)

Constants: `Data/Spt.as:225-233`.

| `Spt.type` | Constant | Count in PC payload | Instances |
| ---: | --- | ---: | --- |
| 1 | `HUMAN` | 38 | `drew`, `eason`, `eason0`, `giggs`, `gordon`, `heater`, `iczzy`, `jason`, `jenny`, `kids`, `legge`, `leo`, `livermore`, `lucas`, `lucas2`, `model0`, `raye`, `saws`, `shawn`, `sinan`, `taylor`, `titto`, `vivian`, `yaga`, `z_archer01`, `z_axeman`, `z_bandit01`, `z_cavalry01`, `z_dagger01`, `z_iceman`, `z_infantry01`, `z_sickle01`, `z_skull`, `z_sorcerer01`, `z_swordsman01`, `z_villager01`, `z_woman01`, `z_wrestler` |
| 2 | `OBJBG` | 0 | — (backgrounds ship as `*Bgi.zip` / `*Lmi.zip`, not `*Spt.zip`) |
| 101 | `EFFECT` | 1 | `global` |
| 201 | `ITEM` | 1 | `item` — the single sprite that owns **all 78** item ActionGroups |
| 401 | `HORSE` | 3 | `horse`, `horse_monster`, `horse_triceratops` (1 ActionGroup each) |

Total: **43 `Data.Spt` records** across 78 `*Spt.zip` archives
(`analysis/asset-index.csv`, role `hfw-data`).

There is no separate "prop" or "boulder" sprite class. Every pickup-able
battlefield object — rock, wood trunk, arrows, potions, flags, castles — is an
`ObjI` bound to the shared `item` sprite with a different ActionGroup index.

## 2. The item ActionGroup is the object kind

`item` sprite: 78 ActionGroups, 148 Actions, 805 Frames
(`Data.Global_itemSpt.zip`, historical name quoted in
`phase-1/documentation/itemspt-tutorial-tid447.html`).

```
ActionGroup (agi)            -- one object kind, e.g. "rock"
 ├── type                    -- C._itemType_* (see below)
 ├── ite_weight … ite_lo     -- physics / durability (copied into ObjI by
 │                             ObjI.setAGProperties, Game/ObjI.as:147-177)
 ├── ite_atk1 / ite_atk2     -- attack-table indices for the held/thrown hit box
 ├── ite_atkName1/2          -- human-readable name of the same two records
 ├── actionIndex[ati][ai]    -- pointer into sprite-wide spt.action[]
 └── action[] (HFW: null)    -- resolved at runtime via actionIndex
```

### `C._itemType_*` distribution over the 78 groups

Constants: `Game/C.as:68-86`.

| Constant | Value | Groups | Names |
| --- | ---: | ---: | --- |
| `_itemType_blast` | 250 | 49 | `arrow`, `arrowsuper`, `arrowU`, `archerArrow`, `dagger`, `stone`, `laser`, `shield`, `boom`, `sinanmp`, `fire_big_ball`, `thunder_big_ball`, `easonB`, `whipExpMaker`, … |
| `_itemType_effect` | 299 | 14 | `axeExpA/B/C`, `tittoExp`, `tittoLand`, `iceCol`, `greenExp`, `swordofhero`, `leggeground`, `vivian_explode`, … |
| `_itemType_flag` | 380 | 5 | `flag0`, `flaga`…`flagd` |
| `_itemType_potion` | 204 | 4 | `potion_blue`, `potion_red`, `potion_puppet`, `potion_puppet_hp` |
| `_itemType_heavy` | 202 | 2 | **`rock`**, **`iceLand`** |
| `_itemType_column` | 203 | 1 | **`wood`** |
| `_itemType_castle` | 400 | 1 | `castle` |
| `_itemType_mine` | 401 | 1 | `goldmine` |
| `_itemType_camp` | 402 | 1 | `camp` |

**Consequence (high confidence):** only **two** groups are `_itemType_heavy`.
`ObjH.CheckAttack` (`Game/ObjH.as:2344`) routes a held object to the
`_forward_attack` charge/throw action *only* when `ite_type ==
_itemType_heavy`; everything else falls through to the ordinary directional
attack slots. `wood` (`_itemType_column`) is *not* heavy, so holding a trunk
uses the same attack slots as holding a stone even though both weigh 3.0.

## 3. Physics / durability fields on an ActionGroup

All copied verbatim by `ObjI.setAGProperties()` (`Game/ObjI.as:147-177`),
which is the single bridge from data to runtime object state.

| Field | Copied to | Meaning in code |
| --- | --- | --- |
| `ite_weight` | `Obj.weight` | Divides knockback: `evx = a.vx / victim.weight`, `evy = a.vy / ((weight+1)/2)` (`Game/World.as:6276-6278`) |
| `ite_standable` | `Obj.standable` | Fighters may land on it (`World` stand-on pass) |
| `ite_reboundable` | `Obj.reboundable` | Attacks rebound (`Game/World.as:6426`) |
| `ite_landBreak` | `Obj.landBreak` | Landing on it breaks it |
| `ite_blastBreak` | `Obj.blastBreak` | Blast damage destroys it |
| `ite_hitable` | `Obj.hitable` | It can be hit at all |
| `ite_obstacle` | `Obj.obstacle` | Blocks movement; **never** gets the pickup box (`Game/ObjI.as:900`) |
| `ite_screen` | `Obj.blend` | `"screen"` vs `null` blend mode |
| `ite_dura`, `ite_duraD` | `ObjI.dura/dura0/duraD` | Hit points of the object; `dura -= a1.hp` in `AttackItemVictim` (`Game/World.as:7682`) |
| `ite_lifeTime` | `ObjI.lifeTime` | Auto-despawn timer |
| `ite_gr` | `Obj.ite_gr` | Gravity multiplier for the object |
| `ite_vo`, `ite_lo` | `Obj.ite_vo/ite_lo` | Spin rate / spin clamp used by `ObjI.A_throw` (`Game/ObjI.as:1394-1404`) |
| `ite_sfx1`, `ite_sfx2` | `sfxHurt/sfxGuard`, `sfxBreak` | Hurt / break sounds |
| `shield0`, `shield1` | — | Per-ActionGroup shield values (Taylor's shields) |
| `speedXRate`, `speedYRate` | — | Multiplies holder walk/run/jump speed |
| `mpBurn` | — | Per-frame MP drain while in this group (`Game/ObjH.as:6580`) |
| `keyTrigger`, `keyTriggerRef`, `keyTriggerRefIndex` | — | Item-specific key triggers (parallel to `Action.a_keyTgr`) |

## 4. The three interaction predicates

Which object a fighter can interact with is decided by three independent
predicates, not by one "can carry" flag:

1. **Can I pick it up?** — `heavyAg != null || ite_type == _itemType_potion`
   (`Game/ObjH.as:2337`). `heavyAg` is `spt.actionGroup[_hea]` *and* the
   `_hea` group must define `_basic[_picked_item]` (`Game/ObjH.as:478-481`).
   → **24 of 38** human sprites qualify (`character-object-matrix.csv`,
   `hea_picked_item = 1`). `kids` has no `_hea` group at all;
   `z_sickle01` has the group but no `_picked_item` slot, so `heavyAg` is
   nulled and it can only pick up potions.
2. **Is it targeted?** — the grounded object publishes
   `ab.ref = Global.atk_canBePicked` (`Game/ObjI.as:899-913`); when that box
   overlaps a fighter, `World.ImplementAttack` stores the nearest object in
   `fighter.ite_t` (`Game/World.as:6556-6591`).
3. **How much does it hurt?** — `ActionGroup.ite_atk1` / `ite_atk2`
   (`Data/ActionGroup.as`), applied by `ObjH.PosItem` (`Game/ObjH.as:7788-7805`)
   while held and by the spawn path (`Game/ObjH.as:7003`,
   `Game/ObjI.as:1015`) while created/thrown. Full resolution in
   [`damage-model.md`](damage-model.md).

## 5. Horses

Each horse sprite carries exactly **one** ActionGroup (the other nine slots in
`actionGroup` are null). Horses are `Spt.type = 401`; they are mounted via
`World.CheckRide` (`Game/World.as:8841`) and never pick up objects.

## 6. What the taxonomy does *not* cover

* Stage backgrounds (`*Bgi.zip`, `*Lmi.zip`) — geometry/rendering only.
* `Page` / `Web_misc` Flex classes — UI.
* HFX-only object kinds (12 extra ActionGroups) — see
  [`hfx-object-leftovers.md`](hfx-object-leftovers.md).
