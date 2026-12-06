"""AVM2 bytecode disassembler with resolved constant operands."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from .abc import AbcFile, ByteReader, AbcError
from .opcodes import OPCODES, OpcodeInfo


@dataclass(frozen=True)
class Instruction:
    offset: int
    opcode: int
    name: str
    operands: Tuple[int, ...]  # raw operand values (after decoding)
    operand_kinds: Tuple[str, ...]
    size: int  # total bytes including opcode
    category: str

    def text(self, abc: Optional[AbcFile] = None) -> str:
        """Human-readable line, resolving constant-pool indices when abc given."""
        if not self.operands:
            return self.name
        resolved: List[str] = []
        for kind, val in zip(self.operand_kinds, self.operands):
            if abc is None:
                resolved.append(str(val))
                continue
            if kind == "s24":
                # absolute target = offset + size + s24 (for branches)
                target = self.offset + self.size + val
                resolved.append(f"label_{target:04x}")
            elif kind == "u8":
                resolved.append(str(val))
            elif kind in ("string", "multiname", "int", "uint", "double", "namespace", "method", "class", "local"):
                resolved.append(_resolve_operand(abc, kind, val))
            elif kind == "special_lookupswitch":
                resolved.append(str(val))
            elif kind == "special_debug":
                resolved.append(str(val))
            else:
                resolved.append(str(val))
        return f"{self.name} {' '.join(resolved)}"

    def normalized(self, abc: Optional[AbcFile] = None) -> str:
        """Stable string for diffing — prefers resolved names over raw indices."""
        return self.text(abc)


def _resolve_operand(abc: AbcFile, kind: str, val: int) -> str:
    cp = abc.constant_pool
    if kind == "string":
        return repr(cp.string(val))
    if kind == "multiname":
        return cp.multiname_str(val)
    if kind == "int":
        if 0 <= val < len(cp.ints):
            return str(cp.ints[val])
        return f"int#{val}"
    if kind == "uint":
        if 0 <= val < len(cp.uints):
            return str(cp.uints[val])
        return f"uint#{val}"
    if kind == "double":
        if 0 <= val < len(cp.doubles):
            return repr(cp.doubles[val])
        return f"double#{val}"
    if kind == "namespace":
        ns = cp.namespace(val)
        if ns is None:
            return f"ns#{val}"
        return f"{ns.kind_name()}({cp.string(ns.name_index)!r})"
    if kind == "method":
        if 0 <= val < len(abc.methods):
            m = abc.methods[val]
            return f"method_{val}({cp.string(m.name_index) or m.flags_str()})"
        return f"method_{val}"
    if kind == "class":
        if 0 <= val < len(abc.instances):
            return cp.multiname_str(abc.instances[val].name_index)
        return f"class_{val}"
    if kind == "local":
        return f"l{val}"
    return str(val)


# Which u30 operands are which pool kinds, per opcode.
# Multi-operand call instructions: (multiname, argc) for most property calls.
def classify_operands(info: OpcodeInfo, operands: Tuple[int, ...]) -> Tuple[str, ...]:
    name = info.name
    kinds: List[str] = []
    for kind in info.operands:
        if kind in ("u8", "s24", "special_lookupswitch", "special_debug"):
            kinds.append(kind)
            continue
        # u30
        kinds.append(_u30_kind(name, len(kinds)))
    return tuple(kinds)


def _u30_kind(opname: str, operand_index: int) -> str:
    # operand_index: 0 = first u30, 1 = second, ...
    if opname in (
        "pushstring",
        "dxns",
        "debugfile",
    ):
        return "string"
    if opname in (
        "getsuper",
        "setsuper",
        "findpropstrict",
        "findproperty",
        "getlex",
        "setproperty",
        "getproperty",
        "initproperty",
        "deleteproperty",
        "callproperty",
        "callproplex",
        "callpropvoid",
        "callsuper",
        "callsupervoid",
        "constructprop",
        "coerce",
        "astype",
        "istype",
        "getdescendants",
    ):
        return "multiname"
    if opname == "pushint":
        return "int"
    if opname == "pushuint":
        return "uint"
    if opname == "pushdouble":
        return "double"
    if opname == "pushnamespace":
        return "namespace"
    if opname in ("newfunction", "call", "construct"):
        return "method" if opname == "newfunction" else "argc"
    if opname == "newclass":
        return "class"
    if opname in ("callmethod",):
        # (method_disp_id, argc) — disp not pool
        return "u30_raw" if operand_index == 0 else "argc"
    if opname in ("callstatic",):
        return "method" if operand_index == 0 else "argc"
    if opname in ("getlocal", "setlocal", "kill", "inclocal", "declocal", "inclocal_i", "declocal_i", "getscopeobject", "getslot", "setslot", "getglobalslot", "setglobalslot", "hasnext2"):
        return "local" if opname in ("getlocal", "setlocal", "kill", "inclocal", "declocal", "inclocal_i", "declocal_i") else "u30_raw"
    if opname == "newobject" or opname == "newarray":
        return "argc"
    if opname == "debug":
        return "u30_raw"
    if opname == "debugline":
        return "u30_raw"
    return "u30_raw"


def disassemble(code: bytes, abc: Optional[AbcFile] = None) -> List[Instruction]:
    """Disassemble a method body's code array."""
    instructions: List[Instruction] = []
    r = ByteReader(code)
    while not r.eof():
        offset = r.pos
        op = r.read_u8()
        info = OPCODES.get(op)
        if info is None:
            # Unknown opcode — stop (or emit as raw)
            instructions.append(
                Instruction(
                    offset=offset,
                    opcode=op,
                    name=f"unknown_0x{op:02x}",
                    operands=(),
                    operand_kinds=(),
                    size=1,
                    category="unknown",
                )
            )
            continue

        operands: List[int] = []
        kinds: List[str] = []
        try:
            for okind in info.operands:
                if okind == "u8":
                    operands.append(r.read_u8())
                    kinds.append("u8")
                elif okind == "s24":
                    operands.append(r.read_s24())
                    kinds.append("s24")
                elif okind == "special_lookupswitch":
                    # s24 default_offset, u30 case_count, s24 case_offsets[case_count+1]
                    default_off = r.read_s24()
                    case_count = r.read_u30()
                    offsets = [default_off]
                    for _ in range(case_count + 1):
                        offsets.append(r.read_s24())
                    # encode compactly: first value default, rest cases
                    operands.extend(offsets)
                    kinds.extend(["s24"] + ["s24"] * case_count + ["s24"])
                    # Mark specially: store case_count in name via operand_kinds prefix
                    # Simpler: append marker
                    kinds = ["special_lookupswitch"] + kinds
                    # Actually keep it simple for diff:
                    operands = [default_off, case_count] + offsets[1:]
                    kinds = ["s24", "u30"] + ["s24"] * (case_count + 1)
                    break
                elif okind == "special_debug":
                    # u8 debug_type, u30 index, u8 reg, u30 extra
                    operands.append(r.read_u8())
                    kinds.append("u8")
                    operands.append(r.read_u30())
                    kinds.append("u30_raw")
                    operands.append(r.read_u8())
                    kinds.append("u8")
                    operands.append(r.read_u30())
                    kinds.append("u30_raw")
                    break
                else:  # u30
                    operands.append(r.read_u30())
                    kinds.append("u30_raw")
        except AbcError:
            # Truncated — emit what we have
            pass

        # Refine u30 kinds using opcode classification
        refined: List[str] = []
        u30_seen = 0
        for k in kinds:
            if k == "u30_raw":
                # map via classify
                ck = _u30_kind(info.name, u30_seen)
                refined.append(ck if ck != "u30_raw" else "u30")
                u30_seen += 1
            else:
                refined.append(k)

        # Second pass: for call ops, second operand is argc
        if info.name in (
            "callproperty",
            "callproplex",
            "callpropvoid",
            "callsuper",
            "callsupervoid",
            "constructprop",
            "callstatic",
            "callmethod",
        ) and len(refined) >= 2 and refined[1] in ("u30", "argc", "method", "local", "string"):
            # first should be multiname/method, second argc
            if refined[0] == "u30":
                refined[0] = "multiname" if info.name not in ("callstatic", "callmethod") else (
                    "method" if info.name == "callstatic" else "u30"
                )
            refined[1] = "argc"

        size = r.pos - offset
        instructions.append(
            Instruction(
                offset=offset,
                opcode=op,
                name=info.name,
                operands=tuple(operands),
                operand_kinds=tuple(refined),
                size=size,
                category=info.category,
            )
        )
    return instructions


def disassemble_lines(code: bytes, abc: Optional[AbcFile] = None) -> List[str]:
    return [f"{ins.offset:04x}: {ins.text(abc)}" for ins in disassemble(code, abc)]


def method_signature(abc: AbcFile, method_index: int) -> str:
    """Readable signature for a method_info entry."""
    if method_index < 0 or method_index >= len(abc.methods):
        return f"method#{method_index}"
    m = abc.methods[method_index]
    cp = abc.constant_pool
    ret = cp.multiname_str(m.return_type)
    params = [cp.multiname_str(p) for p in m.param_types]
    name = cp.string(m.name_index) or f"anonymous_{method_index}"
    return f"{name}({', '.join(params)}) -> {ret}"
