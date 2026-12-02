# HF Objects Research — PROJECT_HISTORY

Append-only chronology. **Never rewrite prior entries**; add corrections as
new dated rows. Phases 1–2 reports are immutable; Phase 3 errata is the
correction surface.

Related issue: [Jackie-SDX/SnapDragon#198](https://github.com/Jackie-SDX/SnapDragon/issues/198)  
Branch: `oc/session-198`

---

## 2026-12-01 — Phase 1 complete

**Question:** What official HF sources exist, and what is inside them?

**Outcome:** Acquired HF PC v0.7+ (`HFv0.7+.zip` → `HFv0.7+.exe`), HFX APK,
HF Workshop binaries + source build. Full HFW extraction (78 PC data zips →
swf/images/sounds/stages). 25 historical docs retained with official vs
historical-lead classification. 776-file manifest with SHA-256.

**Report:** `phase-1/reports/phase-1-report.md`  
**Release:** `hf-objects-phase1-2026-12-01`  
**Payload:** `hf-objects-phase1-payload.tar.gz`  
**SHA-256:** `66737b03838b27a5ee39ad1e689e92b68cbbf60fa40f7e9ac1b75783226892e0`  
**Key digests:**

| file | SHA-256 (prefix) |
|---|---|
| `HFv0.7+.exe` | `84df45225ccb8ee7…` |
| `HF_v0.7+.swf` | `eb9293616e15008f…` |
| `HFv0.7+.zip` | `4dcb2fce28d5a83c…` |
| HFX APK | `2c77513f9f7a2759…` |

**Rules set:** no binaries in Git; manifests + reports only; nothing gameplay-
verified yet.

---

## 2026-12-02 — Phase 2 complete

**Question:** How do objects work in the decompiled PC v0.7+ build?

**Outcome:** FFDec 26.6.0 → 1,128 `.as` files. HFW parse → 43 Spt, 78 item
ActionGroups, 151 attacks. Four analysis CSVs + 167-row evidence ledger.
28/28 unit tests. Headline: pickup slots aliased; no throw key (frame-timed
release); whirlwind Drew-only by data, 20 MP/press, no fist damage; damage
tiers on hp/mHp %; playable roster 20.

**Report:** `phase-2/reports/phase-2-report.md`  
**Release:** `hf-objects-phase2-2026-12-02`  
**Payload:** `hf-objects-phase2-payload.tar.gz`  
**SHA-256:** `aace78a410d338be541a1e2661917eb7886102b22e982a09f8d42f8014fca0c9`  
**Comments:** `#issuecomment-7331693417`, `#issuecomment-7331707457`  
**Rules kept:** Phase 1 untouched; line numbers pinned to FFDec 26.6.0;
`[OPEN]` tags for anything not runtime-tested; HFX secondary.

---

## 2026-12-02 — Phase 3 complete

**Question:** What did Phase 2 get wrong, and what can the live build prove?

**Outcome:**

1. **Audit/errata** — `phase-3/phase-2-audit-errata.md` (§1–§10): controls
   prose wrong; damage≠durability; whirlwind one charge/press; throw frames in
   `_hea`/`_rid`; tier keying; roster 20; taxonomy eligibility; every Phase 2
   citation re-checked against the restored tree.
2. **Runtime feasibility** — `runtime-feasibility.md`: verdict **YES**. Wine
   10.0 + Xvfb :99 + local version server + ad blackhole. Recipe and hazards
   recorded.
3. **Validation set** — 43-row `validation-matrix.csv`:
   - **8 `RUNTIME-PASS`:** VT-01 keys, VT-02 roster, VT-04 bars, VT-05 Game
     Setting, VT-06 hotkeys, VT-07 ads, VT-08 mode-gate dialogs, VT-09 passive P2
   - **3 `RUNTIME-ATTEMPTED`:** VT-03 difficulty banner, VT-10 whirlwind MP
     positive, VT-11 pickup
   - **23 `STATIC-ONLY`** + 1 `NOT-RUNTIME-TESTABLE` + 8 manual-session rows
4. **Evidence log** — `runtime-test-log.md` RT-1…RT-11 with SHA-256 digests
   (screenshots ephemeral by policy).
5. **Manual handoff** — protocol + results template for user-session numeric
   trials (exact MP/HP/guard integers the HUD cannot show).
6. **Equivalence coverage** — EC-01…EC-12; one representative per playable
   class covers object-interaction claims.
7. **Permanent pointers** — `research/hf-objects/README.md` (this tree’s
   entry point) and this `PROJECT_HISTORY.md`.

**Honesty retraction (same day).** An intermediate draft of Phase 3 docs
claimed VT-03 `RUNTIME-PASS` with an observed result banner
`"Team 4 win! (VS Mode Easy)"`. **No such observation exists in the evidence
log or any screenshot digest.** Retracted in errata §5, feasibility table,
protocol §6, and matrix; VT-03 is `RUNTIME-ATTEMPTED`. Banner *format* remains
static from `World.as:4374`. This entry is the durable record of the retract.

**Report:** `phase-3/reports/phase-3-report.md`  
**Release:** `hf-objects-phase3-2026-12-02`  
**Payload:** `hf-objects-phase3-payload.tar.gz` (text/CSV/scripts only)  
**Tests:** Phase 2 suite still 28/28 with Phase 1 data present.

**Carried forward (not blockers for review):**

- Finish a VS Easy match and capture the result banner (upgrade VT-03).
- Positive whirlwind −20 MP measurement (upgrade VT-10).
- Decisive pickup observation (upgrade VT-11).
- User-session manual numeric trials (VT-M01…VT-M08).

---

## Session / runner notes (operational, not phase content)

- Worktrees under `/home/runner/work/_temp/opencode-agent-*` are disposable;
  branch `oc/session-198` + releases are the durable surface.
- `/tmp/opencode` (wine prefix, screenshots, extracted payloads) is wiped on
  runner recycle — recover from releases + committed digests, never from
  memory of file contents.
- Controller budget timeouts (three checkpoints on 2026-12-02) spent effort
  on menu-navigation debugging and an unbounded AI-less fight loop; Phase 3
  close-out prioritized honest statuses + deliverables over further combat
  grinding.
