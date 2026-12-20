package flash.net {
    import flash.errors.IOError;
    import flash.events.Event;
    import flash.events.IOErrorEvent;
    import flash.utils.ByteArray;

    /** FileReference subclass used only by HookTest's injection factory. */
    public class TestFileReference extends FileReference {
        private var _testData:ByteArray = null;

        public function TestFileReference() {
            super();
        }

        override public function browse(typeFilter:Array = null):Boolean {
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

        override public function load():void {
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
            _testData = testPayload;
            dispatchEvent(new Event(Event.COMPLETE));
        }

        override public function get data():ByteArray {
            return _testData;
        }

        public static var testSize:Number = 128;

        override public function get size():Number {
            return testSize;
        }

        override public function get name():String {
            return testName;
        }

        public static var testSelect:Boolean = false;
        public static var testPayload:ByteArray = null;
        /** "complete" (default) | "ioerror" | "hang" | "throw". */
        public static var testLoadMode:String = "complete";
        /** "open" (default) | "false" | "throw". */
        public static var testBrowseMode:String = "open";
        public static var testName:String = "selected.hfxsave";
    }
}
