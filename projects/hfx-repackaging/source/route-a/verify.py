#!/usr/bin/env python3
"""Static verification of the Route A patched ABC.

Three layers:

1. ``verify_bodies``   — exact structural checks over every method body:
                         full decode, instruction-boundary branch targets,
                         constant-pool / local / method / class operand
                         ranges, exception range validity, plus an
                         abstract-interpretation stack-depth dataflow
                         (join consistency, no underflow, declared
                         max_stack respected).

2. ``verify_structure``— whole-ABC index sanity: every trait/script/class
                         method reference in range, one body per method.

3. ``verify_hook``     — the hook contract: counts grew exactly as
                         planned, only MainTimeline's instance trait table
                         changed, onEnterFrame now points at HFXBackup.tick,
                         the original method 4669 survives untouched under
                         onEnterFrame_orig, tick arity/scope match the
                         original's dispatch context, and every pre-existing
                         body/instance raw is byte-identical.

The stack-effect table is calibrated by running layer 1 against the
ORIGINAL game ABC first: any table error shows up as a dataflow error on
known-good compiler output.

Usage:
    python3 verify.py --game-abc build/game.abc --patched-abc build/patched.abc
"""
from __future__ import annotations

import argparse
import sys
from typing import Dict, List, Optional, Tuple

_HERE = __import__("os").path.dirname(__import__("os").path.abspath(__file__))
sys.path.insert(0, _HERE)
_ABCDIFF = __import__("os").path.normpath(
    __import__("os").path.join(_HERE, "..", "..", "..", "swf-abc-diff")
)
sys.path.insert(0, _ABCDIFF)

import damagefix  # noqa: E402
from abcpack import (  # noqa: E402
    Abc,
    AbcError,
    CONSTANT_MULTINAME_LA,
    CONSTANT_MULTINAME_L,
    CONSTANT_RTQNAME,
    CONSTANT_RTQNAME_A,
    CONSTANT_RTQNAME_LA,
    CONSTANT_RTQNAME_L,
    _decode_insns,
    method_owners,
    parse_abc,
    serialize,
)

GAME_CLASS = "HeroFighterX_fla::MainTimeline"
FEATURE_CLASS = "hfxbackup::HFXBackup"
ORIGINAL_METHOD = 4669  # game's onEnterFrame body

# Methods+bodies the compiled feature adds (including the one private copy
# of the entry point the game needs — AVM2 forbids one method owned by two
# classes). Kept in one place because it tracks the feature source:
#   62  original export/import feature
#   66  r8: + guideStatus/verifyDownload/deleteQuietly/tryDirectWrite
#   74  r9: + importAny/importSol (dual-container import), expireStatus,
#           and the document-load fallback (onPickedLoaded,
#           onPickedLoadFailed, onPickedTimeout, cleanupPicked, importBytes)
#   75  r11: + numberedExportName (collision-free verified exports)
#   83  r12: + validation, transactional replace, read errors and restart
#   82  r13: Android owns the countdown and relaunch
EXPECTED_FEATURE_METHODS = 82

# ---------------------------------------------------------------------------
# Stack effects (value stack: pops, pushes)
# ---------------------------------------------------------------------------

_PUSH1 = (
    "pushnull", "pushundefined", "pushbyte", "pushshort", "pushstring",
    "pushnamespace", "pushtrue", "pushfalse", "pushnan", "pushint",
    "pushuint", "pushdouble", "pushfloat", "pushfloat4",
    "getlocal", "getlocal_0", "getlocal_1", "getlocal_2", "getlocal_3",
    "getglobalscope", "getscopeobject", "getouterscope", "getglobalslot",
    "getlex", "findproperty", "findpropstrict", "finddef",
    "newfunction", "newactivation", "newcatch",
)
_POP1 = (
    "pop", "setlocal", "setlocal_0", "setlocal_1",
    "setlocal_2", "setlocal_3", "setglobalslot",
    "dxns", "dxnslate", "pushwith",
)
_POP2 = ("setproperty", "setslot", "setsuper", "initproperty")
_UNARY = (
    "coerce", "coerce_a", "coerce_b", "coerce_d", "coerce_i", "coerce_o",
    "coerce_s", "coerce_u", "convert_b", "convert_d", "convert_f",
    "convert_f4", "convert_i", "convert_o", "convert_s", "convert_u",
    "negate", "negate_i", "not", "bitnot", "typeof", "unplus",
    "increment", "decrement", "increment_i", "decrement_i",
    "getproperty", "getsuper", "getslot", "getdescendants", "hasnext",
    "esc_xattr", "esc_xelem", "checkfilter", "istype", "astype", "sxi1",
    "sxi16", "sxi8", "lf32", "lf64", "li8", "li16", "li32", "lf32x4",
    # deleteproperty pops the object (+ runtime name/ns inputs) and
    # pushes the resulting Boolean (confirmed by `deleteproperty; pop`
    # patterns in compiler output).
    "deleteproperty",
)
_BINARY = (
    "add", "add_i", "subtract", "subtract_i", "multiply", "multiply_i",
    "divide", "modulo", "bitand", "bitor", "bitxor", "lshift", "rshift",
    "urshift", "equals", "strictequals", "lessthan", "lessequals",
    "greaterthan", "greaterequals", "instanceof", "nextname", "nextvalue",
    "astypelate", "istypelate", "in",
)
_ZERO = (
    "nop", "bkpt", "bkptline", "debug", "debugline", "debugfile", "label",
    "timestamp", "inclocal", "inclocal_i", "declocal", "declocal_i",
    "jump", "popscope", "returnvoid", "kill",
)
# argc-dependent: name -> (extra pops beyond argc, pushes)
_CALLS: Dict[str, Tuple[int, int]] = {
    "call": (2, 1),              # func + this + args
    "callmethod": (1, 1),        # this + args (method by index)
    "callproperty": (1, 1),
    "callproplex": (1, 1),
    "callpropvoid": (1, 0),
    "callsuper": (1, 1),
    "callsupervoid": (1, 0),
    "callstatic": (0, 1),
    "construct": (1, 1),
    "constructsuper": (1, 0),
    "constructprop": (1, 1),
    "applytype": (1, 1),
    "newarray": (0, 1),
}

# iftrue/iffalse consume a single boolean; every other conditional branch is
# a comparison that consumes BOTH operands.
_IF1 = ("iftrue", "iffalse")
_IF2 = (
    "ifeq", "ifne", "iflt", "ifle", "ifgt", "ifge",
    "ifnge", "ifnle", "ifngt", "ifnlt",
    "ifstricteq", "ifstrictne",
)
_IFS = _IF1 + _IF2
_TERMINAL = ("returnvoid", "returnvalue", "throw")

# Exception-handler entry: the runtime clears the scope stack and pushes
# the in-flight exception object onto the operand stack (verified against
# the game's own catch prologues: `newcatch; dup; setlocal; dup;
# pushscope; swap; setslot` consumes exactly one stack entry).
HANDLER_ENTRY_DEPTH = 1


def runtime_name_pops(abc: Abc) -> Dict[int, int]:
    """multiname index -> extra operand-stack entries consumed.

    Multinames whose namespace and/or name are supplied at runtime make the
    consuming instruction pop those values first:

    * RTQName / RTQNameA / MultinameL / MultinameLA -> 1 (the name, or the
      namespace for RTQName)
    * RTQNameL / RTQNameLA                          -> 2 (namespace + name)

    Confirmed against the game's own code: body 5's
    ``setproperty <MultinameL 7630>`` consumes value+object+runtime name.
    """
    out: Dict[int, int] = {}
    for i, m in enumerate(abc.multinames):
        v = m.v
        if v is None:
            continue
        if v.kind in (
            CONSTANT_RTQNAME,
            CONSTANT_RTQNAME_A,
            CONSTANT_MULTINAME_L,
            CONSTANT_MULTINAME_LA,
        ):
            out[i] = 1
        elif v.kind in (
            CONSTANT_RTQNAME_L,
            CONSTANT_RTQNAME_LA,
        ):
            out[i] = 2
    return out


def effect(
    name: str,
    operands: Tuple[int, ...],
    kinds: Tuple[str, ...] = (),
    runtime: Optional[Dict[int, int]] = None,
) -> Optional[Tuple[int, int]]:
    """(pops, pushes) for an instruction, or None to skip."""
    if name in _PUSH1:
        base = (0, 1)
    elif name in _POP1:
        base = (1, 0)
    elif name in _POP2:
        base = (2, 0)
    elif name == "pushscope":
        base = (1, 0)  # value stack -> scope stack
    elif name == "hasnext2":
        # register-based: operands are (vobject, vindex) local slots, the
        # boolean result is the only stack effect (derived from the game's
        # own for-in loops, where the loop check block is entered with an
        # empty operand stack).
        base = (0, 1)
    elif name == "newobject":
        argc = operands[-1] if operands else 0
        base = (2 * argc, 1)
    elif name == "newclass":
        # operand is a class-pool index (not argc): pops the base class
        # value, pushes the new class object
        base = (1, 1)
    elif name in _UNARY:
        base = (1, 1)
    elif name in _BINARY:
        base = (2, 1)
    elif name in _ZERO:
        base = (0, 0)
    elif name in _CALLS:
        extra, pushes = _CALLS[name]
        argc = operands[-1] if operands else 0
        base = (argc + extra, pushes)
    elif name in _IF1:
        base = (1, 0)
    elif name in _IF2:
        base = (2, 0)
    elif name == "lookupswitch":
        base = (1, 0)
    elif name == "returnvalue":
        base = (1, 0)
    elif name == "throw":
        base = (1, 0)
    elif name in ("sf32", "sf64", "si8", "si16", "si32", "sf32x4"):
        base = (2, 0)
    elif name == "dup":
        base = (1, 2)
    elif name == "swap":
        base = (2, 2)
    else:
        return None  # unknown — reported separately

    # runtime multinames consume their name/namespace inputs first
    extra_pops = 0
    if runtime:
        for kind, val in zip(kinds, operands):
            if kind == "multiname":
                extra_pops += runtime.get(val, 0)
    if extra_pops:
        base = (base[0] + extra_pops, base[1])
    return base


# ---------------------------------------------------------------------------
# Layer 1: body verification
# ---------------------------------------------------------------------------


def verify_body(
    abc: Abc,
    body,
    problems: List[str],
    strict_dead: bool,
    runtime: Dict[int, int],
) -> None:
    mid = body.v.method
    tag = f"method {mid}"
    code = body.v.code
    mi = abc.methods[mid].v if mid < len(abc.methods) else None
    local_count = body.v.local_count

    if not code:
        problems.append(f"{tag}: empty code")
        return

    try:
        insns = _decode_insns(code)
    except AbcError as e:
        problems.append(f"{tag}: decode failed: {e}")
        return

    starts = {i.offset for i in insns}
    end = len(code)
    by_off = {i.offset: n for n, i in enumerate(insns)}
    n = len(insns)

    # --- successor graph (targets that do not land on an instruction are
    #     recorded, not raised: the ORIGINAL game contains dead code with
    #     out-of-range jumps, and pre-existing bodies are byte-identical
    #     by construction; new bodies are held to the strict standard) ---
    succ: List[List[int]] = [[] for _ in range(n)]
    dead_invalid: List[Tuple[int, str]] = []
    handler_targets: set = set()
    for e in body.v.exceptions:
        if e.v.target in by_off:
            handler_targets.add(by_off[e.v.target])

    def edge(src_idx: int, tgt_off: int, what: str) -> None:
        t = by_off.get(tgt_off)
        if t is None:
            dead_invalid.append(
                (
                    insns[src_idx].offset,
                    f"{tag}: {what} at 0x{insns[src_idx].offset:x} -> "
                    f"0x{tgt_off:x} not an instruction start",
                )
            )
        else:
            succ[src_idx].append(t)

    for idx, i in enumerate(insns):
        name = i.info.name
        if name in _TERMINAL:
            pass
        elif name == "lookupswitch":
            for off in i.operands[2:]:
                edge(idx, i.offset + off, "lookupswitch case")
            edge(idx, i.offset + i.operands[0], "lookupswitch default")
        elif name == "jump":
            edge(idx, i.offset + i.size + i.operands[0], "jump")
        elif name in _IFS:
            edge(idx, i.offset + i.size + i.operands[0], "branch")
            succ[idx].append(idx + 1) if idx + 1 < n else None
        else:
            if idx + 1 < n:
                succ[idx] = [idx + 1]

    # --- reachability (entry + exception handler entries) ---------------
    reach: set = set()
    stack_work = [0] + list(handler_targets)
    while stack_work:
        x = stack_work.pop()
        if x in reach:
            continue
        reach.add(x)
        stack_work.extend(succ[x])

    for src_off, msg in dead_invalid:
        if src_off in reach or strict_dead:
            problems.append(msg)

    # --- operand ranges (all instructions, exact checks) ----------------
    unknown_ops: List[str] = []
    for i in insns:
        name = i.info.name
        if name == "lookupswitch":
            continue
        for kind, val in zip(i.kinds, i.operands):
            if kind == "s24":
                continue  # boundary validity handled via succ/reachability
            elif kind == "multiname" and val >= len(abc.multinames):
                problems.append(f"{tag}: multiname {val} out of range")
            elif kind == "string" and val >= len(abc.strings):
                problems.append(f"{tag}: string {val} out of range")
            elif kind == "namespace" and val >= len(abc.namespaces):
                problems.append(f"{tag}: namespace {val} out of range")
            elif kind == "method" and val >= len(abc.methods):
                problems.append(f"{tag}: method {val} out of range")
            elif kind == "class" and val >= len(abc.instances):
                problems.append(f"{tag}: class {val} out of range")
            elif kind == "int" and val >= len(abc.ints):
                problems.append(f"{tag}: int {val} out of range")
            elif kind == "uint" and val >= len(abc.uints):
                problems.append(f"{tag}: uint {val} out of range")
            elif kind == "double" and val >= len(abc.doubles):
                problems.append(f"{tag}: double {val} out of range")
            elif kind == "local" and val >= local_count:
                problems.append(
                    f"{tag}: local l{val} >= local_count {local_count} "
                    f"at 0x{i.offset:x} ({name})"
                )
        if effect(name, i.operands, i.kinds, runtime) is None:
            unknown_ops.append(name)

    if unknown_ops:
        problems.append(
            f"{tag}: no stack effect for opcodes: "
            + ",".join(sorted(set(unknown_ops)))
        )
        return  # cannot dataflow without complete effects

    # --- exception ranges ---------------------------------------------
    for e in body.v.exceptions:
        st, en, tg = e.v.start, e.v.end, e.v.target
        if not (0 <= st < en <= end):
            problems.append(f"{tag}: exception range {st}..{en} invalid")
        if tg not in starts:
            problems.append(f"{tag}: exception target 0x{tg:x} not a start")
        if st not in starts:
            problems.append(f"{tag}: exception start 0x{st:x} not a start")
        if en != end and en not in starts:
            problems.append(f"{tag}: exception end 0x{en:x} not a start")

    # --- stack dataflow (reachable instructions only) -------------------
    depth: Dict[int, int] = {0: 0}
    for t in handler_targets:
        depth[t] = HANDLER_ENTRY_DEPTH
    work = list(depth)
    max_depth = 0
    while work:
        idx = work.pop()
        if idx not in reach:
            continue
        d = depth[idx]
        ins = insns[idx]
        name = ins.info.name
        pops, pushes = effect(name, ins.operands, ins.kinds, runtime)
        if d < pops:
            problems.append(
                f"{tag}: stack underflow at 0x{ins.offset:x} ({name}): "
                f"{d} < {pops}"
            )
            out = 0
        else:
            out = d - pops + pushes
        max_depth = max(max_depth, d, out)
        for s in succ[idx]:
            if s in depth:
                if depth[s] != out and s not in handler_targets:
                    problems.append(
                        f"{tag}: stack depth mismatch at 0x"
                        f"{insns[s].offset:x}: {depth[s]} != {out} "
                        f"(from 0x{ins.offset:x})"
                    )
            else:
                depth[s] = out
                work.append(s)

    if max_depth > body.v.max_stack:
        problems.append(
            f"{tag}: computed max stack {max_depth} > declared "
            f"{body.v.max_stack}"
        )
    if body.v.init_scope > body.v.max_scope:
        problems.append(
            f"{tag}: init_scope {body.v.init_scope} > max_scope "
            f"{body.v.max_scope}"
        )
    if mi is not None and body.v.local_count < 1:
        problems.append(f"{tag}: local_count {body.v.local_count} < 1")


def verify_bodies(abc: Abc, label: str, n_base: int) -> List[str]:
    problems: List[str] = []
    runtime = runtime_name_pops(abc)
    seen_mid: Dict[int, int] = {}
    for bi, body in enumerate(abc.bodies):
        mid = body.v.method
        if mid in seen_mid:
            problems.append(
                f"duplicate body for method {mid} (bodies {seen_mid[mid]} "
                f"and {bi})"
            )
        seen_mid[mid] = bi
        if mid >= len(abc.methods):
            problems.append(f"body {bi}: method {mid} out of range")
            continue
        verify_body(
            abc, body, problems, strict_dead=(bi >= n_base), runtime=runtime
        )
    return problems


# ---------------------------------------------------------------------------
# Layer 2: whole-ABC structure
# ---------------------------------------------------------------------------


def verify_structure(abc: Abc) -> List[str]:
    problems: List[str] = []
    nm, ni, ns = len(abc.methods), len(abc.instances), len(abc.scripts)

    def chk_method(idx: int, where: str) -> None:
        if not (0 <= idx < nm):
            problems.append(f"{where}: method {idx} out of range 0..{nm}")

    for i, inst in enumerate(abc.instances):
        v = inst.v
        chk_method(v.iinit, f"instance {i} iinit")
        for t in v.traits:
            tv = t.v
            if tv.kind in (0x01, 0x02, 0x03) and tv.method_index:
                chk_method(tv.method_index,
                           f"instance {i} trait "
                           f"{abc.multiname_str(tv.name_index)}")
    for i, cls in enumerate(abc.classes):
        v = cls.v
        chk_method(v.cinit, f"class {i} cinit")
        for t in v.traits:
            tv = t.v
            if tv.kind in (0x01, 0x02, 0x03) and tv.method_index:
                chk_method(tv.method_index,
                           f"class {i} trait "
                           f"{abc.multiname_str(tv.name_index)}")
    for i, s in enumerate(abc.scripts):
        chk_method(s.v.init, f"script {i} init")
        for t in s.v.traits:
            tv = t.v
            if tv.kind in (0x01, 0x02, 0x03) and tv.method_index:
                chk_method(tv.method_index,
                           f"script {i} trait "
                           f"{abc.multiname_str(tv.name_index)}")
    if len(abc.instances) != len(abc.classes):
        problems.append("instances/classes length mismatch")
    return problems


# ---------------------------------------------------------------------------
# Layer 3: hook contract
# ---------------------------------------------------------------------------


def verify_hook(
    game: Abc, patched: Abc, damage_overflow_fix: bool = False
) -> List[str]:
    problems: List[str] = []

    # 1. counts: +EXPECTED_FEATURE_METHODS methods (the feature's declared
    #    functions + generated constructors + class/script initialisers,
    #    plus 1 private copy of the entry point for the game's
    #    onEnterFrame — AVM2 forbids one method owned by two classes),
    #    +3 classes (HFXBackup + HFXFormat + HFXEntry trampoline),
    #    +3 scripts, same number of bodies, instances +3.
    dm = len(patched.methods) - len(game.methods)
    if dm != EXPECTED_FEATURE_METHODS:
        problems.append(
            f"method count grew by {dm}, expected {EXPECTED_FEATURE_METHODS}")
    if len(patched.instances) != len(game.instances) + 3:
        problems.append("instance count did not grow by 3")
    if len(patched.classes) != len(game.classes) + 3:
        problems.append("class count did not grow by 3")
    if len(patched.scripts) != len(game.scripts) + 3:
        problems.append("script count did not grow by 3")
    if len(patched.bodies) != len(game.bodies) + EXPECTED_FEATURE_METHODS:
        problems.append(
            f"body count grew by {len(patched.bodies) - len(game.bodies)}, "
            f"expected {EXPECTED_FEATURE_METHODS}"
        )

    # 1b. one owner per method: a method reachable from two classes makes
    #     the second class's `newclass` throw VerifyError #1107 at runtime
    #     (Ruffle/AVM2 bind each method to a single bound_class). The game
    #     baseline must already satisfy this, so any hit is patch-induced.
    def shared(abc: Abc) -> Dict[int, List[str]]:
        return {
            m: sorted(set(o))
            for m, o in method_owners(abc).items()
            if len(set(o)) > 1
        }

    base_shared = shared(game)
    if base_shared:
        problems.append(
            f"game baseline already shares methods: {base_shared}"
        )
    newly_shared = shared(patched)
    if newly_shared:
        problems.append(
            f"methods reachable from more than one class/script: "
            f"{newly_shared}"
        )

    # 2. every pre-existing body's code byte-identical
    for i, gb in enumerate(game.bodies):
        pb = patched.bodies[i]
        if pb.v.code != gb.v.code:
            problems.append(
                f"pre-existing body {i} (method {gb.v.method}) code changed"
            )
        if pb.v.method != gb.v.method:
            problems.append(f"body {i} method index changed")
        if [ (e.v.start, e.v.end, e.v.target) for e in pb.v.exceptions ] != \
           [ (e.v.start, e.v.end, e.v.target) for e in gb.v.exceptions ]:
            problems.append(f"body {i} exceptions changed")

    # 3. only MainTimeline's instance entry may differ among game classes
    gmi = game.find_instance(GAME_CLASS)
    pmi = patched.find_instance(GAME_CLASS)
    if gmi is None or pmi is None or gmi != pmi:
        problems.append("MainTimeline instance missing or moved")
        return problems
    damage_world = game.find_instance("Game::World") if damage_overflow_fix else -1
    for i in range(len(game.instances)):
        if i == gmi or i == damage_world:
            continue
        g_raw = game.instances[i].raw
        p_raw = patched.instances[i].raw
        if g_raw is None or p_raw is None:
            # re-encoded: compare semantic content instead
            if repr(game.instances[i].v.__dict__) != \
               repr(patched.instances[i].v.__dict__):
                problems.append(f"instance {i} semantic change")
        elif g_raw != p_raw:
            problems.append(f"instance {i} raw bytes changed")
    if damage_overflow_fix:
        problems.extend(damagefix.verify_damage_overflow_fix(game, patched))

    # 4. MainTimeline trait table: exactly the hook change + alias
    gv = game.instances[gmi].v
    pv = patched.instances[pmi].v

    def tmap(v) -> Dict[str, object]:
        out: Dict[str, object] = {}
        for t in v.traits:
            tv = t.v
            key = patched.multiname_str(tv.name_index)
            out[key] = (tv.kind, tv.method_index, tv.disp_id, tv.slot_id)
        return out

    gt, pt = tmap(gv), tmap(pv)
    # original trait must exist with same kind/disp, method -> tick
    if "onEnterFrame" not in gt:
        problems.append("game has no onEnterFrame trait")
    if "onEnterFrame" not in pt:
        problems.append("patched has no onEnterFrame trait")
    else:
        gk, gm, gd, gs = gt["onEnterFrame"]  # type: ignore[misc]
        pk, pm, pd, ps = pt["onEnterFrame"]  # type: ignore[misc]
        if (pk, pd, ps) != (gk, gd, gs):
            problems.append(
                f"onEnterFrame kind/disp/slot changed: {(gk, gd, gs)} -> "
                f"{(pk, pd, ps)}"
            )
        if pm == gm:
            problems.append("onEnterFrame still points at the original")
        # pm is the replacement; validated below
    if "onEnterFrame_orig" not in pt:
        problems.append("alias trait onEnterFrame_orig missing")
    else:
        ak, am, ad, _as = pt["onEnterFrame_orig"]  # type: ignore[misc]
        if am != ORIGINAL_METHOD:
            problems.append(
                f"alias points at method {am}, expected {ORIGINAL_METHOD}"
            )
        if ak != 0x01:
            problems.append(f"alias kind {ak}, expected method (1)")
        if ad != gt.get("onEnterFrame", (0, 0, 0, 0))[2]:  # type: ignore[index]
            problems.append("alias disp_id differs from original trait")

    # no other trait of MainTimeline changed
    for name, gval in gt.items():
        if name == "onEnterFrame":
            continue
        if name not in pt:
            problems.append(f"MainTimeline trait {name} removed")
        elif pt[name] != gval:
            problems.append(
                f"MainTimeline trait {name} changed: {gval} -> {pt[name]}"
            )
    for name in pt:
        if name not in gt and name != "onEnterFrame_orig":
            problems.append(f"unexpected new MainTimeline trait {name}")

    # 5. tick: arity 1, param flash.events::Event, void, has a body
    tick_idx = pt.get("onEnterFrame", (0, 0, 0, 0))[1]  # type: ignore[index]
    if not (0 <= tick_idx < len(patched.methods)):
        problems.append(f"tick method {tick_idx} out of range")
        return problems
    tmi = patched.methods[tick_idx].v
    if tmi.param_count != 1:
        problems.append(f"tick param_count {tmi.param_count}, expected 1")
    ptypes = [patched.multiname_str(p) for p in tmi.param_types]
    if ptypes != ["flash.events::Event"]:
        problems.append(f"tick param types {ptypes}")
    if patched.multiname_str(tmi.return_type) != "void":
        problems.append(
            f"tick return type {patched.multiname_str(tmi.return_type)}"
        )
    tbody = patched.method_body_for(tick_idx)
    if tbody is None:
        problems.append("tick has no body")
    else:
        obody = patched.method_body_for(ORIGINAL_METHOD)
        if obody is None:
            problems.append("original onEnterFrame body missing")
        else:
            if tbody.v.init_scope != obody.v.init_scope:
                problems.append(
                    f"tick init_scope {tbody.v.init_scope} != original "
                    f"{obody.v.init_scope}"
                )

    # 6. feature class present, exactly one, script appended
    feat = patched.find_instance(FEATURE_CLASS)
    if feat is None:
        problems.append("feature class missing")
    else:
        count = sum(
            1
            for i in patched.instances
            if patched.multiname_str(i.v.name_index) == FEATURE_CLASS
        )
        if count != 1:
            problems.append(f"feature class appears {count} times")
    mt_count = sum(
        1 for i in patched.instances
        if patched.multiname_str(i.v.name_index) == GAME_CLASS
    )
    if mt_count != 1:
        problems.append(f"MainTimeline appears {mt_count} times (must be 1)")

    # 7. save magic string present exactly once
    magic = sum(1 for s in patched.strings if s.v == "HFXSAVE1")
    if magic != 1:
        problems.append(f"HFXSAVE1 string count {magic}, expected 1")

    return problems


# ---------------------------------------------------------------------------


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--game-abc", required=True)
    ap.add_argument("--patched-abc", required=True)
    ap.add_argument("--damage-overflow-fix", action="store_true")
    args = ap.parse_args()

    game_bytes = open(args.game_abc, "rb").read()
    patched_bytes = open(args.patched_abc, "rb").read()
    game = parse_abc(game_bytes)
    patched = parse_abc(patched_bytes)

    rc = 0

    print("[1/4] raw + reencode round-trips ...")
    for label, abc, data in (
        ("game", game, game_bytes),
        ("patched", patched, patched_bytes),
    ):
        if serialize(abc) != data:
            print(f"  FAIL {label} raw round-trip")
            rc = 1
        else:
            print(f"  PASS {label} raw round-trip")
        if serialize(abc, reencode=True) != data:
            print(f"  FAIL {label} reencode round-trip")
            rc = 1
        else:
            print(f"  PASS {label} reencode round-trip")

    print("[2/4] body verification (baseline: original game ABC) ...")
    gp = verify_bodies(game, "game", n_base=len(game.bodies))
    print(f"  game ABC: {len(game.bodies)} bodies, {len(gp)} problem(s)")
    for p in gp[:20]:
        print(f"    - {p}")
    # Baseline problems are pre-existing quirks of the original compiler
    # output (dead-code jumps into non-instruction offsets). They are
    # tolerated here, but the patched ABC must not ADD any: everything
    # below checks the patched problem set against this baseline.
    baseline = set(gp)
    if gp:
        print(
            f"  NOTE: {len(gp)} pre-existing baseline quirk(s) tolerated "
            "(present in the original game ABC)"
        )

    print("[3/4] body verification (patched ABC) ...")
    pp = verify_bodies(patched, "patched", n_base=len(game.bodies))
    new_problems = [p for p in pp if p not in baseline]
    print(
        f"  patched ABC: {len(patched.bodies)} bodies, "
        f"{len(pp)} problem(s), {len(new_problems)} new vs baseline"
    )
    for p in new_problems[:20]:
        print(f"    - {p}")
    if new_problems:
        rc = 1
    else:
        print("  PASS no new body problems vs baseline")

    print("[4/4] structure + hook contract ...")
    sp = verify_structure(patched)
    hp = verify_hook(game, patched, args.damage_overflow_fix)
    for p in sp + hp:
        print(f"    - {p}")
    if sp or hp:
        rc = 1
    else:
        print(
            f"  PASS structure (methods={len(patched.methods)}, "
            f"instances={len(patched.instances)}, "
            f"scripts={len(patched.scripts)})"
        )
        print("  PASS hook contract")
        if args.damage_overflow_fix:
            print("  PASS damage candidate (only hpDeducted int -> Number)")

    print("VERIFY:", "PASS" if rc == 0 else "FAIL")
    return rc


if __name__ == "__main__":
    sys.exit(main())
