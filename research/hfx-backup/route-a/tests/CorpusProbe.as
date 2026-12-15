package {
    import flash.display.Sprite;
    import flash.net.SharedObject;
    import flash.utils.ByteArray;
    import hfxbackup.HFXFormat;
    import flash.utils.Endian;

    public class CorpusProbe extends Sprite {
        public function CorpusProbe() {
            var so:SharedObject = SharedObject.getLocal("heroFighterX", "/");
            if (so == null) {
                trace("PROBE: so=null");
                return;
            }
            var d:Object = so.data;
            var n:int = 0;
            var hasEnergy:Boolean = false;
            for (var k:String in d) {
                n++;
                if (k == "energy") hasEnergy = true;
            }
            trace("PROBE: keys=" + n + " energy=" + hasEnergy);
            if (n == 0) return;
            var ba:ByteArray = HFXFormat.exportPayload(d);
            trace("PROBE: exportLen=" + ba.length);
            var hex:String = "";
            for (var i:int = 0; i < ba.length; i++) {
                var b:int = ba[i];
                hex += (b < 16 ? "0" : "") + b.toString(16);
            }
            trace("PROBE: hex=" + hex);
            var back:Object = HFXFormat.importPayload(ba);
            trace("PROBE: reimport=" + (back != null));
        }
    }
}
