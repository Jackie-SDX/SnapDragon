# Historical documentation register — HF Objects Research, Phase 1

All items below were **retained as copies** in `documentation/` on 2026-12-01 (SHA-256 per file in
`manifests/file-manifest.csv`). Nothing was discarded or overwritten; originals remain at the listed
URLs. Classification:

* **Primary official** — written/published by the game author or the official site.
* **Primary community/tooling** — written by the tool author (MangaD) or trusted maintainers.
* **Historical lead** — community research; numbers are **unverified** until checked against the
  v0.7+ PC build in Phase 2.

> Standing rule for later phases: every numeric value in the "historical lead" rows is treated as a
> **claim**, not as current mechanics.

---

## 1. The "Mechanics for HF 0.70" document (explicitly requested)

| Field | Value |
|---|---|
| Copy | `documentation/hf-mechanics-070-tid180.html` (73,958 B) |
| Title | **"[Old documents] Mechanics for HF 0.70"** |
| URL | `https://hf-empire.com/forum/showthread.php?tid=180` |
| Author / date | Dragon5 (HF Guru); thread page dates 06-02-2016, 01:57 AM |
| Type | Historical lead (community research), covering pre-0.70 → 0.70-era rules |
| Contents | Two rescued old documents: (a) **Guard mechanics** — 40-point guard gauge, −4 walking / −8 running, recovery 8/s standing, 6/s walking, 4/s running, 10% damage while guarding, 5 s guard-broken lockout, full recovery on fall, soldier guard = half of hero, plus per-move guard-break points; (b) **Base damages per character** (Lucas, Leo, S. Eason, monsters, misc: object throw 60, object charge 60, grab 8 …) |
| Confidence notes | The post itself says the docs are old and un-reformatted; guard numbers were converted from LF2 percentages. **Treat all values as unverified for v0.7+**; the thread is a lead, not current mechanics. |

## 2. Mechanics / damage / attribute research (historical leads)

| Copy | Title & URL | Author / date | Notes |
|---|---|---|---|
| `d5-hf-mechanics-guide-tid34.html` | "D5's HF Mechanics Guide" — `…/showthread.php?tid=34` | Dragon5, first post 08-10-2014 (last modified 27-12-2018) | Strength `Base*(Strength/500)` modifier, guard system (WIP), damage scaling thresholds (150 / 170; 1/4 then 1/10), stamina findings incl. quoted code `st = st + (2.5 + this.st_s*this.st_s/800)` and "90 frames from 0→500 as of 0.70", giant-object stamina note. Explicitly marked WIP by the author → historical lead. |
| `bebd-damage-guard-table-tid298.html` | "HF/HFX/HFL全人物伤害、消耗与破防一览" (full damage / MP cost / guard-break table) — `…/showthread.php?tid=298` | 不饿白帝BEBD, 08-05-2019 | Per-character damage, MP cost under 4 variants (HF levelled / HF unleveled / HFX / HFL) and guard-break hit counts; explicitly separates HF vs HFX numbers. Chinese-language. Historical lead; excellent cross-check target for Phase 2. |
| `hf-update-log-tid280.html` | "Hero Fighter - Update Log" (forum archive of official release notes) — `…/showthread.php?tid=280` | MangaD, from 22-01-2019 | Official change entries back to `2012.11.17 - release version 0.7`, e.g. "Hit Stun deterioration (damage and stun reduced in high combos)", level cap 14→16, battle-mode rules. **Primary official content, re-published by the site.** |
| `official-update-log-log_en.html` | "Hero Fighter - Update Log" — `http://www.herofighter.com/log_en.html` | Marti Wong (official site) | Author's own change log. Primary official. |
| `official-update-log-log_b5.html` | Beta change log — `http://www.herofighter.com/log_b5.html` | Marti Wong (official site) | Older/beta notes. Primary official (historical). |
| `hf-download-archive-tid97.html` | "[PC] Hero Fighter | Download Archive" — `…/showthread.php?tid=97` | MangaD, 31-05-2015 (edited 22-01-2021) | Explains installer vs portable vs browser SWF; **"original browser versions are encrypted … HF Workshop is unable to edit them. That's why unencrypted versions are also provided."** Directly relevant to HFW input requirements. |

## 3. Official gameplay / control documentation (primary official)

| Copy | Title & URL |
|---|---|
| `official-beginners-guide-list_en.html` | "Hero Fighter — Beginner's Guide" (`http://www.herofighter.com/list_en.html`) — key configuration, HP/MP/SP description, VS mode |
| `official-basic-moves-list2_en.html` | "Hero Fighter — Basic Moves Instruction" (`http://www.herofighter.com/list2_en.html`) — full move notation, item moves (hold/throw/whirlwind), riding moves |
| `hfe-gameplay.html` | HFE Gameplay (`https://hf-empire.com/hf-empire/gameplay`) — HP regen below 25%, MP/SP, riding, **"Fighters are also able to use objects in the game, such as boulders and the trunks of trees and even jump on them as platforms"**, control keys/shortcuts |
| `hfe-characters.html` | HFE Characters (`…/gameplay/characters`) — attribute tables as presented by the site |
| `hfe-mounts.html` | HFE Mounts (`…/gameplay/mounts`) |
| `hfe-troops.html` | HFE Troops (`…/gameplay/troops`) |

Caveat: the HFE pages are community-maintained presentation of official data; attribute tables on
them should be re-checked against the build before use.

## 4. Version / download evidence pages (primary official)

| Copy | Title & URL |
|---|---|
| `hfe-downloads.html` | HF Downloads (`https://hf-empire.com/hf-empire/downloads`) — v0.7+ version claim + dates, security notes |
| `hfx-download-page.html` | HFX Download (`https://hf-empire.com/hfx-empire/download`) — Android/iOS routes |
| `hf-v07plus-download-thread-tid316.html` | "Hero Fighter v0.7+" (`…/showthread.php?tid=316`) — download links + **v0.7+ changelog (31 Jul 2019 → 11 Oct 2021)** |
| `hfx-android-thread-tid380.html` | "Hero Fighter X - Android …" (`…/showthread.php?tid=380`) — repack provenance, "Last update: 2025.12.1", full-version note |

## 5. HF Workshop documentation (primary tooling)

| Copy | Title & URL | Date |
|---|---|---|
| `hf-workshop-thread-tid317.html` | "HF Workshop" forum thread (`…/showthread.php?tid=317`) — binary downloads (17 Aug 2019), usage rules ("don't change zip/JSON names", data IDs, export SWF/EXE options, **"not all HF exe files work with HF Workshop. The official HF exe from HF installer won't work"**) | 30-07-2019, edited 23-09-2020 |
| `hf-workshop-README.md` | `MangaD/hf-workshop` README (raw GitHub) | @ `f9d84931` |
| `hf-workshop-METHODOLOGY.md` | How the SWF is obtained (MochiCrypt, SWF memory dumper), **"SWF is inside the APK at `assets/HeroFighterX.swf`"**, AMF0/AMF3 layouts of `limbInfo`/`Spt`/`Bg`/`gdat`, HFX `*O` formats, SWF compress/exe conversion notes | @ `f9d84931` |
| `hf-workshop-BUILD.md` | Build dependencies per platform | @ `f9d84931` |

## 6. Object / data-changing forum leads (historical leads, object-relevant)

| Copy | Title & URL | Date | Why kept |
|---|---|---|---|
| `itemspt-tutorial-tid447.html` | "Understanding The ItemSpt" (`…/showthread.php?tid=447`) | 04-02-2024 | Projectile/object data (`185 - Data.Global_itemSpt`): `ite_lifeTime`, `ite_dura`/`ite_duraD`, `attackMany` — the closest existing write-up to the object-mechanics topic |
| `shawn-arrow-freeze-tid387.html` | "Make Shawn's arrows freeze the enemy" (`…/showthread.php?tid=387`) | 11-06-2021 | Worked example editing `Attack_53/58.json` in `Data.Global_globalDat` (`type` field) — shows the `gdat` Attack schema in practice |
| `hfx-hfw-compat-tid441.html` | "How to change HFX using HFW?" (`…/showthread.php?tid=441`) | 27-01-2024 | Confirms the HFX/HFW compatibility failure mode reproduced in Phase 1 |
| `story-editing-guide-tid485.html` | "A practical guide to Story Editing in using HF Workshop" (`…/showthread.php?tid=485`) | 07-12-2025 | Stage/story XML export workflow (background/context, not mechanics) |

## 7. Leads recorded but not retained as copies

* Forum Data Changing section (`forumdisplay.php?fid=35`) and Tutorials sections (fid 14/20/32/36) —
  indexed as future reading; individual modding threads deliberately excluded unless object-related.
* Wiki/encyclopedia pages (zh.wikipedia 英雄大作戰, newton.com.tw) — third-party summaries; useful for
  object/giant-object trivia (e.g. "巨形物件" spawn rules) but **not** evidence.
* Chinese community damage tables beyond BEBD's thread — not yet collected; candidate for Phase 2.
* `herofighter.com` archived listing pages (`list3_en.html` etc.) — not yet fetched; candidate if a
  control/attribute gap appears.
