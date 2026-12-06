# swf-abc-diff validation report (issue #198)

Branch: `oc/session-198`  
Date: 2026-12-06  
Status: **reproducible — analysis_complete for both runs**

## Scope

Static AVM2 DoABC method/string/tag comparison of:

1. **Vanilla self-comparison** (same file vs itself) — must report identical / zero method changes / non-zero `methods_unchanged`.
2. **Vanilla vs "Iczzy VS Heater"** mod — full text + HTML + JSON reports.

This is **not** behavioural analysis. "No suspicious changes" ≠ verified safe. The mod run correctly returns `suspicious_changes_detected`.

## Inputs (re-downloaded this run; hashes verified)

| Artifact | Size | SHA-256 |
|---|---:|---|
| `HFv0.7+.zip` (MediaFire `6ik4w1t1qsd4ci1`) | 30,634,560 | `4dcb2fce28d5a83cbe15a81ad537a6565dc2685438e148d0e37c8fe5593fc9f4` |
| `HF_v0.7plus_vanilla.swf` | 30,626,200 | `42aec5e683bdcabd5caf6181be5fe74618afe536ec62030734d9536fab1852a8` |
| `Iczzy VS Heater.exe` (MediaFire `a8cg0nk4wdtn46l`) | 45,050,758 | `583702fd84c6a68c2a24dcf58c7df862321fa59c7ea5b02b1b5da5b1db527f6a` |
| `Iczzy_VS_Heater.swf` | 39,321,721 | `50a9d6abf3c70a7e9c163e57ed4694d7aea0c77076c53ace9feced7f42c46d67` |

Both SWFs: FWS ver10, 489 tags, 2 DoABC blocks (`frame1`, `frame2`).  
Vanilla ABC method counts: 574 + 15405. Mod: same method_info counts (574 + 15405).

## Reproduce

```bash
cd research/hf-objects/tools/swf-abc-diff
python3 -m unittest tests.test_swf_abc_diff -v   # 15 tests

python3 -m swf_abc_diff diff \
  /tmp/opencode/samples/HF_v0.7plus_vanilla.swf \
  /tmp/opencode/samples/HF_v0.7plus_vanilla.swf \
  -o /tmp/opencode/samples/out_identical --formats text,json,html

python3 -m swf_abc_diff diff \
  /tmp/opencode/samples/HF_v0.7plus_vanilla.swf \
  /tmp/opencode/samples/Iczzy_VS_Heater.swf \
  -o /tmp/opencode/samples/out_mod --formats text,json,html
```

Or: `python3 validation/validate.py` (asserts hashes, counts, verdicts).

## Results

### 1) Vanilla self-comparison

| Field | Value |
|---|---|
| verdict | `complete/identical` |
| analysis_complete | true |
| methods_unchanged | **15,979** (574 + 15,405) |
| methods_changed / added / removed | 0 / 0 / 0 |
| is_verified_safe | **false** (self-identity only) |

Report SHA-256 (this run):

- `diff.txt` `562eee1ec6b049a707326543e1d18ac77448214f4f13a7c90b8ced884b6a40cb`
- `diff.json` `158429837e37b13c6bd8b61e934bf16469223fe0113ee6335b648caba84f5936`
- `diff.html` `c6529b733bd8f2c0c416db358be20d37cc93fecf10747a126f02d3c300c9331d`

### 2) Vanilla vs Iczzy VS Heater

| Field | Value |
|---|---|
| verdict | `complete/suspicious_changes_detected` |
| analysis_complete | true (no incomplete_reasons) |
| methods_unchanged | **6,991** |
| methods_changed | **8,988** |
| methods_added / removed | **0 / 0** (was 2,951 / 2,951 before matcher fixes) |
| classes_changed | 1,168 |
| strings +/− | +3 / −108 |
| risks | 4 (high modified_logic; medium suspicious_string + url `http://ztage.com/forum`; low tag_change codes 14, 87) |
| is_verified_safe | **false** |

Report SHA-256 (this run):

- `diff.txt` `13c4e8c701cdc61f45230c0da72432ded6a6b3a51ba42aa8a58f336ed57666d7`
- `diff.json` `db8f10eb5e715106c5a6be747697d1b9ef75bec52f6c16a194d39e2c517d6ae8`
- `diff.html` `2b9db6fbefd42e2ad02ea7c52c97febf5fd57afc0ed61ade54141e0b5813f9a1`

Full reports are **not** committed (JSON ≈ 31 MB); regenerate with the commands above. Hashes above pin this run's outputs under `/tmp/opencode/samples/out_*`.

## Independent cross-check

Re-parsed both ABCs with `parse_abc` + `_diff_method_records` (no `diff_swfs` summary path):

- `changed=8988`, `unchanged=6991`, `added=0`, `removed=0`
- `raw_eq_changed_bug=0`, `should_be_unchanged_bug=0`
- Matches `DiffResult.summary_counts()` exactly.

## Matcher fixes (why pre-fix numbers were wrong)

Pre-fix mod summary had `methods_unchanged: 0`, `methods_added/removed: 2990` each — diagnostic artifacts, not real add/remove.

| Bug | Fix |
|---|---|
| `method_signature` embeds `anonymous_<method_index>` → byte-equal bodies marked `sig_diff` | `_sig_for_compare()` strips `anonymous_\d+` for equality only |
| Orphan `match_key` used `body_sha[:16]` → rewritten bodies never matched (phantom added+removed) | key by `method_index`; pass-3 pairs orphans by `method_index` |
| `summary_counts` double-counted unchanged | only `sum(block.methods_unchanged)` |
| JSON blocks / HTML summary omitted `methods_unchanged` | added to both renderers |
| Risk sample double-prefixed `<orphan>.<orphan>.` | use `m.key` as-is |

Regression tests: `tests/test_swf_abc_diff.py` (+4) — label/offset normalization, identical self-diff counts + JSON field, anonymous-sig equality, orphan not body-hash-keyed. **15/15 pass.**

## Residual change character (mod)

Of 8,988 changed methods:

- **~8,771** inject `newobject 536870911` (`0x1FFFFFFF`) dead-code into methods that already share the `getlocal_0; pushbyte 37; pushbyte 34; ifne; returnvoid` prologue (vanilla already has that prologue; mod adds the junk `newobject` + label shifts).
- **~4** inject the `pushbyte 37` prologue where vanilla lacked it.
- **~213** other: includes genuine gameplay/`Console`/`SystemManager` logic edits, offset-only residue, and a few **INCOMPLETE DISASSEMBLY** markers (unknown opcodes — encrypted/obfuscated stretches; flagged by the tool's incomplete path, not hidden).

Strings removed (108) are mostly map/location display names; added: `FocusManager.getChildIndex failed`, `http://ztage.com/forum`, `ver 0.7`.

Tag content: DoABC size growth; `DefineSound#14` 161209→8066874; `DefineBinaryData#87` payload changes.

## Limitations (verbatim from tool verdict)

- Static analysis only — no execution, sandboxing, or behavioural monitoring.
- Heuristic findings are indicators, not proof of malware; absence of findings is not proof that a mod is safe.
- This tool does not evaluate the trustworthiness of the baseline itself.
- Only SWF/DoABC content was compared; PE/loader behaviour, resources outside the SWF, and runtime data files are out of scope.

## Code under test

- `swf_abc_diff/diff.py` — matcher (`_sig_for_compare`, orphan keys, pass-3 `method_index` pairing, summary counts)
- `swf_abc_diff/report.py` — JSON block `methods_unchanged`, HTML summary line
- `swf_abc_diff/risk.py` — example key formatting
- `tests/test_swf_abc_diff.py` — 15 tests
