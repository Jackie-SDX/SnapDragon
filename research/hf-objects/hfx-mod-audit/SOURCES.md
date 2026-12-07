# Sources — where each APK came from

Downloaded 2026-12-07 from HF-Empire forum threads and their direct file links.
Direct-link URLs are recorded verbatim in `inventory.csv` (`source_url` column).

## With captured originating page (5 APKs)

| APK | Originating thread | File host |
|-----|--------------------|-----------|
| `HeroFighterX_ChaoticWorld-armv7.apk` | https://hf-empire.com/forum/showthread.php?tid=454 | MediaFire `btz456auczmvlmi` |
| `HeroFighterX_ChaoticWorld-armv8.apk` | https://hf-empire.com/forum/showthread.php?tid=454 | MediaFire `95iwiyy7oda5ngh` |
| `HeroFighterX_CrazyAI-armv7.apk` | https://hf-empire.com/forum/showthread.php?tid=456 | MediaFire `rkton5qbmd1y75a` |
| `HeroFighterX_CrazyAI-armv8.apk` | https://hf-empire.com/forum/showthread.php?tid=456 | MediaFire `mmfaxru08wgico4` |
| `HeroFighterX_Epic_Mode-armv8_build15.apk` | https://hf-empire.com/forum/showthread.php?tid=498 | MediaFire `02m6sbf0q4bx2es` |

Thread titles (as captured): tid=454 ChaoticWorld, tid=456 CrazyAI,
tid=498 Epic Mode — all posted by **Almighty Jack E (Tien Lee)**, the same
author for all five files. Link captures: `/tmp/opencode/hfe_links.txt`,
`hfe_454/456/498.html` (runner-local, not committed).

## Dropbox direct links — originating page NOT captured (6 APKs)

These six were fetched as direct Dropbox `dl=1` URLs recorded during the
session. The forum thread/page they were linked from was **not** captured and
could not be recovered afterwards; provenance beyond "Dropbox direct link" is
unknown. Listed honestly as-is:

| APK | Dropbox link (as recorded) |
|-----|----------------------------|
| `Endless-Battle.apk` | `https://www.dropbox.com/scl/fi/6tofgm3a8v5s0rd8hgau2/Endless-Battle.apk?rlkey=z86zb2g0ef0hbim5v22a3g91y&st=rmsfh1i8&dl=1` |
| `Hfx-Dead-Eason-Super-power.apk` | `https://www.dropbox.com/scl/fi/gla9xhrb2qjq1r2n4gccw/Hfx-Dead-Eason-Super-power.apk?rlkey=r33zrb5jbmyty3b5yyczr7wj7&st=uqmxama6&dl=1` |
| `Hfx-boss-balrog.apk` | `https://www.dropbox.com/scl/fi/f4dczzwqw242papl9p2wa/Hfx-boss-balrog.apk?rlkey=83167c7q1yd7yrxuxnx5jepkt&st=ri9r5lr9&dl=1` |
| `hfx-3.0.apk` | `https://www.dropbox.com/scl/fi/y8sp4giph9sarxcbva2tm/hfx-3.0.apk?rlkey=8pf0bv3m4jvigzep9it69b3as&st=nic0h1aw&dl=1` |
| `hfx-Gokuicon.apk` | `https://www.dropbox.com/scl/fi/blzz04pat5gvb8mgtbvbl/hfx-Gokuicon.apk?rlkey=0rlwt69c7j2ikbxe34iv9c1n3&st=kehwyibr&dl=1` |
| `hfxmod64.apk` | `https://www.dropbox.com/scl/fi/nb1utncbqr3o78yypipft/hfxmod64.apk?rlkey=ayv35rpdf4mgflgmwcu3egdra&st=nfx0ssa9&dl=1` |

The download command file (`/tmp/opencode/dl2.sh`, runner-local) is the raw
record. No claim is made about which forum post, if any, hosted these links.

## Baselines

- `HFX-FullVer-armv8.apk` / `HFX-FullVer-armv7.apk` — official Martial Studio
  repackaged HFX (pinned hashes in `README.md`).
- `HFv0.7+.zip` — official PC v0.7+ release (pinned in `README.md`).
