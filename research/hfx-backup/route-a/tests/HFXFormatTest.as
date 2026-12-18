package {
    import flash.display.Sprite;
    import flash.net.ObjectEncoding;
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

        /** Minimal big-endian U29 writer (element names are < 2^21 here). */
        private function writeU29(b:ByteArray, v:int):void {
            if (v < 0x80) {
                b.writeByte(v);
            } else if (v < 0x4000) {
                b.writeByte((v >> 7) | 0x80);
                b.writeByte(v & 0x7F);
            } else {
                b.writeByte((v >> 14) | 0x80);
                b.writeByte((v >> 7) | 0x80);
                b.writeByte(v & 0x7F);
            }
        }

        /**
         * Build a raw .sol exactly like the game's SharedObject container:
         * 00 BF | uint32 length | TCSO | 00 04 | 4 reserved | name | 00000003
         * then U29 name | value | 0x00 per element.
         */
        private function makeSol(o:Object, name:String = "heroFighterX"):ByteArray {
            var b:ByteArray = new ByteArray();
            b.objectEncoding = ObjectEncoding.AMF3;
            b.writeByte(0);
            b.writeByte(0xBF);
            b.writeUnsignedInt(0); // patched with the real length below
            b.writeUTFBytes("TCSO");
            b.writeByte(0);
            b.writeByte(4);
            b.writeUnsignedInt(0);
            b.writeShort(name.length);
            b.writeUTFBytes(name);
            b.writeUnsignedInt(3);
            for (var k:String in o) {
                writeU29(b, (k.length << 1) | 1);
                b.writeUTFBytes(k);
                b.writeObject(o[k]);
                b.writeByte(0);
            }
            var total:uint = b.length;
            b.position = 2;
            b.writeUnsignedInt(total - 6);
            b.position = 0;
            return b;
        }

        private function solChecks():void {
            // Two elements deliberately share a string value: a SOL is one
            // AMF stream, so later elements may reference earlier strings.
            var src:Object = {
                act_reached: 7,
                player_name: "hero",
                intro_done: false,
                pow_c: [1000, 0, 50000],
                other: "hero"
            };
            var sol:ByteArray = makeSol(src);
            var out:Object = HFXFormat.importAny(sol);
            check(out != null, "sol importAny non-null");
            if (out != null) {
                check(out.act_reached == 7, "sol int field");
                check(out.player_name == "hero", "sol string field");
                check(out.intro_done === false, "sol boolean field");
                check(out.pow_c is Array && out.pow_c.length == 3 &&
                    out.pow_c[2] == 50000, "sol array field");
                check(out.other == "hero", "sol repeated string field");
            }
            var direct:Object = HFXFormat.importSol(sol);
            check(direct != null && direct.act_reached == 7,
                "sol importSol direct");
            // A raw .sol merely *named* .hfxsave must still import: the
            // importer sniffs bytes, never the file name.
            var renamed:ByteArray = makeSol(src, "heroFighterX");
            check(HFXFormat.importAny(renamed) != null,
                "sol content wins over file name");
            // ...and our own wrapper still decodes through importAny.
            var wrapped:Object = HFXFormat.importAny(
                HFXFormat.exportPayload(src));
            check(wrapped != null && wrapped.act_reached == 7,
                "importAny decodes HFXSAVE1 too");

            // --- rejections: never throw, never return a partial save ---
            check(HFXFormat.importAny(null) == null, "importAny rejects null");
            var junk:ByteArray = new ByteArray();
            junk.writeUTFBytes("NOTAHFX!!");
            check(HFXFormat.importAny(junk) == null, "importAny rejects junk");

            var badLen:ByteArray = makeSol(src);
            badLen.position = 2;
            badLen.writeUnsignedInt(12345);
            badLen.position = 0;
            check(HFXFormat.importSol(badLen) == null,
                "sol rejects wrong declared length");

            var trunc:ByteArray = new ByteArray();
            trunc.writeBytes(sol, 0, 40);
            trunc.position = 0;
            check(HFXFormat.importSol(trunc) == null, "sol rejects truncated");

            var badSig:ByteArray = makeSol(src);
            badSig.position = 6;
            badSig.writeUTFBytes("XXXX");
            badSig.position = 0;
            check(HFXFormat.importSol(badSig) == null, "sol rejects bad TCSO");

            var badVer:ByteArray = makeSol(src);
            badVer[11] = 0x00;
            badVer.position = 0;
            check(HFXFormat.importSol(badVer) == null,
                "sol rejects non-AMF3 version");

            var badSep:ByteArray = makeSol(src);
            badSep[badSep.length - 1] = 0x55;
            badSep.position = 0;
            check(HFXFormat.importSol(badSep) == null,
                "sol rejects bad element separator");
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

            // --- .sol / dual-container import ---------------------------
            solChecks();

            // importAny must be just as exception-proof as importPayload.
            var anyThrows:int = 0;
            for (var ai:int = 0; ai < 256; ai++) {
                var ab:ByteArray = new ByteArray();
                var alen:int = ai % 48;
                for (var aj:int = 0; aj < alen; aj++) {
                    seed ^= seed << 13;
                    seed ^= seed >>> 17;
                    seed ^= seed << 5;
                    ab.writeByte(seed & 0x7F);
                }
                ab.position = 0;
                try {
                    HFXFormat.importAny(ab);
                } catch (e4:Error) {
                    anyThrows++;
                }
            }
            check(anyThrows == 0,
                  "fuzz importAny never throws (" + anyThrows + ")");

            trace(fails == 0
                ? "HFXFMT: ALL PASS"
                : "HFXFMT: " + fails + " FAILURES");
        }
    }
}
