# Phase 2 — HF PC v0.7+ object mechanics (reverse-engineered)

All line references point at the FFDec 26.6.0 export described in
[`../decompilation/README.md`](../decompilation/README.md). Companion tables:
[`object-taxonomy.md`](object-taxonomy.md),
[`character-object-matrix.csv`](character-object-matrix.csv),
[`damage-model.md`](damage-model.md),
[`evidence/evidence-ledger.csv`](../evidence/evidence-ledger.csv).

**Confidence legend used throughout:**

| Tag | Meaning |
| --- | --- |
| **[CODE]** | Directly readable in decompiled AS3; cited line. |
| **[DATA]** | Directly present in a v0.7+ HFW archive; cited archive/field. |
| **[INFER]** | Follows from CODE+DATA but the exact runtime effect is not observed in play. |
| **[OPEN]** | Not established from static analysis; needs in-game validation. |

---

## 1. Input layer

| Step | Location | What happens |
| --- | --- | --- |
| 1 | `Game/World.as:9724` `OnKeyDown` | `keyCode → Global.keysP[keycode]` (player slot) and `Global.keysB[keycode]` (bit index 0–7: `u,d,l,r,a,j,g,c`). Writes into `ManList.ks[clock+latency]` (max 8 chars, `World.as:9741`) and flips the opposing direction bit (`World.as:9746-9760`). |
| 2 | `Game/World.as:1087` `keyI2C` | Bit → letter: `["u","d","l","r","a","j","g","c"]` (mirrored variant swaps `l`/`r`). |
| 3 | `Game/World.as:9762` | Appends the letter; a 3-char chord containing `g` or `j`/`a` is **re-ordered** so the modifier letter ends up at index 0 (`World.as:9763-9795`). This is what makes `g`+direction readable as a rotated 3-letter sequence. |
| 4 | `Game/World.as:9166-9213` | Per-frame, `ManList.ks[clock]` is shifted into `ObjH.keyS_r` (right-facing) / `keyS_l` (left-facing, mirrored via `FlipKey`). |
| 5 | `Game/ObjH.as:5667/5671` | The fighter picks `keyS = keyS_r` or `keyS_l` by facing. |
| 6 | `Game/ObjH.as:5675-5689` | `keyS1 = keyS.substr(9,1)` (newest key), `keyS2 = keyS.substr(8,2)`, `keyS3 = keyS.substr(7,3)`. `keyS` is a fixed 10-char history seeded `"----------"` (`ObjH.as:264`). Stale keys age out because `InsertDummyKeyS` (`ObjH.as:8120`) shifts `-` into the tail. |

**[CODE]** `keyP` is the bit mask of currently-held keys (`ObjH.as:262`);
`pU/pD/pL/pR/pA/pJ/pG/pC` booleans are derived from it and drive the
directional branches inside every `A_*` pose function.

Default bindings (`Data/Global.as:743`):

```
[[104,98,100,102,101,96,107,109],   // numpad 8,4,6,2,5,1,7,9  (player 1)
 [87,88,65,68,83,32,70,82],         // W X A D S Space F R      (player 2)
 [73,188,74,76,75,190,186,80]]      // I , J L K . ; P          (player 3)
```

→ index order is `u,d,l,r,a,j,g,c`. Player 2's guard key is **R**, attack is
**Space**, jump is **S** (not `J`).

---

## 2. Per-frame check order

`ObjH.Run` (`Game/ObjH.as:5929`) dispatches to the current pose's `A_*`
function. The standing and walking poses run the same nested cascade:

```
ObjH.as:2168-2176 (A_stand)      ObjH.as:2225-2233 (A_walk)
  if (!CheckRun())                  if (!CheckRun())
    if (!CheckJump())                 if (!CheckJump())
      if (!CheckAttack())               if (!CheckAttack())
        if (!CheckReleaseGuard()          if (!CheckReleaseGuard()
             && !CheckGuard())                && !CheckGuard())
          if (!CheckRotate())                 if (!CheckRotate())
```

Function entry points: `CheckAttack` 2285, `CheckReleaseGuard` 2593,
`CheckRotate` 2607, `CheckGuard` 2629, `CheckRun` 2656, `CheckJump` 2688.

**[CODE]** Order matters: **guard is tested before rotate**, and `CheckGuard`
returns `true` (consuming the cascade) whenever `_basic_guard` exists for the
current pose. That single fact explains why only one character can whirlwind —
see §7.

In the running pose the order is reshuffled (`ObjH.as:3017-3081`): guard/roll
first, then `CheckRotate` (3019), then attack (3074).

---

## 3. Picking an object up

### 3.1 Who may pick up

**[CODE]** `Game/ObjH.as:2337` (`CheckAttack`):

```as3
if (ite_t != null && ite_t != standOn && rid == null && cat == null
    && ite == null
    && (heavyAg != null || ite_t.ite_type == C._itemType_potion))
```

`heavyAg` is resolved in `ObjH.as:476-483`:

```as3
heavyAg = spt.actionGroup[C._hea];
if (heavyAg != null && heavyAg.action[C._basic][C._picked_item] == null)
    heavyAg = null;          // no hold pose defined → cannot hold
```

**[DATA]** Result over the 38 human sprites
(`character-object-matrix.csv`):

* `hea` ActionGroup present **and** `_basic[_picked_item]` defined → **24/38**.
* `kids` has no `_hea` group at all.
* `z_sickle01` has the group but `_picked_item` is empty → `heavyAg = null`,
  so it can pick up **potions only**.
* `pick_item_action` (the `_basic[_pick_item]` pose) exists for **37/38** —
  everything except `kids`.

**[INFER]** A fighter that fails the `heavyAg` test can still drink potions,
because the potion branch is an OR condition.

### 3.2 What gets targeted

**[CODE]** The object advertises itself. `Game/ObjI.as:899-913`, run every
frame while `ai ∈ {_ground,_drop}` and `!obstacle`:

```as3
useAb = true;
ab.ref = Global.atk_canBePicked;      // ObjI.as:906
ab.x1..z2 = body[0] bounds;
```

**[CODE]** When that box overlaps a fighter, `World.ImplementAttack` takes the
`effectCanBePicked` branch at `Game/World.as:6556` and stores the **nearest**
object into the fighter:

```as3
// World.as:6566-6586
if (victim.ix > attacker.ix) ite_td = victim.ix - attacker.ix;
else                          ite_td = attacker.ix - victim.ix;
if (victim.iz > attacker.iz) ite_td += (victim.ix - attacker.ix) * 0.7;
else                          ite_td += (attacker.ix - victim.ix) * 0.7;
if (ite_td < victim.ite_td) { victim.ite_td = ite_td; victim.ite_t = attacker; }
```

Guards on the branch: victim must be an `ObjH`, must not be standing on the
object, `victim.ite == null`, `attacker.hdr == null`, and a potion may not
target a fighter with `con < 0`.

> **Key structural finding [CODE]:** `ite_t` is filled by *box overlap*, not by
> pressing an attack key. No human sprite's `action[].attack[]` array
> references attack records 1/2/3 (`_catch`/`_ride`/`_pick`) — those three are
> pushed from proximity checks (`CheckCatch`, `CheckRide`) and from the pickup
> action itself. See §6 and §8.

### 3.3 The pickup action

**[CODE]** `CheckAttack` (`Game/ObjH.as:2337-2343`) only sets the **AI slot**,
leaving `agi`/`ati` at their current values (normally `_nor`/`_basic`,
re-seeded every frame at `ObjH.as:6622`):

```as3
if (ite_t != null && ite_t != standOn && rid == null && cat == null
    && ite == null && (heavyAg != null || ite_t.ite_type == C._itemType_potion))
{
    world.PlaySfx(Console.sfxRun_stop, ix, iy, iz, !quiet);
    this.nextAi = C._pick_item;     // ObjH.as:2340
    this.InsertDummyKeyS();
    return true;
}
```

**[DATA]** `_pick_item = 28` (`Game/C.as:188`). Slot 28 of the `_nor`
`_basic` row is **not** an authored pickup animation: across all 37 humans
that define it, `actionIndex[0][28]` resolves to the sprite's **`JUMP_START`**
action and `actionIndex[0][29]` to **`JUMP_LAND`**
(`Action.ActionOriginName` slot table: `Data/Action.as:6`;
restore path `Data/Spt.as:1002-1048`). The reach-down/stand-up read is
therefore produced by reusing the jump poses. `kids` has `-1` in both slots.

**[CODE]** `ObjH.A_pick_item` (`Game/ObjH.as:3836-3851`) is bound to
`funcs[_basic][_pick_item]` (`ObjH.as:8221`) and fires on the last frame of
that pose:

```as3
if (dur == f.duration && f.last && y >= landY
    && (heavyAg != null || ite_t.ite_type == C._itemType_potion))
{
    if (ag.action[_basic][_picked_item] == null) nextAgi = C._nor;   // 3840-3842
    nextAi = C._picked_item;                                        // 3844
    if (ite_t != null && !ite_t.deleted)
        aList.push(new AttackingInfo(Global.atk_pick, ite_t, ix,ix,ix, iz, iy)); // 3847
}
```

**[CODE]** The queued `atk_pick` resolves in
`World.ImplementAttack` → `effectPick` (`Game/World.as:6645`):

* **Potion** (`World.as:6651`): consumed immediately — `dura >= 1` required;
  `sfxGuard` selects the effect (`_potion_MP` refills MP to `mMp`,
  `_potion_HP` adds `dura * mHp / 500`, `_potion_puppet`/`_potion_puppet_hp`
  spawn puppets); object `dura` set to 0.
* **Everything else** — and here is the **only** place a fighter ever enters
  the `_hea` group (`Game/World.as:6692-6700`):

```as3
attackerH.SetA(C._hea, C._basic, C._picked_item);   // World.as:6692
if (attackerH.ite != null && attackerH.ite.hdr == attackerH)
    attackerH.ite.hdr = null;      // drop whatever was held, no throw
attackerH.ite = victimI;
victimI.hdr    = attackerH;
victimI.str    = attackerH.str;    // held object inherits the holder's STR
attackerH.brk  = attackerH.brk0;   // guard meter reset on pickup  (World.as:6700)
```

**[CODE]** `A_picked_item` (`ObjH.as:3852`) is an **empty body** — the hold
pose itself does nothing; all per-frame work happens in `ObjH.PosItem`.

**[CODE]** Entering `_hea` is therefore a *direct* `SetA` from hit resolution,
not a key-driven `nextAgi`. The `_hea` group's `actionIndex[3][29]` is
`_HEA_PICKED_ITEM` (or a shared stand/land action where the character has no
dedicated one), which is exactly what `heavyAg` at `ObjH.as:479` tests.

---

## 4. Holding an object

### 4.1 The anchor

**[CODE]** `ObjH.PosItem` (`Game/ObjH.as:7747`) runs every frame while
`ite != null`. It reads `f_ite = f.ite` (a `Pt` record on the current frame)
and:

| `f_ite` field | Effect | Line |
| --- | --- | --- |
| `o` | object rotation copied to `ite.o` | 7781, 7807 |
| `int1 > 0` | `iteAb = ite.ab` (the object's own attack box) becomes **active**; `ref` set to `ag.ite_atk1` if `int1==1`, else `ite_atk2`; box bounds copied from `f.body[0]` | 7782-7806 |
| `int1 == -1` | `aedList`/`aedListT` cleared, `useAb = false` — object **cannot** hit while held on this frame | 7809-7817 |
| `vy != 0` | **throw** (see §5) | 7819 |
| `vx`/`z` | positional offset relative to the holder, split by `pU`/`keyS1=="u"` | 7827+ |

**[CODE]** `ObjH.as:7793` / `7797`:

```as3
this.iteAb.ref = ite.ag.ite_atk1;   // int1 == 1
this.iteAb.ref = ite.ag.ite_atk2;   // int1 == 2
```

> **So the held object's hit box is chosen by the animation frame, not by the
> player.** `ite_atk1`/`ite_atk2` are two slots on the ActionGroup; a frame's
> `Pt.int1` picks which slot. **[CODE]**

### 4.2 Charge vs normal attack while holding

**[CODE]** `Game/ObjH.as:2344-2347`:

```as3
if (ite != null && ite.ite_type == C._itemType_heavy)
{ nextAti = C._attack; nextAi = C._forward_attack; InsertDummyKeyS(); }
```

Only `_itemType_heavy` (**`rock`, `iceLand`** — 2 of 78 groups) routes every
attack press into `_forward_attack`. The other 76 groups fall through to the
ordinary directional attack slots (`_attack1`, `_up_attack`, …), which is also
how potions and flags behave. **[DATA+CODE]**

### 4.3 Breaking the hold

Three independent exits:

1. **Guard break on the holder** — see §6.2.
2. **Guard-break attack landing on the holder** — `World.as:7806-7841`.
3. **Automatic** — `ObjI.A_held` (`ObjI.as:1406-1418`): if `hdr == null ||
   hdr.ite != this` the object flips to `_sky`; and while the holder is not in
   `_basic[_run]`, `useAb` is disabled (`ObjI.as:1414`), so a walking holder's
   object does not deal contact damage.

---

## 5. Throwing an object

**[CODE] There is no throw key.** The throw is *authored into the animation*.

`ObjH.PosItem` (`Game/ObjH.as:7819-7846`):

```as3
if (this.f_ite.vy != 0)
{
    ite.SetA(ite.agi, C._basic, C._throw);
    ite.aOwner = this;              // damage is credited to the thrower
    ite.aTeam  = team;
    ite.fall   = 200;
    ite.o      = this.f_ite.o;
    ite.vy     = this.f_ite.vy / ((ite.weight + 1) / 2);
    if (pU || keyS1 == "u") { ite.vz = -f_ite.vx * zDiaDiv; ... }   // aim up
    else                    { ite.vx = ±f_ite.vx; ... }             // aim forward
    ite.vx /= ite.weight;
    ite.vz /= ite.weight;
    ite.hdr = null;
    ite = null;
}
```

Consequences **[CODE]**:

* Release pose = `_throw` (`ObjI.A_throw`, `ObjI.as:1394-1404`: `o += ite_vo`
  clamped by `ite_lo` — the spin rate/clamp come from the ActionGroup).
* `fall = 200` puts the object in the airborne damage tier
  (`World.fallSuperAtk = 500`, `fallStrong = 300`, `World.as:431-433`).
* Vertical speed is **divided by `(weight+1)/2`** and horizontal by `weight`
  — heavier objects fly slower and drop sooner.
* `pU` / `keyS1 == "u"` at release aims **upward** (a throw, not a lob);
  otherwise the object goes forward on the holder's facing.

**[DATA]** Frames that actually carry `f.ite.vy != 0` in the PC payload are
only:

| Sprite / ActionGroup | Action | `ati/ai` | `vy` |
| --- | --- | --- | ---: |
| all humans | `ROTATE_END` | `0/24` | −60 |
| `cat` holders | `_CAT_FORWARD_ATTACK` | `2/4,5,6,16` | −50 |
| `cat` holders | `_CAT_JUMP_ATTACK` | `2/7…15` | −50 |

→ **the whirlwind exit (`rotate_end`) and the `cat` charge/jump attacks are the
only authored releases in v0.7+.** (Verified by scanning `Frame.ite.vy` over
all 43 sprites; reproduced by `scripts/build_analysis.py --only matrix`.)

**[INFER]** `Frame.ite.int1` values observed: `1` and `2` (enable `ite_atk1` /
`ite_atk2`), `-1` (disable), `0` (rotation only). `int1` is `Pt.int1` in
`Data/Frame.as`.

**[OPEN]** Whether a held object released by a *non-`cat`* pose can exist in
play (e.g. via a modded or story-scripted frame) — static data says no such
frame ships in v0.7+.

---

## 6. Guard, shields, and guard break

### 6.1 Shield values are per-pose

**[CODE]** `ObjH.CalcGuard` (`Game/ObjH.as:7871-7889`):

```as3
g0 = ag.shield0;   g1 = ag.shield1;
if (!f.UseDefBody && f.body.length > 0)
{ cgB = f.body[0]; if (cgB.g0 > g0) g0 = cgB.g0; if (cgB.g1 > g1) g1 = cgB.g1; }
```

`g0`/`g1` live on `Obj` (`Obj.as:188/190`) and are **directional**: the facing
toward the incoming hit selects which one is used.

**[DATA]** `drew` ActionGroups: `normal` shield0=0.0/shield1=0.0,
`gua` shield0=**0.8**/shield1=0.0, `cat`/`hea`/`rid` 0/0. So the guard pose
shields only from one side. **[OPEN]** the per-character shield table is in
`object-taxonomy.csv` columns `shield0`/`shield1`.

### 6.2 Guarded hits deal 10 %

**[CODE]** `World.ImplementAttack` computes `victimG`
(`Game/World.as:6309-6362`):

| Condition | `victimG` | Line |
| --- | --- | --- |
| `victim.brkin0 > 0` and (`a2 == null` or `a2.fall < 500`) — guard already broken | `0` | 6311 |
| `a1.fall >= fallStrong(300)` **and** `a1.brk > a2.brk` — hit-out-of-guard | `0` | 6311 |
| `a2 != null` (a second, guarding attack record is present) | `1` | 6323 |
| otherwise | `victim.g1` if facing matches the hit, else `victim.g0` | 6337-6362 |

Then in `SetVictimCounters` (`Game/World.as:7271`):

```
if (victimG == 0)   → full damage, World.as:7300-7438
else if (a2 == null || a2.fall < fallSuperAtk)
                   → hpDeducted = a1.hp * 0.1 * effStr, World.as:7521
```

**[CODE] A guarded hit therefore costs exactly 10 % of the unguarded damage.**
This is the one place where the historical community documentation
(`hf-mechanics-070-tid180.html`, "10% damage while guarding") reproduces the
v0.7+ code exactly — see [`historical-crosscheck.md`](historical-crosscheck.md).

### 6.3 Guard meter, and dropping the held object

**[CODE]** Hitting a **held object** also charges the *holder's* guard meter.
`SetVictimCounters`, `victim.type == Spt.ITEM` branch (`World.as:7232-7267`):

```as3
victim.fall = 0;                                   // World.as:7234
if (vhdr != null) {                                // World.as:7241
    vhdr.stun = victim.stun;                       // holder mirrors the stun
    vhdr.brk  += a1.brk;                           // World.as:7244 — HOLDER's guard meter
}
...
victim.hp -= a1.hp;                                // World.as:7251 — raw, no effStr
if (attacker.cau != null) attacker.hp -= 5;        // World.as:7252-7260
```

`vhdr = victim.hdr` is the fighter holding the object (`World.as:6257`).

**[CODE]** `AttackItemVictim` (`World.as:7806-7841`):

```as3
if (vhdr != null)
  if (!(vhdr.brk <= brkGuard(180) && vhdr.brkin0 == 0
        || attacker.brkin0 > 0 && a2 != null && a2.brk > a1.brk))
  {
      vhdr.ToActionGuard(C._breakguard);   // or _breakguard_sky if airborne
      vhdr.stunAgi = C._nor;
      vhdr.ite = null;                     // ← THE HELD OBJECT IS DROPPED
  }
```

> **Mechanic [CODE]:** beat on someone's carried object hard enough
> (`brk` accumulated past `World.brkGuard = 180`, `World.as:427`) and their
> guard breaks — they are forced into `_breakguard` **and the object falls out
> of their hands.** `ObjH.ite`/`hdr` are cleared, so the object re-enters the
> `_drop` path with `ab.ref = ite_atk1` already armed
> (`Game/ObjI.as:1015`).

Guard-meter constants (`Game/World.as:427-455`):

| Name | Value | Meaning |
| --- | ---: | --- |
| `brkGuard` | 180 | holder's guard breaks and drops the object |
| `brkStart` | 120 | `brkin` set on a normal knock-down (`World.as:7583`) |
| `brkStart2` | 180 | alternate start |
| `brkStart3` | 150 | set on `effectCanBePicked`-adjacent stun (`World.as:6612`) |
| `fallStrong` | 300 | hit beats a guard (`a1.fall >= fallStrong`) |
| `fallSuperAtk` | 500 | "super" tier — bypasses several `fSpec` immunities |
| `defVy` | −38 | clamp applied when launching into `_breakguard_sky` |

### 6.4 Guard pose selection

**[CODE]** `CheckGuard` (`ObjH.as:2629-2655`):

```as3
if ((keyP & C._kG) == C._kG) {
    if (agi != _nor || spt.actionGroup[C._gua] == null) {
        if (ag.action[_basic][_basic_guard] != null) { nextAti=_basic; nextAi=_basic_guard; ... return true; }
        return false;                                   // ← consumes the cascade
    }
    // agi == _nor: switch wholesale into the _gua ActionGroup
    if (guardAg.action[ati][ai] == null) return false;
    nextAgi = _gua; nextAi = ai; ... return true;
}
```

**[CODE]** Note the early `return false` when `agi != _nor` and no
`_basic_guard` exists — `CheckRotate` is only reached when `CheckGuard`
returns `false` **without** matching, i.e. either the guard key is not held or
the current pose has no guard slot. This is the hinge of §7.

---

## 7. Drew's whirlwind (the rotate system)

### 7.1 Entering the rotate

**[CODE]** `ObjH.CheckRotate` (`Game/ObjH.as:2607-2628`):

```as3
if (nextAi != -1 || agi == _nor || agi == _gua || agi == _rid
    || ag.action[C._attack][C._rotate] == null) return false;
if (ati == _basic && ai == _rotate_end) return false;
if (keyS1 == "g" && mp > 20)
{ mp -= 20; rotateC = rotateC0; InsertDummyKeyS();
  nextAti = C._attack; nextAi = C._rotate; return true; }
return false;
```

`rotateC0 = 1`, `rotateCmin = −1` (`ObjH.as:202/206`).

**[CODE]** The guard key is `g` (`C._kG = 64`, `Game/C.as:44`). So the trigger
is: **hold/press guard while in a non-`normal`, non-`guard`, non-`ride` pose,
in a pose that defines `action[_attack][_rotate]`, with more than 20 MP.**

### 7.2 Why only Drew

**[DATA]** `character-object-matrix.csv`, column `rotators`:
`["drew"]`. Only `drew` defines `_rotate` in the `cat` (agi 2) and `hea`
(agi 3) ActionGroups.

**[CODE]** And `CheckGuard` (§6.4) would normally swallow the guard key first:
for `agi != _nor` it needs `ag.action[_basic][_basic_guard] != null`.
`_basic_guard = 26` (`Game/C.as:184`).

**[DATA]** Across all 38 human sprites, `_basic_guard` is **empty (−1) in every
`cat` and `hea` group**. Therefore:

* `CheckGuard` hits its `return false` at `ObjH.as:2644` → the cascade
  continues → `CheckRotate` runs.
* In `normal` (`agi == _nor`) the guard key instead enters the `gua` group
  (`nextAgi = _gua`), which never defines `_rotate`.

**[CODE+DATA] Drew is the only character who can whirlwind because only he has
`_rotate` in a group that has no `_basic_guard` — everyone else either lacks
`_rotate` entirely, or would have been consumed by a guard slot.**
**[OPEN]** Confirm in play: guard held by a non-Drew fighter in `cat`/`hea`
must produce a guard pose (or a no-op), never a spin.

### 7.3 Staying in and leaving the rotate

**[CODE]** `ObjH.A_rotate` (`Game/ObjH.as:4218-4246`), evaluated at the end of
each rotation frame:

```as3
if (rotateC > 0 && (cat != null || ite != null))
{ mp -= 20; if (mp < 0) mp = 0; --rotateC;
  nextAti = _attack; nextAi = _rotate; }               // continue, 20 MP
else if (keyS1 == "g" && mp > 20 && rotateC > rotateCmin
         && (cat != null || ite != null))
{ mp -= 20; --rotateC; InsertDummyKeyS();
  nextAti = _attack; nextAi = _rotate; }               // re-press guard to extend
else
{ nextAti = _nor; nextAi = _rotate_end; }              // exit
```

**[CODE] The spin requires a `cat` (a caught victim) or an `ite` (a held
object) to keep going.** Without one, `A_rotate` immediately exits to
`rotate_end` on the first frame end. **[INFER]** This is why the community
describes the move as "grab + G" — a bare whirlwind with empty hands is
impossible.

**[CODE]** `ObjH.A_rotate_end` (`Game/ObjH.as:3755-3776`) resets
`rotateC = rotateC0`, and — if `wasHorse` — turns the rider
(`facing = 1 - facing`, `ObjH.as:3769`). The `ROTATE_END` frame is also the
**only authored throw frame outside the `cat` group** (§5, `vy = -60`).

### 7.4 The alternate trigger: `A_KeyTgr`

**[CODE]** `Data/A_KeyTgr.as` (66 lines) is a per-Action special-move trigger
consumed in `ObjH.Run` (`Game/ObjH.as:7106-7150`, `mp -= atgr.mp`).

Schema (`Data/A_KeyTgr.as`): `k` (base key), `kl` (left modifier),
`kr` (right modifier), `atf` (action index frame?), `rkt`, `mp`, `hp`,
`agi`, `ati`, `ai`.

**[DATA]** Drew's table (from `229 - Data.Global_drewSpt.zip`,
`Data.a_keyTgr` on `Action` records):

| Trigger | MP | → `agi/ati/ai` | Move |
| --- | ---: | --- | --- |
| `g` on `RUN_CATCH` (act 103) | 20 | `2/2/17` = `cat/_attack/_rotate` | whirlwind out of a run-catch |
| `g` on `RUN_CATCH_END` (act 104) | 20 | `2/2/17` | idem |
| `gra` / `gla` | 250 | `0/3/1` | **Mach Punch** (`exA` group) |
| `grj` / `glj` | 150 | `0/3/3` | **Shoulder Charge** |
| `rlra` / `lrla` | 125 | `0/3/6` | dash attack |
| `udlra` / `udrla` | 175 | `2/3/1` = `cat/_custom/…` | `ROTATE_DROP_START` |

**[DATA+CODE]** The MP numbers here (20 / 125 / 150 / 175 / 250) are the
authoritative special-move costs — **not** the numbers in the historical mod
documentation. See [`historical-crosscheck.md`](historical-crosscheck.md).

---

## 8. Catch and mount (the two proximity interactions)

Neither is an attack box on a fighter. Both are pairwise checks run from
`World` after attack resolution.

### 8.1 Catch

**[CODE]** `World.CheckCatch(param1, param2)` (`Game/World.as:8854-8868`),
pushing `Global.atk_catch` at `World.as:8862`. Full predicate
(`World.as:8856`):

```
victim:  (ai == _dizzy || ai == _breakguard) && ati == _hurt
     ||  (attacker.walkGrab && victim.isSoldier && <pose/facing guards>)
     ||  (victim.brkin > attacker.brkin && victim.ati == _basic && victim.ai <= _walk)
  AND   victim.invC == 0
attacker: ai ∈ {_walk, _run}  &&  ati == _basic  &&  agi <= _gua
  AND   (team differs || team == -1)
  AND   a direction key is held TOWARD the victim            // World.as:8858
            (pL && ix > v.ix) || (pR && ix < v.ix)
         || (pD && iz < v.iz) || (pU && iz < v.iz)
  AND   attacker.catchAg != null                             // World.as:8860
```

`catchAg` = `spt.actionGroup[_cat]` (`ObjH.as:477`). **[DATA]** 25/38 humans
have a `cat` group. `walkGrab` comes from the sprite
(`Obj.as:328/436`).

> **[CODE]** The grab is **not** an attack box and **not** the guard key — it
> is a proximity+direction test that only fires while the catcher is walking
> or running toward the victim.

### 8.2 Mount

**[CODE]** `World.CheckRide(param1, param2)` (`Game/World.as:8841-8852`),
pushing `Global.atk_ride` at `World.as:8847`. Full predicate
(`World.as:8843`):

```
victim   must be Spt.HORSE          (never another fighter)
attacker must be Spt.HUMAN, not a soldier, ati == _basic
clock > attacker.lastRide + 45      (≈0.75 s cooldown at 60 fps)
victim.rod == null && victim.horseOwner == null
attacker pose ∈ { _run, _sky_roll,
                  _jump_start.._dash_air_back while airborne,
                  _walk while |z| differs && keyS2 is "uu"/"dd" }
attacker.agi <= _gua || agi == _cat
attacker.rideAg != null             (ObjH.as:483)
```

**[DATA]** 30/38 humans have a `rid` group. **[INFER]** `lastRide` makes
double-mounting impossible within 45 ticks.

### 8.3 The `_basic_catch` pose (ai 27)

**[DATA]** `_basic_catch = 27` (`Game/C.as:186`) is **empty (−1) in the `_nor`
group for all 38 humans** and is defined **only inside the `rid` ActionGroup**
for 24 humans (absent for `kids` and most `z_*` soldiers). **[INFER]** It is a
*mounted* grab pose; the standing grab uses the `cat` group's own actions.

### 8.3b AI-slot collisions worth knowing

`Game/C.as` re-uses the same integer in different ATI rows — always cite the
pair `(ati, ai)`, never the AI constant alone:

| Value | `_basic` meaning | `_attack` meaning | lines |
| ---: | --- | --- | --- |
| 17 | `_dash_air` | `_rotate` | `C.as:164`, `C.as:302` |
| 24 | `_rotate_end` | `_rid_get_on` | `C.as:178`, `C.as:180` |
| 16 | — | `_run_attack` | `C.as:300` |
| 18 | — | `_back_attack` | `C.as:304` |

### 8.4 Dead code

**[CODE]** `Attack.effectCanBeStanded = 6` (`Data/Attack.as:18`) and
`Global.atk_canBeStanded` (`Data/Global.as:289`, resolved at `Global.as:5122`)
are **defined and hashed but never referenced from any `Game/` class**.
`Attack.effectHeal = 100` and `effectBeHired = 200` *are* handled
(`World.as:6740`, `World.as:6787` region). → `atk_canBeStanded` is dead on
PC v0.7+. **[CODE]**

---

## 9. Who-can-do-what (summary)

Full table: [`character-object-matrix.csv`](character-object-matrix.csv)
(38 rows × 23 columns).

| Capability | Test in code | Count |
| --- | --- | ---: |
| Pick up a heavy object / any object | `heavyAg != null` (`ObjH.as:478-481`) | **24 / 38** |
| Play the `_pick_item` pose | `action[_basic][_pick_item]` present | **37 / 38** (`kids` = 0) |
| Enter `_hea` hold pose | `_hea` group + `_picked_item` slot | **24 / 38** |
| Throw (authored release frame) | `cat`/`rotate_end` frames with `ite.vy != 0` | **24 / 38** (same set) |
| Whirlwind (`_rotate`) | `_rotate` in `cat`/`hea` and no `_basic_guard` | **1 / 38** (`drew`) |
| Catch (proximity) | `catchAg` present | **25 / 38** |
| Mount (proximity) | `rideAg` present | **30 / 38** |
| Mounted grab pose `_basic_catch` | `rid.action[_basic][_basic_catch]` | **24 / 38** |

The `hea_picked_item`, `throwers`, `rotators` and `catchers` columns are the
ground truth for gameplay claims; do not infer them from character names.

---

## 10. Open questions for in-game validation

1. **[OPEN]** Does `ite_t` selection actually prefer the nearest object in
   practice, or does frame ordering dominate? (`World.as:6584-6590` uses a
   monotone minimum, but `aList` order is attack-box order.)
2. **[OPEN]** Confirm the 10 % guard coefficient (`World.as:7521`) against
   live HP numbers — the `hsd` decay tiers (`/2 /4 /6 /8`, `World.as:7383-7401`)
   interact with it and are easy to mis-read as the guard coefficient.
3. **[OPEN]** Is `vhdr.brk` reset when the holder releases the object normally
   (`brk = brk0` happens on pickup, `World.as:6700`, but not on throw)?
4. **[OPEN]** Does a non-Drew fighter holding a rock (`_itemType_heavy`) get
   `cat`-group throw frames? §5 says only `cat` and `rotate_end` have
   `ite.vy != 0`, so a `hea`-group charge must resolve through
   `_forward_attack` — verify which frame carries `f.ite`.
5. **[OPEN]** Potion consumption while `dura >= 1` (`World.as:6652`) — confirm
   a 0-durability potion can never be drunk and whether it is then destroyed.
6. **[OPEN]** `cau` (the `effectAttackToCatch` link, `World.as:7874`): verify
   that an attacker carrying a `cau` loses 5 HP per object hit
   (`World.as:7241-7246` and `World.as:7252-7260`).
