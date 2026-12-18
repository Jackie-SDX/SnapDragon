#!/usr/bin/env python3
"""Find SharedObject / file-export API usage in the HFX game SWF.

Uses the swf-abc-diff library from session 198 (branch oc/session-198).
Reports, for every method body:
  * SharedObject.getLocal(<name>)            -> the save slot name
  * SharedObject.flush / flush(...) context
  * FileReference.save / File.browseForSave / FileReference.browse  (export feasibility)
  * URLLoader / navigateToURL usage (web upload feasibility)
"""
from __future__ import annotations

import sys
from pathlib import Path

# Usage:
#   find_save_api.py <game.swf> [path/to/swf-abc-diff]
# The swf-abc-diff library lives on branch oc/session-198 at
#   research/hf-objects/tools/swf-abc-diff  (extract it there, or pass its path).
# Defaults assume running from the repo root of a session-198 checkout.
SWF = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(
    "extracted/hfx/apk-assets/HeroFighterX_FullVer.swf")
TOOL = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(
    "research/hf-objects/tools/swf-abc-diff")
sys.path.insert(0, str(TOOL))

from swf_abc_diff.swf import load_swf  # noqa: E402
from swf_abc_diff.abc import parse_abc, AbcError  # noqa: E402
from swf_abc_diff.disasm import disassemble  # noqa: E402

INTERESTING = ("getLocal", "flush", "save", "browse", "FileReference", "SharedObject",
               "URLLoader", "navigateToURL", "browseForSave", "browseForOpen")


def main() -> None:
    swf = load_swf(str(SWF))
    blocks = swf.doabc_blocks()
    print(f"DoABC blocks: {len(blocks)}")
    for bi, blk in enumerate(blocks):
        data = (getattr(blk, "abc_bytes", None) or getattr(blk, "data", None)
                or getattr(blk, "abc_data", None))
        name = getattr(blk, "name", "")
        if data is None:
            print(f"  block {bi}: attrs={vars(blk).keys()}")
            continue
        print(f"  block {bi}: name={name!r} size={len(data)}")
        try:
            abc = parse_abc(data, source_name=str(name), strict=False)
        except AbcError as e:
            print(f"    parse failed: {e}")
            continue

        cp = abc.constant_pool
        # Which multinames are interesting?
        interesting_mn = {}
        for idx in range(1, len(cp.multinames) if hasattr(cp, "multinames") else 0):
            try:
                s = cp.multiname_str(idx)
            except Exception:
                continue
            if s and any(k in s for k in ("getLocal", "SharedObject", "FileReference",
                                         "browseForSave", "navigateToURL")):
                interesting_mn[idx] = s
        print(f"    interesting multinames: {len(interesting_mn)} -> "
              f"{sorted(set(interesting_mn.values()))[:20]}")

        findings = []
        for body in abc.bodies:
            try:
                ins = disassemble(body.code, abc)
            except Exception as e:  # noqa: BLE001
                findings.append(f"    [disasm error method={body.method}: {e}]")
                continue
            for i, cur in enumerate(ins):
                txt = cur.text(abc)
                if cur.name in ("callproperty", "callpropvoid", "callsuper", "call") and \
                   any(mn in txt for mn in ("getLocal",)) and "SharedObject" not in txt:
                    # look back for the SO name argument (pushstring within 8 instrs)
                    so_name = None
                    ctx = []
                    for j in range(i - 1, max(-1, i - 10), -1):
                        prev = ins[j]
                        ptxt = prev.text(abc)
                        ctx.append(ptxt)
                        if prev.name == "pushstring" and so_name is None:
                            so_name = ptxt.split(" ", 1)[1] if " " in ptxt else ptxt
                        if "SharedObject" in ptxt or "getLocal" in ptxt:
                            break
                    findings.append(
                        f"    method={body.method} off=0x{cur.offset:x}: {txt}  "
                        f"| arg~{so_name} | ctx={' <- '.join(reversed(ctx[:6]))}"
                    )
                elif cur.name in ("callproperty", "callpropvoid") and \
                     any(k in txt for k in ("browseForSave", "browseForOpen", "navigateToURL")):
                    findings.append(f"    method={body.method} off=0x{cur.offset:x}: {txt}")
        print(f"    method bodies: {len(abc.bodies)}; findings: {len(findings)}")
        for f in findings[:60]:
            print(f)


if __name__ == "__main__":
    main()
