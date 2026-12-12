"""Report generators: plain text, HTML, and JSON."""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .diff import DiffResult, MethodDiff

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}

VERDICT_LABELS = {
    "identical": "IDENTICAL INPUTS",
    "no_suspicious_changes": "NO SUSPICIOUS CHANGES DETECTED",
    "changes_detected": "CHANGES DETECTED — REVIEW REQUIRED",
    "suspicious_changes_detected": "SUSPICIOUS CHANGES DETECTED — MANUAL REVIEW REQUIRED",
    "analysis_incomplete": "ANALYSIS INCOMPLETE — NO TRUSTWORTHY CONCLUSION",
}

VERDICT_DISCLAIMER = (
    "IMPORTANT: \"no suspicious changes detected\" is NOT the same as \"verified safe\". "
    "This tool performs static comparison only and never certifies a file as safe."
)


def _sev_badge(sev: str) -> str:
    return f"[{sev.upper()}]"


def render_verdict_text(result: DiffResult) -> List[str]:
    v = result.verdict
    lines: List[str] = []
    w = lines.append
    w("ANALYSIS VERDICT")
    w(f"  status   : {v.status}")
    w(f"  category : {v.category}  ({VERDICT_LABELS.get(v.category, v.category)})")
    w(f"  summary  : {v.summary}")
    if v.limitations:
        w("  limitations:")
        for lim in v.limitations:
            w(f"    - {lim}")
    w(f"  note     : {VERDICT_DISCLAIMER}")
    w("")
    return lines


def _projector_rows_text(cd) -> List[str]:
    """Text-report rows for Flash projector identity / Flash Player version.

    Used for the one-sided (``mismatch``) case where only one input is a PE
    projector — the both-PE case is rendered by the ``pe`` branch itself.
    """
    rows: List[str] = []
    ident = cd.projector_identical
    if ident is not None and cd.projector_before and cd.projector_after:
        label = {True: "IDENTICAL", False: "DIFFERENT", None: "UNKNOWN"}[ident]
        rows.append(f"  projector: {label} (Flash Player projector executable)")
        if cd.projector_resources_differ:
            rows.append(
                "            same runtime code — only the game-stamped .rsrc "
                "(icon/VERSIONINFO/manifest) differs"
            )
    for tag, p in (
        ("baseline", cd.projector_before),
        ("candidate", cd.projector_after),
    ):
        if p is None:
            continue
        rt = (
            f" | rt {p.projector_runtime_sha256[:16]}…"
            if p.projector_runtime_sha256
            and p.projector_runtime_sha256 != p.projector_sha256
            else ""
        )
        swf = (
            f" | swf {p.swf_signature or '—'}@{p.swf_offset}"
            if p.swf_offset >= 0
            else ""
        )
        rows.append(
            f"  {tag:9s}: Flash Player {p.version_label}"
            + (f" ({p.version_source})" if p.version_source else "")
            + f" | fp {p.projector_sha256[:16] or '—'}…{rt}{swf}"
        )
        if p.product_name or p.file_description:
            rows.append(
                f"            {p.product_name or p.file_description}"
                + (f" · {p.company_name}" if p.company_name else "")
            )
    return rows


def render_text(result: DiffResult, *, max_unified: int = 80) -> str:
    lines: List[str] = []
    w = lines.append
    w("=" * 78)
    w("SWF / ActionScript Bytecode (DoABC) DIFF REPORT")
    w("=" * 78)
    w(f"Generated (UTC): {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}")
    w("")
    w("BASELINE (before)")
    w(f"  path     : {result.before_path}")
    w(f"  sha256   : {result.before_sha256}")
    w(f"  signature: {result.before_signature}  SWF version {result.before_version}")
    w("")
    w("CANDIDATE (after)")
    w(f"  path     : {result.after_path}")
    w(f"  sha256   : {result.after_sha256}")
    w(f"  signature: {result.after_signature}  SWF version {result.after_version}")
    w("")

    counts = result.summary_counts()
    w("SUMMARY")
    w(f"  DoABC blocks          : {result.doabc_before} → {result.doabc_after}")
    w(f"  Classes  + / − / ~    : {counts['classes_added']} / {counts['classes_removed']} / {counts['classes_changed']}")
    w(
        f"  Methods  + / − / ~ / ? / =: {counts['methods_added']} / {counts['methods_removed']} / "
        f"{counts['methods_changed']} / {counts['methods_ambiguous']} / {counts['methods_unchanged']}"
    )
    if counts["methods_ambiguous"]:
        w(
            "    (? = ambiguous: unreferenced methods with no reliable cross-file "
            "correspondence — NOT counted as confirmed changes)"
        )
    w(f"  Strings  + / −        : {counts['strings_added']} / {counts['strings_removed']}")
    w(f"  Tag content changes   : {counts['tag_changes']}")
    w(f"  Risk findings         : {counts['risks']}")
    w(f"  Analysis complete     : {'yes' if result.analysis_complete else 'NO — partial'}")
    w("")

    lines.extend(render_verdict_text(result))

    # Outer container (ZIP/APK or PE) — packaging layer above the SWF
    cd = getattr(result, "container", None)
    if cd is not None and cd.kind in ("zip", "pe", "mismatch"):
        w(f"CONTAINER DIFF ({cd.kind})")
        if cd.kind == "zip":
            w(
                f"  members + / − / ~ : {cd.files_added} / "
                f"{cd.files_removed} / {cd.files_changed}"
            )
            if cd.manifest:
                w("  manifest deltas:")
                for d in cd.manifest[:30]:
                    w(f"    {d.field:16s} {d.before!r} → {d.after!r}")
                if len(cd.manifest) > 30:
                    w(f"    … {len(cd.manifest) - 30} more")
            interesting = [
                f
                for f in cd.files
                if f.kind == "changed"
                or (f.kind == "added" and not f.name.startswith("res/"))
            ][:25]
            if interesting:
                w("  file changes (sample):")
                for f in interesting:
                    if f.kind == "changed":
                        w(
                            f"    ~ {f.name}  {f.size_before} → {f.size_after}  "
                            f"sha {f.sha_before[:12] or '—'}… → {f.sha_after[:12] or '—'}…"
                        )
                    else:
                        w(f"    {f.kind[0]} {f.name}  size={f.size_after or f.size_before}")
                total = cd.files_added + cd.files_removed + cd.files_changed
                if total > len(interesting):
                    w(f"    … {total - len(interesting)} more member(s) (see JSON)")
        elif cd.kind == "pe":
            w(
                f"  sections : {len(cd.sections_before)} → {len(cd.sections_after)}"
            )
            w(
                f"  overlay  : {cd.overlay_size_before} → {cd.overlay_size_after} bytes"
            )
            w(
                f"  swf off  : {cd.swf_offset_before} → {cd.swf_offset_after} "
                f"({cd.swf_sig_before or '—'} → {cd.swf_sig_after or '—'})"
            )
            ident = cd.projector_identical
            label = {True: "IDENTICAL", False: "DIFFERENT", None: "UNKNOWN"}[ident]
            w(f"  projector: {label} (Flash Player projector executable)")
            if cd.projector_resources_differ:
                w(
                    "            same runtime code — only the game-stamped .rsrc "
                    "(icon/VERSIONINFO/manifest) differs"
                )
            for tag, p in (
                ("baseline", cd.projector_before),
                ("candidate", cd.projector_after),
            ):
                if p is None:
                    w(f"  {tag:9s}: not identified")
                    continue
                rt = (
                    f" | rt {p.projector_runtime_sha256[:16]}…"
                    if p.projector_runtime_sha256
                    and p.projector_runtime_sha256 != p.projector_sha256
                    else ""
                )
                w(
                    f"  {tag:9s}: Flash Player {p.version_label}"
                    + (f" ({p.version_source})" if p.version_source else "")
                    + f" | fp {p.projector_sha256[:16] or '—'}…{rt}"
                    + f" | swf {p.swf_signature or '—'}@{p.swf_offset}"
                )
                if p.product_name or p.file_description:
                    w(
                        f"            {p.product_name or p.file_description}"
                        + (f" · {p.company_name}" if p.company_name else "")
                    )
            names_b = [s.name for s in cd.sections_before]
            names_a = [s.name for s in cd.sections_after]
            if names_b != names_a:
                w(f"  section names before: {names_b}")
                w(f"  section names after : {names_a}")
        else:
            w(f"  note: {'; '.join(cd.notes)}")
            for row in _projector_rows_text(cd):
                w(row)
        for n in cd.notes:
            if cd.kind != "mismatch":
                w(f"  note: {n}")
        w("")

    # Tag census delta
    w("SWF TAG CENSUS DELTA (non-zero count changes only)")
    all_codes = sorted(set(result.tag_hist_before) | set(result.tag_hist_after))
    from .swf import TAG_NAMES

    any_row = False
    for code in all_codes:
        b = result.tag_hist_before.get(code, 0)
        a = result.tag_hist_after.get(code, 0)
        if b != a:
            any_row = True
            name = TAG_NAMES.get(code, f"Tag{code}")
            w(f"  {name:24s} (#{code:3d})  {b:6d} → {a:6d}   Δ {a - b:+d}")
    if not any_row:
        w("  (no tag count changes)")
    w("")

    # Tag content-level changes
    w(f"SWF TAG CONTENT CHANGES ({len(result.tag_changes)} tag(s))")
    if not result.tag_changes:
        w("  (no per-tag payload changes)")
    else:
        for t in result.tag_changes[:60]:
            idx_b = f"b#{t.index_before}" if t.index_before is not None else "b#—"
            idx_a = f"a#{t.index_after}" if t.index_after is not None else "a#—"
            w(
                f"  [{t.kind:8s}] {t.name:24s} (#{t.code:3d}) {idx_b} → {idx_a}  "
                f"size {t.size_before} → {t.size_after}"
            )
            if t.sha_before and t.sha_after and t.sha_before != t.sha_after:
                w(f"             sha {t.sha_before[:16]}… → {t.sha_after[:16]}…")
        if len(result.tag_changes) > 60:
            w(f"  … {len(result.tag_changes) - 60} more tag changes (see JSON)")
    w("")

    # Risk findings
    w("RISK FINDINGS (heuristic — manual review required)")
    if not result.risks:
        w("  (none)")
    else:
        for f in result.risks:
            w(f"  {_sev_badge(f.severity):16s} {f.category:18s} {f.message}")
            if f.detail:
                w(f"      detail: {f.detail}")
            if f.evidence and f.category not in ("identical",):
                ev = f.evidence.replace("\n", "\n      ")
                w(f"      evidence: {ev}")
    w("")

    # Class-level overview
    w("CLASS / METHOD CHANGES")
    any_change = False
    for blk in result.blocks:
        header = (
            f"  DoABC block #{blk.index}"
            + (f" name={blk.name_before or blk.name_after!r}" if (blk.name_before or blk.name_after) else "")
            + ("  [identical]" if blk.identical else "")
        )
        block_has = any(c.status != "unchanged" for c in blk.classes) or not blk.identical
        if not block_has:
            continue
        any_change = True
        w(header)
        if not blk.identical:
            w(f"    abc sha before: {blk.sha_before or '(none)'}")
            w(f"    abc sha after : {blk.sha_after or '(none)'}")
        for n in blk.notes:
            w(f"    note: {n}")
        for c in blk.classes:
            if c.status == "unchanged":
                continue
            w(f"    [{c.status.upper():8s}] {c.name}")
            for m in c.method_diffs:
                if m.status == "unchanged":
                    continue
                extra = ""
                if m.status == "changed":
                    extra = f"  (+{m.added_lines}/-{m.removed_lines} lines)"
                w(f"      [{m.status:9s}] {m.key}{extra}")
                if m.status == "added" and m.after_sig:
                    w(f"                 sig: {m.after_sig}")
                if m.status == "removed" and m.before_sig:
                    w(f"                 sig: {m.before_sig}")
                if m.note:
                    w(f"                 note: {m.note}")
                if m.disasm_error:
                    w(f"                 disasm: {m.disasm_error}")
    if not any_change:
        w("  (no class/method changes detected)")
    w("")

    # Selected unified diffs (changed methods only, capped)
    changed = [m for b in result.blocks for c in b.classes for m in c.method_diffs if m.status == "changed"]
    w(f"UNIFIED BYTECODE DIFFS ({len(changed)} changed method(s); showing up to {max_unified} methods)")
    if not changed:
        w("  (none)")
    else:
        changed_sorted = sorted(changed, key=lambda m: -(m.added_lines + m.removed_lines))
        for m in changed_sorted[:max_unified]:
            w("")
            w(f"  --- {m.key} ---")
            if m.before_sig or m.after_sig:
                w(f"  before sig: {m.before_sig}")
                w(f"  after  sig: {m.after_sig}")
            for ln in m.unified:
                w(f"  {ln}")
        if len(changed_sorted) > max_unified:
            w("")
            w(f"  ... {len(changed_sorted) - max_unified} additional changed method(s) omitted "
              f"(use --max-unified N or JSON/HTML output)")
    w("")

    if result.strings_added:
        w(f"ADDED CONSTANT STRINGS (showing {min(40, len(result.strings_added))} of {len(result.strings_added)})")
        for s in result.strings_added[:40]:
            w(f"  + {s[:160]!r}")
        if len(result.strings_added) > 40:
            w(f"  ... {len(result.strings_added) - 40} more")
        w("")
    if result.strings_removed:
        w(f"REMOVED CONSTANT STRINGS (showing {min(20, len(result.strings_removed))} of {len(result.strings_removed)})")
        for s in result.strings_removed[:20]:
            w(f"  - {s[:160]!r}")
        w("")

    if result.notes:
        w("NOTES / INCOMPLETE ANALYSIS")
        for n in result.notes:
            w(f"  * {n}")
        w("")

    w("=" * 78)
    w("End of report. Findings are heuristic indicators, not a verdict.")
    w(VERDICT_DISCLAIMER)
    w("Always review unified diffs for gameplay-relevant methods before trusting a mod.")
    w("=" * 78)
    return "\n".join(lines)


def result_to_json(result: DiffResult, *, include_unified: bool = True) -> Dict[str, Any]:
    counts = result.summary_counts()
    verd = result.verdict
    data: Dict[str, Any] = {
        "tool": "swf-abc-diff",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "verdict": {
            "status": verd.status,
            "category": verd.category,
            "label": VERDICT_LABELS.get(verd.category, verd.category),
            "summary": verd.summary,
            "limitations": verd.limitations,
            "is_verified_safe": False,
            "disclaimer": VERDICT_DISCLAIMER,
        },
        "analysis_complete": result.analysis_complete,
        "incomplete_reasons": result.incomplete_reasons,
        "baseline": {
            "path": result.before_path,
            "sha256": result.before_sha256,
            "signature": result.before_signature,
            "swf_version": result.before_version,
            "doabc_count": result.doabc_before,
            "tag_histogram": {str(k): v for k, v in sorted(result.tag_hist_before.items())},
        },
        "candidate": {
            "path": result.after_path,
            "sha256": result.after_sha256,
            "signature": result.after_signature,
            "swf_version": result.after_version,
            "doabc_count": result.doabc_after,
            "tag_histogram": {str(k): v for k, v in sorted(result.tag_hist_after.items())},
        },
        "summary": counts,
        "risks": [
            {
                "severity": r.severity,
                "category": r.category,
                "message": r.message,
                "detail": r.detail,
                "evidence": r.evidence,
                "confirmed_fact": r.confirmed,
            }
            for r in result.risks
        ],
        "tag_changes": [
            {
                "kind": t.kind,
                "code": t.code,
                "name": t.name,
                "index_before": t.index_before,
                "index_after": t.index_after,
                "size_before": t.size_before,
                "size_after": t.size_after,
                "sha_before": t.sha_before,
                "sha_after": t.sha_after,
                "detail": t.detail,
            }
            for t in result.tag_changes
        ],
        "strings_added": result.strings_added,
        "strings_removed": result.strings_removed,
        "string_usage": getattr(result, "string_usage", {}) or {},
        "container": _container_to_json(getattr(result, "container", None)),
        "notes": result.notes,
        "blocks": [],
    }
    for b in result.blocks:
        bd: Dict[str, Any] = {
            "index": b.index,
            "name_before": b.name_before,
            "name_after": b.name_after,
            "sha_before": b.sha_before,
            "sha_after": b.sha_after,
            "identical": b.identical,
            "methods_added": b.methods_added,
            "methods_removed": b.methods_removed,
            "methods_changed": b.methods_changed,
            "methods_unchanged": b.methods_unchanged,
            "methods_ambiguous": b.methods_ambiguous,
            "before_complete": b.before_complete,
            "after_complete": b.after_complete,
            "notes": b.notes,
            "strings_added_count": len(b.strings_added),
            "strings_removed_count": len(b.strings_removed),
            "classes": [],
        }
        for c in b.classes:
            if c.status == "unchanged":
                continue
            cd: Dict[str, Any] = {
                "name": c.name,
                "status": c.status,
                "methods": [],
            }
            for m in c.method_diffs:
                if m.status == "unchanged":
                    continue
                md: Dict[str, Any] = {
                    "key": m.key,
                    "status": m.status,
                    "before_sig": m.before_sig,
                    "after_sig": m.after_sig,
                    "added_lines": m.added_lines,
                    "removed_lines": m.removed_lines,
                }
                if m.note:
                    md["note"] = m.note
                if include_unified and m.unified:
                    md["unified"] = m.unified
                if m.status == "added" and not include_unified:
                    md["after_body_head"] = m.after_body[:50]
                if m.status == "removed" and not include_unified:
                    md["before_body_head"] = m.before_body[:50]
                if m.status == "ambiguous":
                    # Keep a small body head so the unresolved method can be
                    # inspected without the full unified-diff payload.
                    if m.before_body:
                        md["before_body_head"] = m.before_body[:50]
                    if m.after_body:
                        md["after_body_head"] = m.after_body[:50]
                cd["methods"].append(md)
            bd["classes"].append(cd)
        data["blocks"].append(bd)
    return data


_CSS = """
:root { color-scheme: light dark; }
* { box-sizing: border-box; }
body {
  font-family: ui-sans-serif, system-ui, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  margin: 0; padding: 2rem; line-height: 1.5;
  background: #0f1419; color: #e7ecf1;
}
h1, h2, h3 { line-height: 1.25; }
h1 { font-size: 1.6rem; margin: 0 0 .25rem; }
h2 { font-size: 1.15rem; margin-top: 2rem; border-bottom: 1px solid #2a3440; padding-bottom: .35rem; }
.meta { color: #9aa7b5; font-size: .9rem; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 1rem; margin-top: 1rem; }
.card {
  background: #171e26; border: 1px solid #2a3440; border-radius: 10px; padding: 1rem;
}
.card h3 { margin: 0 0 .5rem; font-size: .95rem; color: #9aa7b5; text-transform: uppercase; letter-spacing: .04em; }
.card .value { font-size: 1.4rem; font-weight: 700; font-variant-numeric: tabular-nums; }
.hash { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: .78rem; word-break: break-all; color: #8b9bb0; }
.badge {
  display: inline-block; padding: .1rem .45rem; border-radius: 999px;
  font-size: .72rem; font-weight: 700; text-transform: uppercase; letter-spacing: .04em;
}
.sev-critical { background: #7f1d1d; color: #fecaca; }
.sev-high { background: #9a3412; color: #ffedd5; }
.sev-medium { background: #854d0e; color: #fef9c3; }
.sev-low { background: #1e3a5f; color: #bfdbfe; }
.sev-info { background: #1f2937; color: #d1d5db; }
.st-added { color: #4ade80; }
.st-removed { color: #f87171; }
.st-changed { color: #fbbf24; }
.st-ambiguous { color: #c084fc; }
table { width: 100%; border-collapse: collapse; font-size: .9rem; }
th, td { text-align: left; padding: .4rem .55rem; border-bottom: 1px solid #2a3440; vertical-align: top; }
th { color: #9aa7b5; font-weight: 600; }
pre {
  background: #0b0f14; border: 1px solid #2a3440; border-radius: 8px;
  padding: .75rem; overflow-x: auto; font-size: .8rem; line-height: 1.45;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}
.diff-add { color: #4ade80; }
.diff-del { color: #f87171; }
.diff-hunk { color: #60a5fa; }
details { margin: .75rem 0; }
details summary { cursor: pointer; font-weight: 600; }
footer { margin-top: 3rem; color: #6b7785; font-size: .85rem; }
code { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
@media (max-width: 640px) { body { padding: 1rem; } }
"""


def _esc(s: str) -> str:
    return html.escape(s, quote=True)


def _container_to_json(cd) -> Optional[Dict[str, Any]]:
    if cd is None:
        return None
    data: Dict[str, Any] = {
        "kind": cd.kind,
        "before_path": cd.before_path,
        "after_path": cd.after_path,
        "notes": cd.notes,
        "files_added": cd.files_added,
        "files_removed": cd.files_removed,
        "files_changed": cd.files_changed,
        "manifest": [
            {"field": d.field, "before": d.before, "after": d.after}
            for d in cd.manifest
        ],
        "files": [
            {
                "name": f.name,
                "kind": f.kind,
                "size_before": f.size_before,
                "size_after": f.size_after,
                "crc_before": f.crc_before,
                "crc_after": f.crc_after,
                "sha_before": f.sha_before,
                "sha_after": f.sha_after,
            }
            for f in cd.files
        ],
        "sections_before": [
            {
                "name": s.name,
                "virtual_size": s.virtual_size,
                "virtual_address": s.virtual_address,
                "raw_size": s.raw_size,
                "raw_offset": s.raw_offset,
                "sha256": s.sha256,
            }
            for s in cd.sections_before
        ],
        "sections_after": [
            {
                "name": s.name,
                "virtual_size": s.virtual_size,
                "virtual_address": s.virtual_address,
                "raw_size": s.raw_size,
                "raw_offset": s.raw_offset,
                "sha256": s.sha256,
            }
            for s in cd.sections_after
        ],
        "overlay_size_before": cd.overlay_size_before,
        "overlay_size_after": cd.overlay_size_after,
        "overlay_sha_before": cd.overlay_sha_before,
        "overlay_sha_after": cd.overlay_sha_after,
        "swf_offset_before": cd.swf_offset_before,
        "swf_offset_after": cd.swf_offset_after,
        "swf_sig_before": cd.swf_sig_before,
        "swf_sig_after": cd.swf_sig_after,
        "projector_before": _projector_to_json(cd.projector_before),
        "projector_after": _projector_to_json(cd.projector_after),
        "projector_identical": cd.projector_identical,
        "projector_resources_differ": cd.projector_resources_differ,
        "projector_flash_version_before": (
            cd.projector_before.flash_version if cd.projector_before else ""
        ),
        "projector_flash_version_after": (
            cd.projector_after.flash_version if cd.projector_after else ""
        ),
    }
    return data


def _projector_to_json(pi) -> Optional[Dict[str, Any]]:
    """Serialize a :class:`~swf_abc_diff.projector.ProjectorInfo` (or None)."""
    if pi is None:
        return None
    to_dict = getattr(pi, "to_dict", None)
    return to_dict() if callable(to_dict) else None


def _render_unified_html(unified: List[str]) -> str:
    parts = []
    for ln in unified:
        e = _esc(ln)
        if ln.startswith("+++") or ln.startswith("---"):
            parts.append(f'<span class="diff-hunk">{e}</span>')
        elif ln.startswith("@@"):
            parts.append(f'<span class="diff-hunk">{e}</span>')
        elif ln.startswith("+"):
            parts.append(f'<span class="diff-add">{e}</span>')
        elif ln.startswith("-"):
            parts.append(f'<span class="diff-del">{e}</span>')
        else:
            parts.append(e)
    return "<pre>" + "\n".join(parts) + "</pre>"


def render_html(result: DiffResult, *, max_unified: int = 60) -> str:
    counts = result.summary_counts()
    v = result.verdict
    verdict_label = VERDICT_LABELS.get(v.category, v.category)
    limitations_html = "".join(f"<li>{_esc(lim)}</li>" for lim in v.limitations)
    risks_html = []
    for f in result.risks:
        detail = f'<div class="meta">{_esc(f.detail)}</div>' if f.detail else ""
        evidence = (
            f'<pre class="evidence">{_esc(f.evidence)}</pre>' if f.evidence else ""
        )
        risks_html.append(
            f"<tr><td><span class='badge sev-{_esc(f.severity)}'>{_esc(f.severity)}</span></td>"
            f"<td>{_esc(f.category)}</td><td>{_esc(f.message)}{detail}{evidence}</td></tr>"
        )
    if not risks_html:
        risks_html.append("<tr><td colspan='3' class='meta'>No heuristic findings.</td></tr>")

    class_rows = []
    for b in result.blocks:
        for c in b.classes:
            if c.status == "unchanged":
                continue
            interesting = [m for m in c.method_diffs if m.status != "unchanged"]
            if not interesting and c.status == "unchanged":
                continue
            method_bits = []
            for m in interesting:
                note_html = (
                    f"<br><span class='meta'>{_esc(m.note)}</span>" if m.note else ""
                )
                method_bits.append(
                    f"<li><span class='st-{_esc(m.status)}'>[{_esc(m.status)}]</span> "
                    f"<code>{_esc(m.key)}</code>"
                    + (f" <span class='meta'>(+{m.added_lines}/-{m.removed_lines})</span>" if m.status == "changed" else "")
                    + note_html
                    + "</li>"
                )
            class_rows.append(
                f"<tr><td><span class='st-{_esc(c.status)}'>{_esc(c.status)}</span></td>"
                f"<td><code>{_esc(c.name)}</code></td>"
                f"<td><ul style='margin:.2rem 0 .2rem 1.1rem;padding:0'>{''.join(method_bits)}</ul></td></tr>"
            )
    if not class_rows:
        class_rows.append("<tr><td colspan='3' class='meta'>No class-level changes.</td></tr>")

    changed = [m for b in result.blocks for c in b.classes for m in c.method_diffs if m.status == "changed"]
    changed_sorted = sorted(changed, key=lambda m: -(m.added_lines + m.removed_lines))
    diff_sections = []
    for m in changed_sorted[:max_unified]:
        diff_sections.append(
            f"<details><summary><code>{_esc(m.key)}</code> "
            f"<span class='meta'>(+{m.added_lines}/-{m.removed_lines})</span></summary>"
            f"<p class='meta'>before: {_esc(m.before_sig or '—')}<br>after: {_esc(m.after_sig or '—')}</p>"
            f"{_render_unified_html(m.unified)}</details>"
        )
    if not diff_sections:
        diff_sections.append("<p class='meta'>No changed method bodies.</p>")
    elif len(changed_sorted) > max_unified:
        diff_sections.append(
            f"<p class='meta'>… {len(changed_sorted) - max_unified} additional changed methods omitted "
            f"in HTML (see JSON for full set).</p>"
        )

    added_str = "".join(f"<li><code>{_esc(s[:200])}</code></li>" for s in result.strings_added[:50])
    if len(result.strings_added) > 50:
        added_str += f"<li class='meta'>… {len(result.strings_added) - 50} more</li>"
    if not added_str:
        added_str = "<li class='meta'>none</li>"

    tag_rows = []
    from .swf import TAG_NAMES

    for code in sorted(set(result.tag_hist_before) | set(result.tag_hist_after)):
        b = result.tag_hist_before.get(code, 0)
        a = result.tag_hist_after.get(code, 0)
        if b == a:
            continue
        name = TAG_NAMES.get(code, f"Tag{code}")
        tag_rows.append(
            f"<tr><td>{_esc(name)}</td><td>{code}</td><td>{b}</td><td>{a}</td>"
            f"<td>{a - b:+d}</td></tr>"
        )
    if not tag_rows:
        tag_rows.append("<tr><td colspan='5' class='meta'>No tag count changes.</td></tr>")

    tag_content_rows = []
    for t in result.tag_changes[:80]:
        ib = t.index_before if t.index_before is not None else "—"
        ia = t.index_after if t.index_after is not None else "—"
        tag_content_rows.append(
            f"<tr><td>{_esc(t.kind)}</td><td>{_esc(t.name)}</td><td>{t.code}</td>"
            f"<td>{ib}</td><td>{ia}</td><td>{t.size_before}</td><td>{t.size_after}</td></tr>"
        )
    if not tag_content_rows:
        tag_content_rows.append(
            "<tr><td colspan='7' class='meta'>No per-tag payload changes.</td></tr>"
        )
    elif len(result.tag_changes) > 80:
        tag_content_rows.append(
            f"<tr><td colspan='7' class='meta'>… {len(result.tag_changes) - 80} more (see JSON)</td></tr>"
        )

    block_notes = [n for b in result.blocks for n in b.notes]
    notes = "".join(f"<li>{_esc(n)}</li>" for n in result.notes + block_notes)
    incomplete = "".join(f"<li>{_esc(n)}</li>" for n in result.incomplete_reasons)
    complete_badge = (
        "<span class='badge sev-low'>complete</span>"
        if result.analysis_complete
        else "<span class='badge sev-critical'>PARTIAL</span>"
    )

    # Outer container section (ZIP/APK or PE)
    cd = getattr(result, "container", None)
    container_html = ""
    if cd is not None and cd.kind in ("zip", "pe", "mismatch"):
        rows: List[str] = []
        if cd.kind == "zip":
            rows.append(
                f"<tr><td>members</td><td>+{cd.files_added} / −{cd.files_removed} / ~{cd.files_changed}</td></tr>"
            )
            for d in cd.manifest[:40]:
                rows.append(
                    f"<tr><td><code>{_esc(d.field)}</code></td>"
                    f"<td>{_esc(d.before or '—')} → {_esc(d.after or '—')}</td></tr>"
                )
            for f in cd.files[:60]:
                if f.kind == "changed":
                    detail = (
                        f"{f.size_before} → {f.size_after}; "
                        f"sha {f.sha_before[:12] or '—'}… → {f.sha_after[:12] or '—'}…"
                    )
                else:
                    detail = f"size={f.size_after or f.size_before}"
                rows.append(
                    f"<tr><td><span class='st-{_esc(f.kind)}'>[{_esc(f.kind)}]</span> "
                    f"<code>{_esc(f.name)}</code></td><td>{_esc(detail)}</td></tr>"
                )
            if len(cd.files) > 60:
                rows.append(
                    f"<tr><td colspan='2' class='meta'>… {len(cd.files) - 60} more members (see JSON)</td></tr>"
                )
        elif cd.kind == "pe":
            rows.append(
                f"<tr><td>sections</td><td>{len(cd.sections_before)} → {len(cd.sections_after)}</td></tr>"
            )
            rows.append(
                f"<tr><td>overlay</td><td>{cd.overlay_size_before} → {cd.overlay_size_after} bytes "
                f"(sha {_esc(cd.overlay_sha_before[:12] or '—')}… → {_esc(cd.overlay_sha_after[:12] or '—')}…)</td></tr>"
            )
            rows.append(
                f"<tr><td>swf offset</td><td>{cd.swf_offset_before} → {cd.swf_offset_after} "
                f"({_esc(cd.swf_sig_before or '—')} → {_esc(cd.swf_sig_after or '—')})</td></tr>"
            )
            if cd.projector_identical is None:
                proj_label, proj_badge = "UNKNOWN", "sev-info"
            elif cd.projector_resources_differ:
                proj_label, proj_badge = "IDENTICAL (RUNTIME)", "sev-low"
            elif cd.projector_identical:
                proj_label, proj_badge = "IDENTICAL", "sev-low"
            else:
                proj_label, proj_badge = "DIFFERENT", "sev-medium"
            rows.append(
                f"<tr><td>projector</td><td><span class='badge {proj_badge}'>{proj_label}</span> "
                "Flash Player projector executable (PE image minus the game SWF)</td></tr>"
            )
            if cd.projector_resources_differ:
                rows.append(
                    "<tr><td>projector note</td><td class='meta'>same runtime code — "
                    "only the game-stamped .rsrc (icon/VERSIONINFO/manifest) differs</td></tr>"
                )
            for tag, p in (
                ("baseline", cd.projector_before),
                ("candidate", cd.projector_after),
            ):
                if p is None:
                    rows.append(
                        f"<tr><td>{tag} projector</td>"
                        "<td class='meta'>not identified</td></tr>"
                    )
                    continue
                ident_line = _esc(
                    p.product_name or p.file_description or "Flash projector"
                )
                company = f" · {_esc(p.company_name)}" if p.company_name else ""
                rows.append(
                    f"<tr><td>{tag} projector</td>"
                    f"<td><strong>Flash Player {_esc(p.version_label)}</strong> "
                    f"<span class='meta'>({_esc(p.version_source or 'version source unknown')})</span><br>"
                    f"<span class='hash'>sha256 {_esc(p.projector_sha256 or '—')}</span><br>"
                    + (
                        f"<span class='hash'>runtime {_esc(p.projector_runtime_sha256)}</span><br>"
                        if p.projector_runtime_sha256
                        and p.projector_runtime_sha256 != p.projector_sha256
                        else ""
                    )
                    + f"<span class='meta'>{ident_line}{company} · swf "
                    f"{_esc(p.swf_signature or '—')}@{p.swf_offset} · "
                    f"{_esc(p.fingerprint_method)}</span></td></tr>"
                )
            for s in cd.sections_after[:40]:
                rows.append(
                    f"<tr><td><code>{_esc(s.name)}</code></td>"
                    f"<td>raw={s.raw_size}@0x{s.raw_offset:x} sha {_esc(s.sha256[:16] or '—')}…</td></tr>"
                )
        else:
            for n in cd.notes:
                rows.append(f"<tr><td colspan='2'>{_esc(n)}</td></tr>")
            for tag, p in (
                ("baseline", cd.projector_before),
                ("candidate", cd.projector_after),
            ):
                if p is None:
                    continue
                ident_line = _esc(
                    p.product_name or p.file_description or "Flash projector"
                )
                company = f" · {_esc(p.company_name)}" if p.company_name else ""
                rows.append(
                    f"<tr><td>{tag} projector</td>"
                    f"<td><strong>Flash Player {_esc(p.version_label)}</strong> "
                    f"<span class='meta'>({_esc(p.version_source or 'version source unknown')})</span><br>"
                    f"<span class='hash'>sha256 {_esc(p.projector_sha256 or '—')}</span><br>"
                    + (
                        f"<span class='hash'>runtime {_esc(p.projector_runtime_sha256)}</span><br>"
                        if p.projector_runtime_sha256
                        and p.projector_runtime_sha256 != p.projector_sha256
                        else ""
                    )
                    + f"<span class='meta'>{ident_line}{company} · swf "
                    f"{_esc(p.swf_signature or '—')}@{p.swf_offset} · "
                    f"{_esc(p.fingerprint_method)}</span></td></tr>"
                )
        if not rows:
            rows.append("<tr><td colspan='2' class='meta'>No container differences.</td></tr>")
        container_html = f"""
<h2>Container diff ({_esc(cd.kind)})</h2>
<table>
<thead><tr><th>Item</th><th>Detail</th></tr></thead>
<tbody>{''.join(rows)}</tbody>
</table>
"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SWF DoABC Diff Report</title>
<style>{_CSS}</style>
</head>
<body>
<header>
  <h1>SWF / ActionScript Bytecode Diff</h1>
  <p class="meta">Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} UTC ·
  heuristic risk indicators — not a security verdict · analysis {complete_badge}</p>
</header>

<section class="card" style="margin-top:1rem;border-left:4px solid {'#4ade80' if v.category in ('identical','no_suspicious_changes') else '#f87171' if v.category in ('suspicious_changes_detected','analysis_incomplete') else '#fbbf24'}">
  <h3>Analysis verdict — {_esc(verdict_label)}</h3>
  <p><strong>Status:</strong> {_esc(v.status)} · <strong>Category:</strong> <code>{_esc(v.category)}</code></p>
  <p>{_esc(v.summary)}</p>
  <p class="meta"><strong>{_esc(VERDICT_DISCLAIMER)}</strong></p>
  <details><summary>Limitations ({len(v.limitations)})</summary><ul>{limitations_html}</ul></details>
</section>

<section class="grid">
  <div class="card">
    <h3>Baseline (before)</h3>
    <div class="value">v{_esc(str(result.before_version))} {_esc(result.before_signature)}</div>
    <div class="meta">{_esc(result.before_path)}</div>
    <div class="hash">{_esc(result.before_sha256)}</div>
    <div class="meta">DoABC tags: {result.doabc_before}</div>
  </div>
  <div class="card">
    <h3>Candidate (after)</h3>
    <div class="value">v{_esc(str(result.after_version))} {_esc(result.after_signature)}</div>
    <div class="meta">{_esc(result.after_path)}</div>
    <div class="hash">{_esc(result.after_sha256)}</div>
    <div class="meta">DoABC tags: {result.doabc_after}</div>
  </div>
  <div class="card">
    <h3>Change summary</h3>
    <div class="value">{counts['methods_added'] + counts['methods_removed'] + counts['methods_changed']}</div>
    <div class="meta">
      methods +{counts['methods_added']} / −{counts['methods_removed']} / ~{counts['methods_changed']}<br>
      methods ambiguous (unresolved): {counts['methods_ambiguous']}<br>
      methods unchanged: {counts['methods_unchanged']}<br>
      classes +{counts['classes_added']} / −{counts['classes_removed']} / ~{counts['classes_changed']}<br>
      strings +{counts['strings_added']} / −{counts['strings_removed']}<br>
      tag content changes: {counts['tag_changes']}
    </div>
  </div>
</section>

<h2>Risk findings</h2>
<table>
<thead><tr><th>Severity</th><th>Category</th><th>Finding</th></tr></thead>
<tbody>{''.join(risks_html)}</tbody>
</table>

{container_html}

<h2>SWF tag census delta</h2>
<table>
<thead><tr><th>Tag</th><th>Code</th><th>Before</th><th>After</th><th>Δ</th></tr></thead>
<tbody>{''.join(tag_rows)}</tbody>
</table>

<h2>SWF tag content changes</h2>
<table>
<thead><tr><th>Kind</th><th>Tag</th><th>Code</th><th>Idx before</th><th>Idx after</th><th>Size before</th><th>Size after</th></tr></thead>
<tbody>{''.join(tag_content_rows)}</tbody>
</table>

<h2>Class / method changes</h2>
<table>
<thead><tr><th>Status</th><th>Class</th><th>Methods</th></tr></thead>
<tbody>{''.join(class_rows)}</tbody>
</table>

<h2>Unified bytecode diffs</h2>
<p class="meta">Showing up to {max_unified} changed methods, largest first. Operands are resolved against each side's constant pool.</p>
{''.join(diff_sections)}

<h2>Added constant strings</h2>
<ul>{added_str}</ul>

{f'<h2>Notes</h2><ul>{notes}</ul>' if notes else ''}
{f'<h2>Incomplete analysis reasons</h2><ul>{incomplete}</ul>' if result.incomplete_reasons else ''}

<footer>
  Tool: <code>swf-abc-diff</code> · DoABC tag 82 / legacy 72 · AVM2 disassembly with resolved multinames.
  Review critical/high findings manually before trusting a modded binary.
  <br>{_esc(VERDICT_DISCLAIMER)}
</footer>
</body>
</html>
"""


def write_reports(
    result: DiffResult,
    out_dir: str | Path,
    *,
    basename: str = "diff",
    formats: Sequence[str] | str = ("text", "html", "json"),
) -> List[Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    written: List[Path] = []
    if isinstance(formats, str):
        formats = [formats]
    fmt_list = list(formats)
    if "text" in fmt_list:
        p = out / f"{basename}.txt"
        p.write_text(render_text(result), encoding="utf-8")
        written.append(p)
    if "html" in fmt_list:
        p = out / f"{basename}.html"
        p.write_text(render_html(result), encoding="utf-8")
        written.append(p)
    if "json" in fmt_list:
        p = out / f"{basename}.json"
        p.write_text(
            json.dumps(result_to_json(result), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        written.append(p)
    return written

