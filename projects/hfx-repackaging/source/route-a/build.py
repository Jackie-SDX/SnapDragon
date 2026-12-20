#!/usr/bin/env python3
"""Route A build pipeline: compile the feature, graft it into the game ABC,
rebuild the SWF and the APK (align + sign).

Usage:
    python3 build.py --apk /path/HeroFighterX_FullVer-armv8.apk [--out-dir build]

Environment:
    FLEX_HOME   Apache Flex SDK root (default /tmp/opencode/hfx/sdk/flex)
    HFX_CONF    mxmlc/compc config (default /tmp/opencode/hfx/sdk/minconf.xml)

Inputs are read from the APK (assets/HeroFighterX_FullVer.swf); outputs go
to --out-dir: hfxbackup.swf/.abc, patched SWF, patched APK, manifest.json.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import zipfile
from typing import Dict, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)

import abcpack
import airgate
import damagefix
import patch_apk
import swfpatch

GAME_CLASS = "HeroFighterX_fla::MainTimeline"
HOOK_METHOD = "onEnterFrame"
ALIAS_METHOD = "onEnterFrame_orig"
FEATURE_CLASS = "hfxbackup::HFXBackup"
FEATURE_TRAIT = "tick"
SWF_MEMBER = "assets/HeroFighterX_FullVer.swf"
LIBCORE_MEMBER = "lib/arm64-v8a/libCore.so"

FLEX_HOME = os.environ.get("FLEX_HOME", "/tmp/opencode/hfx/sdk/flex")
HFX_CONF = os.environ.get("HFX_CONF", "/tmp/opencode/hfx/sdk/minconf.xml")


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def step_compile(out_dir: str) -> Tuple[str, str]:
    """compc stubs -> stub.swc, mxmlc feature -> hfxbackup.swf (+ .abc)."""
    mxmlc = os.path.join(FLEX_HOME, "bin", "mxmlc")
    compc = os.path.join(FLEX_HOME, "bin", "compc")
    for tool in (mxmlc, compc):
        if not os.path.exists(tool):
            raise SystemExit(f"missing {tool} (set FLEX_HOME)")

    stub_swc = os.path.join(out_dir, "stub.swc")
    stub_classes = [
        "flash.filesystem.File",
        "flash.filesystem.FileStream",
        "flash.filesystem.FileMode",
        "HeroFighterX_fla.MainTimeline",
    ]
    subprocess.run(
        [
            compc, f"-load-config={HFX_CONF}",
            f"-source-path={os.path.join(_HERE, 'stubs')}",
            "-include-classes", *stub_classes,
            "-output", stub_swc,
        ],
        check=True, capture_output=True, text=True,
    )

    feature_swf = os.path.join(out_dir, "hfxbackup.swf")
    subprocess.run(
        [
            mxmlc, f"-load-config={HFX_CONF}",
            f"-source-path={os.path.join(_HERE, 'src')}",
            f"-external-library-path+={stub_swc}",
            os.path.join(_HERE, "src", "hfxbackup", "HFXBackup.as"),
            "-o", feature_swf,
            "-debug=false", "-optimize=true",
        ],
        check=True, capture_output=True, text=True,
    )

    abc_bytes, _flags, _name = swfpatch.extract_doabc(open(feature_swf, "rb").read())
    feature_abc = os.path.join(out_dir, "hfxbackup.abc")
    with open(feature_abc, "wb") as f:
        f.write(abc_bytes)
    return feature_swf, feature_abc


def step_extract_game_abc(apk_path: str, out_dir: str) -> Tuple[bytes, bytes]:
    """Read the game SWF from the APK, return (swf_bytes, abc_bytes)."""
    with zipfile.ZipFile(apk_path, "r") as z:
        swf = z.read(SWF_MEMBER)
    abc, _flags, _name = swfpatch.extract_doabc(swf)
    with open(os.path.join(out_dir, "game.abc"), "wb") as f:
        f.write(abc)
    with open(os.path.join(out_dir, "game.swf"), "wb") as f:
        f.write(swf)
    return swf, abc


def step_graft(
    game_abc: bytes, feature_abc: bytes, damage_overflow_fix: bool = False
) -> Tuple[abcpack.Abc, Dict]:
    """Optional damage-slot patch + graft + hook; returns (patched_abc, info)."""
    game = abcpack.parse_abc(game_abc)
    mine = abcpack.parse_abc(feature_abc)

    # Round-trip gates before any mutation.
    assert abcpack.serialize(game) == game_abc, "game raw round-trip failed"
    assert abcpack.serialize(game, reencode=True) == game_abc, (
        "game reencode round-trip failed"
    )
    assert abcpack.serialize(mine) == feature_abc, "feature raw round-trip failed"
    assert abcpack.serialize(mine, reencode=True) == feature_abc, (
        "feature reencode round-trip failed"
    )

    damage_info = None
    if damage_overflow_fix:
        damage_info = damagefix.apply_damage_overflow_fix(game, game_abc)

    out = abcpack.graft(game, mine)

    # Locate the compiled hook method (static trait on the feature class).
    feat_idx = out.find_instance(FEATURE_CLASS)
    if feat_idx is None:
        raise SystemExit(f"feature class missing after graft: {FEATURE_CLASS}")
    tick_idx = out.class_trait_method_index(feat_idx, FEATURE_TRAIT)
    if tick_idx is None:
        raise SystemExit(f"static trait missing: {FEATURE_TRAIT}")

    # AVM2 binds a method to a single class: pointing the game's
    # onEnterFrame straight at HFXBackup.tick would make the method
    # reachable from two classes, and the second `newclass` then fails with
    # VerifyError #1107. Give the game its own copy of the entry point and
    # hook that instead; HFXBackup keeps its own trait untouched.
    hook_idx = abcpack.clone_method(out, tick_idx)

    # Swap the game's onEnterFrame trait; keep the original under an alias.
    original, alias_pos = abcpack.apply_method_hook(
        out, GAME_CLASS, HOOK_METHOD, ALIAS_METHOD, hook_idx
    )

    # The hook method runs in the game class's scope context: align its
    # declared scope depths with the original method's context while
    # preserving the body's own push budget.
    orig_body = out.method_body_for(original)
    hook_body = out.method_body_for(hook_idx)
    if orig_body is None or hook_body is None:
        raise SystemExit("missing method bodies for scope alignment")
    ob, tb = orig_body.v, hook_body.v
    tb.init_scope = ob.init_scope
    tb.max_scope = ob.init_scope + (tb.max_scope - tb.init_scope)
    hook_body.raw = None

    info = {
        "hooked_class": GAME_CLASS,
        "hooked_trait": HOOK_METHOD,
        "alias_trait": ALIAS_METHOD,
        "original_method": original,
        "replacement_method": hook_idx,
        "feature_entry_method": tick_idx,
        "alias_trait_position": alias_pos,
        "declared_scope": [tb.init_scope, tb.max_scope],
        "original_scope": [ob.init_scope, ob.max_scope],
        "damage_overflow_fix": damage_info,
        "counts": {
            "methods": len(out.methods),
            "instances": len(out.instances),
            "scripts": len(out.scripts),
            "bodies": len(out.bodies),
            "strings": len(out.strings),
            "multinames": len(out.multinames),
        },
    }
    return out, info


def step_write_swf(game_swf: bytes, patched_abc: abcpack.Abc, out_path: str) -> None:
    abc_bytes = abcpack.serialize(patched_abc)
    # structural self-check: reparse what we just wrote
    re = abcpack.parse_abc(abc_bytes)
    assert abcpack.serialize(re) == abc_bytes, "patched ABC reparse failed"
    # persist the patched ABC for verify.py
    abc_path = os.path.splitext(out_path)[0] + ".abc"
    with open(abc_path, "wb") as f:
        f.write(abc_bytes)
    new_swf = swfpatch.replace_doabc(game_swf, abc_bytes)
    # verify the SWF still parses and carries our ABC
    check_abc, _f, _n = swfpatch.extract_doabc(new_swf)
    assert check_abc == abc_bytes, "DoABC replacement mismatch"
    with open(out_path, "wb") as f:
        f.write(new_swf)


def step_build_apk(
    src_apk: str, patched_swf: str, out_apk: str, keystore: str
) -> str:
    patch_apk.verify_tools()
    patch_apk.ensure_keystore(keystore)
    raw_apk = out_apk + ".raw.tmp"
    try:
        with open(patched_swf, "rb") as f:
            swf_bytes = f.read()
        # AIR validates the packaged SWF against META-INF/AIR/license.txt
        # and self-finishes on any content change; disable that gate in the
        # captive runtime (see airgate.py).
        with zipfile.ZipFile(src_apk, "r") as z:
            libcore = airgate.patch_libcore(z.read(LIBCORE_MEMBER))
        patch_apk.rebuild_zip(
            src_apk,
            {SWF_MEMBER: swf_bytes, LIBCORE_MEMBER: libcore},
            b"",
            raw_apk,
        )
        evidence = patch_apk.align_and_sign(raw_apk, out_apk, keystore)
    finally:
        if os.path.exists(raw_apk):
            os.remove(raw_apk)
    return evidence


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apk", required=True, help="original game APK")
    ap.add_argument("--out-dir", default=os.path.join(_HERE, "build"))
    ap.add_argument(
        "--damage-overflow-fix", action="store_true",
        help="apply the verified hpDeducted int->Number candidate before grafting",
    )
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    out = args.out_dir

    print("[1/6] compiling feature + stubs ...")
    feature_swf, feature_abc_path = step_compile(out)
    with open(feature_abc_path, "rb") as f:
        feature_abc = f.read()
    print(f"      {os.path.basename(feature_swf)} {sha256_file(feature_swf)[:16]}…")

    print("[2/6] extracting game SWF/ABC from APK ...")
    game_swf, game_abc = step_extract_game_abc(args.apk, out)
    print(f"      game ABC {len(game_abc)} bytes")

    print("[3/6] grafting + installing hook ...")
    patched, info = step_graft(
        game_abc, feature_abc, args.damage_overflow_fix)
    print(f"      {json.dumps(info['counts'])}")
    if info["damage_overflow_fix"] is not None:
        print("      damage fix: hpDeducted int -> Number; " +
              f"{info['damage_overflow_fix']['original_method_bodies_unchanged']} " +
              "original bodies unchanged; reverse byte identity PASS")
    print(
        f"      {GAME_CLASS}.{HOOK_METHOD} -> method {info['replacement_method']} "
        f"(original {info['original_method']} kept as {ALIAS_METHOD})"
    )

    print("[4/6] rebuilding SWF ...")
    patched_swf_path = os.path.join(out, "HeroFighterX_patched.swf")
    step_write_swf(game_swf, patched, patched_swf_path)
    print(f"      {os.path.basename(patched_swf_path)} {sha256_file(patched_swf_path)[:16]}…")

    print("[5/6] rebuilding APK (align + sign) ...")
    keystore = os.path.join(_HERE, "testkey.jks")
    out_apk = os.path.join(out, "HeroFighterX_RouteA-test.apk")
    evidence = step_build_apk(args.apk, patched_swf_path, out_apk, keystore)

    print("[6/6] manifest ...")
    manifest = {
        "source_apk": os.path.abspath(args.apk),
        "source_apk_sha256": sha256_file(args.apk),
        "game_swf_sha256": sha256_file(os.path.join(out, "game.swf")),
        "patched_swf": os.path.basename(patched_swf_path),
        "patched_swf_sha256": sha256_file(patched_swf_path),
        "patched_apk": os.path.basename(out_apk),
        "patched_apk_sha256": sha256_file(out_apk),
        "air_license_gate": {
            "member": LIBCORE_MEMBER,
            "patched": True,
            "note": "needsLicenseFile forced false + checkLicenseFile "
                    "result ignored (airgate.py); AIR otherwise "
                    "self-finishes on any SWF content change",
        },
        "hook": info,
        "apksigner_verify": evidence.strip().splitlines()[:12],
    }
    with open(os.path.join(out, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2)
    print(f"      patched APK: {out_apk}")
    print(f"      sha256: {manifest['patched_apk_sha256']}")
    for line in manifest["apksigner_verify"][:6]:
        print(f"      {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
