package {
    import flash.display.Sprite;
    import flash.net.SharedObject;
    import flash.utils.ByteArray;
    import hfxbackup.HFXFormat;

    public class CorpusProbe extends Sprite {
        public function CorpusProbe() {
            var a:SharedObject = SharedObject.getLocal("heroFighterX");
            trace("PROBE: default-path keys=" + count(a == null ? null : a.data));
            var b:SharedObject = SharedObject.getLocal("heroFighterX", "/");
            trace("PROBE: slash-path keys=" + count(b == null ? null : b.data));
            var c:SharedObject = SharedObject.getLocal("heroFighterX", ".");
            trace("PROBE: dot-path keys=" + count(c == null ? null : c.data));
            var d:Object = (a == null ? null : a.data);
            if (count(d) > 0) {
                var ba:ByteArray = HFXFormat.exportPayload(d);
                trace("PROBE: exportLen=" + ba.length);
                var hex:String = "";
                for (var i:int = 0; i < ba.length; i++) {
                    var v:int = ba[i];
                    hex += (v < 16 ? "0" : "") + v.toString(16);
                }
                trace("PROBE: hex=" + hex);
                var back:Object = HFXFormat.importPayload(ba);
                trace("PROBE: reimport=" + (back != null) +
                      " energy=" + (back != null ? back.energy : "?") +
                      " player_id=" + (back != null ? back.player_id : "?"));
            }
        }

        private function count(o:Object):int {
            if (o == null) return -1;
            var n:int = 0;
            for (var k:String in o) n++;
            return n;
        }
    }
}
