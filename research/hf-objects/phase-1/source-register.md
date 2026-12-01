# Source register — HF Objects Research, Phase 1

All entries retrieved on **2026-12-01 (UTC)** by the /oc operator. Original downloads are kept
byte-identical under `sources/`; all inspection was done on copies (`sources/*/work-copy/`) or on
HFW outputs under `extracted/`. Machine-readable hashes for every file: `manifests/file-manifest.csv`
/ `manifests/file-manifest.json`.

---

## A. HF for PC (primary target)

| Field | Value |
|---|---|
| Official landing page | `https://hf-empire.com/hf-empire/downloads` (HTTP 200, 2026-12-01) |
| Landing-page version claim | card "Hero Fighter": **v0.7+**; "Original v0.7: 2012.11.17 · v0.7+: 2021.10.11" |
| Documented download route | Downloads page → "Download & information: Hero Fighter" → forum thread `https://hf-empire.com/forum/showthread.php?tid=316` ("Hero Fighter v0.7+", first post by MangaD) |
| Thread download line | "Download: (11 October 2021)" → Windows / Linux (32-bit) / Linux (64-bit) links on MediaFire |
| Exact file URL used (Windows) | landing page `https://www.mediafire.com/file/6ik4w1t1qsd4ci1/HFv0.7%252B.zip/file`, direct GET `https://download2297.mediafire.com/.../6ik4w1t1qsd4ci1/HFv0.7%2B.zip` (MediaFire direct link is issued per session; the canonical URL above is the stable one) |
| Filename | `HFv0.7+.zip` (MediaFire page `<title>HFv0.7+</title>`) |
| Size | **30,634,560 bytes** |
| SHA-256 | `4dcb2fce28d5a83cbe15a81ad537a6565dc2685438e148d0e37c8fe5593fc9f4` |
| Retrieved | 2026-12-01 |
| Archive contents | exactly one member: `HFv0.7+.exe`, 33,256,864 bytes, member timestamp **2021-10-11 13:03**, SHA-256 `84df45225ccb8ee7fe1f63fe084f025c3aa47fe3bbf03cdf37049ab1e5eff92f` |
| File type | `PE32 executable for MS Windows 5.00 (GUI), Intel i386, UPX compressed` — a Flash Player projector with an appended SWF (footer `56 34 12 FA` + SWF length present at EOF) |

### Version evidence (v0.7+)

* Official downloads page labels the card **v0.7+**, dated **2021-10-11**; forum thread 316 heading
  "Hero Fighter v0.7+" states the package date **11 October 2021**; the ZIP member timestamp is
  **2021-10-11**. All three agree.
* The build's own changelog (forum thread 316, first post) lists the v0.7+ changes up to
  11 October 2021 (window title/menu changes, obfuscation partly removed, Linux build, chat length,
  packet bug fix, Room Server removed from ZIP).
* **Negative result recorded honestly:** a byte scan of the extracted SWF
  (`extracted/hf-pc/swf/HF_v0.7+.swf`) found **no plaintext occurrences** of `Hero Fighter`,
  `ver 0.7`/`0.7+` or `hf-empire`. The displayed version string is not machine-verifiable from the
  binary without ActionScript/constant-pool analysis (deferred to Phase 2). The version claim above
  therefore rests on the official site + thread + ZIP timestamps, not on an in-binary string.
* HFW's own banner notes (thread 317 changelog) confirm that v0.7+ replaced the text "ver 0.7" with
  "ver 0.7+" inside the game — consistent with the site claim.

### Other HF PC routes recorded (not downloaded)

* Linux 32-bit: `https://www.mediafire.com/file/jeib5uyw12mhdgh/HF_v0.7%252B_linux_32.zip/file`
* Linux 64-bit: `https://www.mediafire.com/file/bl9jn37cfa0bd2g/HF_v0.7%252B_linux_64.zip/file`
* Room Server v0.7+: forum `showthread.php?tid=147`
* Archived original versions (v0.7 installers, portable, browser SWFs): forum `showthread.php?tid=97`
* Official change logs: `http://www.herofighter.com/log_en.html`, `http://www.herofighter.com/log_b5.html`

---

## B. HFX mobile (secondary target)

| Field | Value |
|---|---|
| Official landing page | `https://hf-empire.com/hfx-empire/download` (HTTP 200, 2026-12-01) |
| Landing-page route | "Download & information: Hero Fighter X for Android" → forum thread `https://hf-empire.com/forum/showthread.php?tid=380` |
| Thread provenance | First post by **MangaD** (HFE Administrator): HFX repackaged for recent Android, full version enabled, "Last update: **2025.12.1**"; explicitly marked as a repack and not published on Google Play |
| Exact file URL used (64-bit) | landing `https://www.mediafire.com/file/e37eggnu74r93g7/HeroFighterX_FullVer-armv8.apk/file`, direct GET `https://download2267.mediafire.com/.../e37eggnu74r93g7/HeroFighterX_FullVer-armv8.apk` |
| Filename | `HeroFighterX_FullVer-armv8.apk` |
| Size | **58,084,189 bytes** |
| SHA-256 | `2c77513f9f7a27595f4cf985a37363c038b025eacc89c7e2374df7ca8adf290a` |
| Retrieved | 2026-12-01 |
| Package type | valid ZIP-based Android package (320 entries), not re-signed, not re-packed, not installed |

**Version statement:** the APK itself does not expose a human-readable version label through the
tools used here (binary `AndroidManifest.xml`; `META-INF/version-control-info.textproto` reports
`generate_error_reason: NO_SUPPORTED_VCS_FOUND`). The only stated version/date evidence is the
official thread's "Last update: 2025.12.1" plus the game SWF name `HeroFighterX_FullVer.swf`
(SWF version 28). No version is silently inferred beyond that.

### Related HFX downloads recorded (not downloaded)

* 32-bit APK: `https://www.mediafire.com/file/tzlxwfckd5ep9l4/HeroFighterX_FullVer-armv7.apk/file`
* iOS (unchanged original): `https://itunes.apple.com/app/id953435594`
* HF v0.7+ Android port (different project, thread `tid=493`) — recorded as a lead only
* HFX mods: Chaotic World (`tid=454`), Crazy AI (`tid=456`) — recorded, deliberately **not**
  downloaded (mods are excluded as evidence for vanilla behaviour)

---

## C. HF Workshop (extraction toolchain)

| Field | Value |
|---|---|
| Authoritative project page | `https://github.com/MangaD/hf-workshop` (mirror/build docs also reference `https://gitlab.com/MangaD/hf-workshop`) |
| Public release used (executables) | official binary page: forum thread `https://hf-empire.com/forum/showthread.php?tid=317`, "Download: (17 August 2019)" → `https://hf-empire.com/downloads/hf-workshop/` |
| Source revision used (build) | `master` commit **`f9d849319139128277a8dbbd73b7a2ec3537fd54`** (commit date 2026-11-20); the repository has **no tags and no GitHub releases** (verified via GitHub API 2026-12-01) |
| Downloaded binaries | `HFWorkshop_x64.bin` 731,624 B, SHA-256 `a21232eed3b9e83f034170fca983f6e8dbec0a67d23f1130bb5764ffabb82100`<br>`HFWorkshop_x86.bin` 795,384 B, SHA-256 `60278b4cee7ccd44d944e2841d65f7bac7d266599c136a05836f53c2428e509a`<br>`HFWorkshop_x64.exe` 4,891,357 B, SHA-256 `d55a7387eb30f54259b24b81c1450e387d425e21a894e7faa10f27d678a4aad6` |
| Local build output | `tools/hf-workshop/HFWorkshop_build_f9d84931_linux_x64`, 2,279,880 B, SHA-256 `8cd4bafd1d6224b46ec47331b1d1d9aaef18b16eb3392dd4428e13f96ec3a55b` |
| Requirements (release binary) | Linux: `libminizip.so.1` (`apt install libminizip1`), zlib, libreadline — installed during Phase 1 |
| Requirements (build) | CMake ≥ 3.x (used 4.5.1 with `-DCMAKE_POLICY_VERSION_MINIMUM=3.5`), g++ with C++20, `zlib1g-dev`, `libminizip-dev`, `gettext`, `libedit-dev`, `liblzma-dev`, git submodules (`libswf`, `lodepng`, `rlutil`) — see `toolchain.md` |
| License | MIT (project README) |

---

## D. Retained documentation

See `historical-documentation.md` for the full register with URLs, dates and confidence notes
(25 retained copies in `documentation/`, ~1.7 MB text).

---

## E. What was deliberately not used

* Other HF mods (Equilibrium, Coronation Wars, Boss Duel, HFX mods, …) — not downloaded, not used
  as evidence, per issue scope.
* Third-party mirrors of the game — the download was taken through the official site →
  official forum thread → MediaFire links published by the site administrators.
* Paid services/APIs — none used.
