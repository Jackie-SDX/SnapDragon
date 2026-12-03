# Runtime feasibility — can the official PC v0.7+ build actually be run and observed here?

**Phase:** 3 · **Date:** 2026-12-02 · **Verdict: YES — genuine runtime observation is possible.**

This document records the runner investigation, the exact reproducible recipe,
what was actually observed in the running official build, and the known
environmental hazards. It is the evidence base for `runtime-test-log.md`.

---

## 1. Build under test

| field | value |
|---|---|
| executable | `HFv0.7+.exe` |
| format | PE32 executable (UPX packed), 33,256,864 bytes |
| SHA-256 | `84df45225ccb8ee7fe1f63fe084f025c3aa47fe3bbf03cdf37049ab1e5eff92f` |
| file date | 2021-10-11 |
| SWF | `HF_v0.7+.swf`, SHA-256 `eb9293616e15008ffd0a02cd0e31e08f6bc82066161807ebb798becc7d26b56c` |
| archive | `HFv0.7+.zip`, SHA-256 `4dcb2fce28d5a83cbe15a81ad537a6565dc2685438e148d0e37c8fe5593fc9f4` |
| provenance | Phase 1 Release `hf-objects-phase1-2026-12-01` (payload SHA-256 `66737b03838b27a5ee39ad1e689e92b68cbbf60fa40f7e9ac1b75783226892e0`, 269,880,778 bytes, 770 entries) |
| integrity | payload re-downloaded and SHA-256 re-verified before this phase's runtime work |

The executable and SWF were **never modified, patched, repacked or injected
into**. Only working copies were executed.

## 2. Runner environment

| field | value |
|---|---|
| OS | Ubuntu 26.04.1 LTS (`PRETTY_NAME`) |
| kernel | `7.0.0-1020-azure` |
| arch | x86_64 |
| CPU / RAM | 4 cores / 15 GB |
| display | none at boot — `DISPLAY` empty |
| privilege | passwordless `sudo` available |

## 3. Toolchain (all free/open-source, installed from the official Ubuntu archive)

| component | package version | role |
|---|---|---|
| Wine | `wine 10.0~repack-12ubuntu1` (reports `wine-10.0`) | runs the Windows Flash projector |
| Xvfb | `xvfb 2:21.1.22-1ubuntu1.3` (X server 21.1.22) | headless framebuffer |
| xdotool | `xdotool 1:3.20160805.1-5.1build1` | synthetic mouse/keyboard input |
| ImageMagick | `imagemagick 8:7.1.2.18+dfsg1-1` (7.1.2-18) | frame capture |
| Pillow | `12.1.1` (Python 3.14.4) | bar/pixel measurement |
| OpenJDK | Temurin `25.0.5.1` | (present; FFDec already pinned at 26.6.0 in Phase 2) |

**Wine architecture note.** Only the amd64 Wine package is available on this
image; `wine32` has no candidate and `WINEARCH=win32` is rejected
(`wine: WINEARCH is set to 'win32' but this is not supported in wow64 mode.`).
The game therefore runs under **Wine wow64 (64-bit prefix)**. This is fine —
the Flash projector is a 32-bit PE but Wine's wow64 mode executes it without a
separate 32-bit prefix.

No untrusted executable was installed. No paid service was used.

## 4. Reproducible recipe

```bash
# 0. framebuffer (must outlive the launching shell)
Xvfb :99 -screen 0 1024x768x24 > /tmp/opencode/xvfb.log 2>&1 &
# NOTE: launch with `setsid nohup ... & disown`; a plain `&` dies with the shell.

export DISPLAY=:99

# 1. runtime dir = verified working copy of the official build
mkdir -p /tmp/opencode/hfrun
#   HFv0.7+.exe  +  extracted/hf-pc/{data,images,sounds,stages,swf}   (~93 MB)

# 2. prefix
export WINEPREFIX=/tmp/opencode/wineprefix
export WINEDLLOVERRIDES="mscoree,mshtml="
export WINEDEBUG="-all"
wineboot -u   # creates a win64 prefix, ~1.2 GB

# 3. launch (again: setsid/nohup/disown or the shell timeout kills it)
cd /tmp/opencode/hfrun
setsid nohup wine HFv0.7+.exe > /tmp/opencode/game.log 2>&1 < /dev/null &
disown
```

Window geometry once running: **`Hero Fighter v0.7+`, 960×540 at +4,+30** on a
1024×768 root screen. ALSA errors in `game.log` (`cannot find card '0'`) are
harmless — the runner has no sound card and the game runs normally.

### Navigation that was performed with `xdotool`

| step | action | screen coords (root, 1024×768) |
|---|---|---|
| 1 | title → `Try the game (without Login)` | 483,427 |
| 2 | main menu → `START GAME` | 483,311 |
| 3 | mode select → `VS Mode` | 483,389 |
| 4 | VS setup → join `Player 1` | 180,93 |
| 5 | VS setup → `+ Com Player` | 815,93 |
| 6 | VS setup → Com `Team >` (cycle team) | 624,400 |
| 7 | VS setup → `Next` | 483,544 |
| 8 | Game Setting → uncheck `Dinosaurs` | 666,246 |
| 9 | Game Setting → `Start Fight!` | 483,545 |
| — | in-match: `Key Setting` overlay | 898,87 |

Physical keys used in-match for **Player 1** (from `Global.defaultKeys`):
`KP_4` left, `KP_6` right, `KP_5` attack, `KP_0` jump, `KP_Add` guard/whirlwind,
`KP_Subtract` command menu.

## 5. Two blockers found and solved (both are real, reproducible facts)

### 5a. The title screen blocks on a network version check

On first entry the title renders **`Connecting. Please wait...`** instead of the
buttons. `TitleScreen.LayoutSetting` (`Page/TitleScreen.as:1464-1472`) shows the
`connecting_text` label and hides every button while `Console.getVer <= 0`.
`getVer` is only written by `HandlePingResult` (`Console.as:2301-2316`) from a
`POST http://www.herofighter.com/ver.txt` HTTPService
(`Console.as:3221`, `thisVer = 700` at `Console.as:282`).

If that request faults, `HandlePingFault` (`Console.as:2318-2325`) only sets a
5-second retry timer — it never unblocks the UI, so the client hangs on
"Connecting" indefinitely. A plain DNS blackhole makes this **worse** (the
fault fires, `getVer` stays 0, the buttons never appear).

**Solution used:** serve a syntactically correct `ver.txt` locally.

```xml
<?xml version="1.0" encoding="utf-8"?><data><res version="700" local="0"/></data>
```

The wrapper element matters: `HandlePingResult` evaluates
`_loc2_.res[0].@version` (E4X child lookup), so a bare `<res …/>` root yields
nothing and `getVer` stays 0. With `version="700"` the comparison
`getVer > Console.thisVer` is false, `connecting_text` is hidden and
`firstEnter_buttonLayout` is shown (`Page/TitleScreen.as:1477-1483`).

All related hosts were pointed at `127.0.0.1` in `/etc/hosts` so no traffic
leaves the runner: `herofighter.com`, `www.`, `s.`, `ztage.com`, `www.`,
`dollring.com`, `gametug.com`, `freefightworldcup.com`, `lf2.net`,
`littlefighter.com`, `martiwong.com`.

**Evidence value:** this is a faithful offline stand-in for a dead 2012
version server. It changes no gameplay value — `getVer` is only used for the
update prompt.

### 5b. An embedded ad can hang the render loop

With the real (unreachable) ad host, a match froze: root captures were
byte-identical across 5+ seconds while the process sat in `S` state with
~1 CPU tick per 3 s (i.e. blocked, not spinning). The ad banner is rendered by
the game itself (`Page/TitleScreen.as:1701` → `Global.goURL("http://www.ztage.com", …)`,
`Page/GamePlay.as:151-153` → `Console.main.AddClickAwayAd()`).

Blackholing the ad hosts (§5a) removed the stall in subsequent runs: five
successive captures during a live match all had **different** MD5s, i.e. the
frame loop was healthy.

## 6. What was genuinely observed in the running official build

All of the following were produced by the real `HFv0.7+.exe` under Wine/Xvfb.
Full detail and IDs are in `runtime-test-log.md`. Summary:

| ID | observation | status |
|---|---|---|
| RT-1 | **Key Setting screen** renders P1 = numpad `8 2 4 6 5 0 + −`, P2 = `W X A D S Space F R`, P3 = `I , J L K . ; P` | **RUNTIME-PASS** — corroborates errata item 1, refutes Phase 2 prose |
| RT-2 | Character-select page cycles `Random → Lucas → Drew → Shawn → …` matching `charListOrder`; only the 20 roster entries appear | **RUNTIME-PASS** — corroborates errata item 6 |
| RT-3 | Whirlwind negative control: Drew empty-handed, `g` held 3 s → MP bar unchanged (68→68 px). Positive −20 MP not observed | **RUNTIME-PASS** (guard) / **INCONCLUSIVE** (−20 MP) — see log RT-3 |
| RT-4 | Live match renders; HP (red) and MP (blue) bars are HUD bars directly under each fighter and visibly shorten as damage is taken | **RUNTIME-PASS** — bars are a usable measurement channel |
| RT-5 | Game Setting screen exposes `Difficulty: Easy/Normal/Hard/Crazy`, `Dinosaurs`, `Giant Object(s)`, `Ridee(s)`, `Normalize Level` | **RUNTIME-PASS** — documents the mode gates available to a tester |
| RT-6 | In-game hotkeys confirmed on the Key Setting overlay: `Backspace` Chat, `Shift+P` Pause, `Shift+R` Restart, `Shift+Q` Quit, `Shift+Z` Auto Zoom, `Shift+H` Resolution High/Low | **RUNTIME-PASS** |
| RT-7 | An ad overlay (`Skip ✕`) and a `ztage.com` banner appear in-match; `AddClickAwayAd` fires in Story mode | **RUNTIME-PASS** — hazard documented |
| RT-8 | VS setup requires **≥2 players and ≥2 teams**. Observed dialogs verbatim: **"There is 1 player only."** and **"There is 1 team only. Need at least 2 teams to start a game."** | **RUNTIME-PASS** — constrains test design |
| RT-9 | A **human** Player 2 card can be joined and left idle → a genuinely passive opponent, which is the correct bench for unconfounded measurements | **RUNTIME-PASS** |
| RT-11 | First attempt: VS Easy selected and match started (`vt03_gameset` / `vt03_ingame`); **result banner not captured** before timebox | **RUNTIME-ATTEMPTED** (attempt only; superseded by RT-12) |
| RT-12 | VS Easy match finished; banner after Continue: **`Team 4 win! (VS Mode Easy)`** (`vt03_result_banner.png` sha256 `0e44ca09…ab528`) | **RUNTIME-PASS** — VT-03 upgraded; Easy button is `SetDiff(3)` so `Global.diff==3` |

**Numeric guard/HP/MP/durability values were not measured.** The HUD exposes
only bars, no numbers (verified: no numeric HP/MP text draw exists in the
decompiled source). Therefore:

- bar-pixel length is the only non-invasive measurement channel;
- exact integer claims (V1 = 3 HP, V2 = 0 HP, 20 MP, `floor(base/10)`) **cannot
  be read precisely enough from the HUD alone** and are **not** claimed as
  runtime-verified here.

This is an honest limitation, not a failure: see §7 and
`manual-test-protocol.md` for the measurement method proposed to the user.

### Evidence-file caveat

Screenshot artifacts from the first runtime attempt were **lost when the
GitHub Actions runner was recycled** (`/tmp/opencode` was emptied between
attempts; the previous worktree `opencode-agent-2882-1` no longer exists). The
observations above were made live in that attempt and are recorded here
honestly; the corresponding `.png` files are **not** recoverable. Any test
re-executed in this attempt will have fresh evidence files, which are listed
individually in `runtime-test-log.md`.

## 7. Measurement method for numeric claims (no game modification)

Because the HUD is bars-only, a tester can still get a **reproducible** number
without patching the game:

1. Crop the bar row from a full-screen capture and count coloured pixels
   (ImageMagick + Pillow, both already in the toolchain).
2. A full bar is a fixed pixel width for a given character/level; measure the
   full width once at the start of a match (`W_full`), then the filled width
   after an event (`W_after`).
3. `value = mMp × W_after / W_full` (or `mHp`), giving a resolution of
   `mMp / W_full` per pixel. For a 150 MP pool over ~68 px that is ≈2.2 MP per
   pixel — enough to distinguish a **20 MP** whirlwind charge (≈9 px) from a
   **40 MP** double charge (≈18 px), and enough to distinguish a 3-HP guard
   event only if the HP pool is small.

For claims where bar resolution is insufficient (integer truncation at
`World.as:955`, `floor(base/10)`), the protocol asks the user to compare
**two controlled runs that differ only in the tested variable** and report the
*direction and rough magnitude* of the difference, not an absolute integer.
That is sufficient to falsify a wrong formula and is honest about what the HUD
can show.

## 8. Verdict

| question | answer |
|---|---|
| Can the official PC v0.7+ build be launched unmodified? | **Yes** — Wine 10.0 wow64 + Xvfb, verified hashes |
| Can a real match be started and observed? | **Yes** — full menu → VS → Game Setting → live fight |
| Can input be injected and read back? | **Yes** — `xdotool` mouse+keyboard, verified by screen changes |
| Can gameplay state be measured? | **Partially** — HP/MP/guard bars yes (pixel-counted); exact integers no |
| Are there safe tests the runner can execute? | **Yes** — see `validation-matrix.csv` for the executed set |
| Does anything require the user's own session? | **Yes** — precise integer/HP/MP/guard values, and any test needing long unattended play |

**Conclusion:** genuine runtime testing is feasible on this runner and has been
used. It does not replace the user's play session for numeric confirmation, and
nothing has been marked RUNTIME-PASS on the strength of a launch, a static
trace, a unit test or a synthetic frame.

## 9. Safety record

- Official executable and SWF unchanged (hashes re-verified before use).
- No patching, recompiling, repacking, code injection or modding.
- No untrusted executables; all tools from the official Ubuntu archive.
- No paid APIs or services.
- No network traffic leaves the runner (all game hosts blackholed / served
  locally).
- Nothing under `main` was touched; no merge performed.
