"""swf-abc-diff — SWF DoABC / AVM2 ActionScript bytecode differ for HF mod safety review."""

__version__ = "1.2.0"

from .abc import AbcFile, parse_abc
from .container_diff import ContainerDiff, diff_containers
from .diff import DiffResult, diff_swfs
from .projector import ProjectorInfo, projector_info
from .report import render_html, render_text, result_to_json, write_reports
from .swf import SwfFile, load_swf

__all__ = [
    "__version__",
    "AbcFile",
    "parse_abc",
    "ContainerDiff",
    "diff_containers",
    "DiffResult",
    "diff_swfs",
    "ProjectorInfo",
    "projector_info",
    "render_html",
    "render_text",
    "result_to_json",
    "write_reports",
    "SwfFile",
    "load_swf",
]
