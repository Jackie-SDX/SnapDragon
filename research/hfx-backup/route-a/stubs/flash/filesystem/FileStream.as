package flash.filesystem {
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
        }

        public function openAsync(file:File, fileMode:String):void {
        }

        public function readBytes(bytes:ByteArray, offset:uint = 0, length:uint = 0):void {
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
