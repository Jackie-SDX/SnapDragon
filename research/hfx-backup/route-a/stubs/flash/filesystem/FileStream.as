package flash.filesystem {
    import flash.errors.IOError;
    import flash.events.EventDispatcher;
    import flash.utils.ByteArray;

    /**
     * EXTERNAL stub of the AIR FileStream class (see File.as).
     */
    public class FileStream extends EventDispatcher {
        public function FileStream() {
            super();
        }

        public function open(file:File, fileMode:String):void {
            // Test hook: simulate a device-side open failure (AIR Error
            // #3003 on a Storage-Access-Framework document, for example).
            if (File.testOpenError != 0) {
                throw new IOError("File or directory does not exist (test " +
                    "hook, stands in for device Error #" +
                    File.testOpenError + ")");
            }
        }

        public function openAsync(file:File, fileMode:String):void {
        }

        public function readBytes(bytes:ByteArray, offset:uint = 0, length:uint = 0):void {
            // Test hook: serve the picked document's bytes.
            if (File.testPayload != null) {
                File.testPayload.position = 0;
                bytes.writeBytes(File.testPayload);
                bytes.position = 0;
            }
        }

        public function writeBytes(bytes:ByteArray, offset:uint = 0, length:uint = 0):void {
        }

        public function writeUTFBytes(value:String):void {
        }

        public function readUTFBytes(length:uint):String {
            return null;
        }

        public function close():void {
        }

        public function get bytesAvailable():uint {
            return 0;
        }

        public function get position():uint {
            return 0;
        }

        public function set position(value:uint):void {
        }
    }
}
