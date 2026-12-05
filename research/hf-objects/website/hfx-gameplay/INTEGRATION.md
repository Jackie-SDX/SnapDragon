# HFX Gameplay — menu handoff & integration

**Date:** 2026-12-05 · **Branch:** `oc/session-198` · **Issue:** Jackie-SDX/SnapDragon#198  
**Status:** portable draft only — nothing published or deployed. Site source is **not** in this repository (Joomla on hf-empire.com).

## Target slug

| item | value |
|---|---|
| **Intended URL** | `/hfx-empire/gameplay` |
| **Menu parent** | Mobile (same level as Introduction, Download, Characters) |
| **Template / wrapper** | Same `com-content-article` + `<div class="hfe-article">` pattern as every other HFE guide |
| **Icons** | Font Awesome `fas fa-*` (already loaded site-wide) |

## What to paste

`hfx-gameplay.html` splits into three parts (same convention as PC `objects.html`):

1. **Body markup** — everything between `<div class="hfe-article">` and its closing `</div>`. Paste into the Joomla article editor.
2. **Shared CSS** — the large `<style>` block from `HFE ARTICLE DESIGN SYSTEM - START` through the comparison/config tables. On the live site this already exists in `user.css` — **do not paste it again** for production; only use it when previewing outside the site.
3. **Article-local extensions** — the block after `HFX GAMEPLAY — ARTICLE-LOCAL EXTENSIONS`. Adds only the standalone preview shell, the green **Shared with PC / Mobile** tags, and the touch-action chips. Keep it in the article `<style>` or append to `user.css`. Strip `body.hfe-guide-preview` rules before going live.

## Assets

**No new binary assets.** The draft uses only paths that already exist on hf-empire.com (`/images/…`) or Font Awesome icons. Nothing to upload for this page.

## Mobile menu handoff (preserve existing URLs)

### Current Mobile menu (live)

```
Mobile
├── Introduction     /hfx-empire/introduction
├── Download         /hfx-empire/download
├── Characters       /hfx-empire/characters
└── About the author /hf-empire/about-the-author
```

### Recommended after integration

```
Mobile
├── Introduction     /hfx-empire/introduction   (unchanged)
├── Download         /hfx-empire/download       (unchanged)
├── Gameplay         /hfx-empire/gameplay       ← NEW menu item
├── Characters       /hfx-empire/characters     (unchanged)
└── About the author /hf-empire/about-the-author (unchanged)
```

- Insert **Gameplay** between Download and Characters (or immediately after Introduction — either works; match whatever ordering the site prefers for PC: Introduction → Downloads → Gameplay → Characters).
- **Do not rename or move** Introduction, Download or Characters. Existing inbound links stay valid.

### Children under Mobile → Gameplay

**Recommended for this drop: none** (single overview page).

| Candidate child | Recommendation | Why |
|---|---|---|
| **Characters** | **Do not add** under Gameplay | Already a top-level Mobile page (`/hfx-empire/characters`). Link from Gameplay instead (already in the draft). |
| **Troops** | **Do not invent** an HFX Troops page | Same 14 troop sprite types exist in HFX and PC. The draft **links** to the full PC guide `/hf-empire/gameplay/troops`. A second mobile copy would only drift. |
| **Mounts** | **Do not invent** an HFX Mounts page | Same three mounts (Horse, Monster, Triceratops) in both packages. Draft links to `/hf-empire/gameplay/mounts`. |
| **Objects** | **Not yet** | PC Objects guide is still a branch draft (`research/hf-objects/website/objects.html`), not live. Keep the short “Battlefield objects” section on the Gameplay overview; add a link (and optionally an Objects child) only after the PC guide is published and if a mobile-specific deep dive is still wanted. |

### Link cards already inside the draft

| Label | Target | Role |
|---|---|---|
| HFX Characters | `/hfx-empire/characters` | Primary mobile roster guide |
| Troops *(Shared with PC)* | `/hf-empire/gameplay/troops` | Full troop roster / roles / commands |
| Mounts *(Shared with PC)* | `/hf-empire/gameplay/mounts` | Riding basics and mount comparison |
| PC Gameplay *(Keyboard reference)* | `/hf-empire/gameplay` | Desktop controls & mechanics |
| HFX Introduction | `/hfx-empire/introduction` | Modes detail, screenshots, platforms |
| HFX Download | `/hfx-empire/download` | Install / editions |

### Cross-links to wire on existing pages (optional, minimal)

1. **Mobile → Introduction:** in “Discover the original Hero Fighter” or footer-adjacent area, optionally add a Gameplay link once the menu item exists.
2. **Mobile → Characters → Related guides:** currently points at HFX Introduction + PC Characters. Optionally add `Gameplay (/hfx-empire/gameplay)` as a third related card.
3. **Do not** edit the live PC Gameplay / Troops / Mounts pages for this task.

## Parity summary (for the site editor)

| Topic | HF PC | HFX Mobile | Action in this draft |
|---|---|---|---|
| Characters | `/hf-empire/gameplay/characters` (absolute MP, keyboard inputs) | `/hfx-empire/characters` (% MP, mobile costs) | **Already separate** — link, don’t merge |
| Troops | Full 14-troop guide + Command menu | Same 14 troop types in game data; Battle Mode uses soldiers/mercenaries | **Link PC Troops** — shared roster, no new page |
| Mounts | Horse / Monster / Triceratops guide | Same three mounts; many moves “while riding” | **Link PC Mounts** — shared mounts, no new page |
| Modes | Brief on PC Gameplay | 7 modes + 300+ stages on HFX Introduction | **Short cards** on Gameplay + link to full Introduction |
| Objects | Dedicated Objects guide (PC branch draft) | Battle Mode map features; shared item families in data | **Brief section only**; deep guide stays PC-first |
| Multiplayer | HF Gateways / Room List | Not mirrored in this draft | **Out of scope** — do not invent Mobile Multiplayer |
| Controls | Keyboard A/J/G/C | On-screen touch | **Touch overview** only; no keyboard tables |

## Pre-live checklist

- [ ] Article renders with shared `.hfe-article` styles (no unstyled flash).
- [ ] Anchor jumps (`#hfx-controls`, `#hfx-core`, `#hfx-modes`, `#hfx-objects`, `#hfx-shared`, `#hfx-related`) land below sticky header.
- [ ] Mobile menu shows **Gameplay** without breaking Introduction / Download / Characters URLs.
- [ ] Troops and Mounts cards open the **existing PC pages** (not 404s).
- [ ] No `body.hfe-guide-preview` shell shipped in the article.
- [ ] No SWF/HFW/ActionScript/hashes visible in the public copy.

## Not done (by design)

- No Joomla publish, menu change, or live-site edit from this repository.
- No HFX APK install, no new HFW run, no videos/screenshots.
- PC `objects.html` and its assets left unchanged.
- No separate HFX Troops / Mounts / Objects pages created.
