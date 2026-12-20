package {
    import flash.display.Sprite;
    import flash.events.Event;
    import flash.events.MouseEvent;
    import flash.filesystem.File;
    import flash.filesystem.FileStream;
    import flash.net.FileReference;
    import flash.net.TestFileReference;
    import flash.text.TextField;
    import flash.utils.ByteArray;

    import HeroFighterX_fla.MainTimeline;
    import hfxbackup.HFXBackup;
    import hfxbackup.HFXFormat;

    /**
     * Behavioural test of the ENTER_FRAME hook contract, run under Ruffle
     * against the *stub* MainTimeline (same public members as the game's).
     *
     * Contract under test (the ABC patch wires the game's onEnterFrame
     * trait to HFXBackup.tick, which runs the original handler, then
     * maintains the overlay, then rethrows any game-side error unchanged):
     *   1. lazy install on the first frame where page == c_options
     *   2. exactly one overlay instance across frames
     *   3. visibility tracks page == c_options
     *   4. overlay re-added if the game removes it
     *   5. overlay kept on top when the game adds children
     *   6. tick never throws for a non-MainTimeline currentTarget
     *   7. AIR-file failures are contained and reported in the status line
     *
     * Emits "HOOKT: PASS|FAIL <name>" per check + final summary.
     */
    public class HookTest extends Sprite {
        private var fails:int = 0;

        private function zeros(n:int):Array {
            var a:Array = [];
            while (n-- > 0) {
                a.push(0);
            }
            return a;
        }

        private function sample(probe:int, act:int):Object {
            var rows:Array = [];
            for (var i:int = 0; i < 40; i++) {
                rows.push(zeros(16));
            }
            return {hfxprobe:probe, act_reached:act, pow_c:zeros(3),
                    pow_lc:zeros(100), cards_num:zeros(20), stages:rows};
        }

        public function HookTest() {
            run();
        }

        private function check(cond:Boolean, name:String):void {
            if (cond) {
                trace("HOOKT: PASS " + name);
            } else {
                fails++;
                trace("HOOKT: FAIL " + name);
            }
        }

        private function frame(tl:MainTimeline):void {
            tl.dispatchEvent(new Event(Event.ENTER_FRAME));
        }

        private function run():void {
            var tl:MainTimeline = new MainTimeline();
            tl.page = 1;
            tl.c_options = 3;
            tl.stageW = 1280;
            tl.stageH = 720;
            addChild(tl);

            // tick wired as the timeline's ENTER_FRAME listener
            tl.addEventListener(Event.ENTER_FRAME, HFXBackup.tick);

            // test seam: skip the post-paint visibility delay
            HFXBackup.gateMs = 0;

            // The overlay parents to the STAGE: the game re-orders the
            // root timeline's children every frame, which would bury a
            // timeline-level layer under full-screen page content.
            var stagePar:* = tl.stage != null ? tl.stage : tl;

            // 1. no install before the options page is reached
            frame(tl);
            check(findLayer(tl) == null, "no install off options page");

            // 2. install exactly once on options page
            tl.page = 3;
            frame(tl);
            var layer:Sprite = findLayer(tl);
            check(layer != null, "installs on options page");
            check(layer != null && layer is HFXBackup, "layer is HFXBackup");
            check(layer != null && layer.visible,
                "layer visible on options page");

            frame(tl);
            frame(tl);
            check(countLayers(tl) == 1, "single instance across frames");

            // 3. visibility tracks page
            tl.page = 1;
            frame(tl);
            check(layer.parent != null, "layer kept while hidden");
            check(!layer.visible, "layer hidden off options page");
            tl.page = 3;
            frame(tl);
            check(layer.visible, "layer visible again");

            // 4. re-added if the game clears it
            stagePar.removeChild(layer);
            check(findLayer(tl) == null, "game removed layer");
            frame(tl);
            check(layer.parent == stagePar, "layer re-added after removal");

            // 5. kept on top when the game pushes a new child
            var gameChild:Sprite = new Sprite();
            stagePar.addChild(gameChild);
            check(stagePar.getChildIndex(gameChild) ==
                stagePar.numChildren - 1, "game child on top before frame");
            frame(tl);
            // Above every game child. There is no debug readout any more,
            // so the overlay is simply the top-most stage child.
            check(stagePar.getChildByName("hfxdbg") == null,
                "no persistent debug readout on stage");
            check(stagePar.getChildIndex(layer) >
                stagePar.getChildIndex(gameChild),
                "layer above game content after frame");

            // stage resize path must not throw
            tl.stageW = 800;
            tl.stageH = 600;
            frame(tl);
            check(true, "relayout on stage change no-throw");

            // 6. wrong currentTarget is tolerated
            var plain:Sprite = new Sprite();
            addChild(plain);
            var threw:Boolean = false;
            try {
                plain.addEventListener(Event.ENTER_FRAME, HFXBackup.tick);
                plain.dispatchEvent(new Event(Event.ENTER_FRAME));
            } catch (e:Error) {
                threw = true;
            }
            check(!threw, "tick tolerates non-MainTimeline target");
            plain.removeEventListener(Event.ENTER_FRAME, HFXBackup.tick);

            // 7. AIR file failures contained -> status line, no exception
            var exportBtn:Sprite = findButton(layer, "EXPORT SAVE");
            check(exportBtn != null, "export button exists");
            if (exportBtn != null) {
                var statusBefore:String = statusText(layer);
                var clickThrew:Boolean = false;
                try {
                    exportBtn.dispatchEvent(
                        new MouseEvent(MouseEvent.CLICK));
                } catch (e:Error) {
                    clickThrew = true;
                }
                check(!clickThrew, "export click contained");
                var statusAfter:String = statusText(layer);
                check(statusAfter != statusBefore,
                    "export click reported in status (" +
                    statusAfter + ")");
            }

            var importBtn:Sprite = findButton(layer, "IMPORT SAVE");
            check(importBtn != null, "import button exists");
            if (importBtn != null) {
                var istatusBefore:String = statusText(layer);
                var importThrew:Boolean = false;
                try {
                    importBtn.dispatchEvent(
                        new MouseEvent(MouseEvent.CLICK));
                } catch (e4:Error) {
                    importThrew = true;
                }
                check(!importThrew, "import click contained");
                var istatusAfter:String = statusText(layer);
                check(istatusAfter != istatusBefore,
                    "import click reported in status (" +
                    istatusAfter + ")");
            }

            // 7a2. Repeat exports never overwrite: save, save-2, save-3 ...
            //      Verify real bytes through the stub FileStream, then force
            //      a zero-byte write and require deletion + no success claim.
            var exportPath1:String = "/storage/emulated/0/Download/" +
                "HeroFighterX_save.hfxsave";
            var exportPath2:String = "/storage/emulated/0/Download/" +
                "HeroFighterX_save-2.hfxsave";
            var exportPath3:String = "/storage/emulated/0/Download/" +
                "HeroFighterX_save-3.hfxsave";
            try {
                File.testFiles = {};
                File.testOpenError = 0;
                File.testWriteZero = false;
                exportBtn.dispatchEvent(new MouseEvent(MouseEvent.CLICK));
                var firstBytes:ByteArray =
                    File.testFiles[exportPath1] as ByteArray;
                check(firstBytes != null && firstBytes.length > 0,
                    "first direct export is non-zero");
                check(firstBytes != null &&
                    HFXFormat.importAny(firstBytes) != null,
                    "first direct export has a valid full payload");
                var firstLength:uint = firstBytes == null ? 0 : firstBytes.length;
                exportBtn.dispatchEvent(new MouseEvent(MouseEvent.CLICK));
                var secondBytes:ByteArray =
                    File.testFiles[exportPath2] as ByteArray;
                check(secondBytes != null && secondBytes.length > 0,
                    "repeat export creates numbered .hfxsave");
                check(File.testFiles[exportPath1] == firstBytes &&
                    firstBytes.length == firstLength,
                    "repeat export leaves first backup untouched");
                check(statusText(layer).indexOf("-2.hfxsave") >= 0,
                    "numbered export name reported (" + statusText(layer) + ")");

                File.testWriteZero = true;
                exportBtn.dispatchEvent(new MouseEvent(MouseEvent.CLICK));
                check(File.testFiles[exportPath3] === undefined,
                    "zero-byte direct export is deleted");
                check(statusText(layer).indexOf("Saved ") != 0,
                    "zero-byte export never reports success (" +
                    statusText(layer) + ")");
            } finally {
                File.testWriteZero = false;
                File.testFiles = {};
            }

            // 7b. FileReference import end-to-end through the real button:
            //     browse() -> load() -> bytes, both containers, rejection of
            //     a bad payload, picker/load failure and watchdog guidance.
            //     FileStream is deliberately poisoned with #3003 throughout:
            //     success proves import never falls back to a raw path.
            try {
                HFXBackup.importReferenceFactory = function():FileReference {
                    return new TestFileReference();
                };
                var pkg:String = "air.com.martialstudio.herofighterx1";
                var root:String = "/data/user/10/" + pkg + "/";
                File.testStorage = new File(root + pkg + "/Local Store");
                var channel:String = root + "files/hfx-restart/";
                var token:String = "c380db13-1277-41ac-894c-2c197e13d979";
                var ticket:ByteArray = new ByteArray();
                ticket.writeUTFBytes(token);
                File.testFiles[channel + "ready"] = ticket;
                FileStream.testAnswers = 0;
                var payload:ByteArray = HFXFormat.exportPayload(
                    sample(4242, 40));
                File.testSelect = false;
                File.testOpenError = 3003;
                TestFileReference.testSelect = true;
                TestFileReference.testPayload = payload;
                TestFileReference.testLoadMode = "complete";
                TestFileReference.testBrowseMode = "open";
                importBtn.dispatchEvent(new MouseEvent(MouseEvent.CLICK));
                check(HFXBackup.openSave().data.hfxprobe == 4242,
                    "FileReference document import applied");
                check(HFXBackup.openSave().data.act_reached == 7 &&
                    HFXFormat.importAny(payload).act_reached == 40,
                    "legacy HFX wrapper corrected only on imported copy");
                check(statusText(layer) == "Save imported! Restarting in 1 second...",
                    "document import status (" + statusText(layer) + ")");

                importBtn.dispatchEvent(new MouseEvent(MouseEvent.CLICK));
                var answer:ByteArray = File.testFiles[channel + "request"] as ByteArray;
                check(FileStream.testAnswers == 1 && answer != null &&
                    answer.length == 36 && answer.toString() == token,
                    "one exact ticket after successful flush, second tap ignored");
                (layer as HFXBackup).expireStatus(30000);
                check(statusText(layer).indexOf("R13-T") >= 0,
                    "missing Android acknowledgement unlocks UI");
                File.testStorage = null;
                channel = "/data/data/" + pkg + "/files/hfx-restart/";
                File.testFiles[channel + "ready"] = ticket;
                TestFileReference.testSize = 0;
                TestFileReference.testPayload = HFXFormat.exportPayload(
                    sample(777, 4));
                importBtn.dispatchEvent(new MouseEvent(MouseEvent.CLICK));
                check(HFXBackup.openSave().data.hfxprobe == 777,
                    "import independent of raw-path #3003");
                check(HFXBackup.openSave().data.act_reached == 4,
                    "document values intact");
                check(statusText(layer) == "Save imported! Restarting in 1 second...",
                    "document load status (" + statusText(layer) + ")");

                (layer as HFXBackup).expireStatus(30000);
                TestFileReference.testSize = 128;
                // A raw .sol payload must import too (content sniffing).
                TestFileReference.testPayload = SolMaker.make(
                    sample(909, 8));
                importBtn.dispatchEvent(new MouseEvent(MouseEvent.CLICK));
                check(HFXBackup.openSave().data.hfxprobe == 909 &&
                    HFXBackup.openSave().data.act_reached == 7,
                    "raw .sol import applied through FileReference");

                (layer as HFXBackup).expireStatus(30000);
                check(FileStream.testAnswers == 3, "exactly one restart per valid import");
                // Invalid payload: rejected, current save left alone.
                var junk:ByteArray = new ByteArray();
                junk.writeUTFBytes("NOTAHFX!!");
                TestFileReference.testPayload = junk;
                importBtn.dispatchEvent(new MouseEvent(MouseEvent.CLICK));
                check(HFXBackup.openSave().data.hfxprobe == 909,
                    "bad payload leaves the save alone");
                check(statusText(layer).indexOf("Invalid or damaged") == 0,
                    "bad payload reported (" + statusText(layer) + ")");

                junk = new ByteArray();
                junk.writeUTFBytes("%PDF-1.7");
                TestFileReference.testPayload = junk;
                importBtn.dispatchEvent(new MouseEvent(MouseEvent.CLICK));
                check(statusText(layer).indexOf("Not an HFX save") == 0,
                    "PDF detected even with a save extension");
                TestFileReference.testPayload = HFXFormat.exportPayload({other:1});
                importBtn.dispatchEvent(new MouseEvent(MouseEvent.CLICK));
                check(statusText(layer).indexOf("Invalid or damaged") == 0,
                    "unrelated AMF payload rejected");
                TestFileReference.testPayload = payload;
                payload.position = payload.length;
                payload.writeByte(11);
                importBtn.dispatchEvent(new MouseEvent(MouseEvent.CLICK));
                check(statusText(layer).indexOf("Invalid or damaged") == 0,
                    "trailing data rejected");
                TestFileReference.testPayload = new ByteArray();
                TestFileReference.testSize = 0;
                importBtn.dispatchEvent(new MouseEvent(MouseEvent.CLICK));
                check(statusText(layer).indexOf("empty") >= 0, "empty hfxsave");
                TestFileReference.testName = "empty.sol";
                TestFileReference.testLoadMode = "ioerror";
                importBtn.dispatchEvent(new MouseEvent(MouseEvent.CLICK));
                check(statusText(layer).indexOf("empty") >= 0, "empty SOL with IO error");
                TestFileReference.testSize = 2000000;
                importBtn.dispatchEvent(new MouseEvent(MouseEvent.CLICK));
                check(statusText(layer).indexOf("too large") >= 0, "oversize refused before load");
                TestFileReference.testSize = 128;
                // Document load itself fails -> guidance, no exception.
                TestFileReference.testLoadMode = "ioerror";
                importBtn.dispatchEvent(new MouseEvent(MouseEvent.CLICK));
                check(statusText(layer).indexOf("Import read failed") == 0,
                    "load failure guided (" + statusText(layer) + ")");
                check(statusText(layer).indexOf("Download/") < 0,
                    "no misleading Download advice");

                // Document load never answers -> progress, then the same
                // watchdog call update() makes after LOAD_TIMEOUT_MS.
                TestFileReference.testLoadMode = "hang";
                importBtn.dispatchEvent(new MouseEvent(MouseEvent.CLICK));
                check(statusText(layer) == "Reading save...",
                    "hung load shows progress");
                (layer as HFXBackup).onPickedTimeout();
                check(statusText(layer).indexOf("Import timed out") == 0,
                    "watchdog timeout guided (" + statusText(layer) + ")");

                // A picker that cannot open reports instead of hanging.
                TestFileReference.testSelect = false;
                TestFileReference.testBrowseMode = "false";
                importBtn.dispatchEvent(new MouseEvent(MouseEvent.CLICK));
                check(statusText(layer).indexOf("file picker unavailable") >= 0,
                    "picker refusal reported (" + statusText(layer) + ")");
                check(FileStream.testAnswers == 3 && HFXBackup.openSave().data.hfxprobe == 909,
                    "rejections preserve progress and never schedule a restart");
                TestFileReference.testBrowseMode = "open";
                TestFileReference.testSelect = true;
                TestFileReference.testLoadMode = "complete";
                TestFileReference.testPayload = HFXFormat.exportPayload(sample(909, 2));
                FileStream.testDenyAnswer = true;
                importBtn.dispatchEvent(new MouseEvent(MouseEvent.CLICK));
                check(statusText(layer).indexOf("R13-W") >= 0,
                      "write failure distinguished from unavailable bridge");
                FileStream.testDenyAnswer = false;
                delete File.testFiles[channel + "ready"];
                importBtn.dispatchEvent(new MouseEvent(MouseEvent.CLICK));
                check(statusText(layer).indexOf("R13-A") >= 0 && FileStream.testAnswers == 3,
                      "no ready file means manual restart and no signal");
                var live:Object = {oldKey:3, shared:6};
                var calls:int = 0;
                var problem:String = HFXBackup.replaceAndFlush(live, {newKey:5, shared:9},
                    function():String {return ++calls == 1 ? "pending" : "flushed";});
                check(problem != null && calls == 2 && live.oldKey == 3 &&
                      live.shared == 6 && !("newKey" in live), "pending flush rolled back");
                problem = HFXBackup.replaceAndFlush(live, {other:7},
                    function():String {throw new Error("storage failure");});
                check(problem != null && live.oldKey == 3 && live.shared == 6 &&
                      !("other" in live), "throwing flush restores memory and reports failure");
            } finally {
                File.testStorage = null;
                FileStream.testDenyAnswer = false;
                HFXBackup.importReferenceFactory = null;
                File.testSelect = false;
                File.testOpenError = 0;
                File.testPayload = null;
                File.testLoadMode = "complete";
                File.testWriteZero = false;
                File.testFiles = {};
                TestFileReference.testSelect = false;
                TestFileReference.testPayload = null;
                TestFileReference.testLoadMode = "complete";
                TestFileReference.testBrowseMode = "open";
            }

            // 8. game-side exception: overlay still updates, error rethrows
            tl.throwOnOrig = true;

            // 8a. the stub really throws on demand (direct call)
            var stubThrew:Boolean = false;
            try {
                tl.onEnterFrame_orig(new Event(Event.ENTER_FRAME));
            } catch (e:Error) {
                stubThrew = true;
            }
            check(stubThrew, "stub orig throws on demand");

            // 8b. via dispatch: update() must still run
            tl.page = 1;              // off options page -> update hides
            layer.visible = true;     // only update() can clear it now
            var rethrew:Boolean = false;
            try {
                frame(tl);
            } catch (e:Error) {
                rethrew = true;
            }
            check(!layer.visible, "update() still runs when orig throws");

            // 8c. tick rethrows the game-side error (direct call with a
            // currentTarget valid inside a dispatch)
            var directThrew:Boolean = false;
            var capFn:Function = function(ev:Event):void {
                try {
                    HFXBackup.tick(ev);
                } catch (err:Error) {
                    directThrew = true;
                }
            };
            tl.addEventListener("hfxCap", capFn);
            tl.dispatchEvent(new Event("hfxCap"));
            tl.removeEventListener("hfxCap", capFn);
            check(directThrew, "game-side error rethrown by tick");
            // Informational: whether dispatchEvent itself surfaces listener
            // errors is player behaviour, not the tick contract.
            trace("HOOKT: INFO dispatch surfaced rethrow = " + rethrew);

            tl.throwOnOrig = false;
            tl.page = 3;
            frame(tl);
            check(layer.visible, "overlay recovers after game-side error");

            trace(fails == 0
                ? "HOOKT: ALL PASS"
                : "HOOKT: " + fails + " FAILURES");
        }

        /** Find the button sprite whose first child TextField reads `label`. */
        private function findButton(layer:Sprite, label:String):Sprite {
            // layer -> _panel (child 0) -> buttons are Sprites with text
            if (layer.numChildren == 0) {
                return null;
            }
            var panel:Sprite = layer.getChildAt(0) as Sprite;
            if (panel == null) {
                return null;
            }
            for (var i:int = 0; i < panel.numChildren; i++) {
                var c:Sprite = panel.getChildAt(i) as Sprite;
                if (c == null || c.numChildren == 0) {
                    continue;
                }
                var t:TextField =
                    c.getChildAt(0) as TextField;
                if (t != null && t.text == label) {
                    return c;
                }
            }
            return null;
        }

        private function statusText(layer:Sprite):String {
            // the status TextField is a direct child of the layer
            // (the panel child holds only the two buttons)
            for (var i:int = 0; i < layer.numChildren; i++) {
                var t:TextField = layer.getChildAt(i) as TextField;
                if (t != null) {
                    return t.text;
                }
            }
            return "";
        }

        /** The overlay instance wherever update() parented it. */
        private function findLayer(tl:MainTimeline):Sprite {
            var par:* = tl.stage != null ? tl.stage : tl;
            for (var i:int = 0; i < par.numChildren; i++) {
                var c:Sprite = par.getChildAt(i) as Sprite;
                if (c is HFXBackup) {
                    return c;
                }
            }
            return null;
        }

        private function countLayers(tl:MainTimeline):int {
            var n:int = 0;
            var par:* = tl.stage != null ? tl.stage : tl;
            for (var i:int = 0; i < par.numChildren; i++) {
                if (par.getChildAt(i) is HFXBackup) {
                    n++;
                }
            }
            return n;
        }
    }
}
