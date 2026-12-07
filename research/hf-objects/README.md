# HF Objects Research

Reverse-engineering and runtime validation of **Hero Fighter PC v0.7+**
object mechanics (and a secondary HFX comparison), tracked on
[Jackie-SDX/SnapDragon#198](https://github.com/Jackie-SDX/SnapDragon/issues/198).

**Branch:** `oc/session-198` · **Main is never modified by this work.**

---

## What this tree is

| path | role |
|---|---|
| [`phase-1/`](phase-1/) | Acquire official sources, inventory, manifests, historical docs |
| [`phase-2/`](phase-2/) | Static reverse-engineering: FFDec AS3, HFW parse, analysis CSVs, evidence ledger |
| [`phase-3/`](phase-3/) | Phase 2 audit/errata, runtime feasibility, validation matrix, manual protocol |
| [`README-HF.md`](README-HF.md) | **PC mod audit** — 74 HF mods vs browser v0.7 baseline (tables, verdicts, risks) |
| [`README-HFX.md`](README-HFX.md) | **Android mod audit** — 34 HFX APKs vs MangaD Full 1.091 baseline |
| [`mod-collection/`](mod-collection/) | Per-file diffs, INDEX CSV/JSON, source URL+SHA-256 registers for both platforms |
| [`boss-duel-swf-probe/`](boss-duel-swf-probe/) | Boss Duel v0.14 lineage probe (browser vs downloadable SWF channels) |
| [`hfx-mod-audit/`](hfx-mod-audit/) | Prior 11-APK HFX audit deliverables |
| [`tools/swf-abc-diff/`](tools/swf-abc-diff/) | Structural SWF/APK diff tool (CLI, tests, validation, batch reports) |
| [`PROJECT_HISTORY.md`](PROJECT_HISTORY.md) | Append-only phase chronology, releases, digests |

Large binaries (SWF, APK, HFW archives, extracted payloads) are **never
committed**. They live on GitHub Releases; hashes live in manifests and
release notes.

---

## Evidence rules (all phases)

1. **Phases 1–2 are immutable history.** Corrections go in
   `phase-3/phase-2-audit-errata.md`, not by rewriting Phase 2 reports.
2. **Runtime claims** require a genuine observation of the unmodified retail
   build. Statuses: `RUNTIME-PASS` / `RUNTIME-FAIL` / `INCONCLUSIVE` /
   `RUNTIME-ATTEMPTED` / `NOT-RUNTIME-TESTABLE` / `STATIC-ONLY`.
3. **No fabricated observations.** Screenshots are ephemeral; SHA-256 digests
   in `phase-3/runtime-test-log.md` are the durable record.
4. **FFDec 26.6.0** pins all `.as` line numbers.
5. **HFX is secondary.** Mods and fan sites are never primary evidence.
6. **No proprietary payloads in Git.**

---

## Phase map

| phase | question | entry point | release |
|---|---|---|---|
| 1 | What official sources exist and what is in them? | [`phase-1/reports/phase-1-report.md`](phase-1/reports/phase-1-report.md) | `hf-objects-phase1-2026-12-01` |
| 2 | How do objects work in the decompiled build? | [`phase-2/reports/phase-2-report.md`](phase-2/reports/phase-2-report.md) | `hf-objects-phase2-2026-12-02` |
| 3 | What did Phase 2 get wrong, and what can we prove in the live build? | [`phase-3/reports/phase-3-report.md`](phase-3/reports/phase-3-report.md) | `hf-objects-phase3-2026-12-02` |
| 3.1 | Correct playable equivalence accounting (7 classes; sinan/vivian; z_wrestler) | [`phase-3/phase-3.1-erratum.md`](phase-3/phase-3.1-erratum.md) | correction release (see PROJECT_HISTORY) |

---

## Where to look first

| question | file |
|---|---|
| project overview / how to navigate | this file |
| what Phase 2 got wrong | [`phase-3/phase-2-audit-errata.md`](phase-3/phase-2-audit-errata.md) |
| can the real build run here? | [`phase-3/runtime-feasibility.md`](phase-3/runtime-feasibility.md) |
| what was observed live? | [`phase-3/runtime-test-log.md`](phase-3/runtime-test-log.md) |
| which claims are tested? | [`phase-3/validation-matrix.csv`](phase-3/validation-matrix.csv) |
| object behaviour in code | [`phase-2/analysis/pc-object-mechanics.md`](phase-2/analysis/pc-object-mechanics.md) |
| damage formula | [`phase-2/analysis/damage-model.md`](phase-2/analysis/damage-model.md) |
| character × object coverage | [`phase-3/character-equivalence-coverage.csv`](phase-3/character-equivalence-coverage.csv) |
| is this claim supported? | [`phase-2/evidence/evidence-ledger.csv`](phase-2/evidence/evidence-ledger.csv) |
| chronology / releases | [`PROJECT_HISTORY.md`](PROJECT_HISTORY.md) |

---

## Reproduce tests

```bash
# Requires Phase 1 extracted data at phase-1/extracted/hf-pc/data
# (download hf-objects-phase1-payload.tar.gz from the Phase 1 release)
cd phase-2/scripts
python3 -m unittest discover -s tests   # expect 28/28
```

---

## Status

**Phases 1–3 and the Phase 3.1 equivalence correction are complete; the B5
documentation closeout is recorded on `oc/session-198`.**  
The validation matrix records 9 runtime PASS rows and classifies the
Whirlwind cost and pickup mechanism as source-confirmed `STATIC-ONLY` claims.
Whirlwind costs 20 MP on entry and each continuation (`ObjH.as:2617-2619`,
`4224/4235`; Drew `RUN_CATCH` `mp:20`); no manual MP trial is required.
Remaining VT-M02…VT-M08 user-session checks are optional supplementary
validation, not prerequisites for the Phase 1–3 research closeout.

Phase 3.1: playable classes are **7** (Lucas, Eason, Gordon, Legge, Raye,
Sinan, Drew). `z_wrestler` is non-playable exactly once. See
[`phase-3/phase-3.1-erratum.md`](phase-3/phase-3.1-erratum.md).
