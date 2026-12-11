"""CLI for swf-abc-diff."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__
from .diff import diff_swfs
from .report import render_html, render_text, result_to_json, write_reports
from .swf import SwfError, load_swf


def _cmd_info(path: str) -> int:
    # Container view first: for APK/ZIP inputs show every embedded SWF and
    # which one the analyzer selected (and why).
    from .container import list_zip_swfs, select_game_swf

    with open(path, "rb") as _fh:
        head = _fh.read(4)
    if head == b"PK\x03\x04":
        entries = list_zip_swfs(path)
        try:
            chosen = select_game_swf(entries)
        except SwfError:
            chosen = None
        print(f"container    : zip/apk ({path})")
        print(f"swf entries  : {len(entries)}")
        for e in entries[:20]:
            mark = " <-- game SWF (selected)" if e.name == chosen else ""
            kind = "candidate" if e.is_game_candidate else "stub/filtered"
            print(
                f"  {e.size:>10} bytes  [{kind}] {e.name}{mark}"
            )
        if len(entries) > 20:
            print(f"  … {len(entries) - 20} more")
        if chosen is None:
            print("error: no plausible game SWF inside container", file=sys.stderr)
            return 2
    if head[:2] == b"MZ":
        # PE input: identify the Flash projector runtime + its version first.
        from .projector import format_projector_info, projector_info

        try:
            pi = projector_info(Path(path).read_bytes(), path=path)
            print("PROJECTOR (Flash Player runtime)")
            print(format_projector_info(pi, header=False))
            print("")
        except SwfError as e:
            print(f"projector  : not identified ({e})")
    swf = load_swf(path)
    print(f"path         : {swf.path}")
    print(f"sha256       : {swf.sha256}")
    print(f"signature    : {swf.signature} (source={swf.source_kind})")
    print(f"swf version  : {swf.version}")
    print(f"file_length  : {swf.file_length}")
    print(f"frames       : count={swf.frame_count} rate={swf.frame_rate}")
    print(f"tags         : {len(swf.tags)}")
    for note in swf.notes:
        print(f"note         : {note}")
    blocks = swf.doabc_blocks()
    print(f"DoABC blocks : {len(blocks)}")
    for b in blocks:
        print(
            f"  [{b.index}] flags=0x{b.flags:x} name={b.name!r} "
            f"abc_bytes={len(b.abc_bytes)} sha256={b.abc_sha256[:16]}…"
        )
    # quick ABC stats
    from .abc import parse_abc

    for b in blocks:
        try:
            abc = parse_abc(b.abc_bytes, source_name=b.name)
            print(
                f"  [{b.index}] methods={len(abc.methods)} bodies={len(abc.bodies)} "
                f"classes={len(abc.instances)} scripts={len(abc.scripts)} "
                f"strings={len(abc.constant_pool.strings)} "
                f"abc_version={abc.major_version}.{abc.minor_version}"
            )
            if abc.instances:
                names = abc.class_names()
                head = ", ".join(names[:8])
                more = "" if len(names) <= 8 else f" … (+{len(names)-8})"
                print(f"           classes: {head}{more}")
        except Exception as e:  # noqa: BLE001
            print(f"  [{b.index}] ABC parse error: {e}")
    return 0


def _cmd_dump_abc(path: str, out: Optional[str], block: int) -> int:
    swf = load_swf(path)
    blocks = swf.doabc_blocks()
    if not blocks:
        print("no DoABC tags", file=sys.stderr)
        return 2
    if block < 0 or block >= len(blocks):
        print(f"block index {block} out of range 0..{len(blocks)-1}", file=sys.stderr)
        return 2
    b = blocks[block]
    dest = Path(out) if out else Path(f"{Path(path).stem}.block{block}.abc")
    dest.write_bytes(b.abc_bytes)
    print(f"wrote {dest} ({len(b.abc_bytes)} bytes, sha256={b.abc_sha256})")
    return 0


def _cmd_disasm(path: str, block: int, method: Optional[str], limit: int) -> int:
    from .abc import parse_abc
    from .disasm import disassemble_lines, method_signature

    swf = load_swf(path)
    blocks = swf.doabc_blocks()
    if block < 0 or block >= len(blocks):
        print(f"block index {block} out of range 0..{len(blocks)-1}", file=sys.stderr)
        return 2
    abc = parse_abc(blocks[block].abc_bytes, source_name=blocks[block].name)
    bodies = abc.bodies
    if method is None:
        for i, body in enumerate(bodies[:limit]):
            sig = method_signature(abc, body.method)
            lines = disassemble_lines(body.code, abc)
            print(f"; method body {i} -> {sig} ({len(lines)} insns)")
            for ln in lines:
                print(ln)
            print()
        if len(bodies) > limit:
            print(f"; … {len(bodies) - limit} more bodies")
        return 0
    # match by method index or name substring
    matched = 0
    for i, body in enumerate(bodies):
        sig = method_signature(abc, body.method)
        if method == str(body.method) or method.lower() in sig.lower():
            lines = disassemble_lines(body.code, abc)
            print(f"; method body {i} -> {sig} ({len(lines)} insns)")
            for ln in lines:
                print(ln)
            print()
            matched += 1
            if matched >= limit:
                break
    if not matched:
        print(f"no method matching {method!r}", file=sys.stderr)
        return 1
    return 0


def _cmd_apk_info(path: str) -> int:
    """Print APK inventory metadata (manifest, permissions, signer, SWFs)."""
    from .apkmeta import apk_metadata, format_apk_meta

    meta = apk_metadata(path)
    print(format_apk_meta(meta))
    # Also show which game SWF the analyzer would pick for diffing.
    from .container import list_zip_swfs, select_game_swf

    try:
        entries = list_zip_swfs(path)
        chosen = select_game_swf(entries)
        print(f"game swf      : {chosen}")
    except SwfError as e:
        print(f"game swf      : none ({e})")
    return 0


def _cmd_projector_info(path: str) -> int:
    """Print Flash projector identity + embedded Flash Player version for a PE."""
    from .projector import format_projector_info, projector_info

    data = Path(path).read_bytes()
    pi = projector_info(data, path=path)
    print(format_projector_info(pi))
    return 0


def _make_progress(quiet: bool):
    """Return a progress callback printing timestamped phase lines to stderr.

    Returns None when progress output is suppressed (--quiet), so the
    library does no formatting work at all.
    """
    if quiet:
        return None
    import time as _time

    t0 = _time.monotonic()

    def _progress(msg: str) -> None:
        elapsed = _time.monotonic() - t0
        print(
            f"[{_time.strftime('%H:%M:%S')} +{elapsed:6.1f}s] {msg}",
            file=sys.stderr,
            flush=True,
        )

    return _progress


def _cmd_diff(args: argparse.Namespace) -> int:
    progress = _make_progress(getattr(args, "quiet", False))
    if progress is not None:
        progress(f"diff {args.before!r} vs {args.after!r}")
    result = diff_swfs(
        args.before,
        args.after,
        include_unchanged=args.include_unchanged,
        max_body_diff_lines=args.max_body_lines,
        progress=progress,
    )
    counts = result.summary_counts()

    if args.out_dir:
        if progress is not None:
            progress(f"writing {args.formats} reports to {args.out_dir} ...")
        written = write_reports(
            result,
            args.out_dir,
            basename=args.basename,
            formats=args.formats.split(","),
        )
        for p in written:
            print(f"wrote {p}", file=sys.stderr)

    if "text" in args.formats or args.stdout:
        text = render_text(result, max_unified=args.max_unified)
        if args.stdout or not args.out_dir:
            print(text)
        elif not args.out_dir:
            print(text)

    # Always print a one-line verdict to stderr for scripting
    v = result.verdict
    print(
        f"verdict: [{v.status}/{v.category}] {v.summary[:200]}",
        file=sys.stderr,
    )

    interesting = (
        counts["classes_added"]
        + counts["classes_removed"]
        + counts["classes_changed"]
        + counts["methods_added"]
        + counts["methods_removed"]
        + counts["methods_changed"]
        + counts["tag_changes"]
    )
    high_risk = any(r.severity in ("critical", "high") for r in result.risks)
    if not result.analysis_complete:
        # Exit 3: analysis incomplete — structural parse/disasm failures OR
        # unresolved (ambiguous) method correspondences. Distinct from a
        # policy failure (exit 1), even when reports were still written.
        return 3
    if args.fail_on_change and interesting:
        return 1
    if args.fail_on_risk and high_risk:
        return 1
    return 0


def _cmd_extract_swf(path: str, out: Optional[str], entry: Optional[str] = None) -> int:
    """Extract the embedded SWF from a projector/APK/MochiCrypt container.

    Output is normalised to canonical **FWS** (uncompressed) form:
      * FWS input is sliced byte-for-byte by its declared length;
      * CWS/ZWS input is decompressed under the declared length + safety cap
        and re-wrapped as FWS;
      * ZIP/APK input extracts the selected (or auto-selected) game SWF;
      * MochiCrypt-protected input is decrypted first, then normalised.

    This keeps extraction byte-reproducible (independent of zlib version) and
    matches the reference extraction hashes recorded in validation/manifest.json.
    The payload is structurally validated (signature, declared length, frame
    header, tag stream) before it is written.
    """
    import struct as _struct

    from .swf import (
        LENGTH_SLACK,
        MAX_UNCOMPRESSED,
        _find_swf_in_bytes,
        _parse_swf_bytes,
        _safe_zws_decompress,
        _zlib_stream,
        validate_swf_payload,
    )

    raw = Path(path).read_bytes()
    if raw[:4] == b"PK\x03\x04":
        from .container import (
            list_zip_swfs,
            read_zip_entry,
            select_game_swf,
            select_zip_nested_swf,
        )

        entries = list_zip_swfs(path)
        if entry is not None:
            chosen = entry
        elif entries:
            chosen = select_game_swf(entries)
        else:
            nested = select_zip_nested_swf(path)
            if nested is None:
                raise SwfError(
                    "ZIP/APK contains no plausible game SWF (entries seen: none)"
                )
            chosen = nested
            print(
                f"extract-swf: no raw *.swf member; using nested projector {chosen!r}",
                file=sys.stderr,
                flush=True,
            )
        print(
            f"extract-swf: zip/apk container ({len(entries)} SWF entries) "
            f"-> entry {chosen!r}",
            file=sys.stderr,
            flush=True,
        )
        raw = read_zip_entry(path, chosen)

    def normalize(data: bytes, tag: str):
        """Return ``(payload, sig, off, version, flen)`` or ``None`` on error."""
        try:
            off, sig = _find_swf_in_bytes(data)
        except SwfError as e:
            print(f"error: {e}", file=sys.stderr)
            return None
        if off + 8 > len(data):
            print("error: truncated SWF header at candidate offset", file=sys.stderr)
            return None
        version = data[off + 3]
        (flen,) = _struct.unpack_from("<I", data, off + 4)
        print(
            f"extract-swf: {tag} ({len(data)} bytes) -> {sig} v{version} "
            f"at offset {off}, declared {flen} bytes",
            file=sys.stderr,
            flush=True,
        )
        if flen < 8 or flen > MAX_UNCOMPRESSED + 8:
            print(f"error: implausible declared SWF length {flen}", file=sys.stderr)
            return None
        if not (1 <= version <= 50):
            print(f"error: implausible SWF version {version}", file=sys.stderr)
            return None
        if sig == "FWS":
            if off + flen > len(data):
                print(
                    f"error: truncated FWS payload (declared {flen}, available "
                    f"{len(data) - off})",
                    file=sys.stderr,
                )
                return None
            payload = data[off : off + flen]
        elif sig == "CWS":
            limit = min(MAX_UNCOMPRESSED, flen - 8 + LENGTH_SLACK)
            print(
                f"extract-swf: decompressing CWS body ({flen - 8} declared bytes, "
                f"cap {limit}) ...",
                file=sys.stderr,
                flush=True,
            )
            try:
                body, _consumed, _eof = _zlib_stream(data[off + 8 :], max_output=limit)
            except SwfError as e:
                print(f"error: cannot decompress embedded CWS: {e}", file=sys.stderr)
                return None
            if len(body) < flen - 8:
                print(
                    f"error: truncated CWS body (declared {flen - 8}, "
                    f"decompressed {len(body)})",
                    file=sys.stderr,
                )
                return None
            payload = b"FWS" + bytes([version]) + _struct.pack("<I", flen) + body[: flen - 8]
        elif sig == "ZWS":
            print(
                f"extract-swf: decompressing ZWS/LZMA body ({flen - 8} declared bytes) ...",
                file=sys.stderr,
                flush=True,
            )
            try:
                body = _safe_zws_decompress(data, off, flen)
            except SwfError as e:
                print(f"error: cannot decompress ZWS: {e}", file=sys.stderr)
                return None
            if len(body) < flen - 8:
                print(
                    f"error: truncated ZWS body (declared {flen - 8}, "
                    f"decompressed {len(body)})",
                    file=sys.stderr,
                )
                return None
            payload = b"FWS" + bytes([version]) + _struct.pack("<I", flen) + body[: flen - 8]
        else:
            print(f"error: unsupported signature {sig!r}", file=sys.stderr)
            return None
        return payload, sig, off, version, flen

    result = normalize(raw, path)
    if result is None:
        return 2
    payload, sig, off, version, flen = result

    # MochiCrypt: the outer SWF is only a loader; decrypt the real game SWF.
    from .container import mochicrypt_payload_swf

    try:
        probe = _parse_swf_bytes(payload, Path(path), "", [])
        status, inner = mochicrypt_payload_swf(probe)
    except SwfError as e:
        print(f"warning: MochiCrypt probe failed: {e}", file=sys.stderr)
        status, inner = "absent", None
    if status == "decrypted" and inner is not None:
        print(
            f"extract-swf: MochiCrypt payload decrypted ({len(inner)} bytes), "
            "extracting inner SWF ...",
            file=sys.stderr,
            flush=True,
        )
        inner_result = normalize(inner, "mochicrypt payload")
        if inner_result is None:
            return 2
        payload, sig, off, version, flen = inner_result
    elif status == "failed":
        print(
            "warning: MochiCrypt payload present but decryption FAILED — "
            "writing the outer (loader) SWF only",
            file=sys.stderr,
        )

    try:
        v_sig, v_flen, v_end = validate_swf_payload(payload)
    except SwfError as e:
        print(f"error: extracted payload failed validation: {e}", file=sys.stderr)
        return 2

    dest = Path(out) if out else Path(path).with_suffix(".extracted.swf")
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(payload)
    except OSError as e:
        print(f"error: cannot write {dest}: {e}", file=sys.stderr)
        return 2
    suffix = "" if v_end else ", warning: no End tag"
    print(
        f"wrote {dest} ({len(payload)} bytes, signature={v_sig} "
        f"(source container {sig}), offset={off}, declared_length={v_flen}{suffix})"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="swf-abc-diff",
        description=(
            "Compare two SWF binaries and diff the ActionScript Bytecode (AVM2) "
            "found in DoABC tags. Built for HF/HFX mod safety review."
        ),
        epilog=(
            "examples:\n"
            "  swf-abc-diff info game.swf\n"
            "  swf-abc-diff projector-info game.exe\n"
            "  swf-abc-diff diff baseline.swf mod.swf -o out/\n"
            "  swf-abc-diff diff vanilla.swf mod.swf --formats text,json --fail-on-risk\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    pi = sub.add_parser("info", help="Show SWF / DoABC inventory for one file")
    pi.add_argument("swf", help="Path to .swf, Flash projector .exe or .apk")
    pi.set_defaults(func=lambda a: _cmd_info(a.swf))

    pa = sub.add_parser(
        "apk-info",
        help="Show APK metadata: package, version, permissions, signer, SWFs",
    )
    pa.add_argument("apk", help="Path to an .apk")
    pa.set_defaults(func=lambda a: _cmd_apk_info(a.apk))

    pp = sub.add_parser(
        "projector-info",
        aliases=["pe-info"],
        help=(
            "Show Flash Player projector identity + embedded Flash Player "
            "version for an .exe"
        ),
    )
    pp.add_argument("exe", help="Path to a Flash projector .exe (PE)")
    pp.set_defaults(func=lambda a: _cmd_projector_info(a.exe))

    pd = sub.add_parser("dump-abc", help="Extract one DoABC payload as a raw .abc file")
    pd.add_argument("swf")
    pd.add_argument("-o", "--out", help="Output path (default: <stem>.blockN.abc)")
    pd.add_argument("-n", "--block", type=int, default=0, help="DoABC block index")
    pd.set_defaults(func=lambda a: _cmd_dump_abc(a.swf, a.out, a.block))

    px = sub.add_parser("disasm", help="Disassemble method bodies from one DoABC block")
    px.add_argument("swf")
    px.add_argument("-n", "--block", type=int, default=0)
    px.add_argument("-m", "--method", help="Method index or name substring filter")
    px.add_argument("--limit", type=int, default=20, help="Max method bodies to print")
    px.set_defaults(func=lambda a: _cmd_disasm(a.swf, a.block, a.method, a.limit))

    pe = sub.add_parser(
        "extract-swf",
        help="Extract the embedded SWF from a Flash projector .exe (or raw container)",
    )
    pe.add_argument("swf", help="Path to .exe projector, .apk or container")
    pe.add_argument("-o", "--out", help="Output .swf path (default: <stem>.extracted.swf)")
    pe.add_argument(
        "--entry",
        help="ZIP/APK member to extract (default: auto-select the game SWF)",
    )
    pe.set_defaults(func=lambda a: _cmd_extract_swf(a.swf, a.out, a.entry))

    pf = sub.add_parser("diff", help="Diff DoABC/ActionScript bytecode between two SWFs")
    pf.add_argument("before", help="Baseline SWF / projector / APK (e.g. official HFX APK)")
    pf.add_argument("after", help="Candidate SWF / projector / APK (e.g. a mod)")
    pf.add_argument(
        "-o",
        "--out-dir",
        help="Directory for report files (text/html/json)",
    )
    pf.add_argument(
        "--basename",
        default="diff",
        help="Base filename for reports (default: diff)",
    )
    pf.add_argument(
        "--formats",
        default="text,html,json",
        help="Comma list: text,html,json (default: all)",
    )
    pf.add_argument(
        "--stdout",
        action="store_true",
        help="Print text report to stdout even when -o is set",
    )
    pf.add_argument(
        "--include-unchanged",
        action="store_true",
        help="Include unchanged methods in the report (verbose)",
    )
    pf.add_argument(
        "--max-unified",
        type=int,
        default=80,
        help="Max changed methods with full unified diff in text/HTML",
    )
    pf.add_argument(
        "--max-body-lines",
        type=int,
        default=400,
        help="Truncate any single unified diff beyond this many lines",
    )
    pf.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Suppress timestamped progress lines on stderr (verdict line and report paths still print)",
    )
    pf.add_argument(
        "--fail-on-change",
        action="store_true",
        help="Exit 1 if any class/method changes were detected",
    )
    pf.add_argument(
        "--fail-on-risk",
        action="store_true",
        help="Exit 1 if any critical/high risk finding was raised",
    )
    pf.set_defaults(func=_cmd_diff)
    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except SwfError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except FileNotFoundError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
