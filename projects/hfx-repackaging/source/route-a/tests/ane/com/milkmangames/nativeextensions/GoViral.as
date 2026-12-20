package com.milkmangames.nativeextensions {
    /**
     * Test-only stub of the GoViral ANE (milkman games native extension).
     * isSupported() returns false, which is the path the game treats as
     * "no social extension available".
     */
    public class GoViral {
        public static const FACEBOOK:String = "facebook";
        public static const SINAWEIBO:String = "sinaweibo";
        public static const TWITTER:String = "twitter";

        public static function isSupported():Boolean {
            return false;
        }

        public static function create():void {
        }

        public static function isGenericShareAvailable():Boolean {
            return false;
        }

        public static function isSocialServiceAvailable(service:String):Boolean {
            return false;
        }

        public function GoViral() {
        }
    }
}
