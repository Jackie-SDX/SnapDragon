# `results/` — per-mod diff reports (full fid=37 run)

One directory per analyzed download from
`https://hf-empire.com/forum/forumdisplay.php?fid=37`, diffed against the pinned
vanilla baseline (`HFv0.7+.zip` → `HFv0.7+.exe` → vanilla SWF,
`sha256 42aec5e6…b1852a8`).

Directory names are `<tid>_<mod-slug>`; `000_vanilla_self_diff/` is the
required vanilla-vs-vanilla control (`complete/identical`, 15,979 methods
unchanged, 0 changed).

## Files per directory

| File | What it is |
|------|------------|
| `diff.txt` | plain-text report (human diff style: counts, risk section, URL findings) |
| `diff.html` | self-contained styled HTML report of the same analysis |
| `diff.json.gz` | full structured analysis, gzipped (`gzip -9`) |

Notes:

- `diff.json` is stored **gzipped**. Raw JSON is ~21 MB per mod (the bulk is
  per-block `methods_unchanged` lists) vs ~1.2 MB gzipped — 60+ copies of raw
  JSON would add ~1.3 GB to the repository for zero extra information
  (gzip is lossless; git also packs it anyway). Decompress to read:

  ```bash
  gzip -dc diff.json.gz > diff.json
  ```

- Reports are **deterministic for identical inputs** except the
  `generated_utc` timestamp fields.

## Reading the verdict

- `verdict.status`: `complete` (every method matched unambiguously) or
  `partial` (ambiguous correspondences remain → `analysis_complete=false`).
- `verdict.category`: `identical` | `suspicious_changes_detected` | …
- **`is_verified_safe` is always `false`** — the tool never certifies safety.
  "No suspicious changes detected" only means these heuristics found nothing.
- `ambiguous` methods are correspondences the matcher refuses to force-pair;
  they are excluded from `methods_changed` and reported honestly.

## Regenerate any report

```bash
python3 -m swf_abc_diff diff /path/to/vanilla.swf /path/to/mod.swf \
  -o OUT_DIR --formats text,html,json
gzip -9 OUT_DIR/diff.json
```

## Not here

Downloads themselves (mods, installers) are **not** committed — only the
diff reports. Downloads live on the execution runner under
`/tmp/opencode/mods/` and are re-fetchable from the forum thread links in
`../mod-batch-results.json` (per-row `tid` → thread).
