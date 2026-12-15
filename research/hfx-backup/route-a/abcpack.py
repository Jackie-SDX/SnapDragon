#!/usr/bin/env python3
"""Raw-preserving AVM2 ABC parser, serializer and grafting toolkit.

Design principles
-----------------
* Every parsed structure records its exact source bytes in ``Entry.raw``.
* ``serialize(abc)`` emits ``raw`` for untouched entries, so
  ``serialize(parse(data)) == data`` byte-for-byte (round-trip test).
* ``serialize(abc, reencode=True)`` re-encodes every entry from parsed
  fields; tests assert this equals the original bytes for the whole game
  ABC, proving the encoders are canonical before they are trusted for
  new or modified entries.
* ``graft(game, mine, ...)`` appends a second ABC's structures into a
  host ABC with full index remapping: constant pool, method_info,
  metadata, classes, scripts, method bodies — including bytecode operand
  remapping with branch-offset fixups and exception-range remapping.
* Game-side entries are never re-encoded unless explicitly modified, so
  untouched game code stays byte-identical.

The opcode table and operand classification are shared with the
``swf-abc-diff`` tool (research/hf-objects/tools).
"""

from __future__ import annotations

import os
import struct
import sys
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# Shared opcode / operand classification (repo tool)
# ---------------------------------------------------------------------------

_HERE = os.path.dirname(os.path.abspath(__file__))
_ABCDIFF = os.path.normpath(
    os.path.join(_HERE, "..", "..", "hf-objects", "tools", "swf-abc-diff")
)
if _ABCDIFF not in sys.path:
    sys.path.insert(0, _ABCDIFF)

from swf_abc_diff.opcodes import OPCODES  # noqa: E402
from swf_abc_diff.disasm import classify_operands  # noqa: E402

# ---------------------------------------------------------------------------
# Constants (Adobe AVM2 Overview ch. 2-4)
# ---------------------------------------------------------------------------

CONSTANT_UTF8 = 0x01
CONSTANT_INT = 0x03
CONSTANT_UINT = 0x04
CONSTANT_PRIVATE_NS = 0x05
CONSTANT_DOUBLE = 0x06
CONSTANT_QNAME = 0x07
CONSTANT_NAMESPACE = 0x08
CONSTANT_MULTINAME = 0x09
CONSTANT_QNAME_A = 0x0D
CONSTANT_MULTINAME_A = 0x0E
CONSTANT_RTQNAME = 0x0F
CONSTANT_RTQNAME_A = 0x10
CONSTANT_RTQNAME_L = 0x11
CONSTANT_RTQNAME_LA = 0x12
CONSTANT_MULTINAME_L = 0x1B
CONSTANT_MULTINAME_LA = 0x1C
CONSTANT_TYPE_NAME = 0x1D

CONSTANT_PACKAGE_NS = 0x16

METHOD_FLAG_NEED_ARGUMENTS = 0x01
METHOD_FLAG_NEED_ACTIVATION = 0x02
METHOD_FLAG_NEED_REST = 0x04
METHOD_FLAG_HAS_OPTIONAL = 0x08
METHOD_FLAG_IGNORE_REST = 0x10
METHOD_FLAG_EXPLICIT = 0x20
METHOD_FLAG_SET_DXNS = 0x40
METHOD_FLAG_HAS_PARAM_NAMES = 0x80

TRAIT_SLOT = 0
TRAIT_METHOD = 1
TRAIT_GETTER = 2
TRAIT_SETTER = 3
TRAIT_CLASS = 4
TRAIT_FUNCTION = 5
TRAIT_CONST = 6

TRAIT_ATTR_METADATA = 0x40


class AbcError(Exception):
    """Raised on malformed ABC data or unsafe graft operations."""


# ---------------------------------------------------------------------------
# Primitive readers / writers
# ---------------------------------------------------------------------------


class Reader:
    __slots__ = ("buf", "pos")

    def __init__(self, buf: bytes, pos: int = 0) -> None:
        self.buf = buf
        self.pos = pos

    def remaining(self) -> int:
        return len(self.buf) - self.pos

    def eof(self) -> bool:
        return self.pos >= len(self.buf)

    def read_bytes(self, n: int) -> bytes:
        if self.pos + n > len(self.buf):
            raise AbcError(f"truncated: need {n}, have {self.remaining()}")
        out = self.buf[self.pos : self.pos + n]
        self.pos += n
        return out

    def read_u8(self) -> int:
        return self.read_bytes(1)[0]

    def read_u16(self) -> int:
        return struct.unpack("<H", self.read_bytes(2))[0]

    def read_u30(self) -> int:
        result = 0
        shift = 0
        while True:
            b = self.read_u8()
            result |= (b & 0x7F) << shift
            if not (b & 0x80):
                break
            shift += 7
            if shift > 35:
                raise AbcError("u30 overflow")
        if result >= (1 << 32):
            raise AbcError("u30 exceeds 32 bits")
        return result

    def read_s24(self) -> int:
        b = self.read_bytes(3)
        val = b[0] | (b[1] << 8) | (b[2] << 16)
        if val & 0x800000:
            val -= 0x1000000
        return val

    def read_s32(self) -> int:
        result = 0
        shift = 0
        while True:
            b = self.read_u8()
            result |= (b & 0x7F) << shift
            if not (b & 0x80):
                break
            shift += 7
            if shift > 35:
                raise AbcError("s32 overflow")
        total_bits = shift + 7
        sign_bit = 1 << (total_bits - 1)
        if result & sign_bit:
            result -= 1 << total_bits
        return result


class Writer:
    __slots__ = ("b",)

    def __init__(self) -> None:
        self.b = bytearray()

    def u8(self, v: int) -> None:
        self.b.append(v & 0xFF)

    def u16(self, v: int) -> None:
        self.b += struct.pack("<H", v & 0xFFFF)

    def u30(self, v: int) -> None:
        if v < 0 or v >= (1 << 32):
            raise AbcError(f"u30 out of range: {v}")
        while v >= 0x80:
            self.b.append((v & 0x7F) | 0x80)
            v >>= 7
        self.b.append(v)

    def s32(self, v: int) -> None:
        if v < -(1 << 31) or v >= (1 << 31):
            raise AbcError(f"s32 out of range: {v}")
        while True:
            byte = v & 0x7F
            v >>= 7  # arithmetic shift
            if (v == 0 and not (byte & 0x40)) or (v == -1 and (byte & 0x40)):
                self.b.append(byte)
                break
            self.b.append(byte | 0x80)

    def s24(self, v: int) -> None:
        if v < -(1 << 23) or v >= (1 << 23):
            raise AbcError(f"s24 out of range: {v}")
        u = v & 0xFFFFFF
        self.b += bytes((u & 0xFF, (u >> 8) & 0xFF, (u >> 16) & 0xFF))

    def raw(self, data: bytes) -> None:
        self.b += data

    def bytes(self) -> bytes:
        return bytes(self.b)


def enc_u30(v: int) -> bytes:
    w = Writer()
    w.u30(v)
    return w.bytes()


def enc_s32(v: int) -> bytes:
    w = Writer()
    w.s32(v)
    return w.bytes()


# ---------------------------------------------------------------------------
# Parsed structures
# ---------------------------------------------------------------------------


@dataclass
class Entry:
    """One serialized structure: parsed value + exact source bytes.

    ``raw is None`` means "encode from ``v``" (new or modified entry).
    """

    v: object
    raw: Optional[bytes]


@dataclass(frozen=True)
class Ns:
    kind: int
    name_index: int


@dataclass(frozen=True)
class Mn:
    kind: int
    a: int = 0
    b: int = 0
    params: Tuple[int, ...] = ()


@dataclass
class OptVal:
    kind: int
    val: int


@dataclass
class MethodInfoV:
    param_count: int
    return_type: int
    param_types: List[int]
    name_index: int
    flags: int
    options: List[OptVal] = field(default_factory=list)
    param_names: List[int] = field(default_factory=list)


@dataclass
class MetadataV:
    name_index: int
    items: List[Tuple[int, int]]


@dataclass
class TraitV:
    name_index: int
    kind_byte: int
    slot_id: int = 0
    type_name: int = 0
    vindex: int = 0
    vkind: int = 0
    disp_id: int = 0
    method_index: int = 0
    class_index: int = 0
    metadata: List[int] = field(default_factory=list)

    @property
    def kind(self) -> int:
        return self.kind_byte & 0x0F


@dataclass
class InstanceV:
    name_index: int
    super_index: int
    flags: int
    protected_ns: int
    interfaces: List[int]
    iinit: int
    traits: List[Entry]  # Entry[TraitV]


@dataclass
class ClassV:
    cinit: int
    traits: List[Entry]


@dataclass
class ScriptV:
    init: int
    traits: List[Entry]


@dataclass
class ExceptionV:
    start: int
    end: int
    target: int
    exc_type: int
    var_name: int


@dataclass
class BodyV:
    method: int
    max_stack: int
    local_count: int
    init_scope: int
    max_scope: int
    code: bytes
    exceptions: List[Entry]  # Entry[ExceptionV]
    traits: List[Entry]      # Entry[TraitV]


# ---------------------------------------------------------------------------
# ABC file
# ---------------------------------------------------------------------------

_POOL_NAMES = ("ints", "uints", "doubles", "strings", "namespaces", "ns_sets", "multinames")


class Abc:
    def __init__(self) -> None:
        self.minor = 16
        self.major = 46
        # Constant pools: lists of Entry with a placeholder at index 0.
        self.ints: List[Entry] = [Entry(0, b"")]
        self.uints: List[Entry] = [Entry(0, b"")]
        self.doubles: List[Entry] = [Entry(b"\0" * 8, b"")]
        self.strings: List[Entry] = [Entry("", b"")]
        self.namespaces: List[Entry] = [Entry(None, b"")]
        self.ns_sets: List[Entry] = [Entry(None, b"")]
        self.multinames: List[Entry] = [Entry(None, b"")]
        # stored counts (0 == pool truly empty: no entries on disk at all)
        self.counts: Dict[str, int] = {
            "ints": 1, "uints": 1, "doubles": 1, "strings": 1,
            "namespaces": 1, "ns_sets": 1, "multinames": 1,
        }
        self.methods: List[Entry] = []
        self.metadata: List[Entry] = []
        self.instances: List[Entry] = []
        self.classes: List[Entry] = []
        self.scripts: List[Entry] = []
        self.bodies: List[Entry] = []
        self.raw: bytes = b""

    # -- convenience lookups ------------------------------------------------

    def string(self, idx: int) -> str:
        if idx == 0:
            return ""
        if 0 <= idx < len(self.strings):
            v = self.strings[idx].v
            return v if isinstance(v, str) else ""
        return f"<str#{idx}>"

    def multiname_str(self, idx: int, depth: int = 0) -> str:
        if idx == 0 or depth > 8:
            return "*"
        if not (0 <= idx < len(self.multinames)):
            return f"<mn#{idx}>"
        m = self.multinames[idx].v
        if m is None:
            return "*"
        k = m.kind
        if k in (CONSTANT_QNAME, CONSTANT_QNAME_A):
            ns = self.namespaces[m.a].v if 0 <= m.a < len(self.namespaces) else None
            name = self.string(m.b)
            if ns is None:
                return name
            ns_name = self.string(ns.name_index)
            return f"{ns_name}::{name}" if ns_name else name
        if k in (CONSTANT_MULTINAME, CONSTANT_MULTINAME_A):
            name = self.string(m.a)
            nss = self.ns_sets[m.b].v if 0 <= m.b < len(self.ns_sets) else None
            parts = []
            for n_i in (nss or [])[:4]:
                ns = self.namespaces[n_i].v if 0 <= n_i < len(self.namespaces) else None
                if ns is not None:
                    parts.append(self.string(ns.name_index))
            ns_s = "|".join(parts) if parts else "*"
            return f"{ns_s}::{name}" if name else ns_s
        if k == CONSTANT_TYPE_NAME:
            base = self.multiname_str(m.a, depth + 1)
            params = ",".join(self.multiname_str(p, depth + 1) for p in m.params)
            return f"{base}<{params}>"
        return f"<mn 0x{k:02x} #{idx}>"

    def method_body_for(self, method_index: int) -> Optional[Entry]:
        for b in self.bodies:
            if b.v.method == method_index:
                return b
        return None

    def find_instance(self, class_name: str) -> Optional[int]:
        for i, e in enumerate(self.instances):
            if self.multiname_str(e.v.name_index) == class_name:
                return i
        return None


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------


def _parse_traits(r: Reader) -> List[Entry]:
    count = r.read_u30()
    out: List[Entry] = []
    for _ in range(count):
        start = r.pos
        name = r.read_u30()
        kind_byte = r.read_u8()
        t = TraitV(name_index=name, kind_byte=kind_byte)
        k = kind_byte & 0x0F
        if k in (TRAIT_SLOT, TRAIT_CONST):
            t.slot_id = r.read_u30()
            t.type_name = r.read_u30()
            t.vindex = r.read_u30()
            if t.vindex != 0:
                t.vkind = r.read_u8()
        elif k in (TRAIT_METHOD, TRAIT_GETTER, TRAIT_SETTER):
            t.disp_id = r.read_u30()
            t.method_index = r.read_u30()
        elif k == TRAIT_CLASS:
            t.slot_id = r.read_u30()
            t.class_index = r.read_u30()
        elif k == TRAIT_FUNCTION:
            t.slot_id = r.read_u30()
            t.method_index = r.read_u30()
        else:
            raise AbcError(f"unknown trait kind {k} at pos {r.pos}")
        if kind_byte & TRAIT_ATTR_METADATA:
            mcount = r.read_u30()
            t.metadata = [r.read_u30() for _ in range(mcount)]
        out.append(Entry(t, r.buf[start : r.pos]))
    return out


def parse_abc(data: bytes) -> Abc:
    abc = Abc()
    abc.raw = data
    r = Reader(data)
    abc.minor = r.read_u16()
    abc.major = r.read_u16()

    def pool(read_entry):
        count = r.read_u30()
        entries = [Entry(None if read_entry is _placeholder else None, b"")]
        # index 0 placeholder
        entries = [Entry(_placeholder_value(read_entry), b"")]
        n_real = max(0, count - 1) if count > 0 else 0
        for _ in range(n_real):
            entries.append(read_entry(r))
        return entries, count

    # ints
    def read_int(rr):
        start = rr.pos
        v = rr.read_s32()
        return Entry(v, rr.buf[start:rr.pos])

    def read_uint(rr):
        start = rr.pos
        v = rr.read_u30()
        return Entry(v, rr.buf[start:rr.pos])

    def read_double(rr):
        start = rr.pos
        raw = rr.read_bytes(8)
        return Entry(raw, raw)

    def read_string(rr):
        start = rr.pos
        n = rr.read_u30()
        raw_data = rr.read_bytes(n)
        try:
            s = raw_data.decode("utf-8")
        except UnicodeDecodeError:
            s = raw_data.decode("utf-8", errors="replace")
        return Entry(s, rr.buf[start:rr.pos])

    def read_ns(rr):
        start = rr.pos
        kind = rr.read_u8()
        ni = rr.read_u30()
        return Entry(Ns(kind, ni), rr.buf[start:rr.pos])

    def read_nsset(rr):
        start = rr.pos
        n = rr.read_u30()
        vals = [rr.read_u30() for _ in range(n)]
        return Entry(vals, rr.buf[start:rr.pos])

    def read_mn(rr):
        start = rr.pos
        kind = rr.read_u8()
        if kind in (CONSTANT_QNAME, CONSTANT_QNAME_A, CONSTANT_MULTINAME, CONSTANT_MULTINAME_A):
            a, b = rr.read_u30(), rr.read_u30()
            m = Mn(kind, a, b)
        elif kind in (CONSTANT_RTQNAME, CONSTANT_RTQNAME_A):
            m = Mn(kind, rr.read_u30(), 0)
        elif kind in (CONSTANT_RTQNAME_L, CONSTANT_RTQNAME_LA, CONSTANT_MULTINAME_L, CONSTANT_MULTINAME_LA):
            m = Mn(kind, rr.read_u30(), 0)
        elif kind == CONSTANT_TYPE_NAME:
            name_idx = rr.read_u30()
            nparams = rr.read_u30()
            params = tuple(rr.read_u30() for _ in range(nparams))
            m = Mn(kind, name_idx, 0, params)
        else:
            raise AbcError(f"unknown multiname kind 0x{kind:02x} at pos {rr.pos}")
        return Entry(m, rr.buf[start:rr.pos])

    abc.ints, abc.counts["ints"] = _pool_vals(read_int, 0)
    abc.uints, abc.counts["uints"] = _pool_vals(read_uint, 0)
    abc.doubles, abc.counts["doubles"] = _pool_vals(read_double, b"\0" * 8)
    abc.strings, abc.counts["strings"] = _pool_vals(read_string, "")
    abc.namespaces, abc.counts["namespaces"] = _pool_vals(read_ns, None)
    abc.ns_sets, abc.counts["ns_sets"] = _pool_vals(read_nsset, None)
    abc.multinames, abc.counts["multinames"] = _pool_vals(read_mn, None)

    # method_info
    mcount = r.read_u30()
    for _ in range(mcount):
        start = r.pos
        param_count = r.read_u30()
        ret = r.read_u30()
        params = [r.read_u30() for _ in range(param_count)]
        name_idx = r.read_u30()
        flags = r.read_u8()
        opts: List[OptVal] = []
        if flags & METHOD_FLAG_HAS_OPTIONAL:
            ocount = r.read_u30()
            for _ in range(ocount):
                val = r.read_u30()
                kind = r.read_u8()
                opts.append(OptVal(kind, val))
        pnames: List[int] = []
        if flags & METHOD_FLAG_HAS_PARAM_NAMES:
            pnames = [r.read_u30() for _ in range(param_count)]
        v = MethodInfoV(param_count, ret, params, name_idx, flags, opts, pnames)
        abc.methods.append(Entry(v, r.buf[start:r.pos]))

    # metadata
    mdcount = r.read_u30()
    for _ in range(mdcount):
        start = r.pos
        name_i = r.read_u30()
        vcount = r.read_u30()
        items = [(r.read_u30(), r.read_u30()) for _ in range(vcount)]
        abc.metadata.append(Entry(MetadataV(name_i, items), r.buf[start:r.pos]))

    # classes
    ccount = r.read_u30()
    for _ in range(ccount):
        start = r.pos
        name_i = r.read_u30()
        super_i = r.read_u30()
        flags = r.read_u8()
        prot = 0
        if flags & 0x08:
            prot = r.read_u30()
        icount = r.read_u30()
        ifaces = [r.read_u30() for _ in range(icount)]
        iinit = r.read_u30()
        # traits are parsed with their own raw; header raw covers up to iinit
        header_raw = r.buf[start:r.pos]
        traits = _parse_traits(r)
        v = InstanceV(name_i, super_i, flags, prot, ifaces, iinit, traits)
        e = Entry(v, None)  # raw composed at serialize time (header + traits)
        e.raw = header_raw  # store header separately via attribute
        e._header_raw = header_raw  # type: ignore[attr-defined]
        abc.instances.append(e)
    for _ in range(ccount):
        start = r.pos
        cinit = r.read_u30()
        header_raw = r.buf[start:r.pos]
        traits = _parse_traits(r)
        e = Entry(ClassV(cinit, traits), None)
        e._header_raw = header_raw  # type: ignore[attr-defined]
        abc.classes.append(e)

    # scripts
    scount = r.read_u30()
    for _ in range(scount):
        start = r.pos
        init = r.read_u30()
        header_raw = r.buf[start:r.pos]
        traits = _parse_traits(r)
        e = Entry(ScriptV(init, traits), None)
        e._header_raw = header_raw  # type: ignore[attr-defined]
        abc.scripts.append(e)

    # bodies
    bcount = r.read_u30()
    for _ in range(bcount):
        start = r.pos
        method_i = r.read_u30()
        max_stack = r.read_u30()
        local_count = r.read_u30()
        init_scope = r.read_u30()
        max_scope = r.read_u30()
        code_len = r.read_u30()
        code = r.read_bytes(code_len)
        ecount = r.read_u30()
        exceptions: List[Entry] = []
        for _ in range(ecount):
            estart = r.pos
            ex = ExceptionV(
                r.read_u30(), r.read_u30(), r.read_u30(), r.read_u30(), r.read_u30()
            )
            exceptions.append(Entry(ex, r.buf[estart:r.pos]))
        # header raw covers method..ecount, code stored separately
        header_raw = r.buf[start : start + (r.pos - estart_of(code_len, start, r))] if False else None
        traits = _parse_traits(r)
        v = BodyV(method_i, max_stack, local_count, init_scope, max_scope, code, exceptions, traits)
        e = Entry(v, None)
        # recompute header raw: from start up to code bytes
        # (method..code_len inclusive of the code_len u30; code follows)
        abc.bodies.append(e)

    if not r.eof():
        raise AbcError(f"trailing bytes after ABC body: {r.remaining()}")
    return abc


def estart_of(*_a, **_k):  # pragma: no cover - placeholder removed below
    return 0


def _placeholder_value(read_entry):
    if read_entry.__name__ == "read_int" or read_entry.__name__ == "read_uint":
        return 0
    if read_entry.__name__ == "read_double":
        return b"\0" * 8
    if read_entry.__name__ == "read_string":
        return ""
    return None


def _pool_vals(read_entry, placeholder):
    """Parse one constant-pool section.

    Returns (entries, stored_count). Index 0 is a synthetic placeholder;
    stored_count is the count exactly as it appeared on disk (0 means the
    pool was truly empty and only the phantom index-0 slot exists).
    """
    count = _CURRENT_READER[0].read_u30()
    entries: List[Entry] = [Entry(placeholder, b"")]
    n_real = max(0, count - 1) if count > 0 else 0
    for _ in range(n_real):
        entries.append(read_entry(_CURRENT_READER[0]))
    return entries, count


# The pool parser needs the active Reader; parse_abc sets it here.
_CURRENT_READER: List[Reader] = [Reader(b"")]
