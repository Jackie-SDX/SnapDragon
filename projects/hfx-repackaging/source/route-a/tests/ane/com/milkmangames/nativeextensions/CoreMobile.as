package com.milkmangames.nativeextensions {
    /**
     * Test-only stub of the CoreMobile ANE (milkman games native extension).
     * Notification scheduling is a no-op; futureTimeSeconds echoes a fixed
     * offset so game code that computes wait times gets a finite Number.
     */
    public class CoreMobile {
        public static var mobile:CoreMobile = new CoreMobile();

        public static function create():void {
        }

        public function CoreMobile() {
        }

        public function registerForNotifications():void {
        }

        public function scheduleLocalNotification(
            when:Number, title:String, body:String, interval:int
        ):void {
        }

        public function cancelLocalNotification(id:String):void {
        }

        public function futureTimeSeconds(seconds:Number):Number {
            return seconds;
        }
    }
}
