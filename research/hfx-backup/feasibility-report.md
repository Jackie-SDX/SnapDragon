# HFX backup system — feasibility report (issue #217)

**Request:** "HFX-LOCAL-BACKUP-SYSTEM" — a fan asks whether normal HFX has any backup system, or
whether everything is stored locally (admin answered: *"There is no backup system unfortunately.
Only rooted phones can have it backed up."*), and suggests alternatives (all-heroes-unlocked save).

**Verdict up front:** The admin's statement is *effectively correct for the sideloaded full-version
APK most fans run*, but incomplete: the Play Store build of HFX is technically eligible for
Google's automatic cloud backup. A real, player-friendly backup system is **feasible**; the only
route that works for *every* player (no root, sideloaded or not) is an **in-game export/import
feature patched into the game's SWF**, which our existing tooling can target. Details and evidence
below.

---

## 1. What HFX's save data actually is (verified from the release build)

All findings below come from the Phase 1 release payload
(`hf-objects-phase1-2026-12-01`, SHA-256
`66737b03838b27a5ee39ad1e689e92b68cbbf60fa40f7e9ac1b75783226892e0`):

| Item | Value | How verified |
|---|---|---|
| APK | `HeroFighterX_FullVer-armv8.apk`, 58,084,189 B, sha256 `2c77513f9f7a27595f4cf985a37363c038b025eacc89c7e2374df7ca8adf290a` | SHA-256 recompute, matches Phase 1 |
| Package | `air.com.martialstudio.herofighterx1` | AXML manifest dump (`axml_dump.py`) |
| Version | versionName 1.091 / versionCode 1091000 | same |
| SDK | minSdk 21, **targetSdk 36**, non-debuggable | same |
| Backup flags | **no `android:allowBackup` attribute** (→ defaults to **true**), no `fullBackupContent`, no `dataExtractionRules` | same |
| Save mechanism | `SharedObject.getLocal('heroFighterX')` — a local Flash SharedObject (`.sol` file) | ABC scan of all 5,099 method bodies (`find_save_api.py`, built on session-198 `swf-abc-diff`) |
| Existing export feature | **none** — zero `FileReference` / `browseForSave` usage in the whole game ABC | same scan |
| Runtime storage | Adobe AIR runtime (`libCore.so`, v51.x) contains `getAndroidAppDataPath`, `applicationStorageDirectory`, `#SharedObjects`, `.sol`, `SharedObject.getLocal` | `strings libCore.so` |
| Save location | under the app's **private** data dir, in AIR's `#SharedObjects` folder (i.e. `/data/data/air.com.martialstudio.herofighterx1/…/#SharedObjects/…`); readable only by root / backup transports | AIR runtime strings + AIR docs (`File.applicationStorageDirectory`, `SharedObject`) |
| File I/O in game | `flash.filesystem::File`/`FileStream` **is** linked and used (24 refs), but only by the built-in sprite-editor save/load routines (`Save`/`Spt`/`SptO`), not by the game save path | ABC disassembly of methods 69, 75–78, 239, 800 |

So: **the save is one small local file in app-private storage. Nothing else (settings, cache aside)
is at stake.** The game never offers the player any way to move it.

## 2. Why "only rooted phones" is *nearly* right — current options, tested against the docs

### 2.1 Root — works (admin is correct here)
Copying the `#SharedObjects/*.sol` file out of `/data/data/…` with root trivially backs up the
save; restoring = copying it back (app stopped). ✅

### 2.2 `adb backup` — blocked on Android 12+ for this build
Android's official backup guide (developer.android.com/guide/topics/data/backup): for apps
**targeting Android 12 (API 31) or higher, `adb backup` no longer includes app data unless the
app is `android:debuggable="true"`**. HFX is **targetSdk 36 and non-debuggable** → on any
Android 12+ device `adb backup` yields no save data. On Android 11 and older devices it can
still work (targetSdk restriction doesn't apply there). ⚠️ Partial.

### 2.3 Google Auto Backup (cloud) — eligible, *if installed from Play*
- `allowBackup` defaults to **true** and the manifest doesn't override it → HFX is technically
  eligible for Auto Backup (internal-storage files included by default; 25 MB quota, plenty for
  a `.sol`).
- **Caveat A (install source):** Google's device-to-device transfer help
  (support.google.com/pixelphone/answer/7179901) states apps transfer *"if the app was downloaded
  or purchased through Google Play Store."* Google ties backup/restore coverage to Play-installed
  apps; a **sideloaded APK (the fan's case) is not guaranteed any cloud/D2D backup coverage**.
- **Caveat B (restoration):** even when backed up, restore happens on a *new device setup*, not
  on demand — it's disaster recovery, not a player-facing backup/restore button.
- ✅ for Play-store users as passive disaster recovery; ❌ for the sideloaded audience this issue
  is about.

### 2.4 Shizuku-based no-root backup tools — promising, **unverified in this run**
Tools such as Swift Backup / DataBackup (Shizuku = adb-privileged helper, no root) are widely
reported to back up app data on modern Android. We could **not verify their exact mechanism or
limits from official docs within this run** (search engines were CAPTCHA-blocked; only direct
doc fetches worked). Treat as "worth the fan trying first" — cheapest possible fix, zero code.

### 2.5 Debuggable-repack — a modding route this repo already owns
Rebuilding the APK with `android:debuggable="true"` re-enables `adb backup` on Android 12+ per
the rule above. This repo already ships modded APKs, so it's in-scope, but it changes runtime
behavior (debugger-attachable, some perf/security downsides) and shouldn't be *the* answer.

## 3. Routes to an actual backup system (the feature the fan asked for)

### Route A — in-game export/import (recommended; the only universal one) ✅ feasible
Patch the game SWF so the player can **export** the `heroFighterX` SharedObject to a file
(shared storage / user-chosen location) and **import** it back on another device.

- **APIs are all present and documented:** AIR `File.browseForSave()` / `File.browseForOpen()`
  (user file picker, no storage permissions needed on modern Android via SAF),
  `FileStream`, `File.applicationStorageDirectory` (read the `.sol`),
  `File.preventBackup` (all confirmed in the AIR reference at airsdk.dev).
- **Our tooling already parses this exact SWF** — session-198's `swf-abc-diff` disassembled all
  5,099 method bodies and located the save methods; the game already links `flash.filesystem`,
  so no new native dependency is introduced.
- **Honest gap:** `swf-abc-diff` is a parser/differ; it has **no ABC writer yet**. Adding
  export/import means authoring new ABC methods (constant-pool + method-body serialization —
  a well-documented format) or hooking an existing menu method. This is real engineering, not a
  one-liner, but it is bounded and testable (disassemble → patch → re-verify → sideload on a
  test device). Effort estimate: **moderate** (tooling first, then a small UI hook).
- **Result:** works for every player, no root, survives uninstall if the exported file lives in
  shared storage; moving phones = copy one file.

### Route B — explicit Auto Backup config (cheap, complements A) ✅ easy
Manifest already has `allowBackup=true` by default; adding
`android:dataExtractionRules` (API 31+) / `android:fullBackupContent` to explicitly include the
`#SharedObjects` data makes cloud + device-to-device backup deterministic for **Play-installed**
copies. Effect: passive disaster recovery for store users. Does nothing for sideloaded installs.
Effort: trivial manifest edit + rebuild.

### Route C — cloud save via server (heavy)⚠️
The game already uses `URLLoader`/`URLRequest`, so uploading a save is technically natural —
but it needs a hosted endpoint, accounts/privacy handling, and long-term maintenance. Not
recommended for this request.

### Route D — player-side, no code (what the fan can do today)
1. Try a Shizuku-based backup app (§2.4) — unverified but free to attempt.
2. Root: copy the `.sol` (§2.1).
3. Android ≤11 device: `adb backup -f hfx.ab air.com.martialstudio.herofighterx1`.
4. Play-store install of HFX: rely on Auto Backup + set up the new phone with the same Google
   account (§2.3).

### Route E — "all heroes unlocked" (the fan's alternative) — ✅ delivered as a tool
That is a **save-file edit**, not a backup: it requires decoding the AMF structure inside
`heroFighterX.sol` and crafting one. Originally out of scope for #217, then requested by the
admin — and now implemented as **`hfxsave.py`** (same directory): decodes `.sol` / `.hfxsave`
into commented, hand-editable text and encodes game-importable saves back, with self-validated
round-trips and consistency warnings (gem/ham coupling, level caps, act/stages). Tested by
`test_hfxsave.py` (47 checks incl. Ruffle import-compat against the real `HFXFormat` path).
Still not a substitute for a backup system (Route A), and note the session-198 mod audit found
HFX has no legitimate mod loading path — Route A's own import validates every save through
`HFXFormat.as`, so malformed edits are rejected at import rather than crashing the game.

## 4. Recommendation

| For | Do |
|---|---|
| The fan, today | Route D (Shizuku tool first, root if available) |
| This repo, cheap win | Route B (manifest backup rules) on any rebuilt/Play artifact |
| This repo, the real feature | Route A (export/import in-game) — build the ABC-writer patch path; we already have the parse side |

**Bottom line to the admin's claim:** rooted phones are indeed the only *trivial* path today, and
sideloaded installs get no Google backup — but the save is a single tiny local file, Android's
backup plumbing is already half-eligible (`allowBackup` defaults true), and a genuine in-game
export/import feature is technically within reach of the tooling this repo already has.

---

## Appendix — reproduction

```bash
# payload (Phase 1 release, re-hashed this run)
sha256sum hf-objects-phase1-2026-12-01.tar.zst
#   66737b03838b27a5ee39ad1e689e92b68cbbf60fa40f7e9ac1b75783226892e0

# manifest dump (new, dependency-free): tools in research/hfx-backup/tools/
python3 research/hfx-backup/tools/axml_dump.py <HFX.apk>   # dumps manifest incl. <application> attrs
#   package=air.com.martialstudio.herofighterx1 versionName=1.091 versionCode=1091000
#   minSdk=21 targetSdk=36 debuggable=false allowBackup=<absent→true>

# save API scan (session-198 swf-abc-diff; extract it first:
#   git archive origin/oc/session-198 research/hf-objects/tools/swf-abc-diff | tar -x)
python3 research/hfx-backup/tools/find_save_api.py <HeroFighterX_FullVer.swf> \
    research/hf-objects/tools/swf-abc-diff
#   SharedObject.getLocal('heroFighterX') found; no FileReference/browseForSave; 5099 bodies scanned
```

Sources consulted (direct fetch; web search was CAPTCHA-blocked this run):
developer.android.com/guide/topics/data/backup · support.google.com/pixelphone/answer/7179901 ·
airsdk.dev File / SharedObject / FileStream references.
