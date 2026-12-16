package hfxbackup {
    import flash.display.Sprite;
    import flash.events.Event;
    import flash.events.MouseEvent;
    import flash.events.IOErrorEvent;
    import flash.filesystem.File;
    import flash.filesystem.FileMode;
    import flash.filesystem.FileStream;
    import flash.net.SharedObject;
    import flash.text.TextField;
    import flash.text.TextFieldAutoSize;
    import flash.text.TextFormat;
    import flash.utils.ByteArray;

    import HeroFighterX_fla.MainTimeline;

    /**
     * In-game save backup panel for Hero Fighter X (Route A).
     *
     * The ABC patch rewrites the game's MainTimeline.onEnterFrame trait to
     * point at HFXBackup.tick and adds an onEnterFrame_orig alias trait
     * that keeps the original body reachable. tick() therefore runs once
     * per frame as the game's own ENTER_FRAME handler.
     *
     * Save format:  "HFXSAVE1" magic + AMF3-encoded SharedObject data
     * (SharedObject.getLocal("heroFighterX").data), written via the
     * AIR File.browseForSave / FileStream API.
     */
    public class HFXBackup extends Sprite {
        private static const SO_NAME:String = "heroFighterX";
        private static const EXPORT_NAME:String = "HeroFighterX_save.hfxsave";

        // ------------------------------------------------------------------
        // Save object access
        //
        // Deliberately called WITHOUT a localPath argument, exactly like the
        // game's own SharedObject.getLocal("heroFighterX"): the default
        // localPath is the SWF's directory, which is where the game's save
        // lives. Passing "/" instead resolves to a *different* object rooted
        // at the localPath root — export would then serialise an empty save
        // and import would write a file the game never reads. Measured under
        // Ruffle against a real 3594-byte save: default localPath loads all
        // 52 keys, "/" loads 0.
        // ------------------------------------------------------------------

        /** The game's own save object (same key/localPath as the game). */
        public static function openSave():SharedObject {
            return SharedObject.getLocal(SO_NAME);
        }

        /**
         * Replace the save's entire contents with ``data`` and flush it to
         * disk. Returns null on success, or a user-facing error message.
         *
         * Split out of onPicked() so the write path can be tested without
         * the AIR file browser.
         */
        public static function applyImport(data:Object):String {
            if (data == null) {
                return "Not a valid HFX save file";
            }
            var so:SharedObject = openSave();
            if (so == null || so.data == null) {
                return "Save storage unavailable";
            }
            // Full replace: drop current keys, copy imported keys, flush.
            var keys:Array = [];
            var k:String;
            for (k in so.data) {
                keys.push(k);
            }
            for each (k in keys) {
                delete so.data[k];
            }
            for (k in data) {
                so.data[k] = data[k];
            }
            so.flush();
            return null;
        }

        // ------------------------------------------------------------------
        // Hook entry — invoked by the game as its onEnterFrame(e:Event).
        // ------------------------------------------------------------------
        public static function tick(e:Event):void {
            var tl:MainTimeline = null;
            try {
                tl = e.currentTarget as MainTimeline;
            } catch (err:Error) {
                tl = null;
            }
            // Run the game's original handler first. If it throws, keep
            // the error, still maintain our overlay, then rethrow: the game
            // sees exactly the exception it would without the hook, while a
            // game-side error can never freeze the overlay.
            var origError:Error = null;
            if (tl != null) {
                try {
                    tl.onEnterFrame_orig(e);
                } catch (origErr:Error) {
                    origError = origErr;
                }
            }
            try {
                if (tl != null) {
                    // DIAG: guaranteed-visible debug line, built directly
                    // from tick() so it does not depend on update()/layer.
                    _tickN++;
                    if (_dbgField == null) {
                        try {
                            _dbgField = new TextField();
                            _dbgField.multiline = true;
                            _dbgField.wordWrap = true;
                            _dbgField.background = true;
                            _dbgField.backgroundColor = 0x000000;
                            _dbgField.alpha = 0.88;
                            _dbgField.selectable = false;
                            _dbgField.mouseEnabled = false;
                            _dbgField.width = 1272;
                            _dbgField.height = 100;
                            _dbgField.defaultTextFormat = new TextFormat(
                                null, 14, 0x33FF77, true);
                            _dbgField.textColor = 0x33FF77;
                        } catch (ce:Error) {
                            _lastErr = "mkDbg:" + ce.errorID;
                        }
                    }
                    if (_dbgField != null && _dbgField.parent != tl) {
                        try {
                            tl.addChild(_dbgField);
                        } catch (ae:Error) {
                            _lastErr = "addDbg:" + ae.errorID;
                        }
                    }
                    var frameErr:String = "";
                    try {
                        // Cross-script trampoline on purpose: tick executes
                        // with the GAME's scope chain (the game dispatches us
                        // as its own onEnterFrame), so a same-script reference
                        // to update() compiles to a raw slot read that fails
                        // once grafted (see HFXEntry). The cross-script call
                        // compiles to a chain-walking getlex, which also
                        // triggers the feature's lazy script initialisation.
                        HFXEntry.frame(tl);
                    } catch (fe:Error) {
                        frameErr = fe.errorID + ":" + fe.message;
                        _lastErr = "frame:" + frameErr;
                    }
                    try {
                        if (_dbgField != null && _dbgField.parent == tl) {
                            _dbgField.x = 4;
                            _dbgField.y = 4;
                            if (tl.numChildren > 1) {
                                tl.setChildIndex(_dbgField, tl.numChildren - 1);
                            }
                            _dbgField.text =
                                "t=" + _tickN +
                                " u=" + _updN +
                                " c=" + _ctorN +
                                " page=" + gs(function():* { return tl.page; }) +
                                " opt=" + gs(function():* { return tl.c_options; }) +
                                " sw=" + gs(function():* { return tl.stageW; }) +
                                " sh=" + gs(function():* { return tl.stageH; }) +
                                " n=" + gs(function():* { return tl.numChildren; }) +
                                " idx=" + ((_layer != null && _layer.parent == tl)
                                    ? gs(function():* { return tl.getChildIndex(_layer); })
                                    : "-") +
                                " vis=" + (_layer == null ? "-" : String(_layer.visible)) +
                                "\nferr=" + frameErr + " err=" + _lastErr;
                        }
                    } catch (te:Error) {
                        _lastErr = "txt:" + te.errorID;
                    }
                }
            } catch (err:Error) {
                // The overlay must never break the game loop.
                _lastErr = "tick:" + err.errorID + ":" + err.message;
            }
            if (origError != null) {
                throw origError;
            }
        }

        private static var _layer:HFXBackup = null;
        private static var _tickN:int = 0;
        private static var _dbgField:TextField = null;
        private static var _updN:int = 0;
        private static var _ctorN:int = 0;
        private static var _lastErr:String = "";

        /** Safe String() of a getter: returns "!<errorID>" instead of throwing. */
        private static function gs(f:Function):String {
            var r:String = "?";
            try {
                r = String(f());
            } catch (e:Error) {
                r = "!" + e.errorID;
            }
            return r;
        }

        // ------------------------------------------------------------------
        // Debug log (temporary diagnostics; writes
        // <appStorage>/hfx_debug.txt, readable via `adb root`).
        // dbg() must never throw.
        // ------------------------------------------------------------------
        private static var _dbgN:int = 0;
        private static var _dbgLast:String = "";

        public static function dbg(msg:String):void {
            _dbgN++;
        }

        public static function update(tl:MainTimeline):void {
            _updN++;
            try {
                var show:Boolean = (tl.page == tl.c_options);
                if (_layer == null) {
                    _layer = new HFXBackup(tl);
                    // DIAG: click-through so game navigation still works.
                    _layer.mouseEnabled = false;
                    _layer.mouseChildren = false;
                    _ctorN++;
                }
                // The game may remove or re-order children while drawing pages;
                // re-assert our layer when needed.
                if (_layer.parent != tl) {
                    tl.addChild(_layer);
                }
                if (tl.getChildIndex(_layer) != tl.numChildren - 1) {
                    tl.setChildIndex(_layer, tl.numChildren - 1);
                }
                _layer.visible = true; // DIAG: always visible
                _layer.relayout();
                _layer.diag("page=" + String(tl.page) +
                    " opt=" + String(tl.c_options) +
                    " show=" + show +
                    " n=" + tl.numChildren +
                    " sw=" + String(tl.stageW) +
                    " sh=" + String(tl.stageH) +
                    " idx=" + tl.getChildIndex(_layer));
            } catch (e:Error) {
                _lastErr = "upd:" + e.errorID + ":" + e.message;
            }
        }

        // ------------------------------------------------------------------
        // Instance state / UI
        // ------------------------------------------------------------------
        private var _tl:MainTimeline;
        private var _sw:Number = 0;
        private var _sh:Number = 0;

        private var _panel:Sprite;
        private var _exportBtn:Sprite;
        private var _importBtn:Sprite;
        private var _exportLabel:TextField;
        private var _importLabel:TextField;
        private var _status:TextField;

        private var _pending:ByteArray = null;
        private var _browse:File = null;

        public function HFXBackup(tl:MainTimeline) {
            _tl = tl;
            build();
            relayout();
        }

        private function build():void {
            _panel = new Sprite();
            addChild(_panel);

            _exportBtn = makeButton(0x2563EB, "EXPORT", onExport);
            _importBtn = makeButton(0x16A34A, "IMPORT", onImport);
            _exportLabel = _exportBtn.getChildAt(0) as TextField;
            _importLabel = _importBtn.getChildAt(0) as TextField;

            _status = new TextField();
            _status.defaultTextFormat = new TextFormat("Arial", 18, 0xFDE68A, false);
            _status.textColor = 0xFDE68A;
            _status.mouseEnabled = false;
            _status.selectable = false;
            _status.multiline = true;
            _status.wordWrap = true;
            _status.text = "Backup: export / import your save";
            _panel.addChild(_status);
        }

        private function makeButton(color:uint, label:String, handler:Function):Sprite {
            var b:Sprite = new Sprite();
            b.graphics.beginFill(color, 1);
            b.graphics.drawRoundRect(0, 0, 100, 56, 12, 12);
            b.graphics.endFill();
            var t:TextField = new TextField();
            t.defaultTextFormat = new TextFormat("Arial", 22, 0xFFFFFF, true);
            t.textColor = 0xFFFFFF;
            t.text = label;
            t.autoSize = TextFieldAutoSize.CENTER;
            t.mouseEnabled = false;
            t.selectable = false;
            b.addChild(t);
            b.addEventListener(MouseEvent.CLICK, handler);
            _panel.addChild(b);
            return b;
        }

        /** Size the overlay for the game's current design dimensions. */
        public function relayout():void {
            var sw:Number = _tl.stageW;
            var sh:Number = _tl.stageH;
            if (!(sw > 0) || !(sh > 0)) {
                if (stage != null) {
                    sw = stage.stageWidth;
                    sh = stage.stageHeight;
                }
            }
            if (!(sw > 0) || !(sh > 0) || (sw == _sw && sh == _sh)) {
                return;
            }
            _sw = sw;
            _sh = sh;

            var fs:int = int(Math.max(16, Math.min(40, sw * 0.036)));
            var pad:Number = Math.max(8, sw * 0.018);
            var pw:Number = Math.min(sw * 0.94, fs * 24);
            var bh:Number = fs * 2.1;
            var gap:Number = pad;
            var ph:Number = pad + bh + gap + fs * 3.6 + pad;

            _panel.x = (sw - pw) / 2;
            _panel.y = sh - ph - sh * 0.012;

            _panel.graphics.clear();
            _panel.graphics.beginFill(0x101828, 0.92);
            _panel.graphics.drawRoundRect(0, 0, pw, ph, 14, 14);
            _panel.graphics.endFill();

            var bw:Number = (pw - pad * 3) / 2;
            layoutButton(_exportBtn, _exportLabel, pad, pad, bw, bh, fs);
            layoutButton(_importBtn, _importLabel, pad * 2 + bw, pad, bw, bh, fs);

            _status.defaultTextFormat = new TextFormat(
                "Arial", int(fs * 0.78), 0xFDE68A, false);
            _status.width = pw - pad * 2;
            _status.x = pad;
            _status.y = pad + bh + gap;
            _status.height = fs * 3.4;
        }

        private function layoutButton(
            b:Sprite, label:TextField,
            x:Number, y:Number, w:Number, h:Number, fs:int
        ):void {
            b.x = x;
            b.y = y;
            b.graphics.clear();
            b.graphics.beginFill(b == _exportBtn ? 0x2563EB : 0x16A34A, 1);
            b.graphics.drawRoundRect(0, 0, w, h, 12, 12);
            b.graphics.endFill();
            label.defaultTextFormat = new TextFormat(
                "Arial", int(fs * 0.95), 0xFFFFFF, true);
            label.textColor = 0xFFFFFF;
            label.x = (w - label.width) / 2;
            label.y = (h - label.height) / 2;
        }

        // ------------------------------------------------------------------
        // Status
        // ------------------------------------------------------------------
        public function diag(s:String):void {
            if (_status != null) {
                _status.text = s;
                _status.width = _sw > 0 ? _sw - 40 : 1200;
            }
        }

        private function setStatus(s:String):void {
            if (_status != null) {
                _status.text = truncate(s, 52);
            }
        }

        private function failMsg(what:String, err:Error):String {
            var msg:String = err != null && err.message != null ? err.message : "error";
            return what + " failed: " + msg;
        }

        private function truncate(s:String, n:int):String {
            if (s == null) {
                return "";
            }
            if (s.length <= n) {
                return s;
            }
            return s.substring(0, n - 3) + "...";
        }

        // ------------------------------------------------------------------
        // Export
        // ------------------------------------------------------------------
        private function onExport(e:MouseEvent):void {
            try {
                var so:SharedObject = openSave();
                if (so == null || so.data == null) {
                    setStatus("No save data found");
                    return;
                }
                var ba:ByteArray = HFXFormat.exportPayload(so.data);
                _pending = ba;

                cleanupBrowse();
                var start:File =
                    File.applicationStorageDirectory.resolvePath(EXPORT_NAME);
                _browse = start;
                start.addEventListener(Event.SELECT, onSaved);
                start.addEventListener(Event.CANCEL, onCancelled);
                start.addEventListener(IOErrorEvent.IO_ERROR, onIOError);
                start.browseForSave("Export save");
                setStatus("Choose save location...");
            } catch (err:Error) {
                _pending = null;
                setStatus(failMsg("Export", err));
            }
        }

        private function onSaved(e:Event):void {
            var f:File = e.target as File;
            cleanupBrowse();
            try {
                if (_pending == null || f == null) {
                    setStatus("Export cancelled");
                    return;
                }
                var fs:FileStream = new FileStream();
                fs.open(f, FileMode.WRITE);
                fs.writeBytes(_pending);
                fs.close();
                _pending = null;
                setStatus("Saved: " + truncate(f.name, 34));
            } catch (err:Error) {
                setStatus(failMsg("Save", err));
            }
        }

        // ------------------------------------------------------------------
        // Import
        // ------------------------------------------------------------------
        private function onImport(e:MouseEvent):void {
            try {
                cleanupBrowse();
                var start:File = File.applicationStorageDirectory;
                _browse = start;
                start.addEventListener(Event.SELECT, onPicked);
                start.addEventListener(Event.CANCEL, onCancelled);
                start.addEventListener(IOErrorEvent.IO_ERROR, onIOError);
                start.browseForOpen("Import save");
                setStatus("Choose a save file...");
            } catch (err:Error) {
                setStatus(failMsg("Import", err));
            }
        }

        private function onPicked(e:Event):void {
            var f:File = e.target as File;
            cleanupBrowse();
            try {
                var fs:FileStream = new FileStream();
                fs.open(f, FileMode.READ);
                var ba:ByteArray = new ByteArray();
                fs.readBytes(ba);
                fs.close();

                var data:Object = HFXFormat.importPayload(ba);
                var err:String = applyImport(data);
                if (err != null) {
                    setStatus(err);
                    return;
                }
                setStatus("Imported! Restart the game.");
            } catch (err:Error) {
                setStatus(failMsg("Import", err));
            }
        }

        // ------------------------------------------------------------------
        // Browse lifecycle
        // ------------------------------------------------------------------
        private function cleanupBrowse():void {
            if (_browse == null) {
                return;
            }
            _browse.removeEventListener(Event.SELECT, onSaved);
            _browse.removeEventListener(Event.SELECT, onPicked);
            _browse.removeEventListener(Event.CANCEL, onCancelled);
            _browse.removeEventListener(IOErrorEvent.IO_ERROR, onIOError);
            _browse = null;
        }

        private function onCancelled(e:Event):void {
            cleanupBrowse();
            setStatus("Cancelled");
        }

        private function onIOError(e:IOErrorEvent):void {
            cleanupBrowse();
            setStatus("File operation failed");
        }
    }
}
