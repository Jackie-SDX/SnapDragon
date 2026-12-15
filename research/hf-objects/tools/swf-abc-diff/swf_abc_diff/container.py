"""Container support: APK/ZIP archives and MochiCrypt-protected SWFs.

Two independent features:

* **ZIP/APK** — Android HFX mods ship their game SWF inside an APK (a ZIP),
  typically at ``assets/<name>.swf``.  AIR extension stubs
  (``library.swf`` under ``META-INF``/``extensions``/``ANE``) are *not* game
  code and are filtered out when picking the game SWF.
* **MochiCrypt** — the original Hero Fighter browser builds (and the HF
  Portable projector wrapping them) hide the real game SWF in a
  ``DefineBinaryData`` tag bound to the class ``mochicrypt.Payload``.  The
  payload is RC4-encrypted with its own last 32 bytes as the key (only the
  first 131072 ciphertext bytes are transformed — see
  ``MOCHICRYPT_RC4_LIMIT``) and zlib-compressed afterwards.

Both features are used by :func:`swf_abc_diff.swf.load_swf`; this module is
kept import-free of ``swf.py`` internals except for tag constants so it can
also be used standalone.
"""

from __future__ import annotations

import hashlib
import struct
import zlib
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .swf import TAG_DEFINE_BINARY_DATA, TAG_SYMBOL_CLASS, SwfError, SwfFile

ZIP_MAGIC = b"PK\x03\x04"

# Substrings that mark an SWF as an AIR/extension stub rather than game code.
_NON_GAME_PARTS = (
    "meta-inf/",
    "/ane/",
    "\\ane\\",
    "extensions/",
    "library.swf",
    "catalog",
    "resources.arsc",
)

# Below this size a .swf is never treated as the game payload.
MIN_GAME_SWF_BYTES = 256 * 1024

# MochiCrypt RC4 transform limit (mirrors the upstream AS3 implementation:
# ``if (n > 131072) n = 131072;`` before the XOR loop).  Bytes past this
# offset stay in plain zlib form.
MOCHICRYPT_RC4_LIMIT = 131072
MOCHICRYPT_KEY_LEN = 32
MOCHICRYPT_CLASS = "mochicrypt.Payload"


@dataclass(frozen=True)
class ZipSwfEntry:
    """One ``*.swf`` member inside a ZIP/APK container."""

    name: str
    size: int
    compress_size: int

    @property
    def is_game_candidate(self) -> bool:
        low = self.name.lower().replace("\\", "/")
        if any(p in low for p in _NON_GAME_PARTS):
            return False
        return self.size >= MIN_GAME_SWF_BYTES


def is_zip(data: bytes) -> bool:
    """True when ``data`` starts with the ZIP local-file-header magic."""
    return data[:4] == ZIP_MAGIC


def list_zip_swfs(path: str | Path) -> List[ZipSwfEntry]:
    """List every ``*.swf`` member of a ZIP/APK, largest first."""
    path = Path(path)
    try:
        with zipfile.ZipFile(path) as zf:
            out: List[ZipSwfEntry] = []
            for info in zf.infolist():
                if info.is_dir():
                    continue
                if not info.filename.lower().endswith(".swf"):
                    continue
                out.append(
                    ZipSwfEntry(
                        name=info.filename,
                        size=info.file_size,
                        compress_size=info.compress_size,
                    )
                )
    except (zipfile.BadZipFile, OSError) as e:
        raise SwfError(f"cannot read ZIP/APK container {path}: {e}") from e
    out.sort(key=lambda e: (-e.size, e.name))
    return out


def select_game_swf(entries: List[ZipSwfEntry]) -> str:
    """Pick the entry that most plausibly holds the game logic.

    Heuristic (documented, deterministic):
      1. ignore AIR/extension stubs and tiny SWFs;
      2. prefer the largest remaining SWF — HFX stores the whole game in a
         single ``assets/*.swf`` (``HeroFighterX_FullVer.swf``,
         ``1.swf``, ``久炼.swf``, ``secure_HF.swf``, …).
    """
    candidates = [e for e in entries if e.is_game_candidate]
    if not candidates:
        raise SwfError(
            "ZIP/APK contains no plausible game SWF "
            f"(entries seen: {', '.join(e.name for e in entries[:8]) or 'none'})"
        )
    return candidates[0].name


def select_zip_nested_swf(path: str | Path) -> Optional[str]:
    """Fallback for archives that ship projector EXEs instead of raw ``*.swf``.

    Some PC mod packages are ZIPs whose only payload is a Flash projector
    executable (e.g. ``HF-EX V0.2.5.zip`` → ``HF-EX V 0.2.5.exe``).  When no
    ``*.swf`` member exists, scan non-tiny PE members for an embedded
    FWS/CWS/ZWS payload and return the member whose SWF is largest.

    Returns the member name, or ``None`` when nothing recoverable is found.
    """
    from .swf import _find_swf_in_bytes  # deferred: swf.py loads this module

    try:
        with zipfile.ZipFile(path) as zf:
            best_name: Optional[str] = None
            best_size = -1
            for info in zf.infolist():
                if info.is_dir() or info.file_size < MIN_GAME_SWF_BYTES:
                    continue
                low = info.filename.lower()
                if low.endswith(".swf") or low.endswith(".png") or low.endswith(
                    (".jpg", ".jpeg", ".gif", ".mp3", ".mp4", ".txt", ".md")
                ):
                    continue
                try:
                    with zf.open(info) as fh:
                        head = fh.read(2)
                    if head != b"MZ":
                        continue
                    data = zf.read(info)
                except (OSError, RuntimeError, zipfile.BadZipFile):
                    continue
                try:
                    _find_swf_in_bytes(data)
                except SwfError:
                    continue
                if info.file_size > best_size:
                    best_size = info.file_size
                    best_name = info.filename
            return best_name
    except (zipfile.BadZipFile, OSError) as e:
        raise SwfError(f"cannot read ZIP/APK container {path}: {e}") from e


def read_zip_entry(path: str | Path, name: str) -> bytes:
    """Read one member of a ZIP/APK container."""
    path = Path(path)
    try:
        with zipfile.ZipFile(path) as zf:
            return zf.read(name)
    except (KeyError, zipfile.BadZipFile, OSError, RuntimeError) as e:
        raise SwfError(f"cannot read {name!r} from {path}: {e}") from e


# --------------------------------------------------------------------------
# MochiCrypt
# --------------------------------------------------------------------------


def _rc4_crypt(data: bytearray, key: bytes, length: int) -> None:
    """RC4 in-place over ``data[:length]`` using ``key`` (standard KSA/PRGA)."""
    s = list(range(256))
    j = 0
    for i in range(256):
        j = (j + s[i] + key[i % len(key)]) & 255
        s[i], s[j] = s[j], s[i]
    i = j = 0
    for k in range(length):
        i = (i + 1) & 255
        j = (j + s[i]) & 255
        s[i], s[j] = s[j], s[i]
        data[k] ^= s[(s[i] + s[j]) & 255]


def mochicrypt_decrypt(payload: bytes) -> bytes:
    """Decrypt a MochiCrypt ``DefineBinaryData`` payload into a raw SWF.

    Raises :class:`SwfError` when the payload does not decrypt to a valid
    zlib stream starting with an SWF signature.
    """
    if len(payload) <= MOCHICRYPT_KEY_LEN + 1:
        raise SwfError("mochicrypt payload too small")
    n0 = len(payload) - MOCHICRYPT_KEY_LEN
    key = payload[n0:]
    data = bytearray(payload)
    n = min(n0, MOCHICRYPT_RC4_LIMIT)
    _rc4_crypt(data, key, n)
    try:
        inner = zlib.decompress(bytes(data[:n0]))
    except zlib.error as e:
        raise SwfError(f"mochicrypt zlib decompress failed: {e}") from e
    if inner[:3] not in (b"FWS", b"CWS", b"ZWS"):
        raise SwfError(
            f"mochicrypt payload decrypted to non-SWF data (head={inner[:4]!r})"
        )
    return inner


def mochicrypt_payload_swf(swf: SwfFile) -> Tuple[str, Optional[bytes]]:
    """Inspect ``swf`` for a MochiCrypt payload.

    Returns ``(status, inner_swf_bytes)`` where ``status`` is:

    * ``"absent"``    — not MochiCrypt-protected (the common case);
    * ``"decrypted"`` — payload found and decrypted to a valid SWF;
    * ``"failed"``    — a ``mochicrypt.Payload`` symbol exists but could not
      be decrypted (treated as a hard finding, never silently ignored).
    """
    # Cheap gate: MochiCrypt loaders expose the class names via SymbolClass.
    mapping: Dict[int, str] = swf.symbol_class_map()
    target_ids = [
        cid
        for cid, name in mapping.items()
        if name.replace("\\", "/").lower() == MOCHICRYPT_CLASS.lower()
    ]
    if not target_ids:
        # Fall back to a looser match (some builds prefix the package).
        target_ids = [
            cid
            for cid, name in mapping.items()
            if "mochicrypt" in name.lower() and name.lower().endswith("payload")
        ]
    if not target_ids:
        return "absent", None
    saw_symbol = True
    for tag in swf.tags:
        if tag.code != TAG_DEFINE_BINARY_DATA or len(tag.data) < 6:
            continue
        (cid,) = struct.unpack_from("<H", tag.data, 0)
        if cid not in target_ids:
            continue
        # DefineBinaryData: UI16 characterId + 4 reserved bytes + payload
        payload = tag.data[6:]
        try:
            return "decrypted", mochicrypt_decrypt(payload)
        except SwfError:
            continue
    return ("failed" if saw_symbol else "absent"), None


def zip_container_note(path: Path, entry: str, payload: bytes) -> str:
    """Human-readable provenance note for a ZIP/APK-sourced SWF."""
    return (
        f"info: container=zip entry={entry!r} entry_bytes={len(payload)} "
        f"entry_sha256={hashlib.sha256(payload).hexdigest()}"
    )
