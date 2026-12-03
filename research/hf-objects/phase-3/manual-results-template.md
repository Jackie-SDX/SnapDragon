# Manual results template

**Tester:** __________________  **Date:** __________________
**Machine / OS:** ________________  **Build hash verified:** yes / no
**Build SHA-256 observed:** ________________________________

> This is an optional supplementary worksheet, not a project completion gate.
> Fill only tests you actually perform. Use `NOT TESTED`, `NOT REACHABLE`,
> `FAIL`, or `n/a`; do not run tests simply to fill the template.

---

## Environment

| field | value |
|---|---|
| Difficulty used for combat trials | |
| Mode used | |
| Stage | |
| Characters (P1 / P2) | |
| P2 is human or AI | |
| Dinosaurs checkbox | |
| Any screenshot tool used | |

---

## T1 — Key bindings

Write the three rows **exactly as rendered**.

| player | rendered row | matches `Global.defaultKeys`? (yes/no) |
|---|---|---|
| P1 | | |
| P2 | | |
| P3 | | |

Notes:

---

## T2 — Roster

| field | value |
|---|---|
| Total selectable characters observed | |
| Order observed (write every name) | |
| Matches `charListOrder`? (yes/no) | |
| Any name beyond the 20? (list) | |

---

## T3 — Whirlwind MP (code-confirmed; no manual trial required)

| item | established result |
|---|---|
| Entry cost | **20 MP** (`ObjH.as:2617-2619`) |
| Continuation cost | **20 MP** (`ObjH.as:4224/4235`) |
| Corroborating data | Drew `RUN_CATCH` `a_keyTgr`: `mp:20 → _CAT_ROTATE` |
| Evidence class | **CODE-CONFIRMED** (Phase 2 static source/data analysis) |
| Runtime note | Positive live activation was not captured; empty-handed negative control passed (RT-3) |

No MP-bar measurements, repeats, or screenshot are required. See VT-10 / VT-M01
in `validation-matrix.csv` and RT-3 in `runtime-test-log.md`.
---

## T4 — Guard 10 % vs raw HP

HP bar widths in **pixels**, before and after the hit.

| trial | guarding? | HP px before | HP px after | Δ px | guard broke? | notes |
|---|---|---|---|---|---|---|
| T4-a1 | no | | | | | |
| T4-a2 | no | | | | | |
| T4-a3 | no | | | | | |
| T4-b1 | yes | | | | | |
| T4-b2 | yes | | | | | |
| T4-b3 | yes | | | | | |

**Ratio Δ(guarding) / Δ(unguarding):** ______
**Verdict:** guarded damage ≈ 1/10 of raw? **PASS / FAIL / INCONCLUSIVE**

---

## T5 — Difficulty gate

| field | value |
|---|---|
| Difficulty options seen | |
| Banner on Easy (verbatim) | |
| Banner on Normal (verbatim) | |
| Banner on Hard (verbatim) | |
| Banner on Crazy (verbatim) | |
| Banner names the difficulty chosen? | yes / no |

---

## T6 — Object behaviour

| object | pickable? | breaks in one hit? | standable? | blocks movement? | notes |
|---|---|---|---|---|---|
| `wood` | | | | | |
| `rock` | | | | | |
| `iceLand` | | | | | |
| flag (`flag0`/`flaga`…) | | | | | |

**Verdict on `wood` = column not heavy:** PASS / FAIL / INCONCLUSIVE

---

## T7 — Potions and structures

| object | found? | effect observed | notes |
|---|---|---|---|
| `potion_red` | | | |
| `potion_blue` | | | |
| `potion_puppet` | | | |
| `potion_puppet_hp` | | | |
| `castle` | | | |
| `goldmine` | | | |
| `camp` | | | |

**Structure damage on Easy vs Crazy:** ______________________
**Verdict:** PASS / FAIL / NOT REACHABLE

---

## T8 — Negative control (numeric HUD)

| screen | numeric HP/MP/guard shown? | notes |
|---|---|---|
| Title | | |
| Main menu / settings | | |
| In-match HUD | | |
| Pause (`Shift+P`) | | |
| Results | | |

**Verdict:** no numeric readout exists anywhere? **PASS / FAIL**

---

## Summary

| test | status |
|---|---|
| T1 key bindings | |
| T2 roster = 20 | |
| T3 whirlwind MP | CODE-CONFIRMED — no manual trial required |
| T4 guard 10 % | |
| T5 difficulty gate | |
| T6 object behaviour | |
| T7 potions / structures | |
| T8 negative control | |

**Anything that falsified a Phase 2 or Phase 3 claim (write it out):**



**Screenshots attached (only for checks performed):** T1 □  T2 □  T4 □  other ____________
