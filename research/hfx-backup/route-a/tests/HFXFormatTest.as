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

            // --- fuzz: garbage bytes must be rejected, never throw ------
            // Deterministic xorshift32 byte stream (no Math.random, so the
            // run is reproducible).
            var seed:uint = 0x2545F491;
            var fuzzThrows:int = 0;
            var fuzzAccepted:int = 0;
            for (var fi:int = 0; fi < 512; fi++) {
                var len:int = fi % 40;
                var gb:ByteArray = new ByteArray();
                for (var bi:int = 0; bi < len; bi++) {
                    seed ^= seed << 13;
                    seed ^= seed >>> 17;
                    seed ^= seed << 5;
                    gb.writeByte(seed & 0x7F);
                }
                gb.position = 0;
                try {
                    if (HFXFormat.importPayload(gb) != null) {
                        fuzzAccepted++;
                    }
                } catch (e2:Error) {
                    fuzzThrows++;
                }
            }
            check(fuzzThrows == 0,
                  "fuzz random bytes never throw (" + fuzzThrows + ")");
            check(fuzzAccepted == 0,
                  "fuzz random bytes never accepted (" + fuzzAccepted + ")");

            // magic-correct + garbage tail: readObject may fail (contained
            // -> null) or decode something; it must never throw out.
            var tailThrows:int = 0;
            for (var ti:int = 0; ti < 256; ti++) {
                var tb:ByteArray = new ByteArray();
                tb.writeUTFBytes(HFXFormat.MAGIC);
                var tlen:int = ti % 24;
                for (var tj:int = 0; tj < tlen; tj++) {
                    seed ^= seed << 13;
                    seed ^= seed >>> 17;
                    seed ^= seed << 5;
                    tb.writeByte(seed & 0x7F);
                }
                tb.position = 0;
                try {
                    HFXFormat.importPayload(tb);
                } catch (e3:Error) {
                    tailThrows++;
                }
            }
            check(tailThrows == 0,
                  "fuzz magic+garbage never throws (" + tailThrows + ")");

            trace(fails == 0
                ? "HFXFMT: ALL PASS"
                : "HFXFMT: " + fails + " FAILURES");
        }
    }
}
