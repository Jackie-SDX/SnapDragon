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
     *      keys on the identical store, which is reported alongside as the
     *      discriminating control.
     *   2. ``exportPayload`` -> ``importPayload`` -> ``applyImport`` round
     *      trip: the save re-encodes to the same bytes and the payload
     *      carries the documented ``HFXSAVE1`` magic.
     *   3. ``applyImport`` of a malformed payload is rejected with an error
     *      and leaves the save untouched (the import path cannot corrupt a
     *      save).
     *   4. the flush behind ``applyImport`` rewrites the on-disk ``.sol``
     *      byte-identically, which the runner compares across two runs
     *      (disk fidelity).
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

        public function SaveFixture() {
            try {
                // --- 1. the game's save must be readable (Bug #4) --------
                var opened:SharedObject = HFXBackup.openSave();
                var keys:int = countKeys(opened != null ? opened.data : null);
                trace("HFXFIX: " + (keys == 52 ? "PASS" : "FAIL")
                    + " openSave keys=" + keys + " expect=52");

                // Discriminating control: the pre-fix localPath. It must see
                // nothing, otherwise the check above proves nothing.
                var slash:SharedObject = SharedObject.getLocal("heroFighterX", "/");
                trace("HFXFIX: INFO defaultKeys=" + keys
                    + " slashKeys=" + countKeys(slash != null ? slash.data : null));

                // --- 2. payload round trip --------------------------------
                var payload:ByteArray = HFXFormat.exportPayload(opened.data);
                var magic:String = payload != null && payload.length >= 8
                    ? payload.readUTFBytes(8) : "";
                trace("HFXFIX: " + (magic == HFXFormat.MAGIC ? "PASS" : "FAIL")
                    + " payload magic=" + magic);

                var err:String = HFXBackup.applyImport(HFXFormat.importPayload(payload));
                var again:SharedObject = HFXBackup.openSave();
                var rePayload:ByteArray = HFXFormat.exportPayload(again.data);
                trace("HFXFIX: " + (err == null && bytesEq(payload, rePayload)
                    ? "PASS" : "FAIL") + " export/import round trip");

                // --- 3. malformed payload rejected, save untouched --------
                var garbage:ByteArray = new ByteArray();
                garbage.writeUTFBytes("NOTAHFXS");
                garbage.writeBytes(garbage); // keep it non-empty and junk
                var badErr:String = HFXBackup.applyImport(HFXFormat.importPayload(garbage));
                var untouched:ByteArray = HFXFormat.exportPayload(HFXBackup.openSave().data);
                trace("HFXFIX: " + (badErr != null && bytesEq(payload, untouched)
                    ? "PASS" : "FAIL") + " malformed import rejected, save untouched");

                // --- 4. applyImport's flush must persist the save ---------
                // (the runner diffs the resulting .sol across two runs)
                trace("HFXFIX: " + (HFXBackup.applyImport(HFXFormat.importPayload(payload)) == null
                    ? "PASS" : "FAIL") + " applyImport flushes save to disk");

                trace("HFXFIX: DONE");
            } catch (e:Error) {
                trace("HFXFIX: FAIL exception " + e.message);
            }
        }
    }
}
