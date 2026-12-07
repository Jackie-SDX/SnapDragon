# swf-abc-diff validation report (issue #198)

Branch: `oc/session-198`  
Date: 2026-12-06 (corrected matcher run)  
Status: **reproducible — honest completeness; mod run is `partial` by design**

## Scope

Static AVM2 DoABC method/string/tag comparison of:

1. **Vanilla self-comparison** (same file vs itself) — must report identical / zero method changes / non-zero `methods_unchanged`.
2. **Vanilla vs "Iczzy VS Heater"** mod — full text + HTML + JSON reports.

This is **not** behavioural analysis. "No suspicious changes" ≠ verified safe. The mod run correctly returns `suspicious_changes_detected` with `verdict.status = partial` because some correspondences are genuinely ambiguous.

## Inputs (re-downloaded this run; hashes verified)

| Artifact | Size | SHA-256 |
|---|---:|---|
| `HFv0.7+.zip` (MediaFire `6ik4w1t1qsd4ci1`) | 30,634,560 | `4dcb2fce28d5a83cbe15a81ad537a6565dc2685438e148d0e37c8fe5593fc9f4` |
| `HF_v0.7plus_vanilla.swf` (extracted by this tool from `HFv0.7+.exe`) | 30,626,200 | `42aec5e683bdcabd5caf6181be5fe74618afe536ec62030734d9536fab1852a8` |
| `Iczzy VS Heater.exe` (MediaFire `a8cg0nk4wdtn46l`) | 45,050,758 | `583702fd84c6a68c2a24dcf58c7df862321fa59c7ea5b02b1b5da5b1db527f6a` |
| `Iczzy_VS_Heater.swf` (extracted by this tool) | 39,321,721 | `50a9d6abf3c70a7e9c163e57ed4694d7aea0c77076c53ace9feced7f42c46d67` |

All four hashes match the pinned references. Both SWFs: FWS ver10, 489 tags, 2 DoABC blocks (`frame1`, `frame2`). Vanilla ABC method counts: 574 + 15405. Mod: same method_info counts (574 + 15405).

Note: `HFv0.7+.zip` contains `HFv0.7+.exe` (not a bare SWF) — `extract-swf` must be run on the unzipped EXE.

## Reproduce

```bash
cd research/hf-objects/tools/swf-abc-diff
python3 -m unittest discover -s tests -v        # 84 tests

# inputs at /tmp/opencode/samples (SAMPLES_DIR overrides)
python3 -m swf_abc_diff extract-swf "/tmp/opencode/samples/hf_unzipped/HFv0.7+.exe" \
  -o /tmp/opencode/samples/HF_v0.7plus_vanilla.swf
python3 -m swf_abc_diff extract-swf "/tmp/opencode/samples/Iczzy VS Heater.exe" \
  -o /tmp/opencode/samples/Iczzy_VS_Heater.swf

python3 -m swf_abc_diff diff \
  /tmp/opencode/samples/HF_v0.7plus_vanilla.swf \
  /tmp/opencode/samples/HF_v0.7plus_vanilla.swf \
  -o /tmp/opencode/samples/out_identical --formats text,json,html

python3 -m swf_abc_diff diff \
  /tmp/opencode/samples/HF_v0.7plus_vanilla.swf \
  /tmp/opencode/samples/Iczzy_VS_Heater.swf \
  -o /tmp/opencode/samples/out_mod --formats text,json,html
```

Or: `python3 validation/validate.py` (asserts hashes, counts, verdicts, risk dedup).

## Results

### 1) Vanilla self-comparison

| Field | Value |
|---|---|
| verdict | `complete/identical` |
| analysis_complete | true |
| methods_unchanged | **15,979** (574 + 15,405) |
| methods_changed / added / removed / ambiguous | 0 / 0 / 0 / 0 |
| is_verified_safe | **false** (self-identity only) |

Report SHA-256 (this run):

- `diff.txt` `be12f8f44e51e2db88e93858496896c343a014b185211999bccb89bc5ba8275b`
- `diff.json` `5103c6925e4e29304e254037170ed93413152b0f29a3680cfd292cdb2491f14b`
- `diff.html` `429772fa53c03f1b3948e17715bb5ee8090e9a420198b5564c2d56982e54b696`

### 2) Vanilla vs Iczzy VS Heater

| Field | Value |
|---|---|
| verdict status | **`partial`** (ambiguous matching — honest, not hidden) |
| verdict category | `suspicious_changes_detected` |
| analysis_complete | **false** — 2,260 unreferenced-method correspondences unresolved |
| methods_unchanged | **7,027** |
| methods_changed (confirmed) | **7,822** (recalculated with corrected matcher) |
| methods_ambiguous | **2,260** — excluded from confirmed change counts |
| methods_added / removed | **0 / 0** (no phantom add/remove; no ordinal force-pairing) |
| classes_changed | 1,166 |
| strings +/− | +3 / −108 |
| risks | **3** (high `modified_logic` ×5,231 methods; medium `suspicious_string` URL; low `tag_change` codes 14, 87) |
| is_verified_safe | **false** |

Report SHA-256 (this run):

- `diff.txt` `8b3db6df6bd629219259cc012bd3b6e839c8970c65b9d2ace620174f91daf2a4`
- `diff.json` `80a69dea163fe552482f6a67c0c4e4fa79187b76123105ba89eec3d9b714b831`
- `diff.html` `829776e573d948e0f01f504fe8478792c3de7cbd5492b55cd4f70fce08064665`

Full reports are **not** committed (JSON ≈ 20 MB); regenerate with the commands above. Hashes above pin this run's outputs under `/tmp/opencode/samples/out_*` — they are **run-specific** (reports embed a generation timestamp and input paths); input SWF hashes are stable and must match exactly.

### Why the numbers changed (matcher corrections)

The previous run reported 8,988 changed / 0 ambiguous with ordinal orphan pairing. That treated local method indices as cross-file identity — unsound. Now:

| Before (unsound) | Now (corrected) |
|---|---|
| 8,988 "changed" (includes forced orphan pairs) | **7,822 confirmed changed** + **2,260 ambiguous** (reported, not guessed) |
| analysis_complete: true | **false** while ambiguity remains; verdict `partial` |
| 4 risks (URL counted twice: `suspicious_string` + `url`) | **3 risks** — URL covered once |
| ordinal pass-3 orphan pairing | orphans pair only on identical normalized body; leftovers → added/removed/ambiguous |

Ambiguity sources (mod run): two orphan populations with no reliable correspondence — 1,091 baseline vs 1,091 candidate bodies (2,182 rows) and 39 vs 39 bodies (78 rows). These are never presented as confirmed modifications.

## Independent cross-check

- Per-block method counts summed from the generated JSON equal the summary counts exactly (both runs).
- Self-diff re-run is deterministic (identical summary, `complete/identical`).
- Changed-method JSON rows all carry unified-diff evidence (spot-checked).
- **7,704 / 7,822** confirmed-changed methods contain the `newobject 536870911` (`0x1FFFFFFF`) junk-injection marker — consistent with the known modding artefact; the remainder are genuine logic edits (e.g. `ErrorField.show`, `Console`/`SystemManager` including `allowDomain`/`allowInsecureDomain`, Flex bootstrap).

## Residual change character (mod)

- **~7,704** changed methods inject `newobject 536870911` dead-code into methods that already share the `getlocal_0; pushbyte 37; pushbyte 34; ifne; returnvoid` prologue.
- **~118** other confirmed changes: gameplay/`Console`/`SystemManager` logic edits and offset-only residue; a few carry **INCOMPLETE DISASSEMBLY** markers (unknown opcodes — encrypted/obfuscated stretches), surfaced through the tool's incomplete path, not hidden.
- Strings removed (108) are mostly map/location display names; added: `FocusManager.getChildIndex failed`, `http://ztage.com/forum`, `ver 0.7`.
- Tag content: 2× DoABC growth; `DefineSound#14` 161209→8066874; 2× `DefineBinaryData#87` payload changes.

## Limitations (verbatim from tool verdict)

- Static analysis only — no execution, sandboxing, or behavioural monitoring.
- Heuristic findings are indicators, not proof of malware; absence of findings is not proof that a mod is safe.
- This tool does not evaluate the trustworthiness of the baseline itself.
- Only SWF/DoABC content was compared; PE/loader behaviour, resources outside the SWF, and runtime data files are out of scope.
- 2,260 unreferenced method correspondence(s) unresolved (ambiguous) — reported separately and excluded from confirmed change counts.

### Run-level limitations

- A **second** real mod was attempted for extra coverage but not obtained in this run: hf-empire.com serves a bot challenge to plain HTTP clients, and the MediaFire folder (`BEBD'S MOD`) exposes its file list only through a JS session API. The pinned vanilla-vs-Iczzy pair plus synthetic added/removed/ambiguous regression tests cover the matcher paths; a future run with browser-based download can add a second real mod.
- Mod runs on this pair keep identical method_info counts on both sides, so real-data `added`/`removed` paths are validated by regression tests rather than this particular mod.

## Code under test

- `swf_abc_diff/diff.py` — matcher (`_diff_method_records`, `_diff_anonymous_orphans`, newfunction reachability, ambiguity accounting, completeness verdict)
- `swf_abc_diff/risk.py` — URL/string dedup, verdict builder
- `swf_abc_diff/report.py` — text/HTML/JSON renderers incl. `methods_ambiguous`
- `tests/` — 84 tests (extraction, matching, completeness, CLI, container/APK/MochiCrypt; all use `tempfile.TemporaryDirectory`)
