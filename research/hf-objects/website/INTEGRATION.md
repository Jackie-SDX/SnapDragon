# Integrating `objects.html` into hf-empire.com (Joomla)

The site is **Joomla! (Cassiopeia)** and its editable source is **not** in
this repository. Nothing here has been published or deployed. This note is
the hand-off for whoever performs the integration.

## Target

| item | value |
|---|---|
| Slug | `/hf-empire/gameplay/objects` |
| Menu parent | Gameplay (same level as Characters `itemid-119`, Mounts `itemid-120`, Troops `itemid-121`) |
| Template / article wrapper | `com-content-article` body, content wrapped in `<div class="hfe-article">` (same as every other guide) |
| Icons | Font Awesome (`fas fa-*`) — already loaded site-wide |

## What to paste

`objects.html` is written to be split into three parts:

1. **Body markup** — everything between `<div class="hfe-article">` and its
   closing `</div>` (the `<body>`/preview classes are only for opening the
   file standalone). Paste this into the Joomla article editor.
2. **Shared CSS** — the large `<style>` block beginning with
   `HFE ARTICLE DESIGN SYSTEM - START` is an **exact extract of the live
   site's `user.css`** (`.hfe-article` core, extensions, gallery,
   comparison/config tables). On the live site this already exists — **do
   not paste it again**; only paste it if you are previewing outside the
   site.
3. **Article-local extensions** — the smaller block after
   `OBJECTS GUIDE — ARTICLE-LOCAL EXTENSIONS`. This part is **not** in
   `user.css` yet. It adds: evidence badges (`.hfe-ev*`), video
   placeholders (`.hfe-video-slot`), gallery contain-fit, the mechanic
   card, and the small-screen config-table padding. Either append it to
   `user.css` or keep it in a `<style>` tag inside the article. The
   `body.hfe-guide-preview` rules can be dropped entirely.

## Assets

The 22 PNGs in `assets/` must be reachable at runtime. Upload them to a
media path (for example `/images/objects/`) and rewrite the `src` /
`href` attributes, or keep them beside the article if your content
structure allows relative paths. Provenance for every file (limb index,
source archive, dimensions, SHA-256) is in `asset-map.csv`.

## Wiring the new page in

1. Create the menu item (parent: Gameplay) pointing at the new article.
2. On the **Gameplay** page, add the new page to the
   **Explore advanced gameplay** `hfe-grid` (same `hfe-link-card`
   pattern as Characters / Mounts / Troops / Multiplayer) and link the
   existing **Interactive objects** card's copy to
   `/hf-empire/gameplay/objects`.
3. The new page already links back to Gameplay, Characters, Mounts and
   Troops from its Sources section.

## Video slots

Four `<div class="hfe-video-slot" data-video-slot="...">` placeholders
are marked in the markup (`pickup`, `throw`, `guard-break`, `whirlwind`).
When the user-supplied clips exist, replace each slot's contents with the
site's standard `.hfe-video` iframe embed (the shared CSS for that is
already in `user.css`).

## Checks before going live

- [ ] Article renders with the shared `.hfe-article` styles (hero, cards,
      tables, gallery all styled — no unstyled flash).
- [ ] All 22 gallery images load from their uploaded path.
- [ ] Anchor jumps (`#hf-overview`, `#hf-pickup`, …) land below the
      sticky header (`scroll-margin-top` is already in the shared CSS).
- [ ] Mobile: gallery drops to 2 columns, tables scroll horizontally.
- [ ] No preview-only markup (`body.hfe-guide-preview`) shipped in the
      article.

## Not done (by design)

- No publish / deploy / menu change was performed from this repository.
- No gameplay video was recorded; slots stay empty until footage arrives.
- `all-groups-map.csv` was produced by a strict "clean frame" pass that
  resolved only 32 of 78 groups; the showcase exports in `assets/` are
  complete and verified, but do not cite that CSV as full coverage.
