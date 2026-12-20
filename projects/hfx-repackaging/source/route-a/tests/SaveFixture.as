package {
    import flash.display.Sprite;
    import flash.net.SharedObject;
    import flash.utils.ByteArray;

    import hfxbackup.HFXBackup;
    import hfxbackup.HFXFormat;

    /**
     * Bug #4 regression test (SaveFixture): drive the *real* backup feature
     * against the *real* game save, headlessly.
     *
     * The runner seeds Ruffle's SharedObject store with the 3594-byte
     * ``tests/fixtures/heroFighterX.sol`` fixture before this movie starts,
     * so the store already holds the game's actual save (52 keys).
     *
     * Checks:
     *   1. ``HFXBackup.openSave()`` reads the game's save: 52 keys.  This is
     *      the Bug #4 fix under test -- the pre-fix code passed
     *      ``localPath="/"`` to ``SharedObject.getLocal`` and measured **0**
     *      keys on the identical store.  That discriminating control is
     *      traced as INFO (the runner asserts it is 0).
     *   2. ``exportPayload`` emits the documented ``HFXSAVE1`` magic.
     *   3. ``applyImport`` actually rewrites the save: a mutated payload
     *      (sentinel key) must land as 53 keys, and importing the snapshot
     *      back must restore exactly 52 keys with deep value equality.
     *   4. ``applyImport`` of malformed payloads (bad magic, junk body) is
     *      rejected with an error and leaves the save byte-identical (both
     *      sides are encoded from the same in-memory graph, so the byte
     *      comparison is exact).
     *   5. the flush behind ``applyImport`` persists the save -- the runner
     *      runs the movie twice (run B seeded with run A's flushed ``.sol``)
     *      and asserts the content fingerprint matches across processes.
     *
     * AMF3 is not byte-canonical in this player (encode(decode(x)) != x) and
     * ``.sol`` key order is not preserved across re-encodes, so cross-graph
     * and cross-run checks compare content, not bytes; the byte-level
     * diagnostics are traced as INFO.
     *
     * Emits ``HFXFIX: PASS|FAIL <name>`` per check, ``HFXFIX: INFO ...``
     * for diagnostics, and ``HFXFIX: ALL PASS|ALL FAIL`` as the summary.
     */
    public class SaveFixture extends Sprite {
        private var _fails:int = 0;

        private function report(cond:Boolean, name:String):void {
            trace("HFXFIX: " + (cond ? "PASS" : "FAIL") + " " + name);
            if (!cond) {
                _fails++;
            }
        }

        private static function countKeys(o:Object):int {
            var n:int = 0;
            if (o != null) {
                for (var k:String in o) {
                    n++;
                }
            }
            return n;
        }

        private static function bytesEq(a:ByteArray, b:ByteArray):Boolean {
            if (a == null || b == null || a.length != b.length) {
                return false;
            }
            for (var i:uint = 0; i < a.length; i++) {
                if (a[i] != b[i]) {
                    return false;
                }
            }
            return true;
        }

        /** Index of the first differing byte, or -1 (diagnostic only). */
        private static function firstDiff(a:ByteArray, b:ByteArray):int {
            if (a == null || b == null) {
                return -1;
            }
            var n:uint = a.length < b.length ? a.length : b.length;
            for (var i:uint = 0; i < n; i++) {
                if (a[i] != b[i]) {
                    return int(i);
                }
            }
            return a.length == b.length ? -1 : int(n);
        }

        /** Structural equality of two decoded save graphs. */
        private static function deepEquals(a:Object, b:Object):Boolean {
            if (a === b) {
                return true;
            }
            if (a == null || b == null) {
                return a == b;
            }
            var ta:String = typeof a;
            var tb:String = typeof b;
            if (ta != tb) {
                return false;
            }
            if (ta == "object") {
                var aa:Array = a as Array;
                var ba:Array = b as Array;
                if (aa != null || ba != null) {
                    if (aa == null || ba == null || aa.length != ba.length) {
                        return false;
                    }
                    for (var i:int = 0; i < aa.length; i++) {
                        if (!deepEquals(aa[i], ba[i])) {
                            return false;
                        }
                    }
                    return true;
                }
                var keys:Array = [];
                for (var k:String in a) {
                    keys.push(k);
                }
                if (keys.length != countKeys(b)) {
                    return false;
                }
                for each (var key:String in keys) {
                    if (!(key in b) || !deepEquals(a[key], b[key])) {
                        return false;
                    }
                }
                return true;
            }
            return a == b;
        }

        /**
         * Order-insensitive content fingerprint of a decoded save graph.
         *
         * Used to compare the save across two *processes*: the player does
         * not preserve key order when re-encoding a ``.sol`` (measured: two
         * runs differ in thousands of bytes while holding the same 52 keys),
         * so byte equality is the wrong assertion for cross-run fidelity.
         * Keys are sorted and values are stringified with type tags, then
         * hashed with a 32-bit rolling polynomial hash.
         */
        private static function canon(o:Object, out:Array):void {
            if (o == null) {
                out.push("null;");
                return;
            }
            var t:String = typeof o;
            if (t == "object") {
                var arr:Array = o as Array;
                if (arr != null) {
                    out.push("[");
                    for each (var e:Object in arr) {
                        canon(e, out);
                    }
                    out.push("]");
                    return;
                }
                var keys:Array = [];
                for (var k:String in o) {
                    keys.push(k);
                }
                keys.sort();
                out.push("{");
                for each (var key:String in keys) {
                    out.push(key, "=");
                    canon(o[key], out);
                    out.push(",");
                }
                out.push("}");
                return;
            }
            out.push(t, ":", String(o), ";");
        }

        private static function fingerprint(o:Object):String {
            var parts:Array = [];
            canon(o, parts);
            var s:String = parts.join("");
            // Rolling polynomial hash (base 33), kept inside the exact
            // integer range of AS3 Numbers (h*33 < 2^37 < 2^53).
            var h:Number = 5381;
            for (var i:int = 0; i < s.length; i++) {
                h = (h * 33 + (s.charCodeAt(i) & 0xFFFF)) % 4294967296;
            }
            var hex:String = h.toString(16);
            while (hex.length < 8) {
                hex = "0" + hex;
            }
            return hex;
        }

        public function SaveFixture() {
            try {
                // --- 1. the game's save must be readable (Bug #4) --------
                var opened:SharedObject = HFXBackup.openSave();
                var keys:int = countKeys(opened != null ? opened.data : null);
                report(keys == 52, "openSave keys=" + keys + " expect=52");

                // Discriminating control: the pre-fix localPath must see
                // nothing, otherwise the check above proves nothing.
                var slash:SharedObject = SharedObject.getLocal("heroFighterX", "/");
                trace("HFXFIX: INFO defaultKeys=" + keys
                    + " slashKeys=" + countKeys(slash != null ? slash.data : null));
                // Content fingerprint of the save as loaded: the runner
                // compares it with the next run's, i.e. across the disk
                // round trip (the .sol bytes themselves are not canonical).
                trace("HFXFIX: INFO fingerprint=" + fingerprint(opened.data));

                // --- 2. payload format -----------------------------------
                var payload:ByteArray = HFXFormat.exportPayload(opened.data);
                var magic:String = payload != null && payload.length >= 8
                    ? payload.readUTFBytes(8) : "";
                report(magic == HFXFormat.MAGIC, "payload magic=" + magic);

                // Diagnostic: AMF3 byte stability of this player's codec.
                payload.position = 0;
                var p2:ByteArray = HFXFormat.exportPayload(HFXFormat.importPayload(payload));
                trace("HFXFIX: INFO encodeDecodeIdempotent=" + bytesEq(payload, p2)
                    + " firstDiff=" + firstDiff(payload, p2)
                    + " pLen=" + payload.length
                    + " p2Len=" + (p2 != null ? p2.length : -1));

                // --- 3. export -> import -> applyImport round trip --------
                //
                // Deliberately NOT a no-op round trip: the payload is mutated
                // with a sentinel key first, so the test proves applyImport
                // actually rewrites the save (53 keys), then proves the
                // original save is restored exactly (52 keys, no sentinel,
                // deep value equality against a pre-import snapshot).
                payload.position = 0;
                var snap:Object = HFXFormat.importPayload(payload);
                report(HFXFormat.isGameSave(snap), "real save passes import gate");
                var mutated:Object = HFXFormat.importPayload(payload);
                mutated.__HFX_TEST__ = "sentinel";

                var writeErr:String = HFXBackup.applyImport(mutated);
                var written:SharedObject = HFXBackup.openSave();
                report(writeErr == null
                    && countKeys(written.data) == 53
                    && written.data.__HFX_TEST__ == "sentinel",
                    "applyImport rewrites save (keys="
                    + countKeys(written.data) + " expect=53)");

                var restoreErr:String = HFXBackup.applyImport(snap);
                var restored:SharedObject = HFXBackup.openSave();
                report(restoreErr == null
                    && countKeys(restored.data) == 52
                    && !("__HFX_TEST__" in restored.data)
                    && deepEquals(snap, restored.data),
                    "export/import round trip restores save");

                // --- 4. malformed payload rejected, save untouched --------
                // Both sides are encoded from the SAME in-memory graph, so a
                // byte comparison here is exact (no codec canonicality needed).
                var beforeBad:ByteArray = HFXFormat.exportPayload(restored.data);
                var garbage:ByteArray = new ByteArray();
                garbage.writeUTFBytes("NOTAHFXS");
                var badErr:String = HFXBackup.applyImport(HFXFormat.importPayload(garbage));
                var junk:ByteArray = new ByteArray();
                junk.writeUTFBytes(HFXFormat.MAGIC);
                junk.writeByte(0xFF); junk.writeByte(0xFF); junk.writeByte(0xFF);
                var junkErr:String = HFXBackup.applyImport(HFXFormat.importPayload(junk));
                var afterBad:ByteArray =
                    HFXFormat.exportPayload(HFXBackup.openSave().data);
                report(badErr != null && junkErr != null && bytesEq(beforeBad, afterBad),
                    "malformed import rejected, save untouched"
                    + " (badErr=" + badErr + " junkErr=" + junkErr + ")");

                // --- 5. applyImport's flush must persist the save ---------
                // (the runner re-runs this movie against the flushed .sol
                //  and asserts the fingerprint matches across processes)
                payload.position = 0;
                report(HFXBackup.applyImport(HFXFormat.importPayload(payload)) == null,
                    "applyImport flushes save to disk");

                trace("HFXFIX: " + (_fails == 0 ? "ALL PASS" : "ALL FAIL"));
            } catch (e:Error) {
                trace("HFXFIX: FAIL exception " + e.message);
                trace("HFXFIX: ALL FAIL");
            }
        }
    }
}
