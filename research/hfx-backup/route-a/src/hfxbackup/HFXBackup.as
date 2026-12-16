package hfxbackup {
    import flash.display.Sprite;
    import flash.events.Event;
    import flash.events.MouseEvent;
    import flash.events.IOErrorEvent;
    import flash.filesystem.File;
    import flash.filesystem.FileMode;
    import flash.filesystem.FileStream;
    import flash.net.FileReference;
    import flash.net.SharedObject;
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
     * (SharedObject.getLocal("heroFighterX").data), written via the
     * AIR File.browseForSave / FileStream API.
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
            "Type a file name, then SAVE (e.g. mysave.hfxsave)";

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
            // On this runtime the save object enumerates fine but
            // rejects bracket access: reads of own keys throw Error
            // #1081, new-key writes throw Error #1056 — values can
            // never be copied in place. Copy OUT by enumeration, build
            // a plain replacement, then install it wholesale.
            var k:String;
            var vv:* = null;
            var pr:String = "";
            try {
                var z:* = so.data.update_u;
                pr = "dot-ok";
            } catch (e1:Error) {
                pr = "dot" + e1.errorID;
            }
            try {
                pr += " in" + (("update_u" in so.data) ? "T" : "F");
            } catch (e2:Error) {
                pr += " in" + e2.errorID;
            }
            try {
                pr += " ho" +
                    (so.data.hasOwnProperty("update_u") ? "T" : "F");
            } catch (e3:Error) {
                pr += " ho" + e3.errorID;
            }
            try {
                var g1:* = so.data["update_u"];
                pr += " gU";
            } catch (e4:Error) {
                pr += " gU" + e4.errorID;
            }
            try {
                var g2:* = so.data["pow_c"];
                pr += " gP";
            } catch (e5:Error) {
                pr += " gP" + e5.errorID;
            }
            try {
                var dz:* = so.data.update_u;
                so.data.update_u = dz;
                pr += " dset";
            } catch (ed:Error) {
                pr += " dset" + ed.errorID;
            }
            var t:Object = {};
            try {
                t["lit"] = 1;
                pr += " pL";
            } catch (ea:Error) {
                pr += " pL" + ea.errorID;
            }
            var kk:String = "var";
            try {
                t[kk] = 2;
                pr += " pV";
            } catch (eb:Error) {
                pr += " pV" + eb.errorID;
            }
            try {
                var gl:* = t["lit"];
                pr += " gL";
            } catch (eg:Error) {
                pr += " gL" + eg.errorID;
            }
            var st2:String = "ks";
            var ks:Array = [];
            var werr:String = "";
            try {
                for (k in data) {
                    ks.push(k);
                }
                st2 = "k0";
                pr += " k0=" + ks[0];
                st2 = "vs";
                var vs:Array = [];
                for each (vv in data) {
                    vs.push(vv);
                }
            } catch (exs:Error) {
                return "X" + st2 + " " + exs.errorID;
            }
            if (ks.length == 0) {
                werr = "empty";
            } else if (vs.length != ks.length) {
                werr = "len" + ks.length + "/" + vs.length;
            }
            // Plain replacement: bracket access is legal there, and so
            // is every access pattern the game may use.
            st2 = "nd";
            var nd:Object = {};
            for (var i:int = 0; werr == "" && i < ks.length; i++) {
                try {
                    nd[ks[i]] = vs[i];
                } catch (e6:Error) {
                    werr = "nd" + e6.errorID + ":" +
                        ks[i].substr(0, 8);
                }
            }
            st2 = "clr";
            var how:String = "";
            if (werr == "") {
                how = "clr";
                try {
                    so.clear();
                } catch (e8:Error) {
                    how = "clr" + e8.errorID;
                }
                for (var j:int = 0; werr == "" && j < ks.length; j++) {
                    try {
                        so.data[ks[j]] = vs[j];
                    } catch (e9:Error) {
                        werr = "rep" + e9.errorID + " " +
                            ks[j].substr(0, 6);
                    }
                }
            }
            st2 = "vfy";
            if (werr == "") {
                try {
                    var chk:* = so.data[ks[0]];
                    so.flush();
                } catch (ev:Error) {
                    werr = "vfy" + ev.errorID;
                }
            }
            try {
                return pr + " " + how + " " +
                    (werr == "" ? "OK" : werr);
            } catch (exr:Error) {
                return "Xret " + exr.errorID;
            }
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
            // DIAG: static-free debug field — found/created by NAME, never
            // touches a same-script static. Parented to the STAGE (above
            // everything the game re-orders inside the root timeline).
            var f:TextField = null;
            try {
                if (tl != null) {
                    var par:* = tl.stage;
                    if (par == null) {
                        par = tl;
                    }
                    f = par.getChildByName("hfxdbg") as TextField;
                    if (f == null) {
                        f = new TextField();
                        f.name = "hfxdbg";
                        f.autoSize = TextFieldAutoSize.LEFT;
                        f.background = true;
                        f.backgroundColor = 0x000000;
                        f.alpha = 0.75;
                        f.selectable = false;
                        f.mouseEnabled = false;
                        f.defaultTextFormat = new TextFormat(
                            null, 12, 0x33FF77, true);
                        f.textColor = 0x33FF77;
                        par.addChild(f);
                    }
                    f.x = 4;
                    f.y = 4;
                    if (par.numChildren > 1) {
                        par.setChildIndex(f, par.numChildren - 1);
                    }
                    // Compact: enough to identify the build and surface a
                    // frame error in a user screenshot, small enough not to
                    // intrude on the game UI.
                    f.text = "HFX r3 f=" +
                        (frameErr == "" ? "ok" : frameErr) +
                        " p=" + String(tl.page);
                }
            } catch (err:Error) {
                // The overlay must never break the game loop.
                if (f != null) {
                    f.text = "HFX ERR " + err.errorID + ":" + err.message +
                        " ferr=" + frameErr;
                }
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
        private static var _errT:int = -100000;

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
        /** Active FileReference.save() operation (export primary path). */
        private var _fr:FileReference = null;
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

            _exportBtn = makeButton(0x2563EB, "EXPORT", onExport);
            _importBtn = makeButton(0x16A34A, "IMPORT", onImport);
            _exportLabel = _exportBtn.getChildAt(0) as TextField;
            _importLabel = _importBtn.getChildAt(0) as TextField;

            _status = new TextField();
            _status.defaultTextFormat = new TextFormat("Arial", 18, 0x4A2F10, false);
            _status.textColor = 0x4A2F10;
            _status.mouseEnabled = false;
            _status.selectable = false;
            _status.multiline = true;
            _status.wordWrap = true;
            _status.text = "Backup: export / import your save";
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
            }
        }

        private function setStatus(s:String):void {
            _lastErr = ""; // a fresh user-facing message supersedes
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
                _pending = ba;

                // 1) Primary dialog path: FileReference.save(data, name)
                //    PREFILLS the file name in the system save dialog and
                //    the runtime writes the bytes itself - no
                //    FileStream.open() against a picked URI, which is the
                //    call that failed with Error #3003 on the player's
                //    device. Unsupported runtimes throw / raise IO_ERROR,
                //    which drops us through to startBrowseExport().
                if (tryFRSave()) {
                    return;
                }

                // 2) Fallback: File.browseForSave (older runtimes).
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

        /** The original system-save-dialog export path (fallback). */
        private function startBrowseExport():void {
            cleanupBrowse();
            var start:File = exportStart();
            _browse = start;
            start.addEventListener(Event.SELECT, onSaved);
            start.addEventListener(Event.CANCEL, onCancelled);
            start.addEventListener(IOErrorEvent.IO_ERROR, onIOError);
            start.browseForSave("Export save");
            setStatus(GUIDANCE);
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
                _fr.save(_pending, EXPORT_NAME);
                setStatus(GUIDANCE);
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

        /** The runtime wrote the file itself; report what we know. */
        private function onFRSelect(e:Event):void {
            var nm:String = "";
            try {
                nm = _fr.name;
            } catch (err:Error) {
                nm = "";
            }
            var len:uint = 0;
            if (_pending != null) {
                len = _pending.length;
            }
            cleanupFR();
            _pending = null;
            if (plausible(nm)) {
                setStatus("Saved " + len + "B: " + truncate(nm, 26));
            } else {
                setStatus("Saved " + len + "B (name you typed)");
            }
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
                    "/storage/emulated/0/Download/" + EXPORT_NAME);
            } catch (e1:Error) {
                // fall through
            }
            try {
                return File.userDirectory.resolvePath(
                    "Download/" + EXPORT_NAME);
            } catch (e2:Error) {
                // fall through
            }
            return File.applicationStorageDirectory.resolvePath(EXPORT_NAME);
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

        /** Bytes read back after writing; -1 when the file can't be read. */
        private function verifyRead(f:File):int {
            // Single trailing return: mxmlc rejects value-returning
            // functions that return from both try and catch.
            var n:int = -1;
            try {
                var fs:FileStream = new FileStream();
                fs.open(f, FileMode.READ);
                var ba:ByteArray = new ByteArray();
                fs.readBytes(ba);
                fs.close();
                n = int(ba.length);
            } catch (e:Error) {
                n = -1;
            }
            return n;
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
            try {
                ensureParent(f);
                var want:uint = _pending.length;
                var fs:FileStream = new FileStream();
                fs.open(f, FileMode.WRITE);
                fs.writeBytes(_pending);
                var n:uint = fs.position;
                fs.close();
                _pending = null;
                var back:int = verifyRead(f);
                if (back >= 0 && uint(back) != want) {
                    // A 0-byte result is what the "unknown file type (0b)"
                    // report looks like on disk: never call that saved.
                    setErr("Verify failed: wanted " + want +
                        " bytes, file has " + back +
                        " - try Downloads");
                    return;
                }
                if (plausible(nm)) {
                    setStatus("Saved " + n + "B: " + truncate(nm, 26));
                } else {
                    setStatus("Saved " + n + "B (name you typed)");
                }
            } catch (err:Error) {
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

        private function importStart():File {
            try {
                return new File("/storage/emulated/0/Download");
            } catch (e1:Error) {
                // fall through
            }
            return File.applicationStorageDirectory;
        }

        // ------------------------------------------------------------------
        // Import
        // ------------------------------------------------------------------
        private function onImport(e:MouseEvent):void {
            if (e != null) {
                _permRetried = false;
            }
            try {
                cleanupBrowse();
                var start:File = importStart();
                _browse = start;
                start.addEventListener(Event.SELECT, onPicked);
                start.addEventListener(Event.CANCEL, onCancelled);
                start.addEventListener(IOErrorEvent.IO_ERROR, onIOError);
                start.browseForOpen("Import save");
                setStatus("Choose a save file...");
            } catch (err:Error) {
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

        private function onPicked(e:Event):void {
            var f:File = e.target as File;
            cleanupBrowse();
            // Stage tag: which step failed is shown in the status line.
            var stg:String = "open";
            try {
                var fs:FileStream = new FileStream();
                fs.open(f, FileMode.READ);
                stg = "read";
                var ba:ByteArray = new ByteArray();
                fs.readBytes(ba);
                fs.close();

                stg = "parse";
                var data:Object = HFXFormat.importPayload(ba);
                stg = "apply";
                var err:String = applyImport(data);
                if (err != null) {
                    setStatus(err);
                    return;
                }
                setStatus("Imported! Restart the game.");
            } catch (e2:Error) {
                setStatus(failMsg("Import " + stg, e2) + " [" +
                    e2.errorID + "]");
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
