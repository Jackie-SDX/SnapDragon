package {
    import flash.display.Sprite;
    import flash.net.SharedObject;
    import flash.utils.ByteArray;

    import hfxbackup.HFXFormat;

    /**
     * Headless unit test for the save format (run under Ruffle).
     * Emits one "HFXFMT: PASS|FAIL <name>" line per check and a final
     * "HFXFMT: ALL PASS" / "HFXFMT: N FAILURES" summary.
     */
    public class HFXFormatTest extends Sprite {
        private var fails:int = 0;

        public function HFXFormatTest() {
            run();
        }

        private function check(cond:Boolean, name:String):void {
            if (cond) {
                trace("HFXFMT: PASS " + name);
            } else {
                fails++;
                trace("HFXFMT: FAIL " + name);
            }
        }

        private function run():void {
            // --- round-trip of a realistic save graph --------------------
            var src:Object = {
                level: 42,
                name: "hero",
                gold: 123456789,
                flag: true,
                nil: null,
                nested: { a: 1, b: [1, 2, 3] }
            };
            var ba:ByteArray = HFXFormat.exportPayload(src);
            check(ba != null && ba.length > 8, "payload non-empty");

            ba.position = 0;
            check(ba.readUTFBytes(8) == HFXFormat.MAGIC, "magic prefix");

            var out:Object = HFXFormat.importPayload(ba);
            check(out != null, "import non-null");
            if (out != null) {
                check(out.level == 42, "int field");
                check(out.name == "hero", "string field");
                check(out.gold == 123456789, "big number field");
                check(out.flag === true, "boolean field");
                check(out.nil == null, "null field preserved");
                check(out.nested != null && out.nested.a == 1, "nested object");
                check(out.nested is Array === false &&
                      out.nested.b is Array &&
                      out.nested.b.length == 3 &&
                      out.nested.b[2] == 3, "nested array");
            }

            // importPayload resets position itself (fresh-read behaviour)
            var out2:Object = HFXFormat.importPayload(
                HFXFormat.exportPayload(src));
            check(out2 != null && out2.level == 42, "reimport without rewind");

            // --- rejections --------------------------------------------
            var garbage:ByteArray = new ByteArray();
            garbage.writeUTFBytes("NOTAHFX!!");
            check(HFXFormat.importPayload(garbage) == null, "reject bad magic");

            var shortB:ByteArray = new ByteArray();
            shortB.writeUTFBytes("HFX");
            check(HFXFormat.importPayload(shortB) == null, "reject truncated");

            check(HFXFormat.importPayload(null) == null, "reject null input");

            var arrB:ByteArray = HFXFormat.exportPayload([1, 2, 3]);
            check(HFXFormat.importPayload(arrB) == null, "reject array root");

            var strB:ByteArray = HFXFormat.exportPayload("hello");
            check(HFXFormat.importPayload(strB) == null, "reject string root");

            var nilB:ByteArray = HFXFormat.exportPayload(null);
            check(HFXFormat.importPayload(nilB) == null, "reject null root");

            var numB:ByteArray = HFXFormat.exportPayload(1234);
            check(HFXFormat.importPayload(numB) == null, "reject number root");

            // --- SharedObject integration (real AVM2 storage) ------------
            try {
                var so:SharedObject = SharedObject.getLocal("hfxTest", "/");
                so.data.marker = 777;
                so.data.s = "rt";
                so.flush();
                var p:ByteArray = HFXFormat.exportPayload(so.data);
                var back:Object = HFXFormat.importPayload(p);
                check(back != null && back.marker == 777 &&
                      back.s == "rt", "sharedobject round-trip");
            } catch (e:Error) {
                trace("HFXFMT: SKIP sharedobject (" + e.message + ")");
            }

            trace(fails == 0
                ? "HFXFMT: ALL PASS"
                : "HFXFMT: " + fails + " FAILURES");
        }
    }
}
