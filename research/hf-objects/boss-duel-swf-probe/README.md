# Boss Duel v0.14 — which HF SWF did the author use?

**Date:** 2026-12-07 · **Re-run:** 2026-12-12 · **Tool:** `swf-abc-diff` 1.2.0 (117/117 tests OK)
**Question:** is Boss Duel v0.14 closer to the *downloadable-version* HF SWF or the
*browser-version* HF SWF? The answer identifies which SWF the mod author used as base.

## Verdict

**Boss Duel was built from the browser-version v0.7 SWF** (the unencrypted/MochiCrypt
browser build — the same SWF family that ships inside HF Portable).

| Diff (baseline → candidate = Boss Duel) | changed | unchanged | ambiguous | added/removed | analysis |
|---|---:|---:|---:|---|---|
| **browser `Hero Fighter v0.7.swf` (MochiCrypt, tool-decrypted)** | **302** | **15,677** | **0** | 0 / 0 | **complete** |
| **browser `HFv0.7_unencrypted.swf` (uploaded unencrypted)** | **302** | **15,677** | **0** | 0 / 0 | **complete** |
| downloadable `HF_v0.7.swf` | 5,358 | 9,587 | 2,068 | 0 / 0 | partial |
| downloadable `HF_v0.7+.swf` | 7,827 | 7,022 | 2,260 | 0 / 0 | partial |
| *(reference)* exe-embedded vanilla v0.7+ (prior batch baseline `42aec5e6…`) | 7,826 | 7,023 | 2,260 | 0 / 0 | partial |

- vs browser: **1.9 % of methods changed**, zero ambiguity, matcher resolves every
  method — the signature of a small mod on top of that exact build.
- vs either downloadable build: 34–52× more changed methods and 2,000+ ambiguous
  correspondences — the matcher cannot align the method tables (different build).
- The browser-encrypted and unencrypted diffs are identical because the tool's
  MochiCrypt decryption of `Hero Fighter v0.7.swf` yields **byte-identical** output
  to `HFv0.7_unencrypted.swf` (both `sha256 25f5a1d9…`).

## Why the downloadable builds are farther away

The two *channels* of the same v0.7 release already differ massively from each other:

| Cross-diff | changed | ambiguous |
|---|---:|---:|
| downloadable `HF_v0.7.swf` → browser `HFv0.7_unencrypted.swf` | 5,324 | 2,068 |

Boss-vs-downloadable-v0.7 (5,358) ≈ that channel gap (5,324) — i.e. Boss tracks the
browser channel, and the residual delta is the mod itself. Secondary signals:

- Strings vs browser: **+231 / −0** (Boss only *adds* strings; against downloadable
  v0.7+ it would have to *remove* 38 baseline strings).
- Tag-content changes: 91 vs browser, 105 vs downloadable v0.7.
- Only **35 classes** change vs browser — all UI/console/menu surface
  (`Page::*`, `Web_misc::*`, `Console`, `Data::Global`, `Game::ObjH`,
  `_Console_Styles`, `ErrorField`) — a focused mod, not a rebuild.
- Substantial-bytecode changes vs browser: **5 methods**
  (`Console.receiveData`, `Data::Global.<cinit>`, `Page::ConfirmBoxWithSummary.RenewSummaryGadget`,
  `Page::GameSettingMenu.<init>`, `Web_misc::SelectCharPanel.<cinit>`) vs **5,232**
  against downloadable v0.7+.

Consistent with community practice: MangaD's [tid=97 archive note](https://hf-empire.com/forum/showthread.php?tid=97)
says the *encrypted* browser SWFs cannot be edited by HF Workshop, which is why
**unencrypted browser SWFs** were published — exactly the file a modder would start
from. HF Portable is likewise "the browser version wrapped in a projector" (same
thread), so a portable-based workflow also starts from the browser SWF.

## Inputs (see `sources.csv`)

| Role | File | SHA-256 (short) |
|---|---|---|
| Boss Duel v0.14.exe (tid=455, BEBD'S MOD folder) | 75,916,497 B | `198e66d5…3aa8` |
| → extracted Boss Duel SWF | 70,130,950 B | `01ae2d8f…7989` |
| downloadable HF_v0.7.swf (tid=97) | 38,622,501 B | `6fcbcb1f…4a70` |
| downloadable HF_v0.7+.swf (tid=97) | 30,626,205 B | `c3e511d3…777b` |
| browser Hero Fighter v0.7.swf (tid=97, MochiCrypt) | 28,482,992 B | `19b99855…0920` |
| browser HFv0.7_unencrypted.swf (tid=97) | 31,158,958 B | `25f5a1d9…a4f9` |
| cross-check: HFv0.7+.zip → exe → SWF (batch vanilla) | 30,626,200 B | `42aec5e6…52a8` |

All sources are official HF-archive MediaFire links from
[https://hf-empire.com/forum/showthread.php?tid=97](https://hf-empire.com/forum/showthread.php?tid=97)
(Boss Duel from [tid=455](https://hf-empire.com/forum/showthread.php?tid=455) →
BEBD'S MOD folder). Original downloads were preserved under `/tmp/opencode/hf-work/downloads/`
on the runner; hashes above are the durable record.

Extra check: the exe-embedded vanilla SWF (`42aec5e6…`) and the downloadable
`HF_v0.7+.swf` (`c3e511d3…`) are **two slightly different v0.7+ builds** — first byte
divergence at offset 4 (FileLength) then from ~28.52 MB onward (~6 % of the file;
`frame2` ABC tail), yet near-identical diff metrics vs Boss (7,826 vs 7,827). The
prior batch baseline is therefore a fair proxy for the downloadable v0.7+ channel.

## Reproduce

```bash
cd research/hf-objects/tools/swf-abc-diff
# inputs per sources.csv; Boss SWF via:
python3 -m swf_abc_diff extract-swf Boss_Duel_v0.14.exe -o Boss_Duel_v0.14.swf

python3 -m swf_abc_diff diff HF_v0.7.swf              Boss_Duel_v0.14.swf -o out1 --formats text,html,json
python3 -m swf_abc_diff diff HF_v0.7+.swf             Boss_Duel_v0.14.swf -o out2 --formats text,html,json
python3 -m swf_abc_diff diff HeroFighter_v0.7.swf     Boss_Duel_v0.14.swf -o out3 --formats text,html,json  # MochiCrypt auto-decrypted
python3 -m swf_abc_diff diff HFv0.7_unencrypted.swf   Boss_Duel_v0.14.swf -o out4 --formats text,html,json
python3 -m swf_abc_diff diff HF_v0.7.swf              HFv0.7_unencrypted.swf -o out5 --formats text,html,json  # channel gap
```

Reports: `reports/<name>/{diff.txt,diff.html,diff.json.gz}`.
Exit code 3 = changes detected; 0 = no suspicious-change category (browser diffs are
`complete/suspicious_changes_detected` because the mod adds hf-empire.top URLs — the
usual promo links, not a safety verdict; `is_verified_safe=false` always).

## Limitations

- Static bytecode/tag comparison only; no runtime behaviour was observed.
- "Closer" = method/string/tag correspondence counts under this tool's matcher, not
  provenance forensics (no author metadata was inspected).
- Only the four named candidates were tested; other archived versions (v0.65 etc.)
  exist in the downloadable folder but are older than Boss Duel's 2024 release and
  were not needed once the browser channel showed a complete 0-ambiguous match.
- Heuristic risk findings (URL strings, string flood) are indicators, not malware
  verdicts; the tool never certifies safety.
