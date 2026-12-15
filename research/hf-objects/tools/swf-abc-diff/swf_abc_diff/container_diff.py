"""Container-level diffs: ZIP/APK inventory + manifest, PE sections + overlay,
and Flash Player projector identity/version.

Complements the DoABC bytecode diff with the outer packaging layer:

* ZIP/APK — every member (added/removed/changed with size, CRC, and sha256
  for changed members) plus field-level AndroidManifest deltas;
* PE/EXE  — section table (name, sizes, raw hashes), overlay size/hash, the
  offset of the embedded SWF payload, plus the projector layer: whether both
  EXEs use the *same* Adobe Flash Player projector executable (PE image
  fingerprint with the game SWF excluded) and which Flash Player version
  each one embeds (VERSIONINFO resource, see ``projector.py``).

Stdlib only; no aapt/androguard/pefile.
"""

from __future__ import annotations

import hashlib
import struct
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple

from .swf import SwfError, _find_swf_in_bytes

if TYPE_CHECKING:  # pragma: no cover — typing only
    from .projector import ProjectorInfo


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


@dataclass
class FileDelta:
    """One ZIP/APK member difference."""

    name: str
    kind: str  # added | removed | changed
    size_before: int = 0
    size_after: int = 0
    crc_before: int = -1
    crc_after: int = -1
    sha_before: str = ""
    sha_after: str = ""


@dataclass
class ManifestDelta:
    """One field-level AndroidManifest / APK-metadata difference."""

    field: str
    before: str
    after: str


@dataclass
class PeSectionInfo:
    """One PE section header + raw-data hash."""

    name: str
    virtual_size: int
    virtual_address: int
    raw_size: int
    raw_offset: int
    sha256: str = ""


@dataclass
class ContainerDiff:
    """Outer-container comparison (ZIP/APK or PE), or kind='none' for raw SWF."""

    kind: str  # zip | pe | none | mismatch
    before_path: str
    after_path: str
    files: List[FileDelta] = field(default_factory=list)
    manifest: List[ManifestDelta] = field(default_factory=list)
    sections_before: List[PeSectionInfo] = field(default_factory=list)
    sections_after: List[PeSectionInfo] = field(default_factory=list)
    overlay_size_before: int = 0
    overlay_size_after: int = 0
    overlay_sha_before: str = ""
    overlay_sha_after: str = ""
    swf_offset_before: int = -1
    swf_offset_after: int = -1
    swf_sig_before: str = ""
    swf_sig_after: str = ""
    projector_before: Optional["ProjectorInfo"] = None
    projector_after: Optional["ProjectorInfo"] = None
    notes: List[str] = field(default_factory=list)

    @property
    def files_added(self) -> int:
        return sum(1 for f in self.files if f.kind == "added")

    @property
    def files_removed(self) -> int:
        return sum(1 for f in self.files if f.kind == "removed")

    @property
    def files_changed(self) -> int:
        return sum(1 for f in self.files if f.kind == "changed")

    @property
    def projector_identical(self) -> Optional[bool]:
        """True/False when both PE sides are identified projectors, else None.

        Compared on the **runtime** fingerprint (PE image minus the game SWF
        and minus the game-stamped ``.rsrc``), falling back to the full
        image fingerprint when no runtime tier was produced. ``True`` means
        "the same Flash projector runtime executable", not "the same file".
        Sides that are not PEs, or PEs with no locatable SWF, yield ``None``
        (unknown) rather than a misleading answer.
        """
        b, a = self.projector_before, self.projector_after
        if b is None or a is None:
            return None
        if not (b.is_projector and a.is_projector):
            return None
        hb = b.projector_runtime_sha256 or b.projector_sha256
        ha = a.projector_runtime_sha256 or a.projector_sha256
        if not hb or not ha:
            return None
        return hb == ha

    @property
    def projector_resources_differ(self) -> Optional[bool]:
        """True when the runtime matches but the full image does not.

        That combination means both EXEs embed the same Flash Player code
        while the game-stamped resource section (icon/VERSIONINFO/manifest)
        differs — packaging, not a different runtime.
        """
        if self.projector_identical is not True:
            return None
        b, a = self.projector_before, self.projector_after
        if b is None or a is None or not b.projector_sha256 or not a.projector_sha256:
            return None
        return b.projector_sha256 != a.projector_sha256

    def is_empty(self) -> bool:
        return (
            not self.files
            and not self.manifest
            and not self.sections_before
            and not self.sections_after
            and self.overlay_size_before == self.overlay_size_after
            and self.swf_offset_before == self.swf_offset_after
        )


# ---------------------------------------------------------------------------
# Kind detection / dispatch
# ---------------------------------------------------------------------------


def detect_container_kind(path: str | Path) -> str:
    """Return ``zip`` | ``pe`` | ``raw`` from the file magic."""
    try:
        with open(path, "rb") as f:
            head = f.read(4)
    except OSError:
        return "raw"
    if head[:2] == b"PK":
        return "zip"
    if head[:2] == b"MZ":
        return "pe"
    return "raw"


def diff_containers(before_path: str | Path, after_path: str | Path) -> ContainerDiff:
    """Compare the outer containers of two inputs.

    Raw SWF vs raw SWF → ``kind='none'`` (no packaging layer to compare).
    Mixed kinds → ``kind='mismatch'`` with an explanatory note.
    """
    kb = detect_container_kind(before_path)
    ka = detect_container_kind(after_path)
    if kb == "zip" and ka == "zip":
        return diff_zip_containers(before_path, after_path)
    if kb == "pe" and ka == "pe":
        return diff_pe_containers(before_path, after_path)
    if kb == ka == "raw":
        return ContainerDiff(
            kind="none",
            before_path=str(before_path),
            after_path=str(after_path),
            notes=["both inputs are raw SWF/projector payloads — no ZIP/PE container layer"],
        )
    cd = ContainerDiff(
        kind="mismatch",
        before_path=str(before_path),
        after_path=str(after_path),
        notes=[f"container kinds differ: baseline={kb}, candidate={ka}"],
    )
    _identify_single_side_projectors(cd, before_path, after_path, kb, ka)
    return cd


def _identify_single_side_projectors(
    cd: ContainerDiff,
    before_path: str | Path,
    after_path: str | Path,
    kb: str,
    ka: str,
) -> None:
    """Identify the Flash projector on whichever side actually is one.

    The common HF case is ``baseline=raw`` (a bare game SWF) vs
    ``candidate=pe`` (a Flash projector .exe), so there is no projector
    *comparison* to make — but the Flash Player version and the PE-image
    fingerprint of the executable side are still real packaging evidence
    and belong in the report.
    """
    if kb != "pe" and ka != "pe":
        return
    for tag, path in (("baseline", before_path), ("candidate", after_path)):
        if (kb if tag == "baseline" else ka) != "pe":
            continue
        try:
            data = Path(path).read_bytes()
        except OSError as e:
            cd.notes.append(f"{tag} projector identification failed: {e}")
            continue
        try:
            off, sig = _find_swf_in_bytes(data)
        except SwfError as e:
            cd.notes.append(f"{tag} embedded SWF not found: {e}")
            off, sig = -1, ""
        if tag == "baseline":
            cd.swf_offset_before, cd.swf_sig_before = off, sig
        else:
            cd.swf_offset_after, cd.swf_sig_after = off, sig
        try:
            from .projector import projector_info

            pi = projector_info(
                data,
                path=str(path),
                known_swf=(off, sig),
            )
            if tag == "baseline":
                cd.projector_before = pi
            else:
                cd.projector_after = pi
            for n in pi.notes:
                cd.notes.append(f"{tag} projector: {n}")
        except SwfError as e:
            cd.notes.append(f"{tag} projector identification failed: {e}")


# ---------------------------------------------------------------------------
# ZIP / APK
# ---------------------------------------------------------------------------


def _zip_member_map(path: str | Path) -> Dict[str, Tuple[int, int]]:
    """name → (uncompressed_size, CRC-32). Directories skipped."""
    out: Dict[str, Tuple[int, int]] = {}
    with zipfile.ZipFile(path) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            out[info.filename] = (info.file_size, info.CRC)
    return out


def _sha256_zip_member(path: str | Path, name: str) -> str:
    with zipfile.ZipFile(path) as zf:
        with zf.open(name) as f:
            h = hashlib.sha256()
            while True:
                chunk = f.read(1 << 20)
                if not chunk:
                    break
                h.update(chunk)
            return h.hexdigest()


def diff_zip_containers(before_path: str | Path, after_path: str | Path) -> ContainerDiff:
    """Member-level ZIP/APK inventory + AndroidManifest field diff."""
    cd = ContainerDiff(
        kind="zip",
        before_path=str(before_path),
        after_path=str(after_path),
    )
    try:
        b_map = _zip_member_map(before_path)
        a_map = _zip_member_map(after_path)
    except (zipfile.BadZipFile, OSError) as e:
        cd.notes.append(f"ZIP inventory failed: {e}")
        return cd

    for name in sorted(set(b_map) | set(a_map)):
        b = b_map.get(name)
        a = a_map.get(name)
        if b is not None and a is None:
            cd.files.append(
                FileDelta(
                    name=name,
                    kind="removed",
                    size_before=b[0],
                    crc_before=b[1],
                )
            )
        elif b is None and a is not None:
            cd.files.append(
                FileDelta(
                    name=name,
                    kind="added",
                    size_after=a[0],
                    crc_after=a[1],
                )
            )
        elif b is not None and a is not None and (b[0] != a[0] or b[1] != a[1]):
            delta = FileDelta(
                name=name,
                kind="changed",
                size_before=b[0],
                size_after=a[0],
                crc_before=b[1],
                crc_after=a[1],
            )
            try:
                delta.sha_before = _sha256_zip_member(before_path, name)
                delta.sha_after = _sha256_zip_member(after_path, name)
            except (zipfile.BadZipFile, OSError, KeyError) as e:
                cd.notes.append(f"hash failed for {name!r}: {e}")
            cd.files.append(delta)

    # AndroidManifest field-level delta (both sides must be readable APKs)
    try:
        from .apkmeta import apk_metadata

        mb = apk_metadata(before_path)
        ma = apk_metadata(after_path)
        cd.manifest.extend(_manifest_deltas(mb, ma))
    except (SwfError, OSError, zipfile.BadZipFile) as e:
        cd.notes.append(f"manifest comparison skipped: {e}")

    return cd


_MANIFEST_SCALAR_FIELDS = (
    "package",
    "version_name",
    "version_code",
    "min_sdk",
    "target_sdk",
    "signer_subject",
    "signer_issuer",
    "signer_sha256",
)


def _manifest_deltas(mb, ma) -> List[ManifestDelta]:
    """Field-level diff of two :class:`~swf_abc_diff.apkmeta.ApkMeta`."""
    out: List[ManifestDelta] = []
    for f in _MANIFEST_SCALAR_FIELDS:
        vb = str(getattr(mb, f, "") or "")
        va = str(getattr(ma, f, "") or "")
        if vb != va:
            out.append(ManifestDelta(field=f, before=vb or "(none)", after=va or "(none)"))

    def _list_delta(field_name: str, lb: List[str], la: List[str]) -> None:
        sb, sa = set(lb), set(la)
        added = sorted(sa - sb)
        removed = sorted(sb - sa)
        if added:
            out.append(
                ManifestDelta(
                    field=f"{field_name}+",
                    before="",
                    after=", ".join(added),
                )
            )
        if removed:
            out.append(
                ManifestDelta(
                    field=f"{field_name}-",
                    before=", ".join(removed),
                    after="",
                )
            )
        if not added and not removed and lb != la:
            out.append(
                ManifestDelta(
                    field=field_name,
                    before=", ".join(lb) or "(none)",
                    after=", ".join(la) or "(none)",
                )
            )

    _list_delta("permissions", mb.permissions, ma.permissions)
    _list_delta("activities", mb.activities, ma.activities)
    _list_delta("abis", mb.abis, ma.abis)
    _list_delta("native_libs", mb.native_libs, ma.native_libs)
    return out


# ---------------------------------------------------------------------------
# PE / EXE
# ---------------------------------------------------------------------------


def parse_pe(data: bytes) -> Tuple[List[PeSectionInfo], int, int]:
    """Parse PE section table.

    Returns ``(sections, overlay_size, overlay_sha256)``.
    Raises :class:`SwfError` on a non-PE or truncated file.
    """
    if len(data) < 0x40 or data[:2] != b"MZ":
        raise SwfError("not a PE file (missing MZ)")
    (e_lfanew,) = struct.unpack_from("<I", data, 0x3C)
    if e_lfanew + 24 > len(data) or data[e_lfanew : e_lfanew + 4] != b"PE\x00\x00":
        raise SwfError("not a PE file (missing PE signature)")
    coff = e_lfanew + 4
    _machine, nsections, _ts, _sym, _nsym, opt_size, _chars = struct.unpack_from(
        "<HHIIIHH", data, coff
    )
    if nsections > 96:
        raise SwfError(f"implausible PE section count {nsections}")
    sec_off = coff + 20 + opt_size
    if sec_off + nsections * 40 > len(data):
        raise SwfError("PE section table truncated")

    sections: List[PeSectionInfo] = []
    end_raw = 0
    for i in range(nsections):
        off = sec_off + i * 40
        raw_name = data[off : off + 8].split(b"\x00", 1)[0]
        name = raw_name.decode("ascii", errors="replace")
        vsize, va, raw_size, raw_ptr = struct.unpack_from("<IIII", data, off + 8)
        sha = ""
        if raw_ptr and raw_size and raw_ptr + raw_size <= len(data):
            sha = hashlib.sha256(data[raw_ptr : raw_ptr + raw_size]).hexdigest()
            end_raw = max(end_raw, raw_ptr + raw_size)
        sections.append(
            PeSectionInfo(
                name=name,
                virtual_size=vsize,
                virtual_address=va,
                raw_size=raw_size,
                raw_offset=raw_ptr,
                sha256=sha,
            )
        )

    if end_raw <= 0 or end_raw > len(data):
        end_raw = min(len(data), sec_off + nsections * 40)
    overlay = data[end_raw:]
    overlay_sha = hashlib.sha256(overlay).hexdigest() if overlay else ""
    return sections, len(overlay), overlay_sha


def diff_pe_containers(before_path: str | Path, after_path: str | Path) -> ContainerDiff:
    """Section-table / overlay / embedded-SWF diff + Flash projector identity.

    Also populates ``projector_before``/``projector_after`` (Flash Player
    version + PE-image fingerprint with the game SWF excluded) so the report
    can state whether both EXEs use the same projector executable and which
    Flash Player version each one ships.
    """
    cd = ContainerDiff(
        kind="pe",
        before_path=str(before_path),
        after_path=str(after_path),
    )
    try:
        data_b = Path(before_path).read_bytes()
        data_a = Path(after_path).read_bytes()
    except OSError as e:
        cd.notes.append(f"read failed: {e}")
        return cd

    for tag, data in (("baseline", data_b), ("candidate", data_a)):
        try:
            secs, ov_size, ov_sha = parse_pe(data)
        except SwfError as e:
            cd.notes.append(f"{tag} PE parse failed: {e}")
            continue
        if tag == "baseline":
            cd.sections_before = secs
            cd.overlay_size_before = ov_size
            cd.overlay_sha_before = ov_sha
        else:
            cd.sections_after = secs
            cd.overlay_size_after = ov_size
            cd.overlay_sha_after = ov_sha
        try:
            off, sig = _find_swf_in_bytes(data)
            if tag == "baseline":
                cd.swf_offset_before = off
                cd.swf_sig_before = sig
            else:
                cd.swf_offset_after = off
                cd.swf_sig_after = sig
        except SwfError as e:
            cd.notes.append(f"{tag} embedded SWF not found: {e}")

        # Flash projector identity + version (reuse the SWF scan above).
        try:
            from .projector import projector_info

            if tag == "baseline":
                known = (cd.swf_offset_before, cd.swf_sig_before)
            else:
                known = (cd.swf_offset_after, cd.swf_sig_after)
            pi = projector_info(
                data,
                path=str(before_path if tag == "baseline" else after_path),
                known_swf=known,
            )
            if tag == "baseline":
                cd.projector_before = pi
            else:
                cd.projector_after = pi
            for n in pi.notes:
                cd.notes.append(f"{tag} projector: {n}")
        except SwfError as e:
            cd.notes.append(f"{tag} projector identification failed: {e}")

    # Section-level deltas are implied by the two lists; add a compact note
    # when the tables differ in size or membership.
    names_b = [s.name for s in cd.sections_before]
    names_a = [s.name for s in cd.sections_after]
    if names_b != names_a:
        cd.notes.append(
            f"section names differ: baseline={names_b} candidate={names_a}"
        )
    elif cd.sections_before != cd.sections_after:
        changed = [
            sb.name
            for sb, sa in zip(cd.sections_before, cd.sections_after)
            if sb != sa
        ]
        if changed:
            cd.notes.append(f"section headers/data changed: {', '.join(changed)}")
    return cd


# ---------------------------------------------------------------------------
# Risk findings derived from a container diff
# ---------------------------------------------------------------------------


def container_risk_findings(cd: ContainerDiff):
    """Build :class:`~swf_abc_diff.diff.RiskFinding` list from a container diff.

    Imported lazily from ``risk``'s dependency (``diff``) to avoid a cycle —
    callers pass already-constructed findings back into the report pipeline.
    """
    from .diff import RiskFinding

    findings: List[RiskFinding] = []
    if cd.kind in ("none", "mismatch"):
        for n in cd.notes:
            findings.append(
                RiskFinding(
                    severity="info",
                    category="container",
                    message=n,
                    confirmed=True,
                )
            )
        pb, pa = cd.projector_before, cd.projector_after
        if pb is not None or pa is not None:
            side = "baseline" if pb is not None else "candidate"
            p = pb if pb is not None else pa
            other = "candidate" if side == "baseline" else "baseline"
            findings.append(
                RiskFinding(
                    severity="info",
                    category="projector_identity",
                    message=(
                        f"{side.capitalize()} input is a Flash Player "
                        f"{p.version_label} projector — packaging evidence only"
                    ),
                    detail=(
                        f"The {side} is a Flash projector executable, so its "
                        "Adobe Flash Player runtime version and PE-image "
                        f"fingerprint are reported. The {other} input has no "
                        "PE projector layer, so no projector comparison is "
                        "possible here. Not a safety verdict."
                    ),
                    evidence=(
                        f"Flash Player {p.version_label}"
                        + (f" ({p.version_source})" if p.version_source else "")
                        + f"; image sha256={p.projector_sha256 or 'unknown'}"
                        + (
                            f"; runtime sha256={p.projector_runtime_sha256}"
                            if p.projector_runtime_sha256
                            and p.projector_runtime_sha256 != p.projector_sha256
                            else ""
                        )
                        + (
                            f"; swf {p.swf_signature or '—'}@{p.swf_offset}"
                            if p.swf_offset >= 0
                            else ""
                        )
                    ),
                    confirmed=True,
                )
            )
        return findings

    if cd.kind == "zip":
        if cd.files_added or cd.files_removed or cd.files_changed:
            findings.append(
                RiskFinding(
                    severity="low",
                    category="container_files",
                    message=(
                        f"APK file inventory changed: "
                        f"+{cd.files_added} / −{cd.files_removed} / ~{cd.files_changed}"
                    ),
                    detail="Compare the file list (and hashes for changed members) before trusting the package.",
                    evidence="; ".join(
                        f"{f.kind} {f.name}" for f in cd.files[:8]
                    ),
                    confirmed=True,
                )
            )
        # High-signal manifest fields
        high_fields = {
            "package": "high",
            "signer_sha256": "high",
            "signer_subject": "high",
        }
        med_fields = {
            "version_name": "low",
            "version_code": "low",
            "min_sdk": "low",
            "target_sdk": "low",
        }
        for d in cd.manifest:
            sev = high_fields.get(d.field)
            if sev is None and d.field.endswith("+") and d.field.startswith("permissions"):
                sev = "medium"
                msg = f"Permission(s) added: {d.after}"
            elif sev is None and d.field.endswith("-") and d.field.startswith("permissions"):
                sev = "low"
                msg = f"Permission(s) removed: {d.before}"
            elif sev is None and d.field in ("native_libs+", "abis+", "activities+"):
                sev = "medium"
                msg = f"{d.field.rstrip('+')} added: {d.after}"
            elif sev is None:
                sev = med_fields.get(d.field, "info")
                msg = f"Manifest field {d.field}: {d.before!r} → {d.after!r}"
            else:
                if d.field == "package":
                    msg = f"APK package name changed: {d.before!r} → {d.after!r}"
                else:
                    msg = f"APK {d.field} changed: {d.before[:24]!r} → {d.after[:24]!r}"
            findings.append(
                RiskFinding(
                    severity=sev,
                    category="manifest_change",
                    message=msg,
                    detail=f"field={d.field}",
                    evidence=f"{d.field}: {d.before} → {d.after}",
                    confirmed=True,
                )
            )

    if cd.kind == "pe":
        # Flash projector identity + version — packaging-level evidence.
        ident = cd.projector_identical
        pb, pa = cd.projector_before, cd.projector_after
        if ident is True and pb is not None:
            resources_differ = cd.projector_resources_differ
            if resources_differ:
                detail = (
                    "Both EXEs embed the same Flash Player runtime executable "
                    "(runtime fingerprint matches with the game SWF and the "
                    "game-stamped .rsrc resource section excluded); only the "
                    "stamped resources — icon/VERSIONINFO/manifest — differ, "
                    "which is normal when a game re-brands its projector. "
                    "Packaging evidence only, not a safety verdict."
                )
                message_extra = " (stamped resources differ)"
            else:
                detail = (
                    "The PE image minus the game SWF (headers + section raw "
                    "data) hashes match, so both EXEs wrap their games in the "
                    "same Flash projector build. Packaging evidence only — "
                    "not a safety verdict about either file."
                )
                message_extra = ""
            findings.append(
                RiskFinding(
                    severity="info",
                    category="projector_identity",
                    message=(
                        "Flash Player projector is identical in both inputs "
                        f"({pb.version_label}){message_extra}"
                    ),
                    detail=detail,
                    evidence=(
                        f"runtime sha256="
                        f"{pb.projector_runtime_sha256 or pb.projector_sha256}; "
                        f"image sha256={pb.projector_sha256}; "
                        f"method={pb.fingerprint_method}; version source="
                        f"{pb.version_source or 'unknown'}"
                    ),
                    confirmed=True,
                )
            )
        elif ident is False and pb is not None and pa is not None:
            findings.append(
                RiskFinding(
                    severity="low",
                    category="projector_change",
                    message=(
                        "Flash Player projector differs: baseline "
                        f"{pb.version_label} vs candidate {pa.version_label}"
                    ),
                    detail=(
                        "The candidate does not embed the baseline's projector "
                        "executable: a different Flash Player version/build, different "
                        "packing, or a different wrapper was used. Equal reported "
                        "versions with different fingerprint bytes usually means "
                        "re-packing — inspect the version lines in this report. "
                        "Packaging evidence only, not a code-risk verdict."
                    ),
                    evidence=(
                        f"image fp {pb.projector_sha256[:16]}… → "
                        f"{pa.projector_sha256[:16]}…; runtime fp "
                        f"{(pb.projector_runtime_sha256 or pb.projector_sha256)[:16]}… → "
                        f"{(pa.projector_runtime_sha256 or pa.projector_sha256)[:16]}…; "
                        f"coff ts {pb.coff_timestamp} → {pa.coff_timestamp}; "
                        f"version source: {pb.version_source or 'unknown'} → "
                        f"{pa.version_source or 'unknown'}"
                    ),
                    confirmed=True,
                )
            )
        if cd.sections_before != cd.sections_after:
            findings.append(
                RiskFinding(
                    severity="medium",
                    category="pe_sections",
                    message=(
                        f"PE section table differs "
                        f"({len(cd.sections_before)} → {len(cd.sections_after)} sections)"
                    ),
                    detail="Section layout / raw hashes changed — inspect loader and resource changes.",
                    evidence="; ".join(
                        f"{s.name} raw={s.raw_size}@0x{s.raw_offset:x}"
                        for s in (cd.sections_after or cd.sections_before)[:8]
                    ),
                    confirmed=True,
                )
            )
        if cd.overlay_size_before != cd.overlay_size_after or (
            cd.overlay_sha_before
            and cd.overlay_sha_after
            and cd.overlay_sha_before != cd.overlay_sha_after
        ):
            findings.append(
                RiskFinding(
                    severity="medium",
                    category="pe_overlay",
                    message=(
                        f"PE overlay changed: "
                        f"{cd.overlay_size_before} → {cd.overlay_size_after} bytes"
                    ),
                    detail="Flash projectors keep the SWF in/after the overlay; a size or hash change means the payload moved or was rewritten.",
                    evidence=f"overlay sha {cd.overlay_sha_before[:16]!r} → {cd.overlay_sha_after[:16]!r}",
                    confirmed=True,
                )
            )
        if cd.swf_offset_before != cd.swf_offset_after and cd.swf_offset_before >= 0:
            findings.append(
                RiskFinding(
                    severity="low",
                    category="pe_swf_offset",
                    message=(
                        f"Embedded SWF offset changed: "
                        f"{cd.swf_offset_before} → {cd.swf_offset_after}"
                    ),
                    confirmed=True,
                )
            )
    return findings
