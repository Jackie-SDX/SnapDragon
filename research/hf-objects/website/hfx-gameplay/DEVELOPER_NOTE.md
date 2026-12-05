# Developer note — HFX Gameplay draft (source pointers only)

Internal. Not for the public article.  
**Branch:** `oc/session-198` · **Date:** 2026-12-05 · **Draft:** `hfx-gameplay.html`

## Why this page exists

Bring Mobile to a **practical entry point** for gameplay guidance without cloning every PC guide. Parity means: one clear Gameplay hub, honest shared-content links, HFX-specific tone for touch/% MP/modes.

## Live pages browsed (2026-12-05)

| URL | Used for |
|---|---|
| `https://hf-empire.com/hf-empire/gameplay` | PC Gameplay structure, resource bars, link-card pattern |
| `https://hf-empire.com/hf-empire/gameplay/troops` | 14-troop roster + Command menu (shared-content target) |
| `https://hf-empire.com/hf-empire/gameplay/mounts` | Horse / Monster / Triceratops (shared-content target) |
| `https://hf-empire.com/hf-empire/gameplay/characters` | PC roster contrast (absolute MP vs HFX % MP) |
| `https://hf-empire.com/hfx-empire/introduction` | Seven modes, Battle Mode wording (mines/camps/castles), platform notes |
| `https://hf-empire.com/hfx-empire/characters` | Mobile roster, % MP costs, “while riding” tags |
| `https://hf-empire.com/hfx-empire/download` | Editions; HF v0.7+ Android note (separate product) |
| Menu tree on every page | Mobile currently has **no** Gameplay child |

Saved Phase 1 copies (repo):  
`research/hf-objects/phase-1/documentation/hfe-gameplay.html`, `hfe-troops.html`, `hfe-mounts.html`, `hfe-characters.html`.

## Existing research reused (no new extraction)

| File | Fact used in draft |
|---|---|
| `phase-1/hfx-inventory.md` | APK → `HeroFighterX_FullVer.swf`; HFW master extracts 80 data zips |
| `phase-2/analysis/hfx-object-leftovers.md` | All **78** PC item ActionGroups present in HFX; +12 HFX-only |
| `phase-2/analysis/object-taxonomy.md` | HUMAN type includes all **14** `z_*` troop ids; HORSE = `horse`, `horse_monster`, `horse_triceratops` |
| `phase-2/analysis/asset-index.csv` | **Same 14 troop** `*Spt`/`*Lmi` names in PC **and** HFX; same three horse archives in both |
| `phase-2/analysis/character-object-matrix.csv` | Troop display names (Bandit, Daggerman, … Axeman) |
| `phase-1/reports/hfw-logs/log_hfx_master_data.txt` | HFW export list includes `z_archer01` … `z_wrestler` troop archives |
| Live HFX Introduction | Battle Mode: “up to 100 combatants, with mercenaries, gold mines, soldier camps and castles” |

## Parity decisions (explicit)

1. **Troops — link, don’t rebuild.**  
   Evidence: identical troop archive basenames on both builds (`z_archer01`, `z_axeman`, `z_bandit01`, `z_cavalry01`, `z_dagger01`, `z_iceman`, `z_infantry01`, `z_sickle01`, `z_skull`, `z_sorcerer01`, `z_swordsman01`, `z_villager01`, `z_woman01`, `z_wrestler`).  
   Public claim kept at “same 14 troop types exist in HFX data — use the PC Troops guide.”  
   **Not claimed:** mobile Command-menu UI is pixel-identical (PC `TroopGadget_*` PNGs appear only under `hf-pc` in `asset-index.csv`; HFX may use different chrome). Commands section remains PC-documented.

2. **Mounts — link, don’t rebuild.**  
   `horse` / `horseMonster` / `horseTriceratops` Spt archives present on both; HFX Characters repeatedly marks moves “Can be performed while riding.”

3. **Characters — already at parity as a separate Mobile page.**  
   HFX lists costs as **% MP**; PC lists absolute MP + keyboard inputs. Do not merge pages.

4. **Objects — short public section only.**  
   Archive-level sharing (78/78 PC groups) is **not** proof of mobile runtime emphasis. Draft avoids durability formulas, throw-frame tables, ActionScript names. Deep guide remains the PC `objects.html` workstream.

5. **No invented Mobile pages** for Mounts, Troops, Objects, or Multiplayer.

## Public-article exclusions (enforced in draft)

- No SWF / HFW / APK / SHA-256 / tag counts / ActionScript identifiers.  
- No raw damage formulas or Phase 3 errata tables.  
- No claim that HFX assets are “unused/unreferenced.”  
- No gameplay video/screenshot production (user supplies media later).

## Files in this folder

| file | role |
|---|---|
| `hfx-gameplay.html` | Portable fan-facing draft (preview shell + shared CSS extract + article-local CSS) |
| `INTEGRATION.md` | Joomla paste steps, **Mobile menu handoff**, parity table, pre-live checks |
| `DEVELOPER_NOTE.md` | This file — source pointers only |

## Open questions (not blocking the draft)

- Exact HFX on-screen button layout per device (draft defers to in-game HUD).  
- Whether HFX Battle Mode exposes a PC-style Command menu on touch (unresolved; not claimed).  
- When PC `objects.html` goes live, whether Mobile should gain an Objects child or keep a single link card.

## Next action for maintainer

Follow `INTEGRATION.md`: paste body → add article-local CSS → create Mobile **Gameplay** menu item at `/hfx-empire/gameplay` → leave Introduction/Download/Characters URLs untouched → optional Related-guides cross-link on Characters.
