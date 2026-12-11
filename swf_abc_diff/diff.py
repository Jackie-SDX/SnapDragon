"""Semantic differ for two SWF/ABC binaries.

Produces a multi-level DiffResult:
  * container / tag census + per-tag content changes
  * DoABC block inventory
  * class / method inventories (added / removed / changed) with overload-safe matching
  * per-method bytecode diffs (unified, resolved operands)
  * constant-pool string diffs
  * analysis completeness (never present a partial parse as complete)
  * risk-oriented highlights (new external APIs, suspicious strings, etc.)
"""

from __future__ import annotations

import difflib
import hashlib
import re
from dataclasses import dataclass, field
from typing import (
    TYPE_CHECKING,
    Callable,
    Dict,
    List,
    Optional,
    Sequence,
    Set,
    Tuple,
)

from .abc import AbcError, AbcFile, ByteReader, parse_abc_partial
from .disasm import DisasmResult, disassemble_result, method_signature
from .opcodes import OPCODES
from .swf import DoAbcBlock, SwfFile, load_swf

if TYPE_CHECKING:
    from .container_diff import ContainerDiff


@dataclass
class MethodDiff:
    key: str  # class.method or script method key
    # added | removed | changed | unchanged | ambiguous
    # "ambiguous" = a genuinely unreferenced method for which no reliable
    # cross-file correspondence could be established. It is NEVER counted as
    # a confirmed change; it is reported so the gap is visible.
    status: str
    before_sig: str = ""
    after_sig: str = ""
    before_body: List[str] = field(default_factory=list)
    after_body: List[str] = field(default_factory=list)
    unified: List[str] = field(default_factory=list)
    added_lines: int = 0
    removed_lines: int = 0
    before_disasm_complete: bool = True
    after_disasm_complete: bool = True
    disasm_error: str = ""
    note: str = ""  # e.g. why a correspondence is ambiguous

    @property
    def is_interesting(self) -> bool:
        return self.status in ("added", "removed", "changed")


@dataclass
class ClassDiff:
    name: str
    # added | removed | changed | unchanged | ambiguous
    # "ambiguous" = the class has only unresolved (ambiguous) method
    # correspondences — no confirmed add/remove/change.
    status: str
    before_methods: Dict[str, str] = field(default_factory=dict)
    after_methods: Dict[str, str] = field(default_factory=dict)
    method_diffs: List[MethodDiff] = field(default_factory=list)
    super_before: str = ""
    super_after: str = ""


@dataclass
class TagChange:
    """A content-level difference between individual SWF tags."""

    kind: str  # added | removed | changed
    code: int
    name: str
    index_before: Optional[int] = None
    index_after: Optional[int] = None
    size_before: int = 0
    size_after: int = 0
    sha_before: str = ""
    sha_after: str = ""
    detail: str = ""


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
    methods_unchanged: int = 0
    methods_ambiguous: int = 0  # unresolved orphan correspondences
    before_complete: bool = True
    after_complete: bool = True
    notes: List[str] = field(default_factory=list)


@dataclass
class RiskFinding:
    severity: str  # critical | high | medium | low | info
    category: str
    message: str
    detail: str = ""
    evidence: str = ""  # affected class/method + bytecode snippet
    confirmed: bool = False  # True only for structural facts (e.g. byte-identical)


@dataclass
class AnalysisVerdict:
    """Explicit distinction: 'no suspicious changes' ≠ 'verified safe'."""

    # complete  — both sides fully parsed; conclusion covers the compared scope
    # partial   — some blocks/bodies failed; conclusion is NOT trustworthy alone
    # failed    — could not compare
    status: str  # complete | partial | failed
    # identical | no_suspicious_changes | changes_detected |
    # suspicious_changes_detected | analysis_incomplete
    category: str
    summary: str
    limitations: List[str] = field(default_factory=list)

    @property
    def is_verified_safe(self) -> bool:
        """Always False. This tool never claims 'verified safe'."""
        return False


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
    tag_changes: List[TagChange] = field(default_factory=list)
    # Outer packaging layer (ZIP/APK inventory+manifest or PE sections+overlay).
    # None when the caller skipped container diffing; kind='none' for raw SWF.
    container: Optional["ContainerDiff"] = None
    # needle → list of "block N: site" strings for added suspicious/URL constants
    string_usage: Dict[str, List[str]] = field(default_factory=dict)
    verdict: AnalysisVerdict = field(
        default_factory=lambda: AnalysisVerdict(
            status="failed", category="analysis_incomplete", summary=""
        )
    )
    # Completeness flags
    analysis_complete: bool = True
    incomplete_reasons: List[str] = field(default_factory=list)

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
            # Unresolved orphan correspondences — reported separately so they
            # are never mistaken for confirmed changes.
            "methods_ambiguous": sum(1 for m in md if m.status == "ambiguous"),
            # Block counters always include unchanged methods even when
            # include_unchanged=False drops them from class.method_diffs.
            # Do NOT also sum md unchanged — that double-counts when
            # include_unchanged=True.
            "methods_unchanged": sum(b.methods_unchanged for b in self.blocks),
            "strings_added": len(self.strings_added),
            "strings_removed": len(self.strings_removed),
            "risks": len(self.risks),
            "tag_changes": len(self.tag_changes),
        }


# ---------------------------------------------------------------------------
# Method extraction / matching (overload-safe)
# ---------------------------------------------------------------------------


@dataclass
class MethodRecord:
    """One method as seen from one ABC file."""

    name: str  # display name (may include get/set/static prefixes)
    base_name: str  # bare multiname string without prefix
    sig: str
    lines: List[str]
    body_sha: str
    method_index: int
    param_count: int
    return_type: int
    complete: bool = True
    disasm_error: str = ""
    match_key: str = ""  # unique within class after disambiguation


def _body_sha(lines: Sequence[str]) -> str:
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


_ANON_SIG_RE = re.compile(r"\banonymous_\d+\b")


def _sig_for_compare(sig: str) -> str:
    """Structural signature for equality checks.

    ``method_signature`` embeds ``anonymous_<method_index>`` when the ABC
    string pool has no method name. Method indexes shift when a mod inserts
    or reorders method_info entries, so two byte-identical bodies can get
    different printed signatures. Normalise those indices away for equality;
    keep them in reports for human readability.
    """
    return _ANON_SIG_RE.sub("anonymous_", sig)


def _normalize_body_lines(lines: Sequence[str]) -> List[str]:
    """Canonical form for equality checks.

    Strips per-line byte offsets and rewrites absolute label targets to a
    relative token. Constant-pool index width differences (multiname #5 is
    1 byte, #300 is 2 bytes) shift every subsequent offset without changing
    logic — those must not count as method changes.
    """
    out: List[str] = []
    for ln in lines:
        # "000a: pushscope" -> "pushscope"; keep any "; TRUNCATED" suffix logic intact
        if len(ln) >= 6 and ln[4:6] == ": " and all(c in "0123456789abcdef" for c in ln[:4]):
            body = ln[6:]
        else:
            body = ln
        # label_000a / label_4ca3e1 -> label_
        body = re.sub(r"\blabel_[0-9a-f]+\b", "label_", body)
        # method_1212 / method_6148 -> method_# : newfunction/call targets are
        # method_info indexes that shift when a mod inserts or reorders entries.
        # Surrounding operands (pushstring keys, resolved multinames) carry the
        # semantic identity, so index-only differences must not count as change.
        body = re.sub(r"\bmethod_\d+\b", "method_#", body)
        out.append(body)
    return out


def _normalized_body_sha(lines: Sequence[str]) -> str:
    """Hash of the canonical body form (offset/label shifts ignored).

    Used to pair genuinely unreferenced orphan bodies across files: two
    unreferenced methods with identical canonical logic are the same method
    even when constant-pool width differences moved every byte offset.
    """
    return hashlib.sha256(
        "\n".join(_normalize_body_lines(lines)).encode("utf-8")
    ).hexdigest()


def _scan_newfunction_targets(code: bytes) -> List[int]:
    """Walk a method body and return ``newfunction`` target indices in order.

    Lightweight single-purpose scan — no Instruction objects are built.
    Operand layout follows the same rules as the full disassembler
    (lookupswitch / debug specials included), so targets are read from true
    instruction boundaries, not raw byte matches. Stops at the first unknown
    opcode or truncated instruction: the result is best-effort reference
    evidence; full disassembly reports incompleteness separately.
    """
    r = ByteReader(code)
    targets: List[int] = []
    try:
        while not r.eof():
            op = r.read_u8()
            info = OPCODES.get(op)
            if info is None:
                break
            for okind in info.operands:
                if okind == "u8":
                    r.read_u8()
                elif okind == "s24":
                    r.read_s24()
                elif okind == "special_lookupswitch":
                    r.read_s24()
                    n = r.read_u30()
                    if n > 1_000_000:
                        return targets
                    for _ in range(n + 1):
                        r.read_s24()
                elif okind == "special_debug":
                    r.read_u8()
                    r.read_u30()
                    r.read_u8()
                    r.read_u30()
                else:  # u30
                    v = r.read_u30()
                    if info.name == "newfunction":
                        targets.append(v)
    except AbcError:
        return targets
    return targets


def _nested_function_owners(
    abc: AbcFile,
    method_owner: Dict[int, Tuple[str, str, str]],
    bodies_by_method: Dict[int, object],
) -> Dict[int, Tuple[str, str]]:
    """Attribute newfunction-reachable nested methods to an owning context.

    Returns ``{method_index: (class_name, display_name)}`` for methods that
    are NOT class/script trait owners themselves but are reachable from one
    via ``newfunction`` references (directly or through intermediate nested
    functions). The display name is ``<owner_display>::<nested fn k>`` where
    ``k`` is the method's rank among the owner's nested subtree sorted by
    local method index — an identity anchored to the *matched parent method*,
    not to cross-file global method indices.

    Methods with no path to an owned method are genuinely unreferenced and
    are left out (they stay in ``<orphan>``).
    """
    children_of: Dict[int, List[int]] = {}
    for pidx, body in bodies_by_method.items():
        code = getattr(body, "code", None)
        if not code:
            continue
        kids = _scan_newfunction_targets(code)
        if kids:
            children_of.setdefault(pidx, []).extend(kids)

    parent_of: Dict[int, int] = {}
    for p, kids in children_of.items():
        for c in kids:
            parent_of.setdefault(c, p)

    def resolve_root(i: int) -> Optional[int]:
        """Nearest strict ancestor of ``i`` owned by a class/script trait."""
        seen: Set[int] = {i}
        cur = i
        while cur in parent_of:
            cur = parent_of[cur]
            if cur in seen:
                return None
            if cur in method_owner:
                return cur
            seen.add(cur)
        return None

    candidates: Dict[int, List[int]] = {}
    for idx in range(len(abc.methods)):
        if idx in method_owner:
            continue
        root = resolve_root(idx)
        if root is not None:
            candidates.setdefault(root, []).append(idx)

    nested: Dict[int, Tuple[str, str]] = {}
    for root in sorted(candidates):
        cname, display, _base = method_owner[root]
        for k, idx in enumerate(sorted(candidates[root])):
            nested[idx] = (cname, f"{display}::<nested fn {k}>")
    return nested


def _extract_class_methods(abc: AbcFile) -> Dict[str, List[MethodRecord]]:
    """Return {class_name: [MethodRecord, ...]} with unique match_keys.

    Overloads are preserved: duplicate (name, arity) pairs get disambiguating
    suffixes instead of overwriting a dict key.
    """
    cp = abc.constant_pool
    bodies_by_method = {b.method: b for b in abc.bodies}
    out: Dict[str, List[MethodRecord]] = {}

    # Map method index -> (class, display_name, base_name)
    method_owner: Dict[int, Tuple[str, str, str]] = {}

    for inst, cls in zip(abc.instances, abc.classes):
        cname = cp.multiname_str(inst.name_index)
        for t in inst.traits:
            if t.kind in (1, 2, 3):
                mname = cp.multiname_str(t.name_index)
                if t.kind == 2:
                    display = f"get {mname}"
                elif t.kind == 3:
                    display = f"set {mname}"
                else:
                    display = mname
                method_owner[t.method_index] = (cname, display, mname)
        for t in cls.traits:
            if t.kind in (1, 2, 3):
                mname = cp.multiname_str(t.name_index)
                if t.kind == 2:
                    display = f"static get {mname}"
                elif t.kind == 3:
                    display = f"static set {mname}"
                else:
                    display = f"static {mname}"
                method_owner[t.method_index] = (cname, display, mname)
        if inst.iinit not in method_owner:
            method_owner[inst.iinit] = (cname, "<init>", "<init>")
        if cls.cinit not in method_owner:
            method_owner[cls.cinit] = (cname, "<cinit>", "<cinit>")

    for si, script in enumerate(abc.scripts):
        for t in script.traits:
            if t.kind in (1, 2, 3, 5):
                mname = cp.multiname_str(t.name_index)
                if t.kind == 5:
                    display = mname
                elif t.kind == 2:
                    display = f"get {mname}"
                elif t.kind == 3:
                    display = f"set {mname}"
                else:
                    display = mname
                method_owner[t.method_index] = (f"<script{si}>", display, mname)

    # newfunction-reachable nested functions: attribute to their owning
    # method's class/context instead of <orphan> (which wrongly paired them
    # by cross-file method index and mislabeled them "unreferenced").
    nested_info = _nested_function_owners(abc, method_owner, bodies_by_method)

    # Collect records per class
    per_class: Dict[str, List[MethodRecord]] = {}

    for idx, m in enumerate(abc.methods):
        if idx in method_owner:
            cname, display, base = method_owner[idx]
        elif idx in nested_info:
            cname, display = nested_info[idx]
            base = display
        else:
            # anonymous / nested — attribute to <orphan>; keyed later by body hash
            name_str = cp.string(m.name_index)
            display = name_str or f"fn_{idx}"
            base = name_str or ""
            cname = "<orphan>"
        sig = method_signature(abc, idx)
        body = bodies_by_method.get(idx)
        if body is not None:
            dr: DisasmResult = disassemble_result(body.code, abc)
            lines = dr.lines(abc)
            complete = dr.complete
            err = dr.error
        else:
            lines = ["<abstract — no body>"]
            complete = True
            err = ""
        rec = MethodRecord(
            name=display,
            base_name=base,
            sig=sig,
            lines=lines,
            body_sha=_body_sha(lines),
            method_index=idx,
            param_count=m.param_count,
            return_type=m.return_type,
            complete=complete,
            disasm_error=err,
        )
        per_class.setdefault(cname, []).append(rec)

    # Assign unique match_keys within each class
    for cname, recs in per_class.items():
        # Group by (base_name or anon, param_count, return_type)
        groups: Dict[Tuple[str, int, int], List[MethodRecord]] = {}
        for rec in recs:
            # Anonymous orphans get a "#<method_index>/<arity>" match_key for
            # display and intra-file uniqueness ONLY. Cross-file matching for
            # those bodies is handled by _diff_anonymous_orphans (normalized
            # body hash, else added/removed/ambiguous) — never by comparing
            # this local index across files.
            name_part = rec.base_name if rec.base_name else f"#{rec.method_index}"
            gkey = (name_part, rec.param_count, rec.return_type)
            groups.setdefault(gkey, []).append(rec)

        for gkey, group in groups.items():
            if len(group) == 1:
                group[0].match_key = _format_match_key(gkey, 0, False)
            else:
                # Disambiguate overloads by body hash order for stability
                ordered = sorted(group, key=lambda r: (r.body_sha, r.method_index))
                for i, rec in enumerate(ordered):
                    rec.match_key = _format_match_key(gkey, i, True)

        # Final uniqueness pass (body-hash collisions among identical overloads)
        seen: Dict[str, int] = {}
        for rec in sorted(recs, key=lambda r: (r.match_key, r.method_index)):
            k = rec.match_key
            if k in seen:
                seen[k] += 1
                rec.match_key = f"{k}#{seen[k]}"
            else:
                seen[k] = 0

        out[cname] = recs

    return out


def _format_match_key(gkey: Tuple[str, int, int], occurrence: int, multi: bool) -> str:
    name, arity, ret = gkey
    base = f"{name}/{arity}"
    if multi:
        return f"{base}#{occurrence}"
    return base


def _diff_method_records(
    before: List[MethodRecord],
    after: List[MethodRecord],
    class_name: str,
    context_lines: int = 3,
) -> List[MethodDiff]:
    """Match method records across versions without dropping overloads.

    Two pipelines:

    * **Named methods** (class/script traits, initializers, nested functions
      with a parent-anchored name, or orphans that still carry a string-pool
      name) have real identity. They are matched by exact match key, then by
      identical body, then by (name, arity). Ordinal position is only a
      tie-break *within* the same name — never a cross-file identity.

    * **Genuinely unreferenced anonymous orphans** (no name, no trait, no
      newfunction owner) have no cross-file identity. They are paired only
      when their *normalized* bodies are identical. Leftovers become
      added/removed when one side is exhausted, or ``ambiguous`` when both
      sides have unmatched bodies — they are never force-paired by method
      index or ordinal position.
    """
    diffs: List[MethodDiff] = []

    named_b = [r for r in before if r.base_name]
    named_a = [r for r in after if r.base_name]
    anon_b = [r for r in before if not r.base_name]
    anon_a = [r for r in after if not r.base_name]

    # ------------------------------------------------------------------
    # Named pipeline
    # ------------------------------------------------------------------
    b_by_key = {r.match_key: r for r in named_b}
    a_by_key = {r.match_key: r for r in named_a}

    def _group_by_na(recs: List[MethodRecord]) -> Dict[Tuple[str, int], List[MethodRecord]]:
        g: Dict[Tuple[str, int], List[MethodRecord]] = {}
        for r in recs:
            # Nested functions: identity is anchored to the matched parent;
            # the "<nested fn k>" rank may shift when the parent's subtree is
            # reordered, so group by parent + arity, not by rank.
            name = re.sub(r"::<nested fn \d+>$", "::<nested fn>", r.base_name)
            g.setdefault((name, r.param_count), []).append(r)
        return g

    matched_b: Set[str] = set()
    matched_a: Set[str] = set()

    # Pass 1: exact match_key
    for key in sorted(set(b_by_key) & set(a_by_key)):
        rb, ra = b_by_key[key], a_by_key[key]
        matched_b.add(key)
        matched_a.add(key)
        diffs.append(_compare_records(rb, ra, class_name, context_lines))

    # Pass 2: recover by identical (normalized) body among leftovers that
    # share the same (name, arity, return type) — occurrence numbering may
    # shift on recompile, but pairing across *different* names would be a
    # false identity (e.g. two unrelated `returnvoid` stubs).
    leftover_b = [r for r in named_b if r.match_key not in matched_b]
    leftover_a = [r for r in named_a if r.match_key not in matched_a]

    def _ident(r: MethodRecord) -> Tuple[str, int, int]:
        return (r.base_name, r.param_count, r.return_type)

    a_by_sha: Dict[Tuple[str, int, int, str], List[MethodRecord]] = {}
    for r in leftover_a:
        a_by_sha.setdefault(_ident(r) + (_normalized_body_sha(r.lines),), []).append(r)
    still_b: List[MethodRecord] = []
    for rb in leftover_b:
        candidates = a_by_sha.get(_ident(rb) + (_normalized_body_sha(rb.lines),))
        hit = None
        for c in candidates or []:
            if c.match_key not in matched_a:
                hit = c
                break
        if hit is not None:
            matched_b.add(rb.match_key)
            matched_a.add(hit.match_key)
            diffs.append(_compare_records(rb, hit, class_name, context_lines))
        else:
            still_b.append(rb)
    still_a = [r for r in leftover_a if r.match_key not in matched_a]

    # Pass 3: match remaining named methods by (name, arity) — identity is
    # the name itself; method_index order is only a tie-break inside the
    # same (name, arity) group.
    gb = _group_by_na(still_b)
    ga = _group_by_na(still_a)
    for na in sorted(set(gb) | set(ga)):
        blist = sorted(gb.get(na, []), key=lambda r: r.method_index)
        alist = sorted(ga.get(na, []), key=lambda r: r.method_index)
        n = min(len(blist), len(alist))
        for i in range(n):
            diffs.append(_compare_records(blist[i], alist[i], class_name, context_lines))
        for rb in blist[n:]:
            diffs.append(_as_removed(rb, class_name))
        for ra in alist[n:]:
            diffs.append(_as_added(ra, class_name))

    # ------------------------------------------------------------------
    # Anonymous orphan pipeline (genuinely unreferenced bodies only)
    # ------------------------------------------------------------------
    diffs.extend(_diff_anonymous_orphans(anon_b, anon_a, class_name, context_lines))

    return diffs


def _diff_anonymous_orphans(
    before: List[MethodRecord],
    after: List[MethodRecord],
    class_name: str,
    context_lines: int,
) -> List[MethodDiff]:
    """Pair genuinely unreferenced anonymous methods without ordinal guessing.

    Identity evidence available for these bodies:

    1. identical *normalized* body (offset/label shifts from constant-pool
       width differences do not break the pairing);
    2. nothing else — no name, no trait, no newfunction owner, and local
       method indices are file-local, never a cross-file identity.

    So: pair (1); report one-sided leftovers as added/removed; if *both*
    sides still have unmatched bodies, report every leftover as
    ``ambiguous`` instead of forcing index/ordinal pairs.
    """
    diffs: List[MethodDiff] = []
    if not before and not after:
        return diffs

    a_by_norm: Dict[str, List[MethodRecord]] = {}
    for r in after:
        a_by_norm.setdefault(_normalized_body_sha(r.lines), []).append(r)

    matched_a: Set[str] = set()
    still_b: List[MethodRecord] = []
    for rb in before:
        hit = None
        for c in a_by_norm.get(_normalized_body_sha(rb.lines), []):
            if c.match_key not in matched_a:
                hit = c
                break
        if hit is not None:
            matched_a.add(hit.match_key)
            diffs.append(_compare_records(rb, hit, class_name, context_lines))
        else:
            still_b.append(rb)
    still_a = [r for r in after if r.match_key not in matched_a]

    if not still_b or not still_a:
        # One side exhausted: the rest are unambiguous adds / removes.
        for rb in sorted(still_b, key=lambda r: r.method_index):
            diffs.append(_as_removed(rb, class_name))
        for ra in sorted(still_a, key=lambda r: r.method_index):
            diffs.append(_as_added(ra, class_name))
        return diffs

    # Both sides have unmatched unreferenced bodies: no reliable identity
    # exists, so report the ambiguity explicitly rather than pairing by
    # method index or ordinal position.
    note = (
        f"correspondence ambiguous: {len(still_b)} baseline vs "
        f"{len(still_a)} candidate unreferenced method(s) with no reliable "
        f"identity (no name/trait/owner; bodies differ) — not paired, "
        f"not counted as confirmed changes"
    )
    for rb in sorted(still_b, key=lambda r: r.method_index):
        diffs.append(
            MethodDiff(
                key=_method_key(class_name, rb.match_key, rb.method_index),
                status="ambiguous",
                before_sig=rb.sig,
                before_body=rb.lines,
                before_disasm_complete=rb.complete,
                disasm_error=rb.disasm_error,
                note=note,
            )
        )
    for ra in sorted(still_a, key=lambda r: r.method_index):
        diffs.append(
            MethodDiff(
                key=_method_key(class_name, ra.match_key, ra.method_index),
                status="ambiguous",
                after_sig=ra.sig,
                after_body=ra.lines,
                after_disasm_complete=ra.complete,
                disasm_error=ra.disasm_error,
                note=note,
            )
        )
    return diffs


def _compare_records(
    rb: MethodRecord, ra: MethodRecord, class_name: str, context_lines: int
) -> MethodDiff:
    key = _method_key(class_name, ra.match_key or rb.match_key, ra.method_index)
    # Unchanged when canonical bodies match — ignores offset/label shifts from
    # constant-pool index width differences (same logic, different encoding).
    # Signature compare uses structural form (anonymous_N indices ignored).
    if (
        rb.complete
        and ra.complete
        and _sig_for_compare(rb.sig) == _sig_for_compare(ra.sig)
        and _normalize_body_lines(rb.lines) == _normalize_body_lines(ra.lines)
    ):
        return MethodDiff(
            key=key,
            status="unchanged",
            before_sig=rb.sig,
            after_sig=ra.sig,
            before_body=rb.lines,
            after_body=ra.lines,
            before_disasm_complete=rb.complete,
            after_disasm_complete=ra.complete,
        )
    # Unified diff on canonical lines: raw offsets/method indexes shift
    # together when a prelude or pool rewrite lands earlier in the file, which
    # would report hundreds of "changed" lines for a handful of real edits.
    # Raw bodies stay available via before_body/after_body for readers who
    # need real byte offsets. If only non-semantic differences remain after
    # normalize failed for incomplete bodies, fall through to changed with an
    # empty (or near-empty) unified diff.
    b_norm = _normalize_body_lines(rb.lines)
    a_norm = _normalize_body_lines(ra.lines)
    unified = list(
        difflib.unified_diff(
            b_norm,
            a_norm,
            fromfile=f"before:{class_name}.{rb.match_key}",
            tofile=f"after:{class_name}.{ra.match_key}",
            lineterm="",
            n=context_lines,
        )
    )
    added = sum(1 for ln in unified if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in unified if ln.startswith("-") and not ln.startswith("---"))
    err = rb.disasm_error or ra.disasm_error
    return MethodDiff(
        key=key,
        status="changed",
        before_sig=rb.sig,
        after_sig=ra.sig,
        before_body=rb.lines,
        after_body=ra.lines,
        unified=unified,
        added_lines=added,
        removed_lines=removed,
        before_disasm_complete=rb.complete,
        after_disasm_complete=ra.complete,
        disasm_error=err,
    )


def _as_removed(rb: MethodRecord, class_name: str) -> MethodDiff:
    return MethodDiff(
        key=_method_key(class_name, rb.match_key, rb.method_index),
        status="removed",
        before_sig=rb.sig,
        before_body=rb.lines,
        removed_lines=len(rb.lines),
        before_disasm_complete=rb.complete,
        disasm_error=rb.disasm_error,
    )


def _as_added(ra: MethodRecord, class_name: str) -> MethodDiff:
    return MethodDiff(
        key=_method_key(class_name, ra.match_key, ra.method_index),
        status="added",
        after_sig=ra.sig,
        after_body=ra.lines,
        added_lines=len(ra.lines),
        after_disasm_complete=ra.complete,
        disasm_error=ra.disasm_error,
    )


def _method_key(class_name: str, method_name: str, index: int) -> str:
    if method_name:
        return f"{class_name}.{method_name}"
    return f"{class_name}#{index}"


# ---------------------------------------------------------------------------
# Tag-level content diff
# ---------------------------------------------------------------------------


def diff_tags(before: SwfFile, after: SwfFile) -> List[TagChange]:
    """Content-level tag comparison (not just histogram counts).

    Aligns tag sequences by (code) via SequenceMatcher, then reports tags
    whose payload hash changed, plus pure adds/removes.
    """
    from .swf import TAG_NAMES

    seq_b = before.tag_sequence()
    seq_a = after.tag_sequence()
    codes_b = [t[0] for t in seq_b]
    codes_a = [t[0] for t in seq_a]

    changes: List[TagChange] = []
    sm = difflib.SequenceMatcher(a=codes_b, b=codes_a, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            for k in range(i2 - i1):
                cb, ca = seq_b[i1 + k], seq_a[j1 + k]
                if cb[2] != ca[2] or cb[1] != ca[1]:
                    changes.append(
                        TagChange(
                            kind="changed",
                            code=cb[0],
                            name=TAG_NAMES.get(cb[0], f"Tag{cb[0]}"),
                            index_before=i1 + k,
                            index_after=j1 + k,
                            size_before=cb[1],
                            size_after=ca[1],
                            sha_before=cb[2],
                            sha_after=ca[2],
                            detail="same tag code, different payload",
                        )
                    )
        elif op == "replace":
            # Pair up overlapping region as changes when codes match, else add/remove
            len_b, len_a = i2 - i1, j2 - j1
            paired = min(len_b, len_a)
            for k in range(paired):
                cb, ca = seq_b[i1 + k], seq_a[j1 + k]
                if cb[0] == ca[0] and (cb[2] != ca[2] or cb[1] != ca[1]):
                    changes.append(
                        TagChange(
                            kind="changed",
                            code=cb[0],
                            name=TAG_NAMES.get(cb[0], f"Tag{cb[0]}"),
                            index_before=i1 + k,
                            index_after=j1 + k,
                            size_before=cb[1],
                            size_after=ca[1],
                            sha_before=cb[2],
                            sha_after=ca[2],
                            detail="tag replaced during align",
                        )
                    )
                elif cb[0] != ca[0]:
                    changes.append(
                        TagChange(
                            kind="removed",
                            code=cb[0],
                            name=TAG_NAMES.get(cb[0], f"Tag{cb[0]}"),
                            index_before=i1 + k,
                            size_before=cb[1],
                            sha_before=cb[2],
                            detail="replaced by different tag code",
                        )
                    )
                    changes.append(
                        TagChange(
                            kind="added",
                            code=ca[0],
                            name=TAG_NAMES.get(ca[0], f"Tag{ca[0]}"),
                            index_after=j1 + k,
                            size_after=ca[1],
                            sha_after=ca[2],
                            detail="replaces a different tag code",
                        )
                    )
            for k in range(paired, len_b):
                cb = seq_b[i1 + k]
                changes.append(
                    TagChange(
                        kind="removed",
                        code=cb[0],
                        name=TAG_NAMES.get(cb[0], f"Tag{cb[0]}"),
                        index_before=i1 + k,
                        size_before=cb[1],
                        sha_before=cb[2],
                    )
                )
            for k in range(paired, len_a):
                ca = seq_a[j1 + k]
                changes.append(
                    TagChange(
                        kind="added",
                        code=ca[0],
                        name=TAG_NAMES.get(ca[0], f"Tag{ca[0]}"),
                        index_after=j1 + k,
                        size_after=ca[1],
                        sha_after=ca[2],
                    )
                )
        elif op == "delete":
            for k in range(i1, i2):
                cb = seq_b[k]
                changes.append(
                    TagChange(
                        kind="removed",
                        code=cb[0],
                        name=TAG_NAMES.get(cb[0], f"Tag{cb[0]}"),
                        index_before=k,
                        size_before=cb[1],
                        sha_before=cb[2],
                    )
                )
        elif op == "insert":
            for k in range(j1, j2):
                ca = seq_a[k]
                changes.append(
                    TagChange(
                        kind="added",
                        code=ca[0],
                        name=TAG_NAMES.get(ca[0], f"Tag{ca[0]}"),
                        index_after=k,
                        size_after=ca[1],
                        sha_after=ca[2],
                    )
                )
    return changes


# ---------------------------------------------------------------------------
# Main diff
# ---------------------------------------------------------------------------


def _load_abc_from_swf(
    swf: SwfFile,
) -> List[Tuple[DoAbcBlock, Optional[AbcFile], Optional[str]]]:
    """Returns (block, abc_or_None, error_or_None)."""
    out = []
    for block in swf.doabc_blocks():
        abc, err = parse_abc_partial(block.abc_bytes, source_name=block.name or f"block{block.index}")
        if block.tag_truncated:
            err = err or "DoABC tag truncated"
            if abc is not None:
                abc.complete = False
                abc.parse_error = abc.parse_error or "DoABC tag truncated"
        out.append((block, abc, err))
    return out


def diff_swfs(
    before_path: str,
    after_path: str,
    *,
    include_unchanged: bool = False,
    max_body_diff_lines: int = 400,
    progress: Optional[Callable[[str], None]] = None,
) -> DiffResult:
    def _p(msg: str) -> None:
        if progress is not None:
            progress(msg)

    _p(f"loading baseline: {before_path}")
    before = load_swf(before_path)
    _p(
        f"baseline loaded: {before.signature} v{before.version}, "
        f"{len(before.tags)} tags, {len(before.doabc_blocks())} DoABC block(s)"
    )
    _p(f"loading candidate: {after_path}")
    after = load_swf(after_path)
    _p(
        f"candidate loaded: {after.signature} v{after.version}, "
        f"{len(after.tags)} tags, {len(after.doabc_blocks())} DoABC block(s)"
    )

    incomplete: List[str] = []
    if before.truncated_tags:
        incomplete.append(f"baseline tag stream truncated: {before.path}")
    if after.truncated_tags:
        incomplete.append(f"candidate tag stream truncated: {after.path}")
    # Informational notes (container provenance, MochiCrypt decryption, …)
    # describe *where* the payload came from, not a parse defect: they are
    # surfaced in the report's Notes section but never make the analysis
    # incomplete.
    info_notes: List[str] = []
    for n in before.notes:
        if n.startswith("info:"):
            info_notes.append(f"baseline: {n}")
            continue
        incomplete.append(f"baseline: {n}")
    for n in after.notes:
        if n.startswith("info:"):
            info_notes.append(f"candidate: {n}")
            continue
        incomplete.append(f"candidate: {n}")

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

    result.notes.extend(info_notes)

    # Outer container (ZIP/APK inventory + manifest, or PE sections/overlay).
    # Failures are notes only — a packaging-layer gap never marks the
    # bytecode analysis incomplete by itself.
    try:
        from .container_diff import diff_containers

        _p("diffing outer container ...")
        result.container = diff_containers(before_path, after_path)
        for n in result.container.notes:
            result.notes.append(f"container: {n}")
        if result.container.kind == "zip":
            _p(
                f"container zip: +{result.container.files_added} "
                f"/ −{result.container.files_removed} "
                f"/ ~{result.container.files_changed} member(s), "
                f"{len(result.container.manifest)} manifest delta(s)"
            )
        elif result.container.kind == "pe":
            _p(
                f"container pe: {len(result.container.sections_before)}→"
                f"{len(result.container.sections_after)} sections, "
                f"overlay {result.container.overlay_size_before}→"
                f"{result.container.overlay_size_after}"
            )
    except Exception as e:  # noqa: BLE001 — container layer must not abort
        result.notes.append(f"container diff failed: {e}")

    # Tag content-level diff
    _p("aligning tag streams ...")
    result.tag_changes = diff_tags(before, after)
    _p(f"tag alignment done: {len(result.tag_changes)} changed tag region(s)")

    _p("parsing ABC constant pools / method tables ...")
    abc_pairs_b = _load_abc_from_swf(before)
    abc_pairs_a = _load_abc_from_swf(after)
    _p(
        f"ABC parse done: {len(abc_pairs_b)} baseline block(s), "
        f"{len(abc_pairs_a)} candidate block(s)"
    )

    for bb, ab, err in abc_pairs_b:
        if err or ab is None or (ab is not None and not ab.complete):
            msg = f"before block {bb.index} ({bb.name!r}): ABC parse failed: {err or (ab.parse_error if ab else '?')}"
            result.notes.append(msg)
            incomplete.append(msg)
    for bb, ab, err in abc_pairs_a:
        if err or ab is None or (ab is not None and not ab.complete):
            msg = f"after block {bb.index} ({bb.name!r}): ABC parse failed: {err or (ab.parse_error if ab else '?')}"
            result.notes.append(msg)
            incomplete.append(msg)

    # Pair blocks by name when possible, else by index
    pairs: List[
        Tuple[
            int,
            Optional[Tuple[DoAbcBlock, Optional[AbcFile]]],
            Optional[Tuple[DoAbcBlock, Optional[AbcFile]]],
        ]
    ] = []

    # Pairing strategy (three passes):
    #   1. identical non-empty DoABC names (HF PC: "frame1"/"frame2");
    #   2. largest class-name overlap — HFX APKs split the game across DoABC
    #      blocks with unrelated/auto-generated names, so names are useless
    #      there while the shared class set identifies the real code block;
    #   3. positional (index) fallback — preserves legacy behaviour when
    #      neither names nor classes can identify a counterpart.
    def _class_set(abc: Optional[AbcFile]) -> set:
        if abc is None:
            return set()
        try:
            return set(abc.class_names())
        except Exception:  # noqa: BLE001 — a broken class table must not abort
            return set()

    sets_b = [_class_set(ab) for _bb, ab, _e in abc_pairs_b]
    sets_a = [_class_set(aa) for _ba, aa, _e in abc_pairs_a]

    paired_b: Set[int] = set()
    used_a: Set[int] = set()

    # Pass 1: exact name match (both sides must carry a non-empty name).
    for i, (bb, ab, _e) in enumerate(abc_pairs_b):
        if not bb.name:
            continue
        for j, (ba, aa, _ea) in enumerate(abc_pairs_a):
            if j in used_a or not ba.name:
                continue
            if ba.name == bb.name:
                used_a.add(j)
                paired_b.add(i)
                pairs.append((i, (bb, ab), (ba, aa)))
                break

    # Pass 2: class-set overlap for everything still unpaired.
    for i, (bb, ab, _e) in enumerate(abc_pairs_b):
        if i in paired_b:
            continue
        best_j: Optional[int] = None
        best_ov = 0
        for j, (ba, aa, _ea) in enumerate(abc_pairs_a):
            if j in used_a:
                continue
            ov = len(sets_b[i] & sets_a[j])
            if ov > best_ov:
                best_ov = ov
                best_j = j
        if best_j is not None:
            used_a.add(best_j)
            paired_b.add(i)
            ba, aa, _ = abc_pairs_a[best_j]
            pairs.append((i, (bb, ab), (ba, aa)))

    # Pass 3: positional fallback (legacy behaviour) for leftover baseline
    # blocks that still have a same-index candidate available.
    for i, (bb, ab, _e) in enumerate(abc_pairs_b):
        if i in paired_b:
            continue
        if i < len(abc_pairs_a) and i not in used_a:
            used_a.add(i)
            paired_b.add(i)
            ba, aa, _ = abc_pairs_a[i]
            pairs.append((i, (bb, ab), (ba, aa)))

    # Keep baseline order stable, then append blocks that could not be paired
    # on either side: unmatched baseline blocks are *removed* blocks, unmatched
    # candidate blocks are *added* blocks.  (Without the baseline loop a mod
    # that deletes a DoABC block would silently drop it from the report.)
    pairs.sort(key=lambda t: t[0])
    for i, (bb, ab, _e) in enumerate(abc_pairs_b):
        if i not in paired_b:
            pairs.append((len(pairs), (bb, ab), None))
    for j, (ba, aa, _e) in enumerate(abc_pairs_a):
        if j not in used_a:
            pairs.append((len(pairs), None, (ba, aa)))

    for idx, pb, pa in pairs:
        _label = (pb or pa)[0].name or f"block {idx}"
        _p(
            f"disassembling + matching {len(pairs)} block(s): "
            f"now [{idx + 1}/{len(pairs)}] {_label!r} ..."
        )
        if pb is None and pa is not None:
            bb, ab = pa
            bd = AbcBlockDiff(
                index=idx,
                name_before="",
                name_after=bb.name,
                sha_before="",
                sha_after=bb.abc_sha256,
                identical=False,
                after_complete=bool(ab and ab.complete),
            )
            if ab is None:
                bd.after_complete = False
                bd.notes.append("ABC parse failed for added block")
                result.blocks.append(bd)
                continue
            classes = _extract_class_methods(ab)
            for cname in sorted(classes):
                cd = ClassDiff(name=cname, status="added")
                for rec in classes[cname]:
                    cd.method_diffs.append(_as_added(rec, cname))
                    cd.after_methods[rec.match_key] = rec.sig
                bd.classes.append(cd)
                bd.methods_added += len(classes[cname])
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
                before_complete=bool(ab and ab.complete),
            )
            if ab is None:
                bd.before_complete = False
                bd.notes.append("ABC parse failed for removed block")
                result.blocks.append(bd)
                continue
            classes = _extract_class_methods(ab)
            for cname in sorted(classes):
                cd = ClassDiff(name=cname, status="removed")
                for rec in classes[cname]:
                    cd.method_diffs.append(_as_removed(rec, cname))
                    cd.before_methods[rec.match_key] = rec.sig
                bd.classes.append(cd)
                bd.methods_removed += len(classes[cname])
            bd.strings_removed = sorted(set(ab.all_strings()))
            result.blocks.append(bd)
            result.strings_removed = sorted(set(result.strings_removed) | set(bd.strings_removed))
            continue

        assert pb is not None and pa is not None
        bb, ab = pb
        ba, aa = pa
        identical = bb.abc_sha256 == ba.abc_sha256 and ab is not None and aa is not None and ab.sha256 == aa.sha256
        bd = AbcBlockDiff(
            index=idx,
            name_before=bb.name,
            name_after=ba.name,
            sha_before=bb.abc_sha256,
            sha_after=ba.abc_sha256,
            identical=identical,
            before_complete=bool(ab and ab.complete),
            after_complete=bool(aa and aa.complete),
        )
        if ab is None or aa is None:
            bd.notes.append("ABC parse failed on one side — block diff incomplete")
            incomplete.append(f"block {idx}: ABC parse failed on one side")
            result.blocks.append(bd)
            continue
        if not ab.complete:
            incomplete.append(f"block {idx} baseline incomplete: {ab.parse_error}")
        if not aa.complete:
            incomplete.append(f"block {idx} candidate incomplete: {aa.parse_error}")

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
            for rec in cls_a[cname]:
                md = _as_added(rec, cname)
                cd.method_diffs.append(md)
                cd.after_methods[rec.match_key] = rec.sig
                if not rec.complete:
                    msg = f"incomplete disassembly in {md.key}: {rec.disasm_error or 'unknown'}"
                    if cname == "<orphan>":
                        bd.notes.append(msg + " (unreferenced orphan body)")
                    else:
                        incomplete.append(msg)
            bd.classes.append(cd)
            bd.methods_added += len(cls_a[cname])

        for cname in sorted(names_cb - names_ca):
            cd = ClassDiff(name=cname, status="removed")
            for rec in cls_b[cname]:
                md = _as_removed(rec, cname)
                cd.method_diffs.append(md)
                cd.before_methods[rec.match_key] = rec.sig
                if not rec.complete:
                    msg = f"incomplete disassembly in {md.key}: {rec.disasm_error or 'unknown'}"
                    if cname == "<orphan>":
                        bd.notes.append(msg + " (unreferenced orphan body)")
                    else:
                        incomplete.append(msg)
            bd.classes.append(cd)
            bd.methods_removed += len(cls_b[cname])

        for cname in sorted(names_cb & names_ca):
            method_diffs = _diff_method_records(cls_b[cname], cls_a[cname], cname)
            real = [m for m in method_diffs if m.status in ("added", "removed", "changed")]
            amb = [m for m in method_diffs if m.status == "ambiguous"]
            unchanged_n = sum(1 for m in method_diffs if m.status == "unchanged")
            bd.methods_unchanged += unchanged_n
            bd.methods_changed += sum(1 for m in real if m.status == "changed")
            bd.methods_added += sum(1 for m in real if m.status == "added")
            bd.methods_removed += sum(1 for m in real if m.status == "removed")
            bd.methods_ambiguous += len(amb)
            # surface disasm incompleteness — only fail analysis for methods
            # that are actually owned by a class/script. Unreferenced <orphan>
            # trailing bodies (padding/packing artifacts) go to notes only.
            for m in method_diffs:
                if not m.before_disasm_complete or not m.after_disasm_complete:
                    msg = (
                        f"incomplete disassembly in {m.key}: "
                        f"{m.disasm_error or 'unknown'}"
                    )
                    if cname == "<orphan>" or m.key.startswith("<orphan>"):
                        bd.notes.append(msg + " (unreferenced orphan body)")
                    else:
                        incomplete.append(msg)
            if not real and not amb and not include_unchanged:
                continue
            # A class with confirmed add/remove/change is "changed"; a class
            # with only unresolved orphan correspondences is "ambiguous"
            # (never presented as a confirmed change).
            if real:
                status = "changed"
            elif amb:
                status = "ambiguous"
            else:
                status = "unchanged"
            cd = ClassDiff(
                name=cname,
                status=status,
                before_methods={r.match_key: r.sig for r in cls_b[cname]},
                after_methods={r.match_key: r.sig for r in cls_a[cname]},
                method_diffs=method_diffs if include_unchanged else (real + amb),
            )
            bd.classes.append(cd)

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

    # Completeness — two independent dimensions:
    #   * structural: parse / disassembly / truncation failures
    #   * matching:   unresolved (ambiguous) orphan correspondences
    # analysis_complete is True only when BOTH are clean.
    if incomplete:
        # de-dup while preserving order
        seen: Set[str] = set()
        for reason in incomplete:
            if reason not in seen:
                seen.add(reason)
                result.incomplete_reasons.append(reason)
    ambiguous_total = sum(b.methods_ambiguous for b in result.blocks)
    result.analysis_complete = not result.incomplete_reasons and ambiguous_total == 0

    from .risk import assess_diff, build_verdict

    _p("attributing added string usage in candidate ABCs ...")
    # Only attribute strings that can produce a risk finding (URL / shell /
    # credential / C2 patterns) — a single multi-needle pass over candidate
    # ABCs; everything else is reported without usage sites.
    from .risk import SUSPICIOUS_STRING_RES, URL_RE, attribute_string_usage

    _usage_needles: List[str] = []
    _seen_needles: Set[str] = set()
    for s in result.strings_added:
        if not s or s in _seen_needles:
            continue
        if URL_RE.search(s) or any(
            re.search(pat, s, re.I) for pat, _sev, _msg in SUSPICIOUS_STRING_RES
        ):
            _seen_needles.add(s)
            _usage_needles.append(s)
    if _usage_needles:
        abcs_after_pairs: List[Tuple[int, AbcFile]] = [
            (bb.index, ab)
            for bb, ab, err in abc_pairs_a
            if ab is not None and not err
        ]
        result.string_usage = attribute_string_usage(
            abcs_after_pairs, _usage_needles
        )
        _p(
            f"string usage attributed for {len(result.string_usage)} suspicious "
            f"string(s)"
        )

    _p("assessing risks and building verdict ...")
    result.risks = assess_diff(
        result, before, after, string_usage=result.string_usage
    )
    result.verdict = build_verdict(result, before, after)
    if result.incomplete_reasons:
        # Structural failure: no trustworthy conclusion at all.
        result.verdict.status = "partial"
        if result.verdict.category != "identical":
            result.verdict.category = "analysis_incomplete"
        for r in result.incomplete_reasons[:20]:
            if r not in result.verdict.limitations:
                result.verdict.limitations.append(r)
        result.verdict.summary = (
            "Analysis incomplete — partial parse means this result must not be "
            "treated as a full comparison. "
            + result.verdict.summary
        )
    elif ambiguous_total:
        # Matching gap only: keep the evidence-based risk category, but the
        # run is partial and the unresolved methods are called out.
        result.verdict.status = "partial"
        note = (
            f"Matching incomplete: {ambiguous_total} unreferenced method "
            f"correspondence(s) could not be resolved and are reported as "
            f"ambiguous (excluded from confirmed change counts)."
        )
        if note not in result.verdict.summary:
            result.verdict.summary = note + " " + result.verdict.summary
    _c = result.summary_counts()
    _p(
        "analysis finished: "
        f"changed={_c['methods_changed']} added={_c['methods_added']} "
        f"removed={_c['methods_removed']} unchanged={_c['methods_unchanged']} "
        f"ambiguous={_c['methods_ambiguous']} risks={_c['risks']}"
    )
    return result


def tag_census_diff(before: SwfFile, after: SwfFile) -> List[Tuple[str, int, int]]:
    keys = sorted(set(before.tag_histogram) | set(after.tag_histogram))
    rows = []
    for k in keys:
        rows.append(
            (
                _tag_name(k),
                before.tag_histogram.get(k, 0),
                after.tag_histogram.get(k, 0),
            )
        )
    return rows


def _tag_name(code: int) -> str:
    from .swf import TAG_NAMES

    return TAG_NAMES.get(code, f"Tag{code}")
