"""Readers for the HF PC v0.7+ HFW data archives and decompiled AS3 sources.

The HFW zips each hold one or more JSON members whose payload is an HFW
object graph.  Arrays are encoded as a dict carrying ``HFW_ArrayLenXXX``
plus stringified indices; class instances carry ``HFW_classNameXXX``.
"""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional, Tuple

ARRAY_LEN_KEY = "HFW_ArrayLenXXX"
CLASS_NAME_KEY = "HFW_classNameXXX"
# HFX (Hero Fighter X) ships the same object graphs through an older AMF
# export: the class tag rides alongside the fields instead of standing alone.
CLASS_NAME_KEYS = (
    CLASS_NAME_KEY,
    "__AMF3_OBJECT_CLASSNAME__",
    "__AMF0_OBJECT_CLASSNAME__",
)
CLASS_FIELD = "__class__"

# Data/Attack.as — Attack.effect enum
EFFECT_NAMES: Dict[int, str] = {
    0: "effectNormal",
    1: "effectAttackToCatch",
    2: "effectCatch",
    3: "effectRide",
    4: "effectCanBePicked",
    5: "effectPick",
    6: "effectCanBeStanded",
    7: "effectAttackItemOnly",
    8: "effectAttackNonBlastOnly",
    9: "effectSinanCircle",
    100: "effectHeal",
    200: "effectBeHired",
}

# Game/C.as — ObjI.ite_type constants
ITEM_TYPE_NAMES: Dict[int, str] = {
    202: "_itemType_heavy",
    203: "_itemType_column",
    204: "_itemType_potion",
    220: "_itemType_weapon",
    250: "_itemType_blast",
    299: "_itemType_effect",
    380: "_itemType_flag",
    400: "_itemType_castle",
    401: "_itemType_mine",
    402: "_itemType_camp",
}

# Game/C.as — agi (action group index) constants
AGI_NAMES: Dict[int, str] = {
    0: "_nor",
    1: "_gua",
    2: "_cat",
    3: "_hea",
    4: "_rid",
    5: "_rs1",
    6: "_rs2",
    7: "_exA",
    8: "_exB",
    9: "_exC",
}

# Data/Spt.as — Spt.type constants
SPT_TYPE_NAMES: Dict[int, str] = {
    1: "HUMAN",
    2: "OBJBG",
    101: "EFFECT",
    201: "ITEM",
    401: "HORSE",
}

# Game/C.as — ObjI state constants used by AssignFunc
OBJI_STATE_NAMES: Dict[int, str] = {
    0: "_ground",
    1: "_drop",
    2: "_sky",
    3: "_throw",
    4: "_held",
    5: "_45",
    6: "_90",
}

# Game/C.as — ati (action type index) constants
ATI_NAMES: Dict[int, str] = {
    0: "_basic",
    1: "_hurt",
    2: "_attack",
    3: "_custom",
}

# Game/C.as — selected ai (action index) constants
AI_NAMES: Dict[int, str] = {
    0: "_stand",
    4: "_run",
    17: "_rotate",
    24: "_rotate_end",
    26: "_basic_guard",
    27: "_basic_catch",
    28: "_pick_item",
    29: "_picked_item",
    30: "_kneel",
}

# Short-hand indices used by the analysis scripts.
AGI_NOR, AGI_GUA, AGI_CAT, AGI_HEA, AGI_RID = 0, 1, 2, 3, 4
ATI_BASIC, ATI_HURT, ATI_ATTACK, ATI_CUSTOM = 0, 1, 2, 3
AI_PICK_ITEM, AI_PICKED_ITEM = 28, 29
AI_ROTATE, AI_ROTATE_END = 17, 24
AI_BASIC_GUARD = 26


def _strip_class_tag(obj: Dict[str, Any]) -> Any:
    """Normalise a class tag into ``__class__``.

    HFW writes a standalone ``{"HFW_classNameXXX": "Data.X"}`` placeholder for
    an object reference; HFX writes ``__AMF*_OBJECT_CLASSNAME__`` next to the
    real fields.  Both collapse to ``__class__`` (or ``None`` when it is the
    only member) so downstream readers see one shape.
    """
    tag = next((key for key in CLASS_NAME_KEYS if key in obj), None)
    rest = {
        key: hfw_norm(value) for key, value in obj.items() if key != tag
    }
    if tag is None:
        return rest
    if not rest:
        return None
    return {CLASS_FIELD: obj[tag], **rest}


def hfw_norm(obj: Any) -> Any:
    """Normalise a decoded HFW/HFX JSON document into plain Python structures."""
    if isinstance(obj, dict):
        if ARRAY_LEN_KEY in obj:
            # Sparse arrays omit null slots entirely (e.g. Frame.lmat), so a
            # missing index is a null element rather than an error.
            length = int(obj[ARRAY_LEN_KEY])
            return [
                hfw_norm(obj[str(i)]) if str(i) in obj else None
                for i in range(length)
            ]
        return _strip_class_tag(obj)
    if isinstance(obj, list):
        return [hfw_norm(value) for value in obj]
    return obj


def decode_json_bytes(raw: bytes) -> Any:
    text = raw.decode("utf-8")
    return hfw_norm(json.loads(text))


def open_zip(path: Path) -> zipfile.ZipFile:
    return zipfile.ZipFile(path)


def read_json_members(path: Path) -> Iterator[Tuple[str, Any]]:
    """Yield ``(member_name, decoded)`` for every JSON member of an HFW zip."""
    with open_zip(path) as archive:
        for name in sorted(archive.namelist()):
            if not name.lower().endswith(".json"):
                continue
            yield name, decode_json_bytes(archive.read(name))


def read_first_json(path: Path) -> Tuple[str, Any]:
    for name, doc in read_json_members(path):
        return name, doc
    raise ValueError(f"no JSON member in {path}")


def data_dir(root: Path) -> Path:
    return root / "research" / "hf-objects" / "phase-1" / "extracted" / "hf-pc" / "data"


def hfx_data_dir(root: Path) -> Path:
    return root / "research" / "hf-objects" / "phase-1" / "extracted" / "hfx" / "data"


def extracted_dir(root: Path) -> Path:
    return root / "research" / "hf-objects" / "phase-1" / "extracted"


def scripts_dir(root: Path) -> Path:
    return (
        root
        / "research"
        / "hf-objects"
        / "phase-2"
        / "decompilation"
        / "exports"
        / "pc"
        / "scripts"
    )


def list_data_zips(data: Path) -> List[Path]:
    return sorted(data.glob("*.zip"))


def zip_class_name(zip_name: str) -> str:
    """``185 - Data.Global_itemSpt.zip`` -> ``Data.Global_itemSpt``."""
    stem = Path(zip_name).stem
    if " - " in stem:
        return stem.split(" - ", 1)[1]
    return stem


def load_spt_zip(path: Path) -> Dict[str, Any]:
    """Return the ``Data.Spt`` record held by an ``*Spt.zip`` archive.

    HFW wraps the record in ``{"Data.Spt": {...}}``; HFX stores the bare
    record (tagged ``__class__ = Data.Spt``) under an arbitrary member name.
    """
    _, doc = read_first_json(path)
    if not isinstance(doc, dict):
        raise ValueError(f"{path} does not contain Data.Spt")
    if "Data.Spt" in doc:
        return doc["Data.Spt"]
    if doc.get(CLASS_FIELD) == "Data.Spt" or (
        "actionGroup" in doc and "id" in doc and "action" in doc
    ):
        return doc
    raise ValueError(f"{path} does not contain Data.Spt")


def load_all_spts(data: Path) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for path in list_data_zips(data):
        if not path.name.endswith("Spt.zip"):
            continue
        try:
            spt = load_spt_zip(path)
        except ValueError:
            continue
        spt_id = spt.get("id")
        if isinstance(spt_id, str) and spt_id:
            out[spt_id] = spt
    return out


def _attack_record(doc: Any) -> Optional[Dict[str, Any]]:
    """Pull the ``Data.Attack`` payload out of either export shape."""
    if not isinstance(doc, dict):
        return None
    if "Data.Attack" in doc and isinstance(doc["Data.Attack"], dict):
        return doc["Data.Attack"]
    if doc.get(CLASS_FIELD) == "Data.Attack" and "hp" in doc:
        return doc
    return None


def load_attacks(data: Path) -> List[Dict[str, Any]]:
    """Load the flat ``Global.attack`` table in ``Attack_N`` index order."""
    target = None
    for path in list_data_zips(data):
        if path.name.endswith("globalDat.zip"):
            target = path
            break
    if target is None:
        raise FileNotFoundError("globalDat.zip not found")

    attacks: Dict[int, Dict[str, Any]] = {}
    with open_zip(target) as archive:
        for name in archive.namelist():
            match = re.fullmatch(r"Attack_(\d+)\.json", name)
            if not match:
                continue
            index = int(match.group(1))
            record = _attack_record(decode_json_bytes(archive.read(name)))
            if isinstance(record, dict):
                attacks[index] = record
    if not attacks:
        raise ValueError("no Data.Attack members found")
    highest = max(attacks)
    return [attacks.get(i, {"name": None}) for i in range(highest + 1)]


def action_group_by_agi(spt: Dict[str, Any], agi: int) -> Optional[Dict[str, Any]]:
    groups = spt.get("actionGroup") or []
    if 0 <= agi < len(groups):
        return groups[agi]
    return None


def resolve_action(
    spt: Dict[str, Any], agi: int, ati: int, ai: int
) -> Optional[Dict[str, Any]]:
    """Resolve ``spt.actionGroup[agi].actionIndex[ati][ai]`` to a ``Data.Action``.

    The HFW export leaves ``ActionGroup.action`` null and stores the pointer
    as an index into the sprite-wide ``spt.action`` table; ``-1`` means the
    slot is undefined for that sprite.
    """
    group = action_group_by_agi(spt, agi)
    if not group:
        return None
    index_rows = group.get("actionIndex") or []
    if not (0 <= ati < len(index_rows)):
        return None
    row = index_rows[ati]
    if not row or not (0 <= ai < len(row)):
        return None
    pointer = row[ai]
    if pointer is None or int(pointer) < 0:
        return None
    actions = spt.get("action") or []
    index = int(pointer)
    if not (0 <= index < len(actions)):
        return None
    return actions[index]


def resolve_frame(
    spt: Dict[str, Any], action: Optional[Dict[str, Any]]
) -> Optional[Dict[str, Any]]:
    """Resolve ``Action.frameIndex`` against the sprite-wide ``spt.frame`` table."""
    if not action:
        return None
    pointer = action.get("frameIndex")
    if pointer is None or int(pointer) < 0:
        return None
    frames = spt.get("frame") or []
    index = int(pointer)
    if not (0 <= index < len(frames)):
        return None
    return frames[index]


def action_frame_sequence(
    spt: Dict[str, Any], action: Optional[Dict[str, Any]], limit: int = 4096
) -> List[Dict[str, Any]]:
    """Frames belonging to an action.

    ``ObjI.Run``/``ObjH.Run`` advance ``fi`` through the sprite-wide frame
    table until a frame marked ``last`` is reached, so an action spans the
    consecutive ``spt.frame`` entries starting at ``Action.frameIndex``.
    """
    start = action.get("frameIndex") if action else None
    if start is None or int(start) < 0:
        return []
    frames = spt.get("frame") or []
    index = int(start)
    out: List[Dict[str, Any]] = []
    while 0 <= index < len(frames) and len(out) < limit:
        frame = frames[index]
        if not isinstance(frame, dict):
            break
        out.append(frame)
        if frame.get("last"):
            break
        index += 1
    return out


def action_frames(
    spt: Dict[str, Any], agi: int, ati: int, ai: int
) -> List[Dict[str, Any]]:
    return action_frame_sequence(spt, resolve_action(spt, agi, ati, ai))


def frames_with_throw(frames: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Frames whose ``ite`` point carries a non-zero vy (a throw release)."""
    out = []
    for frame in frames:
        point = frame.get("ite")
        if isinstance(point, dict) and float(point.get("vy") or 0) != 0.0:
            out.append(frame)
    return out


def action_exists(spt: Dict[str, Any], agi: int, ati: int, ai: int) -> bool:
    return resolve_action(spt, agi, ati, ai) is not None


# ---------------------------------------------------------------- source scan

CLASS_RE = re.compile(
    r"^\s*(?:public\s+)?(?:final\s+)?(?:dynamic\s+)?class\s+(\w+)"
    r"(?:\s+extends\s+([\w.]+))?(?:\s+implements\s+([\w.,\s]+))?"
)
PACKAGE_RE = re.compile(r"^\s*package\s+([\w.]*)")
FUNC_RE = re.compile(
    r"^\s*(?:(?:public|private|protected|override|static|final|native)\s+)*"
    r"function\s+(?:get\s+|set\s+)?(\w+)\s*\("
)
FIELD_RE = re.compile(
    r"^\s*(?:(?:public|private|protected|static|final)\s+)*"
    r"(?:var|const)\s+(\w+)\s*(?::\s*[\w.<>,\[\]\s]+)?"
)


def parse_source(path: Path) -> Dict[str, Any]:
    """Parse one decompiled ``.as`` file into class/method/field records."""
    package = ""
    class_name = None
    superclass: Optional[str] = None
    methods: List[Dict[str, Any]] = []
    fields: List[Dict[str, Any]] = []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()

    for lineno, line in enumerate(lines, start=1):
        pkg_match = PACKAGE_RE.match(line)
        if pkg_match and package == "" and class_name is None:
            package = pkg_match.group(1)
            continue
        cls_match = CLASS_RE.match(line)
        if cls_match and class_name is None:
            class_name = cls_match.group(1)
            superclass = (cls_match.group(2) or "").strip() or None
            continue
        if class_name is None:
            continue
        fn_match = FUNC_RE.match(line)
        if fn_match:
            methods.append(
                {
                    "name": fn_match.group(1),
                    "line": lineno,
                    "signature": line.strip(),
                }
            )
            continue
        if re.match(r"^\s*function\s+", line):
            continue
        fld_match = FIELD_RE.match(line)
        if fld_match and "(" not in line:
            fields.append({"name": fld_match.group(1), "line": lineno})

    return {
        "package": package,
        "class": class_name,
        "superclass": superclass,
        "path": path,
        "relative": None,
        "methods": methods,
        "fields": fields,
        "lines": len(lines),
    }


def scan_sources(root: Path) -> List[Dict[str, Any]]:
    base = scripts_dir(root)
    records = []
    for path in sorted(base.rglob("*.as")):
        record = parse_source(path)
        record["relative"] = str(path.relative_to(base))
        records.append(record)
    return records


def grep_sources(root: Path, pattern: str) -> List[Tuple[str, int, str]]:
    """Return ``(relative_path, line_no, line)`` hits for a regex."""
    regex = re.compile(pattern)
    base = scripts_dir(root)
    hits: List[Tuple[str, int, str]] = []
    for path in sorted(base.rglob("*.as")):
        for lineno, line in enumerate(
            path.read_text(encoding="utf-8", errors="replace").splitlines(), start=1
        ):
            if regex.search(line):
                hits.append((str(path.relative_to(base)), lineno, line.rstrip()))
    return hits
