#!/usr/bin/env python3
"""Generate the Phase 2 analysis tables.

Reads the PC HFW data archives, the decompiled AS3 sources and the extracted
asset trees, then writes four CSVs under ``phase-2/analysis``:

* ``object-taxonomy.csv``          — sprite + item ActionGroup catalogue
* ``character-object-matrix.csv``  — per-character object interaction matrix
* ``object-damage-values.csv``     — item ActionGroup -> Attack damage rows
* ``asset-index.csv``              — every extracted artifact with sha256

Run from the repository root::

    python3 research/hf-objects/phase-2/scripts/build_analysis.py
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

import hfdata  # noqa: E402

PHASE2 = SCRIPTS.parent
PHASE1 = PHASE2.parent / "phase-1"
ANALYSIS = PHASE2 / "analysis"

# Game/C.as — ObjI states that expose the ``atk_canBePicked`` box.
GROUND_STATES = (0, 1)  # _ground, _drop


# --------------------------------------------------------------------- helpers


def num(value: Any) -> str:
    """Render a numeric HFW value without a trailing ``.0``."""
    if value is None or isinstance(value, bool):
        return "" if value is None else str(value).lower()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def boolnum(value: Any) -> str:
    if value is None:
        return ""
    return "1" if value else "0"


def write_csv(path: Path, header: Sequence[str], rows: Iterable[Sequence[Any]]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        for row in rows:
            writer.writerow(row)
            count += 1
    return count


def action_name(spt: Dict[str, Any], agi: int, ati: int, ai: int) -> str:
    action = hfdata.resolve_action(spt, agi, ati, ai)
    return str(action.get("name")) if action else ""


def throw_actions(spt: Dict[str, Any]) -> List[tuple]:
    """Every ``(agi, ati, ai)`` slot whose frames carry a throw release."""
    out: List[tuple] = []
    groups = spt.get("actionGroup") or []
    for agi, group in enumerate(groups):
        if not group:
            continue
        for ati, row in enumerate(group.get("actionIndex") or []):
            if not row:
                continue
            for ai, pointer in enumerate(row):
                if pointer is None or int(pointer) < 0:
                    continue
                action = hfdata.resolve_action(spt, agi, ati, ai)
                frames = hfdata.action_frame_sequence(spt, action)
                if hfdata.frames_with_throw(frames):
                    out.append((agi, ati, ai, str(action.get("name")) if action else ""))
    return out


# --------------------------------------------------------------- object taxonomy


def build_object_taxonomy(spts: Dict[str, Dict[str, Any]]) -> List[List[Any]]:
    rows: List[List[Any]] = []
    for spt_id, spt in sorted(spts.items()):
        spt_type = int(spt.get("type") or 0)
        if spt_type == 1:
            continue  # humans live in character-object-matrix.csv
        groups = spt.get("actionGroup") or []
        row: List[Any] = [""] * len(TAXONOMY_HEADER)
        row[0] = "sprite"
        row[1] = spt_id
        row[2] = spt.get("name") or ""
        row[3] = num(spt_type)
        row[4] = hfdata.SPT_TYPE_NAMES.get(spt_type, "")
        row[9] = num(spt.get("weight"))
        row[26] = num(len(groups))
        row[27] = num(len(spt.get("action") or []))
        row[28] = num(len(spt.get("frame") or []))
        row[29] = ""
        rows.append(row)
        for agi, group in enumerate(groups):
            if not group:
                continue
            rows.append(_item_group_row(spt_id, spt, agi, group))
    return rows


def _item_group_row(
    spt_id: str, spt: Dict[str, Any], agi: int, group: Dict[str, Any]
) -> List[Any]:
    group_type = group.get("type")
    if group_type is None:
        group_type = ""
        type_name = ""
    else:
        type_name = hfdata.ITEM_TYPE_NAMES.get(int(group_type), "")
    return [
        "item_group",
        spt_id,
        spt.get("name") or "",
        num(spt.get("type")),
        hfdata.SPT_TYPE_NAMES.get(int(spt.get("type") or 0), ""),
        num(agi),
        group.get("name") or "",
        num(group_type),
        type_name,
        num(spt.get("weight")),
        num(group.get("ite_weight")),
        num(group.get("ite_dura")),
        num(group.get("ite_gr")),
        num(group.get("ite_lifeTime")),
        boolnum(group.get("ite_landBreak")),
        boolnum(group.get("ite_standable")),
        boolnum(group.get("ite_reboundable")),
        boolnum(group.get("ite_hitable")),
        boolnum(group.get("ite_blastBreak")),
        boolnum(group.get("ite_obstacle")),
        num(group.get("ite_vo")),
        num(group.get("ite_lo")),
        num(group.get("ite_atk1")),
        group.get("ite_atkName1") or "",
        num(group.get("ite_atk2")),
        group.get("ite_atkName2") or "",
        num(len(group.get("actionIndex") or [])),
        "",
        "",
        "",
    ]


TAXONOMY_HEADER = [
    "row_kind",
    "spt_id",
    "spt_name",
    "spt_type",
    "spt_type_name",
    "agi",
    "group_name",
    "group_type",
    "group_type_name",
    "spt_weight",
    "ite_weight",
    "ite_dura",
    "ite_gr",
    "ite_lifeTime",
    "ite_landBreak",
    "ite_standable",
    "ite_reboundable",
    "ite_hitable",
    "ite_blastBreak",
    "ite_obstacle",
    "ite_vo",
    "ite_lo",
    "ite_atk1",
    "ite_atk1_name",
    "ite_atk2",
    "ite_atk2_name",
    "n_action_types",
    "n_actions",
    "n_frames",
    "notes",
]


# ------------------------------------------------------- character-object matrix


def build_character_matrix(spts: Dict[str, Dict[str, Any]]) -> List[List[Any]]:
    rows: List[List[Any]] = []
    for spt_id, spt in sorted(spts.items()):
        if int(spt.get("type") or 0) != 1:
            continue
        throws = throw_actions(spt)
        throw_names = sorted({name for *_, name in throws if name})

        def group_name_for(agi: int) -> str:
            group = hfdata.action_group_by_agi(spt, agi)
            return str(group.get("name")) if group else ""

        # Which action group (if any) defines the ``_basic_catch`` pose.
        catch_agi = ""
        for agi, group in enumerate(spt.get("actionGroup") or []):
            if group and hfdata.action_exists(spt, agi, hfdata.ATI_BASIC, 27):
                catch_agi = AGI_LABELS.get(agi, str(agi))
                break

        fields = {
            "spt_id": spt_id,
            "spt_name": spt.get("name") or "",
            "weight": num(spt.get("weight")),
            "n_action_groups": num(len(spt.get("actionGroup") or [])),
            "n_actions": num(len(spt.get("action") or [])),
            "n_frames": num(len(spt.get("frame") or [])),
            "cat_group": group_name_for(hfdata.AGI_CAT),
            "hea_group": group_name_for(hfdata.AGI_HEA),
            "hea_picked_item": boolnum(
                hfdata.action_exists(
                    spt, hfdata.AGI_HEA, hfdata.ATI_BASIC, hfdata.AI_PICKED_ITEM
                )
            ),
            "rid_group": group_name_for(hfdata.AGI_RID),
            "basic_catch_agi": catch_agi,
            "pick_item_action": boolnum(
                hfdata.action_exists(
                    spt, hfdata.AGI_NOR, hfdata.ATI_BASIC, hfdata.AI_PICK_ITEM
                )
            ),
            "rotate_nor": boolnum(
                hfdata.action_exists(
                    spt, hfdata.AGI_NOR, hfdata.ATI_ATTACK, hfdata.AI_ROTATE
                )
            ),
            "rotate_cat": boolnum(
                hfdata.action_exists(
                    spt, hfdata.AGI_CAT, hfdata.ATI_ATTACK, hfdata.AI_ROTATE
                )
            ),
            "rotate_heA": boolnum(
                hfdata.action_exists(
                    spt, hfdata.AGI_HEA, hfdata.ATI_ATTACK, hfdata.AI_ROTATE
                )
            ),
            "rotate_action_name": action_name(
                spt, hfdata.AGI_HEA, hfdata.ATI_ATTACK, hfdata.AI_ROTATE
            ),
            "guard_in_heavy": boolnum(
                hfdata.action_exists(
                    spt, hfdata.AGI_HEA, hfdata.ATI_BASIC, hfdata.AI_BASIC_GUARD
                )
            ),
            "hea_picked_item_action": action_name(
                spt, hfdata.AGI_HEA, hfdata.ATI_BASIC, hfdata.AI_PICKED_ITEM
            ),
            "hea_forward_attack": action_name(
                spt, hfdata.AGI_HEA, hfdata.ATI_ATTACK, 6  # _forward_attack
            ),
            "hea_attack1": action_name(
                spt, hfdata.AGI_HEA, hfdata.ATI_ATTACK, 0  # _attack1
            ),
            "hea_rotate_end": action_name(
                spt, hfdata.AGI_HEA, hfdata.ATI_BASIC, hfdata.AI_ROTATE_END
            ),
            "throw_slots": num(len(throws)),
            "throw_action_names": ";".join(throw_names),
        }
        rows.append(make_row(CHARACTER_HEADER, fields))
    return rows


def make_row(header: Sequence[str], fields: Dict[str, Any]) -> List[Any]:
    """Project a field dict onto a header, leaving unknown fields blank."""
    return [fields.get(column, "") for column in header]


AGI_LABELS = {agi: name for agi, name in hfdata.AGI_NAMES.items()}

CHARACTER_HEADER = [
    "spt_id",
    "spt_name",
    "weight",
    "n_action_groups",
    "n_actions",
    "n_frames",
    "cat_group",
    "hea_group",
    "hea_picked_item",
    "rid_group",
    "basic_catch_agi",
    "pick_item_action",
    "rotate_nor",
    "rotate_cat",
    "rotate_heA",
    "rotate_action_name",
    "guard_in_heavy",
    "hea_picked_item_action",
    "hea_forward_attack",
    "hea_attack1",
    "hea_rotate_end",
    "throw_slots",
    "throw_action_names",
]


# ------------------------------------------------------------ object damage values


def build_damage_values(
    spts: Dict[str, Dict[str, Any]], attacks: List[Dict[str, Any]]
) -> List[List[Any]]:
    rows: List[List[Any]] = []
    item = spts.get("item")
    if not item:
        return rows
    for agi, group in enumerate(item.get("actionGroup") or []):
        if not group:
            continue
        for slot, field in ((1, "ite_atk1"), (2, "ite_atk2")):
            index = group.get(field)
            if index is None or int(index) < 0:
                continue
            index_i = int(index)
            attack = attacks[index_i] if 0 <= index_i < len(attacks) else {}
            effect = attack.get("effect")
            rows.append(
                [
                    num(agi),
                    group.get("name") or "",
                    num(group.get("type")),
                    hfdata.ITEM_TYPE_NAMES.get(int(group.get("type") or 0), ""),
                    num(group.get("ite_weight")),
                    num(group.get("ite_dura")),
                    num(slot),
                    num(index_i),
                    attack.get("name") or "",
                    num(attack.get("hp")),
                    num(attack.get("brk")),
                    num(attack.get("stun")),
                    num(attack.get("fall")),
                    num(attack.get("dizzy")),
                    num(attack.get("vx")),
                    num(attack.get("vy")),
                    num(attack.get("vz")),
                    num(effect),
                    hfdata.EFFECT_NAMES.get(int(effect), "") if effect is not None else "",
                    num(attack.get("type")),
                    group.get("ite_atkName%d" % slot) or "",
                ]
            )
    return rows


DAMAGE_HEADER = [
    "agi",
    "item_name",
    "item_type",
    "item_type_name",
    "ite_weight",
    "ite_dura",
    "slot",
    "attack_index",
    "attack_name",
    "hp",
    "brk",
    "stun",
    "fall",
    "dizzy",
    "vx",
    "vy",
    "vz",
    "effect",
    "effect_name",
    "attack_type",
    "attack_name_declared",
]


# --------------------------------------------------------------------- asset index


ASSET_ROLES = {
    "swf": "game-swf",
    "data": "hfw-data",
    "images": "image-asset",
    "sounds": "sound-asset",
    "stages": "stage-asset",
}


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_asset_index(root: Path) -> List[List[Any]]:
    rows: List[List[Any]] = []
    extracted = hfdata.extracted_dir(root)
    roots = [extracted / "hf-pc", extracted / "hfx"]
    doc_dir = PHASE1 / "documentation"
    if doc_dir.is_dir():
        roots.append(doc_dir)

    for base in roots:
        if not base.is_dir():
            continue
        origin = base.name
        for path in sorted(p for p in base.rglob("*") if p.is_file()):
            rel_parts = path.relative_to(base).parts
            if origin in ("hf-pc", "hfx") and len(rel_parts) >= 2:
                kind = rel_parts[0]
                if kind == "swf" and rel_parts[-1].lower().endswith(".swf"):
                    role = "game-swf" if origin == "hf-pc" else "hfx-swf"
                elif kind == "data":
                    role = "hfw-data" if origin == "hf-pc" else "hfx-data"
                else:
                    role = ASSET_ROLES.get(kind, kind)
            elif origin == "documentation":
                role = "historical-doc"
            else:
                role = origin
            container = ""
            if path.name.lower().endswith(".zip"):
                container = hfdata.zip_class_name(path.name)
            rows.append(
                [
                    str(path.relative_to(root)),
                    origin,
                    role,
                    num(path.stat().st_size),
                    sha256_of(path),
                    container,
                ]
            )
    rows.sort(key=lambda row: row[0])
    return rows


ASSET_HEADER = ["path", "origin", "role", "bytes", "sha256", "container_class"]


# --------------------------------------------------------------------------- main


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=SCRIPTS.parents[3],
        help="repository root (defaults to three levels above this script)",
    )
    parser.add_argument(
        "--only",
        choices=("taxonomy", "matrix", "damage", "assets", "all"),
        default="all",
    )
    args = parser.parse_args(argv)
    root = args.root.resolve()

    written: List[str] = []
    want = args.only == "all"

    if want or args.only in ("taxonomy", "matrix", "damage"):
        spts = hfdata.load_all_spts(hfdata.data_dir(root))
        if not spts:
            raise SystemExit(f"no Spt archives under {hfdata.data_dir(root)}")
        if want or args.only == "taxonomy":
            rows = build_object_taxonomy(spts)
            written.append(f"object-taxonomy.csv ({write_csv(ANALYSIS / 'object-taxonomy.csv', TAXONOMY_HEADER, rows)} rows)")
        if want or args.only == "matrix":
            rows = build_character_matrix(spts)
            written.append(f"character-object-matrix.csv ({write_csv(ANALYSIS / 'character-object-matrix.csv', CHARACTER_HEADER, rows)} rows)")
        if want or args.only == "damage":
            attacks = hfdata.load_attacks(hfdata.data_dir(root))
            rows = build_damage_values(spts, attacks)
            written.append(f"object-damage-values.csv ({write_csv(ANALYSIS / 'object-damage-values.csv', DAMAGE_HEADER, rows)} rows)")

    if want or args.only == "assets":
        rows = build_asset_index(root)
        written.append(f"asset-index.csv ({write_csv(ANALYSIS / 'asset-index.csv', ASSET_HEADER, rows)} rows)")

    for line in written:
        print("wrote", line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
