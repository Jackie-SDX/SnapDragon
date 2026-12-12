# Report — HFX Android Mod APK Audit

**Date:** 2026-12-07 · **Re-run:** 2026-12-12
**Baseline:** `HFX-FullVer-armv8.apk` sha256 `2c77513f…adf290a`
(game SWF `assets/HeroFighterX_FullVer.swf`, FWS, `e02c8ae7…f6c7ab97`)
**Tool:** `swf-abc-diff` (117/117 unit tests OK)

All 11 mod APKs were extracted, deduplicated, and diffed at the ActionScript
bytecode level. Every diff verdict is **`suspicious_changes_detected`** — no
mod is byte-identical to the baseline, and none is claimed safe. This report
summarizes what changed and what deserves human attention.

## 1. Per-mod results

Counts: `+` methods added, `−` removed, `~` changed, `=` unchanged,
`?` ambiguous (orphan) methods. `complete` = no ambiguity gaps in pairing.

| Mod APK | game SWF (entry, bytes) | status | +/−/~/=/? | classes +/−/~ | risks | complete |
|---|---|---|---|---|---|---|
| Endless-Battle | `assets/久炼.swf` 141,432,021 | partial/suspicious | 2222/1130/2418/1996/323 | 340/35/771 | 90 | no |
| ChaoticWorld-armv7 | `…ChaoticWorld.swf` 69,657,812 | partial/suspicious | 2660/1260/2287/1852/368 | 555/101/705 | 113 | no |
| ChaoticWorld-armv8 | *(identical SWF to armv7)* | partial/suspicious | 2660/1260/2287/1852/368 | 555/101/705 | 109 | no |
| CrazyAI-armv7 | `…CrazyAI.swf` 55,956,747 | **complete**/suspicious | 154/0/73/5497/0 | 98/0/11 | 17 | yes |
| CrazyAI-armv8 | *(identical SWF to armv7)* | **complete**/suspicious | 154/0/73/5497/0 | 98/0/11 | 13 | yes |
| Epic_Mode build15 | `…FullVer.swf` 49,867,055 | **complete**/suspicious | 220/0/6/5564/0 | 37/0/5 | 31 | yes |
| Hfx-Dead-Eason-Super-power | `assets/1.swf` 55,659,916 | **complete**/suspicious | 125/98/439/5033/0 | 15/0/11 | 25 | yes |
| Hfx-boss-balrog | `assets/1.swf` 69,182,395 | partial/suspicious | 1211/948/2595/2003/150 | 156/33/772 | 89 | no |
| hfx-3.0 | `assets/1.swf` 73,695,460 | partial/suspicious | 1183/954/2589/2000/139 | 142/36/769 | 90 | no |
| hfx-Gokuicon | `assets/secure_HF.swf` 109,805,997 | partial/suspicious | 2123/1327/2216/1847/523 | 462/189/616 | 151 | no |
| hfxmod64 | `…FullVer.swf` 69,769,363 | **complete**/suspicious | 452/0/43/5527/0 | 112/0/7 | 59 | yes |

- **5 complete, 6 partial.** Partial = baseline/candidate blocks with orphan
  methods (`?`), i.e. pairing ambiguity — counts for those rows are lower
  bounds, not exact.
- **Dedup:** 11 APKs → **9 unique game SWFs** (`swf_dedup_group` in
  `inventory.csv`): armv7/armv8 pairs of ChaoticWorld (`c512e519…`) and CrazyAI
  (`ddd6d9e3…`) carry byte-identical game SWFs; only ABI packaging differs.
- Full method-level diffs: `reports/<mod>/diff.txt`; compact machine-readable:
  `reports/<mod>/summary.json`.

## 2. Notable findings (ranked)

### 2.1 One mod adds an external network endpoint — hfx-Gokuicon

`hfx-Gokuicon` adds the constant-pool string

```
http://1403522656-0dednc0rga.ap-shanghai.tencentscf.com/
```

Tencent Cloud SCF (serverless) endpoint, Shanghai region. It is **absent from
the baseline** and is the **only non-Adobe literal URL added by any of the 11
mods** (all other added URL-like strings across the set are standard Adobe/Flex
namespace strings such as `http://adobe.com/AS3/2006/builtin`).

**Precise location:**

| Property | Value |
|----------|-------|
| Container | `hfx-Gokuicon.apk` (sha256 `45d21a78a458…`) |
| Game SWF | `assets/secure_HF.swf` — **added** file (baseline ships `assets/HeroFighterX_FullVer.swf`); zip-member sha256 `c85f6852aa321750…` |
| DoABC | **block 1** of that SWF (block 0 has no copy of the URL) |
| Constant pool | string index **3007** of 11,346 |
| Bytecode refs | **0** — no `pushstring`, multiname, namespace, or method-name reference in any scanned method body (**pool-only**) |
| Other SWF members | URL not present in any ANE/library SWF or other APK member |

So the mod *embeds* the endpoint as a dead-looking pool literal; runtime use
was not dynamically traced — see `LIMITATIONS.md`. APK-level container diff vs
baseline: members **+368 / −313 / ~7**, **9 manifest deltas** (signer switches
from Martial Studio `SelfSign` to the stock Android debug cert; package kept,
versions 1.091→3.2, target SDK 36→30).

### 2.2 `navigateToURL` "critical added references" — context matters

5 mods (Endless-Battle, ChaoticWorld ×2, boss-balrog, hfx-3.0, hfx-Gokuicon)
flag `critical` findings of the form *"added code references navigateToURL"*.
The baseline game **itself already references `navigateToURL`, `URLLoader`,
and `SharedObject`** (verified against baseline ABC string tables) — the game
opens URLs and loads HTTP data as shipped. These findings therefore mean
**additional call sites relative to baseline** (e.g. `OptionsRun`,
`AskCodeRun`, obfuscated `tmrNB…` methods), not introduction of the API.
Actual target URLs are runtime values, not in the constant pool.

### 2.3 Obfuscation artifacts misread as C2 keywords — likely false positives

`hfx-3.0` and `Hfx-boss-balrog` each carry `critical` findings *"Added
C2/exfiltration keyword: `_-C2`"*. The matches are substrings of obfuscated
identifiers (`_-C2`, `_-6g:ObjH/_-C2`) produced by the mod's obfuscator —
class/method names, not network infrastructure. Low confidence as a real C2
indicator; flagged here so a reader doesn't over-weight them.

### 2.4 Persistence / registry strings — hfxmod64

`hfxmod64` adds `CustomHeroRegistry`, `Mods:CustomHeroRegistry/register`,
`CustomHeroRegistry.as$-1` — a custom-hero persistence layer consistent with
its purpose (BD-skin/compatibility rebuild), but it is a new write path worth
knowing about. No URL or credential strings added.

### 2.5 Password-adjacent strings — ChaoticWorld

Both ChaoticWorld APKs add `show_password` and `displayAsPassword` strings
(UI field flags). No credential values, no URL additions beyond Adobe
namespaces.

### 2.6 CrazyAI restructures packaging, not behavior

CrazyAI goes from 1 → 50 DoABC blocks with 12 `DefineBinaryData` tags added
and 98 classes added — consistent with re-packaging assets/sounds as embedded
binary data. Only 154 methods added / 0 removed. Its 17 risks (armv7) / 13
(armv8) are dominated by that re-packaging (package renamed to
`…herofighterx1crazyai`, 49 DoABC tags re-added, 61 methods with substantial
bytecode changes — mostly static initializers/asset setup). Still the
lowest-risk profile of the set (not "verified safe").

### 2.7 Signing and packaging metadata

Four signer groups across the 11 APKs:

| Signer SHA-256 (first 16) | Subject | APKs |
|---|---|---|
| `a40da80a59d170ca…` | stock Android **debug** cert (`CN=Android, O=Android`) | Endless-Battle, Dead-Eason, boss-balrog, hfx-3.0, hfx-Gokuicon (5) |
| `29f02b52ec161939…` | **same Martial Studio SelfSign as the baseline APK** | ChaoticWorld ×2, CrazyAI ×2 (4) |
| `3aae76b0bfa79964…` | `CN = HFX Epic Mode personal build` | Epic_Mode build15 |
| `4b946eafd42d4664…` | `CN = Hero Fighter X Compatibility Test` | hfxmod64 |

- 5 mods re-signed with the **default Android debug keystore** — expected for
  hobby APK repacks, but means signature proves nothing about authorship.
- 4 APKs share the **baseline's own signer** (re-signed with the official
  self-sign cert available from the official repack).
- Package names: Epic_Mode and hfx-Gokuicon keep the official
  `air.com.martialstudio.herofighterx1`; others fork it; several of the
  "朽歌" mods use deliberately obfuscated package strings
  (e.g. `air.com.martialstudio.herofighjhuterxhopixiugecaaabic0xab`) with
  versionName crediting the author + QQ number.
- Permissions: baseline has 6 (`INTERNET`, `ACCESS_NETWORK_STATE`,
  `RECEIVE_BOOT_COMPLETED`, `VIBRATE`, `WAKE_LOCK`, `WRITE_EXTERNAL_STORAGE`);
  10 of the 11 mods declare those 6 **plus `com.android.vending.BILLING`** —
  consistent with retaining the `AndroidIAB` AIR extension the official repack
  dropped. The exception is `Endless-Battle.apk`, which declares only
  `android.permission.INTERNET`. No other permission differences across the
  set — see `reports/*/apk-info.txt`.

## 3. What changed overall

The 11 mods fall into two behavioral camps:

1. **Content/feature mods (CrazyAI ×2, Epic, Dead-Eason, hfxmod64):**
   complete diffs, small method deltas (125–452 added, mostly 0 removed),
   classes added for new features/registry, no external endpoints.
2. **Heavily reworked/obfuscated builds (Endless-Battle, ChaoticWorld ×2,
   boss-balrog, hfx-3.0, hfx-Gokuicon):** 1,183–2,660 methods added and
   948–1,327 removed, hundreds of ambiguous orphans, hundreds of classes
   changed — consistent with obfuscation + large content edits. Exact counts
   are lower bounds (see `LIMITATIONS.md`).

Only **hfx-Gokuicon** introduced a concrete new external endpoint.

## 4. Reproduction

See `PROOF.md` for verbatim commands and outputs; `inventory.csv` for the full
machine-readable table; `reports/<mod>/` for per-mod evidence.
