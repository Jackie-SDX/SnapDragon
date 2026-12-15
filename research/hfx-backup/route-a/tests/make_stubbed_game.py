#!/usr/bin/env python3
"""Build test-only stubbed game SWFs for Ruffle boot tests.

The real game references three AIR native-extension classes (Chartboost,
GoViral, CoreMobile) that only exist on-device, so its frame1 script aborts
under Ruffle before registering the ENTER_FRAME listener. This script grafts
test-only ANE stubs (tests/ane) into the game ABC and produces two SWFs:

  HeroFighterX_stubbed_control.swf   game + ANE stubs          (no hook)
  HeroFighterX_stubbed.swf           game + ANE stubs + Route A hook

Comparing the two under Ruffle isolates everything the hook changes: in the
treatment build the game's per-frame logic can only run through
HFXBackup.tick -> onEnterFrame_orig, so game trace output proves the grafted
hook chain executed end-to-end inside the real game ABC.

These SWFs are test artifacts only; they are never packaged into an APK.
"""

from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROUTE_A = os.path.dirname(_HERE)
sys.path.insert(0, _ROUTE_A)
sys.path.insert(0, os.path.join(_ROUTE_A, "..", "..", "hf-objects", "tools", "swf-abc-diff"))

import abcpack  # noqa: E402
import build as pipeline  # noqa: E402
import swfpatch  # noqa: E402

BUILD = os.path.join(_ROUTE_A, "build")


def load(name: str) -> bytes:
    with open(os.path.join(BUILD, name), "rb") as f:
        return f.read()


def save(name: str, data: bytes) -> None:
    with open(os.path.join(BUILD, name), "wb") as f:
        f.write(data)


def main() -> int:
    game_abc = load("game.abc")
    anes_abc = load("anes.abc")
    feature_abc = load("hfxbackup.abc")
    game_swf = load("game.swf")

    # Round-trip gate for the stub ABC before it touches the game.
    stubs = abcpack.parse_abc(anes_abc)
    assert abcpack.serialize(stubs) == anes_abc, "stubs raw round-trip failed"
    assert abcpack.serialize(stubs, reencode=True) == anes_abc, (
        "stubs reencode round-trip failed"
    )

    # Control: game + ANE stubs, no Route A hook.
    ctrl_abc = abcpack.serialize(
        abcpack.graft(abcpack.parse_abc(game_abc), stubs)
    )
    ctrl_re = abcpack.parse_abc(ctrl_abc)
    assert abcpack.serialize(ctrl_re) == ctrl_abc, "control ABC reparse failed"
    save("HeroFighterX_stubbed_control.abc", ctrl_abc)
    save(
        "HeroFighterX_stubbed_control.swf",
        swfpatch.replace_doabc(game_swf, ctrl_abc),
    )

    # Treatment: control base + feature graft + ENTER_FRAME hook.
    patched, info = pipeline.step_graft(ctrl_abc, feature_abc)
    pipeline.step_write_swf(
        game_swf, patched, os.path.join(BUILD, "HeroFighterX_stubbed.swf")
    )

    print("control ABC:", len(ctrl_abc), "bytes")
    print("treatment  :", info["counts"])
    print(
        f"hook: {info['hooked_class']}.{info['hooked_trait']} -> method "
        f"{info['replacement_method']} (original {info['original_method']})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
