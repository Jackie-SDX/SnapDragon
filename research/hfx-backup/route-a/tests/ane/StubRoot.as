package {
    import flash.display.Sprite;

    import com.chartboost.plugin.air.Chartboost;
    import com.chartboost.plugin.air.ChartboostEvent;
    import com.chartboost.plugin.air.CBLocation;
    import com.milkmangames.nativeextensions.GoViral;
    import com.milkmangames.nativeextensions.CoreMobile;
    import com.jirbo.airadc.AirAdColony;
    import com.milkmangames.nativeextensions.android.AndroidIAB;
    import flash.media.AudioPlaybackMode;

    /**
     * Test-only root for the ANE stub SWF. Referencing every stub class from
     * a live value forces mxmlc to compile them all into the ABC, which is
     * then grafted into the game ABC for Ruffle boot tests. These classes
     * exist natively on-device (ANE), so the stubs only emulate the exact
     * API surface the game references.
     */
    public class StubRoot extends Sprite {
        public var refs:Array = [
            Chartboost, ChartboostEvent, CBLocation, GoViral, CoreMobile,
            AirAdColony, AudioPlaybackMode, AndroidIAB
        ];

        public function StubRoot() {
            trace("ANESTUB: loaded, refs=" + refs.length);
        }
    }
}
