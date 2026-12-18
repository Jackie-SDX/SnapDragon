#!/usr/bin/env python3
"""Apply and verify the documented Game::World.hpDeducted Number candidate.

This is deliberately a trait-only patch: no method body, branch, damage
formula, healing path, or save data is edited. The original bytes must be
recoverable byte-for-byte after reversing the slot and appended zero double.
"""
from __future__ import annotations

import hashlib
import struct
from typing import Dict, List, Tuple

import abcpack

WORLD = "Game::World"
SLOT = "hpDeducted"


def _world(abc: abcpack.Abc) -> Tuple[int, object]:
    found = [
        (i, inst) for i, inst in enumerate(abc.instances)
        if abc.multiname_str(inst.v.name_index) == WORLD
    ]
    if len(found) != 1:
        raise abcpack.AbcError(f"expected one {WORLD}, found {len(found)}")
    return found[0]


def _slot(abc: abcpack.Abc, inst) -> object:
    found = [
        trait for trait in inst.v.traits
        if abc.multiname_str(trait.v.name_index) == SLOT
    ]
    if len(found) != 1:
        raise abcpack.AbcError(f"expected one {WORLD}.{SLOT}, found {len(found)}")
    return found[0]


def _multiname(abc: abcpack.Abc, name: str) -> int:
    found = [i for i in range(len(abc.multinames))
             if abc.multiname_str(i) == name]
    if len(found) != 1:
        raise abcpack.AbcError(f"expected one multiname {name}, found {len(found)}")
    return found[0]


def apply_damage_overflow_fix(abc: abcpack.Abc, original: bytes) -> Dict:
    """Mutate ``abc`` to the Number-slot candidate, with reversible evidence."""
    if abcpack.serialize(abc) != original:
        raise abcpack.AbcError("damage input ABC does not raw-round-trip")
    world_index, world = _world(abc)
    slot = _slot(abc, world)
    trait = slot.v
    int_name = _multiname(abc, "int")
    number_name = _multiname(abc, "Number")
    if not (trait.kind == 0 and trait.type_name == int_name and
            trait.vkind == 3 and trait.vindex > 0 and
            trait.vindex < len(abc.ints) and
            abc.ints[trait.vindex].v == 0):
        raise abcpack.AbcError("unexpected hpDeducted slot; expected signed int zero")

    original_fields = trait.type_name, trait.vindex, trait.vkind
    original_world_raw, original_slot_raw = world.raw, slot.raw
    original_bodies = [body.raw for body in abc.bodies]
    original_double_count = abc.counts["doubles"]
    if original_double_count != len(abc.doubles):
        raise abcpack.AbcError("unexpected double constant-pool size")

    zero = struct.pack("<d", 0.0)
    abc.doubles.append(abcpack.Entry(zero, zero))
    abc.counts["doubles"] += 1
    trait.type_name, trait.vindex, trait.vkind = (
        number_name, original_double_count, 6)
    world.raw = slot.raw = None
    updated = abcpack.serialize(abc)

    # Reparse the actual output and prove the patch's strict boundary.
    check = abcpack.parse_abc(updated)
    check_world_index, check_world = _world(check)
    check_slot = _slot(check, check_world)
    check_trait = check_slot.v
    if check_world_index != world_index:
        raise abcpack.AbcError("Game::World moved during damage patch")
    if not (check_trait.type_name == number_name and
            check_trait.vkind == 6 and
            struct.unpack("<d", check.doubles[check_trait.vindex].v)[0] == 0.0):
        raise abcpack.AbcError("emitted Number slot failed verification")
    if original_bodies != [body.raw for body in check.bodies]:
        raise abcpack.AbcError("damage patch changed an original method body")

    # Reverse the reparsed artifact, not merely our in-memory mutations.
    check_trait.type_name, check_trait.vindex, check_trait.vkind = original_fields
    check_world.raw = check_slot.raw = None
    check.doubles.pop()
    check.counts["doubles"] = original_double_count
    if abcpack.serialize(check) != original:
        raise abcpack.AbcError("reversed damage patch is not byte-identical")

    return {
        "candidate": "Game::World.hpDeducted signed int -> Number",
        "world_instance": world_index,
        "slot_id": trait.slot_id,
        "original_type": "int",
        "patched_type": "Number",
        "number_zero_double_index": original_double_count,
        "original_method_bodies_unchanged": len(original_bodies),
        "original_abc_sha256": hashlib.sha256(original).hexdigest(),
        "damage_patched_abc_sha256": hashlib.sha256(updated).hexdigest(),
        "reverse_byte_identity": True,
    }


def verify_damage_overflow_fix(game: abcpack.Abc, patched: abcpack.Abc) -> List[str]:
    """Verify only hpDeducted changed inside Game::World in the final graft."""
    problems: List[str] = []
    try:
        gi, gw = _world(game)
        pi, pw = _world(patched)
        gs = _slot(game, gw)
        ps = _slot(patched, pw)
        int_name = _multiname(game, "int")
        # Grafting may append another Number multiname for the feature. Game
        # pool indexes are stable, so validate against the original index.
        number_name = _multiname(game, "Number")
    except abcpack.AbcError as exc:
        return [str(exc)]
    if gi != pi:
        problems.append(f"Game::World moved: {gi} -> {pi}")
    if len(gw.v.traits) != len(pw.v.traits):
        problems.append("Game::World trait count changed")
        return problems

    for index, (gtrait, ptrait) in enumerate(zip(gw.v.traits, pw.v.traits)):
        gname = game.multiname_str(gtrait.v.name_index)
        pname = patched.multiname_str(ptrait.v.name_index)
        if gname != pname:
            problems.append(f"World trait {index} renamed: {gname} -> {pname}")
            continue
        if gname == SLOT:
            continue
        if repr(gtrait.v.__dict__) != repr(ptrait.v.__dict__):
            problems.append(f"World trait changed unexpectedly: {gname}")

    gt, pt = gs.v, ps.v
    if not (gt.kind == 0 and gt.type_name == int_name and gt.vkind == 3 and
            game.ints[gt.vindex].v == 0):
        problems.append("original hpDeducted is not signed int zero")
    if not (pt.kind == 0 and pt.type_name == number_name and pt.vkind == 6 and
            0 < pt.vindex < len(patched.doubles) and
            struct.unpack("<d", patched.doubles[pt.vindex].v)[0] == 0.0):
        problems.append("patched hpDeducted is not explicit Number zero")
    for field in ("kind_byte", "slot_id", "disp_id", "method_index",
                  "class_index", "metadata"):
        if getattr(gt, field) != getattr(pt, field):
            problems.append(f"hpDeducted {field} changed unexpectedly")
    return problems
