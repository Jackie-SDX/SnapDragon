# PC damage model — v0.7+

Scope: how a hit turns into HP loss, guard-meter loss, stun, and knockback in
`HF_v0.7+.swf` (PC). All line numbers are for the pinned decompilation in
`decompilation/README.md` (FFDec 26.6.0).

Confidence legend (used inline): **[CODE]** decompiled AS3 with a line,
**[DATA]** HFW v0.7+ archive field, **[INFER]** follows from CODE+DATA,
**[OPEN]** needs in-game validation.

## 1. Where damage is decided

Everything funnels through `World.ImplementAttack(param1:Obj)` —
`Game/World.as:6229`. It walks `attacker.aList` (one `AttackingInfo` per
frame hit), resolves `a1 = Global.attack[ainfo.a1]`, `a2 =
Global.attack[ainfo.a2]` (the *defence/counter* record, often `null`), sets
`victim` / `vhdr = victim.hdr` (the carried/held header, `World.as:6257`),
then:

| step | line | purpose |
|---|---|---|
| effect filter | `World.as:6263-6269` | `effectAttackItemOnly` / `effectAttackNonBlastOnly` / fire & thunder immunity |
| knockback vectors | `World.as:6276-6278` | `evx = a1.vx/weight`, `evy = a1.vy/((weight+1)/2)`, `evz = a1.vz/weight` |
| facing (`aFacing`) | `World.as:6279-6302` | `dxMirror` vs `facing0` vs `evx` sign |
| **guard state `victimG`** | `World.as:6309-6362` | §4 |
| `SetVictimCounters()` | `World.as:6502` | §5-§7 |
| `SetVictimVs()` | `World.as:6505` | §9 |
| `AttackItemVictim()` | `World.as:6535` | guard-break drops held object, `dura` |
| `AttackHumanVictim()` | `World.as:6541` | catch / counter / dizzy |
| `AttackHorseVictim()` | `World.as:6546` | unseat |

`hpDeducted` is declared `int` (`World.as:955`), so every result is
**truncated toward zero** before being applied. **[CODE]**

## 2. Effective strength `effStr`

Computed identically in three places — `World.as:6804-6819` (Sinan-circle
branch), `World.as:7300-7315` (full-damage branch), `World.as:7504-7519`
(guarded branch):

1. `effStr = attacker.aOwner.str` (`World.as:7300`)
2. clamp high: if `effStr > victim.str*2` →
   `victim.str*2 + (effStr - victim.str*2)/8`; if that still exceeds
   `victim.str*3` → `victim.str*3 + (...)/100`
   (`World.as:7301-7307`)
3. clamp low: if `effStr < victim.str/2` →
   `victim.str/2 - (victim.str/2 - effStr)/10` (`World.as:7309-7312`)
4. battle mode: `effStr *= bt_atk_def[attackerTeam] / bt_atk_def[victimTeam]`
   (`World.as:7314-7317`)

`Obj.str` defaults to `1` (`Game/Obj.as`). So with default strengths the
coefficient chain collapses to `1.0`. **[CODE]** The clamps are the only
place strength ratio is non-linear — a 10× stronger attacker still gets
squashed to roughly `3×` before the `/100` tail. **[INFER]**

## 3. Guard state `victimG`

`victimG` is a `Number` (`World.as:911`), **0 = hit lands unguarded**.

Set in `ImplementAttack` (`World.as:6309-6362`):

| condition | result | line |
|---|---|---|
| `victim.brkin0 > 0 && (a2==null \|\| a2.fall < fallSuperAtk) && (a2==null \|\| fSpec != no_aaa_breakhurt)` **or** `a2 != null && a1.fall >= fallStrong && a1.brk > a2.brk && (fSpec != halfBrk \|\| a1.fall >= fallSuperAtk) && …` | `victimG = 0` | 6311 |
| `a2 != null` (victim has a matching defence record) | `victimG = 1` | 6323 |
| `a1.dxMirror` | `victimG = max(victim.g1, victim.g0)` | 6337 / 6341 |
| attacker facing == victim facing | `victimG = victim.g1` (back) | 6355 |
| otherwise | `victimG = victim.g0` (front) | 6360 |

`g0` / `g1` come from `ObjH.CalcGuard()` (`ObjH.as:7871-7889`), recomputed
**every frame** while `cau == null` (`ObjH.as:7480-7482`):

```
g0 = ag.shield0; g1 = ag.shield1;                      // ObjH.as:7875-7876
if (f.body[0] != null) { g0 = f.body[0].g0; g1 = f.body[0].g1; }  // 7882-7886
```

So the **per-frame body box overrides the ActionGroup shield**. Example:
drew's `cat` group has `shield0 = shield1 = 0`, but the `_CAT_ROTATE` frame
box carries `g0 = g1 = 0.8` (drew Spt frame 230 `body[0]`) → whirlwind is
guarded at 0.8 from both sides. **[DATA]+[INFER]**

Two extra overrides:

- `victimG = 0` if `a1.brk >= brkNotGuardable` (500) —
  `World.as:6443-6446` **[CODE]**
- `victimG = 0` right before `Killed()` when a guarded hit kills anyway —
  `World.as:7584` **[CODE]**

Guarded hits play `sfxGuard` and zero `evy` (no launch) —
`World.as:6459-6466` **[CODE]**

## 4. HP deduction coefficients

`SetVictimCounters()` (`World.as:7230`). Non-ITEM victims:

### 4a. `victimG == 0` — full damage (`World.as:7271`)

| tier | coefficient | line |
|---|---|---|
| `victim.classlevel >= attacker.classlevel + 900` | `0.44` | 7325 |
| `>= attacker.classlevel + 30` | `0.6` | 7329 |
| `>= attacker.classlevel` (else branch) | `0.8` | 7333 |
| …same three tiers when `fSpec == fSpec_halfBrk`… | `0.6` / `0.8` | 7340 / 7344 |
| otherwise | `1.0` | 7348 |
| `sfxType == sfxTypeFireInfect` (special) | `1.3` | 7354 |
| … | `1.0` | 7358 |
| `Global.diff` branch | `0.8 - Global.diff*0.1` | 7365 |
| plain | `1.0` | 7369 |

`hpDeducted = a1.hp * tier * effStr` (`World.as:7325-7369`), then the
**hurt-stun decay** `hsd` gate (`World.as:7374-7405`):

| `victim.hsd` | `hpDeducted` | `hsd` delta | `stun` | line |
|---|---|---|---|---|
| `> 1500` | `0`, `invC = 60` | reset to 0 | 0 | 7376-7381 |
| `> 450` | `/8` | `+200` | 0 | 7383 |
| `> 320` | `/6` | `+200` | 0 | 7389 |
| `> 220` | `/4` | `+140` | `/2` | 7395 |
| `> 120` | `/2` | `+140` | `/2` | 7401 |
| else | unchanged | — | — | — |

Gate: `victim.con >= 0 || !Global.storyMode || (team==0 && !isSoldier)`
(`World.as:7373`) — story-mode friendly NPCs are exempt from `hsd` decay.

Apply: `victim.hsd += a1.hp` (full damage) — `World.as:7408`;
`victim.hp -= hpDeducted` — `World.as:7411`; `hsd += a1.hp * 0.1` only in
the guarded branch (`World.as:7557`). **`hsd` is the anti-stunlock ramp: the
more raw damage you have absorbed, the harder each successive hit hits.**
**[CODE]**

Fall accumulates separately: `victim.fall += a1.fall` (capped by
`fallhit3 = 180` only in the `noFallBeforeHit2` window) —
`World.as:7273-7294`. `hero_victim_protect` (victim is attacking and
`classlevel` is far behind) scales fall by `0.6` (`World.as:7275/7286`).

### 4b. guarded — `victimG != 0` (`World.as:7441`)

```
hpDeducted = a1.hp * 0.1 * effStr        // World.as:7521
```

**The 10 % guard coefficient is a single literal.** Truncated by the `int`
declaration (`World.as:955`). **[CODE]**

Guard-meter cost is added in the same branch (`World.as:7524`) unless
`a2 != null && attacker.brkin0 > 0` (`World.as:7523`):

| victim state | `brk_to_add` | `stun_to_set` | line |
|---|---|---|---|
| `fSpec == fSpec_halfBrk` or `no_aaa_breakhurt` | `a1.brk` (blast: `/2`) | `a1.stun - 1` (blast: `/2`) | 7450-7456 |
| `HUMAN/HORSE` in `_run` at `_nor` | `a1.brk + 40` | `a1.stun + 2` | 7468-7469 |
| in `_walk` at `_nor` | `a1.brk + 20` | `a1.stun + 1` | 7473-7474 |
| else, has `a2`, victim classlevel ≥ attacker+900 | `0` | `a1.stun + 1` | 7482 |
| else, classlevel ≥ attacker+30 | `a1.brk / 2` | `+1` | 7486 |
| else | `a1.brk` | `+1` | 7490/7495 |
| non-HUMAN/HORSE | — | `a1.stun` | 7502 |

**Walking/running into a guard costs extra guard meter (+20/+40)** —
**[CODE]**, a mechanic no Phase-1 document mentions.

Guarded kills: `hp = 0`, `fall = fallUpLim`, `brkin = brkStart` (120),
`victimG = 0`, `Killed(...)` — `World.as:7581-7585`. Guarded *deaths grant*
the attacker `a1.hp * 0.1` exp (`World.as:7577`).

### 4c. `victimG != 0 && a2 != null && a2.fall >= fallSuperAtk` (500)

Falls through to `World.as:7590-7604`: stun only, capped at 2, **no HP
loss** — the "guard fully absorbs a super hit" case. **[CODE]**

### 4d. ITEM victims (`World.as:7232-7268`)

```
victim.fall = 0;                              // 7234
vhdr.stun = victim.stun; vhdr.brk += a1.brk;  // 7244-7245 (if vhdr != null)
victim.hp -= a1.hp;                           // 7251   RAW, no 0.1, no tier
if (attacker.cau != null) attacker.hp -= 5;   // 7252-7255
```

No `effStr`, no guard coefficient, no `hsd`. Objects therefore take
`Attack.hp` **verbatim** — this is why `object-damage-values.csv` can be read
as an object's true HP loss per hit. **[CODE]+[DATA]**

## 5. Guard meter (`brk`) and breaking

- limit: `brkGuard = 180` (`World.as:427`)
- base (fully recovered) value: `spt.brk0` → `Obj.brk0` (`Obj.as:300/414`);
  across 38 humans: `0` ×26, `90` ×8, `120` ×2, `50` ×1, `190` ×1 **[DATA]**
- **recovery is flat: `brk--` per frame while `brk > brk0`**
  (`ObjH.as:7508-7511`) — no stance modifier **[CODE]**
- break condition, `AttackItemVictim` (`World.as:7806-7841`):

```
if (vhdr != null
    && !(vhdr.brk <= brkGuard && vhdr.brkin0 == 0
         || attacker.brkin0 > 0 && a2 != null && a2.brk > a1.brk))
{
   vhdr.ToActionGuard(C._breakguard / C._breakguard_sky);
   vhdr.stunAgi = C._nor;
   vhdr.ite = null;                       // 7840 — held object is DROPPED
   ...
}
```

- `brkin` / `brkin0` = guard-broken window; set to `brkStart = 120` frames
  on guarded death (`World.as:7582`) and on knockdown (`World.as:7583`),
  decremented 1/frame (`ObjH.as:7502-7505`). **[CODE]**
- guard-entry lockout: `world.clock > lastGuard + 5` (`ObjH.as:2178`);
  release lockout `lastGuard + 45` while holding a direction, `+15`
  otherwise (`ObjH.as:2595`). **[CODE]** — both are **frames**, not seconds.

## 6. Item durability

`AttackItemVictim` (`World.as:7644-7866`), on `victim.type == Spt.ITEM`:

- unguarded: `dura -= a1.hp` — `World.as:7682`
- guarded: `dura -= a1.hp * 0.1`-equivalent path at `World.as:7669/7673/7677/7693`
- `brk` also accrues into `vhdr.brk` (`World.as:7244`)
- blast-vs-blast: `ao.dura = 1` if `victimG == 0 && victim.ite_type != blast`
  else `0` — `World.as:6433-6446`
- `a1.brk >= brkNotGuardable (500)` forces `victimG = 0` — `World.as:6445`
- object-vs-object: `(ObjI).dura -= a1.hp / 2` — `World.as:6468`
- castle/mine/camp (`ite_type >= _itemType_castle`): `dura = 0` always —
  `World.as:6462-6465`

Object fields come from `ObjI.setAGProperties()` (`ObjI.as:147-177`):
`dura`/`dura0`/`duraD`, `weight`, `standable`, `reboundable`, `landBreak`,
`blastBreak`, `hitable`, `obstacle`. **[DATA]**

## 7. Knockback and fall

- `evx/evy/evz` at `World.as:6276-6278`, divided by `weight` (and
  `(weight+1)/2` for `vy`); `evy` forced to `0` on a guarded hit
  (`World.as:6461-6464`)
- `defVy = -38`, `defVy2 = -25` (`World.as:453/455`)
- `reboundable` + blast + human with `brkin0 <= 0` or super hit →
  `ReboundBlast()` (`World.as:6425-6431`)
- fall constants: `fallUpLim 240`, `fallhit1 60`, `fallhit2 120`,
  `fallhit3 180`, `allowBreakFall 170`, `noFallBeforeHit2 120`,
  `fallStrong 300`, `fallSuperAtk 500` (`World.as:431-451`)

## 8. Side channels

| effect | where | line |
|---|---|---|
| attacker self-damage when `cau != null` | `victim.hp -= a1.hp` path, `attacker.hp -= 5` | 7252-7260 |
| bat lifesteal (`sfxType == sfxTypeBat`) | `attacker.hp += mHp/500 * a1.hp/2` | 7414-7420 |
| exp | `GainExp(..., a1.hp)` or `a1.hp*0.1` guarded | 7426, 7577 |
| `ml.hpattack` counter | `+= a1.hp` / `+= a1.hp*0.1` | 7423, 7557 |
| hero protection (fall only) | `*0.6` | 7275/7286 |
| Sinan circle (`effect == effectSinanCircle`) | separate `hpDeducted` ladder `World.as:6829-6905`, `hp -=` at 6915 | — |

## 9. Constants index

| constant | value | line |
|---|---|---|
| `brkGuard` | 180 | `World.as:427` |
| `brkNotGuardable` | 500 | `World.as:429` |
| `fallStrong` | 300 | `World.as:431` |
| `fallSuperAtk` | 500 | `World.as:433` |
| `brkStart` / `brkStart2` / `brkStart3` | 120 / 180 / 150 | `World.as:435/437/439` |
| `fallUpLim` | 240 | `World.as:441` |
| `fallhit1/2/3` | 60 / 120 / 180 | `World.as:443/445/447` |
| `allowBreakFall` | 170 | `World.as:449` |
| `noFallBeforeHit2` | 120 | `World.as:451` |
| `defVy` / `defVy2` | −38 / −25 | `World.as:453/455` |
| guard HP coefficient | `0.1` literal | `World.as:7521` |
| full-damage tiers | 0.44 / 0.6 / 0.8 / 1.0 / 1.3 | `World.as:7325-7369` |
| `hsd` decay divisors | /8 /6 /4 /2 at 1500/450/320/220/120 | `World.as:7376-7401` |

## 10. Open items (in-game validation)

1. **[OPEN]** `0.44/0.6/0.8` classlevel tiers — do they apply outside
   story/battle modes? The ladder sits behind an `if` chain whose outer
   guard (`World.as:7320-7322`) is mode-dependent; confirm the tier used in
   a normal skirmish.
2. **[OPEN]** `hsd` decay — the `/8 /6 /4 /2` divisors are integer division
   on `int hpDeducted`; verify whether the ramp is felt as "later hits do
   less" in practice (it is applied *after* the tier, so a 30-damage hit at
   `hsd > 450` becomes 3).
3. **[OPEN]** `victimG = 1` when `a2 != null` — is `a2` ever non-null for a
   human victim in a real match, or only in scripted/super situations? If
   `a2` is always `null`, the whole `brk_to_add` classlevel ladder
   (`World.as:7478-7496`) is dead in play.
4. **[OPEN]** whirlwind body-box shield `g0 = g1 = 0.8` — confirm Drew takes
   10 % damage while rotating (predicted) vs. full damage.
5. **[OPEN]** walking/running guard penalty (`+20`/`+40` `brk_to_add`) —
   confirm it is felt: guard breaks much faster if you backpedal.
6. **[OPEN]** `brk0 = 0` for 26 of 38 humans means their guard meter only
   ever *rises*; verify the meter HUD (if any) shows 0..180 for those
   characters rather than a standing reserve.
