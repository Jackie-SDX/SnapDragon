# Phase 2 audit and errata

**Phase:** 3 · **Date:** 2026-12-02 · **Auditor:** OpenCode operator (issue #198)
**Target of audit:** `research/hf-objects/phase-2/**` at commit `744a639`
**Authority:** PC v0.7+ decompiled tree (FFDec 26.6.0) and PC v0.7+ HFW data archives.

## Purpose and rules

Phase 2 is preserved unchanged as the historical record of the static analysis.
This document does **not** rewrite it. Every item below states (a) what Phase 2
claimed, (b) what the PC v0.7+ source actually says, (c) the correction, and
(d) where in the Phase 2 corpus the claim now needs a pointer to this errata.

Confidence tags follow the project convention: `[CODE]` = read directly out of
the decompiled source, `[DATA]` = read directly out of a PC HFW archive,
`[RUNTIME]` = observed in a running copy of the official build,
`[INFER]` = derived, `[OPEN]` = not resolved.

Line numbers below are pinned to **FFDec 26.6.0** output, the same pin Phase 2
used (`phase-2/decompilation/README.md`).

---

## 1. Player controls — Phase 2 prose is wrong for P1 and P2

**Phase 2 claim** (`analysis/pc-object-mechanics.md` §1): the physical bindings
were summarised as "P1 8,4,6,2,5,1,7,9" and "P2 guard = R, attack = Space,
jump = S".

**Source.** `Data/Global.as:743` holds `Global.defaultKeys`:

| player | array | physical keys in order `u,d,l,r,a,j,g,c` |
|---|---|---|
| P1 | `[104,98,100,102,101,96,107,109]` | numpad **8, 2, 4, 6, 5, 0, +, −** |
| P2 | `[87,88,65,68,83,32,70,82]` | **W, X, A, D, S, Space, F, R** |
| P3 | `[73,188,74,76,75,190,186,80]` | **I, `,`, J, L, K, `.`, `;`, P** |

Index order `u,d,l,r,a,j,g,c` is established by `keysB[keycode] = index`
(`Data/Global.as:4876-4885`), not by intuition.

**Corrections.**

- P1 is **8,2,4,6,5,0,+,-** — Phase 2's "8,4,6,2,5,1,7,9" is wrong on every
  position except the first two digits' set.
- P2: **attack = S**, **jump = Space**, **guard = F**, **command = R**.
  Phase 2's "guard = R, attack = Space, jump = S" is wrong on all three.
  `g` and `c` are the last two entries of the array, so for P2 they are F and R.
- The logical keys `g` and `c` are **guard** and **command menu** respectively:
  `CheckGuard` tests `keyP & C._kG` (`Game/ObjH.as:2631`) and the command menu
  is opened on `keyS1 == "c"` (`Game/ObjH.as:7160`, `7174`).

**Corroborated at runtime.** `[RUNTIME]` The in-game **Key Setting** screen of
the official build rendered P1 as numpad `8 2 4 6 5 0 + −`, P2 as
`W X A D S Space F R`, P3 as `I , J L K . ; P`, exactly matching the array
above and refuting the Phase 2 prose. See `runtime-test-log.md` RT-1.

**Masks and history** — Phase 2 correct, restated for completeness:

- Masks `Game/C.as:16-46` — the `_key*` indices are `16-30` and the bit masks
  are `32-46`: `_kU=1` (32), `_kD=2` (34), `_kL=4` (36), `_kR=8` (38),
  `_kA=16` (40), `_kJ=32` (42), `_kG=64` (44), **`_kC=128` (46)**.
- `keyS1 = substr(9,1)` is the newest key, `keyS2 = substr(8,2)`,
  `keyS3 = substr(7,3)`; entries expire after 15 frames (`keyL[9] > clock-15`).
- OnKeyDown line map: `li = clock+latency` `World.as:9736`; `length>7` guard
  `9741`; opposing-direction bit flip `9745-9761`; append `9762`.
- Chord reorder `World.as:9763-9793` (the `length == 3` branch reorders at
  `9765-9781`, the `length == 2` branch at `9784-9791`): `g` is moved to the
  **front** and `j`/`a` are moved to the **end**. Phase 2's phrasing ("the
  modifier letter ends up at index 0") is only true for `g`.
- `keyI2C = [["u","d","l","r","a","j","g","c"],["u","d","r","l","a","j","g","c"]]`
  (`World.as:1087`); only row 0 is ever used (`World.as:9762`, `9821`, `9837`).
- `FlipKey` (`World.as:9140-9151`) swaps `l` and `r`; `SetKeyS`
  (`ObjH.as:5663-5692`) writes the raw string when `facing == 0` and the flipped
  string when `facing == 1`; `keyS1 = substr(9,1)` at `5675`, `keyS2 =
  substr(8,2)` at `5678` (gated by `keyL[8] > clock-15` at `5676`), `keyS3 =
  substr(7,3)` at `5689`, all under the 15-frame gate `keyL[9] > clock-15` at
  `5673`. Logical `r` = forward, `l` = backward;
  `facing 0` = screen-right, `facing 1` = screen-left (from the forward-attack
  test `pL && facing==1 || pR && facing==0`).

**Correction to Phase 2 §1:** replace the P1/P2 binding summary with the table
above and fix the `pA/pJ/pG/pC` identifiers — **those variables do not exist**.
Only `pU,pD,pL,pR` are declared (`Game/ObjH.as:278-284`).

---

## 2. Object damage versus durability — three different quantities

Phase 2's V8 wording conflated three independent quantities. They are distinct
in source and must never be compared in one test.

### 2a. `victim.hp` (world entity HP)

- `hpDeducted` is declared `int` (`World.as:955`) → **integer truncation**.
- `effStr` ladder `World.as:7300-7316` (clamp `7301-7312`, battle
  `7313-7316`); duplicated at `6804-6819` and `7504-7519`.
- ITEM branch of `SetVictimCounters`: `vhdr.brk += a1.brk` at `7244`,
  `victim.hp -= a1.hp` at **`7251` (raw, no `effStr`, no tier, no `hsd`)**,
  clamp `7264-7267`, `hsd += a1.hp` at `7408`,
  `if (victim.hp > 0)` at `7406`, `if (victim.type != HORSE)` at `7409`
  → `hp -= hpDeducted` at `7411`.
- Guarded HP damage: `hpDeducted = a1.hp * 0.1 * effStr` at `World.as:7521`.

### 2b. `ObjI.dura` (world object durability)

`AttackItemVictim` (`World.as:7644`) branches on `ite_type`:

| condition | line | effect |
|---|---|---|
| `ite_type != blast && ite_type >= castle` and `diff==3` | `7669` | `dura -= a1.hp` |
| same, `diff==2` | `7673` | `dura -= a1.hp/3` |
| same, else | `7677` | `dura -= a1.hp/6` |
| castle else-branch | `7682` | `dura -= a1.hp` |
| everything else (ordinary carryables) | `7693` | `dura -= a1.hp` |

**Phase 2 §6 claimed a guarded `0.1` branch exists here. It does not.** The
`0.1` guarded reduction applies to `hpDeducted` (HP), never to `dura`.

- `victimG` only selects the impact FX in this function (`7648-7655`).
- `dura = 1` floor at `7802`, and only when `bt_team < 0`.

### 2c. Attacker-side durability and `victimG`

- blast attacker: `ao.dura = 1/0` at `6435`/`6439` (1 if `victimG==0` and the
  victim is not a blast, else 0).
- `else if (a1.brk >= brkNotGuardable)` at **`6443` → `victimG = 0`**, but this
  sits **inside** the `attacker.type == ITEM && ite_type == blast` chain, so it
  fires **only for blast-item attackers**. Phase 2 stated it unconditionally.
- castle attacker: `ao.dura = 0` at `6449-6453` — this is the **attacker's**
  `dura`, not the victim's. Phase 2 cited `6462-6465` and called it the victim.
- object-vs-object: `(attacker as ObjI).dura -= a1.hp/2` at **`6456`**
  (attacker). Phase 2 cited `6468`.

### 2d. Guard break and the held object

- `vhdr.ite = null` at **`7840`, and only when `vhdr.brkin0 != 0`**
  (sub-branch entered at the `else` at **`World.as:7825`**; the paired
  `brkin0 == 0` branch is `7810-7823` and does **not** clear `ite`).
  Phase 2 presented this as unconditional.
- `brkin0` is the per-frame snapshot `brkin0 = brkin` executed in `Obj.Run()`
  (`Game/Obj.as:556`; declared `Obj.as:182`).
- `brkin = brkStart` sites: `World.as:7583` (guarded-death block `7579-7586`:
  `7581` hp=0, `7582` fall=fallUpLim, `7583` brkin, `7584` victimG=0,
  `7585` Killed), `7848`, `7929`, `8233`; `brkStart3` `6612`;
  `brkStart2` `7852`/`7933`/`8237`; **`brkin = 0` on pickup at
  `World.as:6701`** — Phase 2 missed this site entirely.
- `brk` recovery `ObjH.as:7508-7511` ✓ (Phase 2 correct).
- `brkin` decrement is **`ObjH.as:7503-7506`**, not `7502-7505`.
- Guard-entry lockout `ObjH.as:2178` ✓; release `2595` ✓.
- **`CheckGuard` early `return false` is at `ObjH.as:2642`**, not `2644`.
  Line `2644` is the `guardAg.action[ati][ai] == null` check.

**Rewritten V8.** A test must state which quantity it measures:

- *V8a (world HP):* an ITEM-branch hit on a **fighter** removes `a1.hp` raw
  (`World.as:7251`); the same hit on a **guarding** fighter removes
  `floor(a1.hp * 0.1 * effStr)` (`7521`, `int` at `955`).
- *V8b (object durability):* an impact on a **world object** reduces `dura` by
  `a1.hp` (`7693`) with **no** 0.1 factor; castle/mine/camp additionally get
  the `diff` scaling at `7669/7673/7677`.
- *V8c (holder guard):* `brk` and `brkin` are the holder's guard meter and
  post-break lockout; neither is HP and neither is `dura`.

---

## 3. Whirlwind MP accounting — one charge per press

**Phase 2 claim:** the entry cost "can be charged twice depending on the route"
and `a_keyTgr` was offered as independent corroboration.

**Source.**

- `CheckRotate` (`ObjH.as:2607-2627`): bail if `nextAi != -1`, `agi` is
  `_nor`/`_gua`/`_rid`, or `action[_attack][_rotate]` is null; also bail if
  `ati == _basic && ai == _rotate_end`. Then `keyS1 == "g" && mp > 20` →
  `mp -= 20` (`2619`), `rotateC = rotateC0`, `InsertDummyKeyS()`,
  `nextAti = _attack`, `nextAi = _rotate`. **It does not test `cat`/`ite`.**
- `A_rotate` (`ObjH.as:4218-4274`), at `dur == f.duration && f.last`:
  - branch A `4222-4232`: `rotateC > 0 && (cat != null || ite != null)` →
    `mp -= 20` (`4224`, **no MP test**, clamp ≥ 0), `--rotateC`;
  - branch B `4233-4240`: `keyS1 == "g" && mp > 20 && rotateC > rotateCmin
    && (cat != null || ite != null)` → `mp -= 20` (`4235`), `--rotateC`,
    `InsertDummyKeyS()`;
  - else `4241` → `_rotate_end`.
  Movement lives in the `else` at `4247-4273`. **There is no early return at
  function entry.**
- `rotateC0 = 1` (`ObjH.as:202`), `rotateCmin = -1` (`206`) → **three
  rotations, 60 MP total** (20 entry + 20 branch A + 20 branch B).
- `A_rotate_end` `ObjH.as:3755-3778`; **`facing = 1 - facing` is at `3774`**,
  not `3769`.

**Why there is no double charge.** The `a_keyTgr` block (`ObjH.as:7106-7151`)
lives inside `ObjH.Run()` (which begins at `5929`) and executes **before**
`funcs[ati][ai]()` — the dispatch is `ObjH.as:7226` and the actual invocation
`aFunc()` is `ObjH.as:7232`. On a single G press the order is:

1. `a_keyTgr` fires, sets `nextAi`, charges `atgr.mp` at **`7124`**
   (or `7141` in the `atf` facing-flip branch);
2. `CheckRotate` (reached later from `A_stand`/`A_walk`) sees
   `nextAi != -1` at **`2609`** and **returns false immediately**.

So the entry charge and the keyTgr charge cannot both land on one press.
During `_rotate` the `A_stand`/`A_walk` cascade is not running at all, so only
branch B can charge. **Phase 2's "possible double charge" is retracted.**

**Reachability (why Drew only).** `A_stand`/`A_walk` call order is
`CheckJump → CheckAttack → (CheckReleaseGuard || CheckGuard) → CheckRotate`
(`ObjH.as:2170-2176` and `2227-2233`). `CheckGuard` returns true whenever
`keyP & C._kG` (`ObjH.as:2631`) and an action exists. For `agi != _nor` (or
when the `_gua` group is null) it enters the branch at **`2633`** and requires
`ag.action[_basic][_basic_guard]` (`2635-2641`, **`return false` at `2642`**),
which is **absent for
every human in `_cat`/`_hea`** (Phase 2 §7.2, matrix column `guard_in_heavy`
= 0 for all 38). `CheckGuard` therefore returns false and control falls
through to `CheckRotate`. This is the load-bearing reason the whirlwind is
reachable at all.

The `a_keyTgr` gate at **`ObjH.as:7118`** (and **`7134`** in the `atf` branch)
(`atgr.agi != C._cat || cat != null`)
does **not** check `ite`.

**MP threshold:** `mp > 20` strictly — test at **`ObjH.as:2617`**, charge at
`2619`; and the `else if` at `ObjH.as:4233` — so exactly 20 MP is not
enough to start or continue.

---

## 4. Throw-frame coverage — Phase 2 §5 is false

**Phase 2 claim** (`pc-object-mechanics.md` §5): release frames occur "only in
ROTATE_END and cat forward/jump attacks".

**Re-scan.** Direct scan of all 43 PC Spt archives with
`hfdata.frames_with_throw` (`hfdata.py:370-377`, predicate `f.ite.vy != 0`),
24 human definitions have throw frames:

| agi | ati/ai | action name | vy | characters |
|---|---|---|---|---|
| 0 `_nor` | 0/24 | `ROTATE_END` | −60 | drew, gordon, jenny |
| 2 `_cat` | 0/24 | `ROTATE_END` | −60 | drew |
| 2 `_cat` | 2/0..3 | `_CAT_ATTACK1` | −50 | legge, raye, saws |
| 2 `_cat` | 2/4,5,6,16 | `_CAT_FORWARD_ATTACK` | −50 | 23 |
| 2 `_cat` | 2/7..15 | `_CAT_JUMP_ATTACK` | −50 | 20 |
| 2 `_cat` | 3/0 | `_CAT_ATTACK_LAND` | −50 | raye, saws |
| 3 `_hea` | 0/24 | `ROTATE_END` | −60 | drew |
| 3 `_hea` | 2/0..3 | `_HEA_ATTACK1` | −50 | 23 |
| 3 `_hea` | 2/4,5,6,16 | `_CAT_FORWARD_ATTACK` (21) / `_HEA_FORWARD_ATTACK` (3) | −50 | 24 |
| 3 `_hea` | 2/7..15 | `_CAT_JUMP_ATTACK` (20) / `_HEA_JUMP_ATTACK` (1) | −50 | 21 |
| 3 `_hea` | 3/0 | `_CAT_ATTACK_LAND` | −50 | 2 |
| 4 `_rid` | 2/8,9,10 | `_RID_CATCH_FORWARD_ATTACK` | −50 | eason, heater, iczzy, livermore |

**Corrections.**

- `_HEA_ATTACK1`, `_HEA_FORWARD_ATTACK`, `_HEA_JUMP_ATTACK` and the
  `_rid` group **do** carry `f.ite.vy != 0`. Phase 2 §5 omitted them.
- This **resolves Phase 2's own open question §10.4**: yes, heavy-group throw
  frames exist, for ~23 humans.
- `throw_action_names` in the matrix (`ROTATE_END;_CAT_FORWARD_ATTACK;_CAT_JUMP_ATTACK`)
  is produced by `throw_actions()` (`scripts/build_analysis.py:70-88`), which
  scans **all** `(agi,ati,ai)` and is consistent with this re-scan. The prose,
  not the CSV, was wrong.

**Release code.** `ObjH.PosItem` `7747` → gate `if (!ite.deleted && ite.hdr == this)`
`7749` → `f_ite = f.ite` `7751` → pose sync when `f_ite.vy == 0` `7754` →
`if (dur == 0)` `7780` → `if (this.f_ite.vy != 0)` **`7819`** → throw block
`7819-7867` → **`ite.hdr = null; ite = null;` at `7865-7866`**.
Phase 2 cited `7840` for this — that line is the *guard-break* drop (item 2d).

`f.ite.vy != 0` is an authored per-frame keyframe flag, so release happens on
the authored frame, **not** "on rotate_end".

---

## 5. Damage tiers and mode gates — Phase 2 §4a is materially wrong

**Source.** The whole coefficient block is `World.as:7317-7371`:

```
7317  if (!Global.storyMode) {
7319    if (victim.classlevel >= attacker.classlevel + 900) {          // ONE threshold
7321      if (Global.diff <= 1 && !teamHasHuman[victim.team]) {
7323        hp < 0.3*mHp -> 7325  0.44
7327        else if (hp < 0.8*mHp) -> 7329  0.6
7331        else -> 7333  0.8
7336      } else {
7338        hp < 0.3*mHp -> 7340  0.6
7342        if (hp < 0.8*mHp) -> 7344  0.8        // `if`, NOT `else if`
7346        else -> 7348  1.0
7352    } else if (Global.diff <= 1 && attacker.cls >= victim.cls + 900
7353               && !teamHasHuman[attacker.team]) -> 7354  1.3
7356    } else -> 7358  1.0
7361  } else if (Global.storyMode) {
7363    if (victim.team == 0 && hp < 0.3*mHp) -> 7365  0.8 - Global.diff*0.1
7367    else -> 7369  1.0
7371  }
```

**Corrections to Phase 2 §4a and to `historical-crosscheck.md`.**

1. The tiers are keyed on **HP percentage against `mHp`**, not on classlevel
   steps. Classlevel only gates *entry* to the block, once, at `7319`.
2. The **"+30" tier does not exist.** It appears only in the `brk_to_add`
   ladder (`World.as:7482-7496`), a different quantity.
3. There is no `fSpec_halfBrk` tier set — that expression does not exist in the
   coefficient block.
4. The `1.3` coefficient is gated by `Global.diff <= 1 && attacker.cls >=
   victim.cls + 900 && !teamHasHuman[attacker.team]` (`7352`), **not** by
   `sfxType == sfxTypeFireInfect`.
5. `Global.diff` branches are only reachable when `Global.diff <= 1`.
   `Global.diff` defaults to **3** (`Data/Global.as:179`), so at the default
   those branches are dead.
6. **`World.as:7340` (0.6) is dead code** — line `7342` is an `if`, not an
   `else if`, so it also covers `hp < 0.3*mHp`. The reachable non-`diff` set is
   **{0.8, 0.8, 1.0}**, i.e. 0.6 never applies.
7. `Global.storyMode` / `battleMode` / `vsMode` all default to `false`
   (`Data/Global.as:197`, `195`, `193`).
8. `teamHasHuman` is declared `World.as:659` and written at `4183` (false) and
   `4215` (true).
9. The same ladder is duplicated in the Sinan-circle branch at
   `World.as:6825` / `6856`.

**Effective behaviour at the default `Global.diff = 3`:** `{0.8, 0.8, 1.0}`
when `victim.classlevel >= attacker.classlevel + 900`, otherwise `1.0`.
The story-mode branch (`7361-7371`) is the only place `0.8 - diff*0.1` applies.

**Phase 2 items that are correct and stand:** §1 table line refs
`6263-6269`, `6276-6278`, `6279-6302`, `6309-6362`, `6257`, `6502`, `6505`,
`6535`, `6541`, `6546`; the `victimG == 0` block bounds `7300-7438`;
`else if (a2 == null || a2.fall < fallSuperAtk)` at `7440`;
guarded `hpDeducted = a1.hp * 0.1 * effStr` at `7521`;
`victimG = 0` immediately before `Killed()` at `7584`.

**Runtime corroboration.** `[RUNTIME-PASS]` (log **RT-12**, 2026-12-03) — VS
Easy match finished under the runner; banner after Continue observed verbatim
`Team 4 win! (VS Mode Easy)` (PNG sha256
`0e44ca092acbfc7640763f464178554638e4d04a7f2eec0c0e75a32c2a4ab528`). This
confirms the difficulty selector reaches `Global.diff` and the `World.as:4374`
banner path. **Mapping correction:** `GameSettingMenu.as` Easy button calls
`SetDiff(3)`, so Easy is `Global.diff == 3` (same as default), **not**
`diff <= 1`. The `Global.diff <= 1` coefficient branches therefore stay dead
on Easy; they open only on Hard (`1`) / Crazy (`0`). An earlier draft cited an
unlogged `"Team 4 win! (VS Mode Easy)"` observation before any digest existed
— **retracted** (see log RT-11); RT-12 is the first digest-backed capture and
does not restore that retracted claim without evidence.

---

## 6. Character counts — playable roster is 20, not 24/38

- `Global.charListOrder` (`Data/Global.as:69`) is **20** entries: lucas, drew,
  shawn, jenny, jason, gordon, taylor, legge, eason, vivian, yaga, leo, giggs,
  titto, sinan, iczzy, heater, raye, eason0, livermore. It is consumed by the
  character-select page at `Page/CharList.as:1022` and `1063`.
- The **38** human Spt definitions include **18 non-selectable** sprites:
  `kids`, `lucas2`, `model0`, `saws` and 14 `z_*`.
- All **20/20** selectable characters have `hea_group`, `hea_picked_item = 1`,
  `pick_item_action = 1`, `cat_group`, `rid_group`, `basic_catch_agi` and
  `throw_slots > 0` — so every playable character can pick up, hold, throw,
  catch and mount. Only **drew (1/20)** whirlwinds.
- `cat` group `_basic_guard` is empty for all 20 (this is what makes
  item 3 reachable).

**Correction:** Phase 2's "24/38" statements are *sprite-definition* counts and
must be labelled as such; they are not playable-roster counts. The playable
roster figure is **20**.

**Runtime corroboration.** `[RUNTIME]` The official build's character-select
page cycled exactly through `Random → Lucas → Drew → Shawn → …` in the order of
`charListOrder`, and the roster page showed no entries beyond the 20. See
`runtime-test-log.md` RT-2.

---

## 7. Empty-handed whirlwind — conclusion holds, stated mechanism was wrong

- `CheckRotate` entry (`ObjH.as:2609`) gates on **`agi != _nor/_gua/_rid`**
  and on `action[_attack][_rotate]` existing. It does **not** test `cat`/`ite`.
- The `a_keyTgr` entry gate (`ObjH.as:7113`) tests `atgr.agi != _cat ||
  cat != null`. It does not test `ite`.
- Only the `A_rotate` **continuation** tests `(cat != null || ite != null)`
  (`4222`, `4233`).

**Correction to Phase 2 §7.3.** Phase 2 attributed the empty-handed limit to
`A_rotate` exiting immediately. That is true only of the *continuation*. The
*entry* limit is the AGI test: a standing Drew in `_nor` cannot enter at all.

**Net behaviour.** If entry were somehow achieved with neither `cat` nor `ite`
(for example `agi == _hea` with `ite == null`, or `agi == _cat` with
`cat == null`), exactly **one** rotation would play (branch A needs no MP test
and does not require the key) and then the `else` at `4241` would end it —
a 20 MP single spin. No such entry route was established in source, so this
remains **[OPEN]** and is listed in `validation-matrix.csv` as VT-12.

A Drew standing empty-handed in `_nor` cannot whirlwind at all: conclusion
unchanged, reasoning corrected.

---

## 8. Object taxonomy — eligibility differs per type

`Game/C.as:68-86` item types and the PC damage table
(`analysis/object-damage-values.csv`, 152 rows / 76 items):

| type | value | members | note |
|---|---|---|---|
| `_itemType_heavy` | 202 | **`rock`, `iceLand` only** | carryable heavy |
| `_itemType_column` | 203 | **`wood`** | **not** heavy — Phase 2's "wood = heavy" is wrong |
| `_itemType_potion` | 204 | potion_blue, potion_puppet, potion_puppet_hp, potion_red | consumption path |
| `_weapon` | 220 | **no rows in `object-damage-values.csv`** — the type exists (`C.as:74`) but no weapon item appears in the PC damage table | |
| `_blast` | 250 | **47 items** (arrow, stone, wine, shield, bat, …) | 94 damage rows |
| `_effect` | 299 | 14 items | 28 rows |
| `_flag` | 380 | flag0, flaga, flagb, flagc, flagd | 10 rows |
| `_castle` | 400 | castle | 2 rows, `diff`-scaled |
| `_mine` | 401 | goldmine | 2 rows, `diff`-scaled |
| `_camp` | 402 | camp | 2 rows, `diff`-scaled |

Damage-table row counts by type: blast 94/47, effect 28/14, flag 10/5,
potion 8/4, heavy 4/2, column 2/1, castle 2/1, mine 2/1, camp 2/1.
(Taxonomy `group_name` counts differ by exactly the names absent from the
damage table: blast 49 − 2 = 47, where the two are `aura_blue` and
`aura_purple`.)

**Reachability in `AttackItemVictim`:** `!= blast` → `>= castle` gets the
`diff`-scaled path (`7669/7673/7677`); everything else (including `_flag` = 380,
which is `< 400`) takes the ordinary `dura -= a1.hp` at `7693`.

**Keep distinct:** carryable battlefield props (`heavy`, `column`, `potion`,
`weapon`), projectiles/effects (`blast`, `effect`), mission structures
(`flag`, `castle`, `mine`, `camp`), and mounts (`Spt.HORSE`).

---

## 9. Scripts and tests — classifications to correct

Verified against raw archives: matrix **38 × 23** ✓;
`object-damage-values.csv` **152 rows / 76 items** ✓;
`object-taxonomy.csv` **86 rows** (5 sprite + 81 item_group) ✓;
`asset-index.csv` **769 rows** ✓.

**Errors found.**

1. **Phase 2 §9 cites columns that do not exist** — `throwers`, `rotators`,
   `catchers`. Actual columns: `throw_slots` / `throw_action_names`,
   `rotate_cat` / `rotate_heA` / `rotate_nor`; there is **no catcher column at
   all** (the nearest is `cat_group`).
2. **"78 item ActionGroups" needs a definition.** 78 = the `item_group` rows
   on the **`item` sprite**. The CSV holds **81** `item_group` rows in total
   (+`horse`, `horse_monster`, `horse_triceratops`) and **79** distinct
   `group_name` values. Three different numbers (76 / 78 / 79 / 81) are all
   defensible depending on the denominator — every future citation must state
   which.
3. **Taxonomy-not-in-damage is three names, not two:** `aura_blue`,
   `aura_purple` **and `normal`**. Phase 2's report listed only the first two.

**Counts that are correct and stand:** `hea_group && hea_picked_item == 1` =
24/38 (`hea_group` present for 25, the extra being `z_sickle01`);
`pick_item_action == 1` = 37/38 (only `kids` = 0); hold = 24/38;
throw = 24/38; whirlwind = 1/38; `cat_group` = 25/38;
`rid_group` = 30/38; `_basic_catch` present = 24/38 (all `_rid`, 14 empty);
`guard_in_heavy` = 0 for all 38.

`throw_actions()` is `scripts/build_analysis.py:70-88`;
`frames_with_throw` is `scripts/hfdata.py:370-377`;
`rotate_action_name` uses `AGI_HEA` (`build_analysis.py:254`) — which is why
drew's value is `_CAT_ROTATE` even though the column name says "heA".

---

## 10. Verification pass — every citation re-checked against the restored tree

The Phase 2 decompilation (`decompilation/exports/pc`, 1,128 `.as` files) was
restored from the Phase 2 Release payload and every line number cited above was
read back out of the source. This section records what that pass confirmed and
what it forced *this* document to correct.

**Confirmed exactly (no change):** `Global.as:69/179/193/195/197/743/4876-4885`;
`C.as:68-86`; `Obj.as:182/556`; `CharList.as:1022/1063`; `World.as:659/955/
1087/4183/4215/6263-6269/6435/6439/6443/6449-6453/6456/6612/6701/6804-6819/
6825/6856/7244/7251/7264-7267/7300-7316/7317-7371/7406-7411/7482-7496/7504-7519/
7521/7579-7586/7644/7648-7655/7669/7673/7677/7682/7693/7802/7819/7840/7848/
7852/7929/7933/8233/8237/9140-9151/9736/9741/9745-9762/9821/9837`;
`ObjH.as:202/206/2170-2176/2178/2227-2233/2595/2607-2627/2619/2629-2654/2642/
3755-3778/3774/4218-4274/5929/7106-7151/7226/7503-7506/7508-7511/7747/7749/
7751/7754/7780/7819/7865-7866`; `hfdata.py:370-377`; `build_analysis.py:70-88/254`.

The tier block, the `AttackItemVictim` table, the `victimG` FX-only role, the
blast-only scope of `6443`, the `brkin0 != 0` gating of `7840`, the
`brkin = 0` pickup site `6701`, the `brkin0 == 0 ? brkStart : brkStart2`
triplet, and the `hp < mHp * 0.8` `if` (not `else if`) at `7342` were each
read in full and are stated above exactly as the source has them.

**Self-corrections made by this pass (this errata's first draft was wrong):**

| first draft said | actual | where |
|---|---|---|
| masks at `C.as:16-44` incl. `_kC=128` | `_kC` is `C.as:46`; masks span `32-46` | §1 |
| chord reorder `9763-9795` | block closes at `9793` | §1 |
| `SetKeyS` `5662-5695` | `5663-5692` | §1 |
| guard-break sub-branch "entered at 7836" | entered at the `else` `7825`; `7836` is `vy = defVy` | §2d |
| `a_keyTgr` block `7106-7150` | `7106-7151` | §3 |
| `atgr.mp` charged at `~7127` | `7124` (keyTgr) / `7141` (atf) | §3 |
| `funcs[ati][ai]()` at `7226` | dispatch `7226`, invocation `7232` | §3 |
| `nextAi != -1` test at `2608` | `2609` (2608 is the `{`) | §3 |
| `mp > 20` test at `2619` | test `2617`, charge `2619` | §3 |
| `_basic_guard` gate `2634-2641` | `2633-2642` (the `if` is `2633`) | §3 |
| blast "46 items" | **47** distinct `item_name` values (49 taxonomy − `aura_blue`/`aura_purple`) | §8 |

**Also noted, not previously stated:**

- `A_rotate_end` (`3755-3778`) sets `rotateC = rotateC0` at `3757` and then
  runs its whole body only inside `if(this.wasHorse)` at `3758`; the facing
  flip `3774` is additionally gated by `f.allowKeyTrigger && dur == f.duration`
  and `rod == null || rod.ati == _basic`.
- `CheckRotate` resets `rotateC = rotateC0` on entry (`2620`), so the entry
  charge always buys a fresh counter. With `rotateC0 = 1` and `rotateCmin = -1`
  that yields entry + branch A + branch B = **3 rotations / 60 MP**, exactly as
  stated in §3.
- `_itemType_weapon` (220) has **zero rows** in `object-damage-values.csv`.

---

## Summary of corrections

| # | Phase 2 statement | Verdict |
|---|---|---|
| 1 | P1/P2 key bindings | **wrong** — corrected from `Global.as:743` |
| 1 | `pA/pJ/pG/pC` identifiers | **wrong** — do not exist |
| 1 | chord reorder "modifier at index 0" | **wrong for `j`/`a`**, true for `g` |
| 2 | guarded `0.1` durability branch | **wrong** — no such branch in `AttackItemVictim` |
| 2 | `victimG=0` on `brk >= brkNotGuardable` | **wrong scope** — blast-item attackers only |
| 2 | `ao.dura=0` at 6462-6465 is the victim | **wrong** — attacker, at 6449-6453 |
| 2 | object-vs-object at 6468 | **wrong line** — 6456, attacker |
| 2 | guard-break `vhdr.ite=null` unconditional | **wrong** — only when `brkin0 != 0` |
| 2 | missed `brkin = 0` on pickup | **omission** — `World.as:6701` |
| 2 | `brkin` decrement 7502-7505 | **off by one** — 7503-7506 |
| 2 | `CheckGuard` return at 2644 | **wrong line** — 2642 |
| 3 | whirlwind may double-charge | **retracted** — ordering + `nextAi` guard |
| 3 | `A_rotate_end` facing flip at 3769 | **wrong line** — 3774 |
| 4 | throw frames only in rotate_end + cat fwd/jump | **false** — hea and rid groups too |
| 4 | release cited at `ObjH.as:7840` | **wrong line** — 7865-7866 |
| 5 | tiers keyed on classlevel steps | **wrong** — HP% of `mHp` |
| 5 | "+30" damage tier | **does not exist** |
| 5 | `fSpec_halfBrk` tiers | **does not exist** |
| 5 | 1.3 gated by `sfxTypeFireInfect` | **wrong gate** — `Global.diff<=1` + classlevel |
| 5 | 0.6 reachable in the non-diff branch | **dead code** — `World.as:7342` is `if` |
| 6 | "24/38" as playable count | **mislabelled** — playable roster is 20 |
| 7 | empty-hand limit is the `A_rotate` exit | **partial** — entry limit is the AGI test |
| 8 | `wood` is heavy | **wrong** — `wood` is `_itemType_column` (203) |
| 9 | columns `throwers`/`rotators`/`catchers` | **do not exist** |
| 9 | "78 item ActionGroups" | **undefined denominator** — 76/78/79/81 |
| 9 | two names missing from damage table | **three** — `normal` also absent |

Items **not** changed: the substance of §1 (the binding table, the mask values,
the chord-reorder behaviour, the `pU/pD/pL/pR` correction), the guard 10 %
result, `floor(base/10)`, `Base × Strength/500`, the `hsd` ramp,
`brkGuard = 180`, `brkStart = 120` frames, `brk_to_add` +40/+20, `str0/500`,
HFX diff figures, and the historical cross-check verdicts except where noted in
item 5. A handful of *line numbers inside this errata* were tightened by the
§10 verification pass; no Phase 2 verdict was reversed by it.

## Where Phase 2 needs a pointer to this errata

| Phase 2 file | Location | Errata item |
|---|---|---|
| `analysis/pc-object-mechanics.md` | §1 input table | 1 |
| `analysis/pc-object-mechanics.md` | §5 throw table | 4 |
| `analysis/pc-object-mechanics.md` | §7.3 `A_rotate_end` | 3, 7 |
| `analysis/pc-object-mechanics.md` | §9 column names | 9 |
| `analysis/pc-object-mechanics.md` | §10.4 | 4 (resolved) |
| `analysis/damage-model.md` | §4a tier table | 5 |
| `analysis/damage-model.md` | §6 durability lines | 2 |
| `analysis/damage-model.md` | §6.4 `ObjH.as:2644` | 2 |
| `analysis/historical-crosscheck.md` | level-gap damage row | 5 |
| `reports/phase-2-report.md` | §7 V8 | 2 |
| `reports/phase-2-report.md` | §7 V7 | 3 |
| `reports/phase-2-report.md` | headline findings 3, 8, 11 | 3, 5, 2 |
