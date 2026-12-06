"""AVM2 opcode table (Adobe AVM2 Overview + avmplus/RABCDAsm cross-check)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, Optional, Sequence, Tuple

# Operand kinds
#   u8  - one unsigned byte
#   u30 - variable-length 30-bit unsigned
#   s24 - 3-byte signed jump offset
#   special_lookupswitch - s24 default, u30 n, s24[n+1]
#   special_debug - u8, u30, u8, u30


@dataclass(frozen=True)
class OpcodeInfo:
    name: str
    operands: Tuple[str, ...]
    category: str


def _op(name: str, *operands: str, category: str = "other") -> OpcodeInfo:
    return OpcodeInfo(name=name, operands=tuple(operands), category=category)


OPCODES: Dict[int, OpcodeInfo] = {
    0x01: _op("bkpt", category="debug"),
    0x02: _op("nop", category="stack"),
    0x03: _op("throw", category="control"),
    0x04: _op("getsuper", "u30", category="property"),
    0x05: _op("setsuper", "u30", category="property"),
    0x06: _op("dxns", "u30", category="namespace"),
    0x07: _op("dxnslate", category="namespace"),
    0x08: _op("kill", "u30", category="stack"),
    0x09: _op("label", category="control"),
    0x0A: _op("lf32x4", category="memory"),  # float-ops build
    0x0B: _op("sf32x4", category="memory"),  # float-ops build
    0x0C: _op("ifnlt", "s24", category="branch"),
    0x0D: _op("ifnle", "s24", category="branch"),
    0x0E: _op("ifngt", "s24", category="branch"),
    0x0F: _op("ifnge", "s24", category="branch"),
    0x10: _op("jump", "s24", category="branch"),
    0x11: _op("iftrue", "s24", category="branch"),
    0x12: _op("iffalse", "s24", category="branch"),
    0x13: _op("ifeq", "s24", category="branch"),
    0x14: _op("ifne", "s24", category="branch"),
    0x15: _op("iflt", "s24", category="branch"),
    0x16: _op("ifle", "s24", category="branch"),
    0x17: _op("ifgt", "s24", category="branch"),
    0x18: _op("ifge", "s24", category="branch"),
    0x19: _op("ifstricteq", "s24", category="branch"),
    0x1A: _op("ifstrictne", "s24", category="branch"),
    0x1B: _op("lookupswitch", "special_lookupswitch", category="branch"),
    0x1C: _op("pushwith", category="stack"),
    0x1D: _op("popscope", category="stack"),
    0x1E: _op("nextname", category="stack"),
    0x1F: _op("hasnext", category="stack"),
    0x20: _op("pushnull", category="stack"),
    0x21: _op("pushundefined", category="stack"),
    0x22: _op("pushfloat", "u30", category="stack"),  # float-ops build; u30 = float pool index
    0x23: _op("nextvalue", category="stack"),
    0x24: _op("pushbyte", "u8", category="stack"),
    0x25: _op("pushshort", "u30", category="stack"),
    0x26: _op("pushtrue", category="stack"),
    0x27: _op("pushfalse", category="stack"),
    0x28: _op("pushnan", category="stack"),
    0x29: _op("pop", category="stack"),
    0x2A: _op("dup", category="stack"),
    0x2B: _op("swap", category="stack"),
    0x2C: _op("pushstring", "u30", category="stack"),
    0x2D: _op("pushint", "u30", category="stack"),
    0x2E: _op("pushuint", "u30", category="stack"),
    0x2F: _op("pushdouble", "u30", category="stack"),
    0x30: _op("pushscope", category="stack"),
    0x31: _op("pushnamespace", "u30", category="stack"),
    0x32: _op("hasnext2", "u30", "u30", category="stack"),
    0x35: _op("li8", category="memory"),
    0x36: _op("li16", category="memory"),
    0x37: _op("li32", category="memory"),
    0x38: _op("lf32", category="memory"),
    0x39: _op("lf64", category="memory"),
    0x3A: _op("si8", category="memory"),
    0x3B: _op("si16", category="memory"),
    0x3C: _op("si32", category="memory"),
    0x3D: _op("sf32", category="memory"),
    0x3E: _op("sf64", category="memory"),
    0x40: _op("newfunction", "u30", category="call"),
    0x41: _op("call", "u30", category="call"),
    0x42: _op("construct", "u30", category="call"),
    0x43: _op("callmethod", "u30", "u30", category="call"),
    0x44: _op("callstatic", "u30", "u30", category="call"),
    0x45: _op("callsuper", "u30", "u30", category="call"),
    0x46: _op("callproperty", "u30", "u30", category="call"),
    0x47: _op("returnvoid", category="control"),
    0x48: _op("returnvalue", category="control"),
    0x49: _op("constructsuper", "u30", category="call"),  # argc only (avmplus opcodes.tbl opCount=1)
    0x4A: _op("constructprop", "u30", "u30", category="call"),
    0x4C: _op("callproplex", "u30", "u30", category="call"),
    0x4E: _op("callsupervoid", "u30", "u30", category="call"),
    0x4F: _op("callpropvoid", "u30", "u30", category="call"),
    0x50: _op("sxi1", category="convert"),
    0x51: _op("sxi8", category="convert"),
    0x52: _op("sxi16", category="convert"),
    0x52: _op("sxi16", category="convert"),
    0x53: _op("applytype", "u30", category="call"),
    0x54: _op("pushfloat4", "u30", category="stack"),  # float-ops build
    0x55: _op("newobject", "u30", category="object"),
    0x56: _op("newarray", "u30", category="object"),
    0x57: _op("newactivation", category="object"),
    0x58: _op("newclass", "u30", category="object"),
    0x59: _op("getdescendants", "u30", category="property"),
    0x5A: _op("newcatch", "u30", category="object"),
    0x5D: _op("findpropstrict", "u30", category="property"),
    0x5E: _op("findproperty", "u30", category="property"),
    0x5F: _op("finddef", "u30", category="property"),
    0x60: _op("getlex", "u30", category="property"),
    0x61: _op("setproperty", "u30", category="property"),
    0x62: _op("getlocal", "u30", category="local"),
    0x63: _op("setlocal", "u30", category="local"),
    0x64: _op("getglobalscope", category="property"),
    0x65: _op("getscopeobject", "u8", category="property"),  # U8ARG in avmplus
    0x66: _op("getproperty", "u30", category="property"),
    0x67: _op("getouterscope", "u30", category="property"),
    0x68: _op("initproperty", "u30", category="property"),
    0x6A: _op("deleteproperty", "u30", category="property"),
    0x6C: _op("getslot", "u30", category="property"),
    0x6D: _op("setslot", "u30", category="property"),
    0x6E: _op("getglobalslot", "u30", category="property"),
    0x6F: _op("setglobalslot", "u30", category="property"),
    0x70: _op("convert_s", category="convert"),
    0x71: _op("esc_xelem", category="convert"),
    0x72: _op("esc_xattr", category="convert"),
    0x73: _op("convert_i", category="convert"),
    0x74: _op("convert_u", category="convert"),
    0x75: _op("convert_d", category="convert"),
    0x76: _op("convert_b", category="convert"),
    0x77: _op("convert_o", category="convert"),
    0x78: _op("checkfilter", category="convert"),
    0x79: _op("convert_f", category="convert"),  # float-ops build
    0x7A: _op("unplus", category="convert"),  # float-ops build
    0x7B: _op("convert_f4", category="convert"),  # float-ops build
    0x80: _op("coerce", "u30", category="convert"),
    0x81: _op("coerce_b", category="convert"),  # alias of convert_b
    0x82: _op("coerce_a", category="convert"),
    0x83: _op("coerce_i", category="convert"),  # alias of convert_i
    0x84: _op("coerce_d", category="convert"),  # alias of convert_d
    0x85: _op("coerce_s", category="convert"),
    0x86: _op("astype", "u30", category="convert"),
    0x87: _op("astypelate", category="convert"),
    0x88: _op("coerce_u", category="convert"),  # alias of convert_u
    0x89: _op("coerce_o", category="convert"),  # alias of convert_o
    0x90: _op("negate", category="arith"),
    0x91: _op("increment", category="arith"),
    0x92: _op("inclocal", "u30", category="arith"),
    0x93: _op("decrement", category="arith"),
    0x94: _op("declocal", "u30", category="arith"),
    0x95: _op("typeof", category="convert"),
    0x96: _op("not", category="arith"),
    0x97: _op("bitnot", category="bit"),
    0xA0: _op("add", category="arith"),
    0xA1: _op("subtract", category="arith"),
    0xA2: _op("multiply", category="arith"),
    0xA3: _op("divide", category="arith"),
    0xA4: _op("modulo", category="arith"),
    0xA5: _op("lshift", category="bit"),
    0xA6: _op("rshift", category="bit"),
    0xA7: _op("urshift", category="bit"),
    0xA8: _op("bitand", category="bit"),
    0xA9: _op("bitor", category="bit"),
    0xAA: _op("bitxor", category="bit"),
    0xAB: _op("equals", category="compare"),
    0xAC: _op("strictequals", category="compare"),
    0xAD: _op("lessthan", category="compare"),
    0xAE: _op("lessequals", category="compare"),
    0xAF: _op("greaterthan", category="compare"),
    0xB0: _op("greaterequals", category="compare"),
    0xB1: _op("instanceof", category="compare"),
    0xB2: _op("istype", "u30", category="convert"),
    0xB3: _op("astypelate", category="convert"),  # alias kept for safety; real name below
    0xB3: _op("istypelate", category="convert"),
    0xB4: _op("in", category="compare"),
    0xC0: _op("increment_i", category="arith"),
    0xC1: _op("decrement_i", category="arith"),
    0xC2: _op("inclocal_i", "u30", category="arith"),
    0xC3: _op("declocal_i", "u30", category="arith"),
    0xC4: _op("negate_i", category="arith"),
    0xC5: _op("add_i", category="arith"),
    0xC6: _op("subtract_i", category="arith"),
    0xC7: _op("multiply_i", category="arith"),
    0xD0: _op("getlocal_0", category="local"),
    0xD1: _op("getlocal_1", category="local"),
    0xD2: _op("getlocal_2", category="local"),
    0xD3: _op("getlocal_3", category="local"),
    0xD4: _op("setlocal_0", category="local"),
    0xD5: _op("setlocal_1", category="local"),
    0xD6: _op("setlocal_2", category="local"),
    0xD7: _op("setlocal_3", category="local"),
    0xEF: _op("debug", "special_debug", category="debug"),
    0xF0: _op("debugline", "u30", category="debug"),
    0xF1: _op("debugfile", "u30", category="debug"),
    0xF2: _op("bkptline", "u30", category="debug"),
    0xF3: _op("timestamp", category="debug"),
}

# Canonical name for 0xB3
OPCODES[0xB3] = _op("istypelate", category="convert")

# Mnemonic -> opcode (first wins for aliases)
MNEMONIC_TO_OPCODE: Dict[str, int] = {}
for _code, _info in OPCODES.items():
    MNEMONIC_TO_OPCODE.setdefault(_info.name, _code)

# Operand-type helpers used by the disassembler
U8_OPS = frozenset(c for c, i in OPCODES.items() if i.operands == ("u8",))
S24_OPS = frozenset(
    c
    for c, i in OPCODES.items()
    if i.operands == ("s24",) or i.name.startswith("if") or i.name == "jump"
)


def opcode_name(code: int) -> str:
    info = OPCODES.get(code)
    return info.name if info else f"unknown_0x{code:02x}"


def is_branch(code: int) -> bool:
    info = OPCODES.get(code)
    return bool(info and info.category == "branch")
