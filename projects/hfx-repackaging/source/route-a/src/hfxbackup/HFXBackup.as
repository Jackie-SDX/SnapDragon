package hfxbackup {
    import flash.display.Sprite;
    import flash.events.Event;
    import flash.events.ErrorEvent;
    import flash.events.MouseEvent;
    import flash.events.IOErrorEvent;
    import flash.events.SecurityErrorEvent;
    import flash.filesystem.File;
    import flash.filesystem.FileMode;
    import flash.filesystem.FileStream;
    import flash.net.FileReference;
    import flash.net.SharedObject;
    import flash.net.SharedObjectFlushStatus;
    import flash.text.TextField;
    import flash.text.TextFieldAutoSize;
    import flash.text.TextFormat;
    import flash.utils.ByteArray;
    import flash.utils.getQualifiedClassName;
    import flash.utils.getTimer;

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
     * (SharedObject.getLocal("heroFighterX").data). Export prefers a
     * dialog-free write to the first unused Download/HeroFighterX_save*.hfxsave
     * name (exact read-back verification, never an intentional overwrite)
     * and falls back to FileReference.save / File.browseForSave dialogs.
     */
    public class HFXBackup extends Sprite {
        private static const SO_NAME:String = "heroFighterX";
        private static const EXPORT_NAME:String = "HeroFighterX_save.hfxsave";
        /**
         * Shown the moment a save dialog opens. The dialog can NOT be
         * prefilled (AIR does not pass EXTRA_TITLE and the system dialog
         * opens with its placeholder text), so say exactly what to do.
         */
        private static const GUIDANCE:String =
            "Type a name WITH .hfxsave, then SAVE (e.g. mysave.hfxsave)";
        /**
         * Fixed export target for the dialog-free path: a public folder
         * every file manager shows, with the full name (extension
         * included) decided by us, not by a dialog that can not be
         * prefilled on Android.
         */
        private static const DL_DIR:String = "/storage/emulated/0/Download/";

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
            try {
                var so:SharedObject = openSave();
                if (so != null && so.data != null) {
                    return replaceAndFlush(so.data, data, so.flush);
                }
            } catch (storage:Error) {
                // Storage can be unavailable even after a successful read.
            }
            return "Save storage unavailable";
        }

        // No mutation of nested values. Keeping the old references is enough
        // to restore every original property, including shared references.
        public static function replaceAndFlush(live:Object, data:Object,
                                                flush:Function):String {
            var before:Array = [];
            var next:Array = [];
            var k:String;
            var i:int;
            try {
                for (k in data) {
                    next.push([k, data[k]]);
                }
                if (next.length == 0) {
                    return "Save file has no data";
                }
                for (k in live) {
                    before.push([k, live[k]]);
                }
            } catch (readError:Error) {
                return "Cannot read save data";
            }
            try {
                replaceKeys(live, next);
                if (flush() === SharedObjectFlushStatus.FLUSHED) {
                    return null;
                }
            } catch (writeError:Error) {
                // Fall through to rollback on write or verification errors.
            }
            try {
                replaceKeys(live, before);
                if (flush() === SharedObjectFlushStatus.FLUSHED) {
                    return "Save write failed. Previous save restored.";
                }
            } catch (restoreError:Error) {
                // Never report a successful rollback without confirmation.
            }
            return "Write failed. Check storage and your backup.";
        }

        private static function replaceKeys(live:Object, pairs:Array):void {
            var keys:Array = [];
            var k:String;
            var i:int;
            for (k in live) {
                keys.push(k);
            }
            for (i = 0; i < pairs.length; i++) {
                live[pairs[i][0]] = pairs[i][1];
            }
            for (i = 0; i < keys.length; i++) {
                k = keys[i];
                var keep:Boolean = false;
                for (var j:int = 0; j < pairs.length; j++) {
                    if (k == pairs[j][0]) {
                        keep = true;
                        break;
                    }
                }
                if (!keep) {
                    delete live[k];
                }
            }
            var count:int = 0;
            for (k in live) {
                count++;
            }
            if (count != pairs.length) {
                throw new Error("Key count mismatch");
            }
            for (i = 0; i < pairs.length; i++) {
                if (live[pairs[i][0]] !== pairs[i][1]) {
                    throw new Error("Value mismatch");
                }
            }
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
            // Cross-script trampoline on purpose: tick executes with the
            // GAME's scope chain (the game dispatches us as its own
            // onEnterFrame), so every same-script reference below compiles
            // to a raw slot read that fails until the feature's script is
            // initialised (see HFXEntry). This call therefore runs FIRST —
            // before any same-script reference — and its chain-walking
            // getlex triggers the feature's lazy script initialisation.
            var frameErr:String = "";
            try {
                HFXEntry.frame(tl);
            } catch (fe:Error) {
                frameErr = fe.errorID + ":" + fe.message;
            }
            // No permanent on-screen readout: the old top-left "HFX …
            // f=ok p=…" debug field was development scaffolding and is gone
            // for good. A frame error is still reported, but through the
            // Options panel's own transient status line (setErr), so the
            // game screen stays completely clean.
            if (frameErr != "") {
                setErr("frame " + frameErr);
            }
            if (origError != null) {
                throw origError;
            }
        }

        private static var _layer:HFXBackup = null;
        private static var _tickN:int = 0;
        private static var _updN:int = 0;
        private static var _ctorN:int = 0;
        private static var _lastErr:String = "";
        private static var _errT:int = -100000;

        /** Watchdog for the asynchronous document-load import fallback. */
        private static var _loadStarted:int = -1;
        private static const LOAD_TIMEOUT_MS:int = 20000;
        /** Transient status messages clear themselves after this long. */
        private static const STATUS_HOLD_MS:int = 8000;

        /**
         * Record a diagnostic error and show it in the status line for a
         * few seconds (``update`` expires it).
         */
        private static function setErr(msg:String):void {
            _lastErr = msg;
            _errT = getTimer();
            if (_layer != null) {
                _layer.diag(msg);
            }
        }

        // Overlay visibility gate: the game paints the Options page a beat
        // AFTER ``page`` flips to c_options, so showing the layer the same
        // frame pops it over a black screen (the "flash of black" from the
        // bug report). Wait out that transition, then fade in.
        /**
         * Visibility gate in ms after the Options page appears: the game
         * paints its menu a beat after ``page`` flips (measured 300-700 ms),
         * and showing our layer earlier pops it over a black screen. Tests
         * set this to 0 to assert visibility synchronously.
         */
        public static var gateMs:int = 500;
        /** Test-only injection seam; null in the APK means AIR FileReference. */
        public static var importReferenceFactory:Function = null;
        private static var _readyAt:int = 0;
        private static var _menuReady:Boolean = false;
        private static var _fadeN:int = 0;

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
            // Import fallback watchdog: a document load that never answers
            // must not leave the panel saying "Reading save..." forever.
            if (_layer != null && _loadStarted >= 0 &&
                getTimer() - _loadStarted > LOAD_TIMEOUT_MS) {
                _layer.onPickedTimeout();
            }
            try {
                var show:Boolean = (tl.page == tl.c_options);
                // Parent the overlay to the STAGE, not the root timeline:
                // the game re-orders/adds its own children inside the root
                // AFTER our tick each frame, which permanently buries a
                // timeline-level layer under full-screen page content. The
                // stage's child list is never touched by the game.
                var par:* = tl.stage;
                if (par == null) {
                    par = tl;
                }
                if (!show) {
                    // Lazy install: nothing is added to the stage until the
                    // Options page is actually reached; once built, the
                    // instance is kept (hidden) across pages.
                    if (_layer != null) {
                        _layer.visible = false;
                        _layer.mouseEnabled = false;
                        _layer.mouseChildren = false;
                        _readyAt = 0;
                        _menuReady = false;
                        _fadeN = 0;
                    }
                    return;
                }
                if (_layer == null) {
                    _layer = new HFXBackup(tl);
                    _ctorN++;
                }
                if (_layer.parent != par) {
                    par.addChild(_layer);
                }
                if (par.getChildIndex(_layer) != par.numChildren - 1) {
                    par.setChildIndex(_layer, par.numChildren - 1);
                }

                var now:int = getTimer();
                if (_readyAt == 0) {
                    _readyAt = now;
                }
                // Wait out the game's paint delay, then fade in over
                // 8 frames. Sampling the stage with BitmapData.draw()
                // instead was tried and rejected: a synchronous full-stage
                // raster inside ENTER_FRAME stalls the AIR renderer after
                // an activity resume (frozen screen, overlay never
                // repainted).
                if (!_menuReady && now - _readyAt >= gateMs) {
                    _menuReady = true;
                }
                if (_menuReady && _fadeN < 8) {
                    _fadeN++;
                }

                var vis:Boolean = _menuReady;
                _layer.visible = vis;
                _layer.alpha = vis ? Number(_fadeN) / 8 : 0;
                _layer.mouseEnabled = vis;
                _layer.mouseChildren = vis;
                _layer.relayout();
                if (_lastErr != "" && now - _errT < 5000) {
                    _layer.diag(_lastErr);
                }
                _layer.expireStatus(now);
            } catch (e:Error) {
                setErr("upd:" + e.errorID + ":" + e.message);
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
        /** Selected document being browsed/loaded by FileReference import. */
        private var _picked:FileReference = null;
        private var _restarting:Boolean = false;
        private static const MAX_IMPORT:uint = 1024 * 1024;
        private var _restartStart:int;
        private static const ANDROID_ID:String = "air.com.martialstudio.herofighterx1";
        /** When the current transient status text was shown (getTimer ms). */
        private var _statusT:int = 0;
        /** Active FileReference.save() operation (export primary path). */
        private var _fr:FileReference = null;
        /** Error id of the last direct-to-Downloads write (0 = none). */
        private var _directErr:int = 0;
        /** Collision-free file name selected for the current export. */
        private var _directName:String = EXPORT_NAME;
        /** Save-picker re-open attempts for the current EXPORT click. */
        private var _retryN:int = 0;

        public function HFXBackup(tl:MainTimeline) {
            _tl = tl;
            build();
            relayout();
        }

        private function build():void {
            _panel = new Sprite();
            addChild(_panel);

            _exportBtn = makeButton(0x2563EB, "EXPORT SAVE", onExport);
            _importBtn = makeButton(0x16A34A, "IMPORT SAVE", onImport);
            _exportLabel = _exportBtn.getChildAt(0) as TextField;
            _importLabel = _importBtn.getChildAt(0) as TextField;

            _status = new TextField();
            _status.defaultTextFormat = new TextFormat("Arial", 18, 0x4A2F10, false);
            _status.textColor = 0x4A2F10;
            _status.mouseEnabled = false;
            _status.selectable = false;
            _status.multiline = true;
            _status.wordWrap = true;
            // No static caption under the buttons: the panel is just the
            // two buttons. The line below them is reserved for transient
            // feedback (saved / imported / what went wrong) and clears
            // itself again after a few seconds.
            _status.text = "";
            addChild(_status);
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

        /**
         * Size the overlay for the game's current design dimensions.
         *
         * Layout measured against the real Options page (parchment
         * 0.13..0.96 sh, header 0..0.12 sh, rows 0.21..0.77 sh, footer
         * buttons 0.84..0.92 sh, ad banner outside the stage): all of the
         * game's own content is centred, leaving BOTH side columns empty.
         * Dock the backup controls in the empty LEFT column so nothing in
         * the real menu is ever covered.
         */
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

            var fs:int = int(Math.max(14, Math.min(30, sh * 0.034)));
            var pad:Number = sh * 0.014;
            var x0:Number = sw * 0.030;
            var pw:Number = sw * 0.250;
            var bh:Number = sh * 0.085;
            var gap:Number = sh * 0.030;

            _panel.x = x0;
            _panel.y = sh * 0.210;
            _panel.graphics.clear();

            layoutButton(_exportBtn, _exportLabel, 0, 0, pw, bh, fs);
            layoutButton(_importBtn, _importLabel, 0, bh + gap, pw, bh, fs);

            _status.defaultTextFormat = new TextFormat(
                "Arial", int(fs * 0.82), 0x4A2F10, false);
            _status.textColor = 0x4A2F10;
            _status.width = pw;
            _status.x = x0;
            _status.y = sh * 0.210 + bh * 2 + gap + sh * 0.028;
            _status.height = sh * 0.20;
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
            label.text = label.text; // reflow with the new format
            label.x = (w - label.width) / 2;
            label.y = (h - label.height) / 2;
        }

        // ------------------------------------------------------------------
        // Status
        // ------------------------------------------------------------------
        public function diag(s:String):void {
            if (_status != null) {
                _status.text = s;
                _statusT = getTimer();
            }
        }

        private function setStatus(s:String):void {
            _lastErr = ""; // a fresh user-facing message supersedes
            if (_status != null) {
                _status.text = truncate(s, 52);
                _statusT = getTimer();
            }
        }

        /**
         * Clear a transient status message once it has been read. Never
         * clears while a system dialog or a document load is still in
         * flight — the player still needs that guidance.
         */
        public function expireStatus(now:int):void {
            if (_restarting) {
                // Android owns the countdown. Never resubmit a timed-out request.
                if (now - _restartStart >= 15000) {
                    _restarting = false;
                    setStatus("Save imported. Please restart manually. R13-T");
                }
                return;
            }
            if (_status == null || _status.text == "" || _statusT == 0) {
                return;
            }
            if (_browse != null || _fr != null || _picked != null) {
                return;
            }
            if (now - _statusT >= STATUS_HOLD_MS) {
                _status.text = "";
                _statusT = 0;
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
        // Filesystem permission (AIR v51 PermissionError #3800)
        // ------------------------------------------------------------------
        private static var _permAction:String = null;
        private static var _permRetried:Boolean = false;
        private static var _permSt:String = "?";
        private var _permFile:File = null;

        private function fsPermStatus():String {
            var st:String = "n/a";
            try {
                st = String(File.permissionStatus);
            } catch (e:Error) {
                st = "n/a";
            }
            return st;
        }

        /**
         * AIR v51 throws PermissionError #3800 ("This call requires ...")
         * from browseForSave/browseForOpen until the runtime filesystem
         * permission is granted. Ask for it, then re-run ``action`` on the
         * permissionStatus event.
         */
        private function requestFsPermission(action:String):void {
            _permAction = action;
            try {
                if (_permFile == null) {
                    _permFile = new File();
                    // PermissionEvent.PERMISSION_STATUS == "permissionStatus";
                    // status property read dynamically (AIR-only class).
                    _permFile.addEventListener(
                        "permissionStatus", onFsPermission);
                }
                _permFile.requestPermission();
                setStatus("Allow storage access, then retry...");
            } catch (err:Error) {
                _permAction = null;
                setErr("PERM err=" + err.errorID + ":" + err.message);
                setStatus("Permission error: " + err.message);
            }
        }

        private function onFsPermission(e:Event):void {
            var st:String = "?";
            try {
                st = String(e["status"]);
            } catch (err:Error) {
                st = "?" + err.errorID;
            }
            _permSt = st;
            var act:String = _permAction;
            _permAction = null;
            // Retry unconditionally: when the user grants, the browse now
            // succeeds; when they deny, the browse throws #3800 again and
            // the retry guard below turns that into a clear error instead
            // of looping the request dialog.
            _permRetried = true;
            if (act == "export") {
                onExport(null);
            } else if (act == "import") {
                onImport(null);
            }
        }

        // ------------------------------------------------------------------
        // Export
        // ------------------------------------------------------------------
        private function onExport(e:MouseEvent):void {
            if (_restarting || _loadStarted >= 0) {
                return;
            }
            if (e != null) {
                // A fresh click gets one permission request; retries that
                // follow the permission event pass null and must not.
                _permRetried = false;
                _retryN = 0;
            }
            try {
                var so:SharedObject = openSave();
                if (so == null || so.data == null) {
                    setStatus("No save data found");
                    return;
                }
                var ba:ByteArray = HFXFormat.exportPayload(so.data);
                if (ba == null || ba.length == 0) {
                    _pending = null;
                    setStatus("Export refused: save data is empty");
                    return;
                }
                _pending = ba;

                // 1) Dialog-free primary: choose the first unused name in
                //    Download (save, save-2, save-3 ...), write it, then
                //    read back and compare EVERY byte. Existing backups are
                //    never intentionally truncated, and a zero/short/corrupt
                //    result is deleted and never reported as saved. Scoped
                //    storage may refuse the raw path; that falls through to
                //    the dialog fallbacks with the same full name/extension.
                var direct:int = tryDirectWrite();
                if (direct > 0) {
                    _pending = null;
                    setStatus("Saved " + direct + "B: Download/" +
                        _directName);
                    return;
                }

                // 2) FileReference.save(data, name): the runtime writes
                //    the bytes itself after the system dialog - no
                //    FileStream.open() against a picked URI (the call
                //    that failed with Error #3003 on the player's
                //    device). Unsupported runtimes throw / raise
                //    IO_ERROR, which drops us through to 3).
                if (tryFRSave()) {
                    return;
                }

                // 3) Fallback: File.browseForSave (older runtimes).
                startBrowseExport();
            } catch (err:Error) {
                _pending = null;
                if (err.errorID == 3800 && !_permRetried) {
                    // PermissionError: AIR v51 filesystem permission gate.
                    requestFsPermission("export");
                    return;
                }
                if (err.errorID == 3800) {
                    setErr("Export: storage permission denied (3800 st=" +
                        _permSt + ") - allow it in Android Settings");
                    return;
                }
                setErr(failMsg("Export", err) + " [" + err.errorID + "]");
            }
        }

        /**
         * Guidance line for the dialog fallbacks, annotated with why the
         * dialog-free path was refused (``_directErr``) so a device-side
         * failure is diagnosable from a screenshot of the status line.
         */
        private function guideStatus():void {
            if (_directErr != 0) {
                setStatus(GUIDANCE + " [direct e" + _directErr + "]");
            } else {
                setStatus(GUIDANCE);
            }
        }

        /** The original system-save-dialog export path (fallback). */
        private function startBrowseExport():void {
            cleanupBrowse();
            var start:File = exportStart();
            _browse = start;
            start.addEventListener(Event.SELECT, onSaved);
            start.addEventListener(Event.CANCEL, onCancelled);
            start.addEventListener(IOErrorEvent.IO_ERROR, onIOError);
            start.browseForSave("Export save");
            guideStatus();
        }

        // ------------------------------------------------------------------
        // FileReference.save() export
        // ------------------------------------------------------------------

        /**
         * Start a FileReference.save() with EXPORT_NAME as the default
         * file name. Returns false when the runtime does not support save()
         * here (throws synchronously), so the caller can fall back.
         */
        private function tryFRSave():Boolean {
            // Single trailing return: mxmlc rejects value-returning
            // functions that return from both try and catch.
            var ok:Boolean = false;
            try {
                cleanupFR();
                _fr = new FileReference();
                _fr.addEventListener(Event.SELECT, onFRSelect);
                _fr.addEventListener(Event.CANCEL, onFRCancel);
                _fr.addEventListener(IOErrorEvent.IO_ERROR, onFRIOError);
                _fr.save(_pending, _directName);
                guideStatus();
                ok = true;
            } catch (e:Error) {
                cleanupFR();
                ok = false;
            }
            return ok;
        }

        /**
         * A picked document's reported name on Android is often the
         * provider's row id ("1", "2"), not the file name - only trust it
         * when it could plausibly be one.
         */
        private function plausible(nm:String):Boolean {
            if (nm == null || nm.length < 5) {
                return false;
            }
            return nm.indexOf(".") > 0;
        }

        /**
         * The dialog flow finished. Verify the bytes on disk before
         * claiming a size: quoting ``_pending.length`` here is what made
         * a 0-byte export report "Saved".
         */
        private function onFRSelect(e:Event):void {
            var nm:String = "";
            try {
                nm = _fr.name;
            } catch (err:Error) {
                nm = "";
            }
            var back:int = verifyDownload();
            cleanupFR();
            _pending = null;
            if (back > 0) {
                setStatus("Saved " + back + "B: Download/" + _directName);
                return;
            }
            // FileReference.save() does not expose a portable handle to a
            // document chosen in another provider. Never turn an unreadable
            // result (including a possible 0-byte file) into a success claim.
            setErr("Export could not be verified - use Download/; " +
                "no saved file reported (" + truncate(nm, 18) + ")");
        }

        /** Player closed the dialog without saving. */
        private function onFRCancel(e:Event):void {
            cleanupFR();
            _pending = null;
            setStatus("Export cancelled");
        }

        /** save() failed or is unsupported: drop to File.browseForSave. */
        private function onFRIOError(e:IOErrorEvent):void {
            var why:String = e.text;
            cleanupFR();
            setStatus("Save dialog failed (" + truncate(why, 22) +
                ") - retrying");
            startBrowseExport();
        }

        private function cleanupFR():void {
            if (_fr == null) {
                return;
            }
            try {
                _fr.removeEventListener(Event.SELECT, onFRSelect);
                _fr.removeEventListener(Event.CANCEL, onFRCancel);
                _fr.removeEventListener(IOErrorEvent.IO_ERROR,
                    onFRIOError);
            } catch (e:Error) {
                // best effort
            }
            _fr = null;
        }

        /**
         * Where the save dialog opens. A start path inside a public root the
         * system picker can map (Download) makes it PREFILL the file name;
         * starting from the app-private storage leaves the field empty, the
         * player sees only the hint "Please enter the filename", and saving
         * that way produced files literally named after the hint (and on
         * some devices Error #3003, because the picker hands back a URI for
         * a document it never created).
         */
        private function exportStart():File {
            try {
                return new File(
                    "/storage/emulated/0/Download/" + _directName);
            } catch (e1:Error) {
                // fall through
            }
            try {
                return File.userDirectory.resolvePath(
                    "Download/" + _directName);
            } catch (e2:Error) {
                // fall through
            }
            return File.applicationStorageDirectory.resolvePath(_directName);
        }

        /**
         * File name as the picker reported it. AIR's File.name is derived
         * from a URI mapping that is wrong for several Android providers
         * (it returned "1" for a file called "Please enter the filename"),
         * so decode the document URL first and fall back to File.name.
         */
        private function displayName(f:File):String {
            var s:String = "";
            try {
                var u:String = f.url;
                if (u != null && u.length > 0) {
                    s = decodeURI(u);
                    var i:int = Math.max(s.lastIndexOf("/"),
                        s.lastIndexOf(":"));
                    if (i >= 0) {
                        s = s.substring(i + 1);
                    }
                }
            } catch (e:Error) {
                s = "";
            }
            if (s == null || s.length == 0) {
                try {
                    s = f.name;
                } catch (e2:Error) {
                    s = "";
                }
            }
            return s == null ? "" : s;
        }

        /** Empty / whitespace / the dialog's own hint are not file names. */
        private function usableName(nm:String):Boolean {
            if (nm == null) {
                return false;
            }
            var t:String = nm.replace(/^\s+|\s+$/g, "");
            if (t.length == 0) {
                return false;
            }
            return t.toLowerCase().indexOf("please enter") != 0;
        }

        /** Best effort: some failures are just a missing parent folder. */
        private function ensureParent(f:File):void {
            try {
                var p:File = f.parent;
                if (p != null && !p.exists) {
                    p.createDirectory();
                }
            } catch (e:Error) {
                // the write below reports the real failure if this matters
            }
        }

        /**
         * Read an exported file and compare every byte with _pending.
         * Returns its positive byte length only on an exact match; zero,
         * short, unreadable and corrupt files all return -1.
         */
        private function verifyExport(f:File):int {
            var n:int = -1;
            var ba:ByteArray = null;
            var good:Boolean = false;
            try {
                if (f != null && f.exists && _pending != null &&
                    _pending.length > 0) {
                    var fs:FileStream = new FileStream();
                    fs.open(f, FileMode.READ);
                    ba = new ByteArray();
                    fs.readBytes(ba);
                    fs.close();
                    if (ba.length > 0 && ba.length == _pending.length) {
                        ba.position = 0;
                        _pending.position = 0;
                        good = true;
                        for (var i:uint = 0; i < ba.length; i++) {
                            if (ba.readByte() != _pending.readByte()) {
                                good = false;
                                break;
                            }
                        }
                    }
                }
            } catch (e:Error) {
                good = false;
            }
            if (_pending != null) {
                _pending.position = 0;
            }
            if (good) {
                n = int(ba.length);
            }
            return n;
        }

        /** Verify the exact Download file selected for this export. */
        private function verifyDownload():int {
            var n:int = -1;
            try {
                n = verifyExport(new File(DL_DIR + _directName));
            } catch (e:Error) {
                n = -1;
            }
            return n;
        }

        /** Best effort removal so no half-written file stays behind. */
        private function deleteQuietly(f:File):void {
            try {
                if (f != null && f.exists) {
                    f.deleteFile();
                }
            } catch (e:Error) {
                // best effort - the verify below reports what matters
            }
        }

        /** save, save-2, save-3 ... always with the automatic extension. */
        private function numberedExportName(index:int):String {
            if (index <= 1) {
                return EXPORT_NAME;
            }
            return "HeroFighterX_save-" + index + ".hfxsave";
        }

        /**
         * Write _pending to the first unused Download name and verify every
         * byte. A failed/zero/corrupt output is deleted. Returns the verified
         * byte count, or 0 when no candidate can be written and read back.
         */
        private function tryDirectWrite():int {
            // Single trailing return: mxmlc rejects value-returning
            // functions that return from both try and catch.
            var got:int = 0;
            if (_pending != null && _pending.length > 0) {
                var t:File = null;
                var ok:Boolean = true;
                try {
                    // exists + an immediate second check before WRITE is the
                    // strongest collision protection exposed by AIR File;
                    // unlike desktop create-new, FileMode.WRITE can truncate.
                    for (var index:int = 1; index <= 9999; index++) {
                        _directName = numberedExportName(index);
                        t = new File(DL_DIR + _directName);
                        if (!t.exists) {
                            break;
                        }
                        t = null;
                    }
                    if (t == null || t.exists) {
                        _directErr = 3006;
                        ok = false;
                    }
                } catch (e0:Error) {
                    _directErr = e0.errorID;
                    ok = false;
                }
                if (ok) {
                    try {
                        ensureParent(t);
                        var fs:FileStream = new FileStream();
                        fs.open(t, FileMode.WRITE);
                        fs.writeBytes(_pending);
                        fs.close();
                    } catch (e:Error) {
                        _directErr = e.errorID;
                        deleteQuietly(t);
                        ok = false;
                    }
                }
                if (ok) {
                    got = verifyDownload();
                    if (got <= 0) {
                        deleteQuietly(t);
                        got = 0;
                    }
                }
            }
            return got;
        }

        /** Show the problem and give the player one guided second chance. */
        private function retryExport(msg:String):void {
            setErr(msg);
            if (_retryN >= 1 || _pending == null) {
                return;
            }
            _retryN++;
            onExport(null);
        }

        private function onSaved(e:Event):void {
            var f:File = e.target as File;
            cleanupBrowse();
            if (_pending == null || f == null) {
                setStatus("Export cancelled");
                return;
            }
            var nm:String = displayName(f);
            if (!usableName(nm)) {
                // Blank/placeholder name: writing under it is useless, and
                // on some devices the write fails with Error #3003 ("File
                // or directory does not exist") because no such document
                // was ever created.
                retryExport("Type a name, e.g. " + EXPORT_NAME);
                return;
            }
            var writeStarted:Boolean = false;
            try {
                ensureParent(f);
                var want:uint = _pending.length;
                var fs:FileStream = new FileStream();
                fs.open(f, FileMode.WRITE);
                writeStarted = true;
                fs.writeBytes(_pending);
                fs.close();
                var back:int = verifyExport(f);
                if (back <= 0 || uint(back) != want) {
                    // Never call an unreadable, zero, short or corrupt file
                    // saved. Remove the failed output where AIR permits it.
                    deleteQuietly(f);
                    _pending = null;
                    setErr("Export failed verification; invalid/0-byte " +
                        "output rejected - use Download/");
                    return;
                }
                _pending = null;
                if (plausible(nm)) {
                    setStatus("Saved " + back + "B: " + truncate(nm, 26));
                } else {
                    setStatus("Saved " + back + "B (name you typed)");
                }
            } catch (err:Error) {
                // If open() itself failed, never delete a pre-existing file
                // the user merely selected. Cleanup only our attempted write.
                if (writeStarted) {
                    deleteQuietly(f);
                }
                _pending = null;
                if (err.errorID == 3003 || err.errorID == 3001 ||
                    err.errorID == 3006 || err.errorID == 3008) {
                    // "File or directory does not exist" and friends mean
                    // the chosen location isn't writable from here.
                    setErr("Can't write there (" + err.errorID +
                        ") - pick Downloads, then SAVE");
                    if (_retryN < 1) {
                        _retryN++;
                        onExport(null);
                    }
                    return;
                }
                setErr(failMsg("Save", err) + " [" + err.errorID + "]");
            }
        }

        private function importStart():FileReference {
            // Keep the r10 route that the owner confirmed works from
            // Download/. AIR's Android SAF behavior is provider-dependent:
            // some other directories can be selected but not read. Do not
            // claim universal content:// support; failures explicitly offer
            // the verified Download/ workaround.
            if (importReferenceFactory != null) {
                var injected:FileReference =
                    importReferenceFactory() as FileReference;
                if (injected != null) {
                    return injected;
                }
            }
            return new FileReference();
        }

        // ------------------------------------------------------------------
        // Import
        // ------------------------------------------------------------------
        private function onImport(e:MouseEvent):void {
            if (_restarting || _loadStarted >= 0) {
                return;
            }
            if (e != null) {
                _permRetried = false;
            }
            try {
                cleanupBrowse();
                cleanupPicked();
                var start:FileReference = importStart();
                _picked = start;
                start.addEventListener(Event.SELECT, onPicked);
                start.addEventListener(Event.CANCEL, onCancelled);
                start.addEventListener(Event.COMPLETE, onPickedLoaded);
                start.addEventListener(IOErrorEvent.IO_ERROR,
                    onPickedLoadFailed);
                start.addEventListener(SecurityErrorEvent.SECURITY_ERROR,
                    onPickedLoadFailed);
                setStatus("Choose a save file...");
                if (!start.browse()) {
                    cleanupPicked();
                    setStatus("Import open failed - file picker unavailable");
                }
            } catch (err:Error) {
                cleanupPicked();
                if (err.errorID == 3800 && !_permRetried) {
                    requestFsPermission("import");
                    return;
                }
                if (err.errorID == 3800) {
                    setErr("Import: storage permission denied (3800 st=" +
                        _permSt + ") - allow it in Android Settings");
                    return;
                }
                setErr(failMsg("Import", err) + " [" + err.errorID + "]");
            }
        }

        private function pickedSize():Number {
            try {
                return _picked.size;
            } catch (err:Error) {
            }
            return NaN;
        }

        private function onPicked(e:Event):void {
            if (_picked == null || e.target != _picked || _loadStarted >= 0) {
                return;
            }
            if (pickedSize() > MAX_IMPORT) {
                cleanupPicked();
                setStatus("File too large for an HFX save");
                return;
            }
            // Some providers report zero for unknown sizes. Give load() a
            // chance to return real bytes before treating it as empty.
            try {
                setStatus("Reading save...");
                _loadStarted = getTimer();
                _picked.load();
            } catch (err:Error) {
                if (e.target == _picked) {
                    readFailed(false);
                }
            }
        }

        private function onPickedLoaded(e:Event):void {
            if (_picked == null || e.target != _picked || _loadStarted < 0) {
                return;
            }
            var ba:ByteArray = null;
            var name:String = "";
            try {
                name = _picked.name.toLowerCase();
            } catch (noName:Error) {}
            try {
                ba = _picked.data;
            } catch (noData:Error) {}
            if (ba == null) {
                readFailed(false);
                return;
            }
            cleanupPicked();
            importBytes(ba, name);
        }

        private function readFailed(timeout:Boolean):void {
            var empty:Boolean = pickedSize() == 0;
            cleanupPicked();
            if (empty) {
                setStatus("Invalid save. File is empty or unreadable.");
            } else {
                setStatus(timeout ? "Import timed out. Try a local copy." :
                    "Import read failed. Try a local copy.");
            }
        }

        private function onPickedLoadFailed(e:ErrorEvent):void {
            if (_picked != null && e.target == _picked) {
                readFailed(false);
            }
        }

        public function onPickedTimeout():void {
            if (_picked != null && _loadStarted >= 0) {
                readFailed(true);
            }
        }

        private function cleanupPicked():void {
            _loadStarted = -1;
            if (_picked == null) {
                return;
            }
            try {
                _picked.removeEventListener(Event.SELECT, onPicked);
                _picked.removeEventListener(Event.CANCEL, onCancelled);
                _picked.removeEventListener(Event.COMPLETE, onPickedLoaded);
                _picked.removeEventListener(IOErrorEvent.IO_ERROR,
                    onPickedLoadFailed);
                _picked.removeEventListener(
                    SecurityErrorEvent.SECURITY_ERROR, onPickedLoadFailed);
            } catch (e:Error) {
                // best effort
            }
            _picked = null;
        }

        /**
         * Shared tail of every import path: decode (either container),
         * replace the live save, report. A rejected payload never touches
         * the current save.
         */
        private function importBytes(ba:ByteArray, name:String):void {
            if (ba.length == 0) {
                setStatus("Invalid save. File is empty (0 bytes).");
                return;
            }
            if (ba.length > MAX_IMPORT) {
                setStatus("File too large for an HFX save");
                return;
            }
            var data:Object;
            try {
                data = HFXFormat.importAny(ba);
                if (!HFXFormat.isGameSave(data)) {
                    var header:Boolean = ba.length >= 2 &&
                        ((ba[0] == 0 && ba[1] == 191) ||
                         (ba[0] == 72 && ba[1] == 70 && ba[2] == 88));
                    var named:Boolean = name.slice(-4) == ".sol" ||
                        name.slice(-8) == ".hfxsave";
                    var pdf:Boolean = ba.length >= 5 && ba[0] == 37 &&
                        ba[1] == 80 && ba[2] == 68 && ba[3] == 70 && ba[4] == 45;
                    setStatus(!pdf && (header || named) ?
                        "Invalid or damaged HFX save." :
                        "Not an HFX save. Choose .sol or .hfxsave.");
                    return;
                }
            } catch (parseError:Error) {
                setStatus("Invalid or damaged HFX save.");
                return;
            }
            // Older max saves used all 40 storage rows as the act count.
            // LoadGamePlay iterates 0..act_reached over eight option lists.
            // Only normalize this decoded copy. Never modify the source file.
            if (data.act_reached > 7) {
                data.act_reached = 7;
            }
            var err:String = applyImport(data);
            if (err != null) {
                setStatus(err);
                return;
            }
            _restarting = true;
            _restartStart = getTimer();
            setStatus("Save imported! Restarting in 1 second...");
            var problem:String = requestRestart();
            if (problem != null) {
                _restarting = false;
                setStatus("Save imported. Please restart manually. " + problem);
            }
        }

        // Keep the profile-specific data root reported by AIR. Older Android
        // runtimes also expose the package under the /data/data alias.
        private function requestRestart():String {
            var suffix:String = "/files/hfx-restart/";
            var pkg:String = "/" + ANDROID_ID + "/";
            var roots:Array = ["/data/data/" + ANDROID_ID + suffix];
            try {
                var path:String = File.applicationStorageDirectory.nativePath + "/";
                var end:int = path.indexOf(pkg);
                if (end >= 0 && path.indexOf("/data/") == 0) {
                    var dir:String = path.substring(0, end + pkg.length - 1) + suffix;
                    if (dir != roots[0]) {
                        roots.unshift(dir);
                    }
                }
            } catch (missingPath:Error) {}
            var ticket:ByteArray = new ByteArray();
            for (var i:int = 0; i < roots.length; i++) {
                var input:FileStream = null;
                try {
                    input = new FileStream();
                    input.open(new File(roots[i] + "ready"), FileMode.READ);
                    if (input.bytesAvailable != 36) {
                        continue;
                    }
                    ticket.length = 0;
                    input.readBytes(ticket, 0, 36);
                    if (ticket.length != 36) {
                        continue;
                    }
                } catch (readError:Error) {
                    continue;
                } finally {
                    try {
                        if (input != null) input.close();
                    } catch (closeError:Error) {}
                }
                // The answer contains only Android's random session ticket.
                // Neither save contents nor the selected URI cross this bridge.
                var output:FileStream = null;
                try {
                    output = new FileStream();
                    output.open(new File(roots[i] + "request"), FileMode.WRITE);
                    output.writeBytes(ticket, 0, 36);
                    output.close();
                    return null;
                } catch (writeError:Error) {
                    try {
                        if (output != null) output.close();
                    } catch (ignored:Error) {}
                    return "R13-W";
                }
            }
            return "R13-A";
        }

        // ------------------------------------------------------------------
        // Browse lifecycle
        // ------------------------------------------------------------------
        private function cleanupBrowse():void {
            if (_browse == null) {
                return;
            }
            _browse.removeEventListener(Event.SELECT, onSaved);
            _browse.removeEventListener(Event.CANCEL, onCancelled);
            _browse.removeEventListener(IOErrorEvent.IO_ERROR, onIOError);
            _browse = null;
        }

        private function onCancelled(e:Event):void {
            cleanupBrowse();
            cleanupPicked();
            setStatus("Cancelled");
        }

        private function onIOError(e:IOErrorEvent):void {
            cleanupBrowse();
            setStatus("File operation failed");
        }
    }
}
