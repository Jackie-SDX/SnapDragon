package com.jirbo.airadc {
    import flash.events.EventDispatcher;

    /**
     * Test-only stub of the AdColony ANE (com.jirbo.airadc). The game
     * constructs one during frame1 and calls isSupported(); returning false
     * takes the game's own "ads not supported" path (the same branch the
     * game takes on devices where AdColony is unavailable).
     */
    public class AirAdColony {
        public var adcContext:EventDispatcher = new EventDispatcher();
        public var is_iOS:Boolean = false;

        public function AirAdColony() {
        }

        public function isSupported():Boolean {
            return false;
        }

        public function configure(
            version:String, appID:String, zoneID:String, v4vcZone:String
        ):void {
        }
    }
}
