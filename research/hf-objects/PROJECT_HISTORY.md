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

## 2026-12-02 — Phase 3.1 complete (equivalence correction)

**Question:** Is the playable-character equivalence accounting in Phase 3 correct?

**Outcome:**

1. **Independent recompute** from `character-object-matrix.csv` (38×16) +
   `Global.charListOrder` (20 names, `Data/Global.as:69`) via
   `phase-3/scripts/build_equivalence.py`.
2. **7 playable classes confirmed** (not 6): EC-01 lucas(9) · EC-02 eason(4) ·
   EC-03 gordon(2) · EC-04 raye(1) · EC-05 legge(1) · EC-06 drew(1) ·
   **EC-07 sinan+vivian(2)** — sinan/vivian were missing from the original CSV.
3. **`z_wrestler` exactly once**, non-playable only, EC-12 (`n_playable=0`);
   was previously listed playable in both EC-07 and EC-12.
4. **5 non-playable-only classes** (EC-08 z_sickle01, EC-09 kids, EC-10
   projectile NPCs×6, EC-11 rider NPCs×6, EC-12 z_wrestler). kids/z_sickle01
   corrected from false `n_playable=1` to 0.
5. **Automated checks:** 21/21 unit tests + `build_equivalence.py --check`.
6. **Dependent docs updated:** coverage CSV regenerated; VT-34/VT-35 notes;
   phase-3-report §4; manual-test-protocol T2 note; README phase map.

**Erratum:** `phase-3/phase-3.1-erratum.md`  
**Untouched:** VT-03 banner retraction; all RT digests; Phase 1/2 artifacts;
published tags/releases (never moved).

**Release-tag provenance (documented, not repaired by force-push):**

| tag | points at | research commit that should be cited |
|---|---|---|
| `hf-objects-phase1-2026-12-01` | `304b2231…` | correct |
| `hf-objects-phase2-2026-12-02` | `main` `28c69f14…` | `744a639be15394a630ff7cbf80b92048c1e6dc4d` |
| `hf-objects-phase3-2026-12-02` | `main` `28c69f14…` | `1d02f82ae9fe5fa3622532fd15afc3327ccf389f` |

Phase 3.1 publishes a **new** correction release on `oc/session-198` with the
corrected payload and these SHAs in the notes. Old tags/releases stay as-is.

**Tests:** Phase 3.1 EC suite 21/21; Phase 2 suite 28/28 with Phase 1 data
present (restored from the Phase 1 payload when needed).

---

## 2026-12-03 — Batch B1 complete (VT-03 result banner)

**Question:** Can the official PC build finish a VS Easy match and show the
result banner under the runner, with a durable digest?

**Outcome:**

1. **Controlled match** under Wine 10.0 + Xvfb `:99` on unmodified
   `HFv0.7+.exe` (sha256 `84df4522…`): title → VS Mode → P1 (Team 1) + Com
   Lucas (Team 4) → Game Setting **Easy** → Start Fight → match ends →
   **Continue** reveals the banner.
2. **Banner observed verbatim:** `Team 4 win! (VS Mode Easy)` plus
   `Play again (Enter) Quit to Game Menu (Esc)`. Source path `World.as:4374`.
3. **Evidence (ephemeral PNG, not committed):** `vt03_result_banner.png`
   SHA-256 `0e44ca092acbfc7640763f464178554638e4d04a7f2eec0c0e75a32c2a4ab528`,
   md5 `10688da5438ba5fd789baf89de12fd14`, 228809 B, 960×540,
   capture `2026-12-03T06:42:29Z`.
4. **VT-03 upgraded** `RUNTIME-ATTEMPTED` → `RUNTIME-PASS` in
   `phase-3/validation-matrix.csv`, evidence `runtime-test-log.md` **RT-12**.
   Matrix now **9 PASS / 2 ATTEMPTED** (remaining: VT-10, VT-11).
5. **Mapping correction recorded:** Easy button is `GameSettingMenu.SetDiff(3)`
   so `Global.diff == 3` (same as default), **not** `diff <= 1`. Old VT-03
   parenthetical “`diff<=1` reachable via Easy” corrected in matrix/protocol/
   errata §5; VT-16 note updated (still `STATIC-ONLY`, not upgraded).
6. **Retraction preserved:** the original unlogged `"Team 4 win! (VS Mode
   Easy)"` claim remains retracted; RT-12 is a new digest-backed capture and
   does not restore that claim without evidence. RT-11 stays as the honest
   first-attempt record.

**Files touched (minimal):** `validation-matrix.csv` (VT-03, VT-16 notes),
`runtime-test-log.md` (inventory + RT-12 + VT table), `runtime-feasibility.md`,
`manual-test-protocol.md` §6, `phase-2-audit-errata.md` §5 runtime
corroboration, `reports/phase-3-report.md`, `phase-3.1-erratum.md` §8 open
items, this history entry.

**Not started:** B2–B6, Phase 4, website. VT-10 / VT-11 / VT-M* unchanged.

**Untouched:** Phase 1/2 artifacts; published tags/releases; retraction
history; main `28c69f14…`.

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

---

## 2026-12-03 — B5 documentation closeout (Phases 1–3)

**Purpose:** close the research record without spending more runtime or
controller resources on claims already established by the official PC source.

**B2 disposition (run 47069114844):** no positive Whirlwind execution or MP
measurement was obtained. The attempt did not reach the catch-to-Whirlwind
trigger, entered a second match, and then stalled without agent output from
10:53:13 UTC to 14:14:00 UTC. No evidence digest or research commit resulted.
The failure is retained as an operational limitation; it is not treated as
evidence against the code.

**Source-backed claim corrections:**

1. **Whirlwind cost — code-confirmed:** `ObjH.as:2617-2619` deducts 20 MP
   on entry; `ObjH.as:4224/4235` deducts 20 MP on each continuation. Drew's
   `RUN_CATCH` action data independently specifies `mp:20 → _CAT_ROTATE`.
   VT-10 and VT-M01 are therefore `STATIC-ONLY`; no MP-bar calibration or
   additional gameplay test is required. RT-3's empty-handed negative
   control remains `RUNTIME-PASS`; the positive live route remains
   inconclusive and is explicitly separated from the source conclusion.
2. **Pickup mechanism — source-confirmed:** the attack-input gate, body-box
   and `standOn` preconditions, and `_hea` transition are traced in the PC
   source. The six wood attempts remain runtime-inconclusive; no further
   attempt is planned. VT-11 is classified `STATIC-ONLY` for the documented
   mechanism, without claiming a successful live pickup.
3. **Manual tests:** VT-M01 / the Whirlwind MP worksheet is retired.
   VT-M02…VT-M08 remain optional supplementary checks; none is required
   to close the static research phases.
4. **Character equivalence:** the optional Sinan live sample is not a
   closeout requirement. The seven data-derived playable equivalence classes
   already cover all 20 selectable characters.

**Validation matrix:** 43 rows × 12 columns — 9 `RUNTIME-PASS`, 0 current
`RUNTIME-ATTEMPTED` claim classifications, 26 `STATIC-ONLY`, 1
`NOT-RUNTIME-TESTABLE`, and 7 `NOT-RUNTIME-TESTABLE-HERE` optional checks.
Historical runtime attempts remain detailed in `runtime-test-log.md`.

**Scope completed:** matrix, runtime log, manual protocol/template, Phase 3
report, Phase 3.1 erratum, README and this append-only history updated as a
documentation-only closeout. No game files, research code, HFX assets, or
controller workflows were changed. No Phase 4 or website publication.
