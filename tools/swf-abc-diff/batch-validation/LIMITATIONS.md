# Limitations — `swf-abc-diff` full fid=37 run

**Date:** 2026-12-07 · **Branch:** `oc/session-198`

Honest scope statement for the full forum run. Nothing here is hidden in the
CSV/JSON: every item below also appears as `not_analyzed` rows or verdict
limitations in `mod-batch-results.json`.

## 1. What the tool does not claim, ever

- **No mod is "verified safe."** `is_verified_safe` is always `false`. The
  verdicts are static heuristics over AVM2 bytecode, not a safety
  certification, and the tool never executes the files it reads.
- **Findings are review indicators, not proof of malice.** A URL or
  `allowDomain` change may be intentional; it is surfaced for a human.
- **PE/loader behaviour is out of scope.** The tool extracts and diffs the
  embedded SWF; what the projector/launcher does at runtime (file system,
  network, DLLs) is not observed. This is static analysis only.

## 2. Extraction failures (protected/obfuscated builds)

| Mod | Result |
|-----|--------|
| `HFE·T v1.4.3.exe` | `extract-failed: no plausible SWF signature (FWS/CWS/ZWS)` |
| `HFE·T 1.3.8.exe` | same |
| `HFET 1.3.2b BDskin_2025_5_22 (2).exe` | same |

Investigation performed on these binaries: no standard packer markers
(UPX / Enigma / MPRESS / .NET / Go build info), no projector strings
(`ShockwaveFlash`, `Flash Player`), no `FWS`/`CWS`/`ZWS` magic anywhere in the
file, and no recoverable raw-Deflate/zlib streams carrying a SWF. The payload
is custom-encrypted or heavily re-packed. **Static SWF recovery from these
files is impossible with any signature-based tool**; a runtime dump (debugger /
memory extraction) would be required, which is outside this tool's design.
They are reported as failures, never as "clean".

## 3. Coverage gaps (downloads)

- **Mobile / secondary targets skipped:** 8 Android APK links and HFv0.7+
  Mobile Support threads — out of PC-tool scope (documented as not-downloaded).
- **Google Drive:** 2 files refused (`gdown` permission error — file sharing
  restricted), remaining reachable ones downloaded and deduplicated by hash.
- **Mega.nz:** 15/20 links failed (`megadl` — expired/removed or key-invalid);
  5 succeeded. Failures are listed in the run log, not silently dropped.
- **Dead links:** MediaFire 404s and forum-attachment rot encountered during
  the scrape — recorded as `not_analyzed` rows.
- **1,111 unique ready links were classified but not downloaded (inventory
  only):** 3.8 GB of mostly-small BEBD character/stage/skin data packs
  (1,073 BEBD-named/foldered, median 1 MB) in MediaFire folder listings.
  Two samples were downloaded and attempted: one had no SWF/PE container
  (`no-container`), one contained only texture-tool EXEs that are themselves
  packed (`extract-failed`). Diffing data packs against a vanilla SWF is
  meaningless; they are inventory, not analysis. Every downloaded file was
  sha256-verified against the MediaFire/Mega hash; 7 cross-host duplicates
  were deduplicated.

## 4. Analysis limitations

- **Ambiguity forces `partial` verdicts.** Full-rebuild mods vs the vanilla
  baseline leave ~2,260 method correspondences unresolved; these are excluded
  from `methods_changed` and surfaced as `methods_ambiguous`, and
  `analysis_complete=false`. Confirmed counts and risk findings remain valid;
  totals are not silently padded.
- **Single baseline.** All diffs are vs official HF v0.7+ vanilla. A mod built
  *on top of another mod* will therefore show very large change sets
  (~7,800 changed methods); per-mod-to-per-mod comparison would need a
  different baseline (supported by the CLI: any two SWFs can be diffed).
- **Static only.** Behaviour that only appears at runtime (dynamic
  `loadMovie`/`URLLoader` targets, `getURL` with computed strings) is only
  partially visible; string findings are heuristics over constant pools.
- **Report size.** Raw JSON is ~21 MB/mod (per-block unchanged-method lists);
  committed as `diff.json.gz` (~1.2 MB) — lossless, decompress to read.
