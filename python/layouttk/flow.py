"""Generate or process layouts with versioned JSON jobs. See describe for operations."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from . import drc, generation, hierarchy, spatial
from ._native import ClipIndex, Layout, SvgClipIndex, __version__, _inventory_summary_json, _publish_new
from .analysis import _box
from .curves import CurveMask
from .design import manhattan
from .viewer import (
    _validate_3d, review_markers, scan_layers, write_layer_view, write_svg_clip, write_viewer_3d,
)
from .tiles import fingerprint, _stamp

# Required and optional keys per operation. Do not evaluate user expressions.
_FIELDS = {
    "generate": ("spec", ""),
    "scan": ("", "budget_bytes"),
    "markers": ("lyrdb", "offset limit lyrdb_sha256"),
    "polygon": ("element", ""),
    "svg": ("window", "layers labels transparent tolerance_dbu lyp lyp_sha256 read_layers budget_bytes"),
    "view3d": ("", "window layers stack tolerance_dbu lyp lyp_sha256 read_layers budget_bytes"),
    "layers": ("", "layers lyp lyp_sha256"),
    "convert": ("to", "expand_repetitions regrid_factor label_edit polygon_edit occurrence oas_text_anchors"),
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
_VIEWS = {"layers": ".lyp", "svg": ".svg", "view3d": ".html"}
_WRITES = {"generate", *_VIEWS, "convert", "clip", "snap", "repair", "optimize", "route", "curve"}


def maintain(
    layout, *, deduplicate=False, simplify=False, optimize=False, fold_cells=False
):
    """Return an independent layout and record-level findings. Default is a scan."""
    if any(type(v) is not bool for v in (deduplicate, simplify, optimize, fold_cells)):
        raise ValueError("maintenance flags must be booleans")
    layout, aliases = layout._fold_cells() if fold_cells else (layout, {})
    copy, data = layout._maintenance(deduplicate, simplify, optimize)
    return copy, json.loads(data) | {"cell_aliases": aliases}


def _extension(path):
    path = Path(path)
    if path.suffix.lower() == ".gz":
        path = path.with_suffix("")
    return path.suffix.lower()


def target_format(path):
    ext = _extension(path)
    if ext in (".oas", ".oasis"):
        return "oas"
    if ext in (".gds", ".gds2", ".gdsii"):
        return "gds"
    raise ValueError("invalid output format for job")


def _validate_label_edit(edit):
    if (
        not isinstance(edit, dict)
        or set(edit) != {"cell", "element", "expected", "text"}
        or any(not isinstance(edit[k], str) for k in ("cell", "expected", "text"))
        or not edit["cell"]
        or not edit["text"]
        or "\0" in edit["text"]
        or type(edit["element"]) is not int
        or not 0 <= edit["element"] < 2**63
    ):
        raise ValueError("label_edit requires cell, zero-based element, expected and nonempty text")


def _validate_polygon_edit(edit):
    if not isinstance(edit, dict) or edit.get("action") not in ("add", "replace", "delete"):
        raise ValueError("polygon_edit action must be add, replace or delete")
    fields = {"cell", "layer", "action"}
    if edit["action"] != "delete":
        fields.add("points")
    if edit["action"] != "add":
        fields.update(("element", "expected"))
        if type(edit.get("element")) is not int or not 0 <= edit["element"] < 2**63:
            raise ValueError("polygon_edit requires a zero-based stored element")
    if set(edit) != fields or not isinstance(edit["cell"], str) or not edit["cell"]:
        raise ValueError("invalid polygon_edit fields or cell")
    layer = edit["layer"]
    if (not isinstance(layer, (list, tuple)) or len(layer) != 2
            or any(type(v) is not int or not 0 <= v < 2**32 for v in layer)):
        raise ValueError("polygon_edit requires an unsigned layer pair")
    for field in fields & {"points", "expected"}:
        ring = edit[field]
        if not isinstance(ring, (list, tuple)) or not 3 <= len(ring) <= 8190 or any(
            not isinstance(p, (list, tuple)) or len(p) != 2
            or any(type(v) is not int or not -(2**63) <= v < 2**63 for v in p) for p in ring
        ):
            raise ValueError("polygon_edit requires 3..8190 integer DBU coordinate pairs")


def _validate_occurrence(path, edit):
    if not edit or edit.get("action") not in ("replace", "delete"):
        raise ValueError("occurrence requires a replace or delete polygon_edit")
    if (not isinstance(path, (list, tuple)) or not 1 <= len(path) <= 64
            or any(not isinstance(step, (list, tuple)) or len(step) != 3
                   or not isinstance(step[0], str) or not step[0]
                   or type(step[1]) is not int or not 0 <= step[1] < 2**63
                   or type(step[2]) is not int or not 0 <= step[2] < 2**64 for step in path)):
        raise ValueError("occurrence requires 1..64 [cell, record, repetition ordinal] triples")
    if tuple(path[-1][:2]) != (edit["cell"], edit["element"]):
        raise ValueError("occurrence must end at the edited polygon")


def prepare_conversion(layout, to, *, regrid_factor=1, expand_repetitions=None, label_edit=None,
                       polygon_edit=None, occurrence=None, oas_text_anchors=False):
    """Prepare every definition, leaving strict format checks to the codec."""
    if label_edit is not None:
        _validate_label_edit(label_edit)
    if occurrence is not None and polygon_edit is None:
        raise ValueError("occurrence requires polygon_edit")
    report = dict(target_format=to, regrid_factor=regrid_factor)
    if type(oas_text_anchors) is not bool:
        raise ValueError("oas_text_anchors must be boolean")
    if oas_text_anchors:
        if to != "oas":
            raise ValueError("oas_text_anchors requires OASIS output")
        layout, report["text_changes"] = layout.oas_text_anchors()
    if polygon_edit is not None:
        if label_edit is not None:
            raise ValueError("use one definition edit per conversion")
        _validate_polygon_edit(polygon_edit)
        # A guard always refers to the source DBU and record order.
        if not oas_text_anchors:
            layout = layout.regrid(1)
        cell = polygon_edit["cell"]
        if occurrence is not None:
            _validate_occurrence(occurrence, polygon_edit)
            instance = layout.edit_polygon_at(polygon_edit, occurrence)
            report.update(instance=instance, occurrence=occurrence, shared_polygon=False,
                          polygon_element=instance["element"])
        else:
            repeated = (polygon_edit["action"] != "add"
                        and layout.polygon_info(cell, polygon_edit["element"])["repeated"])
            report["shared_polygon"] = repeated or layout.cell_is_referenced(cell)
            report["polygon_element"] = layout.edit_polygon(polygon_edit)
        report["polygon_edit"] = dict(polygon_edit)
    if regrid_factor != 1 or (label_edit is not None and not oas_text_anchors):
        layout = layout.regrid(regrid_factor)
    if label_edit is not None:
        layout.replace_label(**label_edit)
        report["label_edit"] = dict(label_edit)
    if expand_repetitions is not None:
        if to != "gds":
            raise ValueError("expand_repetitions requires GDSII output")
        layout, report["expansion"] = layout.expand_for_gds(limit=expand_repetitions)
    rows = layout.diagnostics(to)
    for row in rows:
        if row["layer"] is not None:
            number, datatype = row["layer"]
            row["layer"] = {"number": number, "datatype": datatype}
    report.update(
        diagnostics=rows, can_write=all(row["severity"] != "error" for row in rows)
    )
    return layout, report


def _is_generation(steps):
    return (
        isinstance(steps, list) and len(steps) == 1 and isinstance(steps[0], dict)
        and steps[0].get("op") == "generate"
    )


def _read_job(text):
    # Keep the existing JSON behavior for processing jobs. For new designs
    # never let the JSON decoder silently replace a dimension or output path.
    duplicate = False

    def record(pairs):
        nonlocal duplicate
        fields = dict(pairs)
        duplicate |= len(fields) != len(pairs)
        return fields

    job = json.loads(text, object_pairs_hook=record)
    if duplicate and isinstance(job, dict) and _is_generation(job.get("operations")):
        raise ValueError("duplicate JSON field in generation job")
    return job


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
    steps = job.get("operations")
    if not isinstance(steps, list) or not 1 <= len(steps) <= 100:
        raise ValueError("operations must list 1..100 steps")
    generating = _is_generation(steps)
    for key in ("input", "cell"):
        if key not in job and (key == "cell" or generating):
            continue
        if not isinstance(job.get(key), str) or not job[key]:
            raise ValueError(f"missing {key}")
    if "sha256" in job and not isinstance(job["sha256"], str):
        raise ValueError("input fingerprint must be a string")
    limit = job.get("limit", generation.DEFAULT_LIMIT if generating else 100_000)
    if type(limit) is not int or limit <= 0:
        raise ValueError("positive integer limit required")
    names = []
    for i, step in enumerate(steps):
        op = step.get("op") if isinstance(step, dict) else None
        if not isinstance(op, str) or op not in _FIELDS:
            raise ValueError(f"unknown operation at index {i}")
        required, optional = map(str.split, _FIELDS[op])
        keys = set(step) - {"op"}
        if keys - set(required + optional) or not set(required) <= keys:
            raise ValueError(f"unexpected or missing fields for {op} at index {i}")
        if op == "generate":
            if len(steps) != 1 or "cell" in job:
                raise ValueError("generate takes no cell or other steps")
            if limit >= 2**63:
                raise ValueError("generation limit must be below 2**63")
            if "output" in job and (
                not isinstance(job["output"], str)
                or Path(job["output"]).suffix.lower() not in (".oas", ".oasis")
            ):
                raise ValueError("generate requires a new .oas or .oasis file")
            generation.validate(step["spec"], has_image="input" in job)
        elif op == "scan":
            if len(steps) != 1 or "cell" in job:
                raise ValueError("scan covers the entire input and takes no cell or other steps")
        elif "cell" not in job and op != "view3d":
            raise ValueError("missing cell")
        if "budget_bytes" in step:
            if type(step["budget_bytes"]) is not int or not 0 < step["budget_bytes"] < 2**63:
                raise ValueError("budget_bytes must be a positive integer")
            if op in ("svg", "view3d") and not step.get("read_layers"):
                raise ValueError("SVG or 3D budget_bytes requires read_layers")
        if op == "markers":
            if len(steps) != 1 or "output" in job:
                raise ValueError("markers must be the only operation, without output")
            if not isinstance(step["lyrdb"], str) or not step["lyrdb"]:
                raise ValueError("expected a marker file path")
            if "lyrdb_sha256" in step and not isinstance(step["lyrdb_sha256"], str):
                raise ValueError("expected a marker file SHA-256")
            if type(step.get("offset", 0)) is not int or not 0 <= step.get("offset", 0) < 2**63:
                raise ValueError("invalid marker offset")
            if type(step.get("limit", 128)) is not int or not 1 <= step.get("limit", 128) <= 512:
                raise ValueError("marker limit must be 1..512")
        if op == "polygon":
            if len(steps) != 1 or type(step["element"]) is not int or not 0 <= step["element"] < 2**63:
                raise ValueError("polygon requires a single step with a zero-based stored element")
        if op in _VIEWS:
            if len(steps) != 1:
                raise ValueError("SVG, 3D or layer view must be the only operation")
            if "lyp" in step and (not isinstance(step["lyp"], str) or not step["lyp"]):
                raise ValueError("expected the path to a layer view")
            if "lyp_sha256" in step and ("lyp" not in step or not isinstance(step["lyp_sha256"], str)):
                raise ValueError("expected a layer view and its SHA-256")
        if op in ("svg", "view3d"):
            if step.get("read_layers") and not step.get("layers"):
                raise ValueError("read_layers requires explicit numeric layers")
            if "layers" in step and not step["layers"]:
                raise ValueError("select at least one layer")
        if op == "view3d":
            _validate_3d(step.get("window"), step.get("stack"), limit, step.get("tolerance_dbu", 0.25))
        if op == "svg":
            _box(step["window"])
            if any(type(v) is not int for corner in step["window"] for v in corner):
                raise ValueError("SVG requires integer coordinates")
            tolerance = step.get("tolerance_dbu", 0.25)
            if type(tolerance) not in (int, float) or not math.isfinite(tolerance) or tolerance <= 0:
                raise ValueError("expected a positive SVG tolerance")
        if op == "convert":
            if len(steps) != 1 or step["to"] not in ("gds", "oas"):
                raise ValueError("convert requires a single step targeting gds or oas")
            if type(step.get("oas_text_anchors", False)) is not bool:
                raise ValueError("oas_text_anchors must be boolean")
            if step.get("oas_text_anchors") and step["to"] != "oas":
                raise ValueError("oas_text_anchors requires OASIS output")
            if "label_edit" in step:
                _validate_label_edit(step["label_edit"])
            if "polygon_edit" in step:
                if "label_edit" in step:
                    raise ValueError("use one definition edit per conversion")
                _validate_polygon_edit(step["polygon_edit"])
            if "occurrence" in step:
                _validate_occurrence(step["occurrence"], step.get("polygon_edit"))
                if step["occurrence"][0][0] != job["cell"]:
                    raise ValueError("occurrence must start at the job cell")
            factor = step.get("regrid_factor", 1)
            if type(factor) is not int or not 1 <= factor < 2**32:
                raise ValueError("regrid_factor must be a positive 32-bit integer")
            if "expand_repetitions" in step:
                n = step["expand_repetitions"]
                if step["to"] != "gds" or type(n) is not int or not 0 < n <= limit:
                    raise ValueError("expand_repetitions requires GDSII and a positive count within the job limit")
            if "output" in job and target_format(job["output"]) != step["to"]:
                raise ValueError("convert target does not match output extension")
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
        for flag in ("fold_cells", "simplify", "deduplicate", "keep_hierarchy", "labels", "transparent", "read_layers"):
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
        if names[0] in _VIEWS:
            suffix = _VIEWS[names[0]]
            if Path(job["output"]).suffix.lower() != suffix:
                raise ValueError(f"expected a new {suffix} filename")
        elif target_format(job["output"]) != "oas" and "optimize" in names:
            raise ValueError("invalid output format for job")
    return {"operations": names, "limit": limit, "output": job.get("output")}


def snapshot(path, *, reader=Layout.read, **options):
    path = Path(path)
    before = _stamp(path)
    digest = fingerprint(path)
    layout = reader(path, **options)
    if before != _stamp(path):
        raise ValueError("input changed during inspection")
    return digest, layout


def publish(layout, target, *, compressed=False, replace=False):
    """Encode and reopen in the destination directory before publishing."""
    target = Path(target)
    with TemporaryDirectory(dir=target.parent) as directory:
        suffix = _extension(target) + (".gz" if target.suffix.lower() == ".gz" else "")
        tmp = Path(directory) / ("result" + suffix)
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
            _publish_new(tmp, target)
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
    first = job["operations"][0]
    if info["operations"] == ["generate"]:
        if replace:
            raise ValueError("generate only creates new files; omit --replace")
        target = info["output"]
        if target and Path(target).exists():
            raise FileExistsError(target)
        _, report = generation.generate(
            first["spec"], image=job.get("input"), output=None if plan else target,
            input_sha256=job.get("sha256"), limit=info["limit"],
        )
        info.update(input_sha256=report["input_sha256"], cell=report["audit"]["cell"],
                    dbu_nm=report["audit"]["dbu_nm"], results=[report], passes=True)
        if "file" in report:
            info["artifact"] = {key: report[key] for key in ("file", "sha256", "size_bytes")}
        return info
    path = Path(job["input"])
    if info["operations"] == ["scan"]:
        digest, counts = snapshot(path, reader=scan_layers, budget_bytes=first.get("budget_bytes", 512 * 1024**2))
        if "sha256" in job and job["sha256"] != digest:
            raise ValueError("input fingerprint mismatch")
        info.update(input_sha256=digest, dbu_nm=counts["dbu_nm"], input_bytes=path.stat().st_size,
                    results=[counts], passes=True)
        return info
    cell = job.get("cell")
    clipping = info["operations"] == ["clip"]
    if not clipping:
        if first.get("read_layers"):
            digest, layout = snapshot(path, reader=SvgClipIndex.from_file, layers=first["layers"],
                                      budget_bytes=first.get("budget_bytes", 512 * 1024**2))
        else:
            digest, layout = snapshot(path)
        if "sha256" in job and job["sha256"] != digest:
            raise ValueError("input fingerprint mismatch")
        if cell is not None and cell not in layout.cell_names:
            raise ValueError(f"unknown cell {cell!r}")
    output = info["output"]
    if output:
        target = Path(output)
        inputs = [path] + [
            Path(step["right"]) for step in job["operations"] if step["op"] == "diff"
        ]
        if target.exists() and any(target.samefile(p) for p in inputs):
            raise ValueError("output must differ from all inputs")
        if target.exists() and (not replace or first["op"] in _VIEWS):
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
    if info["operations"] in (["polygon"], ["markers"]):
        params = dict(job["operations"][0])
        if params.pop("op") == "markers":
            report = review_markers(layout, **params)
            if report["top_cell"] and report["top_cell"] != cell:
                raise ValueError("job cell differs from .lyrdb top cell")
        else:
            report = layout.polygon_info(cell, params["element"])
        info.update(input_sha256=digest, cell=cell, dbu_nm=layout.dbu_nm,
                    input_bytes=path.stat().st_size, results=[report], passes=True)
        return info
    if first["op"] in _VIEWS:
        params = dict(job["operations"][0])
        destination = None if plan else output
        op = params.pop("op")
        if op in ("svg", "view3d"):
            params.pop("read_layers", None)
            params.pop("budget_bytes", None)
            render = write_svg_clip if op == "svg" else write_viewer_3d
            report = render(layout, destination, cell=cell, limit=info["limit"], **params)
            cell = report["cell"]
        else:
            report = write_layer_view(layout, destination, **params)
        info.update(input_sha256=digest, cell=cell, dbu_nm=layout.dbu_nm,
                    input_bytes=path.stat().st_size, results=[report], passes=True)
        if output and not plan:
            info["artifact"] = dict(file=output, sha256=fingerprint(output),
                                    size_bytes=Path(output).stat().st_size)
        return info
    if info["operations"] == ["convert"]:
        params = dict(job["operations"][0])
        params.pop("op")
        layout, report = prepare_conversion(layout, **params)
        info.update(input_sha256=digest, cell=cell, dbu_nm=layout.dbu_nm,
                    input_bytes=path.stat().st_size, results=[report],
                    passes=report["can_write"])
        if output and not plan and info["passes"]:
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
    parser.add_argument("--version", action="version", version=f"layouttk-flow {__version__}")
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
            report["generate"].update(
                spec="Short prompt or v1 design object. One step, no cell. Optional job input binds a PNG/JPEG.",
                output="New .oas or .oasis only. Pin plan input_sha256 in job sha256.",
                limits=dict(generation.LIMITS),
            )
            report["view3d"].update(
                output="New offline .html only. Omit cell only for a unique top.",
                stack="Optional list of layer pairs with bottom_nm and thickness_nm. Default heights are illustrative.",
                limits=dict(shapes=100_000, vertices=500_000, layers=4096),
            )
        else:
            job = _read_job(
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
