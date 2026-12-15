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
     *   3. export -> import -> ``applyImport`` round trip: accepted, still
     *      52 keys, and the restored save is *semantically* identical to the
     *      original (deep value comparison).
     *   4. ``applyImport`` of a malformed payload is rejected with an error
     *      and leaves the save byte-identical (both sides encoded from the
     *      same in-memory graph, so the comparison is exact).
     *   5. the flush behind ``applyImport`` persists the save -- the runner
     *      diffs the resulting ``.sol`` across two runs (disk fidelity).
     *
     * AMF3 is not byte-canonical in this player (encode(decode(x)) != x by a
     * few bytes), so semantic comparison is used for cross-graph checks and
     * the byte differences are traced as INFO rather than asserted.
     *
     * Emits ``HFXFIX: PASS|FAIL|INFO <name>`` per check.
     */
    public class SaveFixture extends Sprite {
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

        public function SaveFixture() {
            try {
                // --- 1. the game's save must be readable (Bug #4) --------
                var opened:SharedObject = HFXBackup.openSave();
                var keys:int = countKeys(opened != null ? opened.data : null);
                trace("HFXFIX: " + (keys == 52 ? "PASS" : "FAIL")
                    + " openSave keys=" + keys + " expect=52");

                // Discriminating control: the pre-fix localPath must see
                // nothing, otherwise the check above proves nothing.
                var slash:SharedObject = SharedObject.getLocal("heroFighterX", "/");
                trace("HFXFIX: INFO defaultKeys=" + keys
                    + " slashKeys=" + countKeys(slash != null ? slash.data : null));

                // --- 2. payload format -----------------------------------
                var payload:ByteArray = HFXFormat.exportPayload(opened.data);
                var magic:String = payload != null && payload.length >= 8
                    ? payload.readUTFBytes(8) : "";
                trace("HFXFIX: " + (magic == HFXFormat.MAGIC ? "PASS" : "FAIL")
                    + " payload magic=" + magic);

                // Diagnostic: AMF3 byte stability of this player's codec.
                payload.position = 0;
                var p2:ByteArray = HFXFormat.exportPayload(HFXFormat.importPayload(payload));
                trace("HFXFIX: INFO encodeDecodeIdempotent=" + bytesEq(payload, p2)
                    + " firstDiff=" + firstDiff(payload, p2)
                    + " pLen=" + payload.length
                    + " p2Len=" + (p2 != null ? p2.length : -1));

                // --- 3. export -> import -> applyImport round trip --------
                payload.position = 0;
                var err:String = HFXBackup.applyImport(HFXFormat.importPayload(payload));
                var again:SharedObject = HFXBackup.openSave();
                trace("HFXFIX: " + (err == null && countKeys(again.data) == 52
                    && deepEquals(opened.data, again.data) ? "PASS" : "FAIL")
                    + " export/import round trip restores save");

                // --- 4. malformed payload rejected, save untouched --------
                // Both sides are encoded from the SAME in-memory graph, so a
                // byte comparison here is exact (no codec canonicality needed).
                var beforeBad:ByteArray = HFXFormat.exportPayload(again.data);
                var garbage:ByteArray = new ByteArray();
                garbage.writeUTFBytes("NOTAHFXS");
                var badErr:String = HFXBackup.applyImport(HFXFormat.importPayload(garbage));
                var afterBad:ByteArray =
                    HFXFormat.exportPayload(HFXBackup.openSave().data);
                trace("HFXFIX: " + (badErr != null && bytesEq(beforeBad, afterBad)
                    ? "PASS" : "FAIL") + " malformed import rejected, save untouched");

                // --- 5. applyImport's flush must persist the save ---------
                // (the runner diffs the resulting .sol across two runs)
                payload.position = 0;
                trace("HFXFIX: " + (HFXBackup.applyImport(HFXFormat.importPayload(payload)) == null
                    ? "PASS" : "FAIL") + " applyImport flushes save to disk");

                trace("HFXFIX: DONE");
            } catch (e:Error) {
                trace("HFXFIX: FAIL exception " + e.message);
            }
        }
    }
}
