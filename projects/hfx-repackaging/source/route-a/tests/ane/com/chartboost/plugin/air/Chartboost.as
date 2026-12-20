package com.chartboost.plugin.air {
    import flash.events.EventDispatcher;

    /**
     * Test-only stub of the Chartboost ANE class (real one ships inside the
     * device APK as a native extension). Only the members the game actually
     * references are declared; no ad behaviour is emulated.
     */
    public class Chartboost extends EventDispatcher {
        private static var _instance:Chartboost = null;

        public static function getInstance():Chartboost {
            if (_instance == null) {
                _instance = new Chartboost();
            }
            return _instance;
        }

        public static function isAndroid():Boolean {
            return false;
        }

        public static function isIOS():Boolean {
            return false;
        }

        public function Chartboost() {
        }

        public function startWith(appId:String, sig:String):void {
        }

        public function addDelegateEvent(name:String, handler:Function):void {
        }

        public function hasInterstitial(location:String):Boolean {
            return false;
        }

        public function cacheInterstitial(location:String):void {
        }

        public function showInterstitial(location:String):void {
        }
    }
}
