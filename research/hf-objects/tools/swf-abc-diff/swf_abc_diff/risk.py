"""Heuristic risk assessment for HF/HFX mod bytecode diffs.

These are *indicators*, not proof of malice. A finding means:
  "inspect this manually before trusting the binary."
"""

from __future__ import annotations

import re
from typing import Dict, List, Sequence, Set

from .diff import DiffResult, RiskFinding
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
    # External interface (JS bridge — can reach host browser / projector hooks)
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
    # Clipboard / keylogging-ish
    "Clipboard": "medium",
    "Keyboard": "low",
    "MouseEvent": "low",
}

# String patterns that deserve attention in added constants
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
    (r"beacon|c2|exfil", "critical", "Added C2/exfiltration keyword"),
)

URL_RE = re.compile(r"https?://[^\s\"'<>]+", re.I)
IP_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")


def _scan_strings_for_risk(strings: Sequence[str], prefix: str) -> List[RiskFinding]:
    findings: List[RiskFinding] = []
    seen_urls: Set[str] = set()
    for s in strings:
        for pattern, severity, message in SUSPICIOUS_STRING_RES:
            if re.search(pattern, s, re.I):
                findings.append(
                    RiskFinding(
                        severity=severity,
                        category="suspicious_string",
                        message=f"{message}: {s[:200]!r}",
                        detail=prefix,
                    )
                )
                break  # one finding per string is enough
        for m in URL_RE.findall(s):
            if m not in seen_urls:
                seen_urls.add(m)
                findings.append(
                    RiskFinding(
                        severity="high",
                        category="url",
                        message=f"URL present: {m}",
                        detail=prefix,
                    )
                )
        for m in IP_RE.findall(s):
            findings.append(
                RiskFinding(
                    severity="medium",
                    category="ip_address",
                    message=f"IP-like literal: {m}",
                    detail=prefix,
                )
            )
    return findings


def _scan_added_strings(result: DiffResult) -> List[RiskFinding]:
    return _scan_strings_for_risk(result.strings_added, "added constant pool string")


def assess_diff(result: DiffResult, before: SwfFile, after: SwfFile) -> List[RiskFinding]:
    findings: List[RiskFinding] = []

    # 1. Container-level notes
    if result.before_sha256 == result.after_sha256:
        findings.append(
            RiskFinding(
                severity="info",
                category="identical",
                message="Files are byte-identical — no code differences.",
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
            )
        )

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
            )
        )
        for c in classes_added:
            # any method that references suspicious APIs
            findings.extend(_scan_class_for_apis(c, direction="added"))

    if classes_removed:
        names = ", ".join(c.name for c in classes_removed[:20])
        findings.append(
            RiskFinding(
                severity="medium",
                category="removed_class",
                message=f"{len(classes_removed)} class(es) removed: {names}",
            )
        )

    if classes_changed:
        # Focus on methods with large diffs
        big = []
        for c in classes_changed:
            for m in c.method_diffs:
                if m.status == "changed" and (m.added_lines + m.removed_lines) >= 8:
                    big.append((c.name, m.key, m.added_lines, m.removed_lines))
        if big:
            sample = "; ".join(
                f"{ck}.{mk} (+{a}/-{r})" for ck, mk, a, r in big[:15]
            )
            findings.append(
                RiskFinding(
                    severity="high" if len(big) > 5 else "medium",
                    category="modified_logic",
                    message=f"{len(big)} method(s) with substantial bytecode changes: {sample}",
                    detail="Review each unified diff; gameplay mods legitimately touch some methods.",
                )
            )
        else:
            findings.append(
                RiskFinding(
                    severity="low",
                    category="modified_logic",
                    message=f"{len(classes_changed)} class(es) with method-level changes",
                )
            )

    # 3. Added strings
    if result.strings_added:
        findings.extend(_scan_added_strings(result))
        # Density heuristic: large batches of new strings
        if len(result.strings_added) >= 50:
            findings.append(
                RiskFinding(
                    severity="medium",
                    category="string_flood",
                    message=f"{len(result.strings_added)} new constant-pool strings",
                    detail="Large string additions often accompany injected networking or UI.",
                )
            )

    # 4. API usage across all changed/added method bodies (before vs after)
    findings.extend(_diff_api_surface(result))

    # 5. Debug opcodes increased (obfuscation / anti-analysis sometimes)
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


def _scan_class_for_apis(cls, direction: str) -> List[RiskFinding]:
    findings: List[RiskFinding] = []
    for m in cls.method_diffs:
        body = m.after_body if direction == "added" else m.before_body
        for line in body:
            for api, sev in SUSPICIOUS_APIS.items():
                # match as word in instruction text
                if re.search(rf"\b{re.escape(api)}\b", line):
                    findings.append(
                        RiskFinding(
                            severity=sev if sev != "info" else "low",
                            category="api_reference",
                            message=f"{direction} code references {api}: {m.key}",
                            detail=line.strip(),
                        )
                    )
    return findings


def _diff_api_surface(result: DiffResult) -> List[RiskFinding]:
    """Count suspicious API mentions in added/changed after-bodies vs before-bodies."""
    before_hits: Dict[str, int] = {}
    after_hits: Dict[str, int] = {}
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

    findings: List[RiskFinding] = []
    for api in sorted(set(before_hits) | set(after_hits)):
        b, a = before_hits.get(api, 0), after_hits.get(api, 0)
        if a > b:
            sev = SUSPICIOUS_APIS.get(api, "medium")
            findings.append(
                RiskFinding(
                    severity=sev,
                    category="api_increase",
                    message=f"API reference count increased for {api}: {b} → {a}",
                )
            )
        elif b > a and a == 0:
            findings.append(
                RiskFinding(
                    severity="info",
                    category="api_decrease",
                    message=f"API reference removed: {api} ({b} → 0)",
                )
            )
    return findings


def _debug_opcode_check(result: DiffResult) -> List[RiskFinding]:
    # lightweight: count debug/debugline/debugfile in changed bodies
    before_n = after_n = 0
    for b in result.blocks:
        for c in b.classes:
            for m in c.method_diffs:
                before_n += sum(1 for ln in m.before_body if ln.endswith(("debug", "debugline", "debugfile")) or " debug " in ln or ": debug" in ln or "debugfile" in ln or "debugline" in ln)
                after_n += sum(1 for ln in m.after_body if "debugfile" in ln or "debugline" in ln or re.search(r": debug\b", ln))
    if after_n > before_n * 2 and after_n > before_n + 20:
        return [
            RiskFinding(
                severity="low",
                category="debug_opcodes",
                message=f"Debug opcode mentions rose {before_n} → {after_n} in changed methods",
            )
        ]
    return []
