"""Semantic differ for two SWF/ABC binaries.

Produces a multi-level DiffResult:
  * container / tag census
  * DoABC block inventory
  * class / method inventories (added / removed / changed)
  * per-method bytecode diffs (unified, resolved operands)
  * constant-pool string diffs
  * risk-oriented highlights (new external APIs, suspicious strings, etc.)
"""

from __future__ import annotations

import difflib
import hashlib
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple

from .abc import AbcFile, parse_abc
from .disasm import disassemble_lines, method_signature
from .swf import DoAbcBlock, SwfFile, load_swf


@dataclass
class MethodDiff:
    key: str  # class.method or script method key
    status: str  # added | removed | changed | unchanged
    before_sig: str = ""
    after_sig: str = ""
    before_body: List[str] = field(default_factory=list)
    after_body: List[str] = field(default_factory=list)
    unified: List[str] = field(default_factory=list)
    added_lines: int = 0
    removed_lines: int = 0

    @property
    def is_interesting(self) -> bool:
        return self.status in ("added", "removed", "changed")


@dataclass
class ClassDiff:
    name: str
    status: str  # added | removed | changed | unchanged
    before_methods: Dict[str, str] = field(default_factory=dict)
    after_methods: Dict[str, str] = field(default_factory=dict)
    method_diffs: List[MethodDiff] = field(default_factory=list)
    super_before: str = ""
    super_after: str = ""


@dataclass
class AbcBlockDiff:
    index: int
    name_before: str
    name_after: str
    sha_before: str
    sha_after: str
    identical: bool
    classes: List[ClassDiff] = field(default_factory=list)
    strings_added: List[str] = field(default_factory=list)
    strings_removed: List[str] = field(default_factory=list)
    scripts_added: int = 0
    scripts_removed: int = 0
    methods_added: int = 0
    methods_removed: int = 0
    methods_changed: int = 0


@dataclass
class RiskFinding:
    severity: str  # critical | high | medium | low | info
    category: str
    message: str
    detail: str = ""


@dataclass
class DiffResult:
    before_path: str
    after_path: str
    before_sha256: str
    after_sha256: str
    before_version: int
    after_version: int
    before_signature: str
    after_signature: str
    tag_hist_before: Dict[int, int]
    tag_hist_after: Dict[int, int]
    doabc_before: int
    doabc_after: int
    blocks: List[AbcBlockDiff] = field(default_factory=list)
    risks: List[RiskFinding] = field(default_factory=list)
    strings_added: List[str] = field(default_factory=list)
    strings_removed: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    # ---- aggregate helpers ----
    def all_method_diffs(self) -> List[MethodDiff]:
        out: List[MethodDiff] = []
        for b in self.blocks:
            for c in b.classes:
                out.extend(c.method_diffs)
        return out

    def summary_counts(self) -> Dict[str, int]:
        md = self.all_method_diffs()
        return {
            "blocks": len(self.blocks),
            "classes_added": sum(1 for b in self.blocks for c in b.classes if c.status == "added"),
            "classes_removed": sum(1 for b in self.blocks for c in b.classes if c.status == "removed"),
            "classes_changed": sum(1 for b in self.blocks for c in b.classes if c.status == "changed"),
            "methods_added": sum(1 for m in md if m.status == "added"),
            "methods_removed": sum(1 for m in md if m.status == "removed"),
            "methods_changed": sum(1 for m in md if m.status == "changed"),
            "methods_unchanged": sum(1 for m in md if m.status == "unchanged"),
            "strings_added": len(self.strings_added),
            "strings_removed": len(self.strings_removed),
            "risks": len(self.risks),
        }


def _method_key(class_name: str, method_name: str, index: int) -> str:
    if method_name:
        return f"{class_name}.{method_name}"
    return f"{class_name}#{index}"


def _extract_class_methods(abc: AbcFile) -> Dict[str, Dict[str, Tuple[str, List[str]]]]:
    """Return {class_name: {method_name: (signature, disasm_lines)}}."""
    cp = abc.constant_pool
    bodies_by_method = {b.method: b for b in abc.bodies}
    out: Dict[str, Dict[str, Tuple[str, List[str]]]] = {}

    # Map method index -> owning class via instance/class traits
    method_owner: Dict[int, Tuple[str, str]] = {}  # method_idx -> (class, method_name)

    for inst, cls in zip(abc.instances, abc.classes):
        cname = cp.multiname_str(inst.name_index)
        # instance methods from instance traits
        for t in inst.traits:
            if t.kind in (1, 2, 3):  # method/getter/setter
                mname = cp.multiname_str(t.name_index)
                kind_prefix = {1: "", 2: "get ", 3: "set "}.get(t.kind, "")
                method_owner[t.method_index] = (cname, f"{kind_prefix}{mname}")
        for t in cls.traits:
            if t.kind in (1, 2, 3):
                mname = cp.multiname_str(t.name_index)
                kind_prefix = {1: "static ", 2: "static get ", 3: "static set "}.get(t.kind, "")
                method_owner[t.method_index] = (cname, f"{kind_prefix}{mname}")
        # constructor
        if inst.iinit not in method_owner:
            method_owner[inst.iinit] = (cname, "<init>")
        if cls.cinit not in method_owner:
            method_owner[cls.cinit] = (cname, "<cinit>")

    # Also script-level methods
    script_names: Dict[int, str] = {}
    for si, script in enumerate(abc.scripts):
        for t in script.traits:
            if t.kind in (1, 2, 3, 5):  # method/getter/setter/function
                mname = cp.multiname_str(t.name_index)
                if t.kind == 5:
                    method_owner[t.method_index] = (f"<script{si}>", mname)
                else:
                    method_owner[t.method_index] = (f"<script{si}>", mname)

    for idx, m in enumerate(abc.methods):
        if idx in method_owner:
            cname, mname = method_owner[idx]
        else:
            # anonymous / nested — attribute to <orphan>
            mname = cp.string(m.name_index) or f"fn_{idx}"
            cname = "<orphan>"
        sig = method_signature(abc, idx)
        body = bodies_by_method.get(idx)
        if body is not None:
            lines = disassemble_lines(body.code, abc)
        else:
            lines = ["<abstract — no body>"]
        out.setdefault(cname, {})[mname] = (sig, lines)

    return out


def _diff_method_lists(
    before: Dict[str, Tuple[str, List[str]]],
    after: Dict[str, Tuple[str, List[str]]],
    class_name: str,
    context_lines: int = 3,
) -> List[MethodDiff]:
    diffs: List[MethodDiff] = []
    keys_before = set(before)
    keys_after = set(after)
    for key in sorted(keys_before - keys_after):
        sig, lines = before[key]
        diffs.append(
            MethodDiff(
                key=_method_key(class_name, key, 0),
                status="removed",
                before_sig=sig,
                before_body=lines,
                removed_lines=len(lines),
            )
        )
    for key in sorted(keys_after - keys_before):
        sig, lines = after[key]
        diffs.append(
            MethodDiff(
                key=_method_key(class_name, key, 0),
                status="added",
                after_sig=sig,
                after_body=lines,
                added_lines=len(lines),
            )
        )
    for key in sorted(keys_before & keys_after):
        sig_b, lines_b = before[key]
        sig_a, lines_a = after[key]
        if lines_b == lines_a and sig_b == sig_a:
            diffs.append(
                MethodDiff(
                    key=_method_key(class_name, key, 0),
                    status="unchanged",
                    before_sig=sig_b,
                    after_sig=sig_a,
                    before_body=lines_b,
                    after_body=lines_a,
                )
            )
            continue
        unified = list(
            difflib.unified_diff(
                lines_b,
                lines_a,
                fromfile=f"before:{class_name}.{key}",
                tofile=f"after:{class_name}.{key}",
                lineterm="",
                n=context_lines,
            )
        )
        added = sum(1 for ln in unified if ln.startswith("+") and not ln.startswith("+++"))
        removed = sum(1 for ln in unified if ln.startswith("-") and not ln.startswith("---"))
        diffs.append(
            MethodDiff(
                key=_method_key(class_name, key, 0),
                status="changed",
                before_sig=sig_b,
                after_sig=sig_a,
                before_body=lines_b,
                after_body=lines_a,
                unified=unified,
                added_lines=added,
                removed_lines=removed,
            )
        )
    return diffs


def _load_abc_from_swf(swf: SwfFile) -> List[Tuple[DoAbcBlock, AbcFile]]:
    out = []
    for block in swf.doabc_blocks():
        try:
            abc = parse_abc(block.abc_bytes, source_name=block.name or f"block{block.index}")
            out.append((block, abc))
        except Exception as e:  # noqa: BLE001 — record parse failure as note
            out.append((block, None))  # type: ignore[arg-type]
    return out


def diff_swfs(
    before_path: str,
    after_path: str,
    *,
    include_unchanged: bool = False,
    max_body_diff_lines: int = 400,
) -> DiffResult:
    before = load_swf(before_path)
    after = load_swf(after_path)

    result = DiffResult(
        before_path=str(before_path),
        after_path=str(after_path),
        before_sha256=before.sha256,
        after_sha256=after.sha256,
        before_version=before.version,
        after_version=after.version,
        before_signature=before.signature,
        after_signature=after.signature,
        tag_hist_before=before.tag_histogram,
        tag_hist_after=after.tag_histogram,
        doabc_before=len(before.doabc_blocks()),
        doabc_after=len(after.doabc_blocks()),
    )

    abc_pairs_b = _load_abc_from_swf(before)
    abc_pairs_a = _load_abc_from_swf(after)

    for (bb, ab) in abc_pairs_b:
        if ab is None:
            result.notes.append(f"before block {bb.index} ({bb.name!r}): ABC parse failed")
    for (bb, ab) in abc_pairs_a:
        if ab is None:
            result.notes.append(f"after block {bb.index} ({bb.name!r}): ABC parse failed")

    # Pair blocks by name when possible, else by index
    names_b = [b.name for b, _ in abc_pairs_b]
    names_a = [b.name for b, _ in abc_pairs_a]
    pairs: List[Tuple[int, Optional[Tuple[DoAbcBlock, AbcFile]], Optional[Tuple[DoAbcBlock, AbcFile]]]] = []

    used_a: Set[int] = set()
    for i, (bb, ab) in enumerate(abc_pairs_b):
        match_j = None
        for j, (ba, aa) in enumerate(abc_pairs_a):
            if j in used_a:
                continue
            if ba.name and ba.name == bb.name:
                match_j = j
                break
        if match_j is None and i < len(abc_pairs_a) and i not in used_a:
            match_j = i
        if match_j is not None:
            used_a.add(match_j)
            pairs.append((i, (bb, ab), abc_pairs_a[match_j]))
        else:
            pairs.append((i, (bb, ab), None))
    for j, pair in enumerate(abc_pairs_a):
        if j not in used_a:
            pairs.append((len(pairs), None, pair))

    for idx, pb, pa in pairs:
        if pb is None and pa is not None:
            bb, ab = pa
            bd = AbcBlockDiff(
                index=idx,
                name_before="",
                name_after=bb.name,
                sha_before="",
                sha_after=bb.abc_sha256,
                identical=False,
            )
            # entire block added
            classes = _extract_class_methods(ab)
            for cname, methods in sorted(classes.items()):
                cd = ClassDiff(name=cname, status="added")
                for mname, (sig, lines) in methods.items():
                    cd.method_diffs.append(
                        MethodDiff(
                            key=_method_key(cname, mname, 0),
                            status="added",
                            after_sig=sig,
                            after_body=lines,
                            added_lines=len(lines),
                        )
                    )
                    cd.after_methods[mname] = sig
                bd.classes.append(cd)
                bd.methods_added += len(methods)
            bd.strings_added = sorted(set(ab.all_strings()))
            result.blocks.append(bd)
            result.strings_added = sorted(set(result.strings_added) | set(bd.strings_added))
            continue
        if pa is None and pb is not None:
            bb, ab = pb
            bd = AbcBlockDiff(
                index=idx,
                name_before=bb.name,
                name_after="",
                sha_before=bb.abc_sha256,
                sha_after="",
                identical=False,
            )
            classes = _extract_class_methods(ab)
            for cname, methods in sorted(classes.items()):
                cd = ClassDiff(name=cname, status="removed")
                for mname, (sig, lines) in methods.items():
                    cd.method_diffs.append(
                        MethodDiff(
                            key=_method_key(cname, mname, 0),
                            status="removed",
                            before_sig=sig,
                            before_body=lines,
                            removed_lines=len(lines),
                        )
                    )
                    cd.before_methods[mname] = sig
                bd.classes.append(cd)
                bd.methods_removed += len(methods)
            bd.strings_removed = sorted(set(ab.all_strings()))
            result.blocks.append(bd)
            result.strings_removed = sorted(set(result.strings_removed) | set(bd.strings_removed))
            continue

        assert pb is not None and pa is not None
        bb, ab = pb
        ba, aa = pa
        identical = bb.abc_sha256 == ba.abc_sha256 and ab.sha256 == aa.sha256
        bd = AbcBlockDiff(
            index=idx,
            name_before=bb.name,
            name_after=ba.name,
            sha_before=bb.abc_sha256,
            sha_after=ba.abc_sha256,
            identical=identical,
        )

        strs_b = set(ab.all_strings())
        strs_a = set(aa.all_strings())
        bd.strings_added = sorted(strs_a - strs_b)
        bd.strings_removed = sorted(strs_b - strs_a)
        result.strings_added = sorted(set(result.strings_added) | set(bd.strings_added))
        result.strings_removed = sorted(set(result.strings_removed) | set(bd.strings_removed))

        cls_b = _extract_class_methods(ab)
        cls_a = _extract_class_methods(aa)
        names_cb, names_ca = set(cls_b), set(cls_a)

        for cname in sorted(names_ca - names_cb):
            cd = ClassDiff(name=cname, status="added")
            for mname, (sig, lines) in cls_a[cname].items():
                md = MethodDiff(
                    key=_method_key(cname, mname, 0),
                    status="added",
                    after_sig=sig,
                    after_body=lines,
                    added_lines=len(lines),
                )
                if not include_unchanged:
                    pass  # added is always included
                cd.method_diffs.append(md)
                cd.after_methods[mname] = sig
            bd.classes.append(cd)
            bd.methods_added += sum(1 for m in cd.method_diffs if m.status == "added")

        for cname in sorted(names_cb - names_ca):
            cd = ClassDiff(name=cname, status="removed")
            for mname, (sig, lines) in cls_b[cname].items():
                cd.method_diffs.append(
                    MethodDiff(
                        key=_method_key(cname, mname, 0),
                        status="removed",
                        before_sig=sig,
                        before_body=lines,
                        removed_lines=len(lines),
                    )
                )
                cd.before_methods[mname] = sig
            bd.classes.append(cd)
            bd.methods_removed += sum(1 for m in cd.method_diffs if m.status == "removed")

        for cname in sorted(names_cb & names_ca):
            method_diffs = _diff_method_lists(cls_b[cname], cls_a[cname], cname)
            # super name check
            # (approximate via class method set equality)
            status = "unchanged"
            interesting = [m for m in method_diffs if m.status != "unchanged"]
            if interesting:
                status = "changed"
            elif include_unchanged:
                status = "unchanged"
            else:
                continue
            cd = ClassDiff(
                name=cname,
                status=status,
                before_methods={k: v[0] for k, v in cls_b[cname].items()},
                after_methods={k: v[0] for k, v in cls_a[cname].items()},
                method_diffs=method_diffs if include_unchanged else interesting,
            )
            bd.classes.append(cd)
            bd.methods_changed += sum(1 for m in method_diffs if m.status == "changed")
            bd.methods_added += sum(1 for m in method_diffs if m.status == "added")
            bd.methods_removed += sum(1 for m in method_diffs if m.status == "removed")

        result.blocks.append(bd)

    # Truncate huge unified diffs for memory safety
    for b in result.blocks:
        for c in b.classes:
            for m in c.method_diffs:
                if len(m.unified) > max_body_diff_lines:
                    head = m.unified[: max_body_diff_lines // 2]
                    tail = m.unified[-(max_body_diff_lines // 2) :]
                    m.unified = (
                        head
                        + [f"... [diff truncated: {len(m.unified) - max_body_diff_lines} lines omitted] ..."]
                        + tail
                    )

    from .risk import assess_diff

    result.risks = assess_diff(result, before, after)
    return result


def tag_census_diff(before: SwfFile, after: SwfFile) -> List[Tuple[str, int, int]]:
    keys = sorted(set(before.tag_histogram) | set(after.tag_histogram))
    rows = []
    for k in keys:
        rows.append(
            (
                before.tags[0].name if False else _tag_name(k),
                before.tag_histogram.get(k, 0),
                after.tag_histogram.get(k, 0),
            )
        )
    return rows


def _tag_name(code: int) -> str:
    from .swf import TAG_NAMES

    return TAG_NAMES.get(code, f"Tag{code}")
