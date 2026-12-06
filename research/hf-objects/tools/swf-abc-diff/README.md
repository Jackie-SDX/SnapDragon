# swf-abc-diff

Professional Python tool that compares two SWF files at the **ActionScript Bytecode (AVM2 / DoABC)** level and reports what changed — built to help detect modder-injected harmful code in Hero Fighter (and any AVM2 SWF).

## Features

- Parse FWS/CWS/ZWS SWF containers and extract every `DoABC` (tag 82) block
- Full AVM2 ABC parse: constant pool, methods, metadata, **instance/class traits**, scripts, method bodies
- Disassemble bytecode with operand classification (u30 / s24 / branch targets)
- Structured **diff** of classes, methods (unified bytecode), and constant-pool strings
- Heuristic **risk findings** (URLs, file-system / network APIs, credential-like strings, string floods, …)
- Three report formats: **text**, **HTML**, **JSON**
- Tag-census delta (asset/tag-level changes outside ABC)

## Requirements

- Python 3.10+ (stdlib only; no third-party packages required)

## Usage

```bash
# From this directory:
python3 -m swf_abc_diff info path/to/file.swf

python3 -m swf_abc_diff dump-abc path/to/file.swf -n 0 -o block0.abc

python3 -m swf_abc_diff disasm path/to/file.swf -n 0 -m getScore

# Full diff (baseline → candidate) with all report formats:
python3 -m swf_abc_diff diff baseline.swf candidate.swf \
  -o ./out --formats text,html,json \
  --max-unified 40 --max-body-lines 12
```

### `diff` options

| Option | Meaning |
|--------|---------|
| `-o / --out-dir` | Output directory for reports |
| `--formats` | Comma list: `text`, `html`, `json` (default all) |
| `--max-unified` | Max changed methods with unified bytecode diff |
| `--max-body-lines` | Max disassembly lines per method body |
| `--include-unchanged` | Include unchanged methods in JSON |
| `--fail-on-change` | Exit 1 if any class/method/string change |
| `--fail-on-risk` | Exit 1 if any risk finding |

Exit codes: `0` success, `1` policy failure (when flags above), `2` usage/parse error.

## Library API

```python
from swf_abc_diff import load_swf, parse_abc, diff_swfs, write_reports

result = diff_swfs("vanilla.swf", "modded.swf")
write_reports(result, "./out", formats=("text", "html", "json"))
print(result.summary_counts())
```

## Real-world sample (HF)

On the project’s extracted samples (see session notes):

```bash
python3 -m swf_abc_diff info /path/to/HF_v0.7+.swf
# → 2 DoABC blocks, 574 + 15405 methods, 38 + 1128 classes

python3 -m swf_abc_diff diff HF_v0.7+.swf HeroFighterX_extracted.swf \
  -o ./hf_vs_hfx --formats text,html,json
```

Report highlights risk-oriented deltas (e.g. added `flash.filesystem::FileStream` / `navigateToURL` references in HFX) with per-method unified bytecode diffs for manual review.

## Design notes

- **AVM2 layout:** `abcFile` stores **all `instance_info` entries first, then all `class_info`** (not interleaved). `option_detail` is `{ u30 val; u8 kind }` (value first). Trait metadata flag is bit `0x40` of the trait *kind byte*.
- Risk rules are **heuristics**, not a verdict — always review unified diffs for gameplay-relevant methods.
- Reports are designed for offline review (no network calls).

## Tests

```bash
python3 -m unittest tests.test_swf_abc_diff -v
```

## Layout

```
swf_abc_diff/
  swf.py       # container + DoABC extraction
  abc.py       # AVM2 ABC parser
  opcodes.py   # opcode table
  disasm.py    # bytecode disassembler
  diff.py      # structural + bytecode diff
  risk.py      # heuristic risk indicators
  report.py    # text / HTML / JSON writers
  __main__.py  # CLI
tests/
  test_swf_abc_diff.py
```
