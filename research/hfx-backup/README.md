# HFX backup & save tools (issue #217)

Two deliverables: Route A APK export/import, and the offline Python save editor.
This is the final handoff for the editor on `oc/session-217`, December 18, 2026.
The complete original chronicle and the final repair ledger follow below.

## Downloads and quick start

- **APK r10:** [release and automated evidence](https://github.com/Jackie-SDX/SnapDragon/releases/tag/route-a-test-build-2026-12-18-r10).
- **Current editor:** [hfxsave.py](hfxsave.py) on this branch. The old December 17 tool release is historical and lacks these fixes.
- **Regression suite:** [test_hfxsave.py](test_hfxsave.py).
- **Maxed proof fixture:** [HeroFighterX_maxed.hfxsave](proof/HeroFighterX_maxed.hfxsave). It has 22 heroes at level 50 and 40 completed storage rows; these are not 40 playable acts.
- Export your own save before changing APKs; disposable test keys differ. Keep the original.

Python 3, standard library only. Reads HFXSAVE1 (.hfxsave) and raw Flash SharedObject (.sol).

    python3 hfxsave.py decode backup.hfxsave
    # edit backup.txt
    python3 hfxsave.py encode backup.txt
    python3 hfxsave.py verify 'backup(1).hfxsave'
    python3 hfxsave.py info 'backup(1).hfxsave'

The output filename is reported. If a destination exists, the default is a new numbered file, never overwriting the original. An incorrect explicit extension is appended with the right one (e.g. out.txt.hfxsave); no extension is required. --stdout restores stdout decoding; --overwrite explicitly replaces a separate destination after backup. --dry-run writes nothing. Source format is retained by default; headerless text defaults to HFXSAVE1.

### Editing rules

| Field | Meaning / edit |
|---|---|
| pow_c | 22 named heroes, 78 spare slots in the standard 100-entry display. Raw level*1000; zero locked. Whole-level shortcuts 1..999 are interpreted only in annotated edit rows when distinguishable from original raw XP. |
| pow_lc | Level cap, not ownership; finite caps raised as needed, 255/-1 uncapped. Cap-only edit does not unlock heroes. |
| cards_num | Card IDs 0..19; edit numeric count or owned comment. Nonnegative whole counts. |
| gem / ham | Set numeric gem; ham recomputed by the verified parity formula. |
| act_reached / stages | Completed storage rows and per-mode progress. See static Act 1–7 rules in the chronicle. |
| stage_lv / last_lv | Adaptive stage/level caches; preserved, exact enemy-scaling formula not verified. |
| tutorial_done | 10 completes tutorial and grants Drew/Shawn; Lucas is a known starting grant. |
| Other fields | Preserve unless purpose is known; unknown metadata is not discarded. |

Examples:

    0,  # hero 22 (azrael): level 200
    200000,  # hero 22 (azrael): locked
    0,  # card id 17: 5460 owned

Fresh annotated decodes include original hero/card baselines. If one side changes, that side wins (including reductions/locking/zero cards). If both disagree, the higher valid value wins; --strict refuses ambiguity. Older text lacks baselines, so a higher valid value is used on conflicts; use explicit commands for intentional reductions.

    python3 hfxsave.py encode backup.txt --set-hero azrael=200 --set-card 17=5460
    python3 hfxsave.py encode backup.txt --set-hero azrael=0 --set-card 17=0
    python3 hfxsave.py encode backup.txt --complete-through-act 5
    python3 hfxsave.py encode backup.txt --complete-through-battle 5:3
    python3 hfxsave.py encode backup.txt --complete-through-stage 5:story:1
    python3 hfxsave.py progress-diff before.hfxsave after.hfxsave

Hero comments are integer levels; raw XP remainders such as 2643 (level 2 +643 raw) are preserved. No level-50 clamp. AMF3 storage limits remain; high-level warning is informational, not a runtime guarantee. The owner reported level-200 attacks no longer heal enemies on the patched APK.

Sparse numeric associative slots are merged for the three indexed gameplay arrays only. Unknown named properties and nested caches are preserved; --no-notes retains raw decode structure. Encode validates, applies corrections, then re-decodes and type-strict compares before writing. Binary round-trip validity does not guarantee every possible edit works in the game.

### Tests

    python3 test_hfxsave.py
    python3 test_hfxsave.py --ruffle  # optional; requires the existing Flex/Ruffle toolchain

Final standalone Python suite: **517 passed, 0 failed**, including 50 new permanent final-editor checks beyond the 467-check intermediate suite. Historical counts below describe older snapshots. No private user saves are committed; synthetic fixtures reproduce their layouts. The existing HFX laboratory workflow runs test_hfxsave.py on branch pushes. See the final ledger and evidence log for verification boundaries.

## Route A pipeline — `route-a/`

Builds the patched APK from the original game APK (original stays untouched):

```console
$ export FLEX_HOME=... HFX_CONF=...            # Apache Flex SDK + config
$ python3 build.py --apk HeroFighterX_FullVer-armv8.apk
      # steps: compile feature -> extract game ABC -> graft + hook ->
      #        rebuild SWF -> align+sign APK -> manifest (sha256, apksigner)
$ python3 verify.py --game-abc build/game.abc --patched-abc build/HeroFighterX_patched.abc
$ python3 tests/run_tests.py                   # 6-stage gate (Ruffle-backed)
```

Last full run: `build.py` PASS (signed v1/v2/v3), `verify.py` **VERIFY: PASS**
(0 new body problems vs 4 baseline quirks), `run_tests.py` **PASS 6/6**
(format, hook contract, real-save fixture round trip, game regression, marked
boot, verifier mutation guard).

## Other files

- `feasibility-report.md` — the original study: what the save is, why "only
  rooted phones" is nearly right, Routes A–E (Route E = this save editor).
- `tools/` — `axml_dump.py` (dependency-free AndroidManifest dump),
  `find_save_api.py` (scans the game ABC for save-file API usage).
- `route-a/tests/fixtures/heroFighterX.sol` — ground-truth 52-key fixture save
  all round-trip tests compare against (sha of decoded body: fingerprint
  `c171f66c`).

---

# Project chronicle — everything, beginning to end

*Issue #217, 2026-12-15 → 2026-12-17 (all times UTC). The sections above say
**how to use** the deliverables; this is the complete build log — every phase,
every code change, every patch, every test, every failure and workaround, the
honest ones included. Nothing here duplicates the usage docs above.*

**Prehistory:** grew out of OC session 198 (mod audit — established that HFX has
**no legitimate mod-loading path**), which built `research/hf-objects/tools/
swf-abc-diff` — a full ABC/SWF reader. Route A needed an ABC *writer* on top of
it. Branch: `oc/session-217` (fork point `f5bd993`, PR #218).

## Phase 1 — feasibility (Dec 15, 05:14–05:39)

- **Trigger:** a fan's message ("is there any backup system? everything is
  local, I'd lose 10 years of progress") + admin ("only rooted phones can have
  it backed up… <@…> look into this with AI").
- **Method:** scanned all **5,099** ABC method bodies of the release build with
  the session-198 tooling → the save is exactly one file:
  `SharedObject.getLocal('heroFighterX')` → AIR `.sol` under the app-private
  `#SharedObjects/` dir. Zero `FileReference`/`browseForSave` anywhere → **no
  export/import feature exists**. Dumped the binary AndroidManifest with a new
  dependency-free AXML tool → no `android:allowBackup` → defaults **true**, no
  `dataExtractionRules`. targetSdk 36 + non-debuggable → `adb backup` blocked
  on Android 12+ (official docs); Google Auto Backup tied to Play-installed
  apps (sideloaded = the fan's case = no guaranteed coverage); Shizuku tools
  flagged user-reported-but-**unverified** (search engines CAPTCHA-blocked this
  run — only direct official-doc fetches worked).
- **Deliverables:** `feasibility-report.md`, `tools/axml_dump.py`,
  `tools/find_save_api.py` — commit `0c90137`; posted as
  [comment #7724854649](https://github.com/Jackie-SDX/SnapDragon/issues/217#issuecomment-7724854649).
- **Verdict:** Routes A–E (A = in-game export/import, recommended; E = save
  edit, "different task" at the time). Admin picked **Route A**: *"should be
  professionally tested in all ways before shipping."*

## Phase 2 — Route A built from scratch (Dec 15 06:04 → Dec 16 05:11)

- **The tool came first:** `swf-abc-diff` could only *read* ABCs — building the
  feature required a writer: commit `c621598` (Dec 15 07:52) added
  `abcpack.py` (ABC parse/serialize/**graft**), `swfpatch.py` (SWF rewrite +
  hook install), the feature sources, and the `build.py` pipeline.
- **Hook design (VerifyError #1107 avoidance):** `MainTimeline.onEnterFrame`
  is **cloned** to a brand-new method (one owner only — a method reachable from
  two classes fails verification), the original body is kept as
  `onEnterFrame_orig` and invoked through the trampoline. `VERIFY: PASS` with
  the trampoline landed Dec 15 13:20; stage 6's mutation guard exists to prove
  that one-owner assertion is not vacuous.
- **Research note:** `deleteproperty` pushes a boolean result (confirmed from
  `deleteproperty; pop` patterns in compiler output) — needed to write safe
  injected code.
- **Feature code:** `HFXBackup.as` (overlay UI + export/import flow),
  `HFXFormat.as` (AMF3 codec, `HFXSAVE1`, `MAX_DEPTH=128` — the grammar
  `hfxsave.py` later mirrors), `HFXEntry.as` (glue); stubs for `MainTimeline`
  and `flash.filesystem` (`File`/`FileMode`/`FileStream`).
- **Tests grown with the feature:** `HFXFormatTest` (round-trip + random-bytes
  fuzz), `HookTest` (overlay/hook contract), stage-5 **marked boot** (marker
  methods prove the hook chain executes inside the *real* game ABC — commit
  `7797bbc`, Dec 15 19:05), `SaveFixture` (**Bug #4**: real 52-key save open +
  import round-trip with testable seams — Dec 15 16:59), then
  `make_stubbed_game.py` (control/treatment/marked SWFs) + `run_tests.py`
  (6-stage gate) + `verify.py`.
- **Releases:** **r1** (Dec 15 20:01) → launch crash · **r2** (Dec 15 23:03)
  → `Error #3800` remains · **r3** (Dec 16 05:11) → permission flow fixed,
  overlay fit measured against the real menu; test contract refined
  (`cdca97c`: layer must sit above *game content* — the compact debug readout
  is deliberately re-topped each frame, so the old assertion was wrong).

## Phase 3 — device failures, Error #1081, the emulator (Dec 16 05:46 → Dec 17 08:13)

- **User test of r3:** UI fits ✓ · export ✗ — filename prompt + `0b` file.
- **Error #1081 hunt** (the big one): bracket access (`obj[key]` →
  `MultinameL`) fails on device while dot access works. Root cause:
  `abcpack.graft()` pass-2 copied `RTQName*`/`MultinameL*` constants **raw** —
  operands were never remapped through `maps["string"]`/`maps["ns_set"]`, so
  after the merge every bracket access pointed into the **game's** namespace-set
  table → AIR throws #1081 the moment the export/import UI runs. Fixed in
  commit `63bfb87`; additionally `applyImport` was rewritten to dot access with
  the payload's fixed key names (this runtime rejects bracket access in
  imported code outright). Verbatim fix: see “Notable patch” below.
- **Infrastructure honesty:** six consecutive runs died instantly (Dec 16
  18:06–23:06 — *"OpenCode did not complete successfully"*), plus repeated
  4.5-hour controller caps and wiped VMs; ~5 of the user's ~10 frustrated hours
  were pure infrastructure loss, accounted for in
  [comment #7795974131](https://github.com/Jackie-SDX/SnapDragon/issues/217#issuecomment-7795974131).
- **User directive (binding from here on):** no gameplay automation — the
  emulator may only *launch to the start screen*; full play/device testing is
  the user's.
- **Emulator built anyway (redroid, Android 15, aarch64)** — three root-cause
  fixes, all in the *test harness*, none in game code:
  1. host kernel rejects `personality(PER_LINUX32)` → every 32-bit guest
     binary died in the linker → **one-byte patch of the guest 32-bit linker**
     (`movs r1,#8` → `#0`);
  2. qemu-user doesn't pass binder ioctls → 32-bit audio HAL couldn't register
     → **rebuilt qemu 10.2.1** with a generic ioctl passthrough (type `'b'`);
  3. `bootCompleted()` demanded a 32-bit zygote that can't exist here →
     **64-bit-only ABI list** (the APK is `arm64-v8a`) → `sys.boot_completed=1`.
- **r7** (Dec 17 08:12): #1081 fix + launch proof — start screen rendered,
  `HFX r4 f=ok p=12` hook tag visible, 6/6 ANEs loaded, 0 fatal logcat,
  screenshot published (`start-screen-r7.png`). (Tags r4–r6 were taken by the
  parallel #156 session.)

## Phase 4 — r8: the 0-byte export and the extension (Dec 17 08:28 → 09:36)

- **User report:** export wrote a **0-byte** file; extension had to be guessed.
- **Root causes:** (1) the success message reported the **in-RAM** payload
  size and never read the file back; (2) the dialog fallback treated "can't
  re-open to verify" as success; (3) AIR cannot prefill the Android save
  dialog → empty name field, nothing suggested `.hfxsave`.
- **Fix in `HFXBackup.as`:** primary path = direct write to
  `Download/HeroFighterX_save.hfxsave` (app picks folder + name + extension —
  no dialog); **every "Saved" is read-back verified** (size must match *and*
  first 8 bytes = `HFXSAVE1`; bad files deleted, never reported as saved);
  honest dialog fallback with a `[direct e…]` diagnostic (`e3800` = storage
  permission, `e3001` = scoped-storage refusal).
- **Side-fix:** a stale anchor in `tests/make_stubbed_game.py` had been
  **silently skipping stages 4/5** (pre-existing drift) — the game-level tests
  now actually run, which is why later marked-boot numbers are real.
- **r8** (Dec 17 09:33, sha256 `b299d6c0…`): build 5165 bodies (hook → method
  5635, original 4669 kept), verify PASS, tests 6/6 (marked boot 313/313),
  device testing skipped **on purpose** per user instruction.

## Phase 5 — user closes the loop; the save editor (Dec 17 10:07 → 14:20)

- **User device results:** r8 export ✓ non-zero file · second save prompted a
  name (file already existed → scoped-storage rewrite refusal → designed
  fallback; status carried `[direct e…]`) · **`gg.hfx saved` imported fine →
  export → wipe → import cycle CLOSED** ✓. Two follow-ups offered, **not
  built**: auto-pick `HeroFighterX_save-2.hfxsave` on refusal; auto
  storage-permission request on `e3800`.
- **New task:** text-editable save, decode/encode tool with comments,
  unlock-everything editing, full diff, authorized cleanup, *"make sure
  everything works well."*
- **Format reverse-engineered** from the fixture hexdump + `HFXFormat.as`
  grammar: `.sol` = `00 BF` + u32(len−6) + `TCSO` header + elements
  (`U29((len<<1)|1)` name + AMF3 value + `0x00` separator after **every**
  element); `.hfxsave` = `HFXSAVE1` + one AMF3 root object; U29 = ≤3 7-bit
  continuation bytes + optional 4th full-8-bit byte; date = `08 01` + f64;
  empty string `06 01`; arrays `09 U29((count<<1)|1) 01` dense.
- **Bug caught in our own encoder:** 3-byte U29 was written UTF-8-style
  (`0xC0|` prefix) — `HFXFormat` reads plain 7-bit continuations. The fixture
  never reaches the 3-byte range, so only *edited* saves (e.g. level 99000)
  exposed it. Fixed: `0x80|(v>>14), 0x80|((v>>7)&0x7F), v&0x7F`.
- **Field semantics recovered from ABC disassembly** (why the annotations are
  trustworthy): method #280 unlocks heroes on load (`pow_c[i] > 0` → level
  `value/1000`); `GetLevelCap` applies `pow_lc` (lv<5 → +4, <15 → +3, else +2;
  255/negative = uncapped; demo clamp only when `full_version=false`);
  `stages[40][16]` writer at method #343/#344 (17 = mode cleared, below
  `act_reached`); **gem is re-derived from ham on every load** (odd →
  `ham−9777`, even → `ham/4`); 22 heroes (index = ID−1); energy 4 = full,
  refill per 900 s; all 52 fixture keys annotated.
- **Tool built:** `hfxsave.py` (~1,412 lines; decode/encode/verify/info;
  JSON-superset text with `#` comments + trailing commas; encode re-decodes and
  deep-compares its own output before writing; consistency warnings for
  gem/ham, demo clamp, act/stages) + `test_hfxsave.py` (46 checks; 47 with
  `--ruffle`).
- **Full gate re-run on a rebuilt toolchain** (see infra ledger):
  `test_hfxsave --ruffle` **47/47** (fingerprints `c171f66c → feace9d1`),
  `run_tests` **6/6** (mutation guard for real, marked boot 650/650),
  `verify.py` **PASS**, `build.py` full incl. signed APK `4e14f931…`
  (v1+v2+v3).
- **Cleanup** `a713682` (user-authorized): duplicate release tarball (1.07 MB)
  + 205 generated mod-diff dirs (346 MB) deleted → `research/` 347 MB →
  1.4 MB; recoverable from git history; personal files untouched.
- **Diff:** 68 files, +41,847 vs fork `f5bd993` →
  https://github.com/Jackie-SDX/SnapDragon/pull/218.diff · full report:
  [comment #7808929577](https://github.com/Jackie-SDX/SnapDragon/issues/217#issuecomment-7808929577).

## Phase 6 — packaging (Dec 17 14:50 → 15:00)

- This `README.md` (commit `0d3ccff`), release
  **`hfxsave-tool-2026-12-17`** (`hfxsave.py`, `test_hfxsave.py`,
  `example-decoded.txt`, `README.md` — download re-verified and executed),
  links posted:
  [comment #7809933182](https://github.com/Jackie-SDX/SnapDragon/issues/217#issuecomment-7809933182).

## Phase 7 — proof-of-work maxed save (Dec 17 15:38 → 15:55)

The user asked for a demonstration run of the editor: *"edit all cards to
500, all levels to 50, all heroes unlocked and all stages unlocked"*.

- Recipe (`hfxsave.py decode` → field edits → `encode`, script kept at
  `proof/max_edit.py`): `cards_num` 20×**500**; `pow_c[0:21]` = **50000**
  (level 50; `>0` = unlocked on load) with `pow_lc[0:21]` = **255** (the cap
  must allow 50, otherwise growth would clamp); `stages` 40×16 = **17**
  (every mode cleared) + `act_reached` = **40** (consistent — the game fills
  rows `< act_reached` with 17 on load); `gem`/`ham`/`tutorial`/`intro`
  untouched. Exactly **210 changed lines**, all inside those five fields.
- Output: `proof/HeroFighterX_maxed.hfxsave` (3,602 B, `HFXSAVE1`) + `.sol`
  (3,676 B) + decoded `.txt` — also attached to the r8 release
  (sha256 `663283aa2e5bbbde…`).
- Evidence: `verify` → round-trip OK, byte-identical re-encode,
  **consistency notes: none** (both formats); battery **46/46**, `--ruffle`
  **47/47** on a freshly re-provisioned toolchain; `proof/maxed_ruffle.py`
  seeds the real `HFXBackup`/`HFXFormat` harness under Ruffle 0.8.0 → the
  maxed save opens with **52 keys**, fingerprint `c171f66c → 47912fb2`,
  full HFXFIX suite green (HFXSAVE1 export, import round trip, malformed
  rejection, flush to disk).
- In-game verification remains the user's, per their instruction.

## Phase 8 — hardening pass: structure gates + cross-field auto-fix (Dec 17, completed 18:00 UTC)

The user asked for four things: (1) the tool must never produce a save that
breaks the game — their example: act 7 battle 12 implies Taylor/Gordon
unlocked, so a high act with them still locked is a mismatch, *"except the
tool automatically fixes whatever is not correct before encoding? … your
call"*; (2) deliberate break-file tests with gates that auto-fix or clearly
report, so the build is stable enough to publish; (3) an honest answer on
*"what if I set a level to 50 at act 1?"*; (4) a plain-English explainer of
the `.txt` values + how to use/how the tool works, with the MD updated.

- **Hero-unlock schedule derived from the game's own hint strings**
  (method#178 `langWords` `<hero>_unlock` = "you have to finish stage N";
  zh 「第N話」= story act N): jenny→act 2, gordon→3, jason→4, taylor→5,
  giggs/titto/sinan→6, legge/vivian→7 ("at HARD difficulty" — nuance in
  open items). Premium-only heroes (leo, eason, iczzy, heater, raye,
  livermore, eason0, saws, azrael) are **never** derived from progress;
  yaga is special; lucas ships unlocked; drew/shawn are granted by
  `tutorial_done ≥ 10` (method#4705 grants them right after
  `SetTutorial_done(10)`). Hero IDs verified against the config's `i=`
  field (lucas 1 … azrael 22 → `pow_c` index = i−1).
- **`validate_schema()`** — all 52 keys present with the right AMF3 types
  (bool/int split, integral doubles coerced, fractional doubles rejected),
  `pow_c`/`pow_lc` ≥ 22 entries, `cards_num` ≥ 20, `stages` a matrix of
  ints. Any problem aborts with a listed reason and writes **no file**.
- **`auto_fix()`** — repairs exactly what the game would recompute on load,
  each printed as a `fixed:` note: gem/ham re-pair (method#314),
  `act_reached` clamped 0..40, `stages` padded to 40 rows + rows below act
  filled with 17 (methods#343/#344), `pow_c` clamped 0..50000 on whole
  levels (`SavePow_C_All50` = the game's own ceiling), story heroes
  auto-unlocked at level 1 when the act implies them, lucas/drew/shawn
  grants, demo level-cap raise under `full_version=false`, `cards_num`
  negatives → 0. **`--strict` turns every one of those into an error**
  instead (escape hatch: "auto-fix or say what's wrong"). Warn-only
  (file still written): unknown keys, wrong-length stage rows, all-17 rows
  above `act_reached`. Reverse coherence (hero unlocked at a low act) is a
  legitimate premium path — never flagged.
- **`verify` gained a structure line** (`structure : OK / N error(s)`,
  exit 1 on structural errors).
- **Battery 46 → 76 checks, all green**: the original suite (byte-identity,
  text format, 15 corrupt-input rejections, 20,010 + 20,007 fuzz values,
  edit simulation) plus the new gates — auto-fix of a bad gem/ham pair,
  demo-cap clamp and act/stages mismatch, warn-only cases, `--strict`
  refuse/accept, and a deliberate break-file battery (gem/ham swapped,
  act 99 → 40 / −5 → 0 / rows filled, jenny locked at act 40 → unlocked
  while azrael/yaga/leo stay locked, reverse case kept untouched,
  50500/−1000/999999 → 50000/0/50000, demo cap raise, missing key,
  extra key, five type swaps, integral-double coercion, short
  `pow_c`/`cards_num`/`stages`, wrong row length, verify structure gate).
  **The fixture and the proof save still round-trip byte-identical with
  zero fixes firing.**
- **Q3 answer — level 50 at act 1 is not catastrophic**: the loader applies
  `pow_c[i] > 0` generically with no act check (method#280), and the game's
  own `SavePow_C_All50` writes 50000 for every hero — story coherence is
  only cosmetic in the game's own data. The tool now clamps to that 50000
  ceiling anyway; the one real nuance is `full_version=false`, where the
  game clamps levels to `pow_lc` — which the tool now raises to match.
- Plain-English value table + how-to-use + how-it-works added to this
  README **and** to the decode header inside every generated `.txt`.

## Bug & failure ledger — everything that broke, and the fix

| # | Where/when | Symptom | Root cause | Fix |
|---|---|---|---|---|
| 1 | r1, Dec 15 | APK launch crash | AIR validates the packaged SWF against `META-INF/AIR/license.txt` and self-finishes on any content change (captive runtime gate) | `airgate.py` patches `libcore` inside the APK |
| 2 | r2, Dec 15 | `Error #3800` on export | raw file write without the runtime storage permission | permission-request flow before writing |
| 3 | r3, Dec 16 | black flash when overlay opens | synchronous full-stage `BitmapData.draw` inside `ENTER_FRAME` | replaced with a 500 ms timed gate + 8-frame fade |
| 4 | r3, Dec 16 | overlay doesn't fit the real menu | layout guessed vs actual menu geometry | compact layout measured/fitted to the real Options menu |
| 5 | r3 tests, Dec 16 | "layer not on top" assertion failed | test artifact: the debug readout is *deliberately* re-topped each frame | assertion corrected to the real contract (layer above game content), `cdca97c` |
| 6 | r3→r7, Dec 16 | `Error #1081` the moment export/import UI runs on device | `graft()` copied `RTQName*`/`MultinameL*` raw → operands never remapped → post-merge bracket access resolves against the **game's** ns-set table | multiname/string remap in `graft()` pass-2 (`63bfb87`) + `applyImport` rewritten to dot access |
| 7 | r7→r8, Dec 17 | export says "Saved" but file is **0 bytes** | success path used the in-RAM size, never read the file back; "can't re-open" also counted as success | read-back verification (size + `HFXSAVE1` magic), bad files deleted, honest fallbacks |
| 8 | r7→r8, Dec 17 | user must guess the filename/extension | AIR can't prefill the Android save dialog | direct write to `Download/HeroFighterX_save.hfxsave` — no dialog at all |
| 9 | Dec 16 | game-level test stages silently skipped | stale anchor in `tests/make_stubbed_game.py` (drift) | anchor updated; stages 4/5 now run |
| 10 | Dec 17 | build broke after checkpoint churn | checkpoint `224ff9b` removed `File.deleteFile()` from the stub while `HFXBackup.deleteQuietly()` needed it | `deleteFile()` restored in `stubs/flash/filesystem/File.as` |
| 11 | Dec 17 | edited saves (e.g. level 99000) failed to round-trip | 3-byte U29 written with a UTF-8 `0xC0` prefix; the reader expects 7-bit continuations | 3-byte U29 writer corrected in `hfxsave.py` |
| 12 | Dec 17 | `test_hfxsave --ruffle`: "HFXFIX: MISSING SUMMARY" | Ruffle panicked *"No compatible graphics backends"* — `libegl1` loader missing on the fresh VM | installed `libegl1 libgles2 mesa-utils` → llvmpipe under xvfb → stage green |
| 13 | Dec 17 (was open since Dec 15) | `build.py` step 5 "missing required tool: zipalign" → no `manifest.json` → gate stage 6 always skipped | Google's build-tools are x86_64; the runner is aarch64 (earlier workaround: x86 zipalign under qemu) | Ubuntu universe ships native arm64 `zipalign` + `apksigner` → full build, stage 6 runs for real |
| 14 | Dec 17 (proof run) | `playerglobal11_1.swc` download came back as a 38 KB HTML page | Adobe EOL'd `fpdownload.macromedia.com` — every URL now serves the Flash Player end-of-life notice; the Wayback copy was HTML too | a real 11.1 SWC (337,288 B, zip + `catalog.xml` verified) vendored in a GitHub LFS repo |

Design-level, not bugs: **VerifyError #1107** (two owners for one method) is
*prevented* by the entry-point clone and *guarded* by stage 6's mutation test;
the demo level-cap clamp and gem/ham coupling are surfaced as editor **warnings**
instead of silent data loss.

## Environment & infrastructure workarounds (runner-side — none in game code)

- **Ephemeral VMs:** every run starts wiped (workspace dirs churned
  `3177 → 3087 → 3127 → 3207`; `/tmp` wiped repeatedly). The re-provision
  recipe (Ruffle aarch64 nightly + Apache Flex 4.16.1 + `playerglobal32_0.swc`
  + GL/X stack + phase-1 APK) was re-run from scratch ≥3×; the source APK was
  recovered from the published phase-1 release tarball (sha256 `2c77513f…`
  matches the feasibility report).
- **Wrong-arch grabs:** first Ruffle download was x86_64 → `Exec format
  error` → aarch64 nightly. The Flex binary dist's default config still
  contains the installer token `{playerglobalHome}` → reconstructed a
  self-contained `minconf.xml` (target-player 32.0, swf-version 38, absolute
  `playerglobal` path).
- **4th wipe (Dec 17 proof run):** toolchain re-provisioned again end to
  end; Ruffle is now a proper GitHub release (`v0.8.0-linux-aarch64`), and
  Adobe's playerglobal URLs are EOL-poisoned (ledger #14) → GitHub LFS
  mirror for `playerglobal11_1.swc` + a `minconf.xml` variant with
  `target-player 11.1`. Compile + 47/47 verified after the rebuild.
- **Ruffle GL stack:** missing `libxkbcommon-x11-0` → missing Mesa GL →
  missing `libegl1` (ledger #12). Now green via llvmpipe under `xvfb-run`.
- **zipalign/apksigner:** x86-only from Google (qemu + cross-glibc workaround
  used in an earlier run) → native arm64 apt packages → `manifest.json` exists
  → gate stage 6 no longer skips.
- **Controller limits:** hard 4.5-h cap + 6 instantly-dead runs on Dec 16
  evening; checkpoint commits kept every byte of work recoverable (the branch
  never lost state across any of the wipes).
- **Emulator:** three fixes in Phase 3; after the user's directive, gates are
  launch/start-screen only — no gameplay automation ever again.
- **Web research:** search engines CAPTCHA-blocked / HTTP 402 → official docs
  fetched directly.

## Code-change inventory (file by file)

| File | What it is / what changed |
|---|---|
| `route-a/abcpack.py` | ABC reader/writer/**graft** — the core tool (`swf-abc-diff` could only read). Pass-2 multiname/string remap = the #1081 fix. |
| `route-a/swfpatch.py` | SWF container rewrite; installs the hook (clone `onEnterFrame` → `HFXEntry`, original kept as `onEnterFrame_orig`). |
| `route-a/airgate.py` | patches AIR `libcore` so the self-finish license gate accepts the modified SWF (r1 crash fix). |
| `route-a/patch_apk.py` | `zipalign -p 4` + apksigner (v1/v2/v3) sign/verify + keystore handling. |
| `route-a/build.py` | 6-step pipeline: compile feature → extract game ABC → graft + hook → rebuild SWF → sign APK → `manifest.json` (sha256 + apksigner evidence). |
| `route-a/verify.py` | ABC body/structure verification vs baseline + hook contract; 4 pre-existing baseline quirks tolerated, **0 new** allowed; feeds stage 6. |
| `route-a/src/hfxbackup/HFXBackup.as` | overlay UI + export/import flow; r8: direct `Download/` write, read-back verification, `[direct e…]` diagnostics. |
| `route-a/src/hfxbackup/HFXFormat.as` | AMF3 codec + `HFXSAVE1` container — the authoritative grammar `hfxsave.py` mirrors. |
| `route-a/src/hfxbackup/HFXEntry.as` | hook glue: tick → original → overlay relayout. |
| `route-a/stubs/*` | `MainTimeline` hook seam; `flash.filesystem` `File`/`FileMode`/`FileStream` stubs (`deleteFile()` restored — ledger #10). |
| `route-a/tests/*` | `HFXFormatTest` (round-trip + fuzz), `HookTest` (overlay/hook contract), `SaveFixture` (real 52-key save + import, `HFXFIX` fingerprint `c171f66c`), `make_stubbed_game.py` (control/treatment/marked), `run_tests.py` (6-stage gate), ANE stubs, fixture `.sol`. |
| `hfxsave.py` | the save editor — decode/encode/verify/info, self-validating encode, **`validate_schema` (structure gate) + `auto_fix` (cross-field repair, `--strict`)**, consistency warnings, the corrected 3-byte U29 writer. |
| `test_hfxsave.py` | 76-check battery (incl. the adversarial break-file stage) + `--ruffle` import-compat stage. |
| `tools/axml_dump.py`, `tools/find_save_api.py` | feasibility reproduction: dependency-free manifest dump; save-API scan of the game ABC. |
| `feasibility-report.md`, `README.md`, `batch-validation/REPORT.md` | docs: original study (Routes A–E + Route E delivery note), this file, pruning note. |

## Notable patch — the #1081 fix (verbatim from `abcpack.py:1336–1344`)

```python
elif m.kind in (
    CONSTANT_MULTINAME_L, CONSTANT_MULTINAME_LA,
):
    # MultinameL's single operand is a namespace-set index.
    # Copying it raw leaves it pointing into the GAME's
    # ns_set table after the merge, so every bracket access
    # (obj[key]) resolves against the wrong namespaces and
    # the AIR runtime throws Error #1081 on device.
    nm = Mn(m.kind, maps["ns_set"].get(m.a, m.a), m.b)
```

(Companion changes: `RTQName*` remaps its string operand, `RTQName_L*` has
nothing to remap, and `applyImport` in `HFXBackup.as` was rewritten to dot
access with fixed key names because this runtime rejects bracket access in
imported code.)

## Test & gate history — final state of every gate

| Gate | What it proves | Final result |
|---|---|---|
| `test_hfxsave.py` | byte-identical round-trips (.sol/.hfxsave/cross), text format, 15 corrupt-input rejections, 20,010 U29 + 20,007 int fuzz values, edit simulation, auto-fix gates, warn-only cases, `--strict`, adversarial break-file battery (missing key / wrong types / short arrays / coherence repairs) | **76/76** |
| `test_hfxsave.py --ruffle` | editor output opens through the real game-format path: fixture *and* edited save, 52 keys each, fingerprints `c171f66c → feace9d1` stable across runs | **47/47** at the proof pass (pre-hardening battery; not re-run — it needs the Flash toolchain, and byte-identity proves the encode output path is unchanged for clean saves) |
| `run_tests.py` stage 1 — HFXFormatTest | codec round-trip + random-bytes never throw/never accepted | PASS |
| stage 2 — HookTest | overlay/hook contract (install/visibility/stacking/error-recovery) | PASS |
| stage 3 — SaveFixture | real 52-key save open → import → flush round-trip ×2, malformed import rejected, `/`-key control | PASS (fp `c171f66c`) |
| stage 4 — game regression | patched game introduces **no new** runtime error signatures vs control | PASS |
| stage 5 — marked boot | hook chain runs every frame inside the real game ABC (frame counts vary with capture length: 313–650 seen) | PASS |
| stage 6 — mutation guard | the verifier actually catches a re-introduced two-owner method (runs for real since `manifest.json` exists) | PASS |
| `proof/maxed_ruffle.py` | the proof-of-work maxed save loads through real game code (`HFXBackup.openSave`): 52 keys, fingerprint `c171f66c → 47912fb2`, full HFXFIX suite (export/import/reject/flush) | **PASS** |
| `verify.py` | ABC bodies vs baseline + structure + hook contract | **VERIFY: PASS** (0 new vs 4 baseline quirks) |
| `build.py` | full pipeline incl. align + sign | PASS — APK v1+v2+v3 verified (r8 `b299d6c0…`; latest local rebuild `4e14f931…`) |
| Emulator launch gate | install → launch → start screen, hook tag, 6/6 ANEs, 0 fatal logcat | PASS (r7; launch-only per user agreement) |
| Device (Redmi 15C) | export → wipe → import + visual pass | **user's** — r8 cycle closed ✓ (`gg.hfx saved`); overlay visual fit approved on r3 |

## Releases

| Tag | Date (UTC) | Contents |
|---|---|---|
| `route-a-test-build-2026-12-15` (r1) | 12-15 20:01 | first export/import APK → launch crash (ledger #1) |
| `route-a-test-build-2026-12-15-r2` | 12-15 23:03 | launch fixed; `#3800` remains |
| `route-a-test-build-2026-12-16-r3` | 12-16 05:11 | `#3800` fixed + overlay fitted; export prompt/0b reported afterwards |
| `route-a-test-build-2026-12-17-r7` | 12-17 08:12 | #1081 fix + start-screen proof (+`start-screen-r7.png`) |
| `route-a-test-build-2026-12-17-r8` | 12-17 09:33 | **current APK**: 0-byte export fix, automatic `.hfxsave`, read-back verification · proof-save assets added 12-17 15:41 (`HeroFighterX_maxed.hfxsave/.sol/.txt`, `max_edit.py`) |
| `hfxsave-tool-2026-12-17` | 12-17 14:54 | the save editor: `hfxsave.py` + tests + README + example · **hardening pass re-uploaded 12-17 18:0x** (structure gates, cross-field auto-fix, `--strict`, 76-check battery, plain-English README) |

*(r4–r6 = the parallel #156 session: HFXSAVE1 clipboard, compact save UI,
red-screen fix — same pipeline, different issue.)*

## Cleanup & diff (authorized in #217)

- `a713682`: removed the duplicate release tarball (1.07 MB) and 205 generated
  mod-diff directories (346 MB) → `research/` 347 MB → 1.4 MB. Recoverable
  from git history; `results/README.md` documents regeneration; personal files
  untouched.
- Full branch diff vs fork `f5bd993`: **68 files, +41,847** →
  https://github.com/Jackie-SDX/SnapDragon/pull/218.diff (browse:
  `/pull/218/files`).

## Honest open items

- Device/visual testings remain the user's (r8 export→wipe→import cycle
  closed ✓; overlay visual pass approved on r3).
- The story-unlock schedule is read from the game's hint strings
  ("finish stage N"); for **legge/vivian** the hint says stage 7 *"at HARD
  difficulty"* — the tool treats act ≥ 7 as sufficient and does not model
  the separate `need_hard_beat` HARD-progress flag (never derived from the
  bytecode; worst case the game grants them slightly earlier than its own
  hint text, same as any premium path).
- Offered, **not built**: auto-pick `HeroFighterX_save-2.hfxsave` when a direct
  overwrite is refused; automatic storage-permission request on `e3800`.
- Unverified by design: the Shizuku route (research blocked by CAPTCHA'd
  search engines); Routes B/C were never implemented (A + E shipped).
- No APK newer than r8 — the editor never touches game code, so none is needed.


## Phase 9 — ChatGPT takeover: real-save compatibility (2026-12-17)

Baseline: `e4d7ecf6a22273d262b5325455907bf4e754af4a`; issue #217
comments #7816185177 and #7817511240; both preceding OpenCode attempts
ended at free-usage limit (runs 50124385075 and 50134331765). No r8 APK
or previous proof artifacts were changed.

### Changes and evidence

| Reported problem | Change / verification |
|---|---|
| `encode my.txt -o my.hfxsave` emitted an LSO (`00 BF`) | Output suffix now selects container; an explicit conflicting `--format` errors. Without a recognized suffix, use explicit format, decoded-source header or SOL fallback. Verify flags suffix/content disagreement. HFXSAVE1 magic independently tested. |
| Associative array at byte 676 | Reader handles mixed named/dense AMF3 arrays and references to string keys, and anonymous object trait references. Text form `array({"label": value}, [dense_values])` preserves the array type and both sections. Valid legacy fixture remains byte-identical; malformed, duplicate, cyclic and unsupported typed objects still fail. |
| Missing `iha` / `ann` | These server/ad announcement metadata keys may be absent in the user's real export; their absence is preserved rather than fabricated. Other required fields still checked. Unknown keys preserved with an honest warning; game behavior unverified. |
| Hero progression | Existing forward story coherence retained. Legacy premium labels are not proof of repack progression mechanics. Direct hero edits stay independent; no unverified Azrael-to-act-7 or reverse rule is imposed. Explicit `--complete-through-act N` advances to at least N and completes intro/tutorial; existing stage and known hero repairs then run. |
| Mission-one prompt | Original proof has `act_reached=40`, `tutorial_done=0`, `intro_done=false`. Verify/encode warns; `--finish-tutorial` sets 10 and true (without advancing acts). r8 onPicked explicitly reports "Imported! Restart the game." New separate proof differs in just those flags. |

### Termux / PC usage

```sh
python3 hfxsave.py decode HeroFighterX_save.hfxsave -o save.txt
# Edit the values in save.txt, not the comments.
python3 hfxsave.py encode save.txt -o edited.hfxsave
python3 hfxsave.py verify edited.hfxsave
# Optional: complete through act 7 and skip the intro/tutorial
python3 hfxsave.py encode save.txt --complete-through-act 7 -o progressed.hfxsave
# Optional: only mark intro/tutorial finished
python3 hfxsave.py encode save.txt --finish-tutorial -o tutorial_fixed.hfxsave
```

For the APK, select the output ending in .hfxsave (HFXSAVE1); .sol is for
the raw SharedObject. Use a distinct output filename and retain your
original backup. On r8, fully exit and relaunch after a successful import.
`--strict` still refuses implicit repairs. Explicit progression options
are separate user instructions. The 40 rows are storage slots, not proof
that all 40 are playable acts.

### Test evidence and limitations

- Baseline 76/76; phase 9 expanded battery 103/103, Python 3.13.18 in the
  Composio sandbox. Test vectors cover mixed arrays, trait/string refs,
  missing optional fields, filename/format agreement, Raye/card edit,
  explicit progression and tutorial changes, and old proof byte identity.
  Existing negative associative-array test corrected: its bytes were valid
  AMF3. Three former "no warnings" assertions now require exactly the
  expected tutorial warning, because their test save intentionally uses 1.
- The new proof `proof/HeroFighterX_maxed_phase9.hfxsave` verifies clean,
  byte-stable; it is NOT yet device-tested. Original proof remains unchanged.
- r8 HFXFormat.importPayload checks HFXSAVE1 magic before decoding and
  its own walker supports associative arrays and trait references. r8
  HFXBackup.onPicked labels open/read/parse/apply failures. Error #3003
  cannot be attributed solely to the wrong container: it may be a picker
  or file I/O failure before parsing. If it persists, capture the full
  on-screen stage and error, file name, location and size.
- Actual failing Termux files were not available. Reproductions use
  hand-assembled AMF3 vectors plus the committed fixture and proof.
  Python 3.14/Android and live AIR import not run in this sandbox; no
  emulator gameplay or new APK build undertaken. Shared object identity
  is not retained by text (existing behavior); XML, Vector, Dictionary,
  externalizable and sealed-class formats remain unsupported. Optional
  field assumptions beyond ann/iha and exact repack hero reward schedule
  require further real-save/ABC evidence. No arbitrary grant or act jump
  inferred from premium labels.
- Historic release assets remain immutable here; use the Phase 9 bundle
  or branch sources rather than the older hfxsave-tool release.


## Phase 10 — progression controls and reward investigation (2026-12-17)

Baseline: Phase 9 commit `9337427dce53240cc3dfaa5bf1e8ece49cdc20bf`.
The existing r8 APK, old proofs, and prior documentation remain unchanged.
This is an editor update, not an r9 APK.

### Evidence and scope

- GitHub r8 release asset 895059960: 58,082,001 bytes, published digest
  SHA-256 `b299d6c0dded590f7873d6ffd4deaaf5f5bb1b32556cd7cbd2873e62691765ca`.
  Metadata was verified; independent binary download was blocked by the
  connected GitHub service. That digest was not recomputed locally.
- Prior OpenCode run 50124385075 reported from ABC: method 280 loads
  positive pow_c as available; 306 grants by ID; 307 grants by star;
  282 checks heroes remaining in a star tier; 180 applies stage reward
  rules; 4681 checks the reward and calls the star-based grant. The old
  run also reported act advancement when the last stage is cleared.
  These are prior-run findings, not a fresh disassembly. They suggest
  that already-owned heroes may be excluded from a star-tier reward
  pool, but the exact selection and duplicate-award outcome are not
  independently verified. No fixed Azrael-to-act mapping was invented.
- The 40 x 16 matrix and whole-row value 17 convention are established
  by the existing fixture/analysis. The previous text labels assigning
  specific columns to modes were not independently proven. New text
  shows raw column numbers rather than presenting those labels as fact.
  The exact raw counter for an individual battle needs real evidence.

### New operations

```sh
# Select heroes by name, no act jump. Canonical "heater"; Hester is an alias.
python3 hfxsave.py encode save.txt --set-hero Azrael=50 --set-hero Raye=1 -o edited.hfxsave

# If you manually set every one of Act 5's 16 cells to 17,
# infer completion of Acts 1 through 5.
python3 hfxsave.py encode save.txt --infer-completed-acts -o edited.hfxsave

# Compare two real backups taken around exactly one battle clear.
python3 hfxsave.py progress-diff before.hfxsave after.hfxsave
```

The comparison reports exact stage row and column changes, act progress,
tutorial state, relevant counters, and named hero/card changes without
printing player identifiers. Take a second before/after pair around the
next battle in the same act: a stable column advancing 1 -> 2 -> 3
supports the sequential-counter model. A single pair cannot establish
the model, difficulty encoding, or stage prerequisites conclusively.

**Conditional battle policy:** if those comparisons establish that
column C is a sequential battle counter (0 = none, 1..16 = cleared
count), the following commands are available. Replace C with the
confirmed zero-based column, not a guessed value.

```sh
python3 hfxsave.py encode save.txt --complete-through-battle 5:3 --battle-column C --dry-run -o edited.hfxsave
python3 hfxsave.py encode save.txt --complete-through-battle 5:3 --battle-column C -o edited.hfxsave
# Or, after manually changing the counter inside the text:
python3 hfxsave.py encode save.txt --infer-battle-progress --battle-column C -o edited.hfxsave
```

Under that policy, reaching Act 5 battle 3 clears earlier act rows,
raises act_reached to at least 4, updates only the selected counter in
Act 5, and leaves later acts unchanged. Existing higher progress is
not reduced. Fully marked rows can advance the completed-act count;
a single value of 17 does not itself establish a full act. Explicit
battle completion also finishes intro/tutorial; inference alone keeps
those flags unchanged and retains the prior warning. Known story
hero repairs still apply; the editor does not predict unverified
star-tier rewards or automatically advance acts for a named hero.
Setting a hero to level zero may be reversed by existing tutorial or
story coherence repairs. --strict rejects implicit repairs, and
--dry-run does not write. The output is written atomically after
round-trip validation; an existing file is retained if validation fails.

### Tests

- Phase 9 baseline: 103 passed. Phase 10: **132 passed, 0 failed**.
  New tests include manual and explicit battle completion with a
  synthetic column-4 counter, full-row inference, isolation of later
  rows and unrelated cells, non-regression of progress, strict mode,
  named heroes, malformed parameters, unchanged output on rejection,
  dry-run, and progress-diff. Column 4 in the tests is an explicitly
  hypothetical policy, not a claim about HFX.
- Real fixture and previous maxed proof remain compatible. Tests
  were run in the Composio Python sandbox, not in the AIR runtime,
  Android or Termux. No emulator gameplay attempted; no fresh APK
  built. The previous Phase 9 limitations remain open.
- No automatic battle inference is enabled by default until real save
  pairs or independently inspected ABC establish the mapping. This is
  intentional to avoid corrupting legitimate alternate-mode progress.


---

## ChatGPT takeover ledger — full handoff and reproducibility record

**Scope and authority:** issue [#217](https://github.com/Jackie-SDX/SnapDragon/issues/217),
PR [#218](https://github.com/Jackie-SDX/SnapDragon/pull/218), existing branch
`oc/session-217`. This section records the takeover through the decision to
establish Phase 11 (17 December 2026). Earlier sections are retained
verbatim, including historical statements subsequently superseded by this
ledger. No merge to main, force-push, deletion, APK rebuild or OpenCode
continuation has been authorized or performed as part of these passes.

### T0 — read-only takeover and stop condition

- The user's request was to recover the entirety of #217, including task,
  comments, previous runs, progress and the two unfinished requests, then
  present a plan before changing anything. Native GitHub and connected
  Composio account were used; the issue, all 83 comments, PR #218 (117
  commits at takeover), related foundational research #198, branch,
  workflow jobs and preserved session-artifact metadata were retrieved.
- The branch head was
  `e4d7ecf6a22273d262b5325455907bf4e754af4a`. The functional APK was r8,
  previously tested by the user on Redmi 15C (export, clear data, import).
  The Python editor was at a reported 76-check baseline.
- Runs [50124385075](https://github.com/Jackie-SDX/SnapDragon/actions/runs/50124385075)
  and [50134331765](https://github.com/Jackie-SDX/SnapDragon/actions/runs/50134331765)
  ended without completing their development request. Job logs
  (154554722884 and 154589695934 respectively) explicitly report:
  "Free usage limit reached. Connect a provider or subscribe to OpenCode
  Go to keep going, or switch models." A successful controller job is
  not a successful agent task. The last session export
  [artifact 17153393267](https://github.com/Jackie-SDX/SnapDragon/actions/runs/50134331765/artifacts/17153393267)
  was located (~29.6 MB), not fully extracted. No claim that every
  historic run log or native session record was independently audited.
- The takeover plan was approved by the user before Phase 9 writes.
  The standing instruction is to avoid spending hours playing through
  an emulator; the user handles real-device gameplay checks. Automated
  tests, bytecode analysis and bounded runtime smoke tests remain in scope.

### T1 — the exact outstanding user reports

| Report | Expected outcome |
|---|---|
| Genuine exported file rejects associative string-keyed array at byte 676 | Decode and re-encode without discarding either part of the array |
| Encoding to my.hfxsave wrote 3594 bytes / 52 keys / SOL | Write actual HFXSAVE1, not a renamed SOL |
| Re-encoding game export reports missing iha and ann | Allow their absence; retain required data |
| Edited save import Error #3003 | Diagnose the actual open/read/parse/apply stage; do not assume it is solely format |
| Unlock any named hero, independent of natural unlock point | Preserve chosen level and avoid unrelated story jumps; determine later reward behavior |
| Mark Act 5 Battle 3 completed | Automatically complete prior acts and prior battles, without completing later battles |
| Advanced proof initially prompts for mission one | Investigate runtime refresh and intro/tutorial flags |
| Second export may require manually naming file | Improve UX only with evidence; r8 remains the working baseline |

The exact failing Termux exports (`test.hfxsave` and
`HeroFighterX_save.hfxsave`) were not supplied to ChatGPT. Synthetic
reproductions are explicitly distinguished from these original files.

### T2 — Phase 9 engineering record

Commit [9337427](https://github.com/Jackie-SDX/SnapDragon/commit/9337427dce53240cc3dfaa5bf1e8ece49cdc20bf).
Five changed paths: editor, test suite, this README, and new separate
`proof/HeroFighterX_maxed_phase9.hfxsave/.txt`.

1. Retrieved exact checkpoint editor (69,511 bytes), test suite
   (28,824 bytes), README (37,759 bytes), HFXFormat.as (19,446 bytes),
   HFXBackup.as (45,629 bytes), 3,594-byte real SOL fixture, and old
   maxed proof assets. Ran untouched baseline: 76 passed / 0 failed
   under Composio Remote Workbench Python 3.13.18.
2. Identified Reader.array rejection of any associative section; added
   AmfArray, separate dense/named representations, reader/writer
   support, text parser/rendering, type-strict comparison and cycle
   checks. Plain arrays retain the original list type. Anonymous
   object trait references supported. String-reference and malformed
   fixtures tested; aliases/sealed/externalizable/other unsupported
   AMF3 types remain rejected. Noncyclic shared object identity is not
   retained by text, an existing limitation. No blanket claim of
   losslessness across arbitrary AMF3.
3. Changed encoder selection precedence: explicit compatible format,
   recognized output extension, decoded source header, then SOL
   fallback. Conflicting explicit suffix/format fails; verify detects
   mislabeled containers; input text cannot be overwritten by encode.
   HFXSAVE1 magic checked separately from semantic round-trip.
4. Marked ann/iha optional (announcement/ad metadata), retained required
   schema/type checks, preserved unknown fields with an honest warning
   rather than asserting the game always drops them. Revalidated
   structural correctness after auto-fix. Existing hero/card/stage
   consistency behavior retained. In-place row filling preserves named
   properties.
5. Inspected r8 source contract: HFXFormat.exportPayload writes magic
   plus ByteArray AMF3 object; importPayload checks magic, wellFormed
   then readObject. Walker accepts associative arrays and trait refs.
   HFXBackup.onPicked distinguishes open, read, parse, apply and reports
   "Imported! Restart the game." Error #3003 can occur at file I/O before
   parsing. No live AIR run in this pass.
6. Original maxed proof had act_reached=40, tutorial_done=0,
   intro_done=false. Added --finish-tutorial and --complete-through-act;
   warn about advanced progress with unfinished flags. The new proof
   changes only tutorial_done to 10 and intro_done to true; 3,602 bytes,
   SHA-256
   `c3ed298cd16f1f2a156758819ad1f7bcc412ddc54a75aa2d5f853e531c1eaace`.
   Verify structure OK, semantic and byte-identical round-trip, no
   consistency notes. Old proof retained byte-for-byte. New proof not
   imported on device.
7. Regression history: first test insertion had an unbound local H
   import; corrected. Intermediate codec battery 99/99. New tutorial
   warning caused three old assertions expecting zero warnings to
   fail (100 passed, 3 failed); tests revised to require exactly the
   expected warning, not suppress unrelated errors. Final 103/103.
   Clean ZIP extraction independently reran 103/103.
8. Package HFX-save-tool-phase9.zip: 77,004 bytes, SHA-256
   `0bae2b404d9b3a330c35c46308bde91238cf78a55446989ad79487dfb91f3156`;
   editor, suite, README, decoded example, 699-line diff, fixture,
   original proof and separate new proof. Commit performed on the
   existing session branch with no force and zero retries, after
   checking baseline head. Final remote sandbox verification crashed;
   branch head and commit diff were checked via native GitHub, and the
   ZIP was recovered and uploaded. Historic release assets were not
   replaced. Package link was delivered in chat; temporary service
   URLs are not permanent repository releases.

### T3 — clarification of user requirements after Phase 9

User explicitly asked whether tests were executed, whether individual
battle prerequisites were implemented, whether early hero unlocks work
and what happens on the later normal reward, and whether r8/r9 had been
inspected. Answer: actual sandbox Python tests; not Termux, Android,
Ruffle or Dots. Battle-level prerequisite inference was not yet complete.
Direct hero editing works at the save-data level; duplicate reward path
not proven. Source files were inspected, not APK bytes. r8 is the APK,
Phase 9 is editor development (not r9). User then granted full autonomy
for substantial further work.

### T4 — Phase 10 engineering record

Commit [94d74c9](https://github.com/Jackie-SDX/SnapDragon/commit/94d74c969d02ebc72bd7cfb63dd30a036152eab9).
Three changed paths (editor, suite, README). Baseline rerun: 103/103.

- Read prior bytecode-investigation evidence. Methods reported: 178
  configuration, 180 rule parameters, 280 load, 282 CheckHeroLeft_star,
  306 GetHeroWithId, 307 GetHeroWithStar, 343 ReplaceGameProgress,
  344 EarnGameProgress, 4681 clear/reward flow, 4705 tutorial finish.
  Other reported star-grant call sites include 4669, 4691, 4794.
  A stage rule can request a 3/4/5-star hero; 255 is reported default
  no-award sentinel. These were old investigation findings, not new
  disassembly. In particular, exact state filters, star tiers,
  eligibility/selection, duplicate reward, all per-stage rule mappings
  and mode/counter/difficulty meanings remain to be verified.
- Removed misleading provisional column names from decoded row notes.
  Retained earlier story hint-derived forward hero repairs (including
  unresolved hard-difficulty condition for Legge/Vivian); no reverse
  hero-to-act assumption. Do not confuse 40 storage rows and 16 cells
  with the actual number of playable acts or battles.
- Named --set-hero NAME=LEVEL supports 22 canonical names, case
  insensitive, Hester alias for heater, 0..50, repeated distinct
  targets. Raises finite caps if necessary, preserves unrelated fields.
  Rejects duplicate names/aliases and invalid inputs. Zero-level edits
  may be reversed by existing tutorial/story coherence rules.
- --complete-through-battle A:B --battle-column C and
  --infer-battle-progress --battle-column C implement an **opt-in
  hypothetical sequential counter policy**, not a verified HFX layout.
  Acts 1..A-1 filled via existing repairs, selected counter increased
  to at least B, unrelated current-row cells and later rows unchanged.
  Existing greater progress not lowered. Explicit target completes
  tutorial; inference alone preserves flags. Column must be supplied;
  invalid rows/counter values/parameters rejected. Default encode
  does not use this policy. Test column 4 is synthetic, not a fact.
- --infer-completed-acts handles whole 16-cell rows of 17 without any
  column guess; a single 17 is not a fully cleared row.
- progress-diff compares two decoded real save snapshots, reports raw
  stage coordinates, hero/card values, relevant flags/counters and
  cache change, omits player identifiers. Compare consecutive clear
  events before choosing a counter policy; single comparison may be
  ambiguous. --dry-run validates without writing. Atomic output uses
  temporary file, flush/fsync and replace after validation.
- A connection dropped during patch execution; recovered working copy
  and confirmed no duplicate patch. 103 original checks still passed,
  new progression/hero tests reached 130/130, full-row checks brought
  final 132/132. Clean ZIP extraction reran 132/132.
- Package HFX-save-tool-phase10.zip: 74,158 bytes, SHA-256
  `695a9a23b3e65b18ed4c0d37fd48b05a32ba1b13ca8342589c0b65cb6a13d1ff`,
  551-line unified diff, editor, tests, README, example, original
  fixture and two previous proof saves. Branch head verified after
  commit. Package uploaded; no release replacement, APK rebuild, merge,
  or OpenCode run. Original working proof preserved.

### T5 — APK acquisition attempts and decision to change laboratory

The r8 release is asset 895059960 (58,082,001 bytes), published digest
`b299d6c0dded590f7873d6ffd4deaaf5f5bb1b32556cd7cbd2873e62691765ca`.
The metadata is verified; the following attempts did **not** establish a
local APK with independently verified hash.

| Attempt | Observed result |
|---|---|
| GitHub native release metadata / Composio asset metadata | Success; metadata only |
| Composio GitHub proxy GET with Accept: application/octet-stream | 403, ToolRouterV2_ProxyExecutionDisabled (toolkit allow/deny list) |
| Composio Remote Bash curl -fL with output in /mnt/files | HTTP 200, 58,082,001 reported bytes; next command found no APK |
| Remote Workbench subprocess curl -fL to same location | Exit 23, HTTP 200 and expected bytes reported; Path.exists false |
| Remote Bash retry with /tmp | Composio MCP returned HTTP 403 before successful verification |
| Standalone E2B / Dots | No separately connected E2B tool; no Dot run invoked |

The curl result indicates a reachable endpoint but not a persisted,
valid file. The exact reason for the write failure is unverified.
Do not treat metadata or byte counters as disassembly. No secret
extraction, permission circumvention or public redistribution was
attempted. The user suggested curl after the API failed; OpenCode had
previously run inside GitHub Actions. The chosen next architecture is a
dedicated conventional GitHub Actions workflow, ChatGPT directing via
GitHub/Composio, without OpenCode AI credits. GitHub permissions,
Actions minutes and toolchain availability still apply. User approved
proceeding, explicitly requiring this README update first.

### T6 — Phase 11 acceptance gates and continuity handoff

1. Preserve branch and r8. Separate documentation commit first; then
   narrowly scoped laboratory workflow/script, no unrelated workflows
   modified. Prefer branch-scoped trigger, read-only token, bounded job,
   no release publishing or APK changes.
2. Fetch exact r8 release asset with authorized GitHub credentials if
   needed; verify byte count and independently compute the published
   SHA-256 before extraction. Record SWF names and hashes.
3. Reuse committed ABC parser/disassembler; emit real method evidence
   and call sites for reward, progress, stage rule and tutorial logic.
   Distinguish method names/indices and byte offsets from interpretation;
   don't infer a complete map from string hints alone.
4. Re-run the full editor suite, collect logs and compact research
   artifacts. Runtime/Ruffle test is a separate gate: run only when
   actual compatible tooling is available, and report skips as skips,
   not passes. No lengthy emulator gameplay.
5. Determine exact battle counter/difficulty encoding, natural rewards
   and duplicate-owned hero handling before enabling any unverified
   defaults. Test actual saves and import on Redmi 15C separately.
6. Still outstanding: Android Error #3003 stage, real failing files,
   automatic repeated-export naming, complete star/hero/stage mapping,
   earlier battle completion semantics, hard-difficulty gate, genuine
   runtime refresh and import checks. Python 3.14/Termux not yet
   directly tested. The 132-check suite proves tested editor behavior,
   not complete game compatibility.
7. This repository ledger is the durable takeover record. Do not
   assume transient assistant memory or remote sandbox state persists.



### T7 — Phase 11 laboratory implementation and first successful real r8 analysis

Laboratory commit [8dd1ffd](https://github.com/Jackie-SDX/SnapDragon/commit/8dd1ffde7edecc589470790cb081ec2b1b076460)
added `.github/workflows/hfx-laboratory.yml` and
`research/hfx-backup/tools/hfx_lab.py`. The previous documentation-only
commit [57c2e5e](https://github.com/Jackie-SDX/SnapDragon/commit/57c2e5e5aa10052d2d71262d54e574cb087821bf)
was made first as requested; README grew 47,447 -> 62,336 bytes,
242 appended lines, with the original bytes intact.

The new workflow is narrowly scoped to pushes of its two files on
oc/session-217, with a manual dispatch declaration (GitHub may require
the workflow on the default branch for manual dispatch; no main change
made). Read-only contents permission, checkout credentials not persisted,
15-minute timeout, direct curl with authenticated gh release fallback,
size/hash checks, Python 3.13 regression run, targeted disassembly and
evidence-only artifact retained 14 days. It does not use OpenCode,
modify APK or release assets, or upload whole APK/SWF binaries.
The script uses the repository's existing SWF/ABC parser and resolves
method owner traits, bytecode offsets, instruction matches and context,
preserving hashes and completeness status. Relevant named methods and
prior method-index candidates are dumped in full; other matching methods
have contextual excerpts. No claim that all game code was interpreted.

Local synthetic laboratory validation: script compiled and YAML parsed.
Synthetic ZIP/SWF/ABC with four anchors and one matched instruction
rejected under the real r8 hash gate, then extracted successfully with
test-only expected hash and size. Initial isolated-parser test lacked
container.py; loaded its actual repository dependencies and refreshed
import caches, then the synthetic end-to-end test passed. The test-only
hash override was not committed.

**First laboratory run:**
[50155028957](https://github.com/Jackie-SDX/SnapDragon/actions/runs/50155028957),
job 154662511536, push event, laboratory commit above. Job completed
successfully on 17 Dec 2026 UTC. Observed results:

| Gate | Result |
|---|---|
| Checkout and Python setup | PASS |
| Existing regression battery | 132 passed / 0 failed |
| Download / exact size / SHA-256 | PASS, 58,082,001 bytes; digest matches r8 |
| SWF/ABC parsing | PASS, 27 SWF entries, 0 parse errors |
| Game ABC identification | swf5-abc0, all four required anchors found |
| Targeted disassembly | 78 relevant methods, 1,387 matching instructions; all 78 complete |
| Ruffle runtime gate | SKIPPED, compatible Ruffle/Flex/config/Xvfb not provisioned |
| Evidence artifact | Uploaded and separately retrieved/verified in ChatGPT container |

The main game SWF is assets/HeroFighterX_FullVer.swf, FWS v28,
35,021,797 bytes, SHA-256
`f066ae625826d2976d5d378e069f9c268a6e86ac9cabfa97927a7304562e9713`.
Its ABC is 1,384,044 bytes, SHA-256
`80087e89dc59d3bc97f21b714bcb257d30a84873f208fffe85da04fd8c7bf152`,
5,636 methods, 5,165 method bodies, 896 classes. This is independently
extracted evidence from the actual r8 release bytes, not metadata alone.

Evidence archive:
[17163121944](https://github.com/Jackie-SDX/SnapDragon/actions/runs/50155028957/artifacts/17163121944),
376,266 bytes, SHA-256
`d793eb4ff447bba5b8ef3ce9b4c3e6b3f86e76285e9cb70d63cf8a7c5c6fae85`.
Download through native GitHub connector succeeded; local archive hash
matches GitHub. Contains manifest, method index, instruction references,
selected full method disassemblies, Python test log, runtime-skip log
and APK hash record. Artifact expires 31 Dec 2026; workflow can regenerate
it. Node 20 action deprecation warning observed (runner used Node 24);
not a test failure. Runtime gate's successful step status only means
the skip-reporting step ran, not that AIR/Ruffle passed.

#### Verified reward behavior — supersedes prior uncertainty

Direct review of downloaded evidence, swf5-abc0:

- #282 CheckHeroLeft_star at 001b–0039: candidate state != 'a'
  AND candidate stars == requested tier; returns true on match, false
  after exhaustion. Already available heroes do not satisfy this check.
- #306 GetHeroWithId at 000f–001c branches to 00d8 returnvoid if
  target state == 'a'. Otherwise writes c=level*1000, lv, lc from
  GetLevelCap, state='a', persists pow_c/pow_lc, flushes. Thus direct
  grant does not overwrite an already available hero.
- #307 GetHeroWithStar: minimum grant level 2 (0021–002b);
  five-star branch explicitly checks Yaga (0034–0043), Iczzy/Raye/Heater
  (0113–0152), and Livermore (01c4–0217). It shuffles candidate
  arrays, then checks state != 'a' and matching stars at 0353–0381
  before grant. Other tiers use normal/referral sequences and the same
  state/star test at 04d3–0501. If no candidate, returns 'lucas'
  (0488/0612) without executing the grant branch. Existing owned
  heroes are not reset by these verified grant paths.
- #178 cinit contains normal and referral hero sequences at
  04b1–0500; five-star pool and three-hero subset at 0503–052b.
  Special five-star choices are not simply one fixed hero per act.
- #180 SetRuleParameters at 0319–035a actually handles 3, 4, 5
  **and 6** star reward rules; 035d–0379 checks remaining candidates
  and sets 255 when none are eligible. Earlier descriptions omitted
  the six-star rule. #4681 GamePlayRun 3e6c–3eb0 checks
  add_hero_when_clear and CheckHeroLeft_star before GetHeroWithStar.
- Conclusion for early unlock: a later normal reward can go to another
  eligible hero rather than resetting the already available hero, or
  be skipped when no candidates remain. This is static evidence for
  these functions, not a real gameplay test of every reward path.

#### Verified progress encoding — critical correction to Phase 10

- #376 Game::C cinit at 00a5–00c7 initializes tutorial=0, duel=1,
  mission=2, story=3, battle=4. #178 creates stages 40x16 at 08f7–08fb.
- #4681 GamePlayRun 3b3d–3b86 compares stages[playing_act][playing_mode]
  against playing_round+2 and increases the cell to that value if
  lower. 3ce1–3d03 compares the zero-based round against the
  stage_setting[act][mode].length-1. This is a highest-unlocked-round
  encoding: 0 locked, 1 first round available, 2 first round cleared,
  3 second cleared, 4 third cleared. For Act 5 Battle 3, actual
  zero-based cell stages[4][4] must reach **4**, not 3.
- #4681 4176–43b9 walks stage_setting[act][mode][round] and checks
  prerequisite mode and round in entries [2] and [3]; it can unlock
  another mode by setting a previously zero cell to 1. 3fad–40be
  also checks non-story prerequisites before opening story.
  4444–4514 advances act_reached in story completion flow and saves.
  need_hard_beat is updated in the nearby training/story branches;
  full difficulty semantics still require analysis.
- **Do not use the hypothetical Phase 10 battle-counter commands on
  real saves yet.** They used B directly, not B+1, and did not model
  cross-mode stage_setting prerequisites. The verified mode number
  and encoding must replace that policy; reconstruct stage_setting
  (initialized in #178 through 40ab) and actual round bounds first.
  Default Phase 10 encode does not activate that hypothetical policy.
  Full-row inference and named hero edits remain separate.

Next engineering gate: extract the stage_setting literal, model actual
cross-mode dependency closure and reward rules (including variable
round counts and tier 6), repair the editor's off-by-one experimental
policy, add real bytecode-derived tests and run both regression and
runtime gates. Do not declare the overall project complete merely
because the static laboratory run passed. No r9 APK built, no main
merge, no OpenCode credit used. The user still needs genuine
device-save and import acceptance.



### T8 — Phase 12: r8-derived intelligent progression editor

Supersedes the hypothetical counter model in T4/Phase 10. Analysis uses
the checksum-verified Phase 11 evidence archive 17163121944; the exact
stage_setting literal from Data::Global cinit #178, 0cf6..40ab, was
evaluated as a constrained stack expression (pushbyte, pushstring,
getlex, dup, add, newarray). No game code execution was needed to extract
this literal. Symbols s_tutorial through s_training resolve to 0..7
at 097d..09ba. Result: nine configurations; seven static acts with 316
rounds, two dynamic templates excluded. Counts by mode in order
tutorial, duel, mission, story, battle, tournament, VS, training:

| Act | Counts |
|---|---|
| 1 | 6,3,3,1,3,0,0,1 |
| 2 | 0,6,4,1,4,1,6,1 |
| 3 | 0,12,6,1,6,1,12,1 |
| 4 | 0,16,12,1,8,1,16,1 |
| 5 | 0,16,12,1,9,1,16,1 |
| 6 | 0,16,12,1,12,1,16,1 |
| 7 | 0,16,16,1,16,1,16,1 |

The standalone editor embeds a compact r8 table (prerequisite mode.round,
255/255 = no explicit prerequisite, 254/254 = story's all competitive
modes gate; +3/+4/+5/+6 = star-tier reward opportunity). The lab now
independently extracts that literal from the actual APK and compares every
token against the embedded table; mismatch fails the workflow.
Previous rounds in a mode plus cross-mode prerequisite closure are
completed monotonically. Story requires all non-tutorial/non-training
competitive modes in the act (GamePlayRun 3fad..4161); completing story
advances act_reached. The game writes round index+2 on victory
(3b3d..3b86). Prior act rows follow the existing sync convention of
16 values of 17 (ReplaceGameProgress #343, 02b4..031d; EarnGameProgress
#344, 0133..018b). These are sync conventions, not proof that normal
load itself writes them. A newly available mode gets raw 1, not a
fake clear. Existing higher valid progress is not lowered.

Examples (Termux or PC, no external table file needed):

```sh
python3 hfxsave.py stage-plan 5:battle:3
python3 hfxsave.py encode save.txt --complete-through-battle 5:3 -o edited.hfxsave
python3 hfxsave.py encode save.txt --complete-through-stage 5:mission:3 -o edited.hfxsave
python3 hfxsave.py encode save.txt --complete-through-battle 5:3 --set-hero Azrael=50 --dry-run -o edited.hfxsave
```

Act 5 Battle 3 from fresh data: act_reached=4; first four rows all 17;
Act 5 row [0,6,4,0,4,0,6,1,0,0,0,0,0,0,0,0]. This marks duel 1..5,
mission 1..3, battle 1..3 and VS 1..5 completed, and training available.
Story and tournament remain locked; later acts untouched. Battle 4 is
not cleared, and additional cross-mode gating may still lock it.
Intro/tutorial complete; need_hard_beat reaches 2 on inferred prior story
completion (the flag is not proof of a difficulty win). Specific named
hero edits survive. Default encode now infers verified completed raw
counters in static acts; --no-progress-inference opts out of the new
inference (older structural repairs still apply). --infer-battle-progress
enables strict validation; legacy --battle-column 4 accepted, other
columns rejected. The full-row legacy inference option remains explicit.
Invalid/out-of-model rows are preserved by ordinary encoding rather than
guessed, and explicit targets on those rows fail. Dynamic act 8+ targets
are rejected, while old high-act proof files remain compatible.
The old complete-through-act option continues to accept 0..40 storage
rows for compatibility; prefer the verified stage commands.

Removed hint-derived fixed hero-to-act grants (Jenny etc.) as not
supported by actual star-tier selection. Only known starting Lucas and
tutorial Drew/Shawn grants remain. Random/star-sequence choices, currency
rewards and adaptive stage_lv/difficulty caches are **not** simulated;
reported reward opportunities do not grant a specific hero. Actual
gameplay and user save testing still outstanding. No APK or old proof
changed, no main merge. The first patch attempt stopped on a mismatched
source-string indentation anchor; corrected and completed the patch.
Initial old suite result 113 pass / 19 fail (obsolete counter and
fixed-hero expectations, and a cascading file-overwrite assumption).
Updated obsolete assertions to the verified behavior, preserving unrelated
checks. Final sandbox battery 456 pass / 0 fail, including 316 individual
closure/idempotence tests, no regressions of established codec/format
behavior, invalid-target checks and explicit no-inference mode.


#### Phase 12 independent CI result and runtime follow-up

Commit 9c123ba7903d0a00af7a82e698de27cd1feabe39, workflow run
[50159510182](https://github.com/Jackie-SDX/SnapDragon/actions/runs/50159510182),
job 154678289919 completed successfully: **456/456**, r8 hash verified,
`R8 STAGE TABLE: 316 rounds; exact editor match: True`.
[Evidence 17166260542](https://github.com/Jackie-SDX/SnapDragon/actions/runs/50159510182/artifacts/17166260542)
(378,337 bytes, SHA256
`37d9e421a601330abd38a68b7ce110f336ee4cd6bf4cc9a5ea399c41f293af22`).
Ruffle prerequisites absent in that run. Separate committed proof
`proof/Act5_Battle3_phase12.hfxsave` (3,524 bytes, SHA256
`9710e7ad3059e29bc7f1acdf1ec97697b77be3fd3ffde3e62c04f8bee9424194`)
is the fixture advanced through Act 5 Battle 3 and Azrael level 50;
verified format, structure, byte-identical re-encode and no consistency
notes; NOT a genuine device export. Preserve your current save before
importing any proof.

The same lab workflow is extended with a bounded runtime attempt. The
provisioning script uses Ruffle 0.8.0 x86_64 and the SHA256 from release
metadata, official Apache Flex 4.16.1 archive and SHA512 sidecar, and
the previously used playerglobal 11.1 LFS mirror pinned to commit
c8be0ad99763291781e65a4d279d45d0ec59c77b with verified pointer SHA256
and length. Only compiler and runtime dependencies, no APK rebuild.
The generated AS3 harness passes the editor's actual HFXSAVE1 bytes
through HFXFormat.importPayload and HFXBackup.applyImport, checks
progress/hero data, missing optional metadata and mixed arrays,
re-exports and reads the flushed SOL independently in Python. Runtime
gate is distinct from real Android AIR: it compiles the existing
backup source with the existing AIR stubs. Failure or unavailable
toolchain is not a pass. No gameplay emulator session.


Runtime provisioning attempt [50160579576](https://github.com/Jackie-SDX/SnapDragon/actions/runs/50160579576)
(job 154682097796, commit 5262d0e): 456/456 and bytecode table exact match
again; Ruffle binary SHA verified; compiler provisioning failed with
curl exit 22 / HTTP 404 before runtime. Official archive directory
https://archive.apache.org/dist/flex/4.16.1/binaries/ confirms the
historical release publishes .asc and .md5, not .sha512. Corrected
provisioner to verify Apache's PGP signature against official KEYS
and published MD5; record computed SHA256. No integrity bypass.


#### Current Phase 12 checkpoint

The second runtime workflow [50160974079](https://github.com/Jackie-SDX/SnapDragon/actions/runs/50160974079)
at commit 5fb33e0684dad682aa0054761fcacda2e6779b66, job 154683502893,
has completed the Python regression, APK acquisition/checksum and
static stage-table gates successfully. At the last observed status the
runtime provisioning step was in progress; direct runtime import was
not yet executed. Do not interpret this as a runtime pass. The earlier
successful static run remains the verified release checkpoint.
The static evidence ZIP was independently downloaded into the ChatGPT
container and its SHA256 matched the GitHub digest. The Phase 12 editor
ZIP was extracted into a fresh directory and reran 456/456; its earlier
snapshot was uploaded for download. Runtime scripts need the complete
repository and compiler prerequisites; the standalone editor itself
needs only Python. The original r8 and previous proofs are untouched.


#### T9 — Story completion clarification and completed runtime result

User confirmed the intended rule: clearing Story 5 means Acts 1–5
are completed and Act 6 becomes accessible. Phase 12 implements this
with `--complete-through-stage 5:story:1`: all required competitive
rounds of Act 5 and prior acts are completed, act_reached becomes at
least 5, earlier rows follow the 17-fill convention, and higher
progress is preserved. This is covered by the named regression
"story completion advances act and leaves later rows alone" plus
the per-round closure tests. Training/tutorial availability is
distinct from competitive story prerequisites; the previous-row
17-fill is a storage convention, not proof of individual normal
gameplay wins. No random hero/currency reward or actual hard-mode
victory is simulated. The next act is reachable, not marked cleared.
Android visual confirmation remains outstanding.

Runtime workflow 50160974079 (job 154683502893, commit 5fb33e0)
has now COMPLETED with overall FAILURE. This supersedes the preceding
in-progress checkpoint. Static regression 456/456 and exact match of
all 316 r8 rounds passed again. Ruffle SHA256, Flex PGP signature and
published MD5, and pinned playerglobal SHA256 all passed; Flex observed
SHA256 17fda7ac8d3e476cad3127f345455ef316acfb87c6f4322e5897bd8d9b09388e.
Toolchain successfully provisioned. Actual source-level Ruffle harness
executed seven passing runtime checks:
1. Python HFXSAVE1 proof parsed with expected stage/hero values.
2. applyImport proof succeeds.
3. Proof fields persisted in SharedObject.
4. Missing optional fields and named/dense arrays parsed.
5. applyImport mixed variant succeeds.
6. Mixed arrays and absent metadata persisted in the in-process object.
7. Runtime re-export/import retains proof and named array values.
Final independent Python comparison of the flushed SOL FAILED:
only changed top-level key reported was phase12_assoc, the synthetic
nested associative-array test field. Cause remains unverified; inspect
runtime serialization and Python comparison (including numeric types,
ordering and nested named properties) before changing either codec.
Do not report full runtime success or attribute this to Android AIR.
The seven passes establish source-level runtime checks, not full
disk round-trip fidelity or on-device gameplay.

Evidence: https://github.com/Jackie-SDX/SnapDragon/actions/runs/50160974079/artifacts/17165973262
380296 bytes, SHA256 f6b7d5e0c3c0e6773cf73c139fedc58c492dbc5fdaf8b2f00ecc7ab414fc4020.
Next gate: diagnose the single associative-array disk discrepancy with
type-aware nested diff and a fresh-process readback; retain prior
fixtures and all existing tests. No APK or editor changes in this
documentation-only checkpoint.


#### T10 — OpenCode handover and separate damage-overflow candidate

User requested all updates on oc/session-217 for OpenCode issue #217.
Phases 9–12, editor, tests, proof saves, workflows and T0–T9 remain
in branch history. New user-supplied HFX_r8_damage_fix.zip is preserved
verbatim under damage-fix/ alongside both extracted files. Archive
SHA256 4c8e53be76deb1f296e508ca997a4e5cd1ffd2fd999771d7faad053cf5b7fef9.
The supplied report identifies signed int narrowing in Game::World.hpDeducted
(methods 445/451), proposes Number slot and explicit Number zero, and
reports all 5165 method bodies unchanged and reversible SWF reconstruction.
This handover independently checked archive integrity, Python compilation
and arithmetic self-test only; no new binary patch execution or Android
gameplay test. Candidate SWF is not included in the supplied archive.
The fix is separate from the save editor; no APK rebuild, release, main
merge, workflow deletion or OpenCode credit consumption. Preserve r8.
Next: diagnose phase12_assoc disk discrepancy, then independently reproduce
damage candidate from verified r8 and run low/high-level combat acceptance
including intentional healing and save export/import. Dynamic Acts 8+
and random rewards remain outstanding. See damage-fix/HFX_r8_damage_overflow.md
for exact offsets, hashes, commands and acceptance criteria.


## Phase 13 — Route A r9 (2026-12-18): import Error #3003 fixed, dual-container import, clean overlay

OpenCode work on `oc/session-217`, answering issue comment 7823995391 and
the still-open threads beneath it. Nothing above this section was
rewritten; r8 and every earlier proof remain untouched.

### Reports addressed

1. **Persistent top-left readout** (`HFX r4 f=ok p=12` and friends) —
   removed outright. It was development scaffolding created every frame by
   `HFXBackup.tick`. Frame errors are still surfaced, but through the
   Options panel's own transient status line, so the game screen is clean.
2. **Buttons** — now `EXPORT SAVE` and `IMPORT SAVE`. The static caption
   under them ("Backup: export / import your save") is gone; the line only
   appears for transient feedback (saved / imported / what went wrong) and
   clears itself after 8 s, never while a dialog or a document load is
   still in flight.
3. **Error #3003 when importing an edited save** — root-caused and fixed
   (two independent causes, both closed; see below).
4. **"Make sure you can import ALL the attached saves"** — new six-case
   runtime acceptance gate (`tools/hfx_r9_lab.py`), all green.
5. Older threads covered in the issue reply: the "play mission one first"
   prompt (already handled by `--finish-tutorial` plus the editor's
   warning line), and the premium-hero / infinite-energy questions from
   the r8-era save-format discussion.

### Root causes (evidence, not guesswork)

**#3003 is a file-open failure, not a save-format failure.** In r8 the
import handler ran `FileStream.open(f, READ)` first, so the error surfaced
at its "open" stage. On Android a document picked through the Storage
Access Framework from a place AIR cannot map to a raw filesystem path (the
Termux working folder in the report) arrives as a `content://` document;
`FileStream` only handles raw paths, so it throws Error #3003 ("File or
directory does not exist") even though the document is perfectly readable.
**Fix:** on open/read failure the importer now falls back to
`FileReference.load()` (AIR's `File` extends `FileReference`), which
resolves the document through Android's content resolver. `COMPLETE`,
`IO_ERROR` and `SECURITY_ERROR` are all handled, a 20 s watchdog turns a
load that never answers into a clear message instead of a hang, and if
every path fails the panel says exactly what to do (put the file in
`Download/` and retry). Two status lines were also moved *before* their
async calls so the guidance can never overwrite the result.

**Second, independent cause: a raw `.sol` named `.hfxsave`.** Pre-Phase-9
the editor defaulted to the *source* container, so `encode my.txt -o
my.hfxsave` could emit a SharedObject with an `.hfxsave` name, which r8's
HFXSAVE1-only importer had to reject. Already fixed on the editor side in
Phase 9 (output extension wins) and now belt-and-braces on both sides:
`hfxsave.py` prints a note whenever it writes `.sol`, and **r9's importer
accepts either container**, sniffing the bytes rather than trusting the
name. A raw `.sol` therefore imports just as well as an `.hfxsave`.

**Bonus diagnosis — Phase 12's `phase12_assoc` disk discrepancy was a
comparison artifact, not a codec bug.** `hfxsave.deep_equal` compares
object *key order* (it exists to prove byte-identical re-encoding), while
AMF objects are unordered and the runtime reorders members on flush. The
r9 gate compares type-strict but order-insensitively and all six cases —
including that associative-array variant — read back field-for-field
identical. Nothing in the codec needed changing.

### Changes, file by file

| File | Change |
|---|---|
| `route-a/src/hfxbackup/HFXBackup.as` | debug readout deleted; new button labels; empty default status + `expireStatus`; import split into raw read → document-load fallback → `importBytes`; `onPickedLoaded` / `onPickedLoadFailed` / `onPickedTimeout` / `cleanupPicked`; 20 s load watchdog; `securityError` handled alongside `ioError`; status text set before async calls |
| `route-a/src/hfxbackup/HFXFormat.as` | `importAny` (container sniffing) and `importSol` (LSO header + element loop, shared AMF reference-table state across elements, same structural pre-validation as `importPayload`, null on any malformed input) |
| `route-a/stubs/flash/filesystem/File.as` | `load()` / `data` (FileReference API) plus test-only device-behaviour hooks — external stub, none of it ships in the APK |
| `route-a/stubs/flash/filesystem/FileStream.as` | test hooks for open-failure and served bytes |
| `route-a/verify.py` | `EXPECTED_FEATURE_METHODS = 74` (was 66): exactly the eight new methods, enumerated in the comment; every other hook-contract check unchanged |
| `route-a/tests/SolMaker.as` | new shared `.sol` builder for tests |
| `route-a/tests/HFXFormatTest.as` | + SOL round-trip/rejection checks and an `importAny` fuzz round |
| `route-a/tests/HookTest.as` | + no-readout assertion, raw-path import, #3003 fallback import, `.sol` through the button, bad-payload rejection, load-failure and watchdog guidance |
| `tools/hfx_r9_lab.py` | new six-case import-acceptance gate with independent Python disk read-back |
| `hfxsave.py` | prints a `.sol`-vs-APK note when encoding a raw SharedObject |

### Evidence (fresh aarch64 VM, toolchain reprovisioned this run)

| Gate | Result |
|---|---|
| `python3 test_hfxsave.py` | 456/456 |
| `route-a/tests/run_tests.py` | PASS 6/6 — format, hook+overlay, SaveFixture (fingerprint `c171f66c` stable), game regression (no new error signatures), marked boot (270/270 frames), verifier mutation guard |
| `route-a/verify.py` | VERIFY: PASS — 0 new body problems vs the original's 4 pre-existing quirks, structure + hook contract incl. the new method budget |
| `tools/hfx_r9_lab.py` | 6/6 — every attached save imports, applies, re-exports and flushes field-for-field identical (raw `.sol`, `.hfxsave`, maxed proofs, Act-5 proof, assoc-array variant) |
| `route-a/build.py` | APK rebuilt from the pristine original and signed, apksigner v1+v2+v3 verified |

### Build-process note

`build.py` must be given the **pristine** game APK (Phase-1 payload member
`sources/hfx/HeroFighterX_FullVer-armv8.apk`, sha256
`2c77513f9f7a27595f4cf985a37363c038b025eacc89c7e2374df7ca8adf290a`).
Pointing it at r8 stops at `airgate: pattern not found: needsLicenseFile
prologue`, because r8's captive runtime is already patched and its ABC
already grafted — that is a wrong-input error, not a regression.

### r9 device checks (the user's part)

1. Install r9, open Options: only the two buttons, no top-left text, no
   caption; status messages fade away by themselves.
2. IMPORT SAVE each proof save, restart, and confirm the profile loads
   (the maxed proofs still ask for mission one unless encoded with
   `--finish-tutorial`, which the editor warns about).
3. Repeat an import from a folder *outside* `Download/` — the old #3003
   case — and, if you have one, a raw `.sol`.

### Still open

On-device confirmation is the user's, as agreed. Automatic
repeated-export naming (`HeroFighterX_save-2.hfxsave`) remains an offered,
unbuilt follow-up. Dynamic Acts 8+, random reward/currency simulation and
the separate damage-overflow candidate (`damage-fix/`) are untouched by
this phase. SAF behaviour is proven at source level against the real
import code, not on a physical Android device. The linked ChatGPT share
page renders only partially without a login; its visible story-5 rule is
exactly what Phase 12 implemented, and the r9 fixes were taken from the
issue comment itself.

### r9 release and publication record (2026-12-18)

- Release: https://github.com/Jackie-SDX/SnapDragon/releases/tag/route-a-test-build-2026-12-18-r9
- APK: `HeroFighterX_RouteA-test-r9.apk`, 58,098,385 bytes, SHA-256
  `6da1db784785999d4c4faf8b7fcfad2d5fe7a05fcbd7fd2fbcffa288cc4ca4bd`;
  the published asset was downloaded again and hashed — identical.
- Tool release `hfxsave-tool-2026-12-17` assets refreshed from this branch
  (`hfxsave.py` SHA-256 `ff830ea2aa2f3447fdcca3b849f787bc9d167a331dabd46428ebb7a9f17b7182`,
  `test_hfxsave.py`, `README.md`). The published files were downloaded into
  a clean directory and the battery re-run there: **453 passed / 0 failed**
  (the remaining three checks need repo-only proof saves, not a defect).
- Full issue report: comment 7828245789 on #217.

Follow-up in the same phase: `tools/hfx_runtime_lab.py` (the Phase-12
runtime gate) now uses the same order-insensitive disk comparison and
reports **8 checks passed**, including the previously failing flushed-SOL
comparison — the `phase12_assoc` item is closed in code as well as in
analysis.

## Phase 14 — Route A r10 (2026-12-18): automated-only import and damage-candidate handoff

This phase implements the narrowed scope in issue comment 7837127026:
resume the existing work, build it, run automated regressions, publish a
signed test APK only if those gates pass, and leave gameplay/device
verification to the owner. It started from the exact requested checkpoint
`1c99f384bfbf18b8faf49ac1c50162a7d92c6457` (14 checkpoint commits after
`d7f89a2`). **No Android emulator, physical device, desktop AIR picker,
gameplay, combat, or healing test was performed in this phase.**

### Review of the 14 saved checkpoints

The checkpoint series changes six files (335 insertions, 91 deletions):

- `route-a/src/hfxbackup/HFXBackup.as` replaces r9's raw-path-first import
  with `FileReference.browse()` -> `load()` -> `data`. The exact selected
  `FileReference` remains alive until `COMPLETE`; there is no conversion
  to a raw-path `File` and no `FileStream` import attempt. This is the
  portable Android/desktop AIR source path for ordinary files and SAF
  `content://` selections. Existing dual-container sniffing, malformed
  payload rejection, error handling and the 20-second watchdog remain.
  `importReferenceFactory` is a test-only injection seam and is null in the
  APK; `TestFileReference` itself is compiled only into `HookTest`.
- `route-a/tests/HookTest.as` and
  `route-a/tests/flash/net/TestFileReference.as` exercise the real IMPORT
  SAVE button with raw file access deliberately poisoned to #3003. They
  cover `.hfxsave`, raw `.sol`, bad payloads, load failure, a hung load,
  picker refusal and status reporting.
- `route-a/damagefix.py` is the integrated implementation of the separate
  documented candidate. It changes only `Game::World.hpDeducted` from
  signed `int` zero to `Number` explicit `0.0`; it does not edit a formula,
  branch, method body, intentional-healing path or save value.
- `route-a/build.py` exposes that patch only through the explicit
  `--damage-overflow-fix` option and records its evidence in the manifest.
- `route-a/verify.py` adds the corresponding opt-in final-graft contract:
  the World instance cannot move, no other World trait may change, the
  slot must be explicit Number zero, and all ordinary hook/body checks
  still apply.

No code correction was needed after this review: the supported pristine
build and every required gate passed. The sections below distinguish the
source-level Ruffle checks from Android/device behavior rather than
treating the former as proof of the latter.

### Independent reproduction of the damage candidate

The user-supplied `damage-fix/hfx_r8_damage_fix.py` was run against a fresh
download of the published r8 APK. The APK hash matched
`b299d6c0dded590f7873d6ffd4deaaf5f5bb1b32556cd7cbd2873e62691765ca`.
Its arithmetic checks passed (including the documented level-104 control
and level-105 signed-wrap example), all **5,165 r8 method bodies** remained
unchanged, and it regenerated the documented candidate SWF at the exact
expected SHA-256:

`a1e39d80e5e2ad06cfb4bcb4bd35a314c495029a812e51fade1d75e6ce306465`

This independently reproduces the supplied result; it is still arithmetic
and binary evidence, **not an AVM combat test or Android gameplay test**.
The integrated r10 patch was then applied separately to the pristine ABC:
**5,099 original bodies unchanged**, reverse patch byte identity PASS.
The final packaged APK was reopened and its DoABC independently checked:
World instance 17, `hpDeducted` type `Number`, `vkind=6`, double index 275,
value `0.0`, with no damage-contract problems.

A supplementary attempt to call the new pristine-only helper directly on
already-grafted r8 stopped before mutation at
`expected one multiname int, found 2`. The helper intentionally requires
its supported pristine input; r8 has an additional grafted multiname.
That experiment is not counted as a pass or as an r10 gate failure. Its
log is preserved as `supplemental-r8-direct-helper-attempt.log` in the
release evidence ZIP.

### r10 build identity

Built with:

```sh
python3 build.py \
  --apk /tmp/opencode/hfx/input/HeroFighterX_FullVer-armv8.apk \
  --out-dir build --damage-overflow-fix
python3 verify.py --game-abc build/game.abc \
  --patched-abc build/HeroFighterX_patched.abc --damage-overflow-fix
```

- Release/tag:
  https://github.com/Jackie-SDX/SnapDragon/releases/tag/route-a-test-build-2026-12-18-r10
- Tag target / code checkpoint:
  `1c99f384bfbf18b8faf49ac1c50162a7d92c6457`.
- APK: `HeroFighterX_RouteA-test-r10.apk`, **58,098,385 bytes**, SHA-256
  `c809b535b667b48503afb781ee5c843126896f20dcdedb6b7a2e155dc6e21cb3`.
- Direct APK download:
  https://github.com/Jackie-SDX/SnapDragon/releases/download/route-a-test-build-2026-12-18-r10/HeroFighterX_RouteA-test-r10.apk
- Pristine input APK SHA-256:
  `2c77513f9f7a27595f4cf985a37363c038b025eacc89c7e2374df7ca8adf290a`.
- Patched SWF SHA-256:
  `aea53a53f8666aabb984d5aae7389da4326d4a289cd882104b17086ce3d13580`.
- Packaged DoABC SHA-256:
  `2ffe2163b36970959e663ec33968631ede43246fdcfecfd0ea6c1bb9b8a2ff21`.
- Final ABC: 5,644 methods, 896 instances, 876 scripts and 5,173 bodies.
- Test signer certificate SHA-256:
  `c6c03cb1e68554ab812c26b817c49e369f17b2d4e459fbe6f28d6eb06d110d9e`.

The original Phase-1 payload tarball matched its published sidecar SHA-256
`66737b03838b27a5ee39ad1e689e92b68cbbf60fa40f7e9ac1b75783226892e0`,
and the extracted pristine APK matched its independently recorded hash.
The APK ZIP CRC passed, `zipalign -c -p 4` passed, and apksigner reports
**v1=true, v2=true, v3=true**. Comparing uncompressed members against the
pristine APK found only the intended common-member changes:
`META-INF/MANIFEST.MF`, the game SWF and `lib/arm64-v8a/libCore.so`, plus
the expected replacement of old signing files with `HFXROUTE.SF/RSA`.
Apksigner also prints its v1-coverage warnings for the two existing
`META-INF` app-metadata/version-control text entries; v2/v3 whole-APK
verification passed.

### Automated gate results (all required gates green)

| Gate | Fresh result in this phase |
|---|---|
| Python syntax compilation for build, patch, verify and test drivers | PASS |
| `python3 test_hfxsave.py` | **456 passed, 0 failed** |
| `python3 test_hfxsave.py --ruffle` | **457 passed, 0 failed**; edited-save fingerprints `c171f66c -> 94ddf253`, stable |
| Supplied r8 damage reproducer | PASS; exact candidate SWF hash above; 5,165/5,165 bodies unchanged |
| `build.py --damage-overflow-fix` | PASS; 5,099 pristine bodies unchanged; reverse byte identity PASS |
| `verify.py --damage-overflow-fix` | **VERIFY: PASS**; raw/re-encode round trips PASS; 5,173 patched bodies, 4 pre-existing baseline quirks, **0 new problems**; structure/hook/damage contracts PASS |
| `tests/make_stubbed_game.py` | PASS; control, treatment and marked test-only SWFs built |
| `tests/run_tests.py` | **PASS 6/6**: format, hook/overlay, SaveFixture, game regression, marked boot, mutation guard |
| SaveFixture | Two runs PASS; default localPath sees 52 keys, `/` control sees 0; flushed fingerprint stable at `c171f66c` |
| Control-vs-treatment game regression | PASS: no new error signature. Both sides have the stub-environment `#1069 orientation` and `#2007 text` signatures; this is not a claim of an error-free game boot |
| Marked boot | PASS: **306/306** ticks reached entry/update/original handler; 301 original errors rethrown, 5 original-OK markers; no VerifyError |
| Direct FileReference import | PASS with raw access forced to #3003; both containers and all error/watchdog paths listed above |
| `tools/hfx_r9_lab.py` | **6/6** attached saves import, apply, re-export and flush field-for-field identically under independent Python read-back |
| `tools/hfx_runtime_lab.py` | **8/8**, including the mixed associative-array flushed-SOL check |
| APK structural/signature checks | ZIP CRC, packaged-SWF identity, packaged damage-slot check, zipalign and apksigner v1/v2/v3 PASS |
| Published-asset check | All four assets downloaded back; APK/manifest/evidence hashes match `SHA256SUMS.txt`; downloaded APK again passes zipalign and apksigner |

The full command logs, build manifest, checksums and the supplementary
rejected experiment are published as `r10-automated-evidence.zip` on the
r10 release. Asset hashes:

- `manifest-r10.json`:
  `4fb266ce27efb25549b78a8ab37a24d5dfad70bfe59b14cf2b4f0a0dcc17e76b`.
- `r10-automated-evidence.zip`:
  `92c6d650c20929276a28a0bd2fb993d83bff513ee67b8a3fecaed16079a9ec42`.
- `SHA256SUMS.txt`:
  `710891cfe62f5a5edd0d563f87a59bac4e223c1be9fc13efacc7735202c49087`.

The fresh runner is aarch64. Flex 4.16.1 was verified with Apache's PGP
signature and published MD5 (observed tarball SHA-256
`17fda7ac8d3e476cad3127f345455ef316acfb87c6f4322e5897bd8d9b09388e`),
playerglobal 11.1 matched its pinned SHA-256, and the runtime used was the
official Ruffle 0.8.0 **aarch64** asset with release-metadata SHA-256
`3ca76fb9f300ba7bde57157597885d4dee6024a9214f5755c6b8c018617371b3`.
The existing provisioner downloaded its x86_64 Ruffle payload; that binary
was not used on this aarch64 runner.

### Exact verification boundary

Ruffle executed the real import/format sources with AIR stubs, and the
hook regression stages executed test-only ANE-stubbed game SWFs. The APK
itself was never installed or launched. The control/treatment/marked boot
SWFs built by `make_stubbed_game.py` do **not** enable the damage patch, so
those stages prove import/hook regressions only; the combat candidate was
verified statically in the final packaged ABC and by arithmetic/binary
reproduction. No HP value, healing behavior, Android SAF picker, desktop
AIR picker, or gameplay outcome is claimed as tested.

### Owner-run device checks still outstanding

1. **EXPORT SAVE first.** r10 uses a new disposable test key, and r8/r9
   already used different disposable keys. Android may refuse an in-place
   update on certificate mismatch. Uninstalling can erase local progress;
   in-place upgrade compatibility is not claimed.
2. Install/launch r10 and confirm Options shows only EXPORT SAVE and
   IMPORT SAVE, with no persistent debug/caption text.
3. Import `.hfxsave` from `Download/` and from a folder outside it,
   especially the former Termux/#3003 location; import a raw `.sol` too.
   Restart and confirm acts, stages, heroes, levels, cards and currency.
   Desktop AIR picker compatibility is source-derived but untested.
4. For damage, record actual HP before/after for a low-level baseline and
   the same move/target immediately below and above the signed-32-bit
   boundary (the documented unmodified example crosses near level 105;
   the real threshold varies). Include both attack sides, a guarded hit,
   a lethal hit, and intentional healing/lifesteal. Confirm hits never
   increase HP through signed wrap and intentional healing still works.
5. Export/import again after combat and confirm the resulting profile
   persists after restart.

Automatic repeated-export naming, dynamic Acts 8+, random reward/currency
simulation and every other previously listed follow-up remain unchanged;
this phase did not silently expand into them. Earlier releases, proof
saves, native-session records and checkpoint history were preserved.


## Phase 15 — final ChatGPT editor repairs and owner handoff (2026-12-18)

This phase updates the editor and its regression suite only. The r10 APK,
earlier releases, original proof saves, build sources and prior chronicle
are preserved. The branch's original editor blob was
`9e2b42d1e43f97a2823b4c1bbdfb60c23766e33f`. The final editor is the exact
file delivered to the owner and confirmed working, SHA-256
`2bdbbab65f43b0915dfc362e919f37848c7053a57ea2af022640fff2c319d0f4` (108987 bytes).
The maxed proof fixture SHA-256 remains
`663283aa2e5bbbde4913e391dec70ed8b77667bd2990a559806b30cabe2f8237`.

### Complete final repair ledger

| Problem / observed evidence | Resolution and regression coverage |
|---|---|
| Fresh export had only three dense pow_c entries; other heroes absent from text, encoder demanded >=22 | Accept compact arrays; annotated display and encode pad to 100, preserve 22 real labels and 78 spare slots; raw/no-notes decode stays unpadded. First repair used only 22 slots; owner supplied previous 100-slot layout, which was restored. |
| Actual save verify/encode rejected decimal dir_s, buttons_s, total_min | Accept finite int/double for these fields; reject booleans; preserve exact values. |
| Encoder rounded 2101, 2643, 2661 to whole thousands, losing XP | Preserve nonnegative raw values, including remainders; no warning merely for fractional XP. Whole hero level comments are not decimal levels. |
| Existing upper clamp 50000 reduced level 120 to 50; named edits rejected >50 | Remove artificial clamp; use AMF3 integer storage bound for named edits; negative values retain existing repair behavior; high-level warning only. Direct and named level 120/200/300 tests; level 400 also persisted. |
| Manual pow_c edit did not raise finite pow_lc in full version; cap could remain stale | Raise finite caps in either full/demo mode, using ceiling for raw remainder and 255 sentinel beyond finite cap range; preserve uncapped and higher caps; never infer ownership from cap alone. |
| current_lang and music_on were flagged unknown in genuine exports | Recognize optional str/bool keys; preserve absence and existing value. |
| Hero comments initially ignored; editing one half silently failed | New decoded baselines distinguish one-sided edits from conflicting edits; support level/locked comments and numeric changes, including intentional reductions. If both differ, higher valid value wins with message; strict rejects ambiguity. Old text without baseline resolves higher valid value; explicit --set-hero overrides. Reject invalid decimal level comments. Annotated small whole-number shortcut, not a blanket conversion of raw XP. |
| encode accepted binary output named .txt; first hardening rejected it, frustrating user | Append correct extension, report it; no -o needed. Decode defaults to .txt, encode to original format or HFXSAVE1 if no header. Number collisions (1),(2),... for both commands; exclusive reservation and atomic output. --overwrite backs up separate destination, never input; dry-run creates nothing; --stdout supports pipes. Explicit incompatible --format vs recognized suffix still rejected. |
| New export displayed Livermore/Azrael locked even though game had them | Actual edited decoded text showed associative pow_c named indices "18":120000, "21":200000 with only four original dense slots. The previous renderer padded zeros and ignored numeric associative keys for labels, while reconciliation only recognized plain list syntax. Merge canonical numeric indices in pow_c/pow_lc/cards_num for display/encode/verify/progress-diff, preserve nonnumeric properties and other arrays; remove duplicate named indices after normalization. Higher valid value wins conflicting dense/named copies; strict may reject ambiguous copies. |
| Card ownership comment edits such as 0 # card id 17: 5460 owned silently discarded | Add card baseline and symmetric numeric/comment reconciliation, including legacy text, explicit --set-card ID=COUNT, zero/reduction, invalid fractional/negative rejection, and sparse/mixed-array support. |
| Earlier OpenCode runs stopped after provider content-screening rejection; resumed session immediately rejected, overall workflow status could still report success | Explicit /oc restart controller path retains durable branch/checkpoints and archived transcript; owner narrowed task to build/automated checks only and personally tested device/gameplay. No screening circumvention; earlier logs/issue comments preserved. Controller regression and final r10 release evidence are documented in earlier phases. |

### Actual-input and reproducible evidence

- The original 3,408-byte partial export was decoded, manually edited, encoded, re-decoded and verified. Initial three raw values remained intact and unrelated keys were preserved. Full 100-slot layout and decimal settings were tested.
- Actual uploaded edited text (54 keys) contained a four-entry original dense prefix, sparse named Livermore/Azrael values, padded dense edits and seven edited card comments. On the final editor, encode -> decode -> encode succeeded and the second binary was byte-identical; all other keys were unchanged. The resulting levels were Jenny 12, Iczzy 10, Heater 60, Livermore 120, Saws 400, Azrael 200. Card IDs 9/11/12/14/17/18/19 persisted at 90/90/90/30/5460/990/90. The higher-value conflict policy intentionally kept the existing 120/200 sparse values rather than stale dense 50/30. Explicit named edits allow deliberate lower values.
- The original binary behind that edited text was not supplied; a synthetic sparse binary reproducing its observed layout was decoded and encoded successfully. No claim of testing that unavailable original binary. Separate synthetic tests preserve nonnumeric associative properties and nested stage caches.
- Maxed proof: full CLI decode -> encode was byte-identical, all 22 heroes and 40 stored completed rows intact. The proof is a regression reference, never copied into someone's progression automatically.
- The owner confirmed the final editor works and reported that attacks at level 200 no longer heal enemies after the previous APK damage fix. This is owner-reported device evidence, not a measured independent HP trace. Level 300/400 binary persistence is not gameplay verification. Exact enemy-scaling rules remain unverified; stage_lv/last_lv are not automatically rewritten for enemy manipulation.
- Original private files were not modified. They are not included in this commit. Only synthetic equivalents, public repository fixtures and test code are used in permanent regressions.
- Final Python suite: **517 passed, 0 failed**. The earlier delivered final script passed 467 existing/updated checks plus focused ad hoc tests; 50 more checks are now permanently in the suite. Historical tests reused explicit destinations; the old helper explicitly opts into --overwrite when necessary, while the new section exercises the real no-overwrite defaults. The expanded suite runs the existing codec, corrupt-input, progression and max-proof checks as well as all new guards.
- Ruffle/APK gates for r10 are documented in Phase 14. They were not rerun for this Python-only handoff; the existing GitHub workflow will exercise the new suite when triggered. No new APK was built or signed, no release assets replaced, and no merge to main is requested.

### Follow-up boundary

The save editor and r10 import/damage candidate are handed off. Android signing
compatibility, additional device-specific import/export checks, guarded/lethal
hits and intentional healing across combat paths, runtime safety at extreme
levels, dynamic Acts 8+, randomized rewards, and exact adaptive enemy-level
formula are not established by these editor tests. See Phase 14 for all prior
outstanding items. Do not silently change those mechanics in future work.


## Phase 16 — Route A r11 (2026-12-18): numbered verified exports and final import handoff

This phase answers issue comment 7841626090 after the owner confirmed that
r10 generally works, repeated export overwrites the same Download file, and
some directories still cannot be imported. It resumes the final editor
handoff at `1700dea`; the completed `hfxsave.py`, its documentation and its
fixtures were not changed. Work was limited to the APK feature, its external
test stubs and regressions. No Android emulator, physical device, desktop
picker, gameplay or combat automation was used.

### Repeat export implementation and exact guarantee

The direct Download path no longer writes one fixed destination on every
click. `tryDirectWrite()` chooses the first unused name, with the extension
always included:

```text
HeroFighterX_save.hfxsave
HeroFighterX_save-2.hfxsave
HeroFighterX_save-3.hfxsave
...
```

Up to 9,999 candidates are checked before falling back to a save dialog;
there is no intentional truncation of an existing direct-export backup.
The selected name is also passed to the dialog fallbacks, so they retain
both numbering and `.hfxsave`. AIR exposes `FileMode.WRITE`, not an atomic
portable create-new mode, so the implementation checks `exists` when
selecting and again immediately before writing.

`verifyRead()` was replaced by `verifyExport()`. It reads the entire file
and compares **every byte** against `_pending`, restoring the pending byte
position afterwards. Length-only and magic-only acceptance is gone. Empty
payloads are refused before file creation. A direct zero-byte, short,
unreadable or corrupt output is rejected and deleted where AIR permits;
success is reported only after an exact positive-length read-back. The
status line includes the actual numbered filename.

The dialog paths were hardened too:

- `FileReference.save()` receives the numbered name and no longer says
  “Dialog saved” when the result cannot be read back. It reports that the
  export is unverified instead.
- `File.browseForSave()` now uses the same exact-byte verification and
  rejects invalid output rather than reporting an unverified save.
- A final safety review added `writeStarted`: if opening a dialog-selected
  file itself fails, the code does **not** delete a pre-existing file the
  user merely selected. Cleanup is attempted only after a write started.

**Important provider boundary:** the complete non-zero/read-back/cleanup
enforcement applies to the normal direct Download path and to any dialog
file AIR lets us read and delete. `FileReference.save()` does not expose a
portable handle to every third-party provider document. In that situation
AS3 cannot prove that a zero-byte file was never created or guarantee its
deletion. r11 never calls that unverified result saved, but an absolute
physical “0 B can never remain anywhere” promise would be false. This is a
documented known limitation, not a silent success claim.

New permanent `HookTest` coverage performs consecutive exports and proves:

1. the first output is non-zero and decodes as a valid complete payload;
2. the second is `HeroFighterX_save-2.hfxsave` and the first byte object is
   untouched;
3. the reported name carries `-2.hfxsave`;
4. a forced zero-byte third output is deleted and never reports `Saved`.

The external `File`/`FileStream` stubs now model paths, existence, deletion,
actual byte writes/reads, offsets and positions, plus a zero-write fault.
They remain external test definitions and are not grafted into the APK.

### Other-directory import: investigation and supported method

Arbitrary-directory import is **not claimed as fixed**. r9 used
`File.browseForOpen` + `FileStream` with a load fallback; r10 used
`FileReference.browse()` + `load()`. Both had owner-reported failures
outside Download. Repeating those rewrites without evidence would not be a
senior or honest fix, so r11 preserves the owner-confirmed Download route.

For this final review, r10's packaged `classes.dex` was inspected with
JADX 1.5.7 and compared with the official AIR references:

- `FileChooserStub` uses Android `OPEN_DOCUMENT` and takes persistable read
  permission, but selection alone does not make every AIR read path accept
  every provider URI.
- `AIRFileUtils.OpenFile` performs provider/path handling, including a
  parent `FileIsDir` check, before `ContentResolver.openFileDescriptor`.
  Provider-specific document shapes can fail before the granted document
  is opened, consistent with the observed directory dependence.
- The official `URLRequest` application-sandbox schemes are `http`,
  `https`, `file`, `app-storage` and `app`; `content` is not documented as
  a generic `URLLoader` fallback.

Relevant classes decompiled for inspection; the whole-DEX JADX run also
reported five decompiler errors, so no clean whole-DEX decompilation is
claimed. **No DEX/native runtime change is shipped in r11.** The targeted
analysis is included as
`import-runtime-review.md` in the release evidence ZIP.

The supported method is therefore explicit: use Android's Files app to
**copy** the `.hfxsave` or `.sol` into `Download/`, choose that copy through
IMPORT SAVE, then restart. Import open/read/timeout errors now say
`copy save into Download/ and retry` instead of giving a vague failure or
promising universal SAF support. A universal arbitrary-provider solution
would need a separately designed, device-verified native document-reading
path; it is not hidden in this build as an untested claim.

### Damage candidate and editor boundary

`Game::World.hpDeducted` remains `Number` with explicit `0.0`, exactly as in
r10. No formula, combat branch, intentional-healing path or save field was
changed in r11. The owner reports that a level-200 attack killed the enemy
instead of healing it; this is recorded as owner-reported gameplay evidence,
not an independently measured HP trace or proof of every level/combat path.
The final editor remains the Phase-15 file and passed **517/517** Python and
**518/518** Ruffle-inclusive checks in this batch without modification.

### r11 build identity and publication

- Release:
  https://github.com/Jackie-SDX/SnapDragon/releases/tag/route-a-test-build-2026-12-18-r11
- Direct APK:
  https://github.com/Jackie-SDX/SnapDragon/releases/download/route-a-test-build-2026-12-18-r11/HeroFighterX_RouteA-test-r11.apk
- Release target / APK code checkpoint:
  `b07cbcb948ed764e046f4b16ea8cd8b6ff2c43e0`.
- APK: **58,098,385 bytes**, SHA-256
  `c3457d390101b05269229f7416a03a1df10b54446692371a9b9d7b53f7d732b4`.
- Pristine input APK SHA-256:
  `2c77513f9f7a27595f4cf985a37363c038b025eacc89c7e2374df7ca8adf290a`.
- Patched SWF SHA-256 (read from `manifest-r11.json`, not the build log's
  abbreviated display):
  `3fc5289daa6f837ed333de0bdb56bfe6b42b08de40037d9310a19192f67d246f`.
- Packaged DoABC SHA-256:
  `a25cafd232d9bdcba91064231cbe7f320f43a423d179d16f3a63fbfd8f17d666`.
- Final ABC: 5,645 methods, 896 instances, 876 scripts and 5,174 bodies.
- Test signer certificate SHA-256:
  `c24561bdc8c9b15158bf154c10af5d10b318609bb448a4a24bd508e1c6dc0683`.
- `manifest-r11.json` SHA-256:
  `825c217bc1da77e898e7268395999c232113ec7ecfce1534eca64725719ee68b`.
- `r11-automated-evidence.zip` SHA-256:
  `66911bd72994f48241e394a2dab9040b540819ca40523c1b8a499af9768ec1cc`.
- `SHA256SUMS.txt` SHA-256:
  `ca87d5b58be8a531c70881f839ff09669f02faf09698ba6f0aa15b93ed67a853`.

The final packaged APK was reopened: ZIP CRC and packaged-SWF identity
passed, only the expected manifest/game-SWF/libCore common members differ
from pristine (apart from expected signing-file replacement), and the
packaged slot independently re-read as Number zero. `zipalign -c -p 4` and
apksigner **v1+v2+v3** passed. All four release assets were downloaded back;
all three payload checksums matched `SHA256SUMS.txt`, the evidence ZIP
passed its CRC test, and the downloaded APK again passed zipalign and
v1/v2/v3 verification.

### Final automated gate table

| Gate | Result on the final r11 code |
|---|---|
| Editor (untouched Phase-15 handoff) | **517 passed, 0 failed**; **518/518** with Ruffle |
| `build.py --damage-overflow-fix` | PASS; 5,099 pristine bodies unchanged; reverse byte identity PASS |
| `verify.py --damage-overflow-fix` | **VERIFY: PASS**; raw/re-encode round trips PASS; 5,174 bodies, four original quirks, **0 new problems** |
| New consecutive-export and forced-zero tests | PASS, including first-file preservation, exact payload decoding, numbered status and no zero-byte success |
| `tests/run_tests.py` | **PASS 6/6** |
| SaveFixture | Two runs PASS; 52 keys, `/` control 0, fingerprint `c171f66c` stable |
| Game regression | No new signature versus control; both retain known stub-only `#1069`/`#2007` signatures |
| Marked boot | **511/511** ticks completed entry/update/original chain; 506 errors rethrown, five original-OK markers; no VerifyError |
| `tools/hfx_r9_lab.py` | **6/6** saves import/apply/re-export/flush identically |
| `tools/hfx_runtime_lab.py` | **8/8**, including independent flushed-SOL comparison |
| APK and published-asset checks | PASS as detailed above |

### Remaining owner checks and limitations

1. **EXPORT SAVE before installing.** r11 has another disposable test key;
   Android can reject an in-place update, and uninstalling may erase local
   progress. Signing compatibility is not claimed.
2. On device, click EXPORT SAVE repeatedly and confirm the Download files
   advance to `-2`, `-3`, retain non-zero sizes, and older backups still
   import. This device confirmation was not performed by the agent.
3. For a save in another folder, copy it into `Download/` with the Files
   app, import that copy and restart. Arbitrary-provider direct import
   remains a known limitation, not a claimed r11 fix.
4. Continue any desired low-level, guarded/lethal and intentional-healing
   checks. Only the owner's level-200 outcome is reported here; the agent
   did not run combat or measure HP.

Earlier releases, the r10 evidence, final editor, proof saves and all
session/checkpoint artifacts remain preserved. No main merge was made.


## Phase 17 — final ship bundle, owner-confirmed limitation, and HFE diff (2026-12-18)

The owner played r11 and confirmed that **direct import from another folder
still did not work; copying the file into Downloads was required**. That is
now a confirmed known bug, not merely an untested provider possibility. The
supported method is to copy `.hfxsave` or `.sol` into `Download/`, import
that copy and restart. The owner also confirmed that everything else works
well. No further picker rewrite is hidden in this packaging phase.

This phase produces the professional end-user ZIP requested in issue comment
7845750735. It does not replace or shorten the existing chronicle. A new
**`Simple Summary.md`** gives newcomers the short overview;
**`PACKAGE_CONTENTS.md`** explains the archive layout and usage.

### Bundle contents

- `apk/`: the published r11 APK and canonical build manifest.
- `tool/`: the final owner-confirmed `hfxsave.py`, its tests, fresh decoded
  example, final editor evidence and only the public fixtures needed to
  rerun the complete 517-check plain suite.
- `saves/`: the **Phase-9 tutorial-complete max save**, decoded text and
  verification. This is not the older `intro_done=false` proof.
- `docs/`: feasibility report, the updated level-105+ analysis and the AIR
  directory-import review.
- `diff/`: swf-abc-diff JSON/HTML/text reports, their own smaller ZIP, the
  execution log and supplemental damage-slot JSON.
- `evidence/`: r11 automated logs and package-validation results.
- Root: `Simple Summary.md`, `PACKAGE_CONTENTS.md`, this full README,
  `MANIFEST.json` and `SHA256SUMS.txt`.

The original HFE APK is identified by hash in the reports but is not
redistributed in this bundle. The **diff tool is not included**, as
requested. The old tutorial-incomplete max proof is not included either.

### Tutorial-complete max save verification

`HeroFighterX_maxed_tutorial-complete.hfxsave` is the existing Phase-9 file
(SHA-256 `c3ed298cd16f1f2a156758819ad1f7bcc412ddc54a75aa2d5f853e531c1eaace`).
Independent inspection with the final editor established:

- 52 keys; `intro_done=true`; `tutorial_done=10`;
- all 22 real hero slots at raw level value 50,000 (level 50) with caps 255;
- all 20 card counts 500; `act_reached=40`; all 640 stage cells 17;
- valid structure, round-trip decode/encode/decode, byte-identical
  re-encode and **no consistency notes**.

It is a demonstration profile and importing it replaces current progress;
the guide tells users to export their real save first.

### Actual swf-abc-diff run

`swf-abc-diff 1.2.0` was run directly against the preserved HFE community
APK and the published r11 APK. The baseline is the armv8 file linked from
https://hf-empire.com/forum/showthread.php?tid=380 and preserved in Phase 1
with SHA-256 `2c77513f9f7a27595f4cf985a37363c038b025eacc89c7e2374df7ca8adf290a`.
The differ's own **117 tests passed** before the run. Reports and the exact
log are committed under `diff/` and included in the ship ZIP.

Result: **complete**, no incomplete reasons and **0 ambiguous methods**:

- classes +3 / −0 / changed 2;
- methods +75 / −0 / changed 1 / ambiguous 0 / unchanged 5,569;
- strings +235 / −0; one changed DoABC tag;
- APK members +2 / −2 / changed 3 and the expected three signer deltas.

The added classes are the three backup classes. The changed method is the
MainTimeline frame hook; the original body remains as `onEnterFrame_orig`.
The container changes are the expected re-signing files, manifest, game SWF
and AIR `libCore.so`. The 45 findings (4 critical, 22 high, 8 medium, 8 low,
3 informational) are confirmed-fact **heuristics**, dominated by the new
file/save APIs, new classes, hook, strings and signing/container changes.
They are not a malware verdict or a safety certification;
`is_verified_safe=false` remains explicit. `diff/README.md` maps every
category to the intended change and the report's limitations.

The general differ does not model the `hpDeducted` trait type/default-value
change. Therefore `r11-damage-slot-verification.json` independently records
baseline `int` zero → r11 `Number` `0.0`, World instance 17 and slot id 0,
all 5,099 original method code bodies byte-identical, no contract problems,
and reverse byte identity from the build manifest. The separate damage
report now also records final r11 integration and the owner's level-200
one-hit-kill confirmation. No independent HP trace or universal combat
claim is made.

### Package verification and release

The bundle is generated from clean end-user paths, with a complete file
inventory and SHA-256 sums. Validation includes the max-save flags and
round trip, the editor suite from the bundled files, diff JSON
completeness/input hashes, damage-contract checks, APK signature/alignment,
inner diff ZIP CRC, outer ZIP CRC and a fresh download/extract check. No
emulator or gameplay was run during packaging.

Release/tag: https://github.com/Jackie-SDX/SnapDragon/releases/tag/hfx-backup-ship-2026-12-18
Direct ZIP: https://github.com/Jackie-SDX/SnapDragon/releases/download/hfx-backup-ship-2026-12-18/HFX-Backup-Ship-2026-12-18.zip

The final ZIP hash and publication evidence are appended below after the
upload. Earlier releases, source files, proof saves and all session
artifacts remain preserved; no main merge was made.

### Final publication record

- **ZIP:** `HFX-Backup-Ship-2026-12-18.zip`, **44,224,394 bytes**, 43 entries.
- **ZIP SHA-256:**
  `f382d4a9c9c16542633e469e45979d416b1b23f5797af4ee69cb363935b906fb`.
- Release target: `510f35cf74727872cd88c69bb63538aa64f206e4`, which contains
  this package's documentation and committed diff reports.
- `MANIFEST.json` carries 41 payload records; `SHA256SUMS.txt` covers those
  files plus the manifest (42 entries), and the checksum file itself is the
  43rd ZIP entry. No `__pycache__`, original baseline APK, differ source, or
  tutorial-incomplete max proof was bundled.
- The release's separate `SHA256SUMS.txt` asset has SHA-256
  `0c134353a021c33f12d34f375b6b0d5323ffe3788fd778c69d3f32a73e228975`.
  GitHub presents the additional short-guide asset as `Simple.Summary.md`.

After upload, the ZIP was downloaded again, its SHA-256 matched, and all 43
entries passed ZIP CRC and extraction into a new directory. Every bundled
manifest hash and every `sha256sum -c SHA256SUMS.txt` entry passed. The
freshly extracted editor suite again reported **517 passed, 0 failed**; the
max save again reported valid structure, byte-identical re-encode and no
consistency notes. r11 again passed apksigner **v1+v2+v3** and zipalign;
the inner diff ZIP also passed CRC. A second manifest/diff/damage assertion
reported `PUBLISHED MANIFEST/FILES/DIFF/DAMAGE: PASS`.


## Phase 18 — R11a: Codex native document-import fix and updated ship bundle (2026-12-18)

The owner supplied a new Codex-produced APK and reported that it **imports
saves from any folder**. This supersedes r11's confirmed direct-import
limitation. R11a is packaged as a new candidate, not represented as an
OpenCode rebuild: no Codex build manifest or source tree was supplied. The
artifact itself, Box metadata, native diff, signature and owner report are
the evidence.

### Source retrieval and shared-chat boundary

The requested Composio MCP session was attempted first, but its direct MCP
call returned **401: API key required**. No unrelated OpenCode/GitHub token
was reused. Box's initial authenticated content URL also returned 401, after
which its standard public shared-file endpoint returned the exact APK. This
is recorded rather than claiming a Composio download.

The downloaded artifact is:

- Box: https://app.box.com/s/t7yn8lqev12s95axlxilf8cvyj0peloj
- Original filename: `HeroFighterX_RouteA-r11-document-import.apk`
- Box file id `2663356400698`, **58,114,769 bytes**;
- Box SHA-1 `8d55b3f684f9af4cd620870bafd4694527a51a2b` — exact match;
- APK SHA-256
  `3bcedaf8a9fd413083c1820dd62ae73b027eb244754277053ccfc82d84511a36`;
- signer certificate SHA-256
  `daa7c54c0ab5d976da64a40a6ff36dd364bf1f9a8a089e4f4325336f3088d876`;
- APK CRC, zipalign and apksigner **v1+v2+v3** all pass.

The public ChatGPT backend-api share JSON was also obtained directly
(962 nodes, title `Investigate Run Failures`). It covers the editor handoff
through commit `1700dea`; it does **not** contain the newer document-import
implementation. Only a small coverage assessment is bundled, not the shared
chat's private save material. See `diff/r11a/chat-assessment.json`.

### What R11a actually changes

A member-by-member comparison of r11 and R11a found no added or removed APK
members. Only `classes.dex` and the expected signing files differ. The game
SWF is **byte-identical** at
`3fc5289daa6f837ed333de0bdb56bfe6b42b08de40037d9310a19192f67d246f`.

Consequently the r11→R11a swf-abc-diff result is complete with **zero class,
method, string or SWF-tag changes** and only the container/signing warnings.
R11a's numbered exports, backup UI and level-105+ damage fix are unchanged.
Previous SWF gates remain relevant to that identical bytecode, but they are
not execution evidence for the new native DEX.

Targeted JADX comparison located the substantive fix in
`com.adobe.air.AIRFileUtils.OpenFile`:

- r11 performs a parent `FileIsDir` precheck before opening a selected file.
  Valid `content://` document picks can fail there before the granted
  document is opened.
- R11a detects **read mode + `content://` + `/document/` path**, skips that
  precheck and calls `ContentResolver.openFileDescriptor` directly on the
  picker-granted URI.

This is the native correction anticipated by the earlier AIR runtime review,
not another blind AS3 picker rewrite and not a new Android permission. The
full targeted source diff is
`diff/r11a/AIRFileUtils.OpenFile.r11-r11a.diff`. Both whole-DEX JADX runs
reported five decompiler errors, so clean whole-DEX decompilation or a
whole-APK safety certification is not claimed. Relevant classes were
available for comparison.

### Updated original-baseline comparison

A fresh swf-abc-diff run compared the preserved HFE APK with R11a. It is
complete with no incomplete reasons and **0 ambiguous methods**:

- classes +3 / −0 / changed 2;
- methods +75 / −0 / changed 1 / unchanged 5,569;
- strings +235 / −0 and one changed DoABC tag;
- APK members +2 / −2 / changed 4 — r11's manifest/SWF/libCore changes plus
  native `classes.dex`;
- the same 45 expected heuristic indicators for backup/file APIs, classes,
  hook, strings, signing and container changes. They are not a malware
  verdict or proof of safety.

`r11a-damage-slot-verification.json` independently revalidates
`Game::World.hpDeducted: Number 0.0` with no contract problems.
`r11a-provenance.json` records the exact Box identity, APK/DEX/SWF hashes,
changed members, signing certificate and owner-result boundary. All reports,
logs, the native diff and these JSON files are preserved in
`diff/r11a/` and its smaller `r11a-diff-evidence.zip`.

### R11a bundle and verification boundary

The new `HFX-Backup-Ship-R11a-2026-12-18.zip` replaces r11's APK with the
Box-verified R11a candidate, retains the final editor and tutorial-complete
max save, updates `Simple Summary.md` and `PACKAGE_CONTENTS.md`, and adds the
R11a comparison evidence. The earlier r11 release and ship bundle remain
untouched for rollback and provenance.

The package includes the previous r11 build manifest because the SWF is
identical; it does not pretend that a Codex build manifest exists. R11a
signature/alignment/member checks and static native analysis are new.
Arbitrary-folder success remains **owner-reported device evidence**; no
emulator or gameplay was run during this packaging phase.

Release/tag: https://github.com/Jackie-SDX/SnapDragon/releases/tag/hfx-backup-ship-r11a-2026-12-18
Direct ZIP: https://github.com/Jackie-SDX/SnapDragon/releases/download/hfx-backup-ship-r11a-2026-12-18/HFX-Backup-Ship-R11a-2026-12-18.zip

The final R11a ZIP hash and fresh-download verification are appended below
after publication. No main merge was made and previous artifacts were not
deleted.

### R11a final publication record

- **ZIP:** `HFX-Backup-Ship-R11a-2026-12-18.zip`, **44,328,914 bytes**, 65 entries.
- **ZIP SHA-256:**
  `2004175cfa6f2f95b58b1dc3616b79c9a1c16c37f693a3614797d5879cfd25ad`.
- Release target: `32592d44c68943f3ba31bfed57afcf1526299103`, containing
  the R11a provenance, native source diff and updated comparison reports.
- `MANIFEST.json` carries 63 payload records; `SHA256SUMS.txt` covers those
  files plus the manifest (64 entries), and the checksum file itself is the
  65th ZIP entry. No `__pycache__`, previous r11 APK, original baseline APK,
  differ source or tutorial-incomplete proof was bundled.
- The separate release `SHA256SUMS.txt` asset has SHA-256
  `bcc352742c036bdb0554583383fbc87dc61fa80a1e5b356217b7c677cf80a6b0`.
  GitHub presents the additional short-guide asset as `Simple.Summary.md`.

The uploaded ZIP was downloaded again and its hash matched. All 65 entries
passed CRC and extraction. Every manifest record and internal checksum
passed, the freshly extracted editor again reported **517/517**, the max
save again verified with no consistency notes, and R11a again passed
apksigner **v1+v2+v3** and zipalign. The R11a inner evidence ZIP passed CRC,
and `PUBLISHED R11a MANIFEST/FILES/DIFFS/DAMAGE: PASS` confirmed every file,
both diff sets and the damage proof. Previous releases and artifacts remain
available.
