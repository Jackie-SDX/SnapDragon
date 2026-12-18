package flash.media {
    /**
     * Test-only stub of flash.media::AudioPlaybackMode (present in Flash
     * Player/AIR on-device, not yet implemented by Ruffle). The game sets
     * SoundMixer.audioPlaybackMode = AudioPlaybackMode.AMBIENT during
     * frame1. Defined in the game's own domain so it shadows the missing
     * playerglobal definition under Ruffle only.
     */
    public class AudioPlaybackMode {
        public static const STANDARD:String = "standard";
        public static const AMBIENT:String = "ambient";
        public static const OFF:String = "off";

        public function AudioPlaybackMode() {
        }
    }
}
