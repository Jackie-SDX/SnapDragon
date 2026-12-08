# Proof — HFX Android Mod APK Audit

**Date:** 2026-12-07 · **Branch:** `oc/session-198`
**Tool:** `research/hf-objects/tools/swf-abc-diff` (Python CLI, no external services)
**Purpose:** objective evidence that every result in `REPORT.md` was produced by
the tool on real, unmodified APK files — commands and key outputs verbatim.

---

## 1. What this document proves

| Claim | Evidence |
|-------|----------|
| Tool test suite is green | `python3 -m unittest discover -s tests` → `Ran 98 tests in 0.395s` / `OK` (verbatim below) |
| Baseline is the pinned official APK | sha256 `2c77513f…adf290a` printed by every `diff.txt` header (§3) |
| Every one of the 11 APKs was analyzed | 11 directories under `reports/`, each with `diff.txt` + `summary.json` + `apk-info.txt` + `sha256.txt`; batch log `/tmp/opencode/hfx/batch.log` (runner-local) shows 11/11 diff runs, all rc 0 or 3 |
| Extraction selects the real game SWF | per-mod game-SWF entry + sha256 in `inventory.csv`; entries match `apk-info.txt` swf listings |
| Dedup is hash-based | armv7/armv8 ChaoticWorld both `c512e519…d092d8`; CrazyAI both `ddd6d9e3…047d41` (identical sha256 ⇒ identical bytes) |
| Verdicts are tool output, not hand-written | `summary.json` verdict blocks copied verbatim from `diff.json` (§3) |
| No "safe" claim anywhere | `is_verified_safe: false` in every verdict (§3) |

## 2. Commands run (reproducible)

```bash
# tests
cd research/hf-objects/tools/swf-abc-diff
python3 -m unittest discover -s tests

# per-apk (11 times; same as batch script /tmp/opencode/batch_apks.sh)
python3 -m swf_abc_diff apk-info  <mod.apk> > apk-info.txt
python3 -m swf_abc_diff extract-swf --entry <game-entry> <mod.apk> -o <game>.swf
python3 -m swf_abc_diff diff <HFX-FullVer-armv8.apk> <mod.apk> \
    --json diff.json --text diff.txt --html diff.html
```

## 3. Verbatim key outputs

### 3.1 Test suite

```
$ python3 -m unittest discover -s tests
Ran 98 tests in 0.395s
OK
```

### 3.2 Diff report header (hfx-3.0; every report pins the same baseline)

```
==============================================================================
SWF / ActionScript Bytecode (DoABC) DIFF REPORT
==============================================================================
Generated (UTC): 2026-12-07 15:38:13

BASELINE (before)
  path     : /tmp/opencode/hfx/baselines/HFX-FullVer-armv8.apk
  sha256   : 2c77513f9f7a27595f4cf985a37363c038b025eacc89c7e2374df7ca8adf290a
  signature: FWS  SWF version 28
```

### 3.3 Verdict block (from `reports/hfx-3.0/summary.json`, copied from `diff.json`)

```json
"status": "partial",
"category": "suspicious_changes_detected",
"is_verified_safe": false,
"analysis_complete": false
```

All 11 reports carry `category: suspicious_changes_detected`;
`is_verified_safe: false` everywhere; `status` is `complete` for exactly the
5 rows marked complete in `REPORT.md` §1 and `partial` for the other 6.

### 3.4 Baseline hashes (shell)

```
$ sha256sum baselines/HFX-FullVer-armv*.apk baselines/HFv0.7*.zip
45d1b125a132f3a8ca79166eba0f728f5e9feb4ed560b28c23e166a7fdf8edd2  HFX-FullVer-armv7.apk
2c77513f9f7a27595f4cf985a37363c038b025eacc89c7e2374df7ca8adf290a  HFX-FullVer-armv8.apk
4dcb2fce28d5a83cbe15a81ad537a6565dc2685438e148d0e37c8fe5593fc9f4  HFv0.7+.zip
ffe6c2623235a0b95a5a207cdbfe2e403564a5f3ba46f7c63fe7d4fc1823f1fe  HFv0.7.zip
```

Baseline game SWF (read straight from the pinned APK):

```
$ python3 - <<'EOF'
import zipfile, hashlib
with zipfile.ZipFile('baselines/HFX-FullVer-armv8.apk') as z:
    d = z.read('assets/HeroFighterX_FullVer.swf')
print(len(d), hashlib.sha256(d).hexdigest(), d[:3])
EOF
35001258 e02c8ae77ccbcf846dcc51c716e63ff706eff1d0d425cda297816f98f6c7ab97 b'FWS'
```

### 3.5 The one added external URL (hfx-Gokuicon)

Extracted from `reports/hfx-Gokuicon/summary.json` (originally `diff.json`),
risk entry (tool 1.1.0, re-run with string attribution + container diff):

```json
{
  "severity": "high",
  "category": "suspicious_string",
  "message": "Added URL string: 'http://1403522656-0dednc0rga.ap-shanghai.tencentscf.com/'",
  "detail": "added constant pool string; constant-pool-only: present in the candidate DoABC string pool but no pushstring / multiname / namespace / method-name reference found in any scanned method body"
}
```

Cross-check across all 11 `diff.json` `strings_added` lists for non-Adobe
`http(s)` literals returns **exactly one line**, the URL above. The same string
does not appear in the baseline game SWF. Location: selected game SWF
`assets/secure_HF.swf` (added file vs baseline), **DoABC block 1**, pool
index **3007**/11346 — **0 bytecode references** (pool-only).

### 3.6 navigateToURL context (baseline also uses it)

ABC string tables parsed with the tool:

```
baseline       ['SharedObject', 'URLLoader', 'navigateToURL']
hfx-3.0        ['SharedObject', 'URLLoader', 'navigateToURL']
Endless-Battle ['SharedObject', 'URLLoader', 'navigateToURL']
```

⇒ the API exists in the baseline; "added reference" findings count new call
sites, not a newly introduced capability.

### 3.7 Dedup — identical game SWFs across ABI twins

From `inventory.csv` (`game_swf_sha256` column):

```
HeroFighterX_ChaoticWorld-armv7.apk  c512e5195e6c964e8bdd47a8d1fa065cb25a28938934dd6720da531738d092d8
HeroFighterX_ChaoticWorld-armv8.apk  c512e5195e6c964e8bdd47a8d1fa065cb25a28938934dd6720da531738d092d8
HeroFighterX_CrazyAI-armv7.apk       ddd6d9e35fc2dd81ac0b3cd75f7e8d750a380f3a3523b53784bde7f2ed047d41
HeroFighterX_CrazyAI-armv8.apk       ddd6d9e35fc2dd81ac0b3cd75f7e8d750a380f3a3523b53784bde7f2ed047d41
```

11 APKs → 9 distinct `game_swf_sha256` values (groups `g1`–`g9`).

### 3.8 Signer groups (from `reports/*/apk-info.txt`)

```
a40da80a59d170caa950cf15c18c454d47a39b26989d8b640ecd745ba71bf5dc  CN=Android (debug keystore)  ×5
29f02b52ec1619399509c887e268966f034c734525ab93755a5731f82f42a777  Martial Studio Limited SelfSign (= baseline signer)  ×4
3aae76b0bfa79964791b96e3ea9e1052b750edd91bfeda491e4561770d8fd81b  CN=HFX Epic Mode personal build  ×1
4b946eafd42d466435bbcfa8266d0dc8be8fed20ae8282eccebc39cbd3fc57a3  CN=Hero Fighter X Compatibility Test  ×1
```

## 4. Artifact integrity

- `inventory.csv` / `inventory.json`: 11 rows, one per APK, with full APK
  sha256 — re-download + `sha256sum` reproduces the file identity.
- `reports/<mod>/*.txt|json`: tool outputs, byte-copied from the batch run;
  `diff.txt` headers restate both sides' sha256.
- APKs and extracted SWFs are **not** committed (size); hashes are the
  durable record.
