#!/usr/bin/env python3
"""Raw-preserving AVM2 ABC parser, serializer and grafting toolkit.

Design principles
-----------------
* Every parsed structure records its exact source bytes in ``Entry.raw``.
* ``serialize(abc)`` emits ``raw`` for untouched entries, so
  ``serialize(parse(data)) == data`` byte-for-byte (round-trip test).
* ``serialize(abc, reencode=True)`` re-encodes structural entries from
  parsed fields; tests assert this equals the original bytes for the whole
  game ABC, proving the encoders are canonical before they are trusted for
  new or modified entries.
* ``graft(game, mine)`` appends a second ABC's structures into a host ABC
  with full index remapping: constant pool, method_info, metadata,
  classes, scripts, method bodies — including bytecode operand remapping
  with branch-offset fixups and exception-range remapping.
* Game-side entries are never re-encoded unless explicitly modified, so
  untouched game code stays byte-identical.

Self-contained pools (ints/uints/doubles/strings) are always copied as
raw bytes — their encoding carries no cross-references. Structured pools
(namespaces/ns_sets/multinames) and all later sections are re-encoded
from fields when new or modified.

The opcode table and operand classification are shared with the
``swf-abc-diff`` tool (research/hf-objects/tools).
"""

from __future__ import annotations

import os
import struct
import sys
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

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

CONSTANT_INT = 0x03
CONSTANT_UINT = 0x04
CONSTANT_DOUBLE = 0x06
CONSTANT_QNAME = 0x07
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

METHOD_FLAG_HAS_OPTIONAL = 0x08
METHOD_FLAG_HAS_PARAM_NAMES = 0x80

TRAIT_SLOT = 0
TRAIT_METHOD = 1
TRAIT_GETTER = 2
TRAIT_SETTER = 3
TRAIT_CLASS = 4
TRAIT_FUNCTION = 5
TRAIT_CONST = 6

TRAIT_ATTR_METADATA = 0x40

_POOL_NAMES = (
    "ints",
    "uints",
    "doubles",
    "strings",
    "namespaces",
    "ns_sets",
    "multinames",
)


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


# ---------------------------------------------------------------------------
# Parsed structures
# ---------------------------------------------------------------------------


@dataclass
class Entry:
    """One serialized structure: parsed value + exact source bytes.

    ``raw is None`` means "encode from ``v``" (new or modified entry).
    ``raw is not None`` and ``raw == b""`` marks the index-0 placeholder
    of a constant pool (never written to disk).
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
    traits: List[Entry]  # Entry[TraitV]


@dataclass
class ScriptV:
    init: int
    traits: List[Entry]  # Entry[TraitV]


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


class Abc:
    def __init__(self) -> None:
        self.minor = 16
        self.major = 46
        # Constant pools: lists of Entry with a synthetic placeholder at 0.
        self.ints: List[Entry] = [Entry(0, b"")]
        self.uints: List[Entry] = [Entry(0, b"")]
        self.doubles: List[Entry] = [Entry(b"\0" * 8, b"")]
        self.strings: List[Entry] = [Entry("", b"")]
        self.namespaces: List[Entry] = [Entry(None, b"")]
        self.ns_sets: List[Entry] = [Entry(None, b"")]
        self.multinames: List[Entry] = [Entry(None, b"")]
        # stored counts exactly as they appear on disk; 0 == truly empty pool
        self.counts: Dict[str, int] = {name: 1 for name in _POOL_NAMES}
        self.methods: List[Entry] = []
        self.metadata: List[Entry] = []
        self.instances: List[Entry] = []
        self.classes: List[Entry] = []
        self.scripts: List[Entry] = []
        self.bodies: List[Entry] = []
        self.raw: bytes = b""

    # -- convenience lookups ------------------------------------------------

    @property
    def constant_pool(self) -> "_CpView":
        """Adapter exposing the swf-abc-diff ConstantPool interface, so the
        shared disassembler (disasm.py) can resolve operands against this
        parser's structures."""
        if getattr(self, "_cpview", None) is None:
            self._cpview = _CpView(self)  # type: ignore[attr-defined]
        return self._cpview

    def string(self, idx: int) -> str:
        if idx == 0:
            return ""
        if 0 <= idx < len(self.strings):
            v = self.strings[idx].v
            return v if isinstance(v, str) else ""
        return f"<str#{idx}>"

    def namespace(self, idx: int) -> Optional[Ns]:
        if 0 <= idx < len(self.namespaces):
            v = self.namespaces[idx].v
            return v if isinstance(v, Ns) else None
        return None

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
            ns = self.namespace(m.a)
            name = self.string(m.b)
            if ns is None:
                return name
            ns_name = self.string(ns.name_index)
            return f"{ns_name}::{name}" if ns_name else name
        if k in (CONSTANT_MULTINAME, CONSTANT_MULTINAME_A):
            name = self.string(m.a)
            if 0 <= m.b < len(self.ns_sets):
                nss = self.ns_sets[m.b].v or []
            else:
                nss = []
            parts = []
            for n_i in nss[:4]:
                ns = self.namespace(n_i)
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

    def trait_method_index(self, instance_idx: int, trait_name: str) -> Optional[int]:
        """Method index of a method/getter/setter trait on an instance."""
        inst = self.instances[instance_idx].v
        assert isinstance(inst, InstanceV)
        for t in inst.traits:
            tv = t.v
            assert isinstance(tv, TraitV)
            if self.multiname_str(tv.name_index) == trait_name and tv.kind in (
                TRAIT_METHOD,
                TRAIT_GETTER,
                TRAIT_SETTER,
            ):
                return tv.method_index
        return None

    def class_trait_method_index(self, instance_idx: int, trait_name: str) -> Optional[int]:
        """Method index of a *static* method trait on the class."""
        cls = self.classes[instance_idx].v
        assert isinstance(cls, ClassV)
        for t in cls.traits:
            tv = t.v
            assert isinstance(tv, TraitV)
            if self.multiname_str(tv.name_index) == trait_name and tv.kind in (
                TRAIT_METHOD,
                TRAIT_GETTER,
                TRAIT_SETTER,
            ):
                return tv.method_index
        return None

    # -- append helpers (used by graft / hook) ------------------------------

    def cp_add_string(self, s: str) -> int:
        for i, e in enumerate(self.strings):
            if i > 0 and e.v == s:
                return i
        idx = len(self.strings)
        self.strings.append(Entry(s, None))
        self.counts["strings"] = len(self.strings)
        return idx

    def cp_add_namespace(self, kind: int, name_index: int) -> int:
        for i, e in enumerate(self.namespaces):
            if i > 0 and e.v == Ns(kind, name_index):
                return i
        idx = len(self.namespaces)
        self.namespaces.append(Entry(Ns(kind, name_index), None))
        self.counts["namespaces"] = len(self.namespaces)
        return idx

    def cp_add_qname(self, ns_index: int, name_index: int) -> int:
        for i, e in enumerate(self.multinames):
            if i > 0 and e.v == Mn(CONSTANT_QNAME, ns_index, name_index):
                return i
        idx = len(self.multinames)
        self.multinames.append(Entry(Mn(CONSTANT_QNAME, ns_index, name_index), None))
        self.counts["multinames"] = len(self.multinames)
        return idx

    def find_public_ns(self) -> int:
        """Index of the public package namespace (kind 0x16, name '')."""
        for i, e in enumerate(self.namespaces):
            if i == 0:
                continue
            v = e.v
            if isinstance(v, Ns) and v.kind == CONSTANT_PACKAGE_NS and v.name_index == 0:
                return i
        # fall back: any namespace whose name is ''
        for i, e in enumerate(self.namespaces):
            if i == 0:
                continue
            v = e.v
            if isinstance(v, Ns) and self.string(v.name_index) == "":
                return i
        raise AbcError("public namespace not found in constant pool")


# ---------------------------------------------------------------------------
# Constant-pool view (swf-abc-diff compatibility)
# ---------------------------------------------------------------------------


class _CpView:
    """Read-only view over Abc pools with the swf-abc-diff API."""

    __slots__ = ("_a",)

    def __init__(self, abc: Abc) -> None:
        self._a = abc

    def string(self, idx: int) -> str:
        return self._a.string(idx)

    def namespace(self, idx: int):
        return self._a.namespace(idx)

    def multiname_str(self, idx: int, depth: int = 0) -> str:
        return self._a.multiname_str(idx, depth)

    @property
    def ints(self) -> List[int]:
        return [e.v if isinstance(e.v, int) else 0 for e in self._a.ints]

    @property
    def uints(self) -> List[int]:
        return [e.v if isinstance(e.v, int) else 0 for e in self._a.uints]

    @property
    def doubles(self) -> List[float]:
        out = []
        for e in self._a.doubles:
            if isinstance(e.v, (bytes, bytearray)) and len(e.v) == 8:
                out.append(struct.unpack("<d", e.v)[0])
            else:
                out.append(0.0)
        return out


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

    def pool(read_entry, placeholder):
        count = r.read_u30()
        entries: List[Entry] = [Entry(placeholder, b"")]
        n_real = max(0, count - 1) if count > 0 else 0
        for _ in range(n_real):
            entries.append(read_entry())
        return entries, count

    def read_int():
        start = r.pos
        v = r.read_s32()
        return Entry(v, r.buf[start : r.pos])

    def read_uint():
        start = r.pos
        v = r.read_u30()
        return Entry(v, r.buf[start : r.pos])

    def read_double():
        raw = r.read_bytes(8)
        return Entry(raw, raw)

    def read_string():
        start = r.pos
        n = r.read_u30()
        raw_data = r.read_bytes(n)
        try:
            s = raw_data.decode("utf-8")
        except UnicodeDecodeError:
            s = raw_data.decode("utf-8", errors="replace")
        return Entry(s, r.buf[start : r.pos])

    def read_ns():
        start = r.pos
        kind = r.read_u8()
        ni = r.read_u30()
        return Entry(Ns(kind, ni), r.buf[start : r.pos])

    def read_nsset():
        start = r.pos
        n = r.read_u30()
        vals = [r.read_u30() for _ in range(n)]
        return Entry(vals, r.buf[start : r.pos])

    def read_mn():
        start = r.pos
        kind = r.read_u8()
        if kind in (
            CONSTANT_QNAME,
            CONSTANT_QNAME_A,
            CONSTANT_MULTINAME,
            CONSTANT_MULTINAME_A,
        ):
            a, b = r.read_u30(), r.read_u30()
            m = Mn(kind, a, b)
        elif kind in (CONSTANT_RTQNAME, CONSTANT_RTQNAME_A):
            m = Mn(kind, r.read_u30(), 0)
        elif kind in (
            CONSTANT_RTQNAME_L,
            CONSTANT_RTQNAME_LA,
            CONSTANT_MULTINAME_L,
            CONSTANT_MULTINAME_LA,
        ):
            m = Mn(kind, r.read_u30(), 0)
        elif kind == CONSTANT_TYPE_NAME:
            name_idx = r.read_u30()
            nparams = r.read_u30()
            params = tuple(r.read_u30() for _ in range(nparams))
            m = Mn(kind, name_idx, 0, params)
        else:
            raise AbcError(f"unknown multiname kind 0x{kind:02x} at pos {r.pos}")
        return Entry(m, r.buf[start : r.pos])

    abc.ints, abc.counts["ints"] = pool(read_int, 0)
    abc.uints, abc.counts["uints"] = pool(read_uint, 0)
    abc.doubles, abc.counts["doubles"] = pool(read_double, b"\0" * 8)
    abc.strings, abc.counts["strings"] = pool(read_string, "")
    abc.namespaces, abc.counts["namespaces"] = pool(read_ns, None)
    abc.ns_sets, abc.counts["ns_sets"] = pool(read_nsset, None)
    abc.multinames, abc.counts["multinames"] = pool(read_mn, None)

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
        abc.methods.append(Entry(v, r.buf[start : r.pos]))

    # metadata
    mdcount = r.read_u30()
    for _ in range(mdcount):
        start = r.pos
        name_i = r.read_u30()
        vcount = r.read_u30()
        items = [(r.read_u30(), r.read_u30()) for _ in range(vcount)]
        abc.metadata.append(Entry(MetadataV(name_i, items), r.buf[start : r.pos]))

    # classes: all instance_info, then all class_info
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
        traits = _parse_traits(r)
        v = InstanceV(name_i, super_i, flags, prot, ifaces, iinit, traits)
        abc.instances.append(Entry(v, r.buf[start : r.pos]))
    for _ in range(ccount):
        start = r.pos
        cinit = r.read_u30()
        traits = _parse_traits(r)
        abc.classes.append(Entry(ClassV(cinit, traits), r.buf[start : r.pos]))

    # scripts
    scount = r.read_u30()
    for _ in range(scount):
        start = r.pos
        init = r.read_u30()
        traits = _parse_traits(r)
        abc.scripts.append(Entry(ScriptV(init, traits), r.buf[start : r.pos]))

    # method bodies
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
            exceptions.append(Entry(ex, r.buf[estart : r.pos]))
        traits = _parse_traits(r)
        v = BodyV(
            method_i, max_stack, local_count, init_scope, max_scope, code,
            exceptions, traits,
        )
        abc.bodies.append(Entry(v, r.buf[start : r.pos]))

    if not r.eof():
        raise AbcError(f"trailing bytes after ABC body: {r.remaining()}")
    return abc


# ---------------------------------------------------------------------------
# Encoders (used for new / modified entries and for reencode validation)
# ---------------------------------------------------------------------------


def enc_trait(t: TraitV) -> bytes:
    w = Writer()
    w.u30(t.name_index)
    w.u8(t.kind_byte)
    k = t.kind
    if k in (TRAIT_SLOT, TRAIT_CONST):
        w.u30(t.slot_id)
        w.u30(t.type_name)
        w.u30(t.vindex)
        if t.vindex != 0:
            w.u8(t.vkind)
    elif k in (TRAIT_METHOD, TRAIT_GETTER, TRAIT_SETTER):
        w.u30(t.disp_id)
        w.u30(t.method_index)
    elif k == TRAIT_CLASS:
        w.u30(t.slot_id)
        w.u30(t.class_index)
    elif k == TRAIT_FUNCTION:
        w.u30(t.slot_id)
        w.u30(t.method_index)
    else:
        raise AbcError(f"cannot encode trait kind {k}")
    if t.kind_byte & TRAIT_ATTR_METADATA:
        w.u30(len(t.metadata))
        for m in t.metadata:
            w.u30(m)
    return w.bytes()


def enc_traits(traits: List[Entry]) -> bytes:
    w = Writer()
    w.u30(len(traits))
    for e in traits:
        w.raw(e.raw if e.raw is not None else enc_trait(e.v))  # type: ignore[arg-type]
    return w.bytes()


def enc_method(m: MethodInfoV) -> bytes:
    w = Writer()
    w.u30(m.param_count)
    w.u30(m.return_type)
    for p in m.param_types:
        w.u30(p)
    w.u30(m.name_index)
    w.u8(m.flags)
    if m.flags & METHOD_FLAG_HAS_OPTIONAL:
        w.u30(len(m.options))
        for o in m.options:
            w.u30(o.val)
            w.u8(o.kind)
    if m.flags & METHOD_FLAG_HAS_PARAM_NAMES:
        for n in m.param_names:
            w.u30(n)
    return w.bytes()


def enc_metadata(md: MetadataV) -> bytes:
    w = Writer()
    w.u30(md.name_index)
    w.u30(len(md.items))
    for k, v in md.items:
        w.u30(k)
        w.u30(v)
    return w.bytes()


def enc_instance(v: InstanceV) -> bytes:
    w = Writer()
    w.u30(v.name_index)
    w.u30(v.super_index)
    w.u8(v.flags)
    if v.flags & 0x08:
        w.u30(v.protected_ns)
    w.u30(len(v.interfaces))
    for i in v.interfaces:
        w.u30(i)
    w.u30(v.iinit)
    w.raw(enc_traits(v.traits))
    return w.bytes()


def enc_class(v: ClassV) -> bytes:
    w = Writer()
    w.u30(v.cinit)
    w.raw(enc_traits(v.traits))
    return w.bytes()


def enc_script(v: ScriptV) -> bytes:
    w = Writer()
    w.u30(v.init)
    w.raw(enc_traits(v.traits))
    return w.bytes()


def enc_body(v: BodyV) -> bytes:
    w = Writer()
    w.u30(v.method)
    w.u30(v.max_stack)
    w.u30(v.local_count)
    w.u30(v.init_scope)
    w.u30(v.max_scope)
    w.u30(len(v.code))
    w.raw(v.code)
    w.u30(len(v.exceptions))
    for e in v.exceptions:
        w.raw(e.raw if e.raw is not None else _enc_exception(e.v))  # type: ignore[arg-type]
    w.raw(enc_traits(v.traits))
    return w.bytes()


def _enc_exception(x: ExceptionV) -> bytes:
    w = Writer()
    for val in (x.start, x.end, x.target, x.exc_type, x.var_name):
        w.u30(val)
    return w.bytes()


def _enc_ns(e: Entry) -> bytes:
    v: Ns = e.v  # type: ignore[assignment]
    w = Writer()
    w.u8(v.kind)
    w.u30(v.name_index)
    return w.bytes()


def _enc_nsset(e: Entry) -> bytes:
    vals: List[int] = e.v  # type: ignore[assignment]
    w = Writer()
    w.u30(len(vals))
    for n in vals:
        w.u30(n)
    return w.bytes()


def _enc_mn(e: Entry) -> bytes:
    m: Mn = e.v  # type: ignore[assignment]
    w = Writer()
    w.u8(m.kind)
    if m.kind in (CONSTANT_QNAME, CONSTANT_QNAME_A, CONSTANT_MULTINAME, CONSTANT_MULTINAME_A):
        w.u30(m.a)
        w.u30(m.b)
    elif m.kind in (CONSTANT_RTQNAME, CONSTANT_RTQNAME_A):
        w.u30(m.a)
    elif m.kind in (
        CONSTANT_RTQNAME_L,
        CONSTANT_RTQNAME_LA,
        CONSTANT_MULTINAME_L,
        CONSTANT_MULTINAME_LA,
    ):
        w.u30(m.a)
    elif m.kind == CONSTANT_TYPE_NAME:
        w.u30(m.a)
        w.u30(len(m.params))
        for p in m.params:
            w.u30(p)
    else:
        raise AbcError(f"cannot encode multiname kind 0x{m.kind:02x}")
    return w.bytes()


# ---------------------------------------------------------------------------
# Serialization
# ---------------------------------------------------------------------------


def _emit_entry(w: Writer, e: Entry, reencode: bool, encoder) -> None:
    if e.raw is not None and not reencode:
        w.raw(e.raw)
    else:
        w.raw(encoder(e))


def serialize(abc: Abc, reencode: bool = False) -> bytes:
    """Serialize the ABC.

    reencode=False: emit recorded raw bytes for untouched entries.
    reencode=True: re-encode every structural entry from parsed fields
    (self-contained pools still use their raw bytes — no cross-references).
    """
    w = Writer()
    w.u16(abc.minor)
    w.u16(abc.major)

    for pname in _POOL_NAMES:
        pool = getattr(abc, pname)
        count = abc.counts[pname]
        w.u30(count)
        # entries 1..count-1 follow; pool[0] is the synthetic placeholder
        if pname in ("ints", "uints", "doubles", "strings"):
            for e in pool[1:count]:
                if e.raw is None:
                    raise AbcError(f"self-contained pool entry {pname} lost raw bytes")
                w.raw(e.raw)
        elif pname == "namespaces":
            for e in pool[1:count]:
                _emit_entry(w, e, reencode, _enc_ns)
        elif pname == "ns_sets":
            for e in pool[1:count]:
                _emit_entry(w, e, reencode, _enc_nsset)
        else:
            for e in pool[1:count]:
                _emit_entry(w, e, reencode, _enc_mn)

    w.u30(len(abc.methods))
    for e in abc.methods:
        _emit_entry(w, e, reencode, lambda x: enc_method(x.v))  # type: ignore[arg-type]

    w.u30(len(abc.metadata))
    for e in abc.metadata:
        _emit_entry(w, e, reencode, lambda x: enc_metadata(x.v))  # type: ignore[arg-type]

    # class count appears once, covering instance_info[ccount] + class_info[ccount]
    if len(abc.instances) != len(abc.classes):
        raise AbcError("instances/classes length mismatch")
    w.u30(len(abc.instances))
    for e in abc.instances:
        _emit_entry(w, e, reencode, lambda x: enc_instance(x.v))  # type: ignore[arg-type]
    for e in abc.classes:
        _emit_entry(w, e, reencode, lambda x: enc_class(x.v))  # type: ignore[arg-type]

    w.u30(len(abc.scripts))
    for e in abc.scripts:
        _emit_entry(w, e, reencode, lambda x: enc_script(x.v))  # type: ignore[arg-type]

    w.u30(len(abc.bodies))
    for e in abc.bodies:
        _emit_entry(w, e, reencode, lambda x: enc_body(x.v))  # type: ignore[arg-type]

    return w.bytes()


# ---------------------------------------------------------------------------
# Bytecode remapping (operand index rewrite + branch fixups)
# ---------------------------------------------------------------------------


@dataclass
class _Insn:
    offset: int
    opcode: int
    info: object
    operands: List[int]
    kinds: List[str]
    size: int
    special: str = ""  # "", "switch", "debug"


def _decode_insns(code: bytes) -> List[_Insn]:
    r = Reader(code)
    out: List[_Insn] = []
    while not r.eof():
        offset = r.pos
        op = r.read_u8()
        info = OPCODES.get(op)
        if info is None:
            raise AbcError(f"unknown opcode 0x{op:02x} at 0x{offset:x}")
        operands: List[int] = []
        kinds: List[str] = []
        special = ""
        for okind in info.operands:
            if okind == "u8":
                operands.append(r.read_u8())
                kinds.append("u8")
            elif okind == "s24":
                operands.append(r.read_s24())
                kinds.append("s24")
            elif okind == "u30":
                operands.append(r.read_u30())
                kinds.append("u30")
            elif okind == "special_lookupswitch":
                default_off = r.read_s24()
                n = r.read_u30()
                if n > 1_000_000:
                    raise AbcError("lookupswitch case_count too large")
                offs = [r.read_s24() for _ in range(n + 1)]
                operands = [default_off, n] + offs
                kinds = ["s24", "u30"] + ["s24"] * (n + 1)
                special = "switch"
                break
            elif okind == "special_debug":
                operands = [r.read_u8(), r.read_u30(), r.read_u8(), r.read_u30()]
                kinds = ["u8", "u30", "u8", "u30"]
                special = "debug"
                break
            else:
                raise AbcError(f"unknown operand kind {okind}")
        if not special:
            # refine u30 kinds (multiname/string/method/...) via shared logic
            refined = list(classify_operands(info, tuple(operands)))
            kinds = refined
        size = r.pos - offset
        out.append(_Insn(offset, op, info, operands, kinds, size, special))
    return out


def remap_code(
    code: bytes,
    maps: Dict[str, Dict[int, int]],
) -> Tuple[bytes, Dict[int, int]]:
    """Rewrite constant-pool / method / class indexes in ``code``.

    Returns (new_code, offset_map) where offset_map maps every original
    instruction offset (plus the end sentinel) to its new offset.
    Branch (s24) and lookupswitch targets are fixed up; exception ranges
    must be remapped by the caller using offset_map.
    """
    insns = _decode_insns(code)

    def remap_val(kind: str, val: int) -> int:
        if kind in ("multiname", "string", "int", "uint", "double", "namespace",
                    "method", "class"):
            m = maps.get(kind)
            if m is None:
                return val
            # Constant-pool references (multiname/string/…) use index 0 as the
            # "none" sentinel, so 0 must stay 0. Method and class indices are
            # real element references where 0 is the FIRST element (never
            # "none"), so they are always remapped — otherwise a feature whose
            # first class is referenced (e.g. `newclass 0`) would keep index 0
            # and resolve to the game's class 0 after grafting.
            if val == 0 and kind not in ("method", "class"):
                return 0
            try:
                return m[val]
            except KeyError:
                raise AbcError(f"missing {kind} map entry for index {val}") from None
        return val

    # pass 1: compute new sizes and offset maps
    new_sizes: List[int] = []
    for ins in insns:
        if ins.special == "switch":
            # default + n + cases: sizes fixed (s24=3, n unchanged)
            n = ins.operands[1]
            new_sizes.append(1 + 3 + len(enc_u30(n)) + 3 * (n + 1))
        elif ins.special == "debug":
            new_sizes.append(
                1 + 1 + len(enc_u30(ins.operands[1])) + 1 + len(enc_u30(ins.operands[3]))
            )
        else:
            total = 1
            for kind, val in zip(ins.kinds, ins.operands):
                if kind == "u8":
                    total += 1
                elif kind == "s24":
                    total += 3
                else:  # u30 (possibly refined)
                    total += len(enc_u30(remap_val(kind, val)))
            new_sizes.append(total)

    old_off = 0
    new_off = 0
    offmap: Dict[int, int] = {}
    for ins, nsz in zip(insns, new_sizes):
        offmap[ins.offset] = new_off
        old_off += ins.size
        new_off += nsz
    offmap[old_off] = new_off  # end sentinel

    # pass 2: emit
    w = Writer()
    for ins, nsz in zip(insns, new_sizes):
        new_offset = offmap[ins.offset]
        w.u8(ins.opcode)
        if ins.special == "switch":
            n = ins.operands[1]
            # default offset: relative to the switch instruction itself
            t_old = ins.offset + ins.operands[0]
            w.s24(offmap[t_old] - new_offset)
            w.u30(n)
            for case in ins.operands[2:]:
                t_old = ins.offset + case
                w.s24(offmap[t_old] - new_offset)
        elif ins.special == "debug":
            w.u8(ins.operands[0])
            w.u30(ins.operands[1])
            w.u8(ins.operands[2])
            w.u30(ins.operands[3])
        else:
            for kind, val in zip(ins.kinds, ins.operands):
                if kind == "u8":
                    w.u8(val)
                elif kind == "s24":
                    t_old = ins.offset + ins.size + val
                    if t_old in offmap:
                        t_new = offmap[t_old]
                    elif t_old > len(code):
                        # The compiler emits *unreachable* jumps that target
                        # one past the end of the body (ASC: dead code after
                        # a `return` in a switch's default arm). Nothing
                        # branches to them, but a target outside the body is
                        # still rejected when a new body is verified
                        # strictly, so retarget the jump to fall through
                        # (displacement 0). The instruction keeps its size,
                        # so no other offset in the body shifts.
                        t_new = new_offset + nsz
                    else:
                        raise AbcError(
                            f"branch target 0x{t_old:x} not an instruction boundary"
                        ) from None
                    w.s24(t_new - (new_offset + nsz))
                else:
                    w.u30(remap_val(kind, val))
    return w.bytes(), offmap


# ---------------------------------------------------------------------------
# Grafting
# ---------------------------------------------------------------------------

# option / trait-default value kinds that carry a pool index
_VAL_KIND_INDEX = {
    0x01: "string",
    0x03: "int",
    0x04: "uint",
    0x06: "double",
    0x08: "namespace",
    0x16: "namespace",
    0x17: "namespace",
    0x18: "namespace",
    0x19: "namespace",
    0x1A: "namespace",
}


def _remap_trait(t: TraitV, maps: Dict[str, Dict[int, int]]) -> TraitV:
    def mn(i: int) -> int:
        return maps["multiname"].get(i, i) if i else i

    def meth(i: int) -> int:
        # method_index is a real element reference (0 = first method), never a
        # "none" sentinel, so it is always remapped.
        return maps["method"].get(i, i)

    def cls(i: int) -> int:
        # class_index is a real element reference (0 = first class), never a
        # "none" sentinel, so it is always remapped. Only TRAIT_CLASS traits
        # serialize class_index; for every other trait kind the field is
        # unused, so remapping it here is a harmless no-op.
        return maps["class"].get(i, i)

    def meta(i: int) -> int:
        return maps["metadata"].get(i, i) if i else i

    nt = TraitV(
        name_index=mn(t.name_index),
        kind_byte=t.kind_byte,
        slot_id=t.slot_id,
        type_name=mn(t.type_name),
        vindex=t.vindex,
        vkind=t.vkind,
        disp_id=t.disp_id,
        method_index=meth(t.method_index),
        class_index=cls(t.class_index),
        metadata=[meta(m) for m in t.metadata],
    )
    kind = t.kind
    if kind in (TRAIT_SLOT, TRAIT_CONST) and t.vindex != 0:
        pool = _VAL_KIND_INDEX.get(t.vkind)
        if pool == "string":
            nt.vindex = maps["string"].get(t.vindex, t.vindex)
        elif pool == "int":
            nt.vindex = maps["int"].get(t.vindex, t.vindex)
        elif pool == "uint":
            nt.vindex = maps["uint"].get(t.vindex, t.vindex)
        elif pool == "double":
            nt.vindex = maps["double"].get(t.vindex, t.vindex)
        elif pool == "namespace":
            nt.vindex = maps["namespace"].get(t.vindex, t.vindex)
    return nt


def _remap_traits(traits: List[Entry], maps) -> List[Entry]:
    return [Entry(_remap_trait(t.v, maps), None) for t in traits]  # type: ignore[arg-type]


def graft(game: Abc, mine: Abc) -> Abc:
    """Append all of ``mine``'s structures into ``game`` with remapping.

    Returns a NEW Abc; inputs are not modified. Game entries keep their
    raw bytes (byte-identical output for untouched structures).
    """
    out = Abc()
    out.minor, out.major = game.minor, game.major
    out.raw = b""

    # -- pass 1: build index maps for every pool ---------------------------
    maps: Dict[str, Dict[int, int]] = {}
    for pname in _POOL_NAMES:
        gpool = getattr(game, pname)
        mpool = getattr(mine, pname)
        base = len(gpool)
        pmap: Dict[int, int] = {0: 0}
        if mine.counts[pname] > 0:
            for i in range(1, len(mpool)):
                pmap[i] = base + i - 1
        maps[pname.rstrip("s") if pname.endswith("s") else pname] = pmap
    # normalize map keys to the kinds used by remap_val / trait remapping
    maps = {
        "int": maps["int"],
        "uint": maps["uint"],
        "double": maps["double"],
        "string": maps["string"],
        "namespace": maps["namespace"],
        "ns_set": maps["ns_set"],
        "multiname": maps["multiname"],
    }

    # -- pass 2: copy pools ------------------------------------------------
    for pname in _POOL_NAMES:
        gpool = getattr(game, pname)
        mpool = getattr(mine, pname)
        newpool = list(gpool)
        newcount = game.counts[pname]
        if mine.counts[pname] > 1:
            key = {
                "ints": "int", "uints": "uint", "doubles": "double",
                "strings": "string", "namespaces": "namespace",
                "ns_sets": "ns_set", "multinames": "multiname",
            }[pname]
            pmap = maps[key]
            for i in range(1, len(mpool)):
                e = mpool[i]
                if pname in ("ints", "uints", "doubles", "strings"):
                    # self-contained: byte-copy (raw preserved)
                    if e.raw is None:
                        raise AbcError(f"pool {pname} entry {i} missing raw bytes")
                    newpool.append(Entry(e.v, e.raw))
                elif pname == "namespaces":
                    v: Ns = e.v  # type: ignore[assignment]
                    nv = Ns(v.kind, maps["string"].get(v.name_index, v.name_index))
                    newpool.append(Entry(nv, None))
                elif pname == "ns_sets":
                    vals: List[int] = e.v  # type: ignore[assignment]
                    nvals = [maps["namespace"].get(x, x) for x in vals]
                    newpool.append(Entry(nvals, None))
                else:
                    m: Mn = e.v  # type: ignore[assignment]
                    if m.kind in (CONSTANT_QNAME, CONSTANT_QNAME_A):
                        nm = Mn(
                            m.kind,
                            maps["namespace"].get(m.a, m.a),
                            maps["string"].get(m.b, m.b),
                        )
                    elif m.kind in (CONSTANT_MULTINAME, CONSTANT_MULTINAME_A):
                        nm = Mn(
                            m.kind,
                            maps["string"].get(m.a, m.a),
                            maps["ns_set"].get(m.b, m.b),
                        )
                    elif m.kind in (CONSTANT_RTQNAME, CONSTANT_RTQNAME_A):
                        # RTQName carries one operand: a string (name) index.
                        nm = Mn(m.kind, maps["string"].get(m.a, m.a), m.b)
                    elif m.kind in (
                        CONSTANT_RTQNAME_L, CONSTANT_RTQNAME_LA,
                    ):
                        # Runtime name comes from the stack; nothing to remap.
                        nm = Mn(m.kind, m.a, m.b)
                    elif m.kind in (
                        CONSTANT_MULTINAME_L, CONSTANT_MULTINAME_LA,
                    ):
                        # MultinameL's single operand is a namespace-set index.
                        # Copying it raw leaves it pointing into the GAME's
                        # ns_set table after the merge, so every bracket access
                        # (obj[key]) resolves against the wrong namespaces and
                        # the AIR runtime throws Error #1081 on device.
                        nm = Mn(m.kind, maps["ns_set"].get(m.a, m.a), m.b)
                    elif m.kind == CONSTANT_TYPE_NAME:
                        nm = Mn(
                            m.kind,
                            maps["multiname"].get(m.a, m.a),
                            0,
                            tuple(maps["multiname"].get(p, p) for p in m.params),
                        )
                    else:
                        raise AbcError(f"cannot remap multiname kind 0x{m.kind:02x}")
                    newpool.append(Entry(nm, None))
            newcount = len(newpool) if game.counts[pname] > 0 or len(newpool) > 1 else 0
            if game.counts[pname] == 0 and mine.counts[pname] > 1:
                newcount = len(newpool)
        setattr(out, pname, newpool)
        out.counts[pname] = newcount

    # -- method_info -------------------------------------------------------
    base_m = len(game.methods)
    maps["method"] = {i: base_m + i for i in range(len(mine.methods))}
    maps["metadata"] = {}
    out.methods = list(game.methods)
    for e in mine.methods:
        m: MethodInfoV = e.v  # type: ignore[assignment]
        nm = MethodInfoV(
            param_count=m.param_count,
            return_type=maps["multiname"].get(m.return_type, m.return_type)
            if m.return_type
            else m.return_type,
            param_types=[maps["multiname"].get(p, p) if p else p for p in m.param_types],
            name_index=maps["string"].get(m.name_index, m.name_index)
            if m.name_index
            else m.name_index,
            flags=m.flags,
            options=[],
            param_names=[maps["string"].get(n, n) if n else n for n in m.param_names],
        )
        for o in m.options:
            pool = _VAL_KIND_INDEX.get(o.kind)
            val = o.val
            if pool == "string":
                val = maps["string"].get(val, val)
            elif pool == "int":
                val = maps["int"].get(val, val)
            elif pool == "uint":
                val = maps["uint"].get(val, val)
            elif pool == "double":
                val = maps["double"].get(val, val)
            elif pool == "namespace":
                val = maps["namespace"].get(val, val)
            nm.options.append(OptVal(o.kind, val))
        out.methods.append(Entry(nm, None))

    # -- metadata ----------------------------------------------------------
    base_md = len(game.metadata)
    maps["metadata"] = {i: base_md + i for i in range(len(mine.metadata))}
    out.metadata = list(game.metadata)
    for e in mine.metadata:
        md: MetadataV = e.v  # type: ignore[assignment]
        nm = MetadataV(
            maps["string"].get(md.name_index, md.name_index)
            if md.name_index
            else md.name_index,
            [
                (
                    maps["string"].get(k, k) if k else k,
                    maps["string"].get(v, v) if v else v,
                )
                for k, v in md.items
            ],
        )
        out.metadata.append(Entry(nm, None))

    # NOTE: trait metadata indexes were remapped with the *final* metadata
    # map above; traits are remapped below (after this point).

    # -- classes -----------------------------------------------------------
    base_c = len(game.instances)
    maps["class"] = {i: base_c + i for i in range(len(mine.instances))}
    out.instances = list(game.instances)
    out.classes = list(game.classes)
    for e in mine.instances:
        v: InstanceV = e.v  # type: ignore[assignment]
        nv = InstanceV(
            name_index=maps["multiname"].get(v.name_index, v.name_index),
            super_index=maps["multiname"].get(v.super_index, v.super_index)
            if v.super_index
            else v.super_index,
            flags=v.flags,
            protected_ns=maps["namespace"].get(v.protected_ns, v.protected_ns)
            if v.protected_ns
            else v.protected_ns,
            interfaces=[maps["multiname"].get(i, i) for i in v.interfaces],
            iinit=maps["method"].get(v.iinit, v.iinit),
            traits=_remap_traits(v.traits, maps),
        )
        out.instances.append(Entry(nv, None))
    for e in mine.classes:
        v2: ClassV = e.v  # type: ignore[assignment]
        nv2 = ClassV(
            cinit=maps["method"].get(v2.cinit, v2.cinit),
            traits=_remap_traits(v2.traits, maps),
        )
        out.classes.append(Entry(nv2, None))

    # -- scripts -----------------------------------------------------------
    out.scripts = list(game.scripts)
    for e in mine.scripts:
        v: ScriptV = e.v  # type: ignore[assignment]
        nv = ScriptV(
            init=maps["method"].get(v.init, v.init),
            traits=_remap_traits(v.traits, maps),
        )
        out.scripts.append(Entry(nv, None))

    # -- bodies ------------------------------------------------------------
    out.bodies = list(game.bodies)
    for e in mine.bodies:
        v: BodyV = e.v  # type: ignore[assignment]
        new_code, offmap = remap_code(v.code, maps)
        exceptions: List[Entry] = []
        for ex_e in v.exceptions:
            x: ExceptionV = ex_e.v  # type: ignore[assignment]
            def map_off(o: int) -> int:
                try:
                    return offmap[o]
                except KeyError:
                    raise AbcError(
                        f"exception boundary 0x{o:x} not an instruction boundary"
                    ) from None

            nx = ExceptionV(
                start=map_off(x.start),
                end=map_off(x.end),
                target=map_off(x.target),
                exc_type=maps["multiname"].get(x.exc_type, x.exc_type)
                if x.exc_type
                else x.exc_type,
                var_name=maps["multiname"].get(x.var_name, x.var_name)
                if x.var_name
                else x.var_name,
            )
            exceptions.append(Entry(nx, None))
        nv = BodyV(
            method=maps["method"].get(v.method, v.method),
            max_stack=v.max_stack,
            local_count=v.local_count,
            init_scope=v.init_scope,
            max_scope=v.max_scope,
            code=new_code,
            exceptions=exceptions,
            traits=_remap_traits(v.traits, maps),
        )
        out.bodies.append(Entry(nv, None))

    return out


# ---------------------------------------------------------------------------
# Hook: swap a method trait to a replacement, keep the original reachable
# under an alias trait.
# ---------------------------------------------------------------------------


def clone_method(abc: Abc, method_index: int) -> int:
    """Duplicate ``method_index`` (method_info + method body), return the copy.

    AVM2 binds a method to exactly one class: when the same method is
    reachable from two classes' traits, the second class's ``newclass``
    fails with VerifyError #1107 ("The ABC data is corrupt, attempt to read
    out of bounds") because the method is already associated with another
    ``bound_class``. The ENTER_FRAME hook therefore gets its own copy of the
    feature's entry point instead of sharing ``HFXBackup.tick`` with
    ``MainTimeline``.
    """
    if not (0 <= method_index < len(abc.methods)):
        raise AbcError(f"method index out of range: {method_index}")
    src = abc.methods[method_index].v  # type: ignore[assignment]
    if not isinstance(src, MethodInfoV):
        raise AbcError(f"method {method_index} is not a method_info")
    abc.methods.append(
        Entry(
            MethodInfoV(
                param_count=src.param_count,
                return_type=src.return_type,
                param_types=list(src.param_types),
                name_index=src.name_index,
                flags=src.flags,
                options=list(src.options),
                param_names=list(src.param_names),
            ),
            None,
        )
    )
    new_index = len(abc.methods) - 1

    body = abc.method_body_for(method_index)
    if body is None:
        raise AbcError(f"method {method_index} has no body to clone")
    bv: BodyV = body.v  # type: ignore[assignment]
    abc.bodies.append(
        Entry(
            BodyV(
                method=new_index,
                max_stack=bv.max_stack,
                local_count=bv.local_count,
                init_scope=bv.init_scope,
                max_scope=bv.max_scope,
                code=bv.code,
                exceptions=list(bv.exceptions),
                traits=list(bv.traits),
            ),
            None,
        )
    )
    return new_index


def method_owners(abc: Abc) -> Dict[int, List[str]]:
    """Map every method index to the classes/scripts whose traits reach it.

    AVM2 allows at most one owner per method (see :func:`clone_method`).
    """
    owners: Dict[int, List[str]] = {}

    def add(method_index: int, owner: str) -> None:
        owners.setdefault(method_index, []).append(owner)

    for i, e in enumerate(abc.instances):
        for t in e.v.traits:  # type: ignore[union-attr]
            tv: TraitV = t.v  # type: ignore[assignment]
            if tv.kind in (TRAIT_METHOD, TRAIT_GETTER, TRAIT_SETTER,
                           TRAIT_FUNCTION):
                add(tv.method_index, f"{i}:{abc.multiname_str(e.v.name_index)}")  # type: ignore[union-attr]
    for i, e in enumerate(abc.classes):
        for t in e.v.traits:  # type: ignore[union-attr]
            tv = t.v  # type: ignore[assignment]
            if tv.kind in (TRAIT_METHOD, TRAIT_GETTER, TRAIT_SETTER,
                           TRAIT_FUNCTION):
                add(tv.method_index, f"class{i}")
    for i, e in enumerate(abc.scripts):
        for t in e.v.traits:  # type: ignore[union-attr]
            tv = t.v  # type: ignore[assignment]
            if tv.kind in (TRAIT_METHOD, TRAIT_GETTER, TRAIT_SETTER,
                           TRAIT_FUNCTION):
                add(tv.method_index, f"script{i}")
    return owners


def apply_method_hook(
    abc: Abc,
    class_name: str,
    method_name: str,
    alias_name: str,
    replacement_method_index: int,
) -> Tuple[int, int]:
    """Rewrite ``class_name.method_name`` to ``replacement_method_index``
    and add an alias trait ``class_name.alias_name`` pointing at the
    original method.

    Returns (original_method_index, alias_trait_position).
    """
    idx = abc.find_instance(class_name)
    if idx is None:
        raise AbcError(f"class not found: {class_name}")
    inst: InstanceV = abc.instances[idx].v  # type: ignore[assignment]
    original: Optional[int] = None
    target_trait: Optional[Entry] = None
    for t in inst.traits:
        tv: TraitV = t.v  # type: ignore[assignment]
        if (
            abc.multiname_str(tv.name_index) == method_name
            and tv.kind in (TRAIT_METHOD, TRAIT_GETTER, TRAIT_SETTER)
        ):
            original = tv.method_index
            target_trait = t
            break
    if original is None or target_trait is None:
        raise AbcError(f"trait not found: {class_name}.{method_name}")

    # new public alias: qname(public_ns, alias_name)
    pub_ns = abc.find_public_ns()
    alias_str = abc.cp_add_string(alias_name)
    alias_mn = abc.cp_add_qname(pub_ns, alias_str)

    # rewrite original trait -> replacement method (re-encoded)
    tv: TraitV = target_trait.v  # type: ignore[assignment]
    new_tv = TraitV(
        name_index=tv.name_index,
        kind_byte=tv.kind_byte,
        slot_id=tv.slot_id,
        type_name=tv.type_name,
        vindex=tv.vindex,
        vkind=tv.vkind,
        disp_id=tv.disp_id,
        method_index=replacement_method_index,
        class_index=tv.class_index,
        metadata=list(tv.metadata),
    )
    target_trait.v = new_tv
    target_trait.raw = None  # force re-encode

    # append alias trait
    alias_tv = TraitV(
        name_index=alias_mn,
        kind_byte=TRAIT_METHOD,
        disp_id=tv.disp_id,
        method_index=original,
    )
    inst.traits.append(Entry(alias_tv, None))
    abc.instances[idx].raw = None  # force re-encode of the instance

    return original, len(inst.traits) - 1
