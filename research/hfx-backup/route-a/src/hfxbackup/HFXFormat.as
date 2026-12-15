package hfxbackup {
    import flash.net.ObjectEncoding;
    import flash.utils.ByteArray;

    /**
     * Pure save-file format logic — no AIR / UI dependencies, so it can be
     * unit-tested headlessly (see tests/hfx_format_test.as, run under
     * Ruffle) and reused by HFXBackup's export/import handlers.
     *
     * Format:  "HFXSAVE1" (8 bytes) + AMF3-encoded object graph
     * (normally SharedObject.getLocal("heroFighterX","/").data).
     */
    public class HFXFormat {
        public static const MAGIC:String = "HFXSAVE1";

        /** Encode save data into a full .hfxsave payload. */
        public static function exportPayload(data:Object):ByteArray {
            var ba:ByteArray = new ByteArray();
            ba.objectEncoding = ObjectEncoding.AMF3;
            ba.writeUTFBytes(MAGIC);
            ba.writeObject(data);
            ba.position = 0;
            return ba;
        }

        /**
         * Decode a .hfxsave payload. Returns null when the bytes are not a
         * valid HFX save (bad magic, truncated, or a payload whose root is
         * not an object). Throws Error only for unreadable input.
         */
        public static function importPayload(ba:ByteArray):Object {
            if (ba == null || ba.length < 8) {
                return null;
            }
            ba.position = 0;
            if (ba.readUTFBytes(8) != MAGIC) {
                return null;
            }
            var data:*;
            try {
                data = ba.readObject();
            } catch (err:Error) {
                return null;
            }
            if (data == null || data is Array || data is String ||
                data is Number || data is int || data is uint ||
                data is Boolean) {
                return null;
            }
            return data;
        }
    }
}
