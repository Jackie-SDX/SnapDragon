# HF Objects Research — Phase 2 report

- **Issue:** Jackie-SDX/SnapDragon#198
- **Branch:** `oc/session-198`
- **Status:** OC-DONE — awaiting review
- **Scope:** full static reverse-engineering of HF PC **v0.7+** object
  mechanics, HFX comparison, historical cross-check, evidence ledger.
- **Rules observed:** Phase 1 untouched; all new work under
  `research/hf-objects/phase-2/`; no game/APK/SWF/large dumps in Git; no
  main-branch changes; no gameplay claims presented as tested; no mods used
  as evidence; HFX secondary-only.

---

## 1. What was run

| step | input | output |
|---|---|---|
| FFDec 26.6.0 decompile | `HF_v0.7+.swf` (28,138,103 B, sha256 `eb929361…d45431`) | 1,128 `.as` files, 79 dirs, 12 MB in 16 s (exit 0) |
| HFW parse | 78 PC data zips | 43 Spt, 78 item ActionGroups, 148 item actions, 805 frames, 151 attacks |
| HFX parse | 80 HFX data zips | 90 item ActionGroups, 169 attacks, 980 frames |
| analysis build | above + decompiled sources | 4 CSVs (86 / 38 / 152 / 769 rows) |
| tests | `scripts/tests/` | **28/28 pass** (11 `test_hfdata` + 17 `test_build_analysis`) |

Line numbers throughout are pinned to **FFDec 26.6.0** — see
`decompilation/README.md` for the reproduce command and pin rationale.

---

## 2. Required deliverables

| # | deliverable | status |
|---|---|---|
| 1 | `decompilation/README.md` | done — inputs, pin, layout, artefact notes, policy |
| 2 | `analysis/class-map.md` | done — packages, entity hierarchy, 20-entry mechanics index |
| 3 | `analysis/object-taxonomy.md` | done — `Spt.type`, 78-group distribution, three interaction predicates |
| 4 | `analysis/pc-object-mechanics.md` | done — §1 input → §10 open questions |
| 5 | `analysis/character-object-matrix.csv` | done — 38 × 23 |
| 6 | `analysis/damage-model.md` | done — guard, tiers, `hsd`, durability, constants |
| 7 | `analysis/object-damage-values.csv` | done — 152 rows / 76 items |
| 8 | `analysis/asset-index.csv` | done — 769 rows |
| 9 | `analysis/hfx-object-leftovers.md` | done — archive/attack/group diff + encoding notes |
| 10 | `analysis/historical-crosscheck.md` | done — 11 claims tested, verdict table |
| 11 | `evidence/evidence-ledger.csv` | done — **167 rows**, 6 columns |
| 12 | `scripts/` (+ tests) | done — `hfdata.py`, `build_analysis.py`, 28 tests |
| 13 | `reports/phase-2-report.md` | this file |
| 14 | downloadable artifact | published (see §8) |

---

## 3. Headline findings

Every item below is tagged **[CODE]** (decompiled AS3 + line), **[DATA]**
(HFW v0.7+ archive field), **[INFER]**, or **[OPEN]** (needs in-game
validation).

1. **Pickup slots are aliased, not authored.** In the `_nor` group,
   `actionIndex[0][28]` (`_pick_item`) resolves to **`JUMP_START`** and
   `[0][29]` (`_picked_item`) to **`JUMP_LAND`** for all 37 humans that
   define them (`kids` = −1). The real pickup pose is only reachable through
   the `_hea` group, and `_hea` is entered from exactly one place:
   `World.effectPick → SetA(_hea,_basic,_picked_item)` at `World.as:6692`.
   **[CODE]+[DATA]**
2. **There is no throw key.** A held object is released by the animation:
   `ObjH.as:7819` fires when `f_ite.vy != 0`, calling `ObjI.A_throw`
   (`ObjI.as:1394`) and then `hdr = null; ite = null`. Release frames exist
   only in `ROTATE_END` and the cat forward/jump attacks. **[CODE]**
3. **Whirlwind is Drew-only by data, not by code.** `CheckRotate`
   (`ObjH.as:2607`) is generic; it is reachable only because
   `CheckGuard → return false` (`ObjH.as:2644`) when `agi != _nor` and
   `_basic_guard` is −1 — which is true for **every** human in `_nor`/`cat`/
   `hea`. Only drew defines `_rotate` in `cat`/`hea` (sprite action 72).
   **[CODE]+[DATA]**
4. **Whirlwind costs 20 MP, not 0.** `mp -= 20` at entry
   (`ObjH.as:2619`) and again per rotation (`ObjH.as:4224/4235`). Data agrees:
   drew's `RUN_CATCH` carries `a_keyTgr` `k='g' mp=20 → _CAT_ROTATE`.
   **[CODE]+[DATA]**
5. **Whirlwind does no fist damage.** `_CAT_ROTATE`'s frame has
   `attack: []`; damage comes from the **held object's `ite_atk1` box**
   (`ObjH.PosItem`, `ObjH.as:7747-7846`), or from the caught victim via
   `cat.int1 = 1`. With neither an object nor a catch, spinning hits nothing.
   **[CODE]+[DATA]**
6. **Whirlwind is shielded.** `_CAT_ROTATE`'s body box carries
   `g0 = g1 = 0.8`, which overrides the `cat` group's 0/0 shields in
   `CalcGuard` (`ObjH.as:7882-7886`) → predicted 10 % damage while spinning.
   **[CODE]+[DATA] [OPEN]**
7. **Guard = exactly 10 %, truncated.** `hpDeducted = a1.hp * 0.1 * effStr`
   at `World.as:7521`, stored in an `int` (`World.as:955`). The historical
   "Base Damages" chart's `Guarded:` column reproduces as `floor(base/10)`
   for **216 of 217** aligned pairs. **[CODE]**
8. **Full damage has classlevel tiers 0.44 / 0.6 / 0.8 / 1.0**
   (`World.as:7325-7348`) — this answers a question the best available
   community guide explicitly left open. **[CODE]**
9. **`hsd` is the combo damage-and-stun ramp.** Accumulates `+= a1.hp`
   (`World.as:7408`), divides `hpDeducted` by 8/6/4/2 at 450/320/220/120,
   zeroes it above 1500 with 60-tick invulnerability, halves stun at the
   `/4` and `/2` tiers, decays 1/frame outside the hurt table, and **resets on
   roll, break-fall, get-up, lie-turn and lie-roll** — matching the documented
   "resets when the opponent flips or gets up". **[CODE]**
10. **Guard economy is not the published one.** `brkGuard = 180`, recovery is
    a flat `brk--` per frame (no stance modifier), the post-break window is
    `brkStart = 120` **frames** (not 5 s), and there is no soldier half-guard.
    The one published claim that *does* survive is "moving makes guard easier
    to break" — but implemented as `brk_to_add = a1.brk + 40` running /
    `+ 20` walking (`World.as:7468/7473`), i.e. a higher **cost**, not a
    lower limit. **[CODE]**
11. **Guard break drops the held object.** `vhdr.ite = null` at
    `World.as:7840`, inside the break branch gated on
    `!(vhdr.brk <= brkGuard && vhdr.brkin0 == 0 || …)` (`World.as:7808`).
    **[CODE]**
12. **Items take raw damage.** ITEM victims get `victim.hp -= a1.hp`
    (`World.as:7251`) with no `effStr`, no tier, no `hsd` — so
    `object-damage-values.csv` can be read as true HP loss per hit. **[CODE]**
13. **`effectCanBeStanded` is dead.** Defined at `Attack.as:18`, hashed at
    `Global.as:5122`, never referenced from any `Game/` class. **[CODE]**
14. **`duraD` is write-only** — set by `ObjI.setAGProperties`
    (`ObjI.as:147-177`) and never read in `Game/`. **[CODE] [OPEN]**
15. **Catch and mount are proximity checks, not attack boxes.**
    `World.CheckRide` (`World.as:8841`) demands `Spt.HORSE` + a 45-tick
    cooldown; `World.CheckCatch` (`World.as:8854`) demands dizzy/breakguard
    or a `walkGrab` soldier or a `brkin` advantage **plus** a held direction
    key. **[CODE]**
16. **Strength is `str0 / 500`.** `Global.CalcObjLevel` at
    `Data/Global.as:4075/4092` — exactly the published
    `Base * (Strength/500)` formula, and `norlev` leaves `str` untouched so
    normalised play runs at `str = 1`. **[CODE]**

---

## 4. Corrections to earlier working assumptions

These were re-verified this session and the analysis files now carry the
corrected values:

| item | corrected location |
|---|---|
| `Obj.SetA` | `Game/Obj.as:559` |
| item type constants | `Game/C.as:68-86` (not 68-90) |
| pickup gate | `ObjH.as:2337` (not 2338) |
| `heavyAg` block | `ObjH.as:478-481` |
| item `dura -= a1.hp` | `World.as:7682` |
| `ite_atk1` on create | `ObjI.as:1015` |
| thrown-object ref push | `ObjH.as:7003` |
| `nextAgi` reseed | `ObjH.as:6622-6624` |
| guard constants block | `World.as:427-455` |
| `A_pick_item` push | `ObjH.as:3847` |
| `_kG` | `Game/C.as:44` |
| `A_rotate` conditions | `ObjH.as:4222/4233`, MP at `4224/4235` |

---

## 5. HFX comparison (secondary only)

| dimension | PC v0.7+ | HFX | delta |
|---|---|---|---|
| data archives | 78 | 80 | HFX adds `azraelLmi`, `azraelSpt`; **PC-only: none** |
| item ActionGroups | 78 | 90 | +12 HFX-only |
| item actions / frames | 148 / 805 | 167 / 980 | +19 / +175 |
| attacks | 151 | 169 | +18 HFX-only, **0 PC-only** |

HFX-only attacks are all azrael / yaga / saws / eason0-down / leo-run /
`ite_azraelLaser` / `ite_heal(azrael)`. Encoding differs (bare records,
`__AMF0/AMF3_OBJECT_CLASSNAME__`, native JSON arrays) and archive **index
prefixes differ** (`185 - …itemSpt.zip` vs `850 - …`), so matching must use
basenames. **No HFX value was used to fill a PC gap**; full detail in
`analysis/hfx-object-leftovers.md`. **[DATA]**

---

## 6. Historical cross-check

Eleven claim groups tested against PC (`analysis/historical-crosscheck.md`):

- **Confirmed:** guard 10 % rounded down; `Guarded = floor(base/10)` (216/217);
  `Base × Strength/500`; strength-gap clamp; level-gap damage alteration
  (values now known: 0.44/0.6/0.8); combo damage-and-stun deterioration with
  flip/get-up reset; Base-Damages chart ↔ `Attack.hp` (21/24 distinct values);
  archive/field names (`185 - itemSpt`, `ite_lifeTime`, `ite_dura`,
  `attackMany`); HFE MP 250/150/175.
- **Contradicted:** the 40-point guard economy, stance-based recovery,
  5-second post-break lockout, soldier half-guard, Shawn's 41-point
  deflection; HFE Grapple Run 150 MP (PC 125); HFE Whirlwind 0 MP (PC 20);
  mod `ite_arrowHit type:100` (PC `type: 0`).
- **Excluded:** the first D1 "in-game" damage chart (only 6/13 values exist
  as any `Attack.hp`, and no single multiplier reconciles it with chart 2);
  the Chinese 4-percentage guard table (no PC field maps to it).

Mods (D3/D4/D6) are reported as contradictions only — never as evidence.

---

## 7. Prioritized gameplay validation checklist

Nothing below has been executed in-game. Each item states the predicted
result so a tester can confirm or refute it.

### P0 — would change a core number

| id | test | predicted result |
|---|---|---|
| **V1** | Guard a `normal(fist)` hit (base 30) with `str = 1.0` | **exactly 3 HP** lost, not 4 |
| **V2** | Guard a `jennyRot` hit (base 8) | **0 HP** lost (int truncation) — matches the published `Guarded: 0,0,0,0` |
| **V3** | Take `drewSuperPunch` (base 80) unguarded at equal level/tier | **80 × effStr** HP; confirm no classlevel discount at equal `classlevel` |
| **V4** | Same hit with victim `classlevel ≥ attacker + 30` | damage scaled by **0.6** |
| **V5** | Guard an incoming hit while running backwards | guard meter drops **+40 extra** vs standing |
| **V6** | Guard an incoming hit while walking | guard meter drops **+20 extra** vs standing |
| **V7** | Whirlwind (Drew, `grab + G`) with ≥ 20 MP | activates and spends **20 MP** on entry **and 20 per rotation** |
| **V8** | Guarded death of a held object (object victim) | object HP drops by **raw `a1.hp`**, no 10 % reduction |

### P1 — would confirm or refute a structural claim

| id | test | predicted result |
|---|---|---|
| **V9** | Pick up a `heavy` object as Drew in `_hea` | pose is `_HEA_PICKED_ITEM` (sprite 68); **not** `JUMP_START` |
| **V10** | Press attack+direction immediately after the pickup pose | heavy throw fires; there is **no dedicated throw key** |
| **V11** | Whirlwind with an object held vs. empty-handed vs. catchee | damage only in the first two cases where a box exists; empty-handed with no catch → **no damage** |
| **V12** | Take a hit while Drew is mid-whirlwind | damage reduced to **~10 %** (body-box `g0 = g1 = 0.8`) |
| **V13** | Guard-break a character holding an object | object **drops to the ground** (`vhdr.ite = null`) |
| **V14** | Combo a target for 5+ heavy hits without knocking them down | later hits visibly weaker, then **fully reset** after they roll or get up |
| **V15** | `hsd > 1500` | victim becomes invulnerable 60 frames and `hsd` resets |
| **V16** | Try whirlwind on any non-Drew human in `cat`/`hea` | **impossible** — no `_rotate` action |
| **V17** | Try to guard while holding an object in `_gua` | works; releasing costs ≥ 15 frames (45 while holding a direction) |
| **V18** | Grapple Run (`→ ← → A`) as Drew | costs **125 MP**, not the 150 the HFE mod documents |
| **V19** | Try to catch a standing, non-dizzy human | **fails** unless they are a `walkGrab` soldier or you have a `brkin` advantage |
| **V20** | Try to mount a non-horse target | **fails** — `CheckRide` requires `Spt.HORSE` |

### P2 — would close the remaining `[OPEN]` items

| id | test | predicted result |
|---|---|---|
| **V21** | Confirm whether the 0.44/0.6/0.8 ladder applies in a plain skirmish | which branch of `World.as:7320` is live outside story/battle mode |
| **V22** | Confirm `(Grab) >A` guarded value | 3 (code) vs 2 (chart) — is the chart wrong? |
| **V23** | Guard meter HUD | no `brk` HUD found in `Game/`; confirm none exists |
| **V24** | Soldier guard | confirm a soldier breaks **no faster** than a hero (contradicts the guide) |
| **V25** | `duraD` | confirm it is never consulted (write-only) |
| **V26** | `a2` non-null in real play | if always `null`, the classlevel `brk_to_add` ladder (`World.as:7478-7496`) is dead |
| **V27** | Shawn P-Shot deflection | needs guard meter > arrow `brk` (50), **not** "41 points" |
| **V28** | `brk` recovery rate | visible ≈60 points/s regardless of stance |

---

## 8. Artifact

`hf-objects-phase2-payload.tar.gz` — contains the full decompiled AS3 tree
(1,128 files), all four CSVs, and the `scripts/` sources + tests. **No SWF,
no APK, no HFW archives, no proprietary binaries.** SHA-256 is printed in the
release notes and in the issue comment.

Text deliverables (everything listed in §2) are committed to `oc/session-198`
directly, so they are reviewable in the diff without downloading anything.

---

## 9. Reproduce

```bash
# 1. decompile (FFDec 26.6.0)
java -jar /tmp/opencode/ffdec/ffdec-cli.jar \
  -output research/hf-objects/phase-2/decompilation/exports/pc \
  -exportScript "as3" <path-to>/HF_v0.7+.swf

# 2. rebuild analysis CSVs
python3 research/hf-objects/phase-2/scripts/build_analysis.py \
  --root research/hf-objects/phase-1/extracted

# 3. tests (28)
python3 research/hf-objects/phase-2/scripts/tests/test_hfdata.py
python3 research/hf-objects/phase-2/scripts/tests/test_build_analysis.py
```

---

## 10. Limitations

- **No in-game execution.** Every `[OPEN]` tag in §7 is genuinely untested;
  no claim in this report should be treated as gameplay-verified.
- **Single build.** All PC numbers come from `HF_v0.7+.swf` only. The Phase-1
  historical docs describe at least one other build, and two of their charts
  are mutually inconsistent — version drift is real and documented here.
- **FFDec-dependent line numbers.** Pin the tool version before citing lines.
- **Object *animation*/visual behaviour** (frame timing, hitbox pixel shapes,
  sfx) is inventoried but not interpreted; that is a later phase if wanted.
- **`attackMany == -1` semantics** (`ObjI.as:1664/1752`) is read as
  "unlimited" by analogy with `World.as:6479`; not validated.
- **Strength source outside `Game/`** — `Obj.str` is only ever propagated
  inside `Game/`; the level table lives in `Data/Global.as` and was read but
  not exhaustively mapped.

---

## 11. Where to look first

| question | file |
|---|---|
| how does an object behave in code? | `analysis/pc-object-mechanics.md` |
| what is the damage formula? | `analysis/damage-model.md` |
| what does this ActionGroup do? | `analysis/object-taxonomy.md` + `object-taxonomy.csv` |
| can character X pick up / throw / spin? | `analysis/character-object-matrix.csv` |
| how much does this hit hurt? | `analysis/object-damage-values.csv` |
| what does HFX add? | `analysis/hfx-object-leftovers.md` |
| is this claim actually supported? | `evidence/evidence-ledger.csv` |
| which class owns this behaviour? | `analysis/class-map.md` |
| where is that line in source? | `decompilation/README.md` → exports tree |
