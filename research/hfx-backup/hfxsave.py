#!/usr/bin/env python3
"""hfxsave — decode/encode HeroFighterX save files into editable annotated text.

Supported inputs/outputs
-----------------------
  .sol       Flash SharedObject file (what the game itself reads/writes via
             SharedObject.getLocal("heroFighterX")).  LSO container:
             00 BF | u32 len | "TCSO\\x00\\x04\\x00\\x00\\x00\\x00" | u16+name |
             3 pad bytes | 0x03 (AMF3) | body.
             Body = elements:  U29((len<<1)|1)+name  +  AMF3 value  +  0x00
             (verified byte-for-byte against a real device save).
  .hfxsave   Route A container: "HFXSAVE1" + one AMF3 value (the root object
             of SharedObject data) — the format HFXFormat.as imports.

AMF3 subset used by HFX saves (everything else is rejected, not guessed):
  null / undefined / bool / int / double / string / Date / Array /
  dynamic anonymous object / ByteArray.
References are resolved while decoding; encoding always writes values inline
(never references), which is always valid AMF3.

Text format (JSON superset, designed for hand editing):
  * '# ...' comments outside strings are ignored when encoding
  * trailing commas allowed
  * 123 = AMF3 int,  1.5 = AMF3 double,  "text" = string,
    true/false, null, undefined,  date(<ms>) = AMF3 Date,
    bytes(<base64>) = ByteArray
  * comments are regenerated on every decode — edits to values are preserved,
    edits to comments are not.

Usage:
  hfxsave.py decode save.sol            # -> annotated text on stdout
  hfxsave.py decode save.sol -o out.txt
  hfxsave.py encode out.txt -o out.hfxsave          # Route A import format
  hfxsave.py encode out.txt --sol -o out.sol        # game SharedObject format
  hfxsave.py info save.sol
"""

from __future__ import annotations

import argparse
import base64
import datetime
import json
import re
import struct
import sys

MAGIC_HFXSAVE = b"HFXSAVE1"
LSO_SIG = b"TCSO\x00\x04\x00\x00\x00\x00"
DEFAULT_LSO_NAME = "heroFighterX"

MAX_DEPTH = 128          # mirrors HFXFormat.wellFormed MAX_DEPTH
INT_MIN = -(1 << 28)     # U29I signed range (bit28 = sign, -2^29 offset)
INT_MAX = (1 << 28) - 1


class SaveError(Exception):
    """Any decode/encode failure.  Carries byte offset when known."""

    def __init__(self, msg: str, offset: int | None = None):
        self.offset = offset
        super().__init__(f"{msg} (offset {offset})" if offset is not None else msg)


class TextError(Exception):
    """Text-format parse failure with line/col."""

    def __init__(self, msg: str, line: int, col: int):
        self.line, self.col = line, col
        super().__init__(f"line {line}, col {col}: {msg}")


class _Undefined:
    _inst = None

    def __new__(cls):
        if cls._inst is None:
            cls._inst = super().__new__(cls)
        return cls._inst

    def __repr__(self):
        return "undefined"

    def __eq__(self, other):
        return isinstance(other, _Undefined)

    def __hash__(self):
        return hash("<undefined>")


UNDEFINED = _Undefined()


class AmfDate:
    """AMF3 Date (marker 0x08): milliseconds since epoch, UTC."""

    __slots__ = ("ms",)

    def __init__(self, ms):
        self.ms = ms

    def __eq__(self, other):
        return isinstance(other, AmfDate) and other.ms == self.ms

    def __hash__(self):
        return hash(("AmfDate", self.ms))

    def __repr__(self):
        return f"date({self.ms})"

    def iso(self) -> str:
        try:
            t = self.ms / 1000.0
            if t < 0 or t > 4102444800:  # 2100-01-01
                return "out-of-range"
            return datetime.datetime.fromtimestamp(
                t, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")
        except (OverflowError, OSError, ValueError):
            return "out-of-range"


# ---------------------------------------------------------------------------
# AMF3 reader (mirrors HFXFormat.as / flash-lso amf3 read grammar)
# ---------------------------------------------------------------------------

class AmfReader:
    def __init__(self, buf: bytes, base: int = 0):
        self.buf = buf
        self.pos = base
        self.strings: list[str] = []
        self.objects: list = []

    # -- primitives ---------------------------------------------------------
    def eof(self) -> bool:
        return self.pos >= len(self.buf)

    def u8(self) -> int:
        if self.pos >= len(self.buf):
            raise SaveError("unexpected end of data", self.pos)
        b = self.buf[self.pos]
        self.pos += 1
        return b

    def peek(self) -> int:
        if self.pos >= len(self.buf):
            raise SaveError("unexpected end of data", self.pos)
        return self.buf[self.pos]

    def u29(self) -> int:
        """Up to 3 continuation bytes (7 data bits each) + full 8-bit 4th."""
        acc = 0
        for _ in range(3):
            b = self.u8()
            acc = ((acc << 7) | (b & 0x7F)) & 0x1FFFFFFF
            if (b & 0x80) == 0:
                return acc
        return ((acc << 8) | self.u8()) & 0x1FFFFFFF

    def read_len(self, kind: int) -> tuple[str, int | None]:
        """Length field with reference bit.  kind: 0=string, 1=object.
        Returns ("ref", idx) or ("inline", size)."""
        v = self.u29()
        if (v & 1) == 0:
            return "ref", v >> 1
        return "inline", v >> 1

    # -- string -------------------------------------------------------------
    def string(self) -> str:
        mode, val = self.read_len(0)
        if mode == "ref":
            if val >= len(self.strings):
                raise SaveError(f"string reference #{val} out of range", self.pos)
            return self.strings[val]
        if val == 0:
            return ""            # empty strings never enter the table
        end = self.pos + val
        if end > len(self.buf):
            raise SaveError("string truncated", self.pos)
        raw = self.buf[self.pos:end]
        self.pos = end
        try:
            s = raw.decode("utf-8")   # strict: rejects overlong/surrogate
        except UnicodeDecodeError as e:
            raise SaveError(f"invalid UTF-8 in string: {e}", self.pos) from None
        self.strings.append(s)
        return s

    # -- values -------------------------------------------------------------
    def value(self, depth: int = 0):
        if depth > MAX_DEPTH:
            raise SaveError(f"nesting deeper than {MAX_DEPTH}", self.pos)
        m = self.u8()
        if m == 0x00:
            return UNDEFINED
        if m == 0x01:
            return None
        if m == 0x02:
            return False
        if m == 0x03:
            return True
        if m == 0x04:
            u = self.u29()
            return u - (1 << 29) if (u & (1 << 28)) else u
        if m == 0x05:
            if self.pos + 8 > len(self.buf):
                raise SaveError("double truncated", self.pos)
            d = struct.unpack_from(">d", self.buf, self.pos)[0]
            self.pos += 8
            return d
        if m == 0x06:
            return self.string()
        if m == 0x08:
            return self._date(depth)
        if m == 0x09:
            return self._array(depth)
        if m == 0x0A:
            return self._object(depth)
        if m == 0x0C:
            return self._bytearray()
        raise SaveError(f"unsupported AMF3 marker 0x{m:02x}", self.pos - 1)

    def _register(self, container):
        self.objects.append(container)
        return container

    def _date(self, depth: int) -> AmfDate:
        mode, val = self.read_len(1)
        if mode == "ref":
            if val >= len(self.objects) or not isinstance(self.objects[val], AmfDate):
                raise SaveError(f"date reference #{val} out of range", self.pos)
            return self.objects[val]
        self._register(None)  # placeholder replaced below (order matters)
        if self.pos + 8 > len(self.buf):
            raise SaveError("date truncated", self.pos)
        ms = struct.unpack_from(">d", self.buf, self.pos)[0]
        self.pos += 8
        d = AmfDate(ms)
        self.objects[-1] = d
        return d

    def _array(self, depth: int) -> list:
        mode, count = self.read_len(1)
        if mode == "ref":
            if count >= len(self.objects) or not isinstance(self.objects[count], list):
                raise SaveError(f"array reference #{count} out of range", self.pos)
            return self.objects[count]
        # flash-lso OOM guard: dense count cannot exceed remaining input
        if count > len(self.buf) - self.pos:
            raise SaveError("array length exceeds input size", self.pos)
        arr: list = []
        self._register(arr)
        # associative section: first key; empty key (0) -> none
        mode, klen = self.read_len(0)
        if mode == "ref" or klen > 0:
            raise SaveError(
                "associative (key/value) array section is not supported by "
                "the text format", self.pos)
        for _ in range(count):
            arr.append(self.value(depth + 1))
        return arr

    def _object(self, depth: int) -> dict:
        h = self.u29()
        if (h & 1) == 0:
            idx = h >> 1
            if idx >= len(self.objects) or not isinstance(self.objects[idx], dict):
                raise SaveError(f"object reference #{idx} out of range", self.pos)
            return self.objects[idx]
        cls = h >> 1
        if (cls & 1) == 0:
            raise SaveError("sealed/trait-referenced objects are not "
                            "supported (HFX saves use dynamic objects)", self.pos)
        cbody = cls >> 1
        alias = self.string()          # class alias ("" for anonymous)
        enc = cbody & 3
        sealed = cbody >> 2
        if enc & 1:
            raise SaveError("externalizable objects are not supported", self.pos)
        if sealed:
            raise SaveError(
                f"sealed class instance (alias {alias!r}, {sealed} sealed "
                "members) is not supported by the text format", self.pos)
        obj: dict = {}
        self._register(obj)
        if enc & 2:                    # dynamic members until empty name
            while True:
                mode, nlen = self.read_len(0)
                if mode == "ref":
                    raise SaveError("string reference used as member name",
                                    self.pos)
                if nlen == 0:
                    break
                if nlen > len(self.buf) - self.pos:
                    raise SaveError("member name truncated", self.pos)
                # inline name (must not consume table slot twice): read raw
                raw = self.buf[self.pos:self.pos + nlen]
                self.pos += nlen
                try:
                    name = raw.decode("utf-8")
                except UnicodeDecodeError as e:
                    raise SaveError(f"invalid UTF-8 in member name: {e}",
                                    self.pos) from None
                self.strings.append(name)
                obj[name] = self.value(depth + 1)
        return obj

    def _bytearray(self) -> bytes:
        mode, size = self.read_len(1)
        if mode == "ref":
            if size >= len(self.objects) or not isinstance(self.objects[size], bytes):
                raise SaveError(f"bytearray reference #{size} out of range",
                                self.pos)
            return self.objects[size]
        if size > len(self.buf) - self.pos:
            raise SaveError("bytearray truncated", self.pos)
        raw = self.buf[self.pos:self.pos + size]
        self.pos += size
        self._register(raw)
        return raw


# ---------------------------------------------------------------------------
# AMF3 writer (inline only)
# ---------------------------------------------------------------------------

def _u29(v: int) -> bytes:
    if not (0 <= v <= 0x1FFFFFFF):
        raise SaveError(f"U29 value out of range: {v}")
    if v < 0x80:
        return bytes([v])
    if v < 0x4000:
        return bytes([0x80 | (v >> 7), v & 0x7F])
    if v < 0x200000:
        return bytes([0xC0 | (v >> 14), 0x80 | ((v >> 7) & 0x7F), v & 0x7F])
    return bytes([0x80 | ((v >> 22) & 0x7F), 0x80 | ((v >> 15) & 0x7F),
                  0x80 | ((v >> 8) & 0x7F), v & 0xFF])


def _u29_int(v: int) -> bytes:
    if not (INT_MIN <= v <= INT_MAX):
        raise SaveError(
            f"integer {v} outside AMF3 U29I range [{INT_MIN}, {INT_MAX}]; "
            "write it as a double instead (e.g. add '.0')")
    return _u29(v + (1 << 29) if v < 0 else v)


def _utf8(s: str) -> bytes:
    return s.encode("utf-8")


def write_value(v, depth: int = 0) -> bytes:
    if depth > MAX_DEPTH:
        raise SaveError(f"nesting deeper than {MAX_DEPTH}")
    if v is UNDEFINED:
        return b"\x00"
    if v is None:
        return b"\x01"
    if v is True:
        return b"\x03"
    if v is False:
        return b"\x02"
    if isinstance(v, int):
        return b"\x04" + _u29_int(v)
    if isinstance(v, float):
        if v != v or v in (float("inf"), float("-inf")):
            raise SaveError("NaN/Infinity cannot be represented in a save")
        return b"\x05" + struct.pack(">d", v)
    if isinstance(v, str):
        raw = _utf8(v)
        return b"\x06" + _u29((len(raw) << 1) | 1) + raw
    if isinstance(v, AmfDate):
        return b"\x08\x01" + struct.pack(">d", float(v.ms))
    if isinstance(v, bytes):
        return b"\x0c" + _u29((len(v) << 1) | 1) + v
    if isinstance(v, list):
        body = b"".join(write_value(x, depth + 1) for x in v)
        return b"\x09" + _u29((len(v) << 1) | 1) + b"\x01" + body
    if isinstance(v, dict):
        # dynamic anonymous object: 0x0A + U29((2<<2)|3 = 0x0B) + alias ""
        out = bytearray(b"\x0a\x0b\x01")
        for k, val in v.items():
            if not isinstance(k, str):
                raise SaveError(f"non-string object key: {k!r}")
            raw = _utf8(k)
            out += _u29((len(raw) << 1) | 1) + raw
            out += write_value(val, depth + 1)
        out += b"\x01"          # empty member name terminates dynamic section
        return bytes(out)
    raise SaveError(f"cannot encode value of type {type(v).__name__}")


# ---------------------------------------------------------------------------
# Containers: .sol (LSO) and .hfxsave
# ---------------------------------------------------------------------------

def decode_sol(buf: bytes) -> tuple[str, dict]:
    """Return (lso_name, root_object)."""
    if len(buf) < 22 or buf[0] != 0x00 or buf[1] != 0xBF:
        raise SaveError("not a Flash .sol/.sol-style LSO file (missing 00 BF)")
    declared = struct.unpack_from(">I", buf, 2)[0]
    if declared != len(buf) - 6:
        raise SaveError(
            f"LSO length field {declared} != file size {len(buf)} - 6 "
            "(truncated or corrupt file)")
    if buf[6:16] != LSO_SIG[:4] + LSO_SIG[4:]:
        if buf[6:10] != b"TCSO":
            raise SaveError("bad LSO signature (expected TCSO)")
        if buf[10:12] != b"\x00\x04":
            raise SaveError("LSO is not AMF3 (version byte != 00 04)")
    nlen = struct.unpack_from(">H", buf, 16)[0]
    name_end = 18 + nlen
    if name_end + 4 > len(buf):
        raise SaveError("LSO name truncated", 16)
    name = buf[18:name_end].decode("utf-8", "replace")
    # 3 pad bytes + version byte
    if buf[name_end + 3] != 0x03:
        raise SaveError("unsupported LSO body encoding "
                        f"(version byte 0x{buf[name_end + 3]:02x}, want 0x03)",
                        name_end + 3)
    r = AmfReader(buf, base=name_end + 4)
    root: dict = {}
    while True:
        if r.eof():
            break
        if r.pos == len(buf) - 1 and r.peek() == 0x00:
            r.u8()                       # lone trailing terminator
            break
        mode, nlen2 = r.read_len(0)
        if mode == "ref":
            raise SaveError("string reference used as element name", r.pos)
        if nlen2 == 0:
            # empty name: either stray terminator or corrupt
            if r.pos >= len(buf):
                break
            raise SaveError("empty element name in LSO body", r.pos)
        if nlen2 > len(buf) - r.pos:
            raise SaveError("element name truncated", r.pos)
        raw = buf[r.pos:r.pos + nlen2]
        r.pos += nlen2
        try:
            key = raw.decode("utf-8")
        except UnicodeDecodeError as e:
            raise SaveError(f"invalid UTF-8 in element name: {e}", r.pos) from None
        r.strings.append(key)
        if key in root:
            raise SaveError(f"duplicate element {key!r} in LSO body", r.pos)
        root[key] = r.value(depth=1)
        # element separator: 0x00, or clean EOF after the last element
        if r.eof():
            break
        sep = r.u8()
        if sep != 0x00:
            raise SaveError(
                f"expected 0x00 element separator, found 0x{sep:02x}", r.pos - 1)
    if not isinstance(root, dict):
        raise SaveError("LSO body did not contain an object")
    return name, root


def encode_sol(name: str, root: dict) -> bytes:
    if not isinstance(root, dict):
        raise SaveError("root must be an object")
    nb = name.encode("utf-8")
    body = bytearray()
    for k, v in root.items():
        kb = k.encode("utf-8")
        body += _u29((len(kb) << 1) | 1) + kb
        body += write_value(v, depth=1)
        body += b"\x00"
    head = (b"\x00\xbf" + struct.pack(">I", 0) + LSO_SIG
            + struct.pack(">H", len(nb)) + nb + b"\x00\x00\x00\x03")
    out = head + bytes(body)
    return out[:2] + struct.pack(">I", len(out) - 6) + out[6:]


def decode_hfxsave(buf: bytes) -> dict:
    if not buf.startswith(MAGIC_HFXSAVE):
        raise SaveError('missing "HFXSAVE1" magic')
    r = AmfReader(buf, base=8)
    root = r.value(depth=0)
    if not isinstance(root, dict):
        raise SaveError("root of .hfxsave is not an object "
                        f"(got {type(root).__name__})")
    if not r.eof():
        raise SaveError(f"{len(buf) - r.pos} trailing bytes after root object",
                        r.pos)
    return root


def encode_hfxsave(root: dict) -> bytes:
    if not isinstance(root, dict):
        raise SaveError("root must be an object")
    return MAGIC_HFXSAVE + write_value(root, depth=0)


def detect_format(buf: bytes) -> str:
    if buf.startswith(MAGIC_HFXSAVE):
        return "hfxsave"
    if len(buf) >= 2 and buf[0] == 0x00 and buf[1] == 0xBF:
        return "sol"
    raise SaveError("unrecognized file: neither HFXSAVE1 magic nor LSO 00 BF "
                    "header")


def cycle_check(root) -> None:
    """Reject cyclic object graphs (not expressible in the text format)."""
    stack: set[int] = set()

    def walk(v):
        if isinstance(v, (dict, list)):
            i = id(v)
            if i in stack:
                raise SaveError("cyclic reference in save graph")
            stack.add(i)
            for x in (v.values() if isinstance(v, dict) else v):
                walk(x)
            stack.discard(i)

    walk(root)


# ---------------------------------------------------------------------------
# Deep equality (type-strict: int and double are different types)
# ---------------------------------------------------------------------------

def deep_equal(a, b) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, int) and isinstance(b, int):
        return a == b
    if isinstance(a, float) and isinstance(b, float):
        return a == b or (a != a and b != b)
    if type(a) is not type(b):
        return False
    if isinstance(a, str) or isinstance(a, bytes):
        return a == b
    if isinstance(a, AmfDate):
        return a == b
    if a is UNDEFINED or b is UNDEFINED:
        return isinstance(a, _Undefined) and isinstance(b, _Undefined)
    if a is None:
        return b is None
    if isinstance(a, list):
        return len(a) == len(b) and all(deep_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, dict):
        return list(a.keys()) == list(b.keys()) and all(
            deep_equal(a[k], b[k]) for k in a)
    return a == b


# ---------------------------------------------------------------------------
# Per-key annotations (from HeroFighterX_FullVer.swf ABC analysis: cinit
# defaults, the serializer method#280, per-key flushers and the UI methods)
# ---------------------------------------------------------------------------

class Ann:
    __slots__ = ("desc", "notes", "elem")

    def __init__(self, desc: str, notes=(), elem=None):
        self.desc = desc
        self.notes = list(notes)
        self.elem = elem      # callable(i, value) -> str|None for array rows


def _hero_elem(i, v):
    if isinstance(v, int):
        lvl, rem = divmod(v, 1000)
        if v == 0:
            return f"hero {i + 1}: locked"
        extra = f", exp remainder {rem}" if rem else ""
        return f"hero {i + 1}: level {lvl}{extra}"
    return None


def _stage_row(i, v):
    if isinstance(v, list) and v:
        if all(x == 17 for x in v):
            return f"act {i + 1}: cleared"
        if all(x == 0 for x in v):
            return f"act {i + 1}: untouched"
        return f"act {i + 1}: in progress {v[:8]}"
    return f"act {i + 1}"


def _idx_elem(unit):
    def f(i, v):
        return f"{unit} {i + 1}: {v}"
    return f


ANN: dict[str, Ann] = {
    "pow_c": Ann(
        "hero power/level array, index = hero ID - 1",
        ["value = level * 1000 exactly (0 = locked).  50000 = level 50.",
         "Unlocking happens in-game via pow.c = level*1000 (method#306); "
         "raise pow_lc[hero] together with this (keep >= new level)."],
        elem=_hero_elem),
    "pow_lc": Ann(
        "hero level cap, index = hero ID - 1",
        ["Game sets it to GetLevelCap(level) when unlocking/leveling.",
         "Keep this >= pow_c[i]/1000 so the hero is not treated as "
         "over-leveled.  Fixture: -1 for the unlocked hero, 10 for locked."],
        elem=lambda i, v: f"hero {i + 1}: cap {v}"),
    "stages": Ann(
        "per-act progress matrix [act][mode]",
        ["rows = act index (save allocates 40; game's active map: "
         "act_max=6, gamemap_max_act_no=8); columns = mode: 0 tutorial, "
         "1 duel, 2 mission, 3 story, 4 battle, 5 tournament, 6 vs, "
         "7 training (8-15 unused).",
         "cell 0 = untouched, 17 = act cleared (exactly what the game "
         "writes for every act below act_reached, method#344), other = "
         "progress within the current act.",
         "To unlock story: raise act_reached and set the acts below it to "
         "rows of 17 — mirroring the game's own state.  The game rebuilds "
         "the stage_lv/last_lv caches from this on load."],
        elem=_stage_row),
    "act_reached": Ann(
        "highest story act reached",
        ["Acts with index < act_reached are treated as fully cleared.",
         "Raise together with 'stages' (see that key) so the map matches."]),
    "stage_lv": Ann(
        "auto-recomputed per-stage level cache [act][mode][?]",
        ["Computed by the game from stages/pow on load (methods #338/#341, "
         "serializer #280).  Leave unchanged; the game repairs it."]),
    "last_lv": Ann(
        "auto-recomputed power-score cache",
        ["Derived by the game (level-calc helper).  Leave unchanged."]),
    "cards_num": Ann(
        "card ownership counts, index = card ID (20 cards)",
        ["Fresh-save default [1,1,1,1,0,...]: first four cards owned once.",
         "Raise a count to own more copies (the game sums these for deck "
         "capacity in GameSetupRun)."],
        elem=_idx_elem("card")),
    "get_card_sequence": Ann(
        "gacha draw sequence (order cards are granted)",
        ["Controls the next cards handed out by GetCardRun; leave unless "
         "you are deliberately steering draws."]),
    "gem": Ann(
        "premium currency — DISPLAY value, re-derived on load",
        ["WARNING: on load the game recomputes gem from 'ham' "
         "(odd ham -> ham-9777; even ham -> ham/4, method#315).",
         "To set gems to G you MUST also set ham = G+9777 if G is even, "
         "else ham = G*4 (the game's own save formula, method#314)."],
        elem=None),
    "ham": Ann(
        "authoritative gem store (obfuscated partner of 'gem')",
        ["Keep consistent with 'gem' (see gem note): even gem -> "
         "ham = gem + 9777; odd gem -> ham = gem * 4.",
         "Fixture check: gem 300 <-> ham 10077."]),
    "energy": Ann(
        "current energy points",
        ["Default 4; refills over time against energy_date.  Raise for "
         "immediate play; also set energy_date back to trigger a refill."]),
    "energy_date": Ann(
        "Date of last energy tick (refill timer)",
        ["Set to an old date to make the game refill energy on next load."]),
    "last_play_date": Ann(
        "Date of last session (daily/yearly bonus checks)",
        ["The game compares fullYear() against now (method#309) for "
         "returning-player logic."]),
    "training_date": Ann(
        "Date of last training action (training cooldown timer)"),
    "next_ad_date": Ann(
        "Date when the next rewarded ad becomes available",
        ["Set into the past to re-enable the ad immediately."]),
    "full_version": Ann(
        "true = full (paid) version unlocked",
        ["Server cloud-load refuses 'full' saves on non-upgraded devices; "
         "the local flag itself is just a bool."]),
    "isAdmin": Ann(
        "developer flag (IAB test mode)",
        ["Set by the server when a cloud save reports full==4096 "
         "(methods #361/#364); gates in-app-purchase consume/restore "
         "testing only — no gameplay unlock was found for it."]),
    "player_name": Ann("player display name (string)"),
    "player_id": Ann("player/account identifier (string)"),
    "invite_code": Ann("this player's invite code (string)"),
    "by_code": Ann("invite code this player entered (string)"),
    "referrals": Ann("invite/referral bookkeeping (server-synced)"),
    "referral_num": Ann("number of successful referrals"),
    "all_referral_u": Ann("referral reward bookkeeping (server-synced)"),
    "gained_3_star_by_entercode": Ann(
        "reward flag: 3-star bonus claimed via invite code"),
    "name_changed": Ann("how many times the display name was changed"),
    "intro_done": Ann("intro cinematic already shown (true = skip)"),
    "tutorial_done": Ann("tutorial already completed (true = skip)"),
    "mode_to_choose": Ann(
        "menu cursor: selected game mode (255 = none selected)"),
    "stage_to_choose": Ann(
        "menu cursor: selected stage (255 = none selected)"),
    "total_win": Ann("lifetime wins (stat)"),
    "total_lose": Ann("lifetime losses (stat)"),
    "total_min": Ann("lifetime minutes played (stat)"),
    "total_day": Ann("lifetime days played (stat)"),
    "total_training": Ann("lifetime training count (stat)"),
    "lv_adjust": Ann(
        "cloud level-reconciliation counter (sentinels 254/255 seen)",
        ["Used when merging server saves; leave unchanged unless syncing "
         "with the cloud."]),
    "lv_last_adjust": Ann(
        "cloud level-reconciliation partner of lv_adjust"),
    "need_hard_beat": Ann(
        "server heartbeat flag (sync/anti-tamper transport)"),
    "saved_hold": Ann(
        "cloud save in-flight flag (set while a server save is pending)"),
    "update_u": Ann("server update flag (role unverified — leave unchanged)"),
    "op_key": Ann("server operation key (sync-related — leave unchanged)"),
    "crazy": Ann("game flag (exact role unverified — leave unchanged)"),
    "ann": Ann("server announcement text shown at startup (string)"),
    "iha": Ann(
        "ad/landing-page config [shown index, version YYYYMMDD, "
        "(banner URL, landing URL)*]",
        ["Not gameplay.  Fixture = [0, 20150104] (no ad URLs configured)."]),
    "dir_x": Ann("control layout: d-pad x position"),
    "dir_y": Ann("control layout: d-pad y position"),
    "dir_s": Ann("control layout: d-pad scale"),
    "buttons_x": Ann("control layout: action buttons x position"),
    "buttons_y": Ann("control layout: action buttons y position"),
    "buttons_s": Ann("control layout: action buttons scale"),
    "command_x": Ann("control layout: special-command button x"),
    "command_y": Ann("control layout: special-command button y"),
}


# ---------------------------------------------------------------------------
# Text writer (annotated, JSON superset)
# ---------------------------------------------------------------------------

def _tok(v) -> str:
    if v is UNDEFINED:
        return "undefined"
    if v is None:
        return "null"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if v != v:
            return "nan"          # never emitted: rejected at decode
        if v in (float("inf"), float("-inf")):
            return "inf" if v > 0 else "-inf"
        s = repr(v)
        return s if ("." in s or "e" in s or "E" in s) else s + ".0"
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, bytes):
        return "bytes(%s)" % json.dumps(base64.b64encode(v).decode("ascii"))
    if isinstance(v, AmfDate):
        return f"date({int(v.ms) if float(v.ms).is_integer() else v.ms})"
    raise SaveError(f"no token for {type(v).__name__}")


def _scalar(v) -> bool:
    return not isinstance(v, (list, dict))


def _render(v, indent: int, elem=None, key=None):
    """Return list of lines for value v (without trailing comma)."""
    pad = "  " * indent
    if _scalar(v):
        line = _tok(v)
        c = elem(0, v) if (elem and isinstance(v, (int, float))) else None
        if isinstance(v, AmfDate) and key in ANN:
            c = v.iso()
        return [line + (f"  # {c}" if c else "")]
    if isinstance(v, list):
        if all(_scalar(x) for x in v) and len(v) <= 12:
            return ["[" + ", ".join(_tok(x) for x in v) + "]"]
        if all(_scalar(x) for x in v):
            # long scalar array: one element per line with per-index comment
            lines = ["["]
            for i, x in enumerate(v):
                c = elem(i, x) if elem else None
                suffix = f"  # {c}" if c else ""
                lines.append(f"{pad}  {_tok(x)},{suffix}")
            lines.append(pad + "]")
            return lines
        # array of arrays / mixed: rows on their own lines when rows are
        # short scalar lists
        if all(isinstance(x, list) and all(_scalar(y) for y in x)
               and len(x) <= 16 for x in v):
            lines = ["["]
            for i, row in enumerate(v):
                c = elem(i, row) if elem else None
                suffix = f"  # {c}" if c else ""
                body = ", ".join(_tok(y) for y in row)
                lines.append(f"{pad}  [{body}],{suffix}")
            lines.append(pad + "]")
            return lines
        lines = ["["]
        for i, x in enumerate(v):
            c = elem(i, x) if elem else None
            sub = _render(x, indent + 1, elem=None)
            head = f"{pad}  " + sub[0]
            if len(sub) == 1:
                lines.append(head + "," + (f"  # {c}" if c else ""))
            else:
                if c:
                    lines.append(f"{pad}  # {c}")
                lines.append(head + ",")
                lines.extend(sub[1:-1])
                lines.append(sub[-1] + ",")
        lines.append(pad + "]")
        return lines
    if isinstance(v, dict):
        lines = ["{"]
        for k, x in v.items():
            sub = _render(x, indent + 1)
            head = f'{pad}  {json.dumps(k, ensure_ascii=False)}: ' + sub[0]
            if len(sub) == 1:
                lines.append(head + ",")
            else:
                lines.append(head)
                lines.extend(sub[1:-1])
                lines.append(sub[-1] + ",")
        lines.append(pad + "}")
        return lines
    raise SaveError(f"cannot render {type(v).__name__}")


def render_text(root: dict, meta: dict, annotations: bool = True) -> str:
    out: list[str] = []
    out.append("# HeroFighterX save — decoded by research/hfx-backup/hfxsave.py")
    out.append(f"# source: {meta['source']} ({meta['size']} bytes, "
               f"format {meta['fmt']}, {len(root)} keys)")
    if meta.get("lso_name") is not None:
        out.append(f'# LSO name: "{meta["lso_name"]}" '
                   "(encode --sol reuses it; default is "
                   f'"{DEFAULT_LSO_NAME}")')
    out.append("#")
    out.append("# This file is JSON-like and fully re-encodable:")
    out.append("#   123 = AMF3 int      1.5 = AMF3 double     \"s\" = string")
    out.append("#   true/false  null  undefined  date(<ms>)  bytes(<base64>)")
    out.append("#   '#' comments and trailing commas are ignored when encoding.")
    out.append("# Values keep their AMF3 type exactly as decoded.")
    out.append("#")
    out.append("# CAUTION: edit 'gem' and 'ham' together — the game re-derives")
    out.append("# gem from ham on every load (see the gem/ham notes below).")
    out.append("#")
    out.append("# Re-run decode to regenerate these comments after editing.")
    out.append("{")
    for k, v in root.items():
        a = ANN.get(k)
        if annotations and a is not None:
            out.append(f"  # {k} — {a.desc}")
            for n in a.notes:
                out.append(f"  #   {n}")
        elif annotations:
            out.append(f"  # {k} — (no annotation for this key; type kept "
                       "as decoded)")
        sub = _render(v, 1, elem=(a.elem if a else None), key=k)
        head = f'  {json.dumps(k, ensure_ascii=False)}: ' + sub[0]
        if len(sub) == 1:
            out.append(head + ",")
        else:
            out.append(head)
            out.extend(sub[1:-1])
            out.append(sub[-1] + ",")
    out.append("}")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------
# Text parser (JSON superset)
# ---------------------------------------------------------------------------

_NUM_RE = re.compile(r"-?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?")
_DATE_RE = re.compile(r"date\(\s*(-?\d+(?:\.\d+)?)\s*\)")
_BYTES_RE = re.compile(r"bytes\(\s*\"([A-Za-z0-9+/=]*)\"\s*\)")


class TextParser:
    def __init__(self, text: str):
        self.s = text
        self.i = 0
        self.line = 1
        self.col = 1

    def fail(self, msg):
        raise TextError(msg, self.line, self.col)

    def advance(self, n: int = 1):
        for _ in range(n):
            if self.i < len(self.s):
                if self.s[self.i] == "\n":
                    self.line += 1
                    self.col = 1
                else:
                    self.col += 1
                self.i += 1

    def skip_ws(self):
        while self.i < len(self.s):
            c = self.s[self.i]
            if c in " \t\r\n":
                self.advance()
            elif c == "#":
                while self.i < len(self.s) and self.s[self.i] != "\n":
                    self.advance()
            else:
                return

    def peek(self) -> str:
        self.skip_ws()
        if self.i >= len(self.s):
            self.fail("unexpected end of file")
        return self.s[self.i]

    def expect(self, ch: str):
        if self.peek() != ch:
            self.fail(f"expected {ch!r}, found {self.s[self.i]!r}")
        self.advance()

    def parse(self) -> dict:
        v = self.value(0)
        self.skip_ws()
        if self.i < len(self.s):
            self.fail("trailing content after root object")
        if not isinstance(v, dict):
            self.fail("root value must be an object { ... }")
        return v

    def value(self, depth: int):
        if depth > MAX_DEPTH:
            self.fail(f"nesting deeper than {MAX_DEPTH}")
        c = self.peek()
        if c == "{":
            return self.obj(depth)
        if c == "[":
            return self.arr(depth)
        if c == '"':
            return self.string()
        if c == "-" or c.isdigit() or c == ".":
            return self.number()
        if self.s.startswith("true", self.i):
            self.advance(4)
            return True
        if self.s.startswith("false", self.i):
            self.advance(5)
            return False
        if self.s.startswith("null", self.i):
            self.advance(4)
            return None
        if self.s.startswith("undefined", self.i):
            self.advance(9)
            return UNDEFINED
        m = _DATE_RE.match(self.s, self.i)
        if m:
            self.advance(m.end() - self.i)
            val = float(m.group(1))
            return AmfDate(int(val) if float(val).is_integer() else val)
        m = _BYTES_RE.match(self.s, self.i)
        if m:
            self.advance(m.end() - self.i)
            try:
                return base64.b64decode(m.group(1), validate=True)
            except Exception:
                self.fail("invalid base64 in bytes(...)")
        self.fail(f"cannot parse value starting with {c!r}")

    def obj(self, depth: int) -> dict:
        self.expect("{")
        d: dict = {}
        while True:
            if self.peek() == "}":
                self.advance()
                return d
            if self.peek() != '"':
                self.fail("object key must be a quoted string")
            k = self.string()
            self.expect(":")
            if k in d:
                self.fail(f"duplicate key {k!r}")
            d[k] = self.value(depth + 1)
            c = self.peek()
            if c == ",":
                self.advance()
                continue
            if c == "}":
                self.advance()
                return d
            self.fail(f"expected ',' or '}}', found {c!r}")

    def arr(self, depth: int) -> list:
        self.expect("[")
        a: list = []
        while True:
            if self.peek() == "]":
                self.advance()
                return a
            a.append(self.value(depth + 1))
            c = self.peek()
            if c == ",":
                self.advance()
                continue
            if c == "]":
                self.advance()
                return a
            self.fail(f"expected ',' or ']', found {c!r}")

    def string(self) -> str:
        start = self.i
        self.expect('"')
        j = self.i
        while True:
            if j >= len(self.s):
                self.fail("unterminated string")
            if self.s[j] == "\\":
                j += 2
                continue
            if self.s[j] == '"':
                break
            j += 1
        raw = self.s[self.i:j + 1]
        try:
            s = json.loads(raw)
        except ValueError as e:
            self.fail(f"bad string escape: {e}")
        self.advance(j + 1 - self.i)
        assert self.s[start] == '"'
        return s

    def number(self):
        m = _NUM_RE.match(self.s, self.i)
        if not m:
            self.fail("bad number")
        text = m.group(0)
        self.advance(len(text))
        if any(ch in text for ch in ".eE"):
            v = float(text)
            if v != v or v in (float("inf"), float("-inf")):
                self.fail("NaN/Infinity not allowed")
            return v
        return int(text)


# ---------------------------------------------------------------------------
# info
# ---------------------------------------------------------------------------

def _brief(v, limit=60) -> str:
    if isinstance(v, list):
        head = ", ".join(
            _tok(x) if _scalar(x) else ("[...]" if isinstance(x, list) else "{...}")
            for x in v[:6])
        s = f"[{head}{', ...' if len(v) > 6 else ''}] ({len(v)} items)"
    elif isinstance(v, dict):
        s = f"{{{len(v)} keys}}"
    elif isinstance(v, AmfDate):
        s = f"date({v.ms}) = {v.iso()}"
    elif isinstance(v, str):
        s = json.dumps(v, ensure_ascii=False)
    else:
        s = _tok(v)
    if len(s) > limit:
        s = s[: limit - 3] + "..."
    return s


def _type_name(v) -> str:
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return "int"
    if isinstance(v, float):
        return "double"
    if isinstance(v, str):
        return "string"
    if isinstance(v, AmfDate):
        return "date"
    if isinstance(v, bytes):
        return "bytes"
    if isinstance(v, list):
        return "array"
    if isinstance(v, dict):
        return "object"
    if v is None:
        return "null"
    if v is UNDEFINED:
        return "undefined"
    return type(v).__name__


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _load(path: str) -> tuple[bytes, str]:
    try:
        with open(path, "rb") as f:
            buf = f.read()
    except OSError as e:
        raise SaveError(f"cannot read {path}: {e}") from None
    return buf, detect_format(buf)


def _decode_tree(buf: bytes, fmt: str):
    if fmt == "sol":
        name, root = decode_sol(buf)
        return root, {"lso_name": name}
    return decode_hfxsave(buf), {"lso_name": None}


def cmd_decode(args) -> int:
    buf, fmt = _load(args.input)
    root, meta = _decode_tree(buf, fmt)
    cycle_check(root)
    meta.update(source=args.input, size=len(buf), fmt=fmt)
    text = render_text(root, meta, annotations=not args.no_annotations)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"wrote {args.output} ({len(text)} chars, {len(root)} keys)",
              file=sys.stderr)
    else:
        sys.stdout.write(text)
    return 0


def cmd_encode(args) -> int:
    try:
        with open(args.input, "r", encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        raise SaveError(f"cannot read {args.input}: {e}") from None
    root = TextParser(text).parse()
    cycle_check(root)
    if args.sol:
        out = encode_sol(args.name, root)
        default_ext = ".sol"
    else:
        out = encode_hfxsave(root)
        default_ext = ".hfxsave"
    # self-validation: decode our own bytes and compare type-strict
    if args.sol:
        got_name, got = decode_sol(out)
        if got_name != args.name:
            raise SaveError("round-trip: LSO name mismatch")
    else:
        got = decode_hfxsave(out)
    if not deep_equal(root, got):
        raise SaveError("round-trip validation failed: re-decoded output "
                        "differs from input (internal error)")
    if args.output:
        dest = args.output
    else:
        base = re.sub(r"\.[^.]+$", "", args.input)
        dest = base + default_ext
    with open(dest, "wb") as f:
        f.write(out)
    kind = ".sol (game SharedObject)" if args.sol else ".hfxsave (Route A)"
    print(f"wrote {dest}: {len(out)} bytes, {len(root)} keys, {kind}; "
          "re-decode round-trip OK")
    return 0


def cmd_info(args) -> int:
    buf, fmt = _load(args.input)
    root, meta = _decode_tree(buf, fmt)
    cycle_check(root)
    print(f"file     : {args.input}")
    print(f"format   : {'Flash SharedObject (.sol)' if fmt == 'sol' else '.hfxsave (HFXSAVE1)'}")
    if meta["lso_name"] is not None:
        print(f"LSO name : {meta['lso_name']!r}")
    print(f"size     : {len(buf)} bytes")
    print(f"keys     : {len(root)}")
    print()
    width = max((len(k) for k in root), default=4)
    for k, v in root.items():
        note = ANN[k].desc if k in ANN else ""
        line = f"  {k:<{width}}  {_type_name(v):<8}  {_brief(v)}"
        print(line)
        if note:
            print(f"  {'':<{width}}  {'':<8}  # {note}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="hfxsave.py",
        description="Decode/encode HeroFighterX save files (.sol / .hfxsave) "
                    "as annotated editable text.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("decode", help="save file -> annotated text")
    p.add_argument("input")
    p.add_argument("-o", "--output", help="output path (default stdout)")
    p.add_argument("--no-annotations", action="store_true",
                   help="omit the per-key comment annotations")
    p.set_defaults(fn=cmd_decode)

    p = sub.add_parser("encode", help="text -> save file (validated)")
    p.add_argument("input")
    p.add_argument("-o", "--output", help="output path (default: input with "
                                          ".hfxsave/.sol extension)")
    p.add_argument("--sol", action="store_true",
                   help="write game SharedObject .sol format "
                        "(default: Route A .hfxsave)")
    p.add_argument("--name", default=DEFAULT_LSO_NAME,
                   help=f"LSO name for --sol output (default {DEFAULT_LSO_NAME})")
    p.set_defaults(fn=cmd_encode)

    p = sub.add_parser("info", help="summarize a save file")
    p.add_argument("input")
    p.set_defaults(fn=cmd_info)

    args = ap.parse_args(argv)
    try:
        return args.fn(args)
    except (SaveError, TextError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
