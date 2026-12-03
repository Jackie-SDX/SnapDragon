# Manual test protocol — for the user's own session

**Phase:** 3 · **Date:** 2026-12-02
**Audience:** you, at a normal Windows PC (or any machine that runs the
official `HFv0.7+.exe`), with a keyboard.
**Purpose:** confirm or falsify the numeric claims that a headless runner
cannot read precisely, using nothing but the shipped HUD and two controlled
runs per claim.

Record every line in [`manual-results-template.md`](manual-results-template.md).

---

## 0. Rules (same standard the runner used)

1. **Real build only.** `HFv0.7+.exe`, SHA-256
   `84df45225ccb8ee7fe1f63fe084f025c3aa47fe3bbf03cdf37049ab1e5eff92f`.
   Do not patch, recompile, inject, or mod it. Do not use HFX, a Flash
   projector, an emulator, or a community re-release for these tests.
2. **One variable per trial.** Every pair of runs differs in exactly one thing.
3. **No number you cannot see.** The HUD has HP/MP **bars**, not numbers.
   Either (a) count bar pixels, or (b) report *direction and rough magnitude*
   from two runs. Never write down an integer you did not observe.
4. **Three repeats minimum** for any numeric claim; restart between repeats
   with `Shift+R`.
5. **If it fails, write down that it failed.** A null or "no" result is a
   result.

### Measurement method for bars

The HP bar is red and the MP bar is blue, drawn directly under each fighter,
inside the 960×540 game window.

1. Take a screenshot at a known moment (e.g. `Win+PrtScn`, or the game's own
   screenshot key if you have one).
2. Open it in any image tool, select the bar, and read the **filled width in
   pixels**. Two samples per measurement: one just before the event, one just
   after.
3. Do the same on a frame where the bar is full, to get `W_full`.
4. `value ≈ pool × W_after / W_full`.

For a 150 MP pool over ~68 px, one pixel ≈ 2.2 MP — enough to tell a **20 MP**
charge (≈9 px) from a **40 MP** charge (≈18 px), not enough to read an exact
integer. Say so in the results file.

---

## 1. Setup (5 minutes)

| step | action |
|---|---|
| 1 | Verify the exe hash (PowerShell: `Get-FileHash .\HFv0.7+.exe -Algorithm SHA256`) matches the value in rule 1. |
| 2 | Launch `HFv0.7+.exe` normally. If it hangs on **"Connecting. Please wait..."** the 2012 version server is gone — see §6. |
| 3 | On the title screen click **Try the game (without Login)**. |
| 4 | On the main menu note which buttons are present (they are the gates for later tests). |

---

## 2. T1 — Key bindings (2 min, no combat)

**Claim under test:** P1 = numpad `8 2 4 6 5 0 + −`, P2 = `W X A D S Space F R`,
P3 = `I , J L K . ; P` (`Global.defaultKeys`, `Data/Global.as:743`).

1. Start any mode, open **Key Setting** (main menu → Key Setting).
2. Read the three rows and write them verbatim into the results template.

**Pass** if the rendered rows match the arrays above. **Fail** otherwise —
record exactly what you saw.

---

## 3. T2 — Roster is 20 (3 min)

**Claim under test:** exactly 20 selectable characters, in
`charListOrder` order: lucas, drew, shawn, jenny, jason, gordon, taylor, legge,
eason, vivian, yaga, leo, giggs, titto, sinan, iczzy, heater, raye, eason0,
livermore.

**Phase 3.1 note:** object-interaction coverage needs **7** playable-class
samples — Lucas, Eason, Gordon, Legge, Raye, **Sinan**, Drew
(`character-equivalence-coverage.csv`). If you only run T2 above, still note
whether Sinan and Vivian appear in the select list (they are EC-07; the
original Phase 3 CSV omitted them).

1. Go to character select.
2. Cycle **right** through the whole list and count. Write down every name in
   order and the total.

**Pass** if the count is 20 and the order matches. Anything else is a fail —
note it prominently.

---

## 4. T3 — Whirlwind MP (15 min, the main event)

**Claim under test:** whirlwind entry costs **20 MP**, each continuation costs
**20 MP**, three rotations total = **60 MP** (`ObjH.as:2617-2619`, `4224`,
`4235`; `rotateC0=1`, `rotateCmin=-1`).

**Setup:** VS Mode, 2 players, 2 teams. Join **Player 2 as a human** on the
opposite team and **never touch its keys** — a passive opponent gives you all
the time you need. Pick **Drew** for P1. Uncheck *Dinosaurs*. Note the
difficulty shown (see T5).

**Trials:**

| trial | what you do | what you record |
|---|---|---|
| T3-a | Stand still, no item. Hold the whirlwind key (`+` on the numpad) for 1 s. | MP bar width before, during, after. Did anything happen? |
| T3-b | Pick up a rock or `wood` (walk onto it, press attack). Then hold `+` for 1 s. | MP width before entry, after entry, after rotation 1, 2, 3 |
| T3-c | Repeat T3-b after `Shift+R` restart. | same |
| T3-d | Repeat T3-b a third time after `Shift+R`. | same |

**Expected:**

- T3-a: **no whirlwind** (Drew standing empty-handed in `_nor` cannot enter —
  `CheckRotate` bails at `ObjH.as:2609`). MP unchanged.
- T3-b/c/d: entry fires once. MP drops by roughly **one 20 MP step**, then a
  second step, then a third, then the spin ends. Total ≈ 3 steps.

**Fail conditions:** whirlwind starts with no item (falsifies the entry gate);
only **one** MP step ever occurs (falsifies `rotateC0`/`rotateCmin`); more than
three steps (falsifies the counter); MP drops **twice on the initial press**
(falsifies the no-double-charge retraction — see T3-e).

**T3-e (double-charge check):** with an item held and full MP, press `+`
**once, briefly**, and release. Record the MP drop for that single press. Two
distinct drops on one press = the Phase 2 claim was right and our retraction
is wrong. One drop = retraction confirmed.

---

## 5. T4 — Guard 10 % vs raw HP (15 min)

**Claim under test:** a guarding fighter takes `floor(a1.hp × 0.1 × effStr)`;
an unguarded fighter takes raw `a1.hp` (`World.as:7521` vs `7251`).

**Problem:** no numeric HP on the HUD. So use a **small-pool** character if you
can identify one, and measure by bar pixels.

**Trials (pair differs only in guard state):**

| trial | what you do |
|---|---|
| T4-a | P1 stands still, **not** guarding. P2 lands a clean hit. Measure P1's HP bar before/after. |
| T4-b | Identical, but P1 holds guard (`+`) through the hit. Measure HP bar before/after. |

Repeat three times each. **Record the pixel deltas.**

**Expected:** T4-b delta is **much smaller** than T4-a — roughly an order of
magnitude if the pool is small enough to resolve.

**Also record:** whether the guard **broke** on the hit (a break plays a
distinct animation and drops the held object). If it broke, the guarded
number you read is the *pre-break* value — note it, do not use it.

---

## 6. T5 — Difficulty gate (5 min)

**Claim under test:** the VS difficulty selector maps onto `Global.diff`, and
the result banner names the difficulty that was selected
(`World.as:4374`).

**Source mapping (GameSettingMenu):** Easy → `SetDiff(3)`, Normal → `2`,
Hard → `1`, Crazy → `0`. Easy is therefore `Global.diff == 3`, **not**
`diff <= 1`. Default `Data/Global.as:179` is also `diff = 3`.

1. In VS setup / Game Setting, cycle **Difficulty** and write down every option
   you see.
2. Start a match on **Easy**, play to the end, and write down the **result
   banner verbatim**. The runner completed this (log **RT-12**): observed
   `Team 4 win! (VS Mode Easy)` with PNG SHA-256
   `0e44ca092acbfc7640763f464178554638e4d04a7f2eec0c0e75a32c2a4ab528`.
   An earlier unlogged claim of that string was retracted (RT-11 history);
   RT-12 is the first digest-backed capture. In trial mode the banner is on
   `question_canvas` and needs **Continue** after the match ends.
3. Repeat on **Crazy** and record that banner (optional; not required for VT-03).

**Pass** if the banner names the difficulty you chose. That confirms the
selector reaches the mode variable; it does **not** prove any coefficient.
Note: `Global.diff <= 1` damage-tier branches (`World.as:7321/7352`) open on
**Hard/Crazy**, not on Easy.

---

## 7. T6 — Object behaviour (20 min)

**Claim under test:** `wood` is a **column** (203), `rock` and `iceLand` are
**heavy** (202), and `iceLand` is unusual (`dura = 1`, `obstacle = 1`).

For each of `wood`, `rock`, `iceLand` (spawn them via the mode's object
setting, or find them on the stage):

| observation | record |
|---|---|
| Can you pick it up with attack? | yes / no |
| Does it break in one hit? | yes / no (expect: `iceLand` yes, `rock`/`wood` no) |
| Can you stand on it? | yes / no (expect: `wood` yes, `iceLand` no) |
| Does it block movement? | yes / no |

**Note:** `ite_hitable = 0` on flags means a flag may simply not react to
hits. Record that as the result; it is not a failure.

---

## 8. T7 — Potion and structure paths (10 min, if reachable)

**Claim under test:** four potion signatures exist
(`potion_red` dura 150, `potion_blue` 300, `potion_puppet` 1,
`potion_puppet_hp` 150) and mission structures take the `diff`-scaled damage
path (`World.as:7669/7673/7677`, only when `bt_team >= 0`).

1. Collect each potion you can find; record what it does.
2. If a battle mode with castle/goldmine/camp is available, attack one on
   **Easy** and on **Crazy** and record whether it takes visibly different
   damage.

If a structure is not reachable in the mode you have, write
`NOT REACHABLE` — do not guess.

---

## 9. T8 — Negative control (5 min)

**Claim under test:** the game has no numeric HP/MP/guard readout anywhere.

1. Open every screen you can find (title, settings, in-game HUD, pause
   `Shift+P`, results).
2. Record whether **any** screen shows a number next to a health/MP/guard bar.

**Expected:** none. If you find one, it changes what the whole protocol can
claim — report it immediately.

---

## 10. What to send back

Fill in [`manual-results-template.md`](manual-results-template.md) and attach
screenshots for T1, T2, T3-b and T4. That is the entire deliverable.

**Do not** summarise into prose first — the template is the record.

---

## Appendix — hazards the runner already hit

| hazard | symptom | what to do |
|---|---|---|
| Dead version server | Title stuck on `Connecting. Please wait...` | See §11 below |
| Embedded ad | Match freezes; window stops repainting | Close and relaunch; avoid Story mode; the runner's workaround was host blackholing |
| AI opponent | Idle P1 dies in 30–60 s | Join **Player 2 as human** and leave it alone |
| `pkill -f` | Your own shell dies | Not applicable on Windows; listed because it cost the runner two attempts |
| Sound card missing | ALSA errors in logs | Harmless on the runner; ignore |

## Appendix — dead version server workaround

`TitleScreen.LayoutSetting` shows `Connecting. Please wait...` and hides every
button while `Console.getVer <= 0` (`Page/TitleScreen.as:1464-1472`). `getVer`
is only written by a `POST http://www.herofighter.com/ver.txt`
(`Console.as:3221`), and a fault only schedules a 5 s retry
(`Console.as:2318-2325`) — it never unblocks the UI.

If you are offline or the server is gone, the minimal fix is to serve that URL
locally with:

```xml
<?xml version="1.0" encoding="utf-8"?><data><res version="700" local="0"/></data>
```

The wrapper element is required: `HandlePingResult` reads
`_loc2_.res[0].@version` (`Console.as:2301-2316`), so a bare `<res/>` root
yields nothing. `version="700"` equals `Console.thisVer` (`Console.as:282`),
so no update prompt appears. This changes no gameplay value.
