#!/usr/bin/env python3
"""Direct HFXSAVE1 import test using real backup source in a Ruffle harness."""
import copy
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HFX=Path(__file__).resolve().parent.parent
ROUTE=HFX/"route-a"
sys.path[:0]=[str(HFX),str(HFX.parent.parent/"hfx-save-editor"),str(ROUTE),str(ROUTE/"tests")]
import hfxsave as H
import run_tests as rt

raw_sol=(ROUTE/"tests/fixtures/heroFighterX.sol").read_bytes()
proof=(HFX/"proof/Act5_Battle3_phase12.hfxsave").read_bytes()
data=H.decode_hfxsave(proof)
variant=copy.deepcopy(data)
for key in ("ann","iha"):
    variant.pop(key,None)
variant["phase12_assoc"]=H.AmfArray([7,8],{"friend":"ok","nested":H.AmfArray([3],{"label":True})})
mixed=H.encode_hfxsave(variant)

def literal(blob):
    # Keep individual source literals short for old Flex.
    hexstr=blob.hex()
    return " +\n".join('"'+hexstr[i:i+512]+'"' for i in range(0,len(hexstr),512))

template=r"""
package {
 import flash.display.Sprite;
 import flash.utils.ByteArray;
 import flash.net.SharedObject;
 import hfxbackup.HFXBackup;
 import hfxbackup.HFXFormat;
 public class RuntimePhase12 extends Sprite {
  private var fails:int=0;
  private function check(ok:Boolean,name:String):void {
   trace("HFXP12: "+(ok?"PASS ":"FAIL ")+name);
   if(!ok) fails++;
  }
  private function bytes(s:String):ByteArray {
   var b:ByteArray=new ByteArray();
   for(var i:int=0;i<s.length;i+=2) b.writeByte(parseInt(s.substr(i,2),16));
   b.position=0;
   return b;
  }
  private function fields(o:Object):Boolean {
   if(o==null || o.act_reached!=4 || o.pow_c[21]!=50000 ||
      o.tutorial_done!=10 || o.intro_done!==true || o.need_hard_beat!=2)
      return false;
   for(var a:int=0;a<4;a++) for(var m:int=0;m<16;m++)
      if(o.stages[a][m]!=17) return false;
   var expected:Array=[0,6,4,0,4,0,6,1,0,0,0,0,0,0,0,0];
   for(m=0;m<16;m++) if(o.stages[4][m]!=expected[m]) return false;
   for(a=5;a<40;a++) for(m=0;m<16;m++) if(o.stages[a][m]!=0) return false;
   return true;
  }
  private function assoc(o:Object):Boolean {
   if(o==null || ("ann" in o) || ("iha" in o)) return false;
   var v:Array=o.phase12_assoc as Array;
   return v!=null && v.length==2 && v[0]==7 && v[1]==8 &&
          v.friend=="ok" && v.nested is Array &&
          v.nested.length==1 && v.nested[0]==3 && v.nested.label===true;
  }
  public function RuntimePhase12() {
   try {
    var raw:ByteArray=bytes(SOL_LITERAL);
    var sol:Object=HFXFormat.importAny(raw);
    check(HFXFormat.isGameSave(sol) && sol.act_reached==0,
          "unmodified raw SOL passes r12 import gate");
    var p:ByteArray=bytes(PROOF_LITERAL);
    var q:ByteArray=bytes(MIXED_LITERAL);
    var current:Object=HFXFormat.importPayload(p);
    check(HFXFormat.isGameSave(current) && fields(current),"Python HFXSAVE1 proof parsed with actual stage/hero values");
    check(HFXBackup.applyImport(current)==null,"applyImport proof succeeds");
    check(fields(HFXBackup.openSave().data),"proof fields persisted in SharedObject");
    var v:Object=HFXFormat.importPayload(q);
    check(HFXFormat.isGameSave(v) && fields(v) && assoc(v),"missing optional fields and named/dense arrays parsed");
    check(HFXBackup.applyImport(v)==null,"applyImport mixed variant succeeds");
    var saved:Object=HFXBackup.openSave().data;
    check(fields(saved) && assoc(saved),"mixed arrays and absent metadata persisted");
    var exported:ByteArray=HFXFormat.exportPayload(saved);
    check(fields(HFXFormat.importPayload(exported)) && assoc(HFXFormat.importPayload(exported)),
          "runtime re-export/import retains proof and named array values");
    trace("HFXP12: "+(fails==0?"ALL PASS":"ALL FAIL"));
   } catch(e:Error) {
    trace("HFXP12: FAIL exception "+e.message);
    trace("HFXP12: ALL FAIL");
   }
  }
 }
}
"""
def unordered_equal(a, b):
    """Type-strict deep equality that ignores AMF object member ORDER.

    hfxsave.deep_equal compares dict key order on purpose (it proves
    byte-identical re-encoding), but a runtime flush may re-order members:
    AMF objects are unordered. Comparing the flushed SOL with deep_equal
    therefore reported a phantom phase12_assoc "disk discrepancy" — the
    values were identical, only member order differed. Same rule as the
    r9 acceptance gate (tools/hfx_r9_lab.py).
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


def main():
    with tempfile.TemporaryDirectory(prefix="hfx-runtime12-") as td:
        d=Path(td)
        os.environ["XDG_DATA_HOME"]=str(d/"data")
        src=d/"RuntimePhase12.as";swf=d/"RuntimePhase12.swf"
        src.write_text(template.replace("SOL_LITERAL",literal(raw_sol)).replace("PROOF_LITERAL",literal(proof)).replace("MIXED_LITERAL",literal(mixed)))
        try:
            rt.mxmlc([str(src)],str(swf),[str(ROUTE/"src"),str(ROUTE/"stubs"),str(d)])
        except subprocess.CalledProcessError as e:
            print(e.stdout,e.stderr,file=sys.stderr)
            return 1
        rt._seed_save(rt.sharedobject_dir(str(swf)),(ROUTE/"tests/fixtures/heroFighterX.sol").read_bytes())
        lines=rt.run_ruffle(str(swf),os.environ["RUFFLE"],12)
        ok,checks=rt.check_trace_report(lines,"HFXP12")
        for c in checks:print(c)
        if not ok:
            print("\n".join(lines[-60:]))
            return 1
        # Independently read the actually flushed SOL in Python.
        blob=rt._read_sol(rt.sharedobject_dir(str(swf)))
        _,actual=H.decode_sol(blob)
        if not unordered_equal(actual,variant):
            print("HFXP12: FAIL flushed SOL differs semantically from Python input")
            print("changed top-level keys", [k for k in set(actual)|set(variant)
                   if not unordered_equal(actual.get(k,H.UNDEFINED),variant.get(k,H.UNDEFINED))])
            return 1
        print("HFXP12: PASS flushed runtime SOL matches Python mixed input")
        print("HFXP12: 9 checks passed; source-level runtime harness, not Android AIR")
        return 0
if __name__=="__main__":
    sys.exit(main())
