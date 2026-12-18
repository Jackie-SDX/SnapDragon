#!/usr/bin/env python3
"""r9 import-acceptance gate: every save file on the branch must import.

For each attached save (raw .sol and .hfxsave alike) this harness:
  1. feeds the file's real bytes to ``HFXFormat.importAny`` (the exact code
     the APK's IMPORT SAVE button now runs) in a Ruffle movie compiled from
     the same sources that are grafted into the game;
  2. applies it with ``HFXBackup.applyImport`` and checks the live
     SharedObject: 52 keys, act_reached, hero levels, card counts, intro /
     tutorial flags and all 640 stage cells;
  3. re-exports through ``HFXFormat.exportPayload`` and re-imports, proving
     the runtime round trip is stable;
  4. independently reads the flushed .sol back in Python and type-strict
     deep-compares it against the original decoded save — i.e. what the
     game itself will load on the next launch is field-for-field what was
     in the file, not merely "an import happened".

Usage:  RUFFLE=/path/to/ruffle FLEX_HOME=... HFX_CONF=... \
        python3 tools/hfx_r9_lab.py [--only NAME]

This is a source-level runtime gate (Ruffle + AIR stubs), not an Android
AIR device run; the on-device confirmation remains the user's.
"""
import argparse
import copy
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HFX = Path(__file__).resolve().parent.parent
ROUTE = HFX / "route-a"
sys.path[:0] = [str(HFX), str(ROUTE), str(ROUTE / "tests")]
import hfxsave as H  # noqa: E402
import run_tests as rt  # noqa: E402

# name -> (relative path, container note)
FILES = [
    ("fixture-sol", "route-a/tests/fixtures/heroFighterX.sol"),
    ("maxed-hfxsave", "proof/HeroFighterX_maxed.hfxsave"),
    ("maxed-sol-renamed-hfxsave", "proof/HeroFighterX_maxed.sol"),
    ("maxed-phase9", "proof/HeroFighterX_maxed_phase9.hfxsave"),
    ("act5-battle3-phase12", "proof/Act5_Battle3_phase12.hfxsave"),
    # Phase-12's open item: a save carrying associative (string-keyed)
    # arrays, including a nested one, with the optional ann/iha keys absent.
    # Generated below; expectations are derived from the generated data.
    ("mixed-assoc-variant", None),
]


def unordered_equal(a, b) -> bool:
    """Type-strict deep equality that ignores AMF object member ORDER.

    hfxsave.deep_equal deliberately compares dict key order (it proves
    byte-identical re-encoding). A runtime flush is allowed to re-order
    members — AMF objects are unordered — so the disk read-back gate must
    not: an order mismatch there is a comparison artifact, not data drift.
    """
    if isinstance(a, dict) and isinstance(b, dict):
        if set(a.keys()) != set(b.keys()):
            return False
        return all(unordered_equal(a[k], b[k]) for k in a)
    if isinstance(a, H.AmfArray) and isinstance(b, H.AmfArray):
        if not unordered_equal(a.assoc, b.assoc):
            return False
        if len(a) != len(b):
            return False
        return all(unordered_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(
            unordered_equal(x, y) for x, y in zip(a, b))
    return H.deep_equal(a, b)

TEMPLATE = r"""
package {
 import flash.display.Sprite;
 import flash.utils.ByteArray;
 import hfxbackup.HFXBackup;
 import hfxbackup.HFXFormat;
 public class RuntimeR9 extends Sprite {
  private var fails:int=0;
  private function check(ok:Boolean,name:String):void {
   trace("HFXR9: "+(ok?"PASS ":"FAIL ")+name);
   if(!ok) fails++;
  }
  private function count(o:Object):int {
   var n:int=0; for(var k:String in o) n++; return n;
  }
  private function bytes(s:String):ByteArray {
   var b:ByteArray=new ByteArray();
   for(var i:int=0;i<s.length;i+=2) b.writeByte(parseInt(s.substr(i,2),16));
   b.position=0;
   return b;
  }
  private function stagesOk(o:Object):Boolean {
   var hex:String="STAGES_HEX";
   var st:Array=o.stages as Array;
   if(st==null || st.length<40) return false;
   for(var a:int=0;a<40;a++) {
    var row:Array=st[a] as Array;
    if(row==null || row.length<16) return false;
    for(var m:int=0;m<16;m++) {
     var want:int=parseInt(hex.substr((a*16+m)*2,2),16);
     if(row[m]!=want) return false;
    }
   }
   return true;
  }
  public function RuntimeR9() {
   try {
    var ba:ByteArray=bytes(FILE_HEX);
    var data:Object=HFXFormat.importAny(ba);
    check(data!=null,"importAny accepts the file");
    if(data==null){ trace("HFXR9: ALL FAIL"); return; }
    check(count(data)==KEYS,"key count == KEYS");
    check(data.act_reached==ACT,"act_reached == ACT");
    check(data.pow_c[21]==POW21,"pow_c[21] == POW21");
    check(data.cards_num[0]==CARD0,"cards_num[0] == CARD0");
    check(data.intro_done===INTRO,"intro_done matches");
    check(data.tutorial_done==TUT,"tutorial_done matches");
    check(stagesOk(data),"all 640 stage cells match (input)");
    check(HFXBackup.applyImport(data)==null,"applyImport succeeds");
    var saved:Object=HFXBackup.openSave().data;
    check(count(saved)==KEYS && saved.act_reached==ACT &&
          saved.pow_c[21]==POW21 && saved.cards_num[0]==CARD0,
          "persisted key fields");
    check(stagesOk(saved),"all 640 stage cells match (live save)");
    var out:ByteArray=HFXFormat.exportPayload(saved);
    var again:Object=HFXFormat.importAny(out);
    check(again!=null && again.act_reached==ACT && again.pow_c[21]==POW21 &&
          again.cards_num[0]==CARD0 && stagesOk(again),
          "runtime re-export/import is stable");
    trace("HFXR9: "+(fails==0?"ALL PASS":"ALL FAIL"));
   } catch(e:Error) {
    trace("HFXR9: FAIL exception "+e.message);
    trace("HFXR9: ALL FAIL");
   }
  }
 }
}
"""


def literal(blob: bytes) -> str:
    hexstr = blob.hex()
    return " +\n".join('"' + hexstr[i:i + 512] + '"' for i in range(0, len(hexstr), 512))


def stages_hex(root: dict) -> str:
    rows = root["stages"]
    out = []
    for a in range(40):
        for m in range(16):
            out.append(f"{int(rows[a][m]):02x}")
    return "".join(out)


def run_one(name: str, rel: str, work: Path) -> bool:
    if rel is None:
        # Same shape as the Phase-12 mixed variant: optional keys absent,
        # associative arrays present (one nested).
        base = H.decode_hfxsave(
            (HFX / "proof/Act5_Battle3_phase12.hfxsave").read_bytes())
        variant = copy.deepcopy(base)
        for key in ("ann", "iha"):
            variant.pop(key, None)
        variant["phase12_assoc"] = H.AmfArray(
            [7, 8], {"friend": "ok",
                     "nested": H.AmfArray([3], {"label": True})})
        raw = H.encode_hfxsave(variant)
        rel = "<generated mixed associative-array variant>"
    else:
        raw = (HFX / rel).read_bytes()
    fmt = H.detect_format(raw)
    _lso, root = H.decode(raw, fmt)
    src = (TEMPLATE
           .replace("FILE_HEX", literal(raw))
           .replace("STAGES_HEX", stages_hex(root))
           .replace("KEYS", str(len(root)))
           .replace("ACT", str(root["act_reached"]))
           .replace("POW21", str(root["pow_c"][21]))
           .replace("CARD0", str(root["cards_num"][0]))
           .replace("INTRO", "true" if root["intro_done"] else "false")
           .replace("TUT", str(root["tutorial_done"])))
    d = work / name
    d.mkdir(parents=True, exist_ok=True)
    os.environ["XDG_DATA_HOME"] = str(d / "data")
    asrc = d / "RuntimeR9.as"
    swf = d / "RuntimeR9.swf"
    asrc.write_text(src)
    print(f"\n=== {name}: {rel} ({fmt}, {len(raw)} bytes) ===")
    try:
        rt.mxmlc([str(asrc)], str(swf),
                 [str(ROUTE / "src"), str(ROUTE / "stubs"), str(d)])
    except subprocess.CalledProcessError as e:
        print(e.stdout, e.stderr, file=sys.stderr)
        return False
    # Start from the game's own real save, so every import is a genuine
    # replace of an existing profile, not a write into an empty store.
    rt._seed_save(rt.sharedobject_dir(str(swf)),
                  (ROUTE / "tests/fixtures/heroFighterX.sol").read_bytes())
    lines = rt.run_ruffle(str(swf), os.environ["RUFFLE"], 10)
    ok, checks = rt.check_trace_report(lines, "HFXR9")
    for c in checks:
        print("  " + c)
    if not ok:
        print("\n".join(lines[-40:]))
        return False
    blob = rt._read_sol(rt.sharedobject_dir(str(swf)))
    _n, actual = H.decode_sol(blob)
    if not unordered_equal(actual, root):
        changed = [k for k in set(actual) | set(root)
                   if not unordered_equal(actual.get(k, H.UNDEFINED),
                                          root.get(k, H.UNDEFINED))]
        print(f"  HFXR9: FAIL flushed SOL differs from the source file: {changed}")
        if not changed:
            print("  HFXR9: INFO top-level mismatch with an empty per-key diff")
        return False
    print("  HFXR9: PASS flushed SOL is field-for-field identical to the source file")
    if H.deep_equal(actual, root):
        print("  HFXR9: INFO member order preserved too")
    else:
        print("  HFXR9: INFO member order differs on flush (allowed: AMF "
              "objects are unordered; values identical)")
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--only", default=None, help="run just one named case")
    args = ap.parse_args()
    if not os.environ.get("RUFFLE"):
        print("RUFFLE env var is required", file=sys.stderr)
        return 2
    failures = 0
    with tempfile.TemporaryDirectory(prefix="hfx-r9-") as td:
        for name, rel in FILES:
            if args.only and args.only != name:
                continue
            if not run_one(name, rel, Path(td)):
                failures += 1
    total = len(FILES) if not args.only else 1
    print(f"\nHFXR9 SUMMARY: {total - failures}/{total} files import, apply, "
          "re-export and flush correctly")
    print("HFXR9 NOTE: source-level Ruffle gate, not an Android AIR device run")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
