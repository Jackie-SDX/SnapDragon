# HF Objects Research — Phase 3.1 erratum (character equivalence)

- **Issue:** Jackie-SDX/SnapDragon#198
- **Branch:** `oc/session-198`
- **Date:** 2026-12-02
- **Status:** correction applied; Phase 3 history preserved
- **Supersedes only:** the original `character-equivalence-coverage.csv`
  class accounting and any prose that repeated its playable-class count
- **Does not touch:** Phase 1/2 artifacts, Phase 3 runtime observations,
  VT-03 banner retraction, validation statuses for VT-01…VT-M08

---

## 1. What was wrong

Independent recomputation from
`phase-2/analysis/character-object-matrix.csv` (38 sprite rows × 16
capability columns) plus `Global.charListOrder`
(`Data/Global.as:69`, 20 names) found three defects in the original Phase 3
coverage CSV:

| # | defect | original | corrected |
|---|---|---|---|
| 1 | playable class count | prose implied 6 selectable classes among EC-01…EC-07 while EC-07 was non-playable | **exactly 7 playable classes** covering all 20 roster names |
| 2 | `z_wrestler` duplication | listed as playable in **both** EC-07 and EC-12 (`n_playable=1` each) | **exactly once**, non-playable only, EC-12 (`n_playable=0`) |
| 3 | missing playable class | **`sinan` and `vivian` absent** from every playable member list | restored as **EC-07** (`sinan, vivian`) |

Additional original-CSV defects corrected in the rebuild:

- EC-05 (`legge`) notes claimed throw names
  `_CAT_FORWARD_ATTACK;_CAT_JUMP_ATTACK;_HEA_ATTACK1` while the matrix
  signature is `_CAT_ATTACK1;_CAT_FORWARD_ATTACK;_HEA_ATTACK1`
  (`throw_slots=16`, no `_CAT_JUMP_ATTACK`).
- EC-08 (`z_sickle01`) and EC-09 (`kids`) were marked `n_playable=1`;
  both are non-playable-only (`n_playable=0`).
- Original EC-07 and EC-12 were two different signatures for the same
  sprite (`z_wrestler`), which is impossible for a function of the
  16-column capability vector.

---

## 2. Corrected accounting

**Roster source of truth:** `Global.charListOrder` — 20 names:

`lucas, drew, shawn, jenny, jason, gordon, taylor, legge, eason, vivian,
yaga, leo, giggs, titto, sinan, iczzy, heater, raye, eason0, livermore`

**Matrix denominator:** 38 sprite definitions = 20 playable + 18
non-playable (`lucas2, model0, saws, kids, z_sickle01, z_wrestler`,
6 projectile NPCs, 6 rider NPCs).

### 2.1 Playable classes (7) — one representative each

| class | n | members | representative |
|---|---:|---|---|
| EC-01 | 9 | eason0, giggs, jason, leo, lucas, shawn, taylor, titto, yaga | **lucas** |
| EC-02 | 4 | eason, heater, iczzy, livermore | **eason** |
| EC-03 | 2 | gordon, jenny | **gordon** |
| EC-04 | 1 | raye | **raye** |
| EC-05 | 1 | legge | **legge** |
| EC-06 | 1 | drew | **drew** |
| EC-07 | 2 | **sinan, vivian** | **sinan** |

Expected representatives (all present): Lucas, Eason, Gordon, Legge, Raye,
Sinan, Drew.

EC-01 also shares its signature with non-playable `lucas2, model0`
(counted only under `members_nonplayable`). EC-04 shares with non-playable
`saws`.

### 2.2 Non-playable-only classes (5)

| class | n | members | representative |
|---|---:|---|---|
| EC-08 | 1 | z_sickle01 | z_sickle01 |
| EC-09 | 1 | kids | kids |
| EC-10 | 6 | z_archer01, z_dagger01, z_iceman, z_infantry01, z_villager01, z_woman01 | z_infantry01 |
| EC-11 | 6 | z_axeman, z_bandit01, z_cavalry01, z_skull, z_sorcerer01, z_swordsman01 | z_swordsman01 |
| EC-12 | 1 | **z_wrestler** | z_wrestler |

**Invariant:** `z_wrestler` appears in exactly one class, with
`n_playable=0`. No sprite appears in two exclusive classes. All 38 matrix
IDs are accounted for exactly once across playable + non-playable member
lists.

---

## 3. Why sinan/vivian form their own class

Same 16-column signature as each other:

- `hea_picked_item_action=_HEA_PICKED_ITEM` (alternate authored pickup
  pose, shared with gordon/jenny EC-03)
- `throw_slots=30`
- `throw_action_names=_CAT_FORWARD_ATTACK;_CAT_JUMP_ATTACK;_HEA_ATTACK1`
  (same *names* as modal EC-01, but **without** `ROTATE_END` frames)

They differ from EC-01 only on `hea_picked_item_action` and from EC-03 on
`throw_slots` / `throw_action_names` (`ROTATE_END` present). That split is
a real authored-frame path, not a data-parameter-only difference — so a
runtime sample on **Sinan** is required for pickup-pose coverage of this
class (protocol: character-select Sinan, same T3-style object trials as
T2/T3 in `manual-test-protocol.md`).

---

## 4. Affected artifacts (this correction)

| artifact | change |
|---|---|
| `phase-3/character-equivalence-coverage.csv` | regenerated: 7 playable + 5 non-playable-only classes; new `playability` + `difference_kind` columns |
| `phase-3/scripts/build_equivalence.py` | **new** — reproducible classifier + validator |
| `phase-3/scripts/tests/test_equivalence.py` | **new** — 21 automated invariants |
| `phase-3/validation-matrix.csv` | VT-34 / VT-35 notes corrected (still 12 EC rows; playable count 7) |
| `phase-3/reports/phase-3-report.md` | §4 + deliverable table note Phase 3.1 |
| `phase-3/manual-test-protocol.md` | T2 roster note: Sinan is EC-07 sample |
| `README.md`, `PROJECT_HISTORY.md` | Phase 3.1 append-only entry |

**Unchanged by design:** all RT-* evidence, SHA-256 digests, VT-03
banner retraction, Phase 2 errata §1–§10, Phase 1/2 releases and payloads.

---

## 5. Release-tag provenance (separate defect, not fixed by moving tags)

Inspected 2026-12-02 on `Jackie-SDX/SnapDragon`:

| tag | points at | should document | release `targetCommitish` |
|---|---|---|---|
| `hf-objects-phase1-2026-12-01` | `304b2231fc55b9a4ba6e57feb4fb47ffa21c53dc` (research commit) | correct as published | release asset on Phase 1 |
| `hf-objects-phase2-2026-12-02` | `28c69f14…` = **`main` tip** | research commit `744a639be15394a630ff7cbf80b92048c1e6dc4d` | `main` |
| `hf-objects-phase3-2026-12-02` | `28c69f14…` = **`main` tip** | research head `1d02f82ae9fe5fa3622532fd15afc3327ccf389f` | `main` |

**Policy:** published tags and releases are never force-moved, deleted, or
re-uploaded. Phase 3.1 publishes a **new** correction release that:

1. targets the Phase 3.1 commit on `oc/session-198`;
2. records the correct research SHAs above in the release body;
3. ships the corrected coverage CSV + scripts + this erratum as a
   text/CSV-only payload.

Asset digests of the original releases remain valid for their bytes:

- Phase 2 payload 1,068,597 B · sha256
  `aace78a410d338be541a1e2661917eb7886102b22e982a09f8d42f8014fca0c9`
- Phase 3 payload 43,789 B · sha256
  `e2034058e505067ed95a889aaa6b47295d663d0d9b4463d259be23fe25a589a5`
  (+ sidecar `.sha256` 65 B)

---

## 6. How to reproduce the correction

```bash
# From repo root on oc/session-198
python3 research/hf-objects/phase-3/scripts/build_equivalence.py --check
python3 research/hf-objects/phase-3/scripts/build_equivalence.py
python3 -m unittest discover -s research/hf-objects/phase-3/scripts/tests -v
# expect: CHECK OK; 12 classes written; 21 tests OK
```

Roster is read from `Global.as` when present (Phase 2 payload extract or
in-tree decompilation export); otherwise the pinned 20-name list identical
to `Data/Global.as:69` is used. Matrix input is always
`phase-2/analysis/character-object-matrix.csv`.

---

## 7. What this erratum does **not** claim

- No new runtime observations (Wine/game work out of scope for 3.1).
- No change to VT-03 `RUNTIME-ATTEMPTED`, VT-10, VT-11, or any RT digest.
- No rewrite of Phase 2 reports; Phase 2 remains immutable history.
- No movement of `hf-objects-phase2-2026-12-02` or
  `hf-objects-phase3-2026-12-02` tags.
- No Phase 4 scope.

---

## 8. Open items carried forward (as of Phase 3.1)

- ~~Finish a VS Easy match and capture the result banner (VT-03).~~ **Done
  Batch B1 (2026-12-03):** log RT-12, `RUNTIME-PASS`, PNG sha256
  `0e44ca09…ab528`. (This erratum’s §7 “no change to VT-03” remains true of
  Phase 3.1 scope; B1 is a later batch.)
- Positive whirlwind −20 MP measurement (VT-10).
- Decisive pickup observation (VT-11).
- User-session manual numeric trials (VT-M01…VT-M08).
- Optional: one live Sinan session to upgrade EC-07 from static-only to
  runtime evidence (new in 3.1; not required for the accounting fix).

---

## 9. Independent verification (2026-12-02)

Separate verification run after Phase 3.1 publication. Scope limited to
the Phase 3.1 equivalence suite only (no gameplay, no Phase 2 suite, no
refactor, no release/tag changes).

**Repository state**

| item | value |
|---|---|
| branch | `oc/session-198` |
| HEAD | `7ceeb8753e9abfb85aa5c968c64eab3c019985fe` |
| working tree | clean |
| `main` (local = origin) | `28c69f147cfcffd39eb68d195b8e38f8c8bc29b4` (unchanged) |
| Python | `Python 3.14.4` (`/usr/bin/python3`) |

**Commands and exit codes**

1. Equivalence unit tests (intended suite invocation from §6):

   ```bash
   python3 -m unittest discover -s research/hf-objects/phase-3/scripts/tests -v
   ```

   - Exit code: **0**
   - Result: **Ran 21 tests in 0.002s — OK (skipped=1)**
   - Skip: `SourceRosterTests.test_global_as_char_list_order_when_present`
     — `Global.as not present on disk` (decompilation export not restored;
     by design this test self-skips rather than fail). All other 20
     tests, including pinned-roster match, class counts, roster
     completeness/uniqueness, representatives, `z_wrestler` once and
     non-playable-only, CSV accounting, and `--check` CLI exit, passed.

2. Classifier check mode:

   ```bash
   python3 research/hf-objects/phase-3/scripts/build_equivalence.py --check
   ```

   - Exit code: **0**
   - Result: **CHECK OK**
   - Roster source: pinned `Data/Global.as:69` list (source file not on
     disk); `roster_n=20`; `playable_classes=7`;
     `nonplayable_only_classes=5`;
     reps `lucas,eason,gordon,raye,legge,drew,sinan`;
     12 classes EC-01…EC-12 as tabulated in §2.

**Conclusion:** Phase 3.1 equivalence invariants independently re-run and
confirmed at HEAD `7ceeb87` with Python 3.14.4. No implementation or test
changes were required. One source-file cross-check remains skipped while
the Phase 2 decompilation export is absent from the runner; the pinned
roster assertion still covers the 20-name `charListOrder` contract.

### 9.1 Follow-up: `Global.as` source cross-check completed (2026-12-02)

The §9 skip was resolved without re-decompiling or broad retrieval.

**Restore path (existing preserved input only)**

| item | value |
|---|---|
| asset | Release `hf-objects-phase2-2026-12-02` → `hf-objects-phase2-payload.tar.gz` |
| size | 1,068,597 B |
| sha256 | `aace78a410d338be541a1e2661917eb7886102b22e982a09f8d42f8014fca0c9` (matches recorded digest) |
| member | `hf-objects-phase2/decompiled/scripts/Data/Global.as` |
| restored to | `phase-2/decompilation/exports/pc/scripts/Data/Global.as` (gitignored) |
| Global.as sha256 | `461f9481d452578d8e8be3486d433e5b0fc4504eb1b7f8c9c81f5e47dd02e639` (274,642 B) |
| source line | `Data/Global.as:69` — `charListOrder` = the pinned 20 names |

No other payload members were needed; no FFDec re-run; `exports/` remains
untracked (`phase-2/decompilation/.gitignore`).

**Commands and exit codes (Python 3.14.4, HEAD `a8ffa1b`)**

1. `python3 -m unittest discover -s research/hf-objects/phase-3/scripts/tests -v`
   - Exit **0** — **Ran 21 tests in 0.005s — OK** (no skips)
   - `SourceRosterTests.test_global_as_char_list_order_when_present` **ok**
     (parsed live `Global.as`; matched the 20-name expected roster)
2. `python3 research/hf-objects/phase-3/scripts/build_equivalence.py --check`
   - Exit **0** — **CHECK OK**
   - `roster_source=…/phase-2/decompilation/exports/pc/scripts/Data/Global.as`
   - `roster_n=20`; `playable_classes=7`; `nonplayable_only_classes=5`;
     reps `lucas,eason,gordon,raye,legge,drew,sinan`

**Conclusion:** the previously skipped source cross-check now passes
against the Phase 2 export; suite is 21/21 with zero skips. Repository
tracked state unchanged (gitignored restore only). Still no gameplay,
Phase 2 suite, refactor, or release/tag work in this batch.

---

## 10. B5 closeout clarification (2026-12-03)

The open-items list in §8 is preserved as the historical state **as of Phase
3.1**. The following dispositions supersede those items for the Phase 1–3
research closeout:

1. **VT-10 / Whirlwind MP:** the entry cost (20 MP) and each continuation cost
   (20 MP) are confirmed directly by PC source at `ObjH.as:2617-2619` and
   `ObjH.as:4224/4235`; Drew's `RUN_CATCH` data independently supplies
   `mp:20 → _CAT_ROTATE`. No manual MP-bar trial is required. The positive live
   activation attempt remains inconclusive and is recorded in RT-3/RT-3a/RT-3b.
2. **VT-11 / pickup:** the attack-input gate, collision preconditions and
   `_hea` transition are established by the PC source. Six runtime wood
   approaches did not produce a decisive pickup observation because
   `standOn` and body-box overlap could not be satisfied together. No repeat
   is planned; the matrix classifies the source-backed mechanism
   `STATIC-ONLY`.
3. **VT-M01:** retired from the manual worksheet because it duplicates the
   source-confirmed MP cost. VT-M02…VT-M08 remain optional supplementary
   user-session checks, not prerequisites for closing Phases 1–3.
4. **EC-07 / Sinan:** the optional live Sinan sample could add runtime
   corroboration for its pickup-pose signature, but is not required for the
   static equivalence result: all 20 selectable characters are covered by
   the seven data-derived playable classes. No B4 gameplay session is planned.

**Closeout boundary:** no B3/B4 gameplay, no further controller fixes or
runtime retries, no Phase 4, and no website publication are included in this
closeout.
