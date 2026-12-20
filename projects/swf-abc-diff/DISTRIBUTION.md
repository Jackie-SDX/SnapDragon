# Standalone distribution — swf-abc-diff v1.2.0

This project contains the SWF ActionScript Bytecode (AVM2 / DoABC) analysis tool — its source, tests, and pinned validation harness — plus the collected diff reports and evidence under `reports/`. No game files, mod files, or raw downloads are included.

## Requirements

- Python 3.10 or newer
- Python standard library only; no pip dependencies and no network access at runtime

## Quick start

Run these commands from this directory:

```bash
python3 --version
python3 -m swf_abc_diff --version
python3 -m swf_abc_diff info /path/to/file.swf
python3 -m swf_abc_diff projector-info /path/to/game.exe
python3 -m swf_abc_diff extract-swf /path/to/mod.exe -o /path/to/mod.swf
python3 -m swf_abc_diff diff /path/to/baseline.swf /path/to/candidate.swf -o ./reports --formats text,html,json
python3 -m unittest discover -s tests -v
```

## Included

- `swf_abc_diff/` — complete CLI and Python library source (v1.2.0).
- `tests/` — unit and regression suite (117 tests; self-contained, temporary directories only).
- `validation/` — pinned-hash validation harness: `validate.py`, `manifest.json`, and `REPORT.md` with the recorded evidence. Sample inputs are not bundled; supply the two sample SWFs listed in `manifest.json` under `./samples` (or set `SAMPLES_DIR`) to replay it.
- `README.md` — full usage, options, library API, and design notes.
- `DISTRIBUTION.md` — this file.
- `reports/` — collected diff reports and evidence: PC/HFX mod collection, 11-APK HFX audit, Boss Duel probe, full-forum batch validation, and the r13 repackaging diff package. See `reports/README.md`.

## Intentionally excluded

- Original game packages, Flash projector EXEs, mod executables, raw SWFs, APKs, and extracted game data.
- Raw per-mod inputs; the tool regenerates any report from its inputs.

## Interpretation and safety limits

This is static SWF/AVM2 analysis. It does not execute or sandbox executables. Findings are review indicators, not proof of malicious behaviour. A partial or clean-looking result is not a safety certification; the tool never marks inputs verified-safe. Read `validation/REPORT.md` before interpreting validation results.
