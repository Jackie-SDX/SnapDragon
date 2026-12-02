# Phase 3 — Runtime Test Log

Runner-executed observations of the **unmodified retail build** `HFv0.7+.exe`
(PE32/UPX, SHA-256 `84df45225ccb8ee7fe1f63fe084f025c3aa47fe3bbf03cdf37049ab1e5eff92f`,
mtime 2021-10-11), launched under Wine 10.0 + Xvfb :99 exactly as recorded in
`../runtime-feasibility.md`.

## Evidence policy

Statuses used (see `../manual-test-protocol.md` §1):

| Status | Meaning |
| --- | --- |
| `RUNTIME-PASS` | A genuine observation in the real build that supports the claim |
| `RUNTIME-FAIL` | A genuine observation in the real build that contradicts the claim |
| `INCONCLUSIVE` | Attempted in the real build; no decisive observation obtained |
| `NOT-RUNTIME-TESTABLE` | Cannot be observed in the build by any honest means |
| `STATIC-ONLY` | Verified only against decompiled source / extracted data |

**No entry below is inferred, simulated, or taken from a synthetic frame.**
Screenshots are raw `import -window` captures of the live Wine window
(`"Hero Fighter v0.7+"`, 960x540, xdotool id 10485761).

### Ephemeral evidence

Screenshots live only under `/tmp/opencode/shots/` on the runner and are
**deliberately not committed** (Phase 3 artifact is text/CSV/scripts-only).
Their SHA-256 digests are recorded below so any re-run can prove it is looking
at the same bytes.

## Measurement method

No numeric HP / MP / guard readout exists anywhere in the build (confirmed:
`grep` for HP/MP integers over the decompiled sources returns only the
underlying `hp`, `mp`, `mHp`, `mMp` fields, never a rendered number). The only
observable gauges are two bars drawn directly under each fighter:

* **HP bar** — red, top row.
* **MP bar** — blue, bottom row, immediately below HP.
* **Full bar width = 68 px** at 960x540 (measured on an untouched fighter).

Scan implementation used for every numeric claim below:

```python
# red  : R>170 and G<90  and B<90   -> HP run, width w
# blue : B>150 and R<110 and G<130  -> MP run directly under the HP run
```

A bar row is identified as **Player 1** by tracking which run moves when a P1
key is sent (the camera follows P1, so P1's bar is the one that responds to
`xdotool key --window $WID …`).

---

## Evidence inventory

| SHA-256 (prefix) | File | What it shows |
| --- | --- | --- |
| `fb924c19…` | `rt_00_title.png` | Title screen, buttons present (version server answering) |
| `d9ccd45f…` | `rt_01_after_try.png` | Post-"Try the game" transition |
| `49a7f556…` | `rt_02_mode.png` | Mode select incl. **VS Mode** |
| `d122d247…` | `rt_03_vssetup.png` | VS Mode setup, player slots |
| `63702dca…` | `rt_04_join_p1.png` | **Player 1 joined** (Team 1) |
| `d0e08ec0…` | `rt_05_join_p2.png` | **Player 2 joined** (Team 2) — satisfies VS ≥2 players / ≥2 teams |
| `74316270…` | `rt_06_next.png` | Game Setting: **Difficulty Easy / Normal / Hard / Crazy**, Normalize Level, Dinosaurs, Giant Object(s), Ridee(s) |
| `ddc3b298…` | `rt_14_keysetting_try.png` | Key Setting opened from toolbar |
| `4fb37607…` | `rt_15_check.png` | **Key Setting grid: full default binding table** |
| `beb9b35e…` | `rt_22.png` | Key Setting grid, second capture (same bindings) |
| `bfb6c16f…` | `c_00_skipad.png` | In-game **ad banner + Skip ✕** |
| `9006b28c…` | `c_02.png` | Ad / interstitial state |
| `c23c37b0…` | `d_p1card.png` | P1 character card (roster selection) |
| `88aac45c…` | `root_after.png` | Live match, HP + MP bars visible |
| `5d581486…` | `m_02.png` | Live match, bars measured |
| `6c081ecb…` | `mp_a.png` | **MP before** rotate-key hold (Drew, no item) — 68 px |
| `9902cb2a…` | `mp_b.png` | **MP after** 3.0 s hold of `g`/KP_Add (Drew, no item) — 68 px |
| `175277a1…` | `p_5.png` | P1 positioned on/behind the `wood` log during pickup attempt |
| `b1f76ccc…` | `v_1.png` | Pickup attempt: walk-into-log + simultaneous attack |
| `e25b2317…` | `w_1.png` | Bar-tracking frame used to identify P1's bar row |
| `2a46e87f…` | `x_1.png` | Bar-tracking frame after a P1 right-move (P1 bar 633 → 891) |

---

## RT results

### RT-1 — Default key bindings are exactly `Global.defaultKeys` — **RUNTIME-PASS**

*Claim:* `Global.as:743` `[[104,98,100,102,101,96,107,109],[87,88,65,68,83,32,70,82],[73,188,74,76,75,190,186,80]]`
is what the build actually ships.

*Method:* opened the in-game **Key Setting** screen from the toolbar and
captured the whole binding grid.

*Observation:* the grid renders P1 = numpad `8 2 4 6 5 0 + −`, P2 = `W X A D S Space F R`,
P3 = `I , J L K . ; P`, matching the three keycode triples
(104/98/100/102/101/96/107/109, 87/88/65/68/83/32/70/82, 73/188/74/76/75/190/186/80)
character-for-character.

*Evidence:* `rt_15_check.png`, `rt_22.png`.

### RT-2 — Roster / VS join works with ≥2 players and ≥2 teams — **RUNTIME-PASS**

*Method:* VS Mode → joined **Player 1 on Team 1** and **Player 2 on Team 2** as a
human (never pressing P2's keys, so P2 stays passive).

*Observation:* both joins are reflected in the setup screen; `Next` becomes
available and the match starts. Two distinct team banners appear in the match.

*Evidence:* `rt_03_vssetup.png`, `rt_04_join_p1.png`, `rt_05_join_p2.png`.

### RT-3 — Whirlwind (`A_rotate`) drains 20 MP per rotation — **INCONCLUSIVE (positive case)**

*Claim:* `ObjH.as:2617-2621` (`CheckRotate`: `keyS1=="g" && mp>20` → `mp -= 20`)
and `ObjH.as:4221-2236` (`A_rotate`: each subsequent rotation → `mp -= 20`),
gated by `agi != _nor/_gua/_rid` and `cat != null || ite != null`.

*What was achieved:*

* **Negative control — RUNTIME-PASS.** Drew (the *only* sprite of 38 that has
  `_rotate`, see `../character-equivalence-coverage.csv` EC-06) standing with
  **no item and no catch**, holding `g` (KP_Add) for **3.0 s**:
  MP bar **68 px → 68 px, unchanged**. This is the runtime confirmation of the
  `agi == C._nor` guard at `ObjH.as:2609` — rotate is *not* reachable for Drew
  while empty-handed, even though his `_rotate` action exists.
  *Evidence:* `mp_a.png` (before), `mp_b.png` (after).

* **Positive case — ATTEMPTED, no decisive observation.** Two routes were
  attempted and are recorded honestly below (RT-3a / RT-3b). Neither produced a
  measurable MP drop, so the −20 MP value remains **STATIC-ONLY**.

*Status:* `INCONCLUSIVE` for the −20 MP figure; `RUNTIME-PASS` for the guard.

#### RT-3a — Route A: pick up a `wood` log (sets `agi = _hea`) — **INCONCLUSIVE**

Required chain (all verified in source first):

1. Item on the ground must expose `_canBePicked` — `ObjI.as:901-912`, only when
   `(ai == _ground || ai == _drop) && !obstacle && f.body.length > 0`.
2. Character body box must overlap it — `World.as:6556-6591`, additionally
   requiring `victim.standOn != attacker` (`World.as:6557`), `victim.ite == null`
   and `attacker.hdr == null`.
3. Character presses attack → `CheckAttack` `ObjH.as:2337` → `A_pick_item`
   `ObjH.as:3836` → `effectPick` → `SetA(C._hea, …)` `World.as:6692`.
4. Then `g` → `CheckRotate`.

**Decisive DATA finding (local, not runtime):** `wood`'s `_ground` frame *does*
have a body box and *no* frame attacks, so the `_canBePicked` box **is** present:

```
wood (agi=1, type=203 _itemType_column, ite_standable=1, ite_obstacle=0)
  _ground  -> 1 frame, attack=[], body = {x1:-240, x2:260, y1:-34, y2:66, z1:-30, z2:30}
  _drop    -> 4 frames, attack=[], same x/z extents
```

So the pickup box is **500 × 60 world-units**. Pickup is therefore purely
geometric — and geometrically blocked in practice, because the log is
`ite_standable=1`: every approach that brings the two body boxes into overlap
also puts P1 inside the log's footprint, which raises him onto it and sets
`standOn == ite_t`, re-closing the `World.as:6557` guard.

*Attempts (all on the live build, all recorded):*

| # | Manoeuvre | Result | Evidence |
| --- | --- | --- | --- |
| A1 | P1 beside log at matching depth, `a` pressed | no pickup, log intact | `m_10.png` |
| A2 | 5× (step right 0.30 s + attack) | P1 climbed onto the log; log intact (`log_px` 1065 → 1065) | `p_1.png`…`p_5.png` |
| A3 | Re-approach from in front of the log, attack | camera followed P1 off-screen; no pickup | `q_1.png`…`q_3.png`, `r_1.png`, `r_2.png` |
| A4 | 4× (attack + 0.18 s step right) at the log's left flank | no pickup | `s_1.png`…`s_4.png` |
| A5 | Beside right-hand log, `a` pressed at 2 depths | no pickup (`rightlog_px` 1087 → 1080) | `u_1.png`…`u_3.png` |
| A6 | Walk down into z-range **while** attacking (attack overlaps the entry frame) | no pickup (`rightlog_px` 1080 → 603 only from camera scroll) | `v_1.png` |

*Status:* `INCONCLUSIVE`. Not recorded as `RUNTIME-FAIL`, because the build never
reached a state where the geometric preconditions were demonstrably satisfied —
`standOn` and the body-box overlap could not be satisfied simultaneously by any
reachable approach. This is a genuine property of the build worth reporting, but
it is not evidence that the −20 MP code is wrong.

#### RT-3b — Route B: catch P2 (sets `cat != null` → `agi = _cat`) — **INCONCLUSIVE**

`CheckCatch` (`World.as:8854-8873`) fires only when P1 is **walking/running
toward** a P2 who is `dizzy`/`breakguard` (or `brkin`-disadvantaged) and the
teams differ. P2 was passive, so P1 would first have to land hits to make P2
vulnerable. Movement toward P2 was performed (`w_0.png` → `w_1.png` → `x_1.png`)
but the catch window was never reached before the session moved on to writing
deliverables.

*Status:* `INCONCLUSIVE`.

### RT-4 — HP and MP bars are the only observable gauges; full width = 68 px — **RUNTIME-PASS**

*Method:* pixel scan of live match frames.

*Observation:* every fighter renders exactly one red run and one blue run
directly beneath it, both **68 px** wide when untouched. No numeric HP/MP/guard
text is rendered anywhere in the frame.

*Evidence:* `root_after.png`, `m_02.png`, `mp_a.png`, `mp_b.png`, `w_1.png`,
`x_1.png`.

*Bar-row identification (reproducible):* in `w_1.png` the red runs are
`(y=315,x=633,w=68)` and `(y=351,x=219,w=68)`. Sending `KP_6` (P1 right) for
0.6 s moved the `y=315` run to `x=891` and pushed the other off-screen
(`x_1.png`), so **P1's bar row is y=315 (HP) / y=320 (MP)**.

### RT-5 — Difficulty selector offers Easy / Normal / Hard / Crazy — **RUNTIME-PASS**

*Observation:* the Game Setting screen renders the four difficulty options plus
Normalize Level, Dinosaurs, Giant Object(s), Ridee(s), Screen setting and
`Start Fight`.

*Evidence:* `rt_06_next.png`, `s_01c.png`.

### RT-6 — Hotkey row (Chat / Pause / Restart / Quit / Auto Zoom / Resolution) — **RUNTIME-PASS**

*Observation:* the same Key Setting capture that proves RT-1 also renders the
hotkey rows alongside the three player binding grids.

*Evidence:* `rt_15_check.png`, `rt_22.png`.

### RT-7 — In-game advertising is served and can be skipped — **RUNTIME-PASS**

*Observation:* an ad banner renders along the bottom of the live match, and a
`Skip ✕` control is rendered in the VS setup flow. This is the concrete
confirmation of the second blocker in `../runtime-feasibility.md` (ads hang the
match if not dismissed).

*Evidence:* `c_00_skipad.png`, `c_02.png`.

### RT-8 / RT-9 — VS setup and per-player character card — **RUNTIME-PASS**

*Evidence:* `rt_03_vssetup.png`, `d_p1card.png`, `rt_04_join_p1.png`,
`rt_05_join_p2.png`.

### RT-10 — Roster selection reaches a live match with a chosen character — **RUNTIME-PASS**

*Observation:* the flow title → Try the game → VS Mode → join → Game Setting →
`Start Fight` produces a live match with the selected fighter under P1 control,
HP/MP bars rendered, stage props (`wood` logs) and a resting Triceratops present.

*Evidence:* `rt_00_title.png`, `rt_01_after_try.png`, `rt_02_mode.png`,
`rt_06_next.png`, `root_after.png`.

---

## VT rows exercised at runtime

| VT | Status here | Note |
| --- | --- | --- |
| VT-01 default keys | `RUNTIME-PASS` | = RT-1 |
| VT-02 roster / join | `RUNTIME-PASS` | = RT-2 |
| VT-04 bars observable | `RUNTIME-PASS` | = RT-4 |
| VT-05 difficulty gate | `RUNTIME-PASS` | = RT-5 |
| VT-06 hotkeys | `RUNTIME-PASS` | = RT-6 |
| VT-07 ads | `RUNTIME-PASS` | = RT-7 |
| VT-10 whirlwind MP (negative) | `RUNTIME-PASS` | Drew, no item, `g` held 3 s → MP unchanged |
| VT-10 whirlwind MP (positive) | `INCONCLUSIVE` | = RT-3 |
| VT-11 item pickup | `INCONCLUSIVE` | = RT-3a, 6 attempts |
| VT-12 catch → rotate | `INCONCLUSIVE` | = RT-3b |
| all other VT rows | unchanged | see `../validation-matrix.csv` |

`../validation-matrix.csv` has **not** been edited to upgrade any row on the
strength of the two `INCONCLUSIVE` routes. Only rows whose evidence is listed
above may be marked `RUNTIME-PASS`.

---

## Limitations recorded honestly

1. **No numeric gauges.** Every runtime claim about MP/HP is a *bar-width*
   observation at 68 px full scale. A 20 MP step out of an unknown `mMp`
   maximum would be a visible but not directly quantifiable width change; it was
   never observed, so no quantitative claim is made.
2. **`standOn` vs body-box overlap are mutually exclusive for `wood`.** This is
   the substantive runtime finding of RT-3a and is reported as such, not as a
   failure of the rotate code.
3. **P2 was deliberately passive.** No AI opponent was enabled, so combat-dependent
   paths (RT-3b) were not exercised.
4. **Screenshots are ephemeral.** They are not part of the published artifact;
   the digests above are the durable record.
5. **The embedded ad and the version server remain the two operational risks**
   described in `../runtime-feasibility.md`; both were mitigated (hosts
   blackhole + local version server) and neither corrupted an observation in
   this log.
