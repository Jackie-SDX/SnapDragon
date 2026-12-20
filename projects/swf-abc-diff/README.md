# swf-abc-diff

Professional Python tool that compares two SWF files at the **ActionScript Bytecode (AVM2 / DoABC)** level and reports what changed — built to help detect modder-injected harmful code in Hero Fighter (and any AVM2 SWF).

## Features

- Parse FWS/CWS/ZWS SWF containers and extract every `DoABC` (tag 82) block
- Full AVM2 ABC parse: constant pool, methods, metadata, **instance/class traits**, scripts, method bodies
- Disassemble bytecode with operand classification (u30 / s24 / branch targets)
- Structured **diff** of classes, methods (unified bytecode), and constant-pool strings
- Honest **completeness tracking**: ambiguous method correspondences and failed disassembly are reported, never silently counted as confirmed changes
- Heuristic **risk findings** (URLs, file-system / network APIs, credential-like strings, string floods, …) with confirmed-vs-heuristic separation
- Three report formats: **text**, **HTML**, **JSON**
- Tag-census delta (asset/tag-level changes outside ABC)
- **Container diff** (`zip`/`pe`/`mismatch`): ZIP/APK member inventory + AndroidManifest field deltas (package, versions, permissions, activities, ABIs, native libs, signer); PE sections/overlay/SWF-offset for EXE inputs
- **Flash projector identity + Flash Player version** (`projector-info`, also inside `info`/`diff` for EXE inputs): two-tier SHA-256 fingerprint of the PE image *minus the game SWF* — an exact **image** tier and a layout-independent **runtime** tier (per-section content hashes, `.rsrc` excluded) that answers "do both EXEs embed the same Flash Player runtime?" — plus the embedded Flash Player version from the `VERSIONINFO` resource (string table → `VS_FIXEDFILEINFO` → file-scan fallback → honest `unknown`)
- **Suspicious-string bytecode attribution**: for flagged strings, reports actual code sites (`pushstring` / multiname / namespace / method name) vs **constant-pool-only** (dead literal)

## Requirements

- Python 3.10+ (stdlib only; no third-party packages required)

## Usage

```bash
# From this directory:
python3 -m swf_abc_diff info path/to/file.swf

python3 -m swf_abc_diff dump-abc path/to/file.swf -n 0 -o block0.abc

python3 -m swf_abc_diff disasm path/to/file.swf -n 0 -m getScore

# Flash projector runtime: identity fingerprint + embedded Flash Player version
python3 -m swf_abc_diff projector-info path/to/game.exe    # alias: pe-info

# Full diff (baseline → candidate) with all report formats:
python3 -m swf_abc_diff diff baseline.swf candidate.swf \
  -o ./out --formats text,html,json \
  --max-unified 40 --max-body-lines 12
```

Long-running `diff` and `extract-swf` runs print **timestamped progress lines to stderr** (load → tag alignment → ABC parse → per-block disassembly/matching → risk assessment → report writing), so a multi-minute analysis is never silent. Add `-q/--quiet` to `diff` to suppress them (the final `verdict:` line and `wrote …` paths are always kept for scripting). Progress goes to stderr only, so stdout stays clean for `--stdout`/piped output.

### `diff` options

| Option | Meaning |
|--------|---------|
| `-o / --out-dir` | Output directory for reports |
| `--formats` | Comma list: `text`, `html`, `json` (default all) |
| `--max-unified` | Max changed methods with unified bytecode diff |
| `--max-body-lines` | Max disassembly lines per method body |
| `--include-unchanged` | Include unchanged methods in JSON |
| `-q / --quiet` | Suppress timestamped progress lines on stderr |
| `--fail-on-change` | Exit 1 if any class/method/string change |
| `--fail-on-risk` | Exit 1 if any risk finding |

Exit codes: `0` success, `1` policy failure (when flags above), `2` usage/parse error, `3` analysis incomplete (parse/disassembly failure or unresolved ambiguous correspondence — reports are still written).

## Library API

```python
from swf_abc_diff import load_swf, parse_abc, diff_swfs, write_reports

result = diff_swfs("vanilla.swf", "modded.swf")
write_reports(result, "./out", formats=("text", "html", "json"))
print(result.summary_counts())
```

`diff_swfs(..., progress=print)` emits the same phase messages the CLI prints (each argument is one full message line).

## Real-world sample (HF)

Verified against the official HF v0.7+ build and a real mod (hashes pinned in `validation/manifest.json`):

```bash
python3 -m swf_abc_diff info /path/to/HF_v0.7plus_vanilla.swf
# → 2 DoABC blocks, 574 + 15405 methods, 38 + 1128 classes

# vanilla vs itself → complete/identical, 15,979 unchanged, 0 changes
# vanilla vs "Iczzy VS Heater" → partial/suspicious_changes_detected:
#   7,822 confirmed changed / 7,027 unchanged / 2,260 ambiguous / 0 phantom add-remove
python3 -m swf_abc_diff diff HF_v0.7plus_vanilla.swf Iczzy_VS_Heater.swf \
  -o ./out --formats text,html,json
```

See `validation/REPORT.md` for the full evidence and `python3 validation/validate.py` to re-assert it.

## Design notes

- **AVM2 layout:** `abcFile` stores **all `instance_info` entries first, then all `class_info`** (not interleaved). `option_detail` is `{ u30 val; u8 kind }` (value first). Trait metadata flag is bit `0x40` of the trait *kind byte*.
- **Method matching:**
  - *Named* methods (class/script traits, initializers, parent-anchored nested functions) match by identity: exact key → identical normalized body → (name, arity). Method-index order is only a tie-break **within the same name**, never a cross-file identity.
  - *Nested functions* are attributed to their matched parent via `newfunction` reachability (`<parent>::<nested fn k>`); they are never treated as unreachable merely for lacking class-trait ownership.
  - *Genuinely unreferenced anonymous orphans* pair **only** on identical normalized bodies. Leftovers become `added`/`removed` when one side is exhausted, or **`ambiguous`** when both sides have unmatched bodies — they are never force-paired by index or ordinal position. Ambiguous rows are excluded from confirmed change counts and are surfaced in `summary.methods_ambiguous` and the verdict.
- **Completeness has two dimensions:** structural (parse/disassembly/truncation failures → `incomplete_reasons`, category `analysis_incomplete`) and matching (any ambiguity → `analysis_complete=false`, verdict status `partial`). A run is `complete` only when both are clean. **"No suspicious changes" is never "verified safe"** — `is_verified_safe` is always false.
- **Risk rules are heuristics**, not a verdict — findings carry severity, evidence, and `confirmed_fact` flags; a URL already covered by a `suspicious_string` finding is not duplicated as a separate `url` finding. Always review unified diffs for gameplay-relevant methods.
- Reports embed a generation timestamp and the input paths, so **report file hashes are run-specific** — compare report *contents*, not hashes, across runs. Analysis results (counts, verdicts, findings) are deterministic for identical inputs. Reports are designed for offline review (no network calls).
- `extract-swf` scans a container (EXE/projector) for a valid SWF, skipping decoy/malformed signatures; plain `.zip` archives must be unzipped first.
- **Projector identity is two-tier** (both exclude the game payload: overlay dropped, in-section SWF masked):
  - *image* — raw headers + section data; byte-exact, so any difference in the projector image shows up.
  - *runtime* — machine + per-section content hashes with `.rsrc` excluded and raw offsets/sizes/VAs ignored. The resource section holds the icon/`VERSIONINFO`/manifest the **game** stamps over the projector, and its size shifts every offset after it, so those fields carry no runtime information.
  Two EXEs wrapping different games in the same Flash Player runtime fingerprint identically; a re-versioned/re-packed/foreign runtime does not. `diff` reports `projector: IDENTICAL/DIFFERENT/UNKNOWN` (plus "same runtime code — only the game-stamped .rsrc differs" when only the image tier differs) with a `projector_identity` (info) or `projector_change` (low) finding; it is packaging evidence only and never raises the risk verdict by itself. Real check: `Iczzy VS Heater.exe` vs `Boss Duel v0.14.exe` → identical Flash 11.4.402.278 runtime (`runtime sha256 70d969aa…`), stamped resources differ; `HFv0.7+.exe` (UPX, 10.3.183.11) vs either → different.
- **Flash Player version** resolution: a `StringFileInfo` version is trusted only when that string table identifies Flash (many games overwrite it — `HFv0.7+.exe` reports `Hero Fighter 0.7.1` there while the runtime is `10.3.183.11` in `VS_FIXEDFILEINFO`); otherwise `VS_FIXEDFILEINFO` → whole-file/rsrc string scan → `unknown`. Version parsing tolerates the `wType`/`wValueLength` ambiguities real projector toolchains emit and never aborts a report on a malformed resource.

## Tests

```bash
python3 -m unittest discover -s tests -v   # 117 tests
```

All tests create and clean up their own temporary directories (`tempfile.TemporaryDirectory`) — they pass from a fresh checkout with no pre-existing paths.

## Layout

```
swf_abc_diff/
  swf.py            # container + DoABC extraction
  abc.py            # AVM2 ABC parser
  opcodes.py        # opcode table
  disasm.py         # bytecode disassembler
  diff.py           # structural + bytecode diff
  container_diff.py # ZIP/APK + PE container diff (sections/overlay/manifest)
  projector.py      # Flash projector identity + Flash Player version
  risk.py           # heuristic risk indicators
  report.py         # text / HTML / JSON writers
  __main__.py       # CLI
tests/
  test_swf_abc_diff.py     # matching, completeness, report, CLI
  test_extraction.py       # SWF container scan / decompression safety
  test_container_support.py # ZIP/manifest + PE container fixtures
  test_projector.py        # projector identity + Flash Player version
validation/
  validate.py            # end-to-end assertions vs pinned sample hashes
  manifest.json          # input/output hashes, expected counts
  REPORT.md              # pinned-sample end-to-end validation evidence
reports/
  README.md              # index of all collected diff reports and evidence
  README-HF.md           # PC mod collection summary (74 mods)
  README-HFX.md          # HFX Android mod collection summary (34 APKs)
  mod-collection/        # per-file reports + INDEX/source registers
  hfx-mod-audit/         # 11-APK HFX audit reports
  boss-duel-swf-probe/   # Boss Duel lineage probe reports
  batch-validation/
    PROOF.md               # proof the tool ran on the full real-mod batch
    REPORT.md              # full-run batch narrative + recurring findings
    LIMITATIONS.md         # every gap/limitation of the run
    mod-batch-results.csv  # one row per analyzed entry (hashes, counts, risks)
    mod-batch-results.json # full structured results
    results/               # per-mod diff reports (txt/html/json.gz) + README.md
  hfx-r13-diff-2026-12-18/ # original vs r13 repackaging diff + verification logs
```

## Final real-mod verification

The regression suite contains **117 tests**, and `validation/validate.py`
(pinned hashes + expected counts) passes end-to-end. See
`reports/batch-validation/PROOF.md` for the full-forum run: every reachable PC mod
downloaded and diffed against the official vanilla baseline (63 analyzed,
11 honestly documented failures), the verified extraction fixes (large CWS and
ZWS/LZMA), and the per-mod CSV/JSON results. `reports/batch-validation/results/`
holds the committed text/HTML/JSON diff reports for each analyzed mod
(JSON gzipped — see `results/README.md`).
