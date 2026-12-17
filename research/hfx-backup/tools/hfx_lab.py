#!/usr/bin/env python3
"""Reproducible, read-only HFX r8 evidence collection. No APK modification."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile

HFX = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HFX.parent / "hf-objects/tools/swf-abc-diff"))
from swf_abc_diff.swf import load_swf
from swf_abc_diff.abc import parse_abc
from swf_abc_diff.disasm import disassemble_result

EXPECTED_SHA = "b299d6c0dded590f7873d6ffd4deaaf5f5bb1b32556cd7cbd2873e62691765ca"
EXPECTED_SIZE = 58082001
# Candidate indexes from the prior OpenCode investigation; not universal.
OLD_INDEXES = {178, 179, 180, 280, 282, 286, 306, 307, 329, 343, 344,
               4669, 4681, 4691, 4705, 4794}
KEYS = re.compile(
    r"CheckHeroLeft_star|GetHeroWithStar|GetHeroWithId|add_hero_when_clear|"
    r"r_add_[345]star_hero_when_clear|SaveStages|EarnGameProgress|"
    r"ReplaceGameProgress|act_reached|playing_act|playing_stage|playing_mode|"
    r"stage_lv|stage_setting|need_hard_beat|mode_battle|mode_story|"
    r"mode_mission|mode_duel|SetRuleParameters|SetTutorial_done|"
    r"SetIntro_done|SavePow_C|pow_c|pow_lc|gamemap_max_act_no|act_max|"
    r"CheckHeroLeft|earnedHero|NewHeroLevel|GetLevelCap|"
    r"mode_to_choose|stage_to_choose|^stages$",
    re.IGNORECASE,
)
# These anchors specifically identify a game ABC instead of a helper ABC.
ANCHORS = ("GetHeroWithStar", "CheckHeroLeft_star", "SaveStages", "act_reached")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8")


def owners_for(abc):
    cp = abc.constant_pool
    result = {}
    def add(idx, label):
        result.setdefault(idx, []).append(label)
    def traits(ts, owner):
        for t in ts:
            if t.kind in (1, 2, 3, 5):
                add(t.method_index, owner + "::" + cp.multiname_str(t.name_index))
    for i, inst in enumerate(abc.instances):
        name = cp.multiname_str(inst.name_index)
        add(inst.iinit, name + "::<iinit>")
        traits(inst.traits, name + ".instance")
        if i < len(abc.classes):
            klass = abc.classes[i]
            add(klass.cinit, name + "::<cinit>")
            traits(klass.traits, name + ".static")
    for i, scr in enumerate(abc.scripts):
        add(scr.init, f"script[{i}]::<init>")
        traits(scr.traits, f"script[{i}]")
    return result


def inspect(apk: Path, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    raw = apk.read_bytes()
    digest = sha(raw)
    manifest = {"apk": apk.name, "size": len(raw), "sha256": digest,
                "expected_sha256": EXPECTED_SHA, "expected_size": EXPECTED_SIZE,
                "verified": len(raw) == EXPECTED_SIZE and digest == EXPECTED_SHA,
                "swfs": [], "errors": []}
    write_json(out / "manifest.json", manifest)
    if not manifest["verified"]:
        raise ValueError("r8 checksum or length mismatch; refusing analysis")
    inventory = []
    index = []
    references = []
    selected_blocks = 0
    anchor_hits = set()
    with zipfile.ZipFile(apk) as z:
        # Select by extension, never extract untrusted archive paths.
        for i, entry in enumerate(z.infolist()):
            if entry.is_dir() or not entry.filename.lower().endswith(".swf"):
                continue
            data = z.read(entry)
            rec = {"entry": entry.filename, "size": len(data),
                   "sha256": sha(data), "blocks": []}
            manifest["swfs"].append(rec)
            # Use a safe scratch name; never upload proprietary SWF/APK bytes.
            temp = apk.parent / f"lab-swf-{i}.swf"
            temp.write_bytes(data)
            try:
                swf = load_swf(temp)
                rec.update(signature=swf.signature, version=swf.version,
                           truncated_tags=swf.truncated_tags)
                if swf.truncated_tags or swf.declared_length_mismatch:
                    raise ValueError("incomplete SWF tag stream or length mismatch")
                for block in swf.doabc_blocks():
                    label = f"swf{i}-abc{block.index}"
                    b = {"label": label, "name": block.name,
                         "sha256": block.abc_sha256, "size": len(block.abc_bytes),
                         "tag_offset": block.tag_offset}
                    rec["blocks"].append(b)
                    try:
                        abc = parse_abc(block.abc_bytes, source_name=label)
                        if not abc.complete:
                            raise ValueError(abc.parse_error or "incomplete ABC")
                    except Exception as exc:
                        b["error"] = str(exc)
                        manifest["errors"].append(f"{label}: {exc}")
                        continue
                    cp = abc.constant_pool
                    pool = "\n".join(abc.all_strings())
                    anchors = [a for a in ANCHORS if a in pool]
                    b.update(methods=len(abc.methods), bodies=len(abc.bodies),
                             classes=len(abc.classes), anchors=anchors)
                    if len(anchors) < 3:
                        continue
                    selected_blocks += 1
                    anchor_hits.update(anchors)
                    owners = owners_for(abc)
                    d = out / label
                    d.mkdir(exist_ok=True)
                    # Relevant strings retain source pool indexes.
                    strings = [{"index": n, "value": v} for n,v in
                               enumerate(cp.strings) if isinstance(v,str) and KEYS.search(v)]
                    write_json(d / "matched-strings.json", strings)
                    for body in abc.bodies:
                        mid = body.method
                        names = owners.get(mid, [])
                        result = disassemble_result(body.code, abc)
                        matches = []
                        for j, ins in enumerate(result.instructions):
                            resolved = []
                            for kind, operand in zip(ins.operand_kinds, ins.operands):
                                if kind == "string":
                                    resolved.append(cp.string(operand))
                                elif kind == "multiname":
                                    resolved.append(cp.multiname_str(operand))
                            if any(KEYS.search(v) for v in resolved):
                                matches.append((j, ins))
                        named = any(KEYS.search(n) for n in names)
                        candidate = mid in OLD_INDEXES
                        if not (matches or named or candidate):
                            continue
                        item = {"abc": label, "method": mid, "owners": names,
                                "bytecode_sha256": sha(body.code),
                                "bytecode_size": len(body.code), "complete": result.complete,
                                "error": result.error, "matched_instructions": len(matches),
                                "prior_index_candidate": candidate}
                        index.append(item)
                        if named or candidate:
                            file = d / f"method-{mid:05d}.txt"
                            file.write_text(
                                f"{label} method {mid} | {'; '.join(names)}\n"
                                f"code sha256: {item['bytecode_sha256']}\n"
                                f"complete: {result.complete}\n"
                                + "\n".join(result.lines(abc)) + "\n", encoding="utf-8")
                            item["disassembly"] = str(file.relative_to(out))
                        # Compact contextual call/reference excerpts for all other bodies.
                        for j, ins in matches:
                            window = result.instructions[max(0,j-4):j+5]
                            references.append({"abc": label, "method": mid,
                                               "owners": names, "offset": ins.offset,
                                               "instruction": ins.text(abc),
                                               "context": [f"{x.offset:04x}: {x.text(abc)}"
                                                           for x in window]})
            except Exception as exc:
                rec["error"] = str(exc)
                manifest["errors"].append(f"{entry.filename}: {exc}")
            finally:
                temp.unlink(missing_ok=True)
    manifest["selected_game_blocks"] = selected_blocks
    manifest["anchors"] = sorted(anchor_hits)
    manifest["matched_methods"] = len(index)
    manifest["matched_instructions"] = len(references)
    write_json(out / "manifest.json", manifest)
    write_json(out / "method-index.json", index)
    write_json(out / "references.json", references)
    # Keep stdout compact but useful even if artifact download fails.
    print(json.dumps(manifest, indent=2, ensure_ascii=False))
    for m in index:
        if m["prior_index_candidate"] or any(
                re.search("GetHeroWithStar|CheckHeroLeft_star|GetHeroWithId|SaveStages|"
                          "SetRuleParameters|EarnGameProgress|ReplaceGameProgress", n)
                for n in m["owners"]):
            print(f"{m['abc']} #{m['method']} complete={m['complete']} "
                  f"hits={m['matched_instructions']} {'; '.join(m['owners'])}")
    if not selected_blocks or not set(ANCHORS).issubset(anchor_hits):
        raise ValueError("could not locate expected game ABC anchors")
    if not index:
        raise ValueError("no matching method evidence")
    # A partial candidate decode is a visible limitation, not a verified method.
    if manifest["errors"]:
        raise ValueError("one or more SWF/ABC parses failed; inspect manifest")
    return manifest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("apk", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    inspect(args.apk, args.output)


if __name__ == "__main__":
    main()
