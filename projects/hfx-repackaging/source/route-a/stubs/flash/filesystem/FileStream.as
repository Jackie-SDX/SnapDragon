package flash.filesystem {
    import flash.errors.IOError;
    import flash.events.EventDispatcher;
    import flash.utils.ByteArray;

    /**
     * EXTERNAL stub of the AIR FileStream class (see File.as).
     * Test hooks model real byte writes/reads without shipping any stub code.
     */
    public class FileStream extends EventDispatcher {
        private var _file:File = null;
        private var _position:uint = 0;

        public static var testAnswers:int = 0;
        public static var testDenyAnswer:Boolean = false;
        public function FileStream() {
            super();
        }

        public function open(file:File, fileMode:String):void {
            // Test hook: simulate a device-side open failure (AIR Error
            // #3003 on a Storage-Access-Framework document, for example).
            if (File.testOpenError != 0 &&
                file.nativePath.indexOf("/files/hfx-restart/") < 0) {
                throw new IOError("File or directory does not exist (test " +
                    "hook, stands in for device Error #" +
                    File.testOpenError + ")");
            }
            if (fileMode == FileMode.WRITE && file.name == "request") {
                if (testDenyAnswer) throw new IOError("read only");
                testAnswers++;
            }
            _file = file;
            _position = 0;
        }

        public function openAsync(file:File, fileMode:String):void {
            open(file, fileMode);
        }

        public function readBytes(bytes:ByteArray, offset:uint = 0, length:uint = 0):void {
            // Prefer bytes written into the in-memory filesystem, then retain
            // the original picked-document hook used by import tests.
            var source:ByteArray = File.testPayload;
            if (_file != null &&
                File.testFiles[_file.nativePath] !== undefined) {
                source = File.testFiles[_file.nativePath] as ByteArray;
            }
            if (source != null) {
                var start:uint = offset > source.length ? source.length : offset;
                var count:uint = length;
                if (count == 0 || count > source.length - start) {
                    count = source.length - start;
                }
                source.position = 0;
                bytes.writeBytes(source, start, count);
                bytes.position = 0;
                _position = start + count;
            }
        }

        public function writeBytes(bytes:ByteArray, offset:uint = 0, length:uint = 0):void {
            var out:ByteArray = new ByteArray();
            if (!File.testWriteZero) {
                out.writeBytes(bytes, offset, length);
            }
            if (_file != null) {
                File.testFiles[_file.nativePath] = out;
            }
            _position = out.length;
        }

        public function writeUTFBytes(value:String):void {
            var out:ByteArray = new ByteArray();
            out.writeUTFBytes(value);
            out.position = 0;
            writeBytes(out);
        }

        public function readUTFBytes(length:uint):String {
            var out:ByteArray = new ByteArray();
            readBytes(out, 0, length);
            return out.readUTFBytes(out.length);
        }

        public function close():void {
        }

        public function get bytesAvailable():uint {
            if (_file == null ||
                File.testFiles[_file.nativePath] === undefined) {
                return 0;
            }
            var data:ByteArray = File.testFiles[_file.nativePath] as ByteArray;
            return _position < data.length ? data.length - _position : 0;
        }

        public function get position():uint {
            return _position;
        }

        public function set position(value:uint):void {
            _position = value;
        }
    }
}
