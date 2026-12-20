"""Exercise the actual four option-building loops from r11 LoadGamePlay in Ruffle.

Only test code and the selected instructions run. No native AIR, scene art,
rendering or fight simulation is needed to exercise the array bounds.
"""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parent), str(ROOT / "tests"),
                str(ROOT.parents[2] / "hfx-save-editor")]
import abcpack
import hfxsave
import run_tests
import swfpatch

OUT = ROOT / "build" / "training"
LOOPS = [(0x268, 0x2b8), (0x322, 0x372), (0x61d, 0x66d), (0xf7f, 0xfcf)]
DATA = """package Data {
 public class Global {
  public static var act_reached:int;
  public static var act_enemy_option:Array;
  public static var act_soldier_option:Array;
  public static var my_soldier_option:Array;
  public static function fill():void {}
 }
}"""
HARNESS = """package {
 import flash.display.Sprite;
 import flash.utils.ByteArray;
 import Data.Global;
 import hfxbackup.HFXFormat;
 public class Training extends Sprite {
  public var enemy_option:Array;
  public var soldier_option:Array;
  public function loop0():void {}
  public function loop1():void {}
  public function loop2():void {}
  public function loop3():void {}
  private function run(hex:String, bad:Boolean):void {
   var b:ByteArray = new ByteArray();
   for (var j:int=0; j<hex.length; j+=2) b.writeByte(parseInt(hex.substr(j,2),16));
   var save:Object = HFXFormat.importAny(b);
   if (!HFXFormat.isGameSave(save)) throw new Error("fixture rejected");
   Global.act_reached = save.act_reached;
   var calls:Array = [loop0, loop1, loop2, loop3];
   var counts:Array = [22, 4, 13, 13];
   for (var i:int=0; i<calls.length; i++) {
    var code:int = 0;
    try { calls[i](); } catch (e:Error) { code=e.errorID; }
    var size:int = (i == 0 ? enemy_option : soldier_option).length;
    var ok:Boolean = (bad ? code == 1009 : code == 0) && size == counts[i];
    trace("TRAIN " + (ok ? "PASS" : "FAIL") + " act=" + Global.act_reached
          + " loop=" + i + " entries=" + size + " error=" + code);
   }
  }
  public function Training() {
   Global.fill();
   run(OLD_SAVE,true);
   run(FIXED_SAVE,false);
  }
 }
}"""


def literal(blob):
    h = blob.hex()
    return ' +\n'.join('"' + h[i:i+512] + '"' for i in range(0, len(h), 512))


def main():
    (OUT / 'Data').mkdir(parents=True, exist_ok=True)
    base = (ROOT / 'build/game.abc').read_bytes()
    assert hashlib.sha256(base).hexdigest() == '5b28e52e177178050b6b26a2bb04ac57251b7af227cef4076eff31d3b27db11b'
    game = abcpack.parse_abc(base)
    init = game.method_body_for(178).v.code[0x4108:0x41c5]
    load = game.method_body_for(4708).v.code
    # Retain the exact pool indices of the original bytecode without running
    # the rest of the game or requiring its native extension dependencies.
    for name in ('methods', 'metadata', 'instances', 'classes', 'scripts', 'bodies'):
        getattr(game, name).clear()
    fixed = (ROOT.parent / 'proof/HeroFighterX_maxed_phase9.hfxsave').read_bytes()
    legacy = hfxsave.decode_hfxsave(fixed)
    assert legacy['act_reached'] == 7
    legacy['act_reached'] = 40
    old = hfxsave.encode_hfxsave(legacy)
    assert hashlib.sha256(old).hexdigest() == 'c3ed298cd16f1f2a156758819ad1f7bcc412ddc54a75aa2d5f853e531c1eaace'
    assert sum(x != y for x, y in zip(old, fixed)) == 1 and len(old) == len(fixed)
    (OUT / 'Data/Global.as').write_text(DATA)
    source = OUT / 'Training.as'
    source.write_text(HARNESS.replace('OLD_SAVE', literal(old)).replace('FIXED_SAVE', literal(fixed)))
    path = OUT / 'Training.swf'
    try:
        run_tests.mxmlc([str(source)], str(path), [str(ROOT / 'src'), str(OUT)])
    except subprocess.CalledProcessError as e:
        print(e.stderr)
        raise
    movie = path.read_bytes()
    if movie[:3] == b"CWS":
        movie = b"FWS" + movie[3:8] + zlib.decompress(movie[8:])
    harness = abcpack.parse_abc(swfpatch.extract_doabc(movie)[0])
    mixed = abcpack.graft(game, harness)

    def body(index, instructions):
        entry = mixed.method_body_for(index)
        # getlocal_0, pushscope, untouched original code, returnvoid
        entry.v.code = b'\xd0\x30' + instructions + b'\x47'
        entry.v.max_stack = 32
        entry.v.local_count = 3
        entry.v.max_scope = entry.v.init_scope + 1
        entry.raw = None

    body(mixed.class_trait_method_index(mixed.find_instance('Data::Global'), 'fill'), init)
    for i, (lo, hi) in enumerate(LOOPS):
        body(mixed.trait_method_index(mixed.find_instance('Training'), 'loop' + str(i)),
             load[lo:hi])
    path.write_bytes(swfpatch.replace_doabc(movie, abcpack.serialize(mixed)))
    lines = run_tests.run_ruffle(str(path), os.environ['RUFFLE'], 7)
    report = [line for line in run_tests.traces(lines) if line.startswith('TRAIN ')]
    print('\n'.join(report))
    if len(report) != 8 or any('PASS' not in line for line in report):
        for line in lines:
            if 'Error #' in line:
                print(line[:220])
        raise SystemExit('Training loop comparison failed')


if __name__ == '__main__':
    main()
