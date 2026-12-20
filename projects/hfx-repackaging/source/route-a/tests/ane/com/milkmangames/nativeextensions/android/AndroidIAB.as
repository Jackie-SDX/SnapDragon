package com.milkmangames.nativeextensions.android {
    /**
     * Test-only stub of the milkman AndroidIAB ANE. isSupported() returns
     * false, so the game takes its own "billing not supported on this
     * platform" path during frame1 (it traces a message and skips store
     * initialization) — no billing surface is exercised by the Ruffle test.
     */
    public class AndroidIAB {
        public static function isSupported():Boolean {
            return false;
        }

        public static function create():void {
        }

        public static function purchaseItem(productID:String):void {
        }

        public static function consumeItem(productID:String):void {
        }

        public static function loadPlayerInventory():void {
        }
    }
}
