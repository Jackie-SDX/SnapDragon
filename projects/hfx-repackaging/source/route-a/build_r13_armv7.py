#!/usr/bin/env python3
"""Build the r13 feature overlay as a 32-bit (armeabi-v7a) APK.

Uses HF Empire's official 32-bit stock APK as the base. Its inner SWF and
classes.dex are byte-identical to the armv8 stock, so the r13 ActionScript
overlay, primary-DEX patches and manifest patch produce the same payloads
as the ARM64 build. The 32-bit libCore.so receives the same airgate license
patch, and the same restart bridge classes2.dex is added.

Input SHA-256 is pinned to the published armv7 stock:
45d1b125a132f3a8ca79166eba0f728f5e9feb4ed560b28c23e166a7fdf8edd2
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

import abcpack
import airgate
import build
import build_r13
import patch_apk

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'build'
WORK = OUT / 'armv7'

STOCK = '45d1b125a132f3a8ca79166eba0f728f5e9feb4ed560b28c23e166a7fdf8edd2'
SWF_STOCK = 'e02c8ae77ccbcf846dcc51c716e63ff706eff1d0d425cda297816f98f6c7ab97'
SWF_R13 = '1eddb71524bc3e629604f404c25879ad100f1d5374a2f11e7e22413b1f47a17f'
DEX_STOCK = 'c0b9684350db5b4633d09313b6c5bfeead61b7c318ba8737b11da2cc9be43437'
DEX_R13 = '2c1e013cb5927d9e723d2698cb58c916bdd32f0eb4eef893dffd2e96e3282b41'
BRIDGE_R13 = '0b24897b4d1cdebe2b6d9a3061f96770262837aa26ba94fc4860c04850e80d64'
LIBCORE_R13 = '2510a862bbb2be77eb89075c7c7e7f5406ac5d71f5c7acddcd1f38dae7c65d62'
LIBCORE_MEMBER = 'lib/armeabi-v7a/libCore.so'
MANIFEST_R13_ARM7 = 'dd63c45fa86ff592f3c354f1320bfe2bcef98106988f998040035e6547091516'


def check(data, expected, what):
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise ValueError(f'{what}: expected {expected}, got {actual}')


def overlay(src):
    """Extract stock ABC, compile/graft the r13 feature, write verified SWF."""
    WORK.mkdir(parents=True, exist_ok=True)
    swf, abc = build.step_extract_game_abc(str(src), str(WORK))
    check(swf, SWF_STOCK, 'stock SWF')
    check(abc, build_r13.BASE, 'stock game ABC')
    (WORK / 'game.abc').write_bytes(abc)
    (WORK / 'game.swf').write_bytes(swf)
    try:
        _, feature = build.step_compile(str(WORK))
    except subprocess.CalledProcessError as exc:
        print(exc.stdout, exc.stderr)
        raise
    patched, info = build.step_graft(abc, Path(feature).read_bytes(),
                                     damage_overflow_fix=True)
    (WORK / 'manifest.json').write_text(json.dumps({'hook': info}, indent=2) + '\n')
    print(info['counts'])
    path = WORK / 'HeroFighterX_patched.swf'
    build.step_write_swf(swf, patched, str(path))
    subprocess.run([sys.executable, 'verify.py', '--game-abc', WORK / 'game.abc',
                    '--patched-abc', path.with_suffix('.abc'),
                    '--damage-overflow-fix'], check=True)
    data = path.read_bytes()
    check(data, SWF_R13, 'r13 SWF')
    return data


def main():
    from android.restart_manifest import patch
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk', type=Path)
    parser.add_argument('--keystore', type=Path, required=True,
                        help='Test signing key (a fresh key requires uninstall-first)')
    parser.add_argument('--apktool', default=os.getenv('APKTOOL'),
                        required=not os.getenv('APKTOOL'))
    args = parser.parse_args()
    if not args.keystore.is_file():
        parser.error('provide a signing keystore')
    src = args.apk.resolve()
    key = args.keystore.resolve()
    tool = Path(args.apktool).resolve()
    os.chdir(ROOT)
    patch_apk.verify_tools()
    check(src.read_bytes(), STOCK, 'armv7 stock APK')
    with zipfile.ZipFile(src) as z:
        check(z.read(build.SWF_MEMBER), SWF_STOCK, 'stock SWF member')
        check(z.read('classes.dex'), DEX_STOCK, 'stock classes.dex')
        stock_manifest = z.read('AndroidManifest.xml')
        stock_libcore = z.read(LIBCORE_MEMBER)

    swf = overlay(src)
    subprocess.run(['bash', 'android/build_bridge.sh'], check=True)
    bridge = (OUT / 'bridge/classes.dex').read_bytes()
    check(bridge, BRIDGE_R13, 'r13 bridge DEX')
    libcore = airgate.patch_libcore(stock_libcore)
    check(libcore, LIBCORE_R13, 'airgate-patched armv7 libCore.so')
    manifest = patch(stock_manifest)
    check(manifest, MANIFEST_R13_ARM7, 'r13 armv7 manifest')

    out = OUT / 'HeroFighterX_RouteA-r13-armv7.apk'
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        work = Path(tmp)
        dex = build_r13.primary_dex(src, tool, True, work)
        check(dex, DEX_R13, 'r13 primary classes.dex')
        replacements = {
            'classes.dex': dex,
            'AndroidManifest.xml': manifest,
            build.SWF_MEMBER: swf,
            LIBCORE_MEMBER: libcore,
        }
        unsigned = work / 'unsigned.apk'
        patch_apk.rebuild_zip(str(src), replacements, b'', str(unsigned))
        with zipfile.ZipFile(unsigned, 'a') as z:
            z.writestr('classes2.dex', bridge,
                       compress_type=zipfile.ZIP_DEFLATED)
        print(patch_apk.align_and_sign(str(unsigned), str(out), str(key)))
        with zipfile.ZipFile(src) as a, zipfile.ZipFile(out) as b:
            members = lambda apk: {
                n for n in apk.namelist() if not patch_apk._is_stale_signature(n)
            }
            if members(b) != members(a) | {'classes2.dex'} or b.testzip() is not None:
                raise ValueError('APK member verification failed')
            if {n for n in members(a) if a.read(n) != b.read(n)} != replacements.keys():
                raise ValueError('unexpected APK changes')
            if b.read('classes2.dex') != bridge:
                raise ValueError('bridge DEX mismatch')
    print(build.sha256_file(str(out)), out)


if __name__ == '__main__':
    main()
