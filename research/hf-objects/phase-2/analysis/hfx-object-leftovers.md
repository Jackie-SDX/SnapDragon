# Phase 2 — HFX object leftovers (secondary source)

**Status: secondary.** HFX is used only to describe what the PC v0.7+ payload
does *not* contain. Nothing in this file may be used to fill a gap in the PC
evidence chain — see
[`../reports/phase-2-report.md`](../reports/phase-2-report.md) §"Source policy".

Inputs (all under `phase-1/extracted/hfx/`, hashes in
[`asset-index.csv`](asset-index.csv)):

| Input | Path | Size | SHA-256 |
| --- | --- | ---: | --- |
| HFX SWF | `hfx/swf/HeroFighterX_extracted.swf` | 33,087,362 B | `cc046fac82a8c20b8a12534f7bf50072cdae178666ab3d38b0ba311d77d45431` |
| HFX data archives | `hfx/data/` | 80 zips | per-file in `asset-index.csv` |

## 1. Archive-level diff

| Metric | PC v0.7+ | HFX | Δ |
| --- | ---: | ---: | ---: |
| Data archives (`*zip`) | 78 | 80 | +2 |
| `*Spt.zip` (sprite archives) | 43 | 44 | +1 |
| `Global_attack` records (`142`/`788 - …globalDat.zip`) | **151** | **169** | +18 |
| `item` ActionGroups (`185`/`850 - …itemSpt.zip`) | **78** | **90** | +12 |
| `item` Actions | 148 | 167 | +19 |
| `item` Frames | 805 | 980 | +175 |

**The two archives present only in HFX** (byte-name diff, `comm`):

```
Data.Global_azraelLmi.zip     (797 - …)
Data.Global_azraelSpt.zip     (876 - …)
```

There is **no PC-only archive**. PC and HFX share every other archive name;
only the numeric index prefix differs (PC `185 - …`, HFX `850 - …` for
`itemSpt`), so archives must be matched **by name**, never by index.

## 2. HFX-only item ActionGroups (12)

```
azrael_back   azrael_col   azrael_explode   azrael_explode_small
azrael_ground azraelball   azraellaser      azraellasert
fence         gate         sawsground       yellowD
```

All 78 PC ActionGroups exist verbatim in HFX (**PC-only groups: none**).

**[INFER]** These are the Azrael boss kit (`azrael*`), two stage hazards
(`fence`, `gate`), a Saws ground object (`sawsground`) and a yellow object
(`yellowD`). They are *additional content*, not modified PC content.

## 3. HFX-only attack records (18 of 169)

```
azrael_explode     azrael_explode_small   azraelball
eason0Down         ite_azraelLaser        ite_heal(azrael)
leo_run_attacks1   leo_run_attacks2
sawHardDown        sawsHard               sawsNormal
sawsRide           sawsSpin               sawsSpinBack
yagaHard           yagaNormal             yagaRid
yagaSuper
```

PC-only attack records: **none**. Every one of the 151 PC records exists in
HFX with the same `name`, so name is a stable join key across versions.

**[INFER]** The `yaga*`, `saws*` and `leo_run_attacks*` entries are hero
move-sets that shipped later; `ite_azraelLaser` / `ite_heal(azrael)` are
Azrael object attacks. None of them appear in the PC `Attack` table, so no PC
object can deal their damage.

## 4. Encoding differences that matter for tooling

| Aspect | PC v0.7+ (HFW) | HFX |
| --- | --- | --- |
| Record shape | wrapped: `{"Data.Spt": {...}}` / `{"Data.Attack": {...}}` | bare record tagged `__AMF3_OBJECT_CLASSNAME__` (Spt etc.) or `__AMF0_OBJECT_CLASSNAME__` (`Attack_0.json` confirmed) |
| Sparse arrays | `{"HFW_ArrayLenXXX": n, "0": …, "5": …}` (omitted index = null) | native JSON arrays |
| Class tag on instance | `HFW_classNameXXX` | `__class__` / `__AMF*_OBJECT_CLASSNAME__` |

`scripts/hfdata.py` normalises all of these to a single `__class__` key and
accepts both `load_spt_zip` shapes; `scripts/tests/test_hfdata.py` covers both.

> **Practical warning:** re-running any Phase 2 script against an HFX archive
> requires the HFX data directory, not the PC one. `hfdata.hfx_data_dir()`
> exists for this; `load_attacks(dir)` scans `*globalDat.zip` inside the given
> directory, so the directory argument is what selects the version.

## 5. What HFX does *not* establish

* It does not prove any PC behaviour. Every mechanic claim in
  [`pc-object-mechanics.md`](pc-object-mechanics.md) cites `Game/*.as` lines
  from the PC SWF or PC `*.zip` fields only.
* It does not explain why the historical community documentation numbers
  disagree with PC data — see
  [`historical-crosscheck.md`](historical-crosscheck.md).
* The Azrael object kit has **no PC counterpart**: there is no `azrael*`
  ActionGroup, no `azrael*` attack record, and no `azrael*` sprite archive in
  v0.7+. If a gameplay question concerns Azrael objects, the answer for PC is
  "absent", not "unknown".

## 6. Reproducing this diff

```bash
python3 research/hf-objects/phase-2/scripts/build_analysis.py --only assets
# then compare basenames:
comm -13 <(ls phase-1/extracted/hf-pc/data | sed 's/^[0-9]* - //' | sort) \
         <(ls phase-1/extracted/hfx/data   | sed 's/^[0-9]* - //' | sort)
```

Group/attack set diffs are one-liners over `hfdata.load_spt_zip()` /
`hfdata.load_attacks()` (see `scripts/tests/test_build_analysis.py` for the
assertion forms already in the suite).
