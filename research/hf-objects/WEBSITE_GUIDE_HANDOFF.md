# Website guide hand-off — Objects page

**Date:** 2026-12-03 · **Branch:** `oc/session-198` · **Issue:**
[Jackie-SDX/SnapDragon#198](https://github.com/Jackie-SDX/SnapDragon/issues/198)

## Goal

Turn HF Objects Phases 1–3 into a publication-ready HTML guide for
hf-empire.com at slug **`/hf-empire/gameplay/objects`**, using the site's
own `.hfe-article` design system, with sprite illustrations, evidence
tags, internal source references and marked video insertion points —
without new research, game runtime, videos, or any publish/deploy step.

## What was produced

| file | role |
|---|---|
| [`website/objects.html`](website/objects.html) | The guide. Self-contained: exact extract of the live `user.css` `.hfe-article` system + article-local extensions + full body markup. Validates with stdlib `html.parser` (0 tag errors; 22/22 images present; all internal anchors resolve). |
| [`website/assets/*.png`](website/assets/) | 22 showcase RGBA sprites extracted from the official PC v0.7+ item payload (rock, wood, iceLand, arrows, potions, flag, structures, balls, …). |
| [`website/asset-map.csv`](website/asset-map.csv) | Provenance per sprite: limb index, source filename, dimensions, SHA-256, action/frame — all `status=mapped`. |
| [`website/all-groups-map.csv`](website/all-groups-map.csv) | Group→limb map. **Caveat:** produced by a strict "clean non-explode frame" pass that resolved only 32/78 groups (an earlier looser pass resolved 77/78; wood was fixed manually via limb 336). Do not cite as full coverage. |
| [`website/INTEGRATION.md`](website/INTEGRATION.md) | Joomla integration steps: what to paste where, asset upload, menu wiring, video-slot replacement, pre-live checks. |

Guide sections: hero · how to read (CODE/DATA/INFER/OPEN badges) · object
types · sprite gallery · pickup · holding · throwing (incl. Phase 3
throw-frame table) · damage/durability/guard · whirlwind · character
differences · structures/flags/platforms · HFX comparison · evidence &
limitations · four marked video slots · sources with link-cards to the
existing Gameplay/Characters/Mounts/Troops pages.

## Evidence rules honoured

- Phase 3 corrections override Phase 2 throughout: throw frames exist in
  `_hea`/`_rid` groups (errata §4); wood is `_itemType_column`, not heavy
  (§8); object durability has **no** 0.1 guard branch — `dura -= a1.hp`
  raw (§2b); damage tiers key off HP percentage, reachable set
  {0.8, 0.8, 1.0} at default difficulty (§5); playable roster is **20**
  (§6); whirlwind empty-handed limit is the pose-entry test (§7).
- Three quantities kept distinct: fighter HP, object `dura`, holder `brk`.
- HFX is labelled secondary; HFX-only groups are never called
  "unused/unreferenced" — reachability is marked unresolved, and PC
  answers about Azrael content are "absent".
- Validation statuses quoted from `phase-3/validation-matrix.csv`
  (43 rows: 9 RUNTIME-PASS / 26 STATIC-ONLY / 7 NOT-RUNTIME-TESTABLE-HERE
  / 1 NOT-RUNTIME-TESTABLE). VT-10 whirlwind costs are STATIC-ONLY.
- Every claim carries a confidence badge; open questions are listed, not
  guessed.

## Unresolved limitations

1. No gameplay footage — four video slots are empty by design.
2. `all-groups-map.csv` under-reports resolvability (see caveat above).
3. Live-site integration not performed (site source not in this repo);
   see `website/INTEGRATION.md`.
4. OPEN research items remain (nearest-object selection in practice,
   live 10 % guard confirmation, walking-guard penalty feel, HFX-only
   reachability) and are listed in the guide's Evidence section.

## Next action

A maintainer with Joomla access follows `website/INTEGRATION.md`: paste
the body, add the article-local CSS (the shared `.hfe-article` system is
already in the live `user.css`), upload `assets/`, create the menu item
under Gameplay, wire the two cross-links, then drop user-supplied clips
into the four `data-video-slot` placeholders.
