#!/usr/bin/env python3
"""Bypass Adobe AIR's application-content license gate in libCore.so.

Why this exists
---------------
AIR 51.2.2.6 (captive runtime) validates the packaged SWF against
``META-INF/AIR/license.txt`` during launch:

* AS3 ``AppRunner.validateLaunch`` reads the license blob, calls native
  ``checkLicenseFile(licBytes, descriptor, contentBytes)`` and dispatches
  ``ErrorEvent(ERROR_LICENSE_FILE, "Invalid package")`` when it fails —
  the app then finishes itself silently (``wm_finish_activity …
  app-request``) before any extension loads.
* Even with that AS3 result ignored, the native side leaves a null
  object behind and the process later dies with SIGSEGV (null vtable
  call) right after the splash screen.

Any byte change inside the SWF trips this, so a repacked/patched SWF
can never boot with the gate active.  We therefore make the AS3 method
``AppRunner.needsLicenseFile(uri)`` return false, which skips the whole
license block (license file read, native check and its side effects).

Patch 1 — ``needsLicenseFile`` (method body, ABC in libCore.so)
    Original prologue:  ``iffalse ->+12`` then ``pushfalse; returnvalue``
    (the ADL path already returns false; the device path parses a
    version from the URI).  Change the branch displacement so *both*
    paths land on ``pushfalse; returnvalue``:  s24 ``2`` -> ``0``.
    Stack-neutral (the condition is consumed either way) and
    verification-neutral (both predecessors of the target agree).

Patch 2 — ``validateLaunch`` result gate (belt and braces)
    ``not; iffalse ->success`` after ``checkLicenseFile`` becomes
    ``pop; jump ->success`` (same 5 bytes, same stack height), so a
    failing check can never dispatch the error even if the block is
    reached by another path.

Both patches are located by exact byte-pattern search with a
uniqueness assertion — never by hardcoded offset — and every original
byte is asserted before modification, so a runtime update that changes
the code fails loudly instead of corrupting the library.
"""

from __future__ import annotations

import zipfile

# --- Patch 1: needsLicenseFile prologue (body 413 of the embedded ABC) ---
# getlocal0; pushscope; getlocal0; getproperty isADL; iffalse +2;
# pushfalse; returnvalue  ->  iffalse +0 (both paths return false)
_NLF_PROLOGUE = bytes.fromhex("d030d066c007120200002748")
_NLF_EXPECTED = bytes.fromhex("12020000")   # iffalse, s24 = 2
_NLF_PATCHED = bytes.fromhex("12000000")    # iffalse, s24 = 0

# --- Patch 2: validateLaunch checkLicenseFile result gate (body 412) ---
# 10-byte context ending in the gate: ...; not(0x96); iffalse(0x12)+s24(36)
# `not; iffalse +36` -> `pop; jump +36` (same length, same stack effect)
_G2_CONTEXT = bytes.fromhex("1a46d007039612240000")
_G2_GATE_OFF = 5                     # offset of `96 12 24 00 00` in context
_G2_EXPECTED = bytes.fromhex("9612240000")
_G2_PATCHED = bytes.fromhex("2910240000")     # pop; jump +36


def _find_unique(haystack: bytes, needle: bytes, what: str) -> int:
    first = haystack.find(needle)
    if first < 0:
        raise SystemExit(f"airgate: pattern not found: {what}")
    if haystack.find(needle, first + 1) >= 0:
        raise SystemExit(f"airgate: pattern not unique: {what}")
    return first


def patch_libcore(so: bytes) -> bytes:
    """Return libCore.so bytes with the AIR license gate disabled."""
    out = bytearray(so)

    # Patch 1: the iffalse+s24 sits at offset 6 of the prologue.
    i = _find_unique(bytes(out), _NLF_PROLOGUE, "needsLicenseFile prologue")
    disp = i + _NLF_PROLOGUE.index(_NLF_EXPECTED)
    if bytes(out[disp:disp + 4]) != _NLF_EXPECTED:
        raise SystemExit(
            "airgate: needsLicenseFile displacement mismatch: "
            + bytes(out[disp:disp + 4]).hex()
        )
    out[disp:disp + 4] = _NLF_PATCHED

    # Patch 2: not; iffalse -> pop; jump (identical encoding length).
    j = _find_unique(bytes(out), _G2_CONTEXT, "checkLicenseFile result gate")
    g = j + _G2_GATE_OFF
    if bytes(out[g:g + 5]) != _G2_EXPECTED:
        raise SystemExit(
            "airgate: result gate mismatch: " + bytes(out[g:g + 5]).hex()
        )
    out[g:g + 5] = _G2_PATCHED

    if len(out) != len(so):
        raise SystemExit("airgate: length changed")
    return bytes(out)


def patch_apk_libcore(apk_path: str) -> bytes:
    """Read, patch and verify libCore.so from an APK (helper for tests)."""
    with zipfile.ZipFile(apk_path) as z:
        return patch_libcore(z.read("lib/arm64-v8a/libCore.so"))


if __name__ == "__main__":
    import argparse
    import hashlib
    import sys

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("apk")
    ap.add_argument("-o", "--output", help="write patched .so here")
    args = ap.parse_args()
    patched = patch_apk_libcore(args.apk)
    if args.output:
        with open(args.output, "wb") as f:
            f.write(patched)
    print(f"patched libCore.so: {len(patched)} bytes "
          f"sha256={hashlib.sha256(patched).hexdigest()[:16]}…")
    sys.exit(0)
