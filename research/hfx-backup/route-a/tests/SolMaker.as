package {
    import flash.net.ObjectEncoding;
    import flash.utils.ByteArray;

    /**
     * Test-only builder for a raw .sol (SharedObject) container, used to
     * exercise the importer's second accepted format. Layout matches the
     * editor's decode_sol and real game saves:
     *   00 BF | uint32 length | "TCSO" | 00 04 | 4 reserved zero bytes |
     *   uint16 name length | LSO name | 00 00 00 03, then per element
     *   U29 (byteLength<<1|1) | name | AMF3 value | 0x00 separator.
     */
    public class SolMaker {
        /** Minimal big-endian U29 writer (test names are < 2^21 bytes). */
        private static function writeU29(b:ByteArray, v:int):void {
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

        public static function make(
            o:Object, name:String = "heroFighterX"
        ):ByteArray {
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
    }
}
