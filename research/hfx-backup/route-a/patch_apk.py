#!/usr/bin/env python3
"""APK rebuild: replace a member, preserve zip structure, align + sign.

* Every zip member is copied with its original metadata (compress type,
  timestamps, external attributes) so stored .so entries stay stored.
* Stale v1 signature files (META-INF/*.SF|RSA|DSA|EC|MANIFEST.MF) are
  dropped before re-signing.
* zipalign -p 4 (page-aligns uncompressed entries for v2+) and apksigner
  (v1+v2+v3) come from the distro packages (native arm64 builds).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import zipfile
from typing import Optional

_SIG_SUFFIXES = (".SF", ".RSA", ".DSA", ".EC")


def _is_stale_signature(name: str) -> bool:
    upper = name.upper()
    if not upper.startswith("META-INF/"):
        return False
    if upper == "META-INF/MANIFEST.MF":
        return True
    base = upper.rsplit("/", 1)[-1]
    return any(base.endswith(s) for s in _SIG_SUFFIXES)


def rebuild_zip(
    src_apk: str,
    member: "str | dict[str, bytes]",
    new_content: bytes,
    out_apk: str,
) -> None:
    """Copy src_apk to out_apk with ``member``'s content replaced.

    ``member`` may be a mapping to replace several entries at once
    (``new_content`` is then ignored).
    """
    replacements: dict[str, bytes] = (
        dict(member) if isinstance(member, dict) else {member: new_content}
    )
    replaced: "set[str]" = set()
    with zipfile.ZipFile(src_apk, "r") as zin, zipfile.ZipFile(
        out_apk, "w", zipfile.ZIP_DEFLATED
    ) as zout:
        for info in zin.infolist():
            if _is_stale_signature(info.filename):
                continue
            if info.filename in replacements:
                data = replacements[info.filename]
                replaced.add(info.filename)
            else:
                data = zin.read(info.filename)
            # preserve per-member metadata
            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr
            zi.internal_attr = info.internal_attr
            zi.create_system = info.create_system
            zi.comment = info.comment
            zout.writestr(zi, data)
    missing = set(replacements) - replaced
    if missing:
        raise SystemExit(f"APK member not found: {', '.join(sorted(missing))}")


def _run(cmd, **kw) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw)
    except subprocess.CalledProcessError as e:
        tail = (e.stderr or e.stdout or "").strip().splitlines()[-6:]
        raise SystemExit(
            f"command failed ({e.returncode}): {' '.join(cmd[:3])} …\n"
            + "\n".join(tail)
        )


def ensure_keystore(path: str) -> None:
    """Create the committed test keystore if missing (test key only)."""
    if os.path.exists(path):
        return
    _run(
        [
            "keytool", "-genkeypair",
            "-keystore", path,
            "-storepass", "android",
            "-keypass", "android",
            "-alias", "hfxroutetest",
            "-keyalg", "RSA", "-keysize", "2048",
            "-validity", "10000",
            "-dname", "CN=HFX Route A Test Build, OU=Research, O=SnapDragon",
        ]
    )


def align_and_sign(
    in_apk: str,
    out_apk: str,
    keystore: str,
    storepass: str = "android",
    keypass: str = "android",
    alias: str = "hfxroutetest",
) -> str:
    """zipalign -p 4, apksigner sign (v1+v2+v3), apksigner verify.

    Returns the verifier's stdout (evidence for the test log).
    """
    aligned = out_apk + ".aligned.tmp"
    try:
        _run(["zipalign", "-f", "-p", "4", in_apk, aligned])
        _run(["zipalign", "-c", "-p", "4", aligned])
        _run(
            [
                "apksigner", "sign",
                "--ks", keystore,
                "--ks-pass", f"pass:{storepass}",
                "--key-pass", f"pass:{keypass}",
                "--ks-key-alias", alias,
                "--out", out_apk,
                aligned,
            ]
        )
        res = _run(["apksigner", "verify", "--verbose", "--print-certs", out_apk])
        return res.stdout
    finally:
        for p in (aligned,):
            if os.path.exists(p):
                os.remove(p)


def verify_tools() -> None:
    for tool in ("zipalign", "apksigner", "keytool"):
        if shutil.which(tool) is None:
            raise SystemExit(f"missing required tool: {tool}")
