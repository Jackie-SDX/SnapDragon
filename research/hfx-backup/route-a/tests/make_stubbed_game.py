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
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROUTE_A = os.path.dirname(_HERE)
sys.path.insert(0, _ROUTE_A)
sys.path.insert(0, os.path.join(_ROUTE_A, "..", "..", "hf-objects", "tools", "swf-abc-diff"))

import abcpack  # noqa: E402
import build as pipeline  # noqa: E402
import swfpatch  # noqa: E402

BUILD = os.path.join(_ROUTE_A, "build")

FLEX_HOME = os.environ.get("FLEX_HOME", "/tmp/opencode/hfx/sdk/flex")
HFX_CONF = os.environ.get("HFX_CONF", "/tmp/opencode/hfx/sdk/minconf.xml")

# Marker strings injected into the test-only feature copy. Each occurrence in
# a Ruffle avm_trace log pins a specific step of the hook chain at runtime.
MARK_TICK = "HFXBACKUP_TICK"
MARK_ORIG_OK = "HFXBACKUP_ORIG_OK"
MARK_ORIG_ERR = "HFXBACKUP_ORIG_ERR"
MARK_NO_TL = "HFXBACKUP_NO_TL"
MARK_UPDATE = "HFXBACKUP_UPDATE"
MARK_UPDATE_ERR = "HFXBACKUP_UPDATE_ERR"
MARK_RETHROW = "HFXBACKUP_RETHROW"
MARK_CTOR = "HFXBACKUP_CTOR"
MARK_BUILD = "HFXBACKUP_BUILD"
MARK_MAKEBTN = "HFXBACKUP_MAKEBTN"
MARK_RELAYOUT = "HFXBACKUP_RELAYOUT"
MARK_SHOW = "HFXBACKUP_SHOW"
MARK_ENTRY = "HFXBACKUP_ENTRY"
MARK_PROBE = "HFXBACKUP_PROBE"


def build_marked_feature() -> bytes:
    """Compile a test-only copy of the feature with trace() markers.

    Identical source except for marker traces around the hook chain:
    tick entry, the onEnterFrame_orig call (ok/err, err rethrown so the
    exception behaviour is unchanged), and update() entry. Used only to
    positively prove chain execution under Ruffle; the shipped feature
    (src/hfxbackup) is never modified.
    """
    src_root = os.path.join(_ROUTE_A, "src")
    marked_root = os.path.join(BUILD, "marked_src")
    marked_file = os.path.join(marked_root, "hfxbackup", "HFXBackup.as")
    os.makedirs(os.path.dirname(marked_file), exist_ok=True)
    # Sibling classes so the marked copy compiles standalone. HFXEntry is
    # instrumented too: it is the cross-script trampoline, so pre/post
    # markers there tell us whether a failure happens before update() is
    # even entered (script init / getlex) or inside update() itself.
    for sibling in ("HFXFormat.as", "HFXEntry.as"):
        with open(os.path.join(src_root, "hfxbackup", sibling)) as f:
            sib_src = f.read()
        if sibling == "HFXEntry.as":
            old = "            HFXBackup.update(tl);\n"
            if sib_src.count(old) != 1:
                raise SystemExit("HFXEntry update anchor not unique")
            sib_src = sib_src.replace(
                old,
                f'            trace("{MARK_ENTRY}PRE");\n'
                "            HFXBackup.probe();\n"
                f'            trace("{MARK_ENTRY}PROBE");\n'
                + old
                + f'            trace("{MARK_ENTRY}POST");\n',
            )
        with open(os.path.join(marked_root, "hfxbackup", sibling), "w") as f:
            f.write(sib_src)
    with open(os.path.join(src_root, "hfxbackup", "HFXBackup.as")) as f:
        src = f.read()

    subs = [
        (
            "        public static function tick(e:Event):void {\n"
            "            var tl:MainTimeline = null;",
            "        public static function tick(e:Event):void {\n"
            f'            trace("{MARK_TICK}");\n'
            "            var tl:MainTimeline = null;",
        ),
        (
            "            var origError:Error = null;\n"
            "            if (tl != null) {\n"
            "                try {\n"
            "                    tl.onEnterFrame_orig(e);\n"
            "                } catch (origErr:Error) {\n"
            "                    origError = origErr;\n"
            "                }\n"
            "            }",
            "            var origError:Error = null;\n"
            "            if (tl != null) {\n"
            "                try {\n"
            "                    tl.onEnterFrame_orig(e);\n"
            f'                    trace("{MARK_ORIG_OK}");\n'
            "                } catch (origErr:Error) {\n"
            f'                    trace("{MARK_ORIG_ERR} " + origErr.errorID);\n'
            "                    origError = origErr;\n"
            "                }\n"
            "            } else {\n"
            f'                trace("{MARK_NO_TL}");\n'
            "            }",
        ),
        (
            "            if (origError != null) {\n"
            "                throw origError;\n"
            "            }",
            "            if (origError != null) {\n"
            f'                trace("{MARK_RETHROW}");\n'
            "                throw origError;\n"
            "            }",
        ),
        (
            "        public static function update(tl:MainTimeline):void {\n",
            "        public static function probe():void {\n"
            f'            trace("{MARK_PROBE}");\n'
            "        }\n\n"
            "        public static function update(tl:MainTimeline):void {\n",
        ),
        (
            "        public static function update(tl:MainTimeline):void {\n",
            "        public static function update(tl:MainTimeline):void {\n"
            f'            trace("{MARK_UPDATE}");\n'
            f'            trace("{MARK_UPDATE} TLNULL=" + (tl == null));\n',
        ),
        (
            "            var show:Boolean = (tl.page == tl.c_options);\n",
            f'            trace("{MARK_SHOW}PRE TLNULL=" + (tl == null));\n'
            "            var pg:* = tl.page;\n"
            f'            trace("{MARK_SHOW} PAGE=" + pg);\n'
            "            var co:* = tl.c_options;\n"
            f'            trace("{MARK_SHOW} COPT=" + co);\n'
            "            var show:Boolean = (pg == co);\n"
            f'            trace("{MARK_SHOW} " + show);\n',
        ),
        (
            "            var frameErr:String = \"\";\n"
            "            try {\n"
            "                HFXEntry.frame(tl);\n"
            "            } catch (fe:Error) {\n"
            "                frameErr = fe.errorID + \":\" + fe.message;\n"
            "            }",
            "            var frameErr:String = \"\";\n"
            "            try {\n"
            "                HFXEntry.frame(tl);\n"
            "            } catch (fe:Error) {\n"
            f'                trace("{MARK_UPDATE_ERR} " + fe);\n'
            "                frameErr = fe.errorID + \":\" + fe.message;\n"
            "            }",
        ),
        (
            "        public function HFXBackup(tl:MainTimeline) {\n"
            "            _tl = tl;",
            "        public function HFXBackup(tl:MainTimeline) {\n"
            f'            trace("{MARK_CTOR}");\n'
            "            _tl = tl;",
        ),
        (
            "        private function build():void {\n",
            "        private function build():void {\n"
            f'            trace("{MARK_BUILD}");\n',
        ),
        (
            "        private function makeButton(color:uint, label:String, handler:Function):Sprite {\n",
            "        private function makeButton(color:uint, label:String, handler:Function):Sprite {\n"
            f'            trace("{MARK_MAKEBTN}");\n',
        ),
        (
            "        public function relayout():void {\n",
            "        public function relayout():void {\n"
            f'            trace("{MARK_RELAYOUT}");\n',
        ),
    ]
    for old, new in subs:
        if src.count(old) != 1:
            raise SystemExit(
                f"marker anchor not unique (count={src.count(old)}): {old[:60]!r}"
            )
        src = src.replace(old, new)
    with open(marked_file, "w") as f:
        f.write(src)

    marked_swf = os.path.join(BUILD, "hfxbackup_marked.swf")
    subprocess.run(
        [
            os.path.join(FLEX_HOME, "bin", "mxmlc"),
            f"-load-config={HFX_CONF}",
            f"-source-path={marked_root}",
            f"-external-library-path+={os.path.join(BUILD, 'stub.swc')}",
            marked_file,
            "-o", marked_swf,
            "-debug=false", "-optimize=true",
            # Keep the marker trace() calls (default omits them).
            "-compiler.omit-trace-statements=false",
        ],
        check=True, capture_output=True, text=True,
    )
    abc, _flags, _name = swfpatch.extract_doabc(open(marked_swf, "rb").read())
    # Every marker must have survived compilation (ORIG_ERR is a
    # concatenation prefix, so match by substring).
    chk = abcpack.parse_abc(abc)
    pool = " ".join(e.v for e in chk.strings if isinstance(e.v, str))
    for m in (MARK_TICK, MARK_ORIG_OK, MARK_ORIG_ERR, MARK_NO_TL,
              MARK_UPDATE, MARK_UPDATE_ERR, MARK_RETHROW,
              MARK_CTOR, MARK_BUILD, MARK_MAKEBTN, MARK_RELAYOUT, MARK_SHOW,
              MARK_ENTRY, MARK_PROBE):
        if m not in pool:
            raise SystemExit(f"marker missing from compiled abc: {m}")
    if not (abcpack.serialize(chk) == abc and abcpack.serialize(chk, reencode=True) == abc):
        raise SystemExit("marked feature abc round-trip failed")
    return abc


def build_anes_abc() -> bytes:
    """Compile the test-only ANE stubs (``tests/ane``) into ``build/anes.abc``.

    The stub ABC is a test input for :func:`main` (grafted into the game so
    Ruffle can boot it past the native-extension calls); ``build.py`` does
    not produce it, so it is rebuilt here whenever the sources are newer
    than the artifact.  Rebuilt artifacts are skipped to keep re-runs fast.
    """
    swf_out = os.path.join(BUILD, "anes.swf")
    abc_out = os.path.join(BUILD, "anes.abc")
    src_root = os.path.join(_HERE, "ane")
    sources = [
        os.path.join(dp, fn)
        for dp, _dirs, files in os.walk(src_root)
        for fn in files
        if fn.endswith(".as")
    ]
    newest_src = max(os.path.getmtime(s) for s in sources)
    if not (
        os.path.exists(abc_out)
        and os.path.exists(swf_out)
        and os.path.getmtime(abc_out) >= newest_src
        and os.path.getmtime(swf_out) >= newest_src
    ):
        subprocess.run(
            [
                os.path.join(FLEX_HOME, "bin", "mxmlc"),
                f"-load-config={HFX_CONF}",
                f"-source-path={src_root}",
                os.path.join(src_root, "StubRoot.as"),
                "-o", swf_out,
                "-debug=false", "-optimize=true",
            ],
            check=True, capture_output=True, text=True,
        )
        abc, _flags, _name = swfpatch.extract_doabc(open(swf_out, "rb").read())
        with open(abc_out, "wb") as f:
            f.write(abc)
    with open(abc_out, "rb") as f:
        return f.read()


def load(name: str) -> bytes:
    with open(os.path.join(BUILD, name), "rb") as f:
        return f.read()


def save(name: str, data: bytes) -> None:
    with open(os.path.join(BUILD, name), "wb") as f:
        f.write(data)


def main() -> int:
    game_abc = load("game.abc")
    anes_abc = build_anes_abc()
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

    # Marked treatment: identical to treatment but the feature carries
    # runtime trace() markers (test-only source copy) so a Ruffle log can
    # positively show tick / onEnterFrame_orig / update executing.
    marked_abc = build_marked_feature()
    marked, minfo = pipeline.step_graft(ctrl_abc, marked_abc)
    pipeline.step_write_swf(
        game_swf, marked, os.path.join(BUILD, "HeroFighterX_stubbed_marked.swf")
    )

    print("control ABC:", len(ctrl_abc), "bytes")
    print("treatment  :", info["counts"])
    print(
        f"hook: {info['hooked_class']}.{info['hooked_trait']} -> method "
        f"{info['replacement_method']} (original {info['original_method']})"
    )
    print(
        f"marked: replacement method {minfo['replacement_method']} "
        f"(original {minfo['original_method']})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
