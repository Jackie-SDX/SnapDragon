# Hero Fighter X (Android) Mod Collection — Structural Diff Report

**Scope.** Every downloadable Hero Fighter X Android package collected for this audit
(34 unique APKs by SHA-256, from 43 acquisition attempts), each structurally compared
against a single pinned baseline: **MangaD’s repacked `HeroFighterX_FullVer-armv8.apk`**
(package `air.com.martialstudio.herofighterx1`, version 1.091, signer certificate
`29f02b52…` = Martial Studio Limited).

**Why this baseline.** The full (not trial) official build, repackaged by a known
community archivist, is the closest complete reference available for “stock HFX with
everything unlocked.” Mods built on that APK pair almost every method; mods built on a
different build generation show high ambiguous counts and are called out as
*earlier/variant* in the table rather than forced into a false match.

## Collection summary

| Metric | Value |
|--------|------:|
| Unique APKs (SHA-256) | **34** |
| Acquisition attempts (incl. duplicates) | 43 |
| Full structural analysis (complete) | 18 |
| Partial alignment (variant base or large delta) | 14 |
| Not analyzable as HFX (packed / foreign / non-APK) | 2 |
| Distinct game SWF payloads (by SHA-256) | 27 |
| Signer: Martial Studio Limited (official cert) | ChaoticWorld armv7/armv8, CrazyAI armv7/armv8 (+ mirrors) |

**Risk labels** are heuristic review priorities from the diff engine, not a safety
certification. `Elevated` marks files with notable added network endpoints or
structurally odd containers; `Minimal` marks near-stock controls.

## Per-file results

¹ First 12 hex characters of the full APK SHA-256 (full digests in
`sources/hfx-sources.csv` and each report’s `sha256.txt`).
² `7dnV0.007b.apk` is **not an Android package** — see findings; its embedded SWF is
CWS v10.
Methods: `+` added / `−` removed / `~` changed / `?` ambiguous method pairs relative
to the MangaD Full baseline.

| # | File | Package / version | Credit / origin | Source | APK SHA-256¹ | Game SWF | Diff | Methods +/−/~/? | Base-file verdict | Risk |
|---:|------|-------------------|-----------------|--------|-------------|----------|------|-----------------|-------------------|------|
| 1 | `7dnV0.007b.apk` | — | 7DN v0.007b (mislabeled — see findings) | HFE tid=425 | `202a8a4cf910` | embedded CWS v10² | partial | +12460/−2269/~1080/?1964 | not an APK — Windows PE, SWF v10 | Elevated |
| 2 | `Endless-Battle.apk` | `air.com.martialstudio.laowaijiulian` 国际版久炼 | 久炼 (liulian) — international build | Dropbox | `c75f31922950` | `f4a190d4cc` CWSv28 | partial | +2222/−1130/~2418/?323 | earlier/variant HFX build — not Full-repack base | Moderate |
| 3 | `GOLDEN EVIL GAMERZ HFT1.3.apk` | `air.com.martialstudio.herofighterxhope` HFT1.3增强版 | GOLDEN EVIL GAMERZ — HFT1.3 增强版 | Mediafire | `3aba983d2959` | `d9425244cd` CWSv28 | complete | +287/−43/~176/?0 | HFX 1.091 Full lineage — same base | Moderate |
| 4 | `HFX-ChaoticWorld_V1.2.7.apk` | `air.com.martialstudio.herofighterxhope` 1.2.7 | Almighty Jack E (HFE) | Mediafire | `f8fc1a86d71a` | `30416a4748` CWSv28 | partial | +2478/−1634/~1914/?513 | earlier/variant HFX build — not Full-repack base | Moderate |
| 5 | `HFX-亂世之光 V1.3.1.APK` | `air.com.martialstudio.herofighterxhope` 1.3.1 | 乱世之光 v1.3.1 | Mediafire | `39cd6dc68f6b` | `ef4a56353d` CWSv28 | partial | +2660/−1260/~2287/?368 | earlier/variant HFX build — not Full-repack base | Moderate |
| 6 | `HFX_Boss_Challenge_Edition_v1.1.apk` | `air.com.martialstudio.herofighterxBR` 1.091 | Boss Challenge Edition v1.1 (HFE) | HFE tid=427 | `a54b32917341` | `34494acd88` CWSv28 | complete | +166/−63/~153/?0 | HFX 1.091 Full lineage — same base | Moderate |
| 7 | `_HFX_P_air_com_martialstudio_herofighterxai12_V_v作者：終極目標 (1).apk` | `air.com.martialstudio.herofighterxai12` 作者：終極目標 | 終極目標 — HFX AI 1.2 | Mediafire | `51d6748d76d1` | `90b55ed2b7` CWSv28 | complete | +413/−130/~475/?0 | HFX 1.091 Full lineage — same base | Moderate |
| 8 | `HFX_P_air_com_martialstudio_hrtkD20180803_V_v我想对月光许愿憶懜分享.apk` | `air.com.martialstudio.hrtkD20180803` 我想对月光许愿[憶懜分享] | 月光 / 憶懜分享 | Mediafire | `0a49f3b824c1` | `78bda3a8bb` CWSv28 | partial | +3557/−1077/~2490/?46 | earlier/variant HFX build — not Full-repack base | Moderate |
| 9 | `HF_P_air_com_martialstudio_herofighjhuterxhopixiugecaaaa_V_v作者朽歌q3951496729.apk` | `air.com.martialstudio.herofighjhuterxhopixiugecaaaa` 作者朽歌q3951496729 | 朽歌 q3951496729 | Mediafire | `50a176a07311` | `92f1da9023` CWSv28 | complete | +178/−76/~396/?0 | HFX 1.091 Full lineage — same base | Moderate |
| 10 | `HFx_3_0_P_air_com_martialstudio_herofighjhuterxhopixiugecaaabic0xab.apk` | `air.com.martialstudio.herofighjhuterxhopixiugecaaabic0xab` 作者朽歌q3951496729 | 朽歌 — HFX 3.0 | Mediafire | `06fc230a1897` | `5223873980` CWSv28 | partial | +1183/−954/~2589/?139 | earlier/variant HFX build — not Full-repack base | Moderate |
| 11 | `HeroFighterX_ChaoticWorld-armv7.apk` | `air.com.martialstudio.herofighterx1chaoticworld` 1.091 | Almighty Jack E (HFE) | HFE tid=454 | `1709def15c56` | `ef4a56353d` CWSv28 | partial | +2660/−1260/~2287/?368 | earlier/variant HFX build — not Full-repack base | Moderate |
| 12 | `HeroFighterX_ChaoticWorld-armv8.apk` | `air.com.martialstudio.herofighterx1chaoticworld` 1.091 | Almighty Jack E (HFE) | HFE tid=454 | `a4fa6bd92ae3` | `ef4a56353d` CWSv28 | partial | +2660/−1260/~2287/?368 | earlier/variant HFX build — not Full-repack base | Moderate |
| 13 | `HeroFighterX_CrazyAI-armv7.apk` | `air.com.martialstudio.herofighterx1crazyai` 1.091 | Almighty Jack E (HFE) | HFE tid=456 | `98235981ad4c` | `d95110671f` CWSv28 | complete | +154/−0/~73/?0 | HFX 1.091 Full lineage — same base | Moderate |
| 14 | `HeroFighterX_CrazyAI-armv8.apk` | `air.com.martialstudio.herofighterx1crazyai` 1.091 | Almighty Jack E (HFE) | HFE tid=456 | `f3e2f5df517d` | `d95110671f` CWSv28 | complete | +154/−0/~73/?0 | HFX 1.091 Full lineage — same base | Moderate |
| 15 | `HeroFighterX_Epic_Mode-armv8_build15.apk` | `air.com.martialstudio.herofighterx1` 1.091 | HF Epic Mode — Android build 15 (HFE) | HFE tid=498 | `690cd2a6b5f9` | `111e0e421c` FWSv28 | complete | +220/−0/~6/?0 | HFX 1.091 Full (MangaD) — direct derivative | Moderate |
| 16 | `Hero Fighter Death Eason 1.1.apk` | `air.com.martialstudio.herofighterxhopixiuge` 作者：朽歌，Qq:3951496729 | 朽歌 — Death Eason 1.1 | Mediafire | `fd8d7e22bd36` | `5757d1e558` CWSv28 | complete | +27/−6/~214/?0 | HFX 1.091 Full lineage — same base | Moderate |
| 17 | `Hero_Fighter_X_Crazy_AI.apk` | `air.com.martialstudio.herofighterx1crazyai` 1.091 | Crazy AI (mirror) | Mediafire | `da582706d412` | `d95110671f` CWSv28 | complete | +154/−0/~73/?0 | HFX 1.091 Full lineage — same base | Moderate |
| 18 | `Hero_Fighter_X_P_air.com.martialstudio.hfx_V_v官方版.apk` | `air.com.martialstudio.hfx` 官方版 | unmodified official build (control) | Mediafire | `723b5f8e4dc5` | `3bdc703ab5` FWSv28 | complete | +0/−0/~5/?0 | HFX 1.091 Full (MangaD) — direct derivative | Minimal |
| 19 | `Hero_Fighter_X_P_air_com_martialstudio_herofighterxbdskin2x_V_v1.apk` | `air.com.martialstudio.herofighterxbdskin2x` 1.091 | BD-skin 2x build | Mediafire | `207dc8fd67e8` | `074c768cf7` FWSv28 | complete | +0/−0/~14/?0 | HFX 1.091 Full (MangaD) — direct derivative | Moderate |
| 20 | `Hero_Fighter_X_P_air_com_martialstudio_herofighterxhopg_V_v1_2_7.apk` | `air.com.martialstudio.herofighterxhopg` 1.2.7 | hopg v1.2.7 | Mediafire | `29d15f42115c` | `fb096d7da1` CWSv28 | complete | +244/−0/~73/?0 | HFX 1.091 Full lineage — same base | Moderate |
| 21 | `Hero_Fighter_hopixiugfa1yfx.apk` | `air.com.martialstudio.herofighterxhopixiugfa1yfx` HFX结成主场版 V1.0 | 结成主场版 V1.0 (hopixiugfa) | Mediafire | `a4743d8c3009` | `e1d8b01769` FWSv28 | complete | +2/−0/~16/?0 | HFX 1.091 Full (MangaD) — direct derivative | Minimal |
| 22 | `Hfx-Dead-Eason-Super-power.apk` | `air.com.martialstudio.herofighterxhopixiugfaa` 作者：朽歌，Qq:3951496729 | 朽歌 — Dead Eason Super Power | Dropbox | `87ef7f97a138` | `8ed214bb4a` CWSv28 | complete | +125/−98/~439/?0 | HFX 1.091 Full lineage — same base | Moderate |
| 23 | `Hfx-boss-balrog.apk` | `air.com.martialstudio.herofighjhuterxhopixiug` 作者朽歌q3951496729 | 朽歌 — Boss Balrog | Dropbox | `6212f0ea75e9` | `93acfd1079` CWSv28 | partial | +1211/−948/~2595/?150 | earlier/variant HFX build — not Full-repack base | Moderate |
| 24 | `__P_air.com.martialstudio.herofighterxYB_V_vV11.0.apk` | `air.com.martialstudio.herofighterxYB` V11.0 | YB V11.0 | Mediafire | `664a9879ab10` | `f7a829c1be` CWSv28 | complete | +344/−76/~410/?0 | HFX 1.091 Full lineage — same base | Moderate |
| 25 | `__P_air.com.martialstudio.herofighterxam_V_v秋刀鱼定制.apk` | `air.com.martialstudio.herofighterxam` 秋刀鱼定制 | 秋刀鱼定制 | Mediafire | `d7b9b473de7f` | `f9c9dd2922` CWSv28 | complete | +632/−130/~475/?0 | HFX 1.091 Full lineage — same base | Moderate |
| 26 | `base (10).apk` | `air.com.martialstudio.hfxebpro` 1.4.1 | HFX EB Pro 1.4.1 (Endless Battle Pro) | Mediafire | `6621cf2eae93` | `e663a4ca02` CWSv28 | partial | +3390/−1626/~1922/?1053 | earlier/variant HFX build — not Full-repack base | Moderate |
| 27 | `base (1) (1).apk` | `air.com.martialstudio.xiandi` V1.3.1a sword | 仙帝 (xiandi) V1.3.1a | Mediafire | `bb68b5698172` | `bba0dffe0f` CWSv28 | partial | +3307/−1260/~2287/?368 | earlier/variant HFX build — not Full-repack base | Moderate |
| 28 | `base (2).apk` | `air.com.martialstudio.herofighterxhopixiugfabpympyl5544aaa` 作者：朽歌，Qq:3951496729 | 朽歌 build (hopixiugfa lineage) | Mediafire | `206a6343f2bf` | `6e9f330cde` CWSv28 | partial | +1364/−1092/~2451/?218 | earlier/variant HFX build — not Full-repack base | Moderate |
| 29 | `base (4).apk` | `air.com.martialstudio.herofighterxhopixiugfa1x` 作者：朽歌，Qq:3951496729 | 朽歌 build (hopixiugfa lineage) | Mediafire | `768b7312c812` | `def3377034` CWSv28 | complete | +133/−76/~397/?0 | HFX 1.091 Full lineage — same base | Moderate |
| 30 | `base (6).apk` | `air.com.martialstudio.luanshiboos` V1.3.1 Boss_tiger | 乱世 Boss V1.3.1 (luanshiboos) | Mediafire | `f7a3b2edd13f` | `391d57b7ac` CWSv28 | partial | +3321/−1260/~2287/?368 | earlier/variant HFX build — not Full-repack base | Moderate |
| 31 | `base (8).apk` | `air.com.martialstudio.xinyuanbanben` V1.0 | 新原版 (xinyuanbanben) — packed | Mediafire | `da594f171048` | — | failed | — | undetermined — packed (muhuaya shell) | Not assessed |
| 32 | `base (9).apk` | `com.upgadata.up7723` 5.9.0 | NOT HFX — unrelated app (see findings) | Mediafire | `afeb3e515173` | — | failed | — | n/a — not a Hero Fighter X build | Not assessed |
| 33 | `hfx-Gokuicon.apk` | `air.com.martialstudio.herofighterx1` 3.2 | Goku icon mod v3.2 | Dropbox | `45d21a78a458` | `c85f6852aa` CWSv28 | partial | +2123/−1327/~2216/?523 | earlier/variant HFX build — not Full-repack base | Elevated |
| 34 | `hfxmod64.apk` | `air.com.martialstudio.herofighterxbdskin.rebuild64` 1.093.2 | BD-skin rebuild 64-bit | Dropbox | `6d319b570ec7` | `8b5067918f` FWSv28 | complete | +452/−0/~43/?0 | HFX 1.091 Full lineage — same base | Moderate |

## Deduplicated game payloads

Several files are the same build under different names or ABI splits:

| Game SWF (sha256¹⁰) | Files sharing it | Note |
|----------------------|------------------|------|
| `ef4a56353d…` | `HFX-亂世之光 V1.3.1.APK`, `HeroFighterX_ChaoticWorld-armv7.apk`, `HeroFighterX_ChaoticWorld-armv8.apk` | One ChaoticWorld/亂世之光 game build; official Martial Studio signer on the armv7/armv8 APKs |
| `d95110671f…` | `HeroFighterX_CrazyAI-armv7.apk`, `HeroFighterX_CrazyAI-armv8.apk`, `Hero_Fighter_X_Crazy_AI.apk` | One CrazyAI game build across ABI splits and a mirror |

All other rows carry a unique game SWF. Package IDs and version labels in the table
identify the *shipping* APK; the SWF column identifies the *game payload*.

## Base-file verdicts (vs MangaD Full 1.091)

| Verdict class | Count | Meaning |
|---------------|------:|---------|
| HFX 1.091 Full — direct derivative / same lineage | 18 | Complete pairing (ambiguous = 0), unchanged-method counts consistent with the Full build (≈4,900–5,565) |
| Earlier/variant HFX build | 14 | Partial pairing with high ambiguous counts (~1,500–2,000 unchanged) — built on a different HFX generation or a non-Full base |
| Not an APK / packed / foreign | 3 | See findings below |

**Control:** `Hero_Fighter_X_P_air.com.martialstudio.hfx_V_v官方版.apk` is essentially
the baseline itself (5 methods changed, 0 added/removed) — it validates that the
baseline and the “official” control are the same lineage.

## Notable findings

1. **`7dnV0.007b.apk` is a Windows PE executable**, not an Android APK (MZ header,
   PE32 GUI). It embeds an SWF **v10** payload (projector-style), consistent with the
   PC-side `7dnV0.007b.exe` / `7DN v0.007b.exe` builds already in the PC collection
   (HFE tid=425 / tid=326). Diffed against the HFX baseline for completeness; the
   comparison is cross-platform and should not be read as an HFX mod.
2. **`base (8).apk`** (`air.com.martialstudio.xinyuanbanben`, “新原版”) is packed with
   a **muhuaya** shell — the game SWF is not extractable as a normal FWS/CWS/ZWS
   container (hidden behind an HTML/loader asset). Diff: **not assessed**.
3. **`base (9).apk`** is **not Hero Fighter X**: package `com.upgadata.up7723`
   (unrelated title, excessive permission surface). Excluded from HFX conclusions;
   flagged for the reader not to install it as an HFX mod.
4. **`hfx-Gokuicon.apk`** adds a non-official network endpoint:
   `http://1403522656-0dednc0rga.ap-shanghai.tencentscf.com/` (Tencent SCF object
   storage URL) plus a large method delta on a variant base — **Elevated** review
   priority. Precise location: selected game SWF `assets/secure_HF.swf`
   (entry sha256 `c85f6852aa…`), **DoABC block 1**, constant-pool string
   index **3007** of 11,346 — **pool-only** (no `pushstring` / multiname /
   namespace / method-name reference in any scanned method body). The file
   itself is **added** relative to the baseline (baseline ships
   `assets/HeroFighterX_FullVer.swf` instead). Container diff vs baseline:
   APK members **+368 / −313 / ~7**, **9 manifest deltas** (signer switches
   from Martial Studio SelfSign to the stock Android debug cert; package kept
   `air.com.martialstudio.herofighterx1`, versions 1.091→3.2).
5. **Signers.** ChaoticWorld and CrazyAI armv7/armv8 APKs carry the **official Martial
   Studio Limited** certificate (same SHA-256 fingerprint as the baseline APK). Other
   community builds use debug/Google/local/custom CNs (`HFX`, `muhuaya`,
   `HFX Epic Mode personal build`, `Hero Fighter X Compatibility Test`, etc.). A
   trusted signer does not imply an unmodified game payload — always check the SWF
   columns and method counts.
6. **Near-stock controls.** `官方版` (5 changed), `Hero_Fighter_hopixiugfa1yfx.apk`
   (2 added / 16 changed), `bdskin2x` (14 changed) and `Epic Mode build15` (220 added /
   6 changed) are small-delta builds on the Full lineage — useful for calibrating what
   “light mod” looks like in this tool.
7. **Compressed SWFs.** Most mods ship `CWS` v28 (zlib) game payloads; a few stock or
   near-stock builds ship `FWS` v28 (uncompressed), as does the MangaD baseline’s
   extracted form after normalisation. Version **28** is the HFX-era Flash target —
   any `v10` SWF in this table is a different generation (see finding 1).

## Provenance and registers

- `sources/hfx-sources.csv` — file, full SHA-256, download URL (Mediafire folder
  `k02hpxqe…` items, Dropbox, Google Drive, direct Mediafire, HFE attachments).
  **No missing URLs.**
- Per-file report folders: `apk-info.txt` (package, version, signer, permissions),
  `diff.txt` / `diff.html` / `diff.json.gz`, `sha256.txt`, `diff-run.log`.
- `INDEX.csv` / `INDEX.json` — rollup of all 34 rows (method counts, SWF hashes,
  categories, added URLs, high-risk kinds).

## Tool

`swf-abc-diff` (under `research/hf-objects/tools/swf-abc-diff/`) — APK/SWF container
handling, signer/manifest metadata, method-level ABC diff, heuristic risk findings,
**ZIP/PE container inventory + AndroidManifest delta**, **suspicious-string
bytecode attribution** (pool-only vs actual code reference), and **Flash projector
identity/version** (`projector-info`: two-tier PE-image fingerprint with the game
SWF excluded + embedded Flash Player version). Unit tests: **117 / 117 OK**. The
same tool produces the PC report; APKs are accepted
directly on the `diff` command line.

## Limitations

- Static comparison only; no dynamic instrumentation or traffic capture.
- Packed (muhuaya) and foreign packages cannot be given an HFX verdict.
- Partial-pair rows prove *difference from the Full baseline*, not maliciousness;
  variant bases are common in this ecosystem.
- Risk labels and “changes detected” categories are review aids, never a guarantee
  of safety. Install decisions remain the operator’s responsibility.
