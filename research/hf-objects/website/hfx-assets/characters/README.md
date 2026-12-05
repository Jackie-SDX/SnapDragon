# HFX character sprites

Extracted from the official HFX package (`HeroFighterX_FullVer-armv8.apk` →
`HeroFighterX_FullVer.swf`), bitmap export tag `Data.G_Assets__ava_*`
(via HF Workshop Phase-1 image export; SHA-256 of source SWF recorded in
`phase-1/hfx-inventory.md`).

## Files

- **46 PNGs · 22 character names · 450×300 RGBA** each.
- Naming: `<name>_v<N>.png` — `N` is the SWF export variant suffix
  (`__0`, `__3`, `__4` in the symbol name; no suffix = variant 0).
- Variant meaning is not documented in code; empirically they are alternate
  full-body renders of the same hero (different outfit/pose). `livermore`
  uniquely ships three variants (`v0`, `v3`, `v4`).
- `eason0` is the site/game's separate Eason profile (kept distinct, matching
  the `hfe-char-eason0` section on hf-empire.com).

## Not included here

- Troops (`ava_z_*`) and mounts (`ava_horse*`) — troops are downloaded from
  the HF Troops page into `../troops/` (same 14 troop types in both builds);
  mounts live in the Phase-1 payload only.
- In-game limb/animation sprites (SPT/LMI frame data) — not static images.

Source register: `research/hf-objects/phase-1/source-register.md`.
