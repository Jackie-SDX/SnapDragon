# Phase 2 — AS3 decompilation of the HF PC v0.7+ client

This directory holds the machine-generated ActionScript 3 source that every
Phase 2 analysis is cited against. The exports themselves are **not** tracked
in Git (see [`.gitignore`](.gitignore)); they are rebuilt from the Phase 1
payload and shipped inside the downloadable Phase 2 artifact.

## Inputs

| Input | Path | Size | SHA-256 |
| --- | --- | ---: | --- |
| Game SWF | `research/hf-objects/phase-1/extracted/hf-pc/swf/HF_v0.7+.swf` | 28,138,103 B | `eb929361…` (full digest in `analysis/asset-index.csv`) |
| Phase 1 payload | GitHub Release `hf-objects-phase1-2026-12-01` | 269,880,778 B | `66737b03838b27a5ee39ad1e689e92b68cbbf60fa40f7e9ac1b75783226892e0` |

## Toolchain

* **JPEXS Free Flash Decompiler (FFDec) 26.6.0** — asset `ffdec_26.6.0.zip`,
  SHA-256 `91ca988d223ba111e0c73b70b2c4929e1d042083cae9c5be13bf605c5f5c2615`.
  Pinned so a later run reproduces byte-identical `.as` text.
* Java 25 (Temurin), 6 GB heap.

## Reproducing the export

```bash
java -Xmx6g -jar /path/to/ffdec-cli.jar \
  -export script,symbolClass \
  research/hf-objects/phase-2/decompilation/exports/pc \
  "research/hf-objects/phase-1/extracted/hf-pc/swf/HF_v0.7+.swf"
```

Observed run: **1,128 `.as` files, 79 directories, 12 MB of text, 16 s, exit 0.**

## Layout

```
exports/pc/
├── scripts/           # 1,128 decompiled .as files, one tree per package
│   ├── Game/          #   58 classes,  26,992 lines — runtime / gameplay
│   ├── Data/          #  207 classes,  21,067 lines — data schemas + tables
│   ├── Page/          #   55 classes,  40,971 lines — Flex UI screens
│   ├── Web_misc/      #  104 classes,  13,286 lines — Flex gadgets/panels
│   ├── Story/         #   10 classes,     781 lines — cutscene scripting
│   ├── NetworkData/   #    2 classes,     179 lines — socket client/roster
│   ├── mx/, spark/    #  Flex framework stubs (not game logic)
│   ├── flashx/, mochi#  ad/analytics stubs (not game logic)
│   └── Console*.as    #  root-level asset/compile-time stubs
└── symbolClass/
    └── symbols.csv    # 593 rows: `<symbol-id>;"<fully.qualified.Class>"`
```

`symbolClass/symbols.csv` maps SWF library symbol IDs to class names; it is the
fastest way to check whether a name you see in a data archive corresponds to a
real linkage class.

## Navigation cheat-sheet (object mechanics)

| Question | Start here |
| --- | --- |
| Key constants (AGI / ATI / AI / item types) | `Game/C.as` |
| Fighter state machine, hold/throw/rotate | `Game/ObjH.as` |
| Ground object physics and states | `Game/ObjI.as` |
| Shared entity fields (`ag/agi/ati/ai/f`, `brk`, `aList`) | `Game/Obj.as` |
| Hit resolution, guard, pickup targeting | `Game/World.as` |
| Attack table schema | `Data/Attack.as` |
| Sprite schema | `Data/Spt.as` |
| Action / ActionGroup / Frame schemas | `Data/Action.as`, `Data/ActionGroup.as`, `Data/Frame.as` |
| Special-move key triggers | `Data/A_KeyTgr.as` (consumed in `ObjH.Run`, ~line 7108) |

## Known decompiler artefacts

* Obfuscated control flow appears as `§§goto(addr09d1)` (e.g. `Game/World.as`).
  The surrounding logic is still readable; treat the label as a no-op.
* Temporary variables are synthesised as `_loc2_:int = int(x - 1);`.
  FFDec emits these when it cannot reconstruct `x--`.
* `trace("…")` strings are original debug output and are useful: they carry
  original authoring messages (e.g. `"Frame not defined [fi] in spt name"`).
* Line numbers are **stable for a given FFDec version** and are what every
  citation in `evidence/evidence-ledger.csv` refers to. Re-decompiling with a
  different FFDec version will shift them.

## Policy

* No SWF, no HFW archives, no images/sounds are committed under this tree.
* `exports/` is ignored; regenerate it or pull it from the Phase 2 artifact.
* Text deliverables (README, markdown, CSV, scripts, tests) *are* committed.
