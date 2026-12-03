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
| `2a729849…` | `evidence_vt08_oneplayer.png` | VS Mode dialog: **"There is 1 player only."** (1-player start refused) |
| `b7f18305…` | `evidence_vt08_oneteam.png` | VS Mode dialog: **"There is 1 team only. Need at least 2 teams to start a game."** (1-team start refused) |
| `8e0dc5f2…` (md5) | `vt03_gameset.png` | Game Setting with **Difficulty = Easy** selected |
| `f1679c63…` (md5) | `vt03_ingame.png` | VS Easy match **started** (P1 vs P3); superseded by RT-12 full run |
| `0e44ca09…` | `vt03_result_banner.png` | **Result banner after Continue:** `Team 4 win! (VS Mode Easy)` (960×540, 228809 B, md5 `10688da5438ba5fd789baf89de12fd14`, capture `2026-12-03T06:42:29Z`) |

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

### RT-3 — Whirlwind 20 MP cost — **STATIC-ONLY (source-confirmed); positive runtime path INCONCLUSIVE**

*Claim:* `ObjH.as:2617-2619` (`CheckRotate`) deducts 20 MP on entry;
`ObjH.as:4224/4235` (`A_rotate`) deducts 20 MP on each continuation branch.
Drew's `RUN_CATCH` `a_keyTgr` data independently specifies `mp:20 →
_CAT_ROTATE`. The cost is therefore established by PC code and data; it does
not depend on a pixel-width estimate.

*What was achieved:*

* **Negative control — RUNTIME-PASS.** Drew (the *only* sprite of 38 that has
  `_rotate`, see `../character-equivalence-coverage.csv` EC-06) standing with
  **no item and no catch**, holding `g` (KP_Add) for **3.0 s**:
  MP bar **68 px → 68 px, unchanged**. This is the runtime confirmation of the
  `agi == C._nor` guard at `ObjH.as:2609` — rotate is *not* reachable for Drew
  while empty-handed, even though his `_rotate` action exists.
  *Evidence:* `mp_a.png` (before), `mp_b.png` (after).

* **Source result — CODE-CONFIRMED / STATIC-ONLY.** `CheckRotate` deducts
  20 MP on entry (`ObjH.as:2617-2619`); each `A_rotate` continuation branch
  deducts 20 MP (`ObjH.as:4224/4235`). Drew's `RUN_CATCH` trigger specifies
  `mp:20 → _CAT_ROTATE`. This establishes the exact code-level cost without
  HUD calibration or a live positive trial.
* **Positive runtime execution — INCONCLUSIVE.** RT-3a and RT-3b did not
  reach the pickup/catch preconditions and did not produce a live MP
  deduction. This does not contradict or weaken the source-backed cost.

*Status:* **20 MP entry and continuation costs are `STATIC-ONLY` / code-confirmed.**
The positive live execution path remains `INCONCLUSIVE`; the empty-handed
negative control remains `RUNTIME-PASS`.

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

### RT-8b — VS Mode start validation dialogs — **RUNTIME-PASS**

*Claim:* VS Mode refuses to start with fewer than 2 players or fewer than 2
teams (`Global` VS-setup validation strings).

*Method:* keyboard-only VS setup (Space activates buttons; **Space is also
P2's RemoveChar** — `keysB[32]=5` — so tests requiring Space use **P1+P3**,
whose key arrays do not contain 32). Dialogs dismissed with Return.

*Observation:*

1. **1-player start** → dialog **"There is 1 player only."**
   *Evidence:* `evidence_vt08_oneplayer.png`
   SHA-256 `2a729849c31032323d5b0019066537ff50d84cacb296a807dcd9ece3fdc22a7e`
   (md5 `41ca71c9cfbea3b3cccc8bed17092df5`).
2. **1-team start** (P1+P3 both on Team 1) → dialog
   **"There is 1 team only. Need at least 2 teams to start a game."**
   *Evidence:* `evidence_vt08_oneteam.png`
   SHA-256 `b7f18305f8bac5a7696b67f4e4b36188f95d991967eacf864dc132c2a959fe43`
   (md5 `abb949f213f1a71152c0c7f027d630da`).

*Status:* `RUNTIME-PASS` — constrains any automated VS bench.

### RT-10 — Roster selection reaches a live match with a chosen character — **RUNTIME-PASS**

*Observation:* the flow title → Try the game → VS Mode → join → Game Setting →
`Start Fight` produces a live match with the selected fighter under P1 control,
HP/MP bars rendered, stage props (`wood` logs) and a resting Triceratops present.

*Evidence:* `rt_00_title.png`, `rt_01_after_try.png`, `rt_02_mode.png`,
`rt_06_next.png`, `root_after.png`.

### RT-11 — VS Easy match started; result banner **not** captured (first attempt) — **RUNTIME-ATTEMPTED**

*Claim under test (VT-03):* the VS difficulty selector maps onto `Global.diff`;
expected banner format from source `World.as:4374` is `Team N win! (VS Mode
Easy)` when `diff == 3`.

*What was achieved (first attempt):*

* Game Setting opened with **Difficulty = Easy** already selected
  (`vt03_gameset.png`, md5 `8e0dc5f2d3fbe33f52002df3ffb1111e`).
* `Start Fight` produced a live VS match, P1 vs P3
  (`vt03_ingame.png`, md5 `f1679c63e500c08b0f3d94416bd03e8c`).
* Long engagement loop (keyboard-only, two human-controlled fighters pinned at
  the map edge) never produced a KO or result banner before the controlled
  timebox. No banner string was observed.

*Status:* `RUNTIME-ATTEMPTED` for this attempt only. Superseded by **RT-12**,
which completed a VS Easy match and captured the banner. An earlier draft of
`runtime-feasibility.md` / `phase-2-audit-errata.md` /
`manual-test-protocol.md` cited an unlogged `"Team 4 win! (VS Mode Easy)"`
observation **before any digest existed** — **retracted** at the time; RT-12 is
a new, independent capture with a recorded SHA-256 and does not restore that
retracted claim without evidence.

### RT-12 — VS Easy result banner captured — **RUNTIME-PASS**

*Claim under test (VT-03):* selecting **Difficulty = Easy** in Game Setting
maps onto `Global.diff` and the end-of-match banner names that difficulty
(`World.as:4374`).

*Method (controlled, one match):* Wine 10.0 + Xvfb `:99`, unmodified
`HFv0.7+.exe` (SHA-256 `84df45225ccb8ee7fe1f63fe084f025c3aa47fe3bbf03cdf37049ab1e5eff92f`),
keyboard-only via `xdotool key --window $WID`. Flow: title → Try the game →
START GAME → VS Mode → join **Player 1 (Team 1)** + **Com (Team 4, Lucas)** →
Game Setting **Easy**, Dinosaurs off → Start Fight → match ends (P1 Die;
Com Lucas Hero Kill 1) → **Continue** reveals the question canvas banner.
Window WID `8388609` (960×540). Capture `2026-12-03T06:42:29Z`.

*Observation:* banner title text (OCR + visual):

```
Team 4 win! (VS Mode Easy)
Play again (Enter) Quit to Game Menu (Esc)
```

Team 4 (Com) won; difficulty token is **Easy** as selected. Source path:
`World.as:4374` builds `winMan + " win" + " (" + vsMode/battleMode + " " +
difficultyWord + ")"` where `Global.diff == 3 → easy_text`.

*Difficulty mapping (source, this run):* `Page/GameSettingMenu.as` Easy button
calls `SetDiff(3)` → `Global.diff = 3` (Normal=2, Hard=1, Crazy=0;
`UpdateUI_diff` highlights Easy for `diff` not in {0,1,2}). Default
`Data/Global.as:179` is also `diff = 3`. **Easy is `Global.diff == 3`, not
`diff <= 1`.** The old VT-03 parenthetical “`diff<=1` branches reachable via
Easy” is incorrect for this selector; `diff <= 1` damage-tier branches
(`World.as:7321/7352`) correspond to Hard/Crazy, not Easy. VT-03 PASS is for
the banner/selector reachability claim only.

*Evidence:* `vt03_result_banner.png` (same bytes as `end_after_cont.png`)
SHA-256 `0e44ca092acbfc7640763f464178554638e4d04a7f2eec0c0e75a32c2a4ab528`,
md5 `10688da5438ba5fd789baf89de12fd14`, 228809 B, PNG 960×540.
Screenshots remain ephemeral under `/tmp/opencode/shots/` (not committed).

*Status:* `RUNTIME-PASS` — VT-03 upgraded in `../validation-matrix.csv` to
RT-12. Prior RT-11 attempt and the historical unlogged-banner retraction are
left intact above.

---

## VT rows exercised at runtime

| VT | Status here | Note |
| --- | --- | --- |
| VT-01 default keys | `RUNTIME-PASS` | = RT-1 |
| VT-02 roster / join | `RUNTIME-PASS` | = RT-2 |
| VT-03 difficulty gate (banner) | `RUNTIME-PASS` | = RT-12 — banner `Team 4 win! (VS Mode Easy)`; Easy=`diff==3` |
| VT-04 bars observable | `RUNTIME-PASS` | = RT-4 |
| VT-05 difficulty selector UI | `RUNTIME-PASS` | = RT-5 |
| VT-06 hotkeys | `RUNTIME-PASS` | = RT-6 |
| VT-07 ads | `RUNTIME-PASS` | = RT-7 |
| VT-08 mode constraints | `RUNTIME-PASS` | = RT-8b, both dialogs + SHA-256 |
| VT-09 passive human P2 | `RUNTIME-PASS` | = RT-9 |
| VT-10 Whirlwind cost (source) | `STATIC-ONLY` | 20 MP on entry and each continuation; code/data-confirmed |
| VT-10 positive execution | `INCONCLUSIVE` | No live positive trigger reached in RT-3a/RT-3b; not a cost-verification requirement |
| VT-11 pickup mechanism (source) | `STATIC-ONLY` | Input, geometry gate and `_hea` transition traced in PC source |
| VT-11 positive pickup observation | `INCONCLUSIVE` | RT-3a six attempts; `wood` standOn/body-box geometry prevented a decisive observation |
| VT-12 catch → rotate | `INCONCLUSIVE` | = RT-3b |
| all other VT rows | unchanged | see `../validation-matrix.csv` |

`../validation-matrix.csv` has **not** been edited to upgrade any row on the
strength of the two `INCONCLUSIVE` routes. Only VT-03 was upgraded (RT-12);
all other statuses stand as listed above.

---

## Limitations recorded honestly

1. **No numeric gauges.** HP/MP are shown as bars (68 px at full scale), not
   numeric text. The Whirlwind MP cost does not need HUD conversion: the PC
   source/data directly establish 20 MP on entry and each continuation. No
   positive live activation was captured.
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

## B2 follow-up — 2026-12-03 (no evidence upgrade)

GitHub Actions run [47069114844](https://github.com/Jackie-SDX/SnapDragon/actions/runs/47069114844)
did not produce a positive Whirlwind observation. The gameplay attempt never
reached the catch-to-Whirlwind trigger, started a second match, and then stalled
with no agent output from 10:53:13 UTC until the controller stopped it at
14:14:00 UTC. No MP measurement, screenshot digest, or research commit resulted.
This operational failure does not change the source-backed 20 MP finding or
the preserved RT-3 negative control. No further runtime attempt is planned.
