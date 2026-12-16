package flash.filesystem {
    import flash.events.EventDispatcher;

    /**
     * EXTERNAL stub of the AIR File class — compiled into stub.swc and
     * linked via -external-library-path so no definition is ever emitted
     * into the patched ABC (the real AIR runtime class is used at runtime).
     * Signatures match the official AIR reference (airsdk.dev).
     */
    public class File extends EventDispatcher {
        public function File(path:String = null) {
            super();
        }

        public static function get applicationStorageDirectory():File {
            return null;
        }

        public static function get userDirectory():File {
            return null;
        }

        public function get parent():File {
            return null;
        }

        public function createDirectory():void {
        }

        public function deleteFile():void {
        }

        public function resolvePath(path:String):File {
            return null;
        }

        public function browseForSave(title:String):void {
        }

        public function browseForOpen(title:String, typeFilter:Array = null):void {
        }

        public static function get permissionStatus():String {
            return null;
        }

        public function requestPermission():void {
        }

        public function get exists():Boolean {
            return false;
        }

        public function get name():String {
            return null;
        }

        public function get nativePath():String {
            return null;
        }

        public function get url():String {
            return null;
        }
    }
}
