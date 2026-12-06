# Standalone distribution — swf-abc-diff v1.0.0

This bundle contains only the SWF ActionScript Bytecode (AVM2 / DoABC) analysis tool and its directly relevant tests and verification evidence.

## Requirements
- Python 3.10 or newer
- Python standard library only; no pip dependencies or network access required at runtime

## Quick start
Run these commands from this directory:

```bash
python3 --version
python3 -m swf_abc_diff --version
python3 -m swf_abc_diff info /path/to/file.swf
python3 -m swf_abc_diff extract-swf /path/to/mod.exe -o /path/to/mod.swf
python3 -m swf_abc_diff diff /path/to/vanilla.swf /path/to/mod.swf -o ./reports --formats text,html,json
python3 -m unittest discover -s tests -v
```

## Included
- Complete CLI and Python library source.
- Unit and regression tests (60-test suite).
- Validation script, pinned input/output manifest, and historical validation report.
- Final employer-facing proof, final batch report, and the CSV/JSON summary for all 20 tested PC mods.

## Intentionally excluded
- Original HF/HFX game packages, Flash projector EXEs, mod executables, raw SWFs, extracted game data, and per-mod binary/report working directories.
- These are not required to run the tool and are excluded for size, provenance, and distribution hygiene. The included validation script needs the two reference SWFs listed in `validation/manifest.json`; supply them separately and set `SAMPLES_DIR` if you want to replay that pinned sample validation.
- No files from the unrelated HF website, gameplay guide, HFW, or other repository projects.

## Interpretation and safety limits
This is static SWF/AVM2 analysis. It does not execute or sandbox executables. Findings are review indicators, not proof of malicious behaviour. A partial or clean-looking result is not a safety certification; the tool never marks inputs verified-safe. Review the included `batch-validation/PROOF.md` and `batch-validation/REPORT.md` before interpreting the benchmark results.


