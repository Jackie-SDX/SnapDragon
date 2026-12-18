package flash.net {
    import flash.errors.IOError;
    import flash.events.Event;
    import flash.events.EventDispatcher;
    import flash.events.IOErrorEvent;
    import flash.utils.ByteArray;

    /**
     * EXTERNAL stub of AIR's FileReference for the Route A compiler and the
     * Ruffle behaviour harness. The APK links against the real runtime class;
     * only the test movies execute the hooks below.
     */
    public class FileReference extends EventDispatcher {
        private var _data:ByteArray = null;

        public function FileReference() {
            super();
        }

        public function browse(typeFilter:Array = null):Boolean {
            if (testBrowseMode == "throw") {
                throw new IOError("browse() refused by test hook");
            }
            if (testBrowseMode == "false") {
                return false;
            }
            if (testSelect) {
                dispatchEvent(new Event(Event.SELECT));
            }
            return true;
        }

        public function load():void {
            if (testLoadMode == "throw") {
                throw new IOError("load() refused by test hook");
            }
            if (testLoadMode == "hang") {
                return;
            }
            if (testLoadMode == "ioerror") {
                dispatchEvent(new IOErrorEvent(IOErrorEvent.IO_ERROR));
                return;
            }
            _data = testPayload;
            dispatchEvent(new Event(Event.COMPLETE));
        }

        public function save(data:*, defaultFileName:String = null):void {
            // The export tests exercise the older File.browseForSave fallback.
            throw new IOError("FileReference.save disabled by test hook");
        }

        public function get data():ByteArray {
            return _data;
        }

        public function get name():String {
            return testName;
        }

        // TEST-HARNESS HOOKS — never shipped in the APK.
        public static var testSelect:Boolean = false;
        public static var testPayload:ByteArray = null;
        /** "complete" (default) | "ioerror" | "hang" | "throw". */
        public static var testLoadMode:String = "complete";
        /** "open" (default) | "false" | "throw". */
        public static var testBrowseMode:String = "open";
        public static var testName:String = "selected.hfxsave";
    }
}
