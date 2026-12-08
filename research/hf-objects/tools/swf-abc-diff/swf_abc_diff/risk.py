"""Heuristic risk assessment for HF/HFX mod bytecode diffs.

These are *indicators*, not proof of malice. A finding means:
  "inspect this manually before trusting the binary."

Verdict rules (see build_verdict):
  * "no suspicious changes detected" is NOT "verified safe".
  * This tool never claims verified-safe; it reports what it compared and
    what it could not compare.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Sequence, Set, Tuple

from .abc import AbcFile, CONSTANT_MULTINAME, CONSTANT_MULTINAME_A, CONSTANT_QNAME, CONSTANT_QNAME_A, CONSTANT_RTQNAME, CONSTANT_RTQNAME_A, CONSTANT_TYPE_NAME, Multiname
from .diff import AnalysisVerdict, DiffResult, RiskFinding
from .disasm import disassemble, method_signature
from .swf import SwfFile

# Flash Player APIs commonly abused for exfiltration / remote load / FS access
SUSPICIOUS_APIS = {
    # Networking / exfiltration
    "navigateToURL": "critical",
    "sendToURL": "critical",
    "URLLoader": "high",
    "URLRequest": "medium",
    "Socket": "critical",
    "SecureSocket": "critical",
    "XMLSocket": "critical",
    "DynamicTLSSocket": "critical",
    "NetConnection": "high",
    "NetStream": "medium",
    "HTTPService": "high",
    "XML": "low",
    # Filesystem / local persistence
    "File": "high",
    "FileMode": "high",
    "FileStream": "critical",
    "FileReference": "high",
    "FileReferenceList": "high",
    "SharedObject": "medium",
    # External interface (JS bridge)
    "ExternalInterface": "high",
    # Local connection / cross-sandbox
    "LocalConnection": "medium",
    # Loader of remote SWFs
    "Loader": "medium",
    "LoaderInfo": "low",
    # System / env
    "System": "low",
    "Capabilities": "low",
    "getTimer": "info",
    # Application domain / reflection often used by injectors
    "getDefinitionByName": "medium",
    "getQualifiedClassName": "low",
    "describeType": "medium",
    "ApplicationDomain": "medium",
    "Security": "low",
    "SecurityDomain": "medium",
    "PolicyFileRequest": "medium",
    # Clipboard
    "Clipboard": "medium",
    "Keyboard": "low",
    "MouseEvent": "low",
}

# String patterns that deserve attention in ADDED constants only
SUSPICIOUS_STRING_RES: Sequence[tuple[str, str, str]] = (
    (r"https?://", "high", "Added URL string"),
    (r"ftp://", "high", "Added FTP URL string"),
    (r"ws://|wss://", "high", "Added WebSocket URL string"),
    (r"\\\\|file://", "high", "Added local file path / UNC path"),
    (r"powershell|cmd\.exe|/bin/sh|bash -i", "critical", "Added shell/interpreter reference"),
    (r"base64", "medium", "Added base64 reference (commonly used to smuggle payloads)"),
    (r"eval\s*\(|getDefinitionByName", "medium", "Added dynamic evaluation / reflection reference"),
    (r"keylog|password|passwd|credential|token|cookie", "high", "Added credential-related string"),
    (r"startup|autostart|registry|Run\\", "high", "Added persistence-related string"),
    (r"inject|payload|shellcode|exploit|crack|patch", "medium", "Added security-sensitive keyword"),
    # Word-boundary required: bare "c2" matches AS local names like _loc2_/_loc24_.
    # Lookaround keeps c2_server / C2.example matching while rejecting loc2/xc2/loc24.
    (r"beacon|(?<![A-Za-z0-9])c2(?![0-9])|\bexfil", "critical", "Added C2/exfiltration keyword"),
)

URL_RE = re.compile(r"https?://[^\s\"'<>]+", re.I)
IP_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")

# Well-known legitimate hosts that mods often legitimately reference —
# still reported, but downgraded with an explanatory note.
BENIGN_URL_HINTS = (
    "ztage.com",
    "herofighter.com",
    "hf-empire.com",
    "facebook.com",
    "youtube.com",
    "github.com",
    "adobe.com",
    "macromedia.com",
    "mozilla.org",
    "w3.org",
    "aliyun.com",
)


def _evidence_from_method(m, *, side: str = "after", max_lines: int = 6) -> str:
    body = m.after_body if side == "after" else m.before_body
    head = body[:max_lines]
    return f"{m.key}\n" + "\n".join(head)


def _multiname_name_index(m: Multiname) -> Optional[int]:
    """String-pool index of the multiname's local name, when it has one."""
    k = m.kind
    if k in (CONSTANT_QNAME, CONSTANT_QNAME_A):
        return m.b
    if k in (CONSTANT_RTQNAME, CONSTANT_RTQNAME_A):
        return m.a
    if k in (CONSTANT_MULTINAME, CONSTANT_MULTINAME_A):
        return m.a
    if k == CONSTANT_TYPE_NAME:
        return None  # base is a multiname index, not a string
    return None


def attribute_string_usage(
    abcs: Sequence[Tuple[int, AbcFile]],
    needles: Sequence[str],
    *,
    max_hits: int = 12,
) -> Dict[str, List[str]]:
    """Locate bytecode/pool references for many needles in a single pass.

    One walk over each ABC's constant pool, multinames, namespaces, method
    names, metadata, and method bodies — never re-disassembles per needle.
    Returns ``needle → [site, …]``; a needle absent from the map (or mapped
    to ``[]``) is pool-only with no scanned reference.
    """
    out: Dict[str, List[str]] = {n: [] for n in needles if n}
    if not out:
        return out
    # Fast membership: exact needles plus length threshold for substring match
    exact = set(out)
    min_sub = min((len(n) for n in exact), default=0)
    # Substring needles only useful when reasonably long (avoid O(n·m) noise)
    sub = [n for n in exact if len(n) >= 16]

    def _matches(s: str) -> List[str]:
        if not s:
            return []
        hits = []
        if s in exact:
            hits.append(s)
        for n in sub:
            if n != s and n in s:
                hits.append(n)
        return hits

    for block_index, abc in abcs:
        cp = abc.constant_pool
        # string pool index → needles that match the string at that index
        idx_to_needles: Dict[int, List[str]] = {}
        for i, s in enumerate(cp.strings):
            for n in _matches(s):
                idx_to_needles.setdefault(i, []).append(n)
        if not idx_to_needles:
            continue

        def _add(idx: int, site: str) -> None:
            entry = f"block {block_index}: {site}"
            for n in idx_to_needles.get(idx, ()):
                hits = out.setdefault(n, [])
                if entry not in hits and len(hits) < max_hits:
                    hits.append(entry)

        for mi, m in enumerate(cp.multinames):
            if m is None:
                continue
            ni = _multiname_name_index(m)
            if ni is not None and ni in idx_to_needles:
                _add(ni, f"multiname #{mi} {cp.multiname_str(mi)!r}")
        for ns_i, ns in enumerate(cp.namespaces):
            if ns is not None and ns.name_index in idx_to_needles:
                _add(ns.name_index, f"namespace #{ns_i} {cp.string(ns.name_index)!r}")
        for i, m in enumerate(abc.methods):
            if m.name_index in idx_to_needles:
                _add(m.name_index, f"method_info #{i} name={cp.string(m.name_index)!r}")
        for i, md in enumerate(abc.metadata):
            if md.name_index in idx_to_needles:
                _add(md.name_index, f"metadata #{i} name={cp.string(md.name_index)!r}")
            for key_i, val_i in md.items:
                if key_i in idx_to_needles:
                    _add(key_i, f"metadata #{i} key")
                if val_i in idx_to_needles:
                    _add(val_i, f"metadata #{i} value")

        # One disassembly pass per body for ALL needles
        for body in abc.bodies:
            if all(len(v) >= max_hits for v in out.values()):
                break
            try:
                insns = disassemble(body.code, abc)
            except Exception:  # noqa: BLE001 — a broken body must not abort
                continue
            sig = method_signature(abc, body.method)
            for ins in insns:
                for kind, val in zip(ins.operand_kinds, ins.operands):
                    if kind == "string" and val in idx_to_needles:
                        _add(val, f"method {sig} @{ins.name} string#{val}")
    return out


def _usage_note(usage: Sequence[str], needle: str) -> str:
    if usage:
        shown = "; ".join(usage[:6])
        more = "" if len(usage) <= 6 else f" (+{len(usage) - 6} more)"
        return f"used at: {shown}{more}"
    return (
        "constant-pool-only: present in the candidate DoABC string pool but "
        "no pushstring / multiname / namespace / method-name reference found "
        "in any scanned method body"
    )


def _scan_strings_for_risk(
    strings: Sequence[str],
    prefix: str,
    baseline_strings: Optional[Set[str]] = None,
    string_usage: Optional[Dict[str, List[str]]] = None,
) -> List[RiskFinding]:
    findings: List[RiskFinding] = []
    seen_urls: Set[str] = set()
    # URLs already reported through the "Added <X> string" pattern findings
    # below — suppressing the separate category="url" entry for the same URL
    # avoids duplicate findings for one piece of evidence.
    urls_in_string_findings: Set[str] = set()
    base = baseline_strings or set()
    usage_map = string_usage or {}
    for s in strings:
        # Only flag strings that are NEW relative to baseline when baseline given
        if baseline_strings is not None and s in base:
            continue
        for pattern, severity, message in SUSPICIOUS_STRING_RES:
            if re.search(pattern, s, re.I):
                s_urls = set(URL_RE.findall(s))
                # Exact duplicate of an already-reported URL string — one
                # finding per distinct URL is enough.
                if (
                    s_urls
                    and s_urls <= urls_in_string_findings
                    and s.strip() in s_urls
                ):
                    break
                detail = prefix
                sev = severity
                if severity in ("high", "critical") and any(
                    h in s.lower() for h in BENIGN_URL_HINTS
                ):
                    sev = "medium"
                    detail = (
                        prefix
                        + " — host matches a well-known HF/Adobe/community domain; "
                        "still confirm it is intentional"
                    )
                usage = usage_map.get(s) or usage_map.get(s.strip()) or []
                detail = f"{detail}; {_usage_note(usage, s)}"
                findings.append(
                    RiskFinding(
                        severity=sev,
                        category="suspicious_string",
                        message=f"{message}: {s[:200]!r}",
                        detail=detail,
                        evidence=(
                            repr(s[:300])
                            + (("\n" + "\n".join(usage[:6])) if usage else "")
                        ),
                        confirmed=True,  # fact: string is present and new
                    )
                )
                # This finding already carries the URL(s) as evidence.
                urls_in_string_findings |= s_urls
                break
        for m in URL_RE.findall(s):
            if m in urls_in_string_findings or m in seen_urls:
                continue
            seen_urls.add(m)
            sev = "high"
            detail = prefix
            if any(h in m.lower() for h in BENIGN_URL_HINTS):
                sev = "medium"
                detail = prefix + " — known/community host"
            usage = usage_map.get(s) or usage_map.get(m) or []
            detail = f"{detail}; {_usage_note(usage, m)}"
            findings.append(
                RiskFinding(
                    severity=sev,
                    category="url",
                    message=f"URL present: {m}",
                    detail=detail,
                    evidence=m + (("\n" + "\n".join(usage[:6])) if usage else ""),
                    confirmed=True,
                )
            )
        for m in IP_RE.findall(s):
            # Skip version-like 0.0.0.0 noise partially — still report
            findings.append(
                RiskFinding(
                    severity="medium",
                    category="ip_address",
                    message=f"IP-like literal: {m}",
                    detail=prefix,
                    evidence=m,
                    confirmed=True,
                )
            )
    return findings


def _collect_baseline_strings(result: DiffResult) -> Set[str]:
    """Strings present in before bodies / removed set = baseline universe.

    We approximate the baseline constant-pool universe as:
      strings_removed ∪ (strings that did not appear as added).
    Actually we need full baseline pools — reconstruct from method bodies is
    incomplete; instead use: anything not in strings_added is treated as
    baseline-present when checking added strings. Full pool comparison uses
    strings_added as the only new set (by definition strings_added = A - B).
    So every string in strings_added is new. Baseline set for filtering is
    empty for added-string scan (they're already new by construction).
    """
    return set()


def _scan_class_for_apis(cls, direction: str) -> List[RiskFinding]:
    findings: List[RiskFinding] = []
    for m in cls.method_diffs:
        body = m.after_body if direction == "added" else m.before_body
        for line in body:
            for api, sev in SUSPICIOUS_APIS.items():
                if re.search(rf"\b{re.escape(api)}\b", line):
                    findings.append(
                        RiskFinding(
                            severity=sev if sev != "info" else "low",
                            category="api_reference",
                            message=f"{direction} code references {api}: {m.key}",
                            detail=line.strip(),
                            evidence=_evidence_from_method(m, side=direction),
                            confirmed=True,
                        )
                    )
    return findings


def _diff_api_surface(result: DiffResult) -> List[RiskFinding]:
    """Count suspicious API mentions in before/after bodies of compared methods."""
    before_hits: Dict[str, int] = {}
    after_hits: Dict[str, int] = {}
    after_locations: Dict[str, str] = {}
    for b in result.blocks:
        for c in b.classes:
            for m in c.method_diffs:
                for line in m.before_body:
                    for api in SUSPICIOUS_APIS:
                        if re.search(rf"\b{re.escape(api)}\b", line):
                            before_hits[api] = before_hits.get(api, 0) + 1
                for line in m.after_body:
                    for api in SUSPICIOUS_APIS:
                        if re.search(rf"\b{re.escape(api)}\b", line):
                            after_hits[api] = after_hits.get(api, 0) + 1
                            after_locations.setdefault(api, f"{m.key}: {line.strip()}")

    findings: List[RiskFinding] = []
    for api in sorted(set(before_hits) | set(after_hits)):
        b, a = before_hits.get(api, 0), after_hits.get(api, 0)
        if a > b:
            sev = SUSPICIOUS_APIS.get(api, "medium")
            loc = after_locations.get(api, "")
            findings.append(
                RiskFinding(
                    severity=sev,
                    category="api_increase",
                    message=f"API reference count increased for {api}: {b} → {a}",
                    detail="New occurrences appear in changed/added method bodies relative to baseline.",
                    evidence=loc,
                    confirmed=True,
                )
            )
        elif b > a and a == 0:
            findings.append(
                RiskFinding(
                    severity="info",
                    category="api_decrease",
                    message=f"API reference removed: {api} ({b} → 0)",
                    confirmed=True,
                )
            )
    return findings


def _debug_opcode_check(result: DiffResult) -> List[RiskFinding]:
    before_n = after_n = 0
    for b in result.blocks:
        for c in b.classes:
            for m in c.method_diffs:
                before_n += sum(
                    1
                    for ln in m.before_body
                    if "debugfile" in ln or "debugline" in ln or re.search(r": debug\b", ln)
                )
                after_n += sum(
                    1
                    for ln in m.after_body
                    if "debugfile" in ln or "debugline" in ln or re.search(r": debug\b", ln)
                )
    if after_n > before_n * 2 and after_n > before_n + 20:
        return [
            RiskFinding(
                severity="low",
                category="debug_opcodes",
                message=f"Debug opcode mentions rose {before_n} → {after_n} in changed methods",
                confirmed=True,
            )
        ]
    return []


def _tag_change_findings(result: DiffResult) -> List[RiskFinding]:
    findings: List[RiskFinding] = []
    if not result.tag_changes:
        return findings
    by_kind: Dict[str, List] = {"added": [], "removed": [], "changed": []}
    for t in result.tag_changes:
        by_kind.setdefault(t.kind, []).append(t)
    # Binary data / DefineBinaryData additions are notable
    bin_adds = [t for t in by_kind.get("added", []) if t.code == 87]
    if bin_adds:
        findings.append(
            RiskFinding(
                severity="medium",
                category="tag_change",
                message=f"{len(bin_adds)} DefineBinaryData tag(s) added",
                detail="Embedded binary blobs can carry payloads; inspect extracted data.",
                evidence="; ".join(f"#{t.index_after} size={t.size_after}" for t in bin_adds[:5]),
                confirmed=True,
            )
        )
    # Any DoABC add/remove
    abc_changes = [
        t
        for t in result.tag_changes
        if t.code in (72, 82) and t.kind in ("added", "removed")
    ]
    if abc_changes:
        findings.append(
            RiskFinding(
                severity="high",
                category="tag_change",
                message=f"{len(abc_changes)} DoABC tag(s) added/removed at container level",
                evidence="; ".join(
                    f"{t.kind} {t.name} idx_b={t.index_before} idx_a={t.index_after}"
                    for t in abc_changes[:6]
                ),
                confirmed=True,
            )
        )
    # Changed non-ABC tags (assets) — informational unless many
    changed_assets = [
        t
        for t in by_kind.get("changed", [])
        if t.code not in (72, 82, 0, 1, 69)
    ]
    if changed_assets:
        codes = sorted({t.code for t in changed_assets})
        findings.append(
            RiskFinding(
                severity="low",
                category="tag_change",
                message=(
                    f"{len(changed_assets)} non-ABC tag payload(s) changed "
                    f"(codes: {codes[:20]})"
                ),
                detail="Asset/timeline changes are common in gameplay mods; review if unexpected.",
                confirmed=True,
            )
        )
    # Pure count of all tag changes for the summary
    if len(result.tag_changes) > 0 and not findings:
        findings.append(
            RiskFinding(
                severity="info",
                category="tag_change",
                message=f"{len(result.tag_changes)} tag-level content change(s) detected",
                confirmed=True,
            )
        )
    return findings


def assess_diff(
    result: DiffResult,
    before: SwfFile,
    after: SwfFile,
    *,
    string_usage: Optional[Dict[str, List[str]]] = None,
) -> List[RiskFinding]:
    findings: List[RiskFinding] = []

    # Container-level findings (APK inventory/manifest, PE sections/overlay).
    # kind='none' (raw SWF vs raw SWF) is already covered by notes — no risk rows.
    if getattr(result, "container", None) is not None and result.container.kind in (
        "zip",
        "pe",
        "mismatch",
    ):
        from .container_diff import container_risk_findings

        findings.extend(container_risk_findings(result.container))

    # 0. Identical files — factual, not a safety claim
    if result.before_sha256 == result.after_sha256:
        findings.append(
            RiskFinding(
                severity="info",
                category="identical",
                message="Files are byte-identical — no code differences to analyze.",
                detail=(
                    "This is a factual observation about the two inputs only. "
                    "It is NOT a 'verified safe' verdict about either file."
                ),
                confirmed=True,
            )
        )
        return findings

    if result.doabc_before != result.doabc_after:
        findings.append(
            RiskFinding(
                severity="medium",
                category="structure",
                message=(
                    f"DoABC tag count changed: {result.doabc_before} → {result.doabc_after}"
                ),
                confirmed=True,
            )
        )

    # Tag content changes
    findings.extend(_tag_change_findings(result))

    # 2. New / removed classes
    classes_added = [c for b in result.blocks for c in b.classes if c.status == "added"]
    classes_removed = [c for b in result.blocks for c in b.classes if c.status == "removed"]
    classes_changed = [c for b in result.blocks for c in b.classes if c.status == "changed"]

    if classes_added:
        names = ", ".join(c.name for c in classes_added[:20])
        more = "" if len(classes_added) <= 20 else f" (+{len(classes_added)-20} more)"
        findings.append(
            RiskFinding(
                severity="high",
                category="new_class",
                message=f"{len(classes_added)} class(es) added: {names}{more}",
                detail="New classes are the primary vehicle for injected logic in mods.",
                evidence=names,
                confirmed=True,
            )
        )
        for c in classes_added:
            findings.extend(_scan_class_for_apis(c, direction="added"))

    if classes_removed:
        names = ", ".join(c.name for c in classes_removed[:20])
        findings.append(
            RiskFinding(
                severity="medium",
                category="removed_class",
                message=f"{len(classes_removed)} class(es) removed: {names}",
                confirmed=True,
            )
        )

    if classes_changed:
        big = []
        for c in classes_changed:
            for m in c.method_diffs:
                if m.status == "changed" and (m.added_lines + m.removed_lines) >= 8:
                    big.append((c.name, m.key, m.added_lines, m.removed_lines))
        if big:
            # m.key is already "{class}.{match}"; do not prefix class again
            # (that produced "<orphan>.<orphan>.#N").
            sample = "; ".join(f"{mk} (+{a}/-{r})" for _ck, mk, a, r in big[:15])
            findings.append(
                RiskFinding(
                    severity="high" if len(big) > 5 else "medium",
                    category="modified_logic",
                    message=f"{len(big)} method(s) with substantial bytecode changes: {sample}",
                    detail="Review each unified diff; gameplay mods legitimately touch some methods.",
                    evidence=sample,
                    confirmed=True,
                )
            )
        else:
            findings.append(
                RiskFinding(
                    severity="low",
                    category="modified_logic",
                    message=f"{len(classes_changed)} class(es) with method-level changes",
                    confirmed=True,
                )
            )

    # 3. Added strings (already new vs baseline by construction)
    if result.strings_added:
        findings.extend(
            _scan_strings_for_risk(
                result.strings_added,
                "added constant pool string",
                string_usage=string_usage,
            )
        )
        if len(result.strings_added) >= 50:
            findings.append(
                RiskFinding(
                    severity="medium",
                    category="string_flood",
                    message=f"{len(result.strings_added)} new constant-pool strings",
                    detail="Large string additions often accompany injected networking or UI.",
                    confirmed=True,
                )
            )

    # 4. API usage across changed/added method bodies
    findings.extend(_diff_api_surface(result))

    # 5. Debug opcodes
    findings.extend(_debug_opcode_check(result))

    # Deduplicate by (severity, message)
    seen: Set[tuple[str, str]] = set()
    unique: List[RiskFinding] = []
    for f in findings:
        key = (f.severity, f.message)
        if key in seen:
            continue
        seen.add(key)
        unique.append(f)

    order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
    unique.sort(key=lambda f: order.get(f.severity, 9))
    return unique


def build_verdict(result: DiffResult, before: SwfFile, after: SwfFile) -> AnalysisVerdict:
    """Build the explicit analysis verdict.

    Categories:
      identical                  — same bytes; no comparison needed
      no_suspicious_changes      — compared fully, no high/critical heuristics
      changes_detected           — code changes without high/critical risk hits
      suspicious_changes_detected— high/critical heuristic findings present
      analysis_incomplete        — parse/disasm failures; no trustworthy conclusion

    Completeness has two independent dimensions:
      * structural (``incomplete_reasons``): parse/disassembly/truncation
        failures → category ``analysis_incomplete``, status ``partial``.
      * matching (ambiguous orphan correspondences): the risk category is
        still reported from confirmed evidence, but status is ``partial``
        and the gap is listed as a limitation.

    NEVER returns a "verified safe" claim.
    """
    limitations: List[str] = [
        "Static analysis only — no execution, sandboxing, or behavioural monitoring.",
        "Heuristic findings are indicators, not proof of malware; absence of findings "
        "is not proof that a mod is safe.",
        "This tool does not evaluate the trustworthiness of the baseline itself.",
        "DoABC/ActionScript bytecode and (when both inputs are ZIP/APK or both PE) "
        "the outer container inventory/manifest or section table were compared; "
        "PE/loader behaviour outside the section table, resources not inventoried, "
        "and runtime data files remain out of scope.",
    ]

    structural_incomplete = bool(result.incomplete_reasons)
    ambiguous_n = sum(b.methods_ambiguous for b in result.blocks)

    if structural_incomplete:
        for r in result.incomplete_reasons[:15]:
            limitations.append(f"Incomplete parse: {r}")
    if ambiguous_n:
        limitations.append(
            f"{ambiguous_n} unreferenced method correspondence(s) unresolved "
            f"(ambiguous) — reported separately and excluded from confirmed "
            f"change counts."
        )

    if result.before_sha256 == result.after_sha256:
        return AnalysisVerdict(
            status="complete" if not structural_incomplete else "partial",
            category="identical",
            summary=(
                "Inputs are byte-identical. There are no differences to analyze. "
                "This does NOT mean either file is safe — only that they are the same bytes."
            ),
            limitations=limitations,
        )

    if structural_incomplete:
        return AnalysisVerdict(
            status="partial",
            category="analysis_incomplete",
            summary=(
                "One or both inputs could not be fully parsed. No trustworthy "
                "conclusion about safety or differences can be drawn from a partial analysis."
            ),
            limitations=limitations,
        )

    status = "partial" if ambiguous_n else "complete"
    high_crit = [
        f
        for f in result.risks
        if f.severity in ("critical", "high") and f.category != "identical"
    ]
    counts = result.summary_counts()
    code_changes = (
        counts["classes_added"]
        + counts["classes_removed"]
        + counts["classes_changed"]
        + counts["methods_added"]
        + counts["methods_removed"]
        + counts["methods_changed"]
        + counts["tag_changes"]
        + len(result.strings_added)
        + len(result.strings_removed)
    )

    if high_crit:
        top = "; ".join(f.message[:100] for f in high_crit[:3])
        return AnalysisVerdict(
            status=status,
            category="suspicious_changes_detected",
            summary=(
                f"Changes relative to baseline include {len(high_crit)} high/critical "
                f"heuristic finding(s) requiring manual review: {top}. "
                "This is NOT a malware verdict — inspect the evidence before trusting the mod."
            ),
            limitations=limitations,
        )

    if code_changes == 0:
        return AnalysisVerdict(
            status=status,
            category="no_suspicious_changes",
            summary=(
                "No suspicious changes detected relative to the baseline within the "
                "scope of this static comparison. This is NOT a 'verified safe' result — "
                "it only means no flagged differences were found under current heuristics."
            ),
            limitations=limitations,
        )

    return AnalysisVerdict(
        status=status,
        category="changes_detected",
        summary=(
            f"Differences from baseline detected ({code_changes} counted change units) "
            "without high/critical heuristic hits. Review the class/method diffs; "
            "this is NOT a 'verified safe' result."
        ),
        limitations=limitations,
    )
