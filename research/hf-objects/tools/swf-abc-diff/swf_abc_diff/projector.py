"""Adobe Flash Player projector (standalone ``.exe``) identity + version.

Two questions are answered for every PE input:

* **Is this the same Flash projector?** — a fingerprint is computed over the
  PE image *without* the game SWF: DOS/PE headers + section raw data. The
  overlay (where projectors append the game SWF) is excluded, and an SWF that
  lives *inside* a section is masked out. Two EXEs that wrap their game in
  the same Flash Player runtime therefore fingerprint identically even though
  the embedded games differ; a rebuilt/re-versioned/foreign projector does
  not. A second **runtime** tier additionally excludes ``.rsrc`` — the icon /
  ``VERSIONINFO`` / manifest that the *game* stamps over the projector — so
  "same runtime code, differently stamped resources" is reported as the same
  runtime rather than as a change.
* **Which Flash Player version is it?** — the PE ``VERSIONINFO`` resource
  (``VS_FIXEDFILEINFO`` + ``StringFileInfo``) is parsed directly; when no
  version resource exists (stripped or custom wrappers) the file is scanned
  for Flash Player version strings as a documented fallback.

Stdlib only — no pefile. Every parse is bounds-checked and fails soft into
notes rather than raising on hostile/truncated resources.
"""

from __future__ import annotations

import hashlib
import re
import struct
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from .swf import SwfError, _find_swf_in_bytes

MACHINE_NAMES = {
    0x014C: "i386",
    0x8664: "amd64",
    0x01C0: "arm",
    0x01C4: "armnt",
    0xAA64: "arm64",
    0x0200: "ia64",
}

RESOURCE_TYPE_VERSION = 16  # RT_VERSION
VS_FIXEDFILEINFO_SIG = 0xFEEF04BD
MAX_VERSION_RESOURCE_BYTES = 16 * 1024 * 1024
MAX_RESOURCE_ENTRIES = 4096
MAX_VERSION_DEPTH = 8

# String-table keys that must NOT be treated as leaf text values.
_NON_STRING_KEYS = {
    "VS_VERSION_INFO",
    "StringFileInfo",
    "StringTable",
    "VarFileInfo",
    "Translation",
}

# Fallback scan patterns (documented, deterministic):
#   * "Adobe Flash Player 32.0.0.465" / "Macromedia Flash Player 10.1.53.64"
#     / "Flash Player 10.1" — the product string used across projector builds;
#   * "WIN 11,2,202,280" — the Flash `Capabilities.version` build string that
#     some embed in resources (reported separately as `build_string`).
_ASCII_FLASH_RE = re.compile(
    rb"(?i)(?:adobe\s+|macromedia\s+)?flash\s+player"
    rb"(?:\s+(?:v(?:ersion)?\.?\s*)?)"
    rb"(\d+(?:\.\d+){0,3})"
)
_ASCII_BUILD_RE = re.compile(rb"(?i)\b(?:WIN|LNX|MAC)\s+\d+,\d+,\d+,\d+\b")
_UNICODE_FLASH_RE = re.compile(
    r"(?i)(?:adobe\s+|macromedia\s+)?flash\s+player"
    r"(?:\s+(?:v(?:ersion)?\.?\s*)?)"
    r"(\d+(?:\.\d+){0,3})"
)
_UNICODE_BUILD_RE = re.compile(r"(?i)\b(?:WIN|LNX|MAC)\s+\d+,\d+,\d+,\d+\b")

# Tokens that identify a VERSIONINFO string table as *the projector's*
# (rather than the game's, which frequently overwrites ProductName etc.).
FLASH_MARKER_TOKENS = (
    "adobe flash player",
    "macromedia flash player",
    "shockwave flash",
    "saflashplayer",
    "macromedia flash",
    "adobe flash",
    "flash player",
    "macromedia",
    "adobe",
)


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


@dataclass
class ProjectorInfo:
    """Identity + version evidence for one PE/Flash-projector input."""

    path: str = ""
    file_size: int = 0
    file_sha256: str = ""
    is_pe: bool = False
    is_projector: bool = False  # PE with a located embedded game SWF
    machine: str = ""
    machine_raw: int = -1
    coff_timestamp: int = -1
    timestamp_utc: str = ""
    # Embedded game SWF
    swf_offset: int = -1
    swf_signature: str = ""
    # Version resource
    has_version_resource: bool = False
    file_version: str = ""
    product_version: str = ""
    fixed_file_version: str = ""
    fixed_product_version: str = ""
    product_name: str = ""
    file_description: str = ""
    company_name: str = ""
    original_filename: str = ""
    legal_copyright: str = ""
    strings: Dict[str, str] = field(default_factory=dict)
    # Best single answer: "which Flash Player is this?"
    flash_version: str = ""
    version_source: str = ""
    build_string: str = ""  # e.g. "WIN 11,2,202,280" when present
    flash_marker: str = ""  # matched product/description text, if any
    # Identity fingerprint (PE image minus the game SWF)
    projector_sha256: str = ""
    fingerprint_method: str = ""
    # Runtime-tier fingerprint: same as above but also excluding ``.rsrc``
    # (icon/VERSIONINFO/manifest — stamped by the game, not by the player).
    projector_runtime_sha256: str = ""
    runtime_fingerprint_method: str = ""
    notes: List[str] = field(default_factory=list)

    @property
    def version_label(self) -> str:
        """Compact human label used in diff reports (`v…` or `unknown`)."""
        return self.flash_version or "unknown version"

    def to_dict(self) -> Dict[str, object]:
        return {
            "path": self.path,
            "file_size": self.file_size,
            "file_sha256": self.file_sha256,
            "is_pe": self.is_pe,
            "is_projector": self.is_projector,
            "machine": self.machine,
            "machine_raw": self.machine_raw,
            "coff_timestamp": self.coff_timestamp,
            "timestamp_utc": self.timestamp_utc,
            "swf_offset": self.swf_offset,
            "swf_signature": self.swf_signature,
            "has_version_resource": self.has_version_resource,
            "file_version": self.file_version,
            "product_version": self.product_version,
            "fixed_file_version": self.fixed_file_version,
            "fixed_product_version": self.fixed_product_version,
            "product_name": self.product_name,
            "file_description": self.file_description,
            "company_name": self.company_name,
            "original_filename": self.original_filename,
            "legal_copyright": self.legal_copyright,
            "strings": dict(self.strings),
            "flash_version": self.flash_version,
            "version_source": self.version_source,
            "build_string": self.build_string,
            "flash_marker": self.flash_marker,
            "projector_sha256": self.projector_sha256,
            "fingerprint_method": self.fingerprint_method,
            "projector_runtime_sha256": self.projector_runtime_sha256,
            "runtime_fingerprint_method": self.runtime_fingerprint_method,
            "notes": list(self.notes),
        }


@dataclass
class _Section:
    name: str
    virtual_size: int
    virtual_address: int
    raw_size: int
    raw_offset: int


@dataclass
class _PeImage:
    data: bytes
    machine: int
    timestamp: int
    sections: List[_Section]
    end_raw: int
    resource_rva: int
    resource_size: int
    is_pe32_plus: bool


# ---------------------------------------------------------------------------
# PE image parsing
# ---------------------------------------------------------------------------


def _parse_pe_image(data: bytes) -> _PeImage:
    """Parse DOS/COFF/optional headers + section table. Raises :class:`SwfError`."""
    if len(data) < 0x40 or data[:2] != b"MZ":
        raise SwfError("not a PE file (missing MZ header)")
    (e_lfanew,) = struct.unpack_from("<I", data, 0x3C)
    if e_lfanew < 0x40 or e_lfanew + 24 > len(data):
        raise SwfError("not a PE file (truncated e_lfanew)")
    if data[e_lfanew : e_lfanew + 4] != b"PE\x00\x00":
        raise SwfError("not a PE file (missing PE signature)")
    coff = e_lfanew + 4
    machine, nsections, timestamp, _sym, _nsym, opt_size, _chars = struct.unpack_from(
        "<HHIIIHH", data, coff
    )
    if nsections > 96:
        raise SwfError(f"implausible PE section count {nsections}")
    opt = coff + 20
    if opt_size < 2 or opt + opt_size > len(data):
        raise SwfError("PE optional header truncated")
    (magic,) = struct.unpack_from("<H", data, opt)
    if magic == 0x10B:
        dd_base, is_plus = 96, False
    elif magic == 0x20B:
        dd_base, is_plus = 112, True
    else:
        dd_base, is_plus = 0, False  # unknown optional magic: no directories

    resource_rva = resource_size = 0
    if dd_base:
        # NumberOfRvaAndSizes sits just before the directory array.
        num_off = dd_base - 4
        if opt + num_off + 4 <= opt + opt_size:
            (num_dirs,) = struct.unpack_from("<I", data, opt + num_off)
            if num_dirs > 2 and opt + dd_base + 24 <= opt + opt_size:
                resource_rva, resource_size = struct.unpack_from(
                    "<II", data, opt + dd_base + 2 * 8
                )

    sec_off = opt + opt_size
    if sec_off + nsections * 40 > len(data):
        raise SwfError("PE section table truncated")

    sections: List[_Section] = []
    end_raw = 0
    for i in range(nsections):
        off = sec_off + i * 40
        raw_name = data[off : off + 8].split(b"\x00", 1)[0]
        name = raw_name.decode("ascii", errors="replace")
        vsize, va, raw_size, raw_ptr = struct.unpack_from("<IIII", data, off + 8)
        if raw_ptr and raw_size and raw_ptr + raw_size <= len(data):
            end_raw = max(end_raw, raw_ptr + raw_size)
        sections.append(_Section(name, vsize, va, raw_size, raw_ptr))

    if end_raw <= 0 or end_raw > len(data):
        # Mirrors container_diff.parse_pe: fall back to the header extent.
        end_raw = min(len(data), sec_off + nsections * 40)
    return _PeImage(
        data=data,
        machine=machine,
        timestamp=timestamp,
        sections=sections,
        end_raw=end_raw,
        resource_rva=resource_rva,
        resource_size=resource_size,
        is_pe32_plus=is_plus,
    )


def _rva_to_offset(img: _PeImage, rva: int) -> Optional[int]:
    if rva <= 0:
        return None
    for s in img.sections:
        span = max(s.virtual_size, s.raw_size)
        if span and s.virtual_address <= rva < s.virtual_address + span:
            off = s.raw_offset + (rva - s.virtual_address)
            if 0 <= off < len(img.data):
                return off
    # Fallback: headers-mapped region (rva inside the image headers).
    if rva < img.end_raw:
        return rva
    return None


# ---------------------------------------------------------------------------
# VERSIONINFO resource
# ---------------------------------------------------------------------------


def _decode_u16z(buf: bytes, pos: int, limit: int) -> Tuple[str, int]:
    """Decode a UTF-16LE NUL-terminated string; returns ``(text, next_pos)``."""
    end = pos
    while end + 1 < limit and not (buf[end] == 0 and buf[end + 1] == 0):
        end += 2
    text = buf[pos:end].decode("utf-16-le", errors="replace")
    return text, min(end + 2, limit)


def _resource_version_blob(img: _PeImage) -> Optional[bytes]:
    """Walk the resource directory to RT_VERSION; return the raw blob."""
    if not img.resource_rva:
        return None
    root = _rva_to_offset(img, img.resource_rva)
    if root is None:
        return None
    data = img.data

    def read_dir(off: int) -> Optional[List[Tuple[int, int]]]:
        if off < 0 or off + 16 > len(data):
            return None
        try:
            _ch, _ts, _maj, _min, n_named, n_ids = struct.unpack_from(
                "<IIHHHH", data, off
            )
        except struct.error:
            return None
        count = n_named + n_ids
        if count <= 0 or count > MAX_RESOURCE_ENTRIES:
            return None
        if off + 16 + count * 8 > len(data):
            return None
        out: List[Tuple[int, int]] = []
        for i in range(count):
            name_id, entry_off = struct.unpack_from("<II", data, off + 16 + i * 8)
            is_named = bool(name_id & 0x80000000)
            entry_id = -1 if is_named else name_id
            out.append((entry_id, entry_off))
        return out

    def subdir(entry_off: int) -> Optional[int]:
        if not entry_off & 0x80000000:
            return None
        return root + (entry_off & 0x7FFFFFFF)

    lvl0 = read_dir(root)
    if not lvl0:
        return None
    ver_entries = [e for e in lvl0 if e[0] == RESOURCE_TYPE_VERSION]
    if not ver_entries:
        return None
    lvl1_off = subdir(ver_entries[0][1])
    if lvl1_off is None:
        return None
    lvl1 = read_dir(lvl1_off)
    if not lvl1:
        return None
    # Prefer a neutral/US language id when several are present.
    lvl1_sorted = sorted(lvl1, key=lambda e: (e[0] not in (0, 0x0409), e[0]))
    lvl2_off = subdir(lvl1_sorted[0][1])
    if lvl2_off is None:
        return None
    lvl2 = read_dir(lvl2_off)
    if not lvl2:
        return None
    data_entry_off = root + (lvl2[0][1] & 0x7FFFFFFF)
    if lvl2[0][1] & 0x80000000:
        return None
    if data_entry_off + 16 > len(data):
        return None
    data_rva, size = struct.unpack_from("<II", data, data_entry_off)
    if size <= 0 or size > MAX_VERSION_RESOURCE_BYTES:
        return None
    blob_off = _rva_to_offset(img, data_rva)
    if blob_off is None or blob_off + size > len(data):
        return None
    return data[blob_off : blob_off + size]


def _dotted(ms: int, ls: int) -> str:
    return f"{(ms >> 16) & 0xFFFF}.{ms & 0xFFFF}.{(ls >> 16) & 0xFFFF}.{ls & 0xFFFF}"


def _value_and_children(
    blob: bytes, pos: int, vpos: int, block_end: int, w_type: int, w_value_length: int
) -> Tuple[bytes, int]:
    """Split a version block into ``(value_bytes, first_child_pos)``.

    ``wType``/``wValueLength`` semantics are ambiguous in the wild — verified
    against real Flash projector resources:

    * the ``VS_VERSION_INFO`` root writes ``wType=0`` with a **byte** length
      for its binary ``VS_FIXEDFILEINFO`` (spec would say words);
    * ``String`` leaves write ``wType=1`` with a **word** length (spec would
      say bytes).

    So both interpretations are tried for a child position (bytes first, then
    words), and a block with no parseable child is treated as a leaf whose
    value runs to the end of the block (NUL-terminated for strings).
    """
    if not w_value_length or vpos >= block_end:
        return b"", vpos

    def children_after(nbytes: int) -> int:
        return pos + (((vpos + nbytes) - pos + 3) & ~3)

    def valid_child(c: int) -> bool:
        if c + 6 > block_end:
            return False
        (length,) = struct.unpack_from("<H", blob, c)
        return 6 <= length and c + length <= block_end

    for nbytes in dict.fromkeys((w_value_length, w_value_length * 2)):
        child = children_after(nbytes)
        if valid_child(child):
            return blob[vpos : min(vpos + nbytes, block_end)], child
    # Leaf: no children — the value occupies the rest of the block.
    return blob[vpos:block_end], block_end


def _parse_version_blob(blob: bytes) -> Tuple[Dict[str, str], Dict[str, str]]:
    """Parse a VS_VERSIONINFO blob → ``(string_table, fixed_info)``.

    Tolerant: a malformed child ends the walk for that branch only; whatever
    was decoded before that point is returned.
    """
    strings: Dict[str, str] = {}
    fixed: Dict[str, str] = {}

    def walk(pos: int, depth: int) -> None:
        if depth > MAX_VERSION_DEPTH or pos + 6 > len(blob):
            return
        w_length, w_value_length, w_type = struct.unpack_from("<HHH", blob, pos)
        if w_length < 6:
            return
        block_end = min(pos + w_length, len(blob))
        if block_end < pos + 6:
            return
        try:
            key, kpos = _decode_u16z(blob, pos + 6, block_end)
        except Exception:  # noqa: BLE001 — hostile encodings never abort a parse
            return
        rel = (kpos - pos + 3) & ~3
        vpos = pos + rel
        if w_value_length and vpos < block_end and key not in _NON_STRING_KEYS:
            # String-table entries are always leaves; toolchains disagree on
            # whether their wValueLength counts words or bytes, so the block's
            # own wLength is the only reliable bound.
            value, child = blob[vpos:block_end], block_end
        else:
            try:
                value, child = _value_and_children(
                    blob, pos, vpos, block_end, w_type, w_value_length
                )
            except Exception:  # noqa: BLE001
                value, child = b"", vpos

        if key == "VS_VERSION_INFO" and len(value) >= 52:
            (sig,) = struct.unpack_from("<I", value, 0)
            if sig == VS_FIXEDFILEINFO_SIG:
                vals = struct.unpack_from("<13I", value, 0)
                fixed["file_version"] = _dotted(vals[2], vals[3])
                fixed["product_version"] = _dotted(vals[4], vals[5])
        elif key and key not in _NON_STRING_KEYS and value:
            text = value.decode("utf-16-le", errors="replace").split("\x00", 1)[0]
            if text and key not in strings:
                strings[key] = text

        # Children: each is a self-describing block with its own wLength and
        # 4-byte alignment (real projector resources pad between entries —
        # verified against HFv0.7+.exe, where FileDescription follows
        # CompanyName at align4(pos + wLength)).
        while child + 6 <= block_end:
            (c_len,) = struct.unpack_from("<H", blob, child)
            if c_len < 6 or child + c_len > block_end:
                break
            walk(child, depth + 1)
            child = (child + c_len + 3) & ~3

    walk(0, 0)
    return strings, fixed


def _looks_like_version(value: str) -> bool:
    v = value.strip()
    if not v or len(v) > 32:
        return False
    return bool(re.fullmatch(r"\d+(?:[.,]\d+){1,3}", v))


def _looks_like_player_version(value: str) -> bool:
    """Would this version plausibly be a Flash Player (5.x … 64.x) release?

    Guards against a game-owned ``VS_FIXEDFILEINFO`` (e.g. ``0.7.1.0``) being
    reported as the embedded player version. Standalone Flash projectors have
    shipped versions 5 through 32 so far; the widened ceiling leaves room for
    future/major builds while rejecting game-style ``0.x``/``1.x`` values.
    """
    if not _looks_like_version(value):
        return False
    try:
        major = int(re.split(r"[.,]", value.strip())[0])
    except (ValueError, IndexError):
        return False
    return 5 <= major <= 64


# ---------------------------------------------------------------------------
# Fallback version scan
# ---------------------------------------------------------------------------


def _scan_flash_version(img: _PeImage) -> Tuple[str, str, str]:
    """Best-effort version scan → ``(version, source, build_string)``.

    Searches the whole file as ASCII/latin-1 and the resource section as
    UTF-16LE (the two encodings VERSIONINFO strings realistically use).
    """
    data = img.data
    best = ("", "", "")
    for m in _ASCII_FLASH_RE.finditer(data):
        ver = m.group(1).decode("ascii", errors="ignore")
        if ver:
            best = (ver, "file scan (ASCII 'Flash Player <version>')", "")
            break
    for m in _ASCII_BUILD_RE.finditer(data):
        b = m.group(0).decode("ascii", errors="ignore")
        if b:
            best = (best[0], best[1], b)
            break

    # UTF-16 pass — restricted to the resource section (bounded work).
    rsrc = b""
    for s in img.sections:
        if (
            s.name == ".rsrc"
            and s.raw_offset
            and s.raw_offset + s.raw_size <= len(data)
            and s.raw_size <= 8 * 1024 * 1024
        ):
            rsrc = data[s.raw_offset : s.raw_offset + s.raw_size]
            break
    if rsrc:
        text = rsrc.decode("utf-16-le", errors="ignore")
        if not best[0]:
            m = _UNICODE_FLASH_RE.search(text)
            if m:
                best = (m.group(1), "rsrc scan (UTF-16 'Flash Player <version>')", "")
        if not best[2]:
            m = _UNICODE_BUILD_RE.search(text)
            if m:
                best = (best[0], best[1], m.group(0))
    return best


# ---------------------------------------------------------------------------
# Fingerprint
# ---------------------------------------------------------------------------


def _fingerprint(
    img: _PeImage, swf_off: int, swf_sig: str
) -> Tuple[str, str, str, str]:
    """Hash the PE image minus the game SWF → two identity tiers.

    ``(image_sha256, image_method, runtime_sha256, runtime_method)``:

    * **image** — raw headers + section raw data with the game SWF excluded
      (overlay dropped, in-section SWF masked). Byte-exact: any difference
      anywhere in the projector image changes it.
    * **runtime** — a canonical, layout-independent view: machine + each
      section's name and content hash, with ``.rsrc`` excluded. The resource
      section (icon/``VERSIONINFO``/manifest) is stamped by the *game*, and
      its size shifts every raw offset, ``VA`` and ``SizeOfImage`` after it,
      so those fields carry no runtime information. Verified on real inputs:
      `Iczzy VS Heater.exe` and `Boss Duel v0.14.exe` hold byte-identical
      Flash 11.4 sections and differ only in ``.rsrc`` — the same runtime
      executable under different game branding, which the image tier alone
      would call "different".
    """
    data = img.data
    end = img.end_raw
    if end <= 0 or end > len(data):
        end = len(data)
    region = bytearray(data[:end])
    method = "PE headers + section raw data (overlay excluded)"

    if 0 <= swf_off < end:
        sec_end = end
        for s in img.sections:
            if s.raw_offset <= swf_off < s.raw_offset + s.raw_size:
                sec_end = s.raw_offset + s.raw_size
                break
        mask_end = sec_end
        if swf_sig == "FWS" and swf_off + 8 <= len(data):
            (flen,) = struct.unpack_from("<I", data, swf_off + 4)
            if 8 <= flen <= len(data):
                mask_end = min(swf_off + flen, sec_end)
        if mask_end > swf_off:
            region[swf_off:mask_end] = b"\x00" * (mask_end - swf_off)
            method = (
                "PE headers + section raw data "
                f"(in-section SWF masked at 0x{swf_off:x}-0x{mask_end:x})"
            )
    elif swf_off >= end and swf_off >= 0:
        method = (
            "PE headers + section raw data (game SWF appended in overlay, excluded)"
        )

    # Runtime tier: canonical code view, independent of stamped resources
    # and of the layout shifts their size causes.
    h = hashlib.sha256()
    h.update(b"swf-abc-diff/projector-runtime/v1")
    h.update(struct.pack("<I", img.machine))
    has_rsrc = False
    for s in img.sections:
        name = s.name.strip().lower().encode("ascii", errors="replace")[:8]
        h.update(name.ljust(8, b"\x00"))
        if name == b".rsrc":
            has_rsrc = True
            h.update(b"stamped-resources-excluded")
            continue
        if s.raw_size <= 0 or s.raw_offset < 0 or s.raw_offset >= len(region):
            h.update(b"empty")
            continue
        stop = min(s.raw_offset + s.raw_size, len(region))
        content = bytes(region[s.raw_offset:stop])
        h.update(struct.pack("<I", len(content)))
        h.update(hashlib.sha256(content).digest())
    runtime_method = (
        "runtime view: machine + per-section content hashes "
        "(game SWF and .rsrc excluded; raw offsets/sizes/VAs ignored)"
        if has_rsrc
        else "runtime view: machine + per-section content hashes "
        "(game SWF excluded; no .rsrc present; raw offsets/sizes/VAs ignored)"
    )
    return (
        hashlib.sha256(region).hexdigest(),
        method,
        h.hexdigest(),
        runtime_method,
    )


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def projector_info(
    data: bytes,
    *,
    path: str = "",
    known_swf: Optional[Tuple[int, str]] = None,
) -> ProjectorInfo:
    """Identify a PE input: Flash projector identity + embedded version.

    ``known_swf`` accepts a pre-located ``(offset, signature)`` result from
    :func:`swf_abc_diff.swf._find_swf_in_bytes` (``(-1, "")`` = already
    scanned, none found) so container diffing does not scan a large file
    twice.

    Raises :class:`SwfError` only when ``data`` is not a parseable PE.
    """
    img = _parse_pe_image(data)
    pi = ProjectorInfo(
        path=path,
        file_size=len(data),
        file_sha256=hashlib.sha256(data).hexdigest(),
        is_pe=True,
        machine=MACHINE_NAMES.get(img.machine, f"0x{img.machine:04x}"),
        machine_raw=img.machine,
        coff_timestamp=img.timestamp,
        timestamp_utc=datetime.fromtimestamp(
            img.timestamp, tz=timezone.utc
        ).strftime("%Y-%m-%d %H:%M:%S UTC")
        if 0 < img.timestamp < 4102444800
        else "",
    )

    # --- embedded game SWF -------------------------------------------------
    if known_swf is not None:
        off, sig = known_swf
    else:
        try:
            off, sig = _find_swf_in_bytes(data)
        except SwfError as e:
            off, sig = -1, ""
            pi.notes.append(f"embedded SWF not located: {e}")
    pi.swf_offset = off
    pi.swf_signature = sig
    pi.is_projector = off >= 0 and bool(sig)

    # --- VERSIONINFO resource ---------------------------------------------
    try:
        blob = _resource_version_blob(img)
    except Exception as e:  # noqa: BLE001 — resource parsing never aborts
        blob = None
        pi.notes.append(f"version resource walk failed: {e}")
    strings: Dict[str, str] = {}
    fixed: Dict[str, str] = {}
    if blob:
        pi.has_version_resource = True
        try:
            strings, fixed = _parse_version_blob(blob)
        except Exception as e:  # noqa: BLE001
            pi.notes.append(f"version resource parse failed: {e}")
    pi.strings = strings
    pi.file_version = strings.get("FileVersion", "")
    pi.product_version = strings.get("ProductVersion", "")
    pi.fixed_file_version = fixed.get("file_version", "")
    pi.fixed_product_version = fixed.get("product_version", "")
    pi.product_name = strings.get("ProductName", "")
    pi.file_description = strings.get("FileDescription", "")
    pi.company_name = strings.get("CompanyName", "")
    pi.original_filename = strings.get("OriginalFilename", "")
    pi.legal_copyright = strings.get("LegalCopyright", "")

    # --- best single version answer ---------------------------------------
    # The VERSIONINFO resource is often owned by the *game*, not by the
    # projector runtime (verified: HFv0.7+.exe carries ProductName
    # "Hero Fighter" / ProductVersion 0.7.1 while the actual Flash Player
    # 10.3.183.11 sits in VS_FIXEDFILEINFO). So a string-table version is
    # only trusted as "the Flash Player version" when the string table
    # itself identifies Flash Player; otherwise the fixed-info version (which
    # the projector toolchain stamps) or the file scan wins.
    marker_blob = " ".join(
        (pi.product_name, pi.file_description, pi.company_name, pi.original_filename)
    ).lower()
    for token in FLASH_MARKER_TOKENS:
        if token in marker_blob:
            pi.flash_marker = token
            break

    string_ver, string_source = "", ""
    for key in ("ProductVersion", "FileVersion"):
        v = strings.get(key, "")
        if v and _looks_like_version(v):
            string_ver, string_source = v.replace(",", "."), f"StringFileInfo {key}"
            break
    fixed_ver, fixed_source = "", ""
    if pi.fixed_product_version not in ("", "0.0.0.0"):
        fixed_ver = pi.fixed_product_version
        fixed_source = "VS_FIXEDFILEINFO ProductVersion"
    elif pi.fixed_file_version not in ("", "0.0.0.0"):
        fixed_ver = pi.fixed_file_version
        fixed_source = "VS_FIXEDFILEINFO FileVersion"

    scan_ver, scan_source, build = _scan_flash_version(img)
    pi.build_string = build

    chosen = ("", "")
    if string_ver and pi.flash_marker:
        chosen = (string_ver, string_source)
    elif fixed_ver and _looks_like_player_version(fixed_ver):
        chosen = (fixed_ver, fixed_source)
    elif scan_ver:
        chosen = (scan_ver, scan_source)
    elif string_ver:
        chosen = (string_ver, string_source)
        pi.notes.append(
            "string table does not identify Flash Player — version reported "
            "from StringFileInfo may describe the game, not the runtime"
        )
    elif fixed_ver:
        chosen = (fixed_ver, fixed_source)
    else:
        chosen = (
            "",
            "unknown (no version resource or recognizable version string)",
        )
    pi.flash_version, pi.version_source = chosen

    # --- identity fingerprint ---------------------------------------------
    try:
        (
            pi.projector_sha256,
            pi.fingerprint_method,
            pi.projector_runtime_sha256,
            pi.runtime_fingerprint_method,
        ) = _fingerprint(img, off, sig)
    except Exception as e:  # noqa: BLE001 — identity is best-effort
        pi.notes.append(f"projector fingerprint failed: {e}")
    if not pi.is_projector:
        pi.notes.append(
            "no embedded SWF located — this PE is not identified as a Flash projector"
        )
    return pi


def format_projector_info(pi: ProjectorInfo, *, header: bool = True) -> str:
    """Human-readable report block for the CLI."""
    lines: List[str] = []
    if header:
        lines.append(f"path              : {pi.path or '(bytes)'}")
        lines.append(f"file sha256       : {pi.file_sha256}")
        lines.append(f"file bytes        : {pi.file_size}")
    lines.append(f"PE machine        : {pi.machine} (0x{pi.machine_raw:04x})")
    ts = pi.timestamp_utc or "n/a"
    ts_hex = (
        f" (0x{pi.coff_timestamp & 0xFFFFFFFF:08x})" if pi.coff_timestamp >= 0 else ""
    )
    lines.append(f"COFF timestamp    : {ts}{ts_hex}")
    lines.append(
        f"flash projector   : {'yes' if pi.is_projector else 'no'}"
        + (
            f" — embedded {pi.swf_signature} SWF at offset {pi.swf_offset}"
            if pi.is_projector
            else ""
        )
    )
    lines.append(f"projector sha256  : {pi.projector_sha256 or '(unavailable)'}")
    if pi.projector_runtime_sha256:
        lines.append(f"runtime sha256    : {pi.projector_runtime_sha256}")
    if pi.fingerprint_method:
        lines.append(f"fingerprint basis : {pi.fingerprint_method}")
    if (
        pi.runtime_fingerprint_method
        and pi.runtime_fingerprint_method != pi.fingerprint_method
    ):
        lines.append(f"runtime basis     : {pi.runtime_fingerprint_method}")
    lines.append(
        f"version resource  : {'present' if pi.has_version_resource else 'absent'}"
    )
    lines.append(f"Flash Player ver. : {pi.flash_version or '(unknown)'}")
    if pi.version_source:
        lines.append(f"version source    : {pi.version_source}")
    if pi.build_string:
        lines.append(f"player build str. : {pi.build_string}")
    for label, value in (
        ("FileVersion", pi.file_version),
        ("ProductVersion", pi.product_version),
        ("FixedFileVersion", pi.fixed_file_version),
        ("FixedProductVersion", pi.fixed_product_version),
        ("ProductName", pi.product_name),
        ("FileDescription", pi.file_description),
        ("CompanyName", pi.company_name),
        ("OriginalFilename", pi.original_filename),
        ("LegalCopyright", pi.legal_copyright),
    ):
        if value:
            lines.append(f"{label:17s}: {value}")
    for n in pi.notes:
        lines.append(f"note              : {n}")
    return "\n".join(lines)
