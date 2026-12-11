"""AVM2 bytecode disassembler with resolved constant operands.

Correctness rules:
  * Call instructions have (multiname|method, argc) — the second u30 is ALWAYS
    argc, never a multiname. Mis-classifying argc as a multiname makes every
    call site appear to change whenever constant-pool layout differs.
  * Truncated or unknown instructions are NEVER silently swallowed. The body is
    marked incomplete and a DisasmError-capable flag is set on the result.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from .abc import AbcError, AbcFile, ByteReader
from .opcodes import OPCODES, OpcodeInfo


class DisasmError(Exception):
    """Raised when a method body cannot be fully disassembled."""


@dataclass(frozen=True)
class Instruction:
    offset: int
    opcode: int
    name: str
    operands: Tuple[int, ...]  # raw operand values (after decoding)
    operand_kinds: Tuple[str, ...]
    size: int  # total bytes including opcode
    category: str
    truncated: bool = False  # true if operands ran past end of code

    def text(self, abc: Optional[AbcFile] = None) -> str:
        """Human-readable line, resolving constant-pool indices when abc given."""
        if self.truncated:
            head = self.name
            if self.operands:
                head += " " + " ".join(str(v) for v in self.operands)
            return f"{head}  ; TRUNCATED at offset 0x{self.offset:x}"
        if not self.operands:
            return self.name
        resolved: List[str] = []
        for kind, val in zip(self.operand_kinds, self.operands):
            if abc is None:
                resolved.append(str(val))
                continue
            if kind == "s24":
                target = self.offset + self.size + val
                resolved.append(f"label_{target:04x}")
            elif kind == "u8":
                resolved.append(str(val))
            elif kind in (
                "string",
                "multiname",
                "int",
                "uint",
                "double",
                "namespace",
                "method",
                "class",
                "local",
                "argc",
                "u30",
                "u30_raw",
            ):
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


@dataclass
class DisasmResult:
    """Disassembly of one method body with completeness metadata."""

    instructions: List[Instruction] = field(default_factory=list)
    complete: bool = True
    error: str = ""
    unknown_opcode: Optional[int] = None
    truncated_at: Optional[int] = None

    def lines(self, abc: Optional[AbcFile] = None) -> List[str]:
        out = [f"{ins.offset:04x}: {ins.text(abc)}" for ins in self.instructions]
        if not self.complete:
            out.append(
                f"; INCOMPLETE DISASSEMBLY: {self.error or 'unknown/truncated instruction'}"
            )
        return out


def _resolve_operand(abc: AbcFile, kind: str, val: int) -> str:
    cp = abc.constant_pool
    if kind == "argc":
        return str(val)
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
    if kind in ("u30", "u30_raw"):
        return str(val)
    return str(val)


# u30 operands that are multinames, for property/super/style ops (operand 0 only).
_MULTINAME0_OPS = frozenset(
    (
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
    )
)

# Call ops whose layout is (method_or_multiname, argc).
_CALL_ARGC_OPS = frozenset(
    (
        "callproperty",
        "callproplex",
        "callpropvoid",
        "callsuper",
        "callsupervoid",
        "constructprop",
        "callstatic",
        "callmethod",
        "call",
        "construct",
    )
)

# Ops whose single/only u30 is argc (no multiname in the instruction stream).
_ARGC_ONLY_OPS = frozenset(
    ("call", "construct", "constructsuper", "newobject", "newarray", "applytype")
)


def classify_operands(info: OpcodeInfo, operands: Tuple[int, ...]) -> Tuple[str, ...]:
    kinds: List[str] = []
    for idx, kind in enumerate(info.operands):
        if kind in ("u8", "s24", "special_lookupswitch", "special_debug"):
            kinds.append(kind)
            continue
        kinds.append(_u30_kind(info.name, idx))
    return tuple(kinds)


def _u30_kind(opname: str, operand_index: int) -> str:
    """Classify the operand_index-th u30 of opname.

    CRITICAL: for two-operand call instructions the second u30 is argc.
    It must NEVER be classified as a multiname (that resolved argc values
    against the constant pool and produced massive false diffs).
    """
    if opname == "pushstring" or opname == "dxns" or opname == "debugfile":
        return "string"
    if opname in _MULTINAME0_OPS:
        # operand 0 = multiname; operand 1 (if any) = argc
        return "multiname" if operand_index == 0 else "argc"
    if opname in _ARGC_ONLY_OPS:
        # constructsuper / call / construct / newobject / newarray: only argc
        return "argc"
    if opname in _CALL_ARGC_OPS:
        if operand_index == 0:
            if opname in ("callstatic",):
                return "method"
            if opname in ("callmethod",):
                return "u30_raw"  # disp id, not a pool index
            return "multiname"
        return "argc"
    if opname == "pushint":
        return "int"
    if opname == "pushuint":
        return "uint"
    if opname == "pushdouble":
        return "double"
    if opname == "pushnamespace":
        return "namespace"
    if opname == "newfunction":
        return "method"
    if opname == "newclass":
        return "class"
    if opname == "pushfloat" or opname == "pushfloat4":
        return "u30_raw"  # float pool index; float pool not resolved yet
    if opname in ("finddef", "getouterscope", "bkptline"):
        return "u30_raw"
    if opname in (
        "getlocal",
        "setlocal",
        "kill",
        "inclocal",
        "declocal",
        "inclocal_i",
        "declocal_i",
    ):
        return "local"
    if opname in ("newobject", "newarray"):
        return "argc"
    if opname in ("debug", "debugline"):
        return "u30_raw"
    return "u30_raw"


def disassemble_result(code: bytes, abc: Optional[AbcFile] = None) -> DisasmResult:
    """Disassemble a method body; report incompleteness instead of hiding it."""
    instructions: List[Instruction] = []
    r = ByteReader(code)
    complete = True
    error = ""
    unknown_op: Optional[int] = None
    truncated_at: Optional[int] = None

    while not r.eof():
        offset = r.pos
        op = r.read_u8()
        info = OPCODES.get(op)
        if info is None:
            instructions.append(
                Instruction(
                    offset=offset,
                    opcode=op,
                    name=f"unknown_0x{op:02x}",
                    operands=(),
                    operand_kinds=(),
                    size=1,
                    category="unknown",
                    truncated=False,
                )
            )
            complete = False
            unknown_op = op
            error = f"unknown opcode 0x{op:02x} at offset 0x{offset:x}"
            # Resync is unsafe — stop and mark incomplete.
            break

        operands: List[int] = []
        kinds: List[str] = []
        truncated = False
        try:
            for okind in info.operands:
                if okind == "u8":
                    operands.append(r.read_u8())
                    kinds.append("u8")
                elif okind == "s24":
                    operands.append(r.read_s24())
                    kinds.append("s24")
                elif okind == "special_lookupswitch":
                    default_off = r.read_s24()
                    case_count = r.read_u30()
                    # cap pathological case_count to avoid huge allocations
                    if case_count > 1_000_000:
                        raise AbcError(f"lookupswitch case_count too large: {case_count}")
                    offsets = []
                    for _ in range(case_count + 1):
                        offsets.append(r.read_s24())
                    operands = [default_off, case_count] + offsets
                    kinds = ["s24", "u30"] + ["s24"] * (case_count + 1)
                    break
                elif okind == "special_debug":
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
        except AbcError as e:
            truncated = True
            complete = False
            truncated_at = offset
            error = f"truncated instruction {info.name} at offset 0x{offset:x}: {e}"

        # Refine u30 kinds from opcode layout (uses operand_index correctly).
        refined: List[str] = []
        u30_seen = 0
        raw_positions = [i for i, k in enumerate(kinds) if k == "u30_raw"]
        for i, k in enumerate(kinds):
            if k == "u30_raw":
                # operand_index among original u30s: count prior u30_raw
                ck = _u30_kind(info.name, u30_seen)
                refined.append(ck if ck != "u30_raw" else "u30")
                u30_seen += 1
            elif k == "u30" and info.name == "lookupswitch":
                refined.append("u30")
            else:
                refined.append(k)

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
                truncated=truncated,
            )
        )
        if truncated:
            break

    return DisasmResult(
        instructions=instructions,
        complete=complete,
        error=error,
        unknown_opcode=unknown_op,
        truncated_at=truncated_at,
    )


def disassemble(code: bytes, abc: Optional[AbcFile] = None) -> List[Instruction]:
    """Disassemble to a list of instructions (legacy API).

    Prefer disassemble_result() when completeness matters — this wrapper still
    returns partial instructions on error but callers should check via
    disassemble_result for security-sensitive analysis.
    """
    return disassemble_result(code, abc).instructions


def disassemble_lines(code: bytes, abc: Optional[AbcFile] = None) -> List[str]:
    return disassemble_result(code, abc).lines(abc)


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
