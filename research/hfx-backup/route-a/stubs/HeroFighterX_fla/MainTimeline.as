package HeroFighterX_fla {
    import flash.display.Sprite;
    import flash.events.Event;

    /**
     * EXTERNAL stub of the game's root class — never emitted; at runtime
     * the multinames resolve to the REAL HeroFighterX_fla::MainTimeline
     * defined by the game's own ABC (identical name, public namespace).
     *
     * Only members the patch actually touches are declared:
     *   page / c_options  – current page id and options-page id (int)
     *   stageW / stageH   – game design dimensions
     *   onEnterFrame_orig – alias trait installed by the patch, pointing
     *                       at the original onEnterFrame body
     */
    public class MainTimeline extends Sprite {
        public var page:int;
        public var c_options:int;
        public var stageW:Number;
        public var stageH:Number;
        /** Test-only: make onEnterFrame_orig throw (contract check 8). */
        public var throwOnOrig:Boolean = false;

        public function MainTimeline() {
            super();
        }

        public function onEnterFrame_orig(e:Event):void {
            if (throwOnOrig) {
                throw new Error("orig failure");
            }
        }
    }
}
