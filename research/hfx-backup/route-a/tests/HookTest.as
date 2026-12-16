package {
    import flash.display.Sprite;
    import flash.events.Event;
    import flash.events.MouseEvent;
    import flash.text.TextField;

    import HeroFighterX_fla.MainTimeline;
    import hfxbackup.HFXBackup;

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
            trace("HOOKT: DIAG par=" + (stagePar == tl ? "tl" : "stage") +
                " n=" + stagePar.numChildren +
                " layerIdx=" + stagePar.getChildIndex(layer) +
                " gameIdx=" + stagePar.getChildIndex(gameChild) +
                " layerParent=" + (layer.parent == stagePar ? "par" :
                    (layer.parent == tl ? "tl" : "other")) +
                " vis=" + layer.visible + " alpha=" + layer.alpha);
            check(stagePar.getChildIndex(layer) ==
                stagePar.numChildren - 1, "layer back on top after frame");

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
            var exportBtn:Sprite = findButton(layer, "EXPORT");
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

            var importBtn:Sprite = findButton(layer, "IMPORT");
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
