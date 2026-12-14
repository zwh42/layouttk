"""Versioned JSON jobs shared by Python and the layouttk-flow executable."""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from . import drc, hierarchy, spatial
from ._native import ClipIndex, Layout, _inventory_summary_json
from .analysis import _box
from .curves import CurveMask
from .design import manhattan
from .tiles import fingerprint, _stamp

# Required and optional keys per operation. Do not evaluate user expressions.
_FIELDS = {
    "clip": (
        "windows",
        "layers keep_hierarchy index output_vertex_limit tolerance_dbu oas_budget_bytes",
    ),
    "select": ("", "layers kind window source text min_area max_area max_results"),
    "measure": ("layer", "other"),
    "audit": ("", "required_layers grid_dbu max_examples"),
    "doctor": ("", ""),
    "repair": ("", "simplify deduplicate"),
    "optimize": ("", "fold_cells"),
    "snap": ("grid_dbu", ""),
    "drc": ("rules", "max_results"),
    "diff": ("right", "right_cell layers"),
    "route": ("start end width layer", "obstacles clearance bend_cost"),
    "curve": ("control layer", "tolerance max_segment"),
}
_WRITES = {"clip", "snap", "repair", "optimize", "route", "curve"}


def maintain(
    layout, *, deduplicate=False, simplify=False, optimize=False, fold_cells=False
):
    """Return an independent layout and record-level findings. Default is a scan."""
    if any(type(v) is not bool for v in (deduplicate, simplify, optimize, fold_cells)):
        raise ValueError("maintenance flags must be booleans")
    layout, aliases = layout._fold_cells() if fold_cells else (layout, {})
    copy, data = layout._maintenance(deduplicate, simplify, optimize)
    return copy, json.loads(data) | {"cell_aliases": aliases}


def validate(job):
    if (
        not isinstance(job, dict)
        or job.get("version") != 1
        or type(job["version"]) is not int
    ):
        raise ValueError("expected version 1")
    if set(job) - {
        "version",
        "input",
        "cell",
        "sha256",
        "operations",
        "output",
        "limit",
    }:
        raise ValueError("unknown job field")
    for key in ("input", "cell"):
        if not isinstance(job.get(key), str) or not job[key]:
            raise ValueError(f"missing {key}")
    if "sha256" in job and not isinstance(job["sha256"], str):
        raise ValueError("input fingerprint must be a string")
    limit = job.get("limit", 100_000)
    if type(limit) is not int or limit <= 0:
        raise ValueError("positive integer limit required")
    steps = job.get("operations")
    if not isinstance(steps, list) or not 1 <= len(steps) <= 100:
        raise ValueError("operations must list 1..100 steps")
    names = []
    for i, step in enumerate(steps):
        op = step.get("op") if isinstance(step, dict) else None
        if not isinstance(op, str) or op not in _FIELDS:
            raise ValueError(f"unknown operation at index {i}")
        required, optional = map(str.split, _FIELDS[op])
        keys = set(step) - {"op"}
        if keys - set(required + optional) or not set(required) <= keys:
            raise ValueError(f"unexpected or missing fields for {op} at index {i}")
        if op == "clip":
            if len(steps) != 1:
                raise ValueError("file clip must be the only operation")
            windows = step["windows"]
            if not isinstance(windows, list) or not 1 <= len(windows) <= 64:
                raise ValueError("clip requires 1..64 windows")
            for window in windows:
                if (
                    not isinstance(window, (list, tuple))
                    or len(window) != 2
                    or any(
                        not isinstance(point, (list, tuple))
                        or len(point) != 2
                        or any(type(n) is not int for n in point)
                        for point in window
                    )
                ):
                    raise ValueError("clip windows require two integer DBU corners")
                _box(window)
            if "layers" in step and not step["layers"]:
                raise ValueError("clip layers must not be empty")
            if "index" in step and Path(step["index"]).suffix != ".lti":
                raise ValueError("clip index requires a .lti filename")
            for key in ("output_vertex_limit", "oas_budget_bytes"):
                if key in step and (
                    type(step[key]) is not int or not 0 < step[key] < 2**63
                ):
                    raise ValueError(f"clip requires a positive {key} below 2**63")
            tolerance = step.get("tolerance_dbu", 0.25)
            if (
                type(tolerance) not in (int, float)
                or not math.isfinite(tolerance)
                or tolerance <= 0
            ):
                raise ValueError("clip tolerance_dbu must be positive and finite")
        if op == "snap" and (
            type(step["grid_dbu"]) is not int or not 1 <= step["grid_dbu"] < 2**32
        ):
            raise ValueError("snap requires a positive 32-bit integer pitch")
        for flag in ("fold_cells", "simplify", "deduplicate", "keep_hierarchy"):
            if flag in step and type(step[flag]) is not bool:
                raise ValueError(f"{flag} must be boolean")
        if op == "drc":
            drc.validate(step["rules"])
        if op == "repair" and not (step.get("simplify") or step.get("deduplicate")):
            raise ValueError("repair requires simplify or deduplicate")
        for key in ("layer", "other"):
            if key in step:
                spatial.pair(step[key])
        for key in ("layers", "required_layers"):
            if key in step:
                for tag in step[key]:
                    spatial.pair(tag)
        if op == "diff" and len(steps) > 1:
            raise ValueError("directional diff must be the only operation")
        names.append(op)
    if "output" in job and not (_WRITES.intersection(names) or names == ["diff"]):
        raise ValueError("read-only job has no layout output")
    if "output" in job:
        suffix = Path(job["output"]).suffix.lower()
        if suffix not in (".oas", ".oasis", ".gds", ".gdsii", ".gds2") or (
            "optimize" in names and suffix not in (".oas", ".oasis")
        ):
            raise ValueError("invalid output format for job")
    return {"operations": names, "limit": limit, "output": job.get("output")}


def snapshot(path, **options):
    path = Path(path)
    before = _stamp(path)
    digest = fingerprint(path)
    layout = Layout.read(path, **options)
    if before != _stamp(path):
        raise ValueError("input changed during inspection")
    return digest, layout


def publish(layout, target, *, compressed=False, replace=False):
    """Encode and reopen in the destination directory before publishing."""
    target = Path(target)
    with TemporaryDirectory(dir=target.parent) as directory:
        tmp = Path(directory) / ("result" + target.suffix)
        if compressed:
            layout.write_compressed_oasis(tmp)
        else:
            layout.write(tmp)
        restored = Layout.read(tmp)
        if set(restored.cell_names) != set(layout.cell_names) or set(
            restored.layers
        ) != set(layout.layers):
            raise ValueError("cell or layer mismatch during readback")
        result = dict(
            file=str(target), sha256=fingerprint(tmp), size_bytes=tmp.stat().st_size
        )
        if replace:
            tmp.replace(target)
        else:
            os.link(tmp, target)
        return result


def clip_snapshot(
    path,
    cell,
    windows,
    *,
    layers=None,
    keep_hierarchy=False,
    index=None,
    limit=100_000,
    output_vertex_limit=4_000_000,
    tolerance_dbu=0.25,
    oas_budget_bytes=512 * 1024**2,
    sha256=None,
    plan=False,
):
    """Fingerprint and clip a file directly, without retaining all source shapes."""
    path = Path(path)
    before = _stamp(path)
    digest = fingerprint(path)
    if sha256 is not None and sha256 != digest:
        raise ValueError("input fingerprint mismatch")
    windows = [(tuple(lower), tuple(upper)) for lower, upper in windows]
    if layers is not None:
        layers = [spatial.pair(tag) for tag in layers]
    read = dict(layers=layers, oas_budget_bytes=oas_budget_bytes)
    options = dict(
        placement_limit=limit,
        output_vertex_limit=output_vertex_limit,
        tolerance_dbu=tolerance_dbu,
        keep_hierarchy=keep_hierarchy,
    )
    report = dict(
        top=cell,
        output_kind="hierarchical" if keep_hierarchy else "flat_polygons",
        tolerance_dbu=tolerance_dbu,
    )
    if plan:
        summary = json.loads(
            _inventory_summary_json(path, oas_budget_bytes, cell, layers)
        )
        report.update(dbu_nm=summary["dbu_nm"], window_count=len(windows))
        layout = None
    else:
        if index is None:
            layout = Layout.clip_file(path, cell, windows, **read, **options)
        else:
            cache = ClipIndex(path, index, **read)
            layout, count = cache.clip(cell, windows, **options)
            report["index"] = dict(
                file=str(index),
                reused=cache.reused,
                blocks=cache.blocks,
                blocks_read=count,
            )
        report.update(
            dbu_nm=layout.dbu_nm,
            dbu_meters=layout.dbu_meters,
            windows=json.loads(layout._clip_windows_json(windows, keep_hierarchy)),
        )
        if keep_hierarchy:
            report["retained_cells"] = len(layout.cell_names) - len(windows)
    if before != _stamp(path):
        raise ValueError("input changed during clipping")
    return digest, layout, report


def execute(job, *, plan=False, replace=False):
    info = validate(job)
    path = Path(job["input"])
    cell = job["cell"]
    clipping = info["operations"] == ["clip"]
    if not clipping:
        digest, layout = snapshot(path)
        if "sha256" in job and job["sha256"] != digest:
            raise ValueError("input fingerprint mismatch")
        if cell not in layout.cell_names:
            raise ValueError(f"unknown cell {cell!r}")
    output = info["output"]
    if output:
        target = Path(output)
        inputs = [path] + [
            Path(step["right"]) for step in job["operations"] if step["op"] == "diff"
        ]
        if target.exists() and any(target.samefile(p) for p in inputs):
            raise ValueError("output must differ from all inputs")
        if target.exists() and not replace:
            raise FileExistsError(output)
    if clipping:
        params = dict(job["operations"][0])
        params.pop("op")
        digest, layout, result = clip_snapshot(
            path,
            cell,
            limit=info["limit"],
            plan=plan,
            sha256=job.get("sha256"),
            **params,
        )
        info.update(
            input_sha256=digest,
            cell=cell,
            dbu_nm=result["dbu_nm"],
            input_bytes=path.stat().st_size,
            results=[result],
        )
        if not plan:
            info["passes"] = True
            if output:
                info["artifact"] = publish(layout, output, replace=replace)
        return info
    audit = hierarchy.audit(layout, cell)
    info.update(
        input_sha256=digest,
        dbu_nm=layout.dbu_nm,
        cell=cell,
        input_bytes=path.stat().st_size,
        placed_records=sum(
            row["placed_shapes"] + row["placed_texts"] for row in audit["layers"]
        ),
    )
    if plan:
        return info
    limit = info["limit"]
    reports = []
    for i, step in enumerate(job["operations"]):
        params = dict(step)
        op = params.pop("op")
        try:
            if op in ("repair", "doctor", "optimize"):
                layout, result = maintain(layout, optimize=op == "optimize", **params)
            elif op == "diff":
                right_hash, right = snapshot(params.pop("right"))
                result, layout = spatial.differences(
                    layout, right, cell, limit=limit, **params
                )
                result["right_sha256"] = right_hash
            elif op == "snap":
                pitch = params["grid_dbu"]
                original = layout
                layout = layout.snap_coordinates(pitch)
                result, _ = spatial.differences(original, layout, cell, limit=limit)
                result["grid_dbu"] = pitch
                result["audit"] = hierarchy.audit(
                    layout, cell, grid_dbu=pitch, limit=limit
                )
                result["passes"] = result["audit"]["passes"]
            elif op == "route":
                tag = spatial.pair(params.pop("layer"))
                points = manhattan(**params, limit=limit)
                layout.add_path(cell, tag, points, params["width"])
                result = dict(points=points)
            elif op == "curve":
                curve = CurveMask.loads(json.dumps(params.pop("control")))
                result = curve.add_polygon(
                    layout.cell(cell),
                    spatial.pair(params.pop("layer")),
                    limit=limit,
                    **params,
                )
            else:
                function = {
                    "measure": spatial.measure,
                    "select": spatial.select,
                    "drc": drc.run,
                    "audit": hierarchy.audit,
                }[op]
                result = function(layout, cell, limit=limit, **params)
        except (
            KeyError,
            TypeError,
            ValueError,
            RuntimeError,
            OverflowError,
            OSError,
        ) as exc:
            raise ValueError(f"step {i} ({op}): {exc}") from exc
        reports.append(result)
    info["results"] = reports
    info["passes"] = all(r.get("passes", True) for r in reports)
    if output and info["passes"]:
        info["artifact"] = publish(
            layout, output, compressed="optimize" in info["operations"], replace=replace
        )
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("validate", "plan", "run", "describe"))
    parser.add_argument("job", nargs="?", default="-", help="JSON path or - for stdin")
    parser.add_argument(
        "--replace", action="store_true", help="allow replacement of a distinct output"
    )
    args = parser.parse_args()
    try:
        if args.action == "describe":
            report = {
                k: dict(required=a.split(), optional=b.split())
                for k, (a, b) in _FIELDS.items()
            }
        else:
            job = json.loads(
                sys.stdin.read()
                if args.job == "-"
                else Path(args.job).read_text(encoding="utf-8")
            )
            report = (
                validate(job)
                if args.action == "validate"
                else execute(job, plan=args.action == "plan", replace=args.replace)
            )
        print(
            json.dumps(
                dict(schema_version=1, status="ok", report=report), allow_nan=False
            )
        )
    except (
        ValueError,
        RuntimeError,
        TypeError,
        OSError,
        KeyError,
        ArithmeticError,
        AttributeError,
    ) as exc:
        error = dict(
            code="file_error" if isinstance(exc, OSError) else "job_error",
            message=str(exc),
        )
        print(json.dumps(dict(schema_version=1, status="error", report=error)))
        return 1
    return 0 if report.get("passes", True) else 2


if __name__ == "__main__":
    sys.exit(main())
