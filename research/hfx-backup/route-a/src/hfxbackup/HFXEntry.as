package hfxbackup {
    import HeroFighterX_fla.MainTimeline;

    /**
     * Cross-script trampoline for the ENTER_FRAME hook.
     *
     * tick() runs as the game's own onEnterFrame, i.e. with the GAME's
     * scope chain. Within one script, mxmlc compiles class references to
     * raw global-slot reads (getglobalscope + getslot), which fail once
     * the feature is grafted into the game: the slot is only populated
     * when the feature's script initialiser runs, and a slot read never
     * triggers AVM2's lazy script initialisation (a getlex does).
     *
     * Referencing HFXBackup from a DIFFERENT script (this class, one
     * script per class in mxmlc output) compiles to a chain-walking
     * getlex instead — the same form the game itself uses for its own
     * cross-script references — which resolves through the global scope
     * and initialises the target script on first use.
     */
    public class HFXEntry {
        public static function frame(tl:MainTimeline):void {
            HFXBackup.update(tl);
        }
    }
}
