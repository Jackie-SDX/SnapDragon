package flash.filesystem {
    import flash.errors.IOError;
    import flash.events.Event;
    import flash.events.EventDispatcher;
    import flash.events.IOErrorEvent;
    import flash.utils.ByteArray;

    /**
     * EXTERNAL stub of the AIR File class — compiled into stub.swc and
     * linked via -external-library-path so no definition is ever emitted
     * into the patched ABC (the real AIR runtime class is used at runtime).
     * Signatures match the official AIR reference (airsdk.dev).
     */
    public class File extends EventDispatcher {
        private var _path:String;

        public function File(path:String = null) {
            super();
            _path = path == null ? "" : path;
        }

        public static var testStorage:File = null;
        public static function get applicationStorageDirectory():File {
            return testStorage;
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
            delete testFiles[_path];
        }

        public function resolvePath(path:String):File {
            return new File(_path + (_path.length > 0 ? "/" : "") + path);
        }

        public function browseForSave(title:String):void {
        }

        public function browseForOpen(title:String, typeFilter:Array = null):void {
            if (testSelect) {
                dispatchEvent(new Event(Event.SELECT));
            }
        }

        // ------------------------------------------------------------------
        // FileReference members (AIR's File extends FileReference). The
        // import fallback uses load()/data for Storage-Access-Framework
        // documents, whose content:// URI FileStream cannot open (#3003).
        // ------------------------------------------------------------------
        private var _data:ByteArray = null;

        public function load():void {
            if (testLoadMode == "throw") {
                throw new IOError("load() refused by test hook");
            }
            if (testLoadMode == "hang") {
                return; // no event ever: exercises the import watchdog
            }
            if (testLoadMode == "ioerror") {
                dispatchEvent(new IOErrorEvent(IOErrorEvent.IO_ERROR));
                return;
            }
            _data = testPayload;
            dispatchEvent(new Event(Event.COMPLETE));
        }

        public function get data():ByteArray {
            return _data;
        }

        // ------------------------------------------------------------------
        // TEST-HARNESS HOOKS. This class is an *external* stub in the real
        // APK build, so nothing below ever ships; it only executes inside
        // the Ruffle test movies to simulate device file behaviour.
        // Defaults keep the old inert stub semantics for existing tests.
        // ------------------------------------------------------------------
        /** browseForOpen immediately dispatches SELECT (user picked us). */
        public static var testSelect:Boolean = false;
        /** When non-zero, FileStream.open throws an IOError (e.g. #3003). */
        public static var testOpenError:int = 0;
        /** Bytes served by FileStream.readBytes and by load()/data. */
        public static var testPayload:ByteArray = null;
        /** "complete" (default) | "ioerror" | "hang" | "throw". */
        public static var testLoadMode:String = "complete";
        /** In-memory paths/bytes used by export verification tests. */
        public static var testFiles:Object = {};
        /** Simulate a runtime that creates a zero-byte output on write. */
        public static var testWriteZero:Boolean = false;

        public static function get permissionStatus():String {
            return null;
        }

        public function requestPermission():void {
        }

        public function get exists():Boolean {
            return testFiles[_path] !== undefined;
        }

        public function get name():String {
            var i:int = _path.lastIndexOf("/");
            return i >= 0 ? _path.substring(i + 1) : _path;
        }

        public function get nativePath():String {
            return _path;
        }

        public function get url():String {
            return _path;
        }
    }
}
