"""Rebuild the save overlay and Android restart bridge on the tested r11 APK."""
import argparse
import json
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys
import zipfile

import abcpack
import build
import damagefix
import patch_apk
import swfpatch

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'build'
INPUT = '3bcedaf8a9fd413083c1820dd62ae73b027eb244754277053ccfc82d84511a36'
DAMAGE = 'cd85a445b3f2d1e688912359bb32008a268f84bcd8defdf4f84dc1bd444ebaa1'
BASE = '5b28e52e177178050b6b26a2bb04ac57251b7af227cef4076eff31d3b27db11b'


def check(data, expected):
    actual = sha256(data).hexdigest()
    if actual != expected:
        raise ValueError(f'expected {expected}, got {actual}')


def recover_base(r11):
    """Undo only the known append-only r11 graft and reversible slot patch."""
    a = abcpack.parse_abc(r11)
    inst = a.instances[a.find_instance(build.GAME_CLASS)]
    alias = inst.v.traits.pop()
    if (a.multiname_str(alias.v.name_index), alias.v.method_index) != ('onEnterFrame_orig', 4669):
        raise ValueError('unexpected r11 alias')
    hook, = [t for t in inst.v.traits if a.multiname_str(t.v.name_index) == 'onEnterFrame']
    if hook.v.method_index != 5644:
        raise ValueError('unexpected r11 hook')
    hook.v.method_index = alias.v.method_index
    inst.raw = hook.raw = None
    for key, n in dict(ints=358, uints=0, doubles=276, strings=14314,
                       namespaces=1392, ns_sets=176, multinames=9732).items():
        a.counts[key] = n
        del getattr(a, key)[max(1, n):]
    del a.methods[5570:]
    del a.bodies[5099:]
    del a.scripts[873:]
    del a.instances[893:]
    del a.classes[893:]
    check(abcpack.serialize(a), DAMAGE)
    _, world = damagefix._world(a)
    slot = damagefix._slot(a, world)
    slot.v.type_name = damagefix._multiname(a, 'int')
    slot.v.vkind, slot.v.vindex = 3, 2
    world.raw = slot.raw = None
    a.doubles.pop()
    a.counts['doubles'] -= 1
    data = abcpack.serialize(a)
    check(data, BASE)
    return data


def overlay(src):
    original = OUT / 'r11'
    original.mkdir(parents=True, exist_ok=True)
    swf, abc = build.step_extract_game_abc(str(src), str(original))
    base = recover_base(abc)
    (OUT / 'game.abc').write_bytes(base)
    (OUT / 'game.swf').write_bytes(swfpatch.replace_doabc(swf, base))
    try:
        _, feature = build.step_compile(str(OUT))
    except subprocess.CalledProcessError as exc:
        print(exc.stdout, exc.stderr)
        raise
    patched, info = build.step_graft(base, Path(feature).read_bytes(), damage_overflow_fix=True)
    (OUT / 'manifest.json').write_text(json.dumps({'hook': info}, indent=2) + '\n')
    print(info['counts'])
    path = OUT / 'HeroFighterX_patched.swf'
    build.step_write_swf(swf, patched, str(path))
    subprocess.run([sys.executable, 'verify.py', '--game-abc', OUT / 'game.abc',
                    '--patched-abc', path.with_suffix('.abc'), '--damage-overflow-fix'], check=True)
    return path.read_bytes()


RELEASE = 'c3457d390101b05269229f7416a03a1df10b54446692371a9b9d7b53f7d732b4'
ACTIVITY = 'smali/air/com/martialstudio/herofighterx1/AIRAppEntry.smali'
LIFECYCLE = """
# virtual methods
.method public onCreate(Landroid/os/Bundle;)V
    .locals 0

    invoke-super {p0, p1}, Lair/com/adobe/appentry/AppEntry;->onCreate(Landroid/os/Bundle;)V

    invoke-static {p0}, Lhfx/restart/RestartSignal;->attach(Landroid/app/Activity;)V

    return-void
.end method

.method public onDestroy()V
    .locals 0

    invoke-static {p0}, Lhfx/restart/RestartSignal;->detach(Landroid/app/Activity;)V

    invoke-super {p0}, Lair/com/adobe/appentry/AppEntry;->onDestroy()V

    return-void
.end method
"""


def primary_dex(src, apktool, release, work):
    from fix_document_import import AIR_UTILS, patch_open_file
    tool = ['java', '-jar', apktool]
    decoded = work / 'decoded'
    subprocess.run(tool + ['d', '-r', '--no-assets', src, '-o', decoded], check=True)
    if release:
        air = decoded / AIR_UTILS
        air.write_text(patch_open_file(air.read_text()))
    entry = decoded / ACTIVITY
    original = entry.read_text()
    if ('.super Lair/com/adobe/appentry/AppEntry;' not in original or
            ' onCreate(' in original or ' onDestroy(' in original):
        raise ValueError('unexpected r11 launcher')
    entry.write_text(original + LIFECYCLE)
    rebuilt = work / 'rebuilt.apk'
    subprocess.run(tool + ['b', decoded, '-o', rebuilt], check=True)
    with zipfile.ZipFile(rebuilt) as z:
        return z.read('classes.dex')


def main():
    import tempfile
    from android.restart_manifest import patch
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk', type=Path)
    parser.add_argument('--keystore', type=Path, required=True, help='Existing Route A test key')
    parser.add_argument('--apktool', default=os.getenv('APKTOOL'), required=not os.getenv('APKTOOL'))
    args = parser.parse_args()
    if not args.keystore.is_file():
        parser.error('provide an existing test keystore')
    src = args.apk.resolve()
    key = args.keystore.resolve()
    tool = Path(args.apktool).resolve()
    os.chdir(ROOT)
    digest = build.sha256_file(str(src))
    if digest not in (RELEASE, INPUT):
        parser.error('expected the published r11 or the tested document-import r11')
    swf = overlay(src)
    subprocess.run(['bash', 'android/build_bridge.sh'], check=True)
    with zipfile.ZipFile(src) as z:
        manifest = patch(z.read('AndroidManifest.xml'))
    out = OUT / 'HeroFighterX_RouteA-r13-arm64.apk'
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        work = Path(tmp)
        dex = primary_dex(src, tool, digest == RELEASE, work)
        replacements = {'classes.dex': dex, 'AndroidManifest.xml': manifest, build.SWF_MEMBER: swf}
        unsigned = work / 'unsigned.apk'
        patch_apk.rebuild_zip(str(src), replacements, b'', str(unsigned))
        with zipfile.ZipFile(unsigned, 'a') as z:
            z.writestr('classes2.dex', (OUT / 'bridge/classes.dex').read_bytes(),
                       compress_type=zipfile.ZIP_DEFLATED)
        print(patch_apk.align_and_sign(str(unsigned), str(out), str(key)))
        with zipfile.ZipFile(src) as a, zipfile.ZipFile(out) as b:
            members = lambda apk: {n for n in apk.namelist() if not patch_apk._is_stale_signature(n)}
            if members(b) != members(a) | {'classes2.dex'} or b.testzip() is not None:
                raise ValueError('APK member verification failed')
            if {n for n in members(a) if a.read(n) != b.read(n)} != replacements.keys():
                raise ValueError('unexpected APK changes')
    print(build.sha256_file(str(out)), out)


if __name__ == '__main__':
    main()
