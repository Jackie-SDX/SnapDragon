#!/usr/bin/env python3
"""Rebuild playable/non-playable character equivalence classes (Phase 3.1).

Inputs (reproducible):
  1. ``Global.charListOrder`` from decompiled ``Data/Global.as`` when present,
     otherwise the pinned roster string below (identical to source line 69).
  2. ``phase-2/analysis/character-object-matrix.csv`` (38 sprite definitions).

Signature columns are exactly the capability fields used by the project
(see SIG_COLS). Membership is never inferred from display names or prior
CSV group labels.

Outputs:
  ``phase-3/character-equivalence-coverage.csv``

Exit codes:
  0 success · 2 validation failure (roster/class invariant broken)
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Tuple

# Pinned from Data/Global.as:69 (FFDec 26.6.0 export, Phase 2 payload).
PINNED_CHAR_LIST_ORDER = [
    "lucas", "drew", "shawn", "jenny", "jason", "gordon", "taylor", "legge",
    "eason", "vivian", "yaga", "leo", "giggs", "titto", "sinan", "iczzy",
    "heater", "raye", "eason0", "livermore",
]

SIG_COLS = [
    "cat_group", "hea_group", "hea_picked_item", "rid_group", "basic_catch_agi",
    "pick_item_action", "rotate_nor", "rotate_cat", "rotate_heA",
    "guard_in_heavy", "hea_picked_item_action", "hea_forward_attack",
    "hea_attack1", "hea_rotate_end", "throw_slots", "throw_action_names",
]

COVERAGE_HEADER = [
    "class_id", "domain", "playability", "defining_signature", "signature_source",
    "n_total", "n_playable", "n_nonplayable", "members_playable",
    "members_nonplayable", "exceptions", "representative", "why_this_sample",
    "difference_kind", "runtime_verifiable_claims", "static_only_claims", "notes",
]

# Stable class IDs retained from Phase 3 where the class still exists.
# EC-07 is reassigned from the old z_wrestler duplicate to the missing
# sinan/vivian playable class (Phase 3.1 correction).
PLAYABLE_CLASS_ORDER = [
    "lucas",   # EC-01
    "eason",   # EC-02
    "gordon",  # EC-03
    "raye",    # EC-04
    "legge",   # EC-05
    "drew",    # EC-06
    "sinan",   # EC-07 (new; was incorrectly EC-07/EC-12 z_wrestler)
]
NONPLAY_ONLY_ORDER = [
    "z_sickle01",  # EC-08
    "kids",        # EC-09
    "z_infantry01",  # EC-10 (projectile NPC class rep)
    "z_swordsman01",  # EC-11 (rider NPC class rep)
    "z_wrestler",  # EC-12 (single non-playable class; was duplicated)
]


class EquivalenceError(Exception):
    """Raised when roster/class invariants fail."""


def repo_root() -> Path:
    return Path(__file__).resolve().parents[4]


def phase3_dir() -> Path:
    return Path(__file__).resolve().parents[1]


def parse_char_list_order(global_as: Path) -> List[str]:
    text = global_as.read_text(encoding="utf-8", errors="replace")
    m = re.search(
        r"charListOrder\s*:\s*Array\s*=\s*\[([^\]]*)\]",
        text,
    )
    if not m:
        raise EquivalenceError(f"charListOrder not found in {global_as}")
    names = re.findall(r'"([^"]+)"', m.group(1))
    if not names:
        raise EquivalenceError(f"charListOrder empty in {global_as}")
    return names


def load_roster(root: Path) -> Tuple[List[str], str]:
    candidates = [
        root / "research/hf-objects/phase-2/decompilation/exports/pc/scripts/Data/Global.as",
        root / "research/hf-objects/phase-2/decompilation/exports/pc/Data/Global.as",
    ]
    # Also accept a Phase 2 payload extract under /tmp/opencode if present.
    candidates.append(
        Path("/tmp/opencode/hf-objects-phase2/decompiled/scripts/Data/Global.as")
    )
    for path in candidates:
        if path.is_file():
            return parse_char_list_order(path), str(path)
    return list(PINNED_CHAR_LIST_ORDER), "pinned Data/Global.as:69 (source not on disk)"


def load_matrix(path: Path) -> List[Dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        raise EquivalenceError(f"empty matrix: {path}")
    return rows


def signature(row: Dict[str, str]) -> Tuple[Tuple[str, str], ...]:
    return tuple((c, row.get(c, "") or "") for c in SIG_COLS)


def signature_str(sig: Sequence[Tuple[str, str]]) -> str:
    parts = []
    for key, val in sig:
        parts.append(f"{key}={val}" if val != "" else f"{key}=")
    return "; ".join(parts)


def classify(
    rows: List[Dict[str, str]], roster: Sequence[str]
) -> Tuple[List[dict], List[dict]]:
    """Return (playable_classes, nonplayable_only_classes)."""
    roster_set = set(roster)
    if len(roster) != len(roster_set):
        raise EquivalenceError("duplicate names in charListOrder")

    by_id = {r["spt_id"]: r for r in rows}
    missing = [n for n in roster if n not in by_id]
    if missing:
        raise EquivalenceError(f"roster members missing from matrix: {missing}")

    grouped: Dict[Tuple[Tuple[str, str], ...], Dict[str, List[str]]] = defaultdict(
        lambda: {"playable": [], "nonplayable": []}
    )
    for r in rows:
        sid = r["spt_id"]
        bucket = "playable" if sid in roster_set else "nonplayable"
        grouped[signature(r)][bucket].append(sid)

    playable_classes: List[dict] = []
    nonplay_only: List[dict] = []
    for sig, buckets in grouped.items():
        play = sorted(buckets["playable"])
        non = sorted(buckets["nonplayable"])
        entry = {"sig": sig, "playable": play, "nonplayable": non}
        if play:
            playable_classes.append(entry)
        else:
            nonplay_only.append(entry)

    # Order playable by canonical representative seed order, then name.
    def play_sort_key(entry: dict) -> Tuple[int, int, str]:
        rep_seed = entry["playable"][0]
        # Prefer first roster order match among members for stable rep choice.
        roster_rank = min(roster.index(m) for m in entry["playable"])
        try:
            order_rank = PLAYABLE_CLASS_ORDER.index(
                _canonical_rep(entry["playable"], roster)
            )
        except ValueError:
            order_rank = 99
        return (order_rank, roster_rank, rep_seed)

    def _canonical_rep(members: Sequence[str], roster: Sequence[str]) -> str:
        # Prefer PLAYABLE_CLASS_ORDER seed if present, else first roster name.
        for seed in PLAYABLE_CLASS_ORDER:
            if seed in members:
                return seed
        return min(members, key=lambda m: roster.index(m))

    playable_classes.sort(key=play_sort_key)

    def non_sort_key(entry: dict) -> Tuple[int, str]:
        members = entry["nonplayable"]
        ranks = [
            NONPLAY_ONLY_ORDER.index(m)
            for m in members
            if m in NONPLAY_ONLY_ORDER
        ]
        if ranks:
            return (min(ranks), members[0])
        return (99, members[0])

    nonplay_only.sort(key=non_sort_key)

    # Assign IDs: playable EC-01..EC-07, non-playable-only EC-08..EC-12
    # ordered by NONPLAY_ONLY_ORDER seed membership.
    if len(playable_classes) != 7:
        raise EquivalenceError(
            f"expected 7 playable classes, got {len(playable_classes)}: "
            f"{[c['playable'] for c in playable_classes]}"
        )
    for i, entry in enumerate(playable_classes, start=1):
        entry["class_id"] = f"EC-{i:02d}"
        entry["domain"] = "playable-character"
        entry["playability"] = "playable"
        entry["representative"] = _canonical_rep(entry["playable"], roster)

    if len(nonplay_only) != 5:
        raise EquivalenceError(
            f"expected 5 non-playable-only classes, got {len(nonplay_only)}: "
            f"{[c['nonplayable'] for c in nonplay_only]}"
        )
    # Force EC-08..EC-12 by seed order, not by alphabetical first-member.
    by_seed: Dict[str, dict] = {}
    for entry in nonplay_only:
        for seed in NONPLAY_ONLY_ORDER:
            if seed in entry["nonplayable"]:
                by_seed[seed] = entry
                break
    missing_seeds = [s for s in NONPLAY_ONLY_ORDER if s not in by_seed]
    if missing_seeds:
        raise EquivalenceError(
            f"non-playable classes missing seeds {missing_seeds}; got "
            f"{[c['nonplayable'] for c in nonplay_only]}"
        )
    ordered_non = [by_seed[s] for s in NONPLAY_ONLY_ORDER]
    nonplay_only[:] = ordered_non
    for i, entry in enumerate(nonplay_only, start=8):
        entry["class_id"] = f"EC-{i:02d}"
        entry["domain"] = "nonplayable-sprite"
        entry["playability"] = "non-playable"
        # Prefer seed as representative when present (stable, documented).
        seed = NONPLAY_ONLY_ORDER[i - 8]
        entry["representative"] = seed

    return playable_classes, nonplay_only


def validate(
    roster: Sequence[str],
    playable_classes: List[dict],
    nonplay_only: List[dict],
    matrix_rows: List[Dict[str, str]],
) -> None:
    roster_set = set(roster)
    seen_play: List[str] = []
    for entry in playable_classes:
        seen_play.extend(entry["playable"])
        if entry["representative"] not in entry["playable"]:
            raise EquivalenceError(
                f"{entry['class_id']}: representative {entry['representative']} "
                f"not in members {entry['playable']}"
            )
        if entry["representative"] not in roster_set:
            raise EquivalenceError(
                f"{entry['class_id']}: representative is not playable"
            )
        for m in entry["nonplayable"]:
            if m in roster_set:
                raise EquivalenceError(
                    f"{entry['class_id']}: playable {m} listed as non-playable"
                )

    if sorted(seen_play) != sorted(roster):
        raise EquivalenceError(
            "playable coverage mismatch: "
            f"missing={sorted(set(roster) - set(seen_play))} "
            f"extra={sorted(set(seen_play) - set(roster))} "
            f"dups={[m for m in seen_play if seen_play.count(m) > 1]}"
        )
    if len(seen_play) != len(set(seen_play)):
        raise EquivalenceError("duplicate playable member across classes")

    seen_non: List[str] = []
    for entry in nonplay_only:
        if entry["playable"]:
            raise EquivalenceError(
                f"{entry['class_id']}: non-playable-only class has playable members"
            )
        seen_non.extend(entry["nonplayable"])
        if entry["representative"] not in entry["nonplayable"]:
            raise EquivalenceError(
                f"{entry['class_id']}: representative not in non-playable members"
            )
        if entry["representative"] in roster_set:
            raise EquivalenceError(
                f"{entry['class_id']}: representative is playable"
            )

    # Every non-playable sprite appears exactly once (in shared or exclusive class)
    matrix_ids = {r["spt_id"] for r in matrix_rows}
    non_matrix = sorted(matrix_ids - roster_set)
    accounted = set(seen_non)
    for entry in playable_classes:
        accounted.update(entry["nonplayable"])
    if accounted != set(non_matrix):
        raise EquivalenceError(
            f"non-playable accounting mismatch: "
            f"missing={sorted(set(non_matrix) - accounted)} "
            f"extra={sorted(accounted - set(non_matrix))}"
        )
    # No sprite may appear in two exclusive non-play classes
    if len(seen_non) != len(set(seen_non)):
        raise EquivalenceError(
            f"duplicate non-playable across exclusive classes: "
            f"{[m for m in seen_non if seen_non.count(m) > 1]}"
        )
    # z_wrestler exactly once overall
    zw_count = sum(
        1
        for entry in playable_classes + nonplay_only
        for m in list(entry["playable"]) + list(entry["nonplayable"])
        if m == "z_wrestler"
    )
    if zw_count != 1:
        raise EquivalenceError(f"z_wrestler appears {zw_count} times, expected 1")

    if len(matrix_ids) != 38:
        raise EquivalenceError(f"expected 38 matrix rows, got {len(matrix_ids)}")
    if len(roster) != 20:
        raise EquivalenceError(f"expected 20 playable, got {len(roster)}")


def difference_kind(entry: dict) -> str:
    """Classify whether the class split needs its own runtime sample."""
    if entry["playability"] != "playable":
        return "non-playable-only; no runtime sample required through normal play"
    # Singleton whirlwind is always distinct.
    if entry["representative"] == "drew":
        return "genuinely distinct interaction path (whirlwind/rotate)"
    members = entry["playable"]
    if len(members) >= 9:
        return (
            "modal path; throw_slots is uniform within class "
            "(data-level across other classes only when action-name set identical)"
        )
    # Inspect signature for path-level fields
    sig = dict(entry["sig"])
    notes = []
    if sig.get("hea_picked_item_action") == "_HEA_PICKED_ITEM":
        notes.append("alternate authored pickup pose (_HEA_PICKED_ITEM)")
    if "ROTATE_END" in (sig.get("throw_action_names") or ""):
        notes.append("ROTATE_END throw-frame release set")
    if "_RID_CATCH_FORWARD_ATTACK" in (sig.get("throw_action_names") or ""):
        notes.append("mounted catch-throw release (_rid)")
    if sig.get("hea_forward_attack") == "_HEA_FORWARD_ATTACK":
        notes.append("heavy-group forward-attack release name")
    if sig.get("throw_action_names", "").find("_CAT_ATTACK1") >= 0 and (
        "_CAT_JUMP_ATTACK" not in sig.get("throw_action_names", "")
    ):
        notes.append("reduced throw action-name set (no _CAT_JUMP_ATTACK)")
    if notes:
        return "genuinely distinct interaction path: " + "; ".join(notes)
    return "data-level / per-character parameter difference only"


def why_representative(entry: dict) -> str:
    if entry["playability"] != "playable":
        return (
            f"Non-playable class ({entry['representative']}); kept separate so "
            "sprite definitions are never counted as roster members."
        )
    rep = entry["representative"]
    n = len(entry["playable"])
    if rep == "drew":
        return (
            "Sole member; only sprite defining _rotate in agi=_cat/_hea. "
            "Covers the whirlwind path by definition."
        )
    if n >= 9:
        return (
            "Largest playable class; modal pickup → _hea hold → cat/hea "
            "forward+jump throw. One run on lucas covers the shared code path "
            "(World.effectPick → SetA at World.as:6692; ObjH.PosItem release "
            "at ObjH.as:7819) for all members."
        )
    if rep == "eason":
        return (
            "Only playable class whose throw set adds "
            "_RID_CATCH_FORWARD_ATTACK; exercises the mount-stance release "
            "branch the modal class cannot reach."
        )
    if rep == "gordon":
        return (
            "Authored pickup pose _HEA_PICKED_ITEM plus ROTATE_END throw "
            "frames; distinct frame path from the modal _HEA_JUMP_LAND class."
        )
    if rep == "sinan":
        return (
            "Same pickup pose as gordon (_HEA_PICKED_ITEM) but without "
            "ROTATE_END throw frames and throw_slots=30; covers the "
            "sinan/vivian class omitted from the original Phase 3 CSV."
        )
    if rep == "raye":
        return (
            "Only playable class using _HEA_FORWARD_ATTACK and "
            "_CAT_ATTACK_LAND throw slots; heavy-group release path."
        )
    if rep == "legge":
        return (
            "Smallest throw action-name set among playables (no "
            "_CAT_JUMP_ATTACK); lower bound of the standard hold/throw path."
        )
    return f"Representative of {n} member(s)."


def runtime_claims(entry: dict) -> str:
    if entry["playability"] != "playable":
        return "none - not reachable in normal play"
    claims = {
        "drew": (
            "whirlwind entry/rotation MP (positive −20 MP still "
            "RUNTIME-ATTEMPTED); held-object spin; caught-opponent spin"
        ),
        "lucas": (
            "pickup pose, hold anchor, frame-timed release, guard 10% on "
            "incoming hits"
        ),
        "eason": "mounted throw release reachable from _rid",
        "gordon": "alternate pickup pose; ROTATE_END release set",
        "sinan": (
            "alternate pickup pose without ROTATE_END throw frames "
            "(Phase 3.1 restored class)"
        ),
        "raye": "heavy-group forward-attack release; _CAT_ATTACK_LAND slots",
        "legge": "reduced throw-slot set behaves as authored",
    }
    return claims.get(entry["representative"], "object-interaction path")


def static_claims(entry: dict) -> str:
    if entry["playability"] != "playable":
        return "heavy-only / no-pickup / soldier behaviour (static only)"
    if entry["representative"] == "drew":
        return (
            "exact integer MP from bar pixels alone; entry route with neither "
            "cat nor ite (VT-12)"
        )
    if entry["representative"] == "lucas":
        return "per-character numeric damage differences (data-only)"
    return "per-character numeric damage (data-only)"


def build_rows(
    playable_classes: List[dict], nonplay_only: List[dict]
) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    for entry in playable_classes + nonplay_only:
        sig = entry["sig"]
        play = entry["playable"]
        non = entry["nonplayable"]
        exceptions = []
        if non:
            exceptions.append(
                "non-playable sharing signature: " + ", ".join(non)
            )
        if not play:
            exceptions.append("non-playable-only class")
        if entry["representative"] == "z_wrestler":
            exceptions.append(
                "single non-playable class (Phase 3.1: no longer duplicated "
                "across EC-07/EC-12)"
            )
        if entry["class_id"] == "EC-07":
            exceptions.append(
                "Phase 3.1: replaced prior z_wrestler duplicate; "
                "sinan+vivian restored to playable coverage"
            )
        out.append(
            {
                "class_id": entry["class_id"],
                "domain": entry["domain"],
                "playability": entry["playability"],
                "defining_signature": signature_str(sig),
                "signature_source": "character-object-matrix.csv + charListOrder",
                "n_total": str(len(play) + len(non)),
                "n_playable": str(len(play)),
                "n_nonplayable": str(len(non)),
                "members_playable": ", ".join(play) if play else "-",
                "members_nonplayable": ", ".join(non) if non else "-",
                "exceptions": "; ".join(exceptions) if exceptions else "none",
                "representative": entry["representative"],
                "why_this_sample": why_representative(entry),
                "difference_kind": difference_kind(entry),
                "runtime_verifiable_claims": runtime_claims(entry),
                "static_only_claims": static_claims(entry),
                "notes": _notes(entry),
            }
        )
    return out


def _notes(entry: dict) -> str:
    if entry["class_id"] == "EC-01":
        return (
            "Modal class; lucas2/model0 are non-selectable duplicates of the "
            "same signature and must not be counted as playable."
        )
    if entry["class_id"] == "EC-07":
        return (
            "Phase 3.1 correction: original Phase 3 CSV omitted sinan and "
            "vivian entirely (no class). Restored as EC-07."
        )
    if entry["class_id"] == "EC-12":
        return (
            "Phase 3.1 correction: z_wrestler previously appeared as "
            "playable in both EC-07 and EC-12. Now a single non-playable "
            "class (n_playable=0)."
        )
    if entry["class_id"] == "EC-05":
        return (
            "throw_action_names=_CAT_ATTACK1;_CAT_FORWARD_ATTACK;_HEA_ATTACK1 "
            "(no _CAT_JUMP_ATTACK); throw_slots=16"
        )
    if entry["playability"] == "non-playable":
        return "Not in Global.charListOrder; excluded from playable counts."
    return ""


def write_csv(path: Path, rows: List[Dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COVERAGE_HEADER, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def summary_text(
    roster: Sequence[str],
    playable_classes: List[dict],
    nonplay_only: List[dict],
    roster_source: str,
) -> str:
    lines = [
        f"roster_source={roster_source}",
        f"roster_n={len(roster)}",
        f"playable_classes={len(playable_classes)}",
        f"nonplayable_only_classes={len(nonplay_only)}",
        "playable_members="
        + ",".join(
            m for entry in playable_classes for m in entry["playable"]
        ),
        "reps="
        + ",".join(entry["representative"] for entry in playable_classes),
    ]
    for entry in playable_classes:
        lines.append(
            f"  {entry['class_id']} n={len(entry['playable'])} "
            f"rep={entry['representative']} "
            f"members={','.join(entry['playable'])}"
        )
    for entry in nonplay_only:
        lines.append(
            f"  {entry['class_id']} n={len(entry['nonplayable'])} "
            f"rep={entry['representative']} "
            f"members={','.join(entry['nonplayable'])}"
        )
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="repository root (default: inferred from script location)",
    )
    parser.add_argument(
        "--matrix",
        type=Path,
        default=None,
        help="path to character-object-matrix.csv",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="output coverage CSV path",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="validate only; do not write CSV (exit 2 on failure)",
    )
    args = parser.parse_args(argv)

    root = args.root or repo_root()
    matrix_path = args.matrix or (
        root / "research/hf-objects/phase-2/analysis/character-object-matrix.csv"
    )
    out_path = args.out or (phase3_dir() / "character-equivalence-coverage.csv")

    try:
        roster, roster_src = load_roster(root)
        rows = load_matrix(matrix_path)
        playable, nonplay_only = classify(rows, roster)
        validate(roster, playable, nonplay_only, rows)
        summary = summary_text(roster, playable, nonplay_only, roster_src)
        if args.check:
            print(summary)
            print("CHECK OK")
            return 0
        csv_rows = build_rows(playable, nonplay_only)
        write_csv(out_path, csv_rows)
        print(summary)
        print(f"wrote {out_path} ({len(csv_rows)} classes)")
        return 0
    except EquivalenceError as exc:
        print(f"VALIDATION FAILED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
