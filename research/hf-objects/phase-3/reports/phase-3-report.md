# HF Objects Research — Phase 3 report

- **Issue:** Jackie-SDX/SnapDragon#198
- **Branch:** `oc/session-198`
- **Status:** OC-DONE — awaiting review
- **Scope:** Phase 2 audit/errata, runtime feasibility, representative
  validation set, permanent research README + PROJECT_HISTORY, Phase 3 artifact.
- **Rules observed:** Phases 1–2 untouched as history; all new work under
  `research/hf-objects/phase-3/` plus the two top-level research pointers;
  no game/APK/SWF/large dumps in Git; no main-branch changes; no fabricated
  runtime observations; HFX secondary-only; mods never evidence.

---

## 1. What was run

| step | input | output |
|---|---|---|
| Phase 2 audit | FFDec 26.6.0 tree + Phase 2 reports/CSVs | `phase-2-audit-errata.md` (572 lines, §1–§10) |
| runtime bring-up | `HFv0.7+.exe` (sha256 `84df4522…`) under Wine 10.0 + Xvfb :99 | live build observed; recipe in `runtime-feasibility.md` |
| validation set | 43-row `validation-matrix.csv` | 9 `RUNTIME-PASS`, 2 `RUNTIME-ATTEMPTED`, 23 `STATIC-ONLY`, 9 not-runtime-here |
| evidence log | live captures | `runtime-test-log.md` with SHA-256 digests (screenshots ephemeral) — RT-1…RT-12 |
| manual handoff | runner limitations | `manual-test-protocol.md` + `manual-results-template.md` |
| equivalence coverage | Phase 2 matrix recompute | `character-equivalence-coverage.csv` (12 EC classes; **Phase 3.1**: 7 playable + 5 non-playable-only) |
| tests | Phase 2 `scripts/tests/` | **28/28 pass** (needs Phase 1 `extracted/hf-pc/data`) |
| Phase 3.1 EC tests | `phase-3/scripts/tests/` | **21/21 pass** (`build_equivalence.py --check` OK) |

Line numbers throughout are pinned to **FFDec 26.6.0**.

---

## 2. Required deliverables

| # | deliverable | status |
|---|---|---|
| 1 | `phase-2-audit-errata.md` | done — 10 sections, every Phase 2 citation re-checked |
| 2 | `runtime-feasibility.md` | done — verdict YES; recipe, hazards, observed table |
| 3 | `runtime-test-log.md` | done — RT-1…RT-12, SHA-256 inventory, honest statuses |
| 4 | `validation-matrix.csv` | done — 43 × 12 |
| 5 | `character-equivalence-coverage.csv` | done — EC-01…EC-12 (**Phase 3.1 corrected**: 7 playable classes incl. sinan/vivian; `z_wrestler` once, non-playable) |
| 5b | `phase-3.1-erratum.md` + `scripts/build_equivalence.py` | done — dated correction + reproducible classifier (Phase 3.1) |
| 6 | `manual-test-protocol.md` | done — T1…Tn for user-session numeric trials |
| 7 | `manual-results-template.md` | done — VT-M01…VT-M08 worksheets |
| 8 | `reports/phase-3-report.md` | this file |
| 9 | `research/hf-objects/README.md` | done — permanent entry point |
| 10 | `research/hf-objects/PROJECT_HISTORY.md` | done — append-only phase history |
| 11 | downloadable artifact | published (see §7) |

---

## 3. Headline findings

### 3.1 Phase 2 audit (static)

`phase-2-audit-errata.md` corrects Phase 2 where the restored tree disagrees.
Highest-impact items:

1. **P1/P2 control prose was wrong** (errata §1) — authoritative bindings are
   the `Global.defaultKeys` triples; runtime Key Setting screen matches source
   character-for-character (log RT-1).
2. **Damage vs durability vs HP are three quantities** (§2) — `dura -= a1.hp`
   with no `effStr`; the 0.1 factor applies to `hpDeducted` only.
3. **Whirlwind is one 20 MP charge per press, not free** (§3) — entry and
   continuation each `mp -= 20`; “possible double charge” retracted.
4. **Throw frames exist in `_hea`/`_rid` too** (§4) — 24 humans, not only
   rotate_end + cat fwd/jump; Phase 2 open question 10.4 resolved.
5. **Damage tiers key on hp/mHp %, not classlevel steps** (§5) — `World.as:7342`
   is an `if` not `else if`; default `Global.diff = 3` makes `diff <= 1`
   branches dead until the tester picks Easy.
6. **Playable roster is exactly 20** (§6) — 38 = 20 + 18 non-selectable.
7. **Object taxonomy eligibility differs per type** (§8) — `wood` is column
   (203) not heavy; heavy = `rock` + `iceLand` only.

### 3.2 Runtime (live official build)

Genuine observation under Wine/Xvfb is **possible** and was done. Evidence is
in `runtime-test-log.md` only; screenshots are ephemeral, digests are durable.

| VT | status | one-line |
|---|---|---|
| VT-01 keys | `RUNTIME-PASS` | Key Setting grid = `Global.defaultKeys` |
| VT-02 roster | `RUNTIME-PASS` | 20 selectable names, join works |
| VT-03 difficulty banner | `RUNTIME-PASS` | Banner **`Team 4 win! (VS Mode Easy)`** captured (RT-12, sha256 `0e44ca09…`); Easy = `Global.diff==3` via `SetDiff(3)` |
| VT-04 bars | `RUNTIME-PASS` | HP red / MP blue, full width 68 px; only numeric channel |
| VT-05 Game Setting | `RUNTIME-PASS` | Easy/Normal/Hard/Crazy + Dinosaurs/Giant/Ridee/Normalize |
| VT-06 hotkeys | `RUNTIME-PASS` | Chat/Pause/Restart/Quit/Zoom/Resolution rows |
| VT-07 ads | `RUNTIME-PASS` | Skip ✕ + ztage.com banner; blackhole mitigates freeze |
| VT-08 mode gates | `RUNTIME-PASS` | “There is 1 player only.” / “There is 1 team only…” + SHA-256 |
| VT-09 passive P2 | `RUNTIME-PASS` | Human P2 joinable and idle |
| VT-10 whirlwind MP | `RUNTIME-ATTEMPTED` | empty-hand guard PASS; −20 MP positive not observed |
| VT-11 pickup | `RUNTIME-ATTEMPTED` | 6 attempts, no decisive observation |

**Honesty correction (original Phase 3).** An earlier draft claimed VT-03
`RUNTIME-PASS` with an observed banner string `"Team 4 win! (VS Mode Easy)"`
**before any digest existed**. That claim was **retracted** everywhere.
**Batch B1 (2026-12-03)** later produced a genuine, digest-backed capture of
the same string (log RT-12, PNG sha256 `0e44ca09…ab528`); VT-03 is now
`RUNTIME-PASS` on that new evidence only. Easy maps to `Global.diff == 3`
(`GameSettingMenu.SetDiff(3)`), not `diff <= 1`.

### 3.3 What the runner cannot do (handoff)

- No numeric HP/MP/guard readout on the HUD — bar pixels only
  (~2.2 MP/px). Exact integers need the manual protocol.
- Keyboard-only navigation (mouse XTEST/XSendEvent inert in this environment).
- Whirlwind positive path needs item/catch setup that did not complete in
  timebox; pickup `standOn` vs body-box mutually exclusive for `wood`.
- Result banners need a finished match; AI-less edge-pinned fights do not end.
  (VT-03 later completed with a Com opponent — log RT-12.)

---

## 4. Validation matrix summary

43 rows × 12 columns (`validation-matrix.csv`):

| status | count | ids |
|---|---:|---|
| `RUNTIME-PASS` | 9 | VT-01, VT-02, VT-03, VT-04, VT-05, VT-06, VT-07, VT-08, VT-09 |
| `RUNTIME-ATTEMPTED` | 2 | VT-10, VT-11 |
| `STATIC-ONLY` | 23 | VT-13…VT-35 |
| `NOT-RUNTIME-TESTABLE` | 1 | VT-12 |
| `NOT-RUNTIME-TESTABLE-HERE` | 8 | VT-M01…VT-M08 (user-session manual trials) |

Equivalence classes EC-01…EC-12 in `character-equivalence-coverage.csv` show
one representative run per playable class covers the whole roster for
object-interaction claims.

**Phase 3.1 correction (2026-12-02).** Independent recompute from
`character-object-matrix.csv` + `Global.charListOrder` confirmed **7**
playable classes (not 6): EC-01 lucas · EC-02 eason · EC-03 gordon ·
EC-04 raye · EC-05 legge · EC-06 drew · **EC-07 sinan+vivian (was missing)**.
`z_wrestler` is non-playable exactly once (EC-12). Full diff and invariants:
`phase-3.1-erratum.md`. Generator: `scripts/build_equivalence.py` (21 tests).

---

## 5. Permanent research pointers

Created this phase:

- `research/hf-objects/README.md` — entry point: what this tree is, phase
  map, evidence rules, where to look first.
- `research/hf-objects/PROJECT_HISTORY.md` — append-only log of phase
  completion, releases, digests, retracts.

---

## 6. Reproduce

```bash
# Phase 1 data (for Phase 2 tests)
gh release download hf-objects-phase1-2026-12-01 \
  --repo Jackie-SDX/SnapDragon \
  --pattern 'hf-objects-phase1-payload.tar.gz' --dir /tmp/opencode
# extract payload so research/hf-objects/phase-1/extracted/hf-pc/data exists

# Phase 2 tests (28)
cd research/hf-objects/phase-2/scripts && python3 -m unittest discover -s tests

# Runtime recipe (summary — full detail in runtime-feasibility.md)
# Wine 10.0 + Xvfb :99 + local version server + /etc/hosts blackhole for ads
# Launch HFv0.7+.exe; keyboard-only via xdotool key --window $WID
```

---

## 7. Artifact

`hf-objects-phase3-payload.tar.gz` — text/CSV/scripts only: Phase 3 prose,
matrix, coverage CSV, protocol/template, reports, plus the two top-level
research pointers. **No SWF, no APK, no HFW archives, no proprietary
binaries, no screenshots.** SHA-256 is printed in the release notes and in
the issue comment.

Phase 1/2 payloads remain on their existing releases and are not re-uploaded.

---

## 8. Limitations

- **No positive whirlwind MP measurement** — −20 MP is `STATIC-ONLY`.
- **No pickup decisive observation** — `standOn`/body-box conflict for `wood`.
- **Single build** (`HFv0.7+`, 2021-10-11) — same as Phases 1–2.
- **Mouse dead** in this runner — all navigation keyboard-only.
- **Screenshots ephemeral** — only SHA-256/MD5 digests are durable.
- **Runner recycle** wiped `/tmp/opencode` mid-phase; committed digests and
  the log are the recovery surface (this report does not invent missing bytes).
- **VT-03 banner now captured** (B1 / RT-12); remaining runtime gaps are
  VT-10 positive MP and VT-11 pickup only.

---

## 9. Where to look first

| question | file |
|---|---|
| what did Phase 2 get wrong? | `phase-2-audit-errata.md` |
| can we run the real build? | `runtime-feasibility.md` |
| what was actually observed? | `runtime-test-log.md` |
| which claims are runtime-tested? | `validation-matrix.csv` |
| which character samples? | `character-equivalence-coverage.csv` |
| Phase 3.1 EC correction? | `phase-3.1-erratum.md` |
| how do I run the numeric trials? | `manual-test-protocol.md` + `manual-results-template.md` |
| project overview | `../README.md` |
| phase chronology | `../PROJECT_HISTORY.md` |
