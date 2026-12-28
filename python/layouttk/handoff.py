"""Match a layout file to a submission checklist and caller-supplied evidence."""

from __future__ import annotations

import gzip
import hashlib
import math
import os
import re
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

from ._native import Layout
from .metadata import Layer


def _name(value: str, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a nonempty string")


@dataclass(frozen=True, kw_only=True)
class Evidence:
    """An external check's declared result and the bytes it refers to."""

    top: str
    layout_sha256: str
    rule_revision: str
    status: Literal["passed", "failed"]
    report_sha256: str

    def __post_init__(self) -> None:
        _name(self.top, "top")
        _name(self.rule_revision, "rule_revision")
        if self.status not in ("passed", "failed"):
            raise ValueError("status must be passed or failed")
        for digest in (self.layout_sha256, self.report_sha256):
            if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
                raise ValueError("expected a lowercase hexadecimal SHA-256 digest")


def _stamp(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _inspect(path: Path) -> dict[str, Any]:
    # The Rust decoder and hashlib read separately. Detect replacement or
    # modification between the reads without holding another copy of the file.
    with path.open("rb") as source:
        before = os.fstat(source.fileno())
        layout = Layout.read(path)
        header = source.read(4)
        if header.startswith(b"\x1f\x8b"):
            source.seek(0)
            with gzip.GzipFile(fileobj=source, mode="rb") as decoded:
                header = decoded.read(4)
        source.seek(0)
        digest = hashlib.file_digest(source, "sha256").hexdigest()
        # Reopen the path to catch replacements. Compare two handle snapshots
        # because Windows can report different metadata via stat and fstat.
        with path.open("rb") as current:
            if _stamp(before) != _stamp(os.fstat(current.fileno())):
                raise ValueError("layout changed during inspection")
    return {
        "format": "oas" if header == b"%SEM" else "gds",
        "sha256": digest,
        "size_bytes": before.st_size,
        "dbu_nm": layout.dbu_nm,
        "top_cells": sorted(layout.top_cells),
        "layers": [list(pair) for pair in sorted(layout.layers)],
    }


def manifest(
    path: str | os.PathLike[str],
    *,
    process: str,
    pdk_revision: str,
    top: str,
    dbu_nm: float,
    allowed_layers: Layer | Iterable[tuple[int, int]],
    checks: Mapping[str, str | None],
    evidence: Mapping[str, Evidence] | None = None,
) -> dict[str, Any]:
    """Return a JSON-ready receipt for the whole file, including text layers.

    Each check maps to its required rule revision, or None if inapplicable.
    Evidence is supplied by the caller. This helper does not run rule decks,
    authenticate reports or authorize fabrication.
    """
    _name(process, "process")
    _name(pdk_revision, "pdk_revision")
    _name(top, "top")
    if type(dbu_nm) not in (int, float) or not math.isfinite(dbu_nm) or dbu_nm <= 0:
        raise ValueError("dbu_nm must be positive and finite")
    allowed = set()
    pairs = (allowed_layers,) if isinstance(allowed_layers, Layer) else allowed_layers
    for number, datatype in pairs:
        if any(type(n) is not int or not 0 <= n <= 0xFFFFFFFF for n in (number, datatype)):
            raise ValueError("layer and type must be unsigned 32-bit integers")
        allowed.add((number, datatype))
    if not isinstance(checks, Mapping) or not checks:
        raise ValueError("checks must list the applicable and inapplicable checks")
    for name, revision in checks.items():
        _name(name, "check name")
        if revision is not None:
            _name(revision, "rule revision")
    supplied = {} if evidence is None else evidence
    if not isinstance(supplied, Mapping):
        raise TypeError("evidence must map check names to Evidence records")
    for name, record in supplied.items():
        if checks.get(name) is None:
            raise ValueError(f"unexpected evidence for {name!r}")
        if not isinstance(record, Evidence):
            raise TypeError(f"expected Evidence for {name!r}")

    layout = _inspect(Path(path))
    problems = []
    if top not in layout["top_cells"]:
        problems.append("top")
    if not math.isclose(dbu_nm, layout["dbu_nm"], rel_tol=1e-12):
        problems.append("dbu_nm")
    unexpected = [pair for pair in layout["layers"] if tuple(pair) not in allowed]
    if unexpected:
        problems.append("layers")

    results = {}
    for name, revision in sorted(checks.items()):
        item = supplied.get(name)
        if revision is None:
            results[name] = "not_applicable"
        elif item is None:
            results[name] = "missing"
        elif (
            item.top != top
            or item.layout_sha256 != layout["sha256"]
            or item.rule_revision != revision
        ):
            results[name] = "stale"
        else:
            results[name] = item.status
    return {
        "schema_version": 1,
        "requirements": {
            "process": process,
            "pdk_revision": pdk_revision,
            "top": top,
            "dbu_nm": dbu_nm,
            "allowed_layers": [list(pair) for pair in sorted(allowed)],
            "checks": dict(sorted(checks.items())),
        },
        "layout": layout,
        "problems": problems,
        "unexpected_layers": unexpected,
        "checks": results,
        "evidence": {key: asdict(item) for key, item in sorted(supplied.items())},
        "complete": not problems and all(
            status in ("passed", "not_applicable") for status in results.values()
        ),
    }


def verify(path: str | os.PathLike[str], receipt: Mapping[str, Any]) -> bool:
    """Recompute a trusted receipt. Return False for changes or incomplete checks."""
    if receipt.get("schema_version") != 1:
        raise ValueError("unsupported handoff schema version")
    evidence = {key: Evidence(**value) for key, value in receipt["evidence"].items()}
    current = manifest(path, evidence=evidence, **receipt["requirements"])
    return current["complete"] is True and current == receipt
