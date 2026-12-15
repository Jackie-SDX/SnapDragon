"""AVM2 ABC (ActionScript Byte Code) file parser.

Implements the structure from Adobe AVM2 Overview ch. 4:
  abcFile, constant pool, method_info, metadata, instance/class, scripts,
  method bodies (code + exceptions + traits).
"""

from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple


class AbcError(Exception):
    """Raised on malformed ABC data."""


# ---------------------------------------------------------------------------
# Primitive readers
# ---------------------------------------------------------------------------


class ByteReader:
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
        # AVM2 requires nonzero bits only below bit 30 for strict u30,
        # but some compilers encode larger indices; accept up to 32 bits for analysis.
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
        # variable-length signed (same encoding as u30 but sign-extended to 32)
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
        # sign extend from bit (shift+7? last shift)
        # The last byte contributes bits at `shift`; total significant bits = shift+7
        total_bits = shift + 7
        sign_bit = 1 << (total_bits - 1)
        if result & sign_bit:
            result -= 1 << total_bits
        return result

    def read_double(self) -> float:
        return struct.unpack("<d", self.read_bytes(8))[0]


# ---------------------------------------------------------------------------
# Constant pool
# ---------------------------------------------------------------------------

CONSTANT_UNDEFINED = 0x00
CONSTANT_UTF8 = 0x01
CONSTANT_INT = 0x03
CONSTANT_UINT = 0x04
CONSTANT_PRIVATE_NS = 0x05
CONSTANT_DOUBLE = 0x06
CONSTANT_QNAME = 0x07
CONSTANT_NAMESPACE = 0x08
CONSTANT_MULTINAME = 0x09
CONSTANT_FALSE = 0x0A
CONSTANT_TRUE = 0x0B
CONSTANT_NULL = 0x0C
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
CONSTANT_PACKAGE_INTERNAL_NS = 0x17
CONSTANT_PROTECTED_NS = 0x18
CONSTANT_EXPLICIT_NS = 0x19
CONSTANT_STATIC_PROTECTED_NS = 0x1A

NS_KIND_NAMES = {
    CONSTANT_NAMESPACE: "Namespace",
    CONSTANT_PACKAGE_NS: "PackageNamespace",
    CONSTANT_PACKAGE_INTERNAL_NS: "PackageInternalNs",
    CONSTANT_PROTECTED_NS: "ProtectedNamespace",
    CONSTANT_EXPLICIT_NS: "ExplicitNamespace",
    CONSTANT_STATIC_PROTECTED_NS: "StaticProtectedNs",
    CONSTANT_PRIVATE_NS: "PrivateNs",
}

MN_KIND_NAMES = {
    CONSTANT_QNAME: "QName",
    CONSTANT_QNAME_A: "QNameA",
    CONSTANT_RTQNAME: "RTQName",
    CONSTANT_RTQNAME_A: "RTQNameA",
    CONSTANT_RTQNAME_L: "RTQNameL",
    CONSTANT_RTQNAME_LA: "RTQNameLA",
    CONSTANT_MULTINAME: "Multiname",
    CONSTANT_MULTINAME_A: "MultinameA",
    CONSTANT_MULTINAME_L: "MultinameL",
    CONSTANT_MULTINAME_LA: "MultinameLA",
    CONSTANT_TYPE_NAME: "TypeName",
}


@dataclass(frozen=True)
class Namespace:
    kind: int
    name_index: int

    def kind_name(self) -> str:
        return NS_KIND_NAMES.get(self.kind, f"Ns0x{self.kind:02x}")


@dataclass(frozen=True)
class Multiname:
    kind: int
    # For QName*: (ns_index, name_index)
    # For Multiname*: (name_index, nsset_index)
    # For RTQName*: (name_index, None)
    # For MultinameL*: (None, nsset_index)
    # For TypeName: (name_index, param_indices_tuple)
    a: int
    b: int
    params: Tuple[int, ...] = ()

    def kind_name(self) -> str:
        return MN_KIND_NAMES.get(self.kind, f"Mn0x{self.kind:02x}")


@dataclass
class ConstantPool:
    ints: List[int] = field(default_factory=list)  # index 0 unused (stored as placeholder)
    uints: List[int] = field(default_factory=list)
    doubles: List[float] = field(default_factory=list)
    strings: List[str] = field(default_factory=list)  # index 0 = ""
    namespaces: List[Optional[Namespace]] = field(default_factory=list)  # [0]=None
    ns_sets: List[Optional[List[int]]] = field(default_factory=list)  # [0]=None
    multinames: List[Optional[Multiname]] = field(default_factory=list)  # [0]=None

    def string(self, idx: int) -> str:
        if idx < 0 or idx >= len(self.strings):
            return f"<str#{idx}>"
        return self.strings[idx]

    def namespace(self, idx: int) -> Optional[Namespace]:
        if idx < 0 or idx >= len(self.namespaces):
            return None
        return self.namespaces[idx]

    def ns_set(self, idx: int) -> List[int]:
        if idx < 0 or idx >= len(self.ns_sets) or self.ns_sets[idx] is None:
            return []
        return self.ns_sets[idx] or []

    def multiname(self, idx: int) -> Optional[Multiname]:
        if idx < 0 or idx >= len(self.multinames):
            return None
        return self.multinames[idx]

    def multiname_str(self, idx: int, depth: int = 0) -> str:
        if idx == 0 or depth > 8:
            return "*"
        m = self.multiname(idx)
        if m is None:
            return f"<mn#{idx}>"
        k = m.kind
        if k in (CONSTANT_QNAME, CONSTANT_QNAME_A):
            ns = self.namespace(m.a)
            name = self.string(m.b)
            if ns is None:
                return name
            ns_name = self.string(ns.name_index)
            if not ns_name:
                return name
            return f"{ns_name}::{name}" if not name else f"{ns_name}::{name}"
        if k in (CONSTANT_RTQNAME, CONSTANT_RTQNAME_A):
            return f"{self.string(m.a)}@RT"
        if k in (CONSTANT_RTQNAME_L, CONSTANT_RTQNAME_LA):
            return "@RT[]"
        if k in (CONSTANT_MULTINAME, CONSTANT_MULTINAME_A):
            name = self.string(m.a)
            nss = self.ns_set(m.b)
            parts = []
            for ns_i in nss[:4]:
                ns = self.namespace(ns_i)
                if ns is not None:
                    parts.append(self.string(ns.name_index))
            ns_s = "|".join(parts) if parts else "*"
            return f"{ns_s}::{name}" if name else ns_s
        if k in (CONSTANT_MULTINAME_L, CONSTANT_MULTINAME_LA):
            nss = self.ns_set(m.a)
            parts = []
            for ns_i in nss[:3]:
                ns = self.namespace(ns_i)
                if ns is not None:
                    parts.append(self.string(ns.name_index))
            return f"{'|'.join(parts) or '*'}::[]"
        if k == CONSTANT_TYPE_NAME:
            base = self.multiname_str(m.a, depth + 1)
            params = ",".join(self.multiname_str(p, depth + 1) for p in m.params)
            return f"{base}<{params}>"
        return f"<mn kind=0x{k:02x} #{idx}>"


def _parse_constant_pool(r: ByteReader) -> ConstantPool:
    cp = ConstantPool()

    # ints: count includes the unused slot 0
    count = r.read_u30()
    cp.ints = [0]
    for _ in range(max(0, count - 1)):
        cp.ints.append(r.read_s32())

    count = r.read_u30()
    cp.uints = [0]
    for _ in range(max(0, count - 1)):
        cp.uints.append(r.read_u30())

    count = r.read_u30()
    cp.doubles = [0.0]
    for _ in range(max(0, count - 1)):
        cp.doubles.append(r.read_double())

    count = r.read_u30()
    cp.strings = [""]
    for _ in range(max(0, count - 1)):
        n = r.read_u30()
        raw = r.read_bytes(n)
        try:
            s = raw.decode("utf-8")
        except UnicodeDecodeError:
            s = raw.decode("utf-8", errors="replace")
        cp.strings.append(s)

    count = r.read_u30()
    cp.namespaces = [None]
    for _ in range(max(0, count - 1)):
        kind = r.read_u8()
        name_idx = r.read_u30()
        cp.namespaces.append(Namespace(kind=kind, name_index=name_idx))

    count = r.read_u30()
    cp.ns_sets = [None]
    for _ in range(max(0, count - 1)):
        n = r.read_u30()
        cp.ns_sets.append([r.read_u30() for _ in range(n)])

    count = r.read_u30()
    cp.multinames = [None]
    for _ in range(max(0, count - 1)):
        kind = r.read_u8()
        if kind in (CONSTANT_QNAME, CONSTANT_QNAME_A):
            a, b = r.read_u30(), r.read_u30()
            cp.multinames.append(Multiname(kind, a, b))
        elif kind in (CONSTANT_RTQNAME, CONSTANT_RTQNAME_A):
            a = r.read_u30()
            cp.multinames.append(Multiname(kind, a, 0))
        elif kind in (CONSTANT_RTQNAME_L, CONSTANT_RTQNAME_LA):
            cp.multinames.append(Multiname(kind, 0, 0))
        elif kind in (CONSTANT_MULTINAME, CONSTANT_MULTINAME_A):
            a, b = r.read_u30(), r.read_u30()
            cp.multinames.append(Multiname(kind, a, b))
        elif kind in (CONSTANT_MULTINAME_L, CONSTANT_MULTINAME_LA):
            a = r.read_u30()
            cp.multinames.append(Multiname(kind, a, 0))
        elif kind == CONSTANT_TYPE_NAME:
            name_idx = r.read_u30()
            nparams = r.read_u30()
            params = tuple(r.read_u30() for _ in range(nparams))
            cp.multinames.append(Multiname(kind, name_idx, 0, params=params))
        else:
            raise AbcError(f"unknown multiname kind 0x{kind:02x} at pos {r.pos}")
    return cp


# ---------------------------------------------------------------------------
# Methods / traits / classes
# ---------------------------------------------------------------------------

METHOD_FLAG_NEED_ARGUMENTS = 0x01
METHOD_FLAG_NEED_ACTIVATION = 0x02
METHOD_FLAG_NEED_REST = 0x04
METHOD_FLAG_HAS_OPTIONAL = 0x08
METHOD_FLAG_IGNORE_REST = 0x10
METHOD_FLAG_EXPLICIT = 0x20
METHOD_FLAG_SET_DXNS = 0x40
METHOD_FLAG_HAS_PARAM_NAMES = 0x80

# option_detail.kind uses CONSTANT_* pool kinds (AVM2 Overview §4.5.1)
VALUE_KINDS = {
    0x00: "undefined",
    0x01: "string",
    0x03: "int",
    0x04: "uint",
    0x06: "double",
    0x08: "namespace",
    0x0A: "false",
    0x0B: "true",
    0x0C: "null",
    0x16: "package_namespace",
    0x17: "package_internal_ns",
    0x18: "protected_ns",
    0x19: "explicit_ns",
    0x1A: "static_protected_ns",
}


@dataclass
class OptionalValue:
    kind: int
    val: int  # index into appropriate pool


@dataclass
class MethodInfo:
    index: int
    param_count: int
    return_type: int
    param_types: List[int]
    name_index: int
    flags: int
    options: List[OptionalValue] = field(default_factory=list)
    param_names: List[int] = field(default_factory=list)

    def flags_str(self) -> str:
        names = []
        if self.flags & METHOD_FLAG_NEED_ARGUMENTS:
            names.append("need_arguments")
        if self.flags & METHOD_FLAG_NEED_ACTIVATION:
            names.append("need_activation")
        if self.flags & METHOD_FLAG_NEED_REST:
            names.append("need_rest")
        if self.flags & METHOD_FLAG_HAS_OPTIONAL:
            names.append("has_optional")
        if self.flags & METHOD_FLAG_IGNORE_REST:
            names.append("ignore_rest")
        if self.flags & METHOD_FLAG_EXPLICIT:
            names.append("explicit")
        if self.flags & METHOD_FLAG_SET_DXNS:
            names.append("set_dxns")
        if self.flags & METHOD_FLAG_HAS_PARAM_NAMES:
            names.append("has_paramnames")
        return ",".join(names) if names else "-"


@dataclass
class MetadataInfo:
    index: int
    name_index: int
    items: List[Tuple[int, int]]  # (key_index, value_index)


TRAIT_SLOT = 0
TRAIT_METHOD = 1
TRAIT_GETTER = 2
TRAIT_SETTER = 3
TRAIT_CLASS = 4
TRAIT_FUNCTION = 5
TRAIT_CONST = 6

TRAIT_KIND_NAMES = {
    TRAIT_SLOT: "slot",
    TRAIT_METHOD: "method",
    TRAIT_GETTER: "getter",
    TRAIT_SETTER: "setter",
    TRAIT_CLASS: "class",
    TRAIT_FUNCTION: "function",
    TRAIT_CONST: "const",
}

TRAIT_ATTR_FINAL = 0x10
TRAIT_ATTR_OVERRIDE = 0x20
TRAIT_ATTR_METADATA = 0x40


@dataclass
class Trait:
    name_index: int
    kind_byte: int  # full byte: low nibble kind, high nibble attrs
    # data fields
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

    @property
    def attrs(self) -> int:
        return self.kind_byte >> 4

    def kind_name(self) -> str:
        return TRAIT_KIND_NAMES.get(self.kind, f"kind{self.kind}")


def parse_traits(r: ByteReader) -> List[Trait]:
    count = r.read_u30()
    traits: List[Trait] = []
    for _ in range(count):
        name = r.read_u30()
        kind_byte = r.read_u8()
        t = Trait(name_index=name, kind_byte=kind_byte)
        k = t.kind
        if k in (TRAIT_SLOT, TRAIT_CONST):
            t.slot_id = r.read_u30()
            t.type_name = r.read_u30()
            vindex = r.read_u30()
            if vindex != 0:
                t.vindex = vindex
                t.vkind = r.read_u8()
                # value payload depends on vkind — skip via kind size
                if t.vkind in (0x01, 0x02):  # int/uint use u30 index already in vindex
                    pass
                elif t.vkind == 0x03:  # double index
                    pass
                elif t.vkind == 0x04:  # string index
                    pass
                elif t.vkind == 0x05:  # namespace index
                    pass
                elif t.vkind in (0x06, 0x07, 0x00):  # false/true/undefined — no payload beyond vindex?
                    # Spec: value is encoded in vindex for typed constants; for false/true/undefined
                    # vindex is still the "value" field meaning. Actually for these kinds,
                    # there is no additional payload; vindex is unused (0) typically.
                    pass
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
        if t.kind_byte & TRAIT_ATTR_METADATA:
            mcount = r.read_u30()
            t.metadata = [r.read_u30() for _ in range(mcount)]
        traits.append(t)
    return traits


@dataclass
class InstanceInfo:
    name_index: int
    super_index: int
    flags: int
    protected_ns: int = 0
    interfaces: List[int] = field(default_factory=list)
    iinit: int = 0
    traits: List[Trait] = field(default_factory=list)


@dataclass
class ClassInfo:
    cinit: int
    traits: List[Trait] = field(default_factory=list)


@dataclass
class ScriptInfo:
    init: int
    traits: List[Trait] = field(default_factory=list)


@dataclass
class ExceptionInfo:
    start: int
    end: int
    target: int
    exc_type: int
    var_name: int


@dataclass
class MethodBody:
    method: int
    max_stack: int
    local_count: int
    init_scope: int
    max_scope: int
    code: bytes
    exceptions: List[ExceptionInfo] = field(default_factory=list)
    traits: List[Trait] = field(default_factory=list)


@dataclass
class AbcFile:
    minor_version: int
    major_version: int
    constant_pool: ConstantPool
    methods: List[MethodInfo]
    metadata: List[MetadataInfo]
    instances: List[InstanceInfo]
    classes: List[ClassInfo]
    scripts: List[ScriptInfo]
    bodies: List[MethodBody]
    raw: bytes = b""
    sha256: str = ""
    source_name: str = ""
    # Completeness: True only when the whole abcFile parsed without error.
    complete: bool = True
    parse_error: str = ""
    bytes_consumed: int = 0
    trailing_bytes: int = 0

    def method_body_for(self, method_index: int) -> Optional[MethodBody]:
        for b in self.bodies:
            if b.method == method_index:
                return b
        return None

    def class_names(self) -> List[str]:
        cp = self.constant_pool
        return [cp.multiname_str(inst.name_index) for inst in self.instances]

    def all_strings(self) -> List[str]:
        return list(self.constant_pool.strings)


def parse_abc(data: bytes, source_name: str = "", *, strict: bool = True) -> AbcFile:
    """Parse an AVM2 abcFile.

    strict=True (default): raise AbcError on any malformed structure.
    strict=False: on failure raise _PartialAbcError carrying a partial AbcFile
    (complete=False). Prefer parse_abc_partial() for a non-raising API.
    """
    if len(data) < 4:
        raise AbcError("ABC too small")
    r = ByteReader(data)
    try:
        return _parse_abc_body(r, data, source_name)
    except AbcError as e:
        partial = AbcFile(
            minor_version=0,
            major_version=0,
            constant_pool=ConstantPool(),
            methods=[],
            metadata=[],
            instances=[],
            classes=[],
            scripts=[],
            bodies=[],
            raw=data,
            sha256=hashlib.sha256(data).hexdigest(),
            source_name=source_name,
            complete=False,
            parse_error=str(e),
            bytes_consumed=r.pos,
            trailing_bytes=max(0, len(data) - r.pos),
        )
        if strict:
            raise
        raise _PartialAbcError(str(e), partial) from e


class _PartialAbcError(AbcError):
    """Carries a partial AbcFile alongside the error for non-strict callers."""

    def __init__(self, message: str, partial: AbcFile) -> None:
        super().__init__(message)
        self.partial = partial


def parse_abc_partial(data: bytes, source_name: str = "") -> Tuple[AbcFile, Optional[str]]:
    """Parse without raising. Returns (abc, error_or_None).

    On error, abc.complete is False and abc.parse_error is set. Structure
    fields on failure may be empty — never present a partial parse as complete.
    """
    try:
        abc = parse_abc(data, source_name=source_name, strict=True)
        return abc, None
    except _PartialAbcError as e:
        return e.partial, str(e)
    except AbcError as e:
        partial = AbcFile(
            minor_version=0,
            major_version=0,
            constant_pool=ConstantPool(),
            methods=[],
            metadata=[],
            instances=[],
            classes=[],
            scripts=[],
            bodies=[],
            raw=data,
            sha256=hashlib.sha256(data).hexdigest(),
            source_name=source_name,
            complete=False,
            parse_error=str(e),
        )
        return partial, str(e)


def _parse_abc_body(r: ByteReader, data: bytes, source_name: str) -> AbcFile:
    minor = r.read_u16()
    major = r.read_u16()
    cp = _parse_constant_pool(r)

    methods: List[MethodInfo] = []
    mcount = r.read_u30()
    for i in range(mcount):
        param_count = r.read_u30()
        ret = r.read_u30()
        params = [r.read_u30() for _ in range(param_count)]
        name_idx = r.read_u30()
        flags = r.read_u8()
        opts: List[OptionalValue] = []
        if flags & METHOD_FLAG_HAS_OPTIONAL:
            ocount = r.read_u30()
            for _ in range(ocount):
                # AVM2 option_detail is { u30 val; u8 kind } — value first
                val = r.read_u30()
                kind = r.read_u8()
                opts.append(OptionalValue(kind=kind, val=val))
        pnames: List[int] = []
        if flags & METHOD_FLAG_HAS_PARAM_NAMES:
            pnames = [r.read_u30() for _ in range(param_count)]
        methods.append(
            MethodInfo(
                index=i,
                param_count=param_count,
                return_type=ret,
                param_types=params,
                name_index=name_idx,
                flags=flags,
                options=opts,
                param_names=pnames,
            )
        )

    metadata: List[MetadataInfo] = []
    mdcount = r.read_u30()
    for i in range(mdcount):
        name_i = r.read_u30()
        vcount = r.read_u30()
        items = []
        for _ in range(vcount):
            k = r.read_u30()
            v = r.read_u30()
            items.append((k, v))
        metadata.append(MetadataInfo(index=i, name_index=name_i, items=items))

    # AVM2 abcFile: all instance_info entries first, then all class_info entries
    instances: List[InstanceInfo] = []
    classes: List[ClassInfo] = []
    ccount = r.read_u30()
    for _ in range(ccount):
        name_i = r.read_u30()
        super_i = r.read_u30()
        flags = r.read_u8()
        prot = 0
        if flags & 0x08:  # ClassProtectedNs
            prot = r.read_u30()
        icount = r.read_u30()
        ifaces = [r.read_u30() for _ in range(icount)]
        iinit = r.read_u30()
        itraits = parse_traits(r)
        instances.append(
            InstanceInfo(
                name_index=name_i,
                super_index=super_i,
                flags=flags,
                protected_ns=prot,
                interfaces=ifaces,
                iinit=iinit,
                traits=itraits,
            )
        )
    for _ in range(ccount):
        cinit = r.read_u30()
        ctraits = parse_traits(r)
        classes.append(ClassInfo(cinit=cinit, traits=ctraits))

    scripts: List[ScriptInfo] = []
    scount = r.read_u30()
    for _ in range(scount):
        init = r.read_u30()
        straits = parse_traits(r)
        scripts.append(ScriptInfo(init=init, traits=straits))

    bodies: List[MethodBody] = []
    bcount = r.read_u30()
    for _ in range(bcount):
        method_i = r.read_u30()
        max_stack = r.read_u30()
        local_count = r.read_u30()
        init_scope = r.read_u30()
        max_scope = r.read_u30()
        code_len = r.read_u30()
        code = r.read_bytes(code_len)
        ecount = r.read_u30()
        exceptions = []
        for _ in range(ecount):
            start = r.read_u30()
            end = r.read_u30()
            target = r.read_u30()
            exc_type = r.read_u30()
            var_name = r.read_u30()
            exceptions.append(
                ExceptionInfo(start, end, target, exc_type, var_name)
            )
        btraits = parse_traits(r)
        bodies.append(
            MethodBody(
                method=method_i,
                max_stack=max_stack,
                local_count=local_count,
                init_scope=init_scope,
                max_scope=max_scope,
                code=code,
                exceptions=exceptions,
                traits=btraits,
            )
        )

    return AbcFile(
        minor_version=minor,
        major_version=major,
        constant_pool=cp,
        methods=methods,
        metadata=metadata,
        instances=instances,
        classes=classes,
        scripts=scripts,
        bodies=bodies,
        raw=data,
        sha256=hashlib.sha256(data).hexdigest(),
        source_name=source_name,
        complete=True,
        parse_error="",
        bytes_consumed=r.pos,
        trailing_bytes=max(0, len(data) - r.pos),
    )
