# Historical cross-check — PC v0.7+ vs. community documentation

Purpose: take the Phase-1 historical document set and test each factual claim
against the pinned PC decompilation and the HFW v0.7+ archives. Nothing here
is used to *fill* a gap in the PC evidence — the PC code is primary. Docs are
only ever used to ask better questions.

Sources examined (all under `phase-1/documentation/`):

| id | file | nature | weight |
|---|---|---|---|
| D1 | `hf-mechanics-070-tid180.html` | v0.7.0-era mechanics post, two damage charts | **primary** |
| D2 | `d5-hf-mechanics-guide-tid34.html` | mechanics guide; guard & damage-scaling sections labelled **WIP** | primary, partly draft |
| D3 | `hfe-characters.html` | **HFE mod** move list with MP costs | secondary, mod only |
| D4 | `shawn-arrow-freeze-tid387.html` | **mod** bug report showing `ite_arrowHit` `type:100` | secondary, mod only |
| D5 | `itemspt-tutorial-tid447.html` | modding tutorial naming archives/fields | corroborating |
| D6 | `bebd-damage-guard-table-tid298.html` | **mod** Chinese damage/guard table (percentages) | secondary, mod only |

Confidence tags: **[CODE]**, **[DATA]**, **[INFER]**, **[OPEN]** as in
`pc-object-mechanics.md`.

---

## 1. Guard reduces damage to 10 % — **CONFIRMED**

**D1 idx100:** *"Guarding reduces all damage taken to 10% (rounded DOWN)."*

**PC:** `World.as:7521`

```
this.hpDeducted = this.a1.hp * 0.1 * this.effStr;
```

`hpDeducted` is declared `int` (`World.as:955`) → truncation toward zero, i.e.
"rounded DOWN". **[CODE]**

**Quantitative check.** The D1 *"Base Damages"* chart lists a `Guarded:` value
per hit. Parsing every line whose hit counts align gives:

| measure | result |
|---|---|
| lines with aligned base/guarded hit counts | 126 |
| hit-pairs where `Guarded == floor(base/10)` | **216 / 220 (99.1 %)** |
| …excluding 3 parenthetical "total damage" artifacts | **216 / 217 (99.5 %)** |
| genuine anomalies | **1** — D1 line 356, `(Grab) >A = 30  Guarded: 2` (expected 3) |

Examples that land exactly: `55 + 45 → 5, 4`; `80 → 8`; `8*4 → 0,0,0,0`;
`18*3 → 1`; `16 → 1`; `60 + (5*6) → 6, 0`; `22*3 → 2,2,2`.

**Verdict: MATCH.** The single `30 → 2` line is either a doc typo or a
grab-specific reduction that has no counterpart in `SetVictimCounters`; listed
as **[OPEN]**.

---

## 2. Base damage × strength — **CONFIRMED (after normalisation)**

**D1 idx335:** *"damage … is multiplied by the character's strength (1.xxxx)"*.
**D2 idx98:** *"the general formula for damage modifications is
Base*(Strength/500)"*. **D2 idx110:** *"Normalized, your strength is 500. Your
attacks will only deal the base amount."*

**PC:** `Data/Global.as:4075` inside `Global.CalcObjLevel`:

```
_loc7_ = Global.pow[spt.id].str0 / 500 * Math.pow(1.177502, level - 1);
...
param1.str = _loc7_;                                  // Data/Global.as:4092
```

`Obj.str` defaults to `1` (`Obj.as:324`), so at `str0 = 500` and level 1 the
multiplier is exactly `1.0` → base damage. **[CODE]**

Note `param1.str = _loc7_` sits **inside the `else`** of
`if((vsMode || battleMode) && norlev)` (`Data/Global.as:4063-4093`), so
`norlev` ("normalise level") leaves `hp/mp/str` completely untouched — the
default `str = 1` is what runs. **[CODE]**

The stored power record keeps the raw integer:
`Global.pow[id].str = floor(str0 * 1.177502^(lv-1) / 10) * 10`
(`Data/Global.as:4010`) — i.e. the "510 Strength" shown in D3 is `str0`,
and `Obj.str = str0/500 × growth`. **[DATA]+[INFER]**

**Verdict: MATCH.**

### 2a. Strength-gap clamp — **CONFIRMED**

**D2 idx113:** *"In the PC version, a character's strength is modified in case
there is a big enough gap between the two characters' strength values."*

**PC:** the three-branch clamp repeated at `World.as:7301-7312`,
`World.as:6804-6815`, `World.as:7504-7515`:

```
if (effStr > victim.str * 2)  effStr = victim.str*2 + (effStr - victim.str*2)/8;
   ... still > victim.str*3 → victim.str*3 + (...)/100;
else if (effStr < victim.str/2) effStr = victim.str/2 - (victim.str/2 - effStr)/10;
```

A 10× strength advantage is squashed to ≈3× + a 1 % tail. The doc explicitly
scopes this to **PC**, which matches: it is `Game/World.as`, not an HFX-only
path. **[CODE]**

**Verdict: MATCH.**

---

## 3. Level gap alters damage — **CONFIRMED, values now known**

**D2 idx104:** *"if the levels between two fighters are not even, the damage
will be altered. I do not know how much the damage is multiplied."*

**PC:** the `classlevel` ladder in the full-damage branch —
`World.as:7320-7348`:

| victim `classlevel` vs attacker | coefficient |
|---|---|
| `>= attacker + 900` | `0.44` |
| `>= attacker + 30` | `0.6` |
| `>= attacker` (remaining) | `0.8` |
| otherwise | `1.0` |

(and `0.6`/`0.8` again for `fSpec == fSpec_halfBrk`, `1.3` for the
fire-infect special, `0.8 - Global.diff*0.1` on one branch —
`World.as:7340-7369`).

**Verdict: MATCH, and the doc's open question is answered: 0.44 / 0.6 / 0.8.**
Which of the branches actually runs in a given mode is **[OPEN]**.

---

## 4. Damage scaling / hit-stun deterioration — **CONFIRMED in mechanism**

**D2 idx123-131** (section marked *WIP*):
- *"Hit Stun deterioration (damage and stun will be reduced in high combos)"*
- example `45, 45, 45, 23, 11, 5, 5, 5, 5, 5`
- *"any hit that causes the damage to go over 150 is affected"*
- *"Damage is reset whenever the opponent flips or gets up."*

**PC:** the `hsd` counter.

- accumulate: `victim.hsd += a1.hp` (`World.as:7408`) / `+= a1.hp*0.1`
  guarded (`World.as:7566`)
- scale: `World.as:7374-7405` — `>1500` → damage 0 + `invC=60` + reset;
  `>450` → `/8`; `>320` → `/6`; `>220` → `/4` **and `stun /= 2`**;
  `>120` → `/2` **and `stun /= 2`**
- decay: `hsd--` each frame while `ati != _hurt` (`ObjH.as:7538-7541`)
- **reset sites:** roll completion `ObjH.as:3677`; break-fall/tech
  `ObjH.as:4417`; get-up `ObjH.as:4780`; `A_lie` turn-on-jump `ObjH.as:4785`;
  lie-roll completion `ObjH.as:4961`
- also gates status effects: `hsd > 220` shortens freeze/thunder/ice and grants
  `invC = 40` (`ObjH.as:5443`, `5497`, `5567`)

**Verdict: MATCH in mechanism** ("damage **and stun** reduced", "reset when
they flip or get up"). **Mismatch in thresholds**: the doc's "over 150" and its
specific sequence do not reproduce from the `/2 /4 /6 /8` ladder at
120/220/320/450 — and D2 labels the section *WIP*, so the sequence is best
read as a design draft, not a measurement. **[OPEN]**

---

## 5. The "40-point guard" model — **PARTIAL / MOSTLY NOT IN PC**

D1 idx98-111 claims, in order:

| # | claim | PC v0.7+ | verdict |
|---|---|---|---|
| 5.1 | invisible **40** guard points | `brkGuard = 180` (`World.as:427`); base `spt.brk0` ∈ {0,50,90,120,190} across 38 humans | **NO** — but D1 idx98 itself says *"40 points is your guard limit in LF2, and I converted the points from a percentage to reflect this"*, so 40 is a **presentation scale**, not a claim about HF internals |
| 5.2 | limit lowered by 4 while walking, 8 while running | no standing-limit change; instead **incoming hits cost more** while moving: `brk_to_add = a1.brk + 40` if victim is `_run` at `_nor`, `+ 20` if `_walk` (`World.as:7468`, `7473`) | **different mechanism, same direction** — D2 idx117 says *"Moving around made it easier for them to be broken"* → **MATCH on intent** |
| 5.3 | recovery +8/s standing, +6 walking, +4 running | flat `brk--` per frame while `brk > brk0` (`ObjH.as:7508-7511`); no stance term anywhere | **NO** |
| 5.4 | guard useless for **5 seconds** after break | `brkin`/`brkin0` window set to `brkStart = 120` frames (2 s @60 fps) (`World.as:435`, `7582`, `7583`); separately `world.clock > lastGuard + 5` (`ObjH.as:2178`) is a **5-frame** guard-entry lockout, and `CheckReleaseGuard` uses `+45`/`+15` frames (`ObjH.as:2595`) | **NO** — both candidate counters are frames, and neither is 5 s |
| 5.5 | falling to the floor fully recovers guard | recovery is always `→ brk0` at 1/frame; `brk = brk0` explicitly only at `ObjH.as:4492`, `4532`, `5070` (fall/getup/stepback paths) and `World.as:6700` (`effectPick`) | **PARTIAL** — recovery is automatic, not fall-triggered |
| 5.6 | a soldier has only half the guard of a hero | `brkGuard` is a single `static const` used identically at `World.as:7808`, `7881`, `8197`; no `isSoldier` scaling found | **NO** in code |
| 5.7 | Shawn's P-shot needs 41 points to deflect | `ite_arrowHit`: `hp 25, brk 50, stun 0, fall 100, type 0` (`142 - Data.Global_globalDat.zip`); guard-break test is `vhdr.brk <= brkGuard (180)` (`World.as:7808`) | **NO** — the 40/41/60 point scale has no counterpart |
| 5.8 | guard meter HUD exists | no HUD object found in `Game/` for `brk` | **[OPEN]** |

**Verdict: the 10 % rule and the "moving makes guard easier to break" rule
survive; the 40-point economy, the stance-dependent recovery, the 5-second
lockout and the soldier half-guard do not appear in PC v0.7+.** Treat D1's
guard-economy numbers as an LF2-derived description of a different (or older)
build. **[OPEN]**

---

## 6. Base Damages chart vs. `Attack.hp` — **STRONG MATCH**

D1 lines 335-501 give a per-character base-damage chart. Joined against all
151 records in `142 - Data.Global_globalDat.zip`:

| measure | result |
|---|---|
| distinct base values in the chart (multiplier operands excluded) | 24 |
| present verbatim as some `Attack.hp` | **21 / 24 (87.5 %)** |
| absent from the entire attack table | **26, 27, 44** |

Semantic one-to-one hits (name ↔ chart label):

| chart | PC attack record | `hp` |
|---|---|---|
| Drew `Mach Punch = 80` | `drewSuperPunch` | **80** |
| Drew `(Object) A = 66*2`, `(Object) >A = 66` | `ite_rockHit`, `ite_woodHit` | **66** |
| Drew `(Grab) A = 15` | `catchHit` | **15** |
| Drew `A = 30*3`, `(Grab/Object) G = 30*3` | `normal(fist)` and the 21-record hp-30 group | **30** |
| Drew `>>A = 55 + 45` | `up(fist)` / `hard`,`down`,`jump` | **55 / 45** |
| Drew `>>JA = 50` | `dash` | **50** |
| Jenny `Whirlwind Shield = 8*4` | `jennyRot`, `jennyRotRun` | **8** |
| Taylor `Laser = 20*4` | `ite_laser` | **20** |
| Lucas `Air Blade = 30 + 15` | `lucasBswing` | **15** |
| Eason `Fierce Fists = (18*3) + 55` | `eason_many_punch` | **18** |
| S.Eason `Fierce Slashes = (16*3) + 20` | `eason_many_sword` | **16** |
| Eason `Leap Attack = 40` | `eason_fist_down` | **40** |
| Leo/Uppercut `+ (5*6)` tail | the hp-5 group | **5** |
| Shawn `P-Shot (Arrow) = 60` | `ite_arrowSuperHit` | **60** |

**Verdict: MATCH.** The `Base Damages` chart is a faithful transcription of
`Attack.hp` for essentially the whole roster; only 26/27/44 are unaccounted
(possibly measured after a per-hit modifier, or from a different build).

---

## 7. The *first* D1 chart ("in-game" numbers) — **DOES NOT MATCH**

D1 lines 113-332 list in-game values: `Horse Kick1-2: 6`, `Monster Swipe: 8`,
`Triceratops Smash: 24`, `Grab: 8`, `Object Throw: 60`, `Lucas Attack1-3: 12`,
`Dash Attack: 32`, `Drew Attack4-5: 24`, `Dash Attack: 28`,
`Shawn P-Shot(impact): 36`, …

| measure | result |
|---|---|
| distinct values in the first chart | 13 (`2,4,6,8,10,12,16,20,24,28,32,36,60`) |
| present as some `Attack.hp` | **6 / 13** |
| absent entirely | **2, 4, 6, 24, 28, 32, 36** |

It also cannot be reconciled with chart 2 by a single strength multiplier:
`60/66 ≈ 0.91` (Object Attack) vs `60/30 = 2.0` (Whirlwind Swing) vs
`12/30 = 0.40` (Drew Attack1-3).

**Verdict: NO MATCH.** Treat chart 1 as a different build or a
condition-specific measurement (multi-hit totals, wall combos, `effStr ≠ 1`).
It must not be cited as v0.7+ evidence. **[OPEN]**

---

## 8. HFE mod MP costs vs. `A_KeyTgr` — **3 MATCH / 2 MISMATCH**

D3 is an **HFE mod** document, so it can only *contradict*, never fill a PC
gap. Drew's entry (D3 lines 187-245) against drew's `a_keyTgr` table
(`229 - Data.Global_drewSpt.zip`, reachable from `STAND`/`WALK`/`RUN`/
`RUN_STOP`/`ATTACK1..4`/`_GUA_*`):

| D3 move | D3 input | D3 MP | PC `A_KeyTgr` | PC MP | verdict |
|---|---|---|---|---|---|
| Mach Punch | `G → Right A` | 250 | `k='gra'`, `kr='gla'` | **250** | **MATCH** |
| Shoulder Charge | `G → Right J` | 150 | `k='grj'`, `kr='glj'` | **150** | **MATCH** |
| Hurricane Spin | `grab + ↑↓←→ A` | 175 | `k='udlra'`, `kr='udrla'` → `cat/_custom/_forward_attack` | **175** | **MATCH** (D3's "Can be used while riding" ↔ drew's `RID_ROTATE_DROP_START`, action 105) |
| Grapple Run | `→ ← → A` | **150** | `k='rlra'`, `kr='lrla'` → `cat/_custom/_attack1` | **125** | **MISMATCH** |
| Whirlwind Swing | `grab + G` | **0** | `CheckRotate` `mp -= 20` (`ObjH.as:2619`) + `A_rotate` `mp -= 20` per rotation (`ObjH.as:4224`, `4235`) | **20 per activation + 20 per spin** | **MISMATCH** |
| Backbreaker | `grab + J` | 0 | not present in `_nor` `a_keyTgr` | — | **[OPEN]** |

Corroboration for the 20 MP whirlwind *inside PC data*: drew's
`RUN_CATCH` / `RUN_CATCH_END` carry an `a_keyTgr` entry
`k='g', kl=1, mp=20, agi=2, ati=2, ai=17` → `_CAT_ROTATE`. **[DATA]**

**Verdict: PC and the mod agree on 250/150/175 and disagree on 150-vs-125 and
0-vs-20.** Per the Phase-2 rule, the mod is reported, not used.

---

## 9. `ite_arrowHit` `type` — **DOCUMENTED DIVERGENCE**

**D4** (mod bug report) shows `ite_arrowHit` with `"type": 100`.
**PC v0.7+** `142 - Data.Global_globalDat.zip` → `ite_arrowHit` has
`type: 0` (`sfxTypeNormal`), while `ite_arrowSuperHit` has `type: 1` and
`ite_arrowHit(archer)` `hp 13 / brk 25 / type 0`.

**Verdict: PC value is authoritative; the mod build differs.** Recorded in
`object-damage-values.csv`. **[DATA]**

---

## 10. Field / archive names — **CONFIRMED**

**D5** (modding tutorial) claims:

| D5 statement | PC v0.7+ | verdict |
|---|---|---|
| projectiles live in `185 - Data.Global_itemSpt` | archive exists, basename `Data.Global_itemSpt.zip` | **MATCH** |
| range = `ite_lifeTime` in the `ActionGroup` | `ObjI.setAGProperties()` reads `ite_lifeTime` (`ObjI.as:147-177`) | **MATCH** |
| durability = `ite_dura` / `ite_duraD` | same block sets `dura`/`dura0`/`duraD` | **MATCH** |
| multi-hit cap = `attackMany` on the `Frame` | `World.as:6479` `attacker.aedList.length >= attacker.f.attackMany` | **MATCH** |

D5 also says it does not know the `ite_dura` vs `ite_duraD` relationship;
neither does this phase — `dura -= a1.hp` (`World.as:7682`) uses `dura` only,
and `duraD` is stored but unreached in `Game/`. **[OPEN]**

---

## 11. D6 (mod, Chinese percentages) — not usable

`bebd-damage-guard-table-tid298.html` gives per-move rows like
`缠身锁：100 / 20% / 10% / 20%` — four undocumented percentages with no stated
meaning, from a mod build. No PC field maps onto a 4-tuple of percentages
(`hp`/`brk`/`stun`/`fall` are scalars). **Excluded**; listed only so a later
phase does not re-discover it.

---

## 12. Summary table

| claim | source | PC verdict |
|---|---|---|
| guard = 10 %, rounded down | D1 | **MATCH** (`World.as:7521`, `int` at `World.as:955`) |
| `Guarded:` column = floor(base/10) | D1 | **MATCH 216/217** |
| base × strength, strength normalised at 500 | D1/D2 | **MATCH** (`Data/Global.as:4075`) |
| PC clamps big strength gaps | D2 | **MATCH** (`World.as:7301-7312`) |
| level gap changes damage, amount unknown | D2 | **MATCH + answered**: 0.44/0.6/0.8 (`World.as:7325-7348`) |
| combo damage/stun deterioration, resets on flip/get-up | D2 (WIP) | **MATCH in mechanism**, thresholds differ |
| Base Damages chart = `Attack.hp` | D1 | **MATCH 21/24 values** |
| first (in-game) damage chart | D1 | **NO MATCH** — 6/13 values, no single multiplier |
| 40-point guard economy | D1 | **NO** (180 in code; 40 is an LF2 conversion) |
| walking/running weakens guard | D1/D2 | **MATCH in direction, different mechanism** (`World.as:7468/7473`) |
| stance-based guard recovery (+8/+6/+4) | D1 | **NO** (flat −1/frame, `ObjH.as:7508`) |
| guard useless 5 s after break | D1 | **NO** (5 frames / 120 frames) |
| soldier half guard | D1 | **NO** |
| Shawn P-shot 41-point deflection | D1 | **NO** |
| HFE MP 250/150/175 | D3 (mod) | **MATCH** |
| HFE MP 150 (Grapple Run) | D3 (mod) | **MISMATCH** (125) |
| HFE MP 0 (Whirlwind) | D3 (mod) | **MISMATCH** (20+20) |
| `ite_arrowHit` type 100 | D4 (mod) | **MISMATCH** (PC type 0) |
| `185 - itemSpt`, `ite_lifeTime`, `ite_dura(D)`, `attackMany` | D5 | **MATCH** |
| 4-column percentage guard table | D6 (mod) | **excluded** |

---

## 13. Questions this cross-check raises for in-game validation

1. **[OPEN]** Is the `0.44/0.6/0.8` classlevel ladder reachable in a normal
   (non-story, non-battle) match, or only under `Global.storyMode` /
   `Global.battleMode`?
2. **[OPEN]** Does the guarded coefficient visibly truncate? A `hp = 8` hit
   guarded at `effStr = 1.0` becomes `0` — confirm that `jennyRot`'s 8 damage
   is genuinely 0 while guarding (the chart says `Guarded: 0,0,0,0`).
3. **[OPEN]** Is `(Grab) >A = 30 → Guarded 2` a doc error or a real grab
   exception? PC shows no exception.
4. **[OPEN]** Does the whirlwind's body-box shield (`g0 = g1 = 0.8` on
   `_CAT_ROTATE`) actually reduce incoming damage to 10 % while spinning?
5. **[OPEN]** Confirm `brk` recovery is visibly 1 point/frame (≈60/s) with no
   stance modifier — this contradicts every published guard guide.
6. **[OPEN]** Confirm Grapple Run costs 125 MP (not 150) and Whirlwind costs
   20 MP per activation (not 0) in a real build.
