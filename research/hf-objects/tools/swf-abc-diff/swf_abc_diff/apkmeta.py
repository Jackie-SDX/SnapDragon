"""APK metadata extraction: binary AndroidManifest.xml, signing cert, libs.

Implemented from the Android binary XML (AXML) format so the tool stays
dependency-free (no aapt/androguard).  Only the fields needed for mod
inventory and provenance are extracted:

* package name, versionCode, versionName
* declared permissions (``uses-permission``)
* signing certificate subject/issuer and SHA-256 fingerprint (first signer)
* native ABI directories (architecture)
* embedded ``*.swf`` entries (delegates to :mod:`swf_abc_diff.container`)
"""

from __future__ import annotations

import hashlib
import re
import struct
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .swf import SwfError

# AXML chunk types
_RES_STRING_POOL = 0x0001
_RES_XML_START_ELEMENT = 0x0102

# TypedValue types we care about
_TYPE_STRING = 0x03
_TYPE_INT_DEC = 0x10
_TYPE_INT_HEX = 0x11


@dataclass
class ApkMeta:
    path: str
    size: int
    sha256: str
    package: str = ""
    version_name: str = ""
    version_code: str = ""
    min_sdk: str = ""
    target_sdk: str = ""
    permissions: List[str] = field(default_factory=list)
    activities: List[str] = field(default_factory=list)
    signer_subject: str = ""
    signer_issuer: str = ""
    signer_sha256: str = ""
    signature_files: List[str] = field(default_factory=list)
    abis: List[str] = field(default_factory=list)
    native_libs: List[str] = field(default_factory=list)
    swf_entries: List[Tuple[str, int]] = field(default_factory=list)
    manifest_present: bool = True
    warnings: List[str] = field(default_factory=list)


# --------------------------------------------------------------------------
# Binary XML (AXML) parsing
# --------------------------------------------------------------------------


def _u16(b: bytes, o: int) -> int:
    return struct.unpack_from("<H", b, o)[0]


def _u32(b: bytes, o: int) -> int:
    return struct.unpack_from("<I", b, o)[0]


def _string_pool(b: bytes, off: int) -> List[str]:
    """Parse a ResStringPool chunk at ``off`` into a list of strings."""
    if _u16(b, off) != _RES_STRING_POOL:
        raise SwfError("AXML: expected string pool chunk")
    header_size = _u16(b, off + 2)
    string_count = _u32(b, off + 8)
    flags = _u32(b, off + 16)
    strings_start = _u32(b, off + 20)
    utf8 = bool(flags & (1 << 8))
    base = off + strings_start
    offsets = [
        _u32(b, off + header_size + i * 4) for i in range(string_count)
    ]
    out: List[str] = []
    for so in offsets:
        p = base + so
        try:
            if utf8:
                # UTF-16 length (u8/u16), then UTF-8 byte length (u8/u16)
                n = b[p]
                p += 1
                if n & 0x80:
                    n = ((n & 0x7F) << 8) | b[p]
                    p += 1
                ln = b[p]
                p += 1
                if ln & 0x80:
                    ln = ((ln & 0x7F) << 8) | b[p]
                    p += 1
                out.append(b[p : p + ln].decode("utf-8", errors="replace"))
            else:
                n = _u16(b, p)
                p += 2
                if n & 0x8000:
                    n = ((n & 0x7FFF) << 16) | _u16(b, p)
                    p += 2
                raw = b[p : p + n * 2]
                out.append(raw.decode("utf-16-le", errors="replace"))
        except (IndexError, struct.error, UnicodeDecodeError):
            out.append("")
    return out


def parse_axml(data: bytes) -> Dict[str, object]:
    """Parse a binary AndroidManifest.xml into a small dict.

    Returns keys: ``package``, ``version_name``, ``version_code``,
    ``min_sdk``, ``target_sdk``, ``permissions``, ``activities``.
    """
    if len(data) < 8 or _u16(data, 0) != 0x0003:
        raise SwfError("not a binary XML document (missing RES_XML header)")
    strings: List[str] = []
    result: Dict[str, object] = {
        "package": "",
        "version_name": "",
        "version_code": "",
        "min_sdk": "",
        "target_sdk": "",
        "permissions": [],
        "activities": [],
    }
    perms: List[str] = []
    acts: List[str] = []
    pos = _u16(data, 2)  # header size of the RES_XML chunk
    end = min(len(data), _u32(data, 4))
    while pos + 8 <= end:
        ctype = _u16(data, pos)
        csize = _u32(data, pos + 4)
        if csize < 8 or pos + csize > len(data):
            break
        if ctype == _RES_STRING_POOL:
            strings = _string_pool(data, pos)
        elif ctype == _RES_XML_START_ELEMENT and strings:
            try:
                body = pos + 16  # lineNumber(4) + comment(4) + ns(4) + name(4)
                # header is 16 bytes for start-element after the 8-byte chunk hdr
                name_idx = _u32(data, pos + 20)
                attr_count = _u16(data, pos + 28)
                attr_start = _u16(data, pos + 24)
                elem = (
                    strings[name_idx] if name_idx < len(strings) else ""
                )
                attrs: Dict[str, object] = {}
                a0 = pos + 16 + attr_start - 20  # attrStart is from chunk body
                # Attribute spec: ResXMLTree_attrExt starts at pos+16;
                # attrStart is relative to the start of attrExt.
                a0 = pos + 16 + attr_start
                for k in range(attr_count):
                    ao = a0 + k * 20
                    if ao + 20 > pos + csize:
                        break
                    a_ns = _u32(data, ao)
                    a_name = _u32(data, ao + 4)
                    a_raw = _u32(data, ao + 8)
                    v_type = data[ao + 15]
                    v_data = _u32(data, ao + 16)
                    key = strings[a_name] if a_name < len(strings) else ""
                    if v_type == _TYPE_STRING:
                        val: object = (
                            strings[v_data] if v_data < len(strings) else ""
                        )
                    elif v_type in (_TYPE_INT_DEC, _TYPE_INT_HEX):
                        val = str(v_data)
                    elif a_raw != 0xFFFFFFFF and a_raw < len(strings):
                        val = strings[a_raw]
                    else:
                        val = str(v_data)
                    attrs[key] = val
                if elem == "manifest":
                    result["package"] = str(attrs.get("package", ""))
                    result["version_name"] = str(attrs.get("versionName", ""))
                    vc = attrs.get("versionCode", "")
                    result["version_code"] = str(vc)
                elif elem == "uses-permission":
                    n = str(attrs.get("name", ""))
                    if n:
                        perms.append(n)
                elif elem == "activity":
                    n = str(attrs.get("name", ""))
                    if n:
                        acts.append(n)
                elif elem == "uses-sdk":
                    result["min_sdk"] = str(attrs.get("minSdkVersion", ""))
                    result["target_sdk"] = str(attrs.get("targetSdkVersion", ""))
            except (struct.error, IndexError):
                pass
        pos += csize
    result["permissions"] = sorted(set(perms))
    result["activities"] = sorted(set(acts))
    return result


# --------------------------------------------------------------------------
# Signing certificate
# --------------------------------------------------------------------------


def _signer_info(zf: zipfile.ZipFile) -> Tuple[str, str, str, List[str]]:
    """Return (subject, issuer, sha256_fingerprint, signature_file_names)."""
    sig_files = [
        n
        for n in zf.namelist()
        if n.upper().startswith("META-INF/")
        and n.upper().endswith((".RSA", ".DSA", ".EC"))
    ]
    if not sig_files:
        # v2/v3-only APKs have no META-INF signature block entries.
        return "", "", "", []
    import subprocess

    name = sorted(sig_files)[0]
    der = zf.read(name)
    try:
        proc = subprocess.run(
            ["openssl", "pkcs7", "-inform", "DER", "-print_certs", "-noout"],
            input=der,
            capture_output=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return "", "", "", sig_files
    text = proc.stdout.decode("utf-8", errors="replace")
    subject = issuer = ""
    m = re.search(r"subject=([^\n]+)", text)
    if m:
        subject = m.group(1).strip()
    m = re.search(r"issuer=([^\n]+)", text)
    if m:
        issuer = m.group(1).strip()
    # Fingerprint of the first DER certificate inside the PKCS#7 blob.
    try:
        proc2 = subprocess.run(
            ["openssl", "pkcs7", "-inform", "DER", "-print_certs"],
            input=der,
            capture_output=True,
            timeout=30,
        )
        certs = re.findall(
            b"-----BEGIN CERTIFICATE-----(.*?)-----END CERTIFICATE-----",
            proc2.stdout,
            re.S,
        )
        if certs:
            import base64

            der_cert = base64.b64decode(certs[0])
            fp = hashlib.sha256(der_cert).hexdigest()
        else:
            fp = ""
    except Exception:  # noqa: BLE001
        fp = ""
    return subject, issuer, fp, sig_files


# --------------------------------------------------------------------------
# Public entry point
# --------------------------------------------------------------------------


def apk_metadata(path: str | Path) -> ApkMeta:
    """Collect inventory metadata for one APK."""
    path = Path(path)
    raw = path.read_bytes()
    meta = ApkMeta(
        path=str(path),
        size=len(raw),
        sha256=hashlib.sha256(raw).hexdigest(),
    )
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as e:
        raise SwfError(f"not a readable ZIP/APK: {path}: {e}") from e
    with zf:
        names = zf.namelist()
        if "AndroidManifest.xml" in names:
            try:
                parsed = parse_axml(zf.read("AndroidManifest.xml"))
                meta.package = str(parsed["package"])
                meta.version_name = str(parsed["version_name"])
                meta.version_code = str(parsed["version_code"])
                meta.min_sdk = str(parsed["min_sdk"])
                meta.target_sdk = str(parsed["target_sdk"])
                meta.permissions = list(parsed["permissions"])  # type: ignore[arg-type]
                meta.activities = list(parsed["activities"])  # type: ignore[arg-type]
            except (SwfError, struct.error, KeyError) as e:
                meta.manifest_present = True
                meta.warnings.append(f"manifest parse failed: {e}")
        else:
            meta.manifest_present = False
            meta.warnings.append("no AndroidManifest.xml")

        meta.abis = sorted(
            {
                n.split("/")[1]
                for n in names
                if n.startswith("lib/") and n.count("/") >= 2
            }
        )
        meta.native_libs = sorted(
            n for n in names if n.startswith("lib/") and n.endswith(".so")
        )
        meta.swf_entries = sorted(
            (
                (i.filename, i.file_size)
                for i in zf.infolist()
                if i.filename.lower().endswith(".swf")
            ),
            key=lambda t: (-t[1], t[0]),
        )
        (
            meta.signer_subject,
            meta.signer_issuer,
            meta.signer_sha256,
            meta.signature_files,
        ) = _signer_info(zf)
    return meta


def format_apk_meta(meta: ApkMeta) -> str:
    """Render :class:`ApkMeta` as the ``apk-info`` CLI output."""
    lines = [
        f"path          : {meta.path}",
        f"size          : {meta.size}",
        f"sha256        : {meta.sha256}",
        f"package       : {meta.package or '?'}",
        f"versionName   : {meta.version_name or '?'}",
        f"versionCode   : {meta.version_code or '?'}",
        f"sdk           : min={meta.min_sdk or '?'} target={meta.target_sdk or '?'}",
        f"abis          : {', '.join(meta.abis) or '?'}",
        f"native libs   : {len(meta.native_libs)}",
        f"permissions   : {len(meta.permissions)}",
    ]
    for p in meta.permissions:
        lines.append(f"  - {p}")
    lines.append(
        f"signer        : {meta.signer_subject or '?'}"
        + (f" (issuer {meta.signer_issuer})" if meta.signer_issuer else "")
    )
    lines.append(f"signer sha256 : {meta.signer_sha256 or '?'}")
    lines.append(f"sig files     : {', '.join(meta.signature_files) or '(v2/v3 only)'}")
    lines.append(f"swf entries   : {len(meta.swf_entries)}")
    for name, size in meta.swf_entries[:10]:
        lines.append(f"  {size:>10}  {name}")
    if len(meta.swf_entries) > 10:
        lines.append(f"  … {len(meta.swf_entries) - 10} more")
    for w in meta.warnings:
        lines.append(f"warning       : {w}")
    return "\n".join(lines)
