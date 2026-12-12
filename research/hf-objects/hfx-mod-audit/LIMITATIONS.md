# Limitations — HFX Android Mod APK Audit

Read this before treating any figure in `REPORT.md` as complete or any mod as
benign. Nothing here is verified-safe; `is_verified_safe` is false by design.

## Analysis scope

1. **Static bytecode diff only.** No APK was executed, installed, or traced.
   Runtime behavior (actual URLs requested, code loaded at runtime, timers,
   decryption of embedded payloads) is not observed. The one added external
   URL in hfx-Gokuicon (`tencentscf.com`) was found as a constant-pool string
   in `assets/secure_HF.swf` DoABC block 1 (index 3007) with **no bytecode
   reference** (pool-only); whether/when it is contacted is unknown.
2. **`partial` verdicts are lower bounds.** 6 of 11 diffs have ambiguous
   orphan methods (`?` counts 139–523). For those, added/removed/changed
   method counts can be undercounted and class deltas may miss re-homed
   methods. Only the 5 `complete` rows are exact.
3. **Heuristic risk findings produce false positives.** Observed this run:
   `_-C2` obfuscation identifiers flagged as "C2/exfiltration keyword"
   (`REPORT.md` §2.3); `EventDispatcher`/`displayAsPassword` flagged as
   security-sensitive. Conversely, heuristics can miss real threats (custom
   protocol handlers, reflection-loaded code, encrypted string tables).
4. **One baseline for all mods.** All diffs use `HFX-FullVer-armv8.apk`. Mods
   derived from other official revisions (or from PC v0.7+ content) will show
   baseline-drift noise mixed with genuine mod changes.
5. **Only the largest SWF entry per APK is diffed.** AIR extension
   `library.swf`s, secondary assets, native `.so` libraries, resources, and
   `AndroidManifest.xml` behavior are inventoried (`apk-info.txt`) but not
   bytecode-diffed.

## Acquisition / provenance

6. **6 of 11 APKs have no captured originating page** (Dropbox direct links —
   `SOURCES.md`). Link-rot will make those sources unrecoverable; file identity
   is preserved only by sha256 in `inventory.csv`.
7. **Completeness of the mod set is not provable.** The set = the 11 APKs
   reachable/collected this session. Other HFX APK mods may exist on threads
   not visited, in deleted Dropbox links, or behind reCAPTCHA-gated hosts.
8. **APKs are not committed** (hundreds of MB). Reproducing a diff requires
   re-downloading the exact bytes matched by the recorded sha256; dead links
   make some rows unrepeatable.

## Tool / environment

9. **PC v0.7 vanilla SWF still not obtained.** `HFv0.7.zip` contains an
   encrypted PE overlay (`XOJUMANJ`) — the tool now fails with an actionable
   "encrypted / HFv0.7" error instead of garbage output, but a clean v0.7
   baseline needs a memory dump. Android audit is unaffected (uses the official
   APK baseline).
10. **Runner-local inputs are ephemeral.** Batch logs, extracted SWFs
    (`/tmp/opencode/hfx/`, 818 MB), raw HTML link captures, and the full
    45 MB `diff.json` files are not committed. `reports/*/diff.txt` +
    `summary.json` are the durable subset; full JSON is regenerable by
    re-running `diff`.
11. **Evidence snapshot.** Results reflect `swf-abc-diff` 1.2.0
    (117/117 tests); the 11 reports were re-generated 2026-12-12. Two product
    bugs found during development (source_kind concatenation, dropped
    removed-blocks) were fixed before the batch that produced these reports.
    An earlier 1.1.0 re-diff (container diff + string attribution) had already
    raised hfx-Gokuicon's risk count 141→151; full JSON/text under the two
    report trees.
