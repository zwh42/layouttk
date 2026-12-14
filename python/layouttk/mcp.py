"""Local GDSII and OASIS inspection, preflight and comparison over MCP stdio."""

import argparse
import json
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, Literal, NotRequired, cast

from . import drc, flow, spatial
from .hierarchy import audit
from ._native import Layout, _inventory_summary_json, _verify_json

try:
    from mcp.server import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp.types import ToolAnnotations
    from pydantic import Field, StrictBool
    from typing_extensions import TypedDict
except ModuleNotFoundError:
    raise SystemExit(
        'Install the MCP extra with pip install "layouttk[mcp]".'
    ) from None


class _LayerPair(TypedDict):
    number: int
    datatype: int


class _Layer(_LayerPair):
    has_shapes: bool
    has_text: bool
    shape_names: list[str]
    text_names: list[str]


class _LayerNameRule(TypedDict):
    name: str
    text: bool
    layers: tuple[int | None, int | None]
    datatypes: tuple[int | None, int | None]


class _InventorySummary(TypedDict):
    format: Literal["gds", "oas"]
    name: str
    dbu_nm: float
    top_cells: list[str]
    selected_top: str | None
    layers: list[_Layer]
    layer_names: list[_LayerNameRule]


class _Result(TypedDict):
    schema_version: Literal[1]
    status: Literal["ok"]
    report: _InventorySummary


class _CellCount(TypedDict):
    name: str
    reference_records: int
    direct_instances: int
    placements: int
    empty_definition: bool
    has_shapes: bool
    has_text: bool


class _LayerCount(TypedDict):
    layer: _LayerPair
    direct_shapes: int
    direct_texts: int
    placed_shapes: int
    placed_polygons: int
    placed_paths: int
    placed_circles: int
    placed_texts: int


class _GridPoint(TypedDict):
    layer: _LayerPair
    placed_index: int
    kind: Literal["polygon", "path", "circle", "text"]
    point_index: int
    xy: tuple[int, int]


class _GridCheck(TypedDict):
    grid_dbu: int
    checked_points: int
    off_grid_points: int
    examples: list[_GridPoint]


class _Audit(TypedDict):
    cell: str
    dbu_nm: float
    cells: list[_CellCount]
    layers: list[_LayerCount]
    missing_layers: list[_LayerPair]
    grid: _GridCheck | None
    passes: bool


class _AuditResult(TypedDict):
    schema_version: Literal[1]
    status: Literal["ok"]
    report: _Audit


class _Diagnostic(TypedDict):
    severity: Literal["error", "warning"]
    cell: str | None
    element: int | None
    layer: _LayerPair | None
    field: str
    reason: str


class _Preflight(TypedDict):
    file: str
    target_format: Literal["gds", "oas"]
    regrid_factor: int
    can_write: bool
    diagnostics: list[_Diagnostic]
    code: NotRequired[Literal["conversion_preflight_failed"]]
    message: NotRequired[str]


class _CheckResult(TypedDict):
    schema_version: Literal[1]
    status: Literal["ok", "error"]
    report: _Preflight


class _CellDifference(TypedDict):
    cell: str
    missing: bool
    placements: bool
    shapes: bool
    texts: bool
    properties: bool


class _LayerDifference(TypedDict):
    layer: _LayerPair
    differing_contours: int


class _Verification(TypedDict):
    left_top: str
    right_top: str
    dbu_nm: float
    dbu_meters: float
    tolerance_dbu: float
    geometry_equal: bool
    stored_equal: bool
    library_properties_differ: bool
    cell_differences: list[_CellDifference]
    layer_differences: list[_LayerDifference]


class _VerifyResult(TypedDict):
    schema_version: Literal[1]
    status: Literal["equal", "different"]
    report: _Verification


_U32 = Annotated[int, Field(strict=True, ge=0, le=2**32 - 1)]
_Layers = Annotated[list[tuple[_U32, _U32]], Field(min_length=1)]
_Factor = Annotated[int, Field(strict=True, ge=1, le=2**32 - 1)]
_Tolerance = Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)]


_Tag = tuple[_U32, _U32]
_Samples = Annotated[int, Field(strict=True, ge=0, le=1000)]
_Window = tuple[tuple[int, int], tuple[int, int]]
_Dbu = Annotated[int, Field(strict=True, ge=-(2**63), le=2**63 - 1)]
_Corner = tuple[_Dbu, _Dbu]
_Windows = Annotated[list[tuple[_Corner, _Corner]], Field(min_length=1, max_length=64)]
_ClipLimit = Annotated[int, Field(strict=True, gt=0, le=2**63 - 1)]
_VertexLimit = Annotated[int, Field(strict=True, gt=0, le=4_000_000)]


class _Rule(TypedDict):
    op: Literal[
        "width",
        "space",
        "notch",
        "area",
        "hole_area",
        "grid",
        "enclosure",
        "separation",
        "overlap",
    ]
    layer: _Tag
    minimum: _Factor
    other: NotRequired[_Tag]


class _TaskResult(TypedDict):
    schema_version: Literal[1]
    status: Literal["ok"]
    input_sha256: str


class _Hit(TypedDict):
    path: list[tuple[str, int, int]]
    placed_index: int
    layer: _Tag
    kind: Literal["text", "circle", "path", "polygon"]
    area_dbu2: float
    bounds: _Window | None
    text: str | None


class _QueryReport(TypedDict):
    cell: str
    dbu_nm: float
    count: int
    truncated: bool
    records: list[_Hit]


class _QueryResult(_TaskResult):
    report: _QueryReport


class _MeasureReport(TypedDict):
    dbu_nm: float
    bounds: _Window | None
    area_dbu2: float
    perimeter_dbu: float
    distance_dbu: NotRequired[float]
    point_a: NotRequired[tuple[float, float]]
    point_b: NotRequired[tuple[float, float]]
    overlap_dbu2: NotRequired[float]


class _MeasureResult(_TaskResult):
    report: _MeasureReport


class _Example(TypedDict):
    cell: str
    element: int | None
    code: str


class _DoctorReport(TypedDict):
    records_before: int
    records_after: int
    removed_duplicates: int
    removed_vertices: int
    compacted_runs: int
    cell_aliases: dict[str, str]
    findings: dict[str, int]
    examples: list[_Example]


class _DoctorResult(_TaskResult):
    report: _DoctorReport


class _Marker(TypedDict):
    rule: int
    bounds: tuple[int, int, int, int]
    edges: list[_Window] | None


class _RuleReport(TypedDict):
    cell: str
    dbu_nm: float
    rules: list[_Rule]
    counts: list[int]
    passes: bool
    truncated: bool
    markers: list[_Marker]


class _RuleResult(_TaskResult):
    report: _RuleReport


class _Change(TypedDict):
    layer: _Tag
    change: Literal["added", "removed"]
    overlay_layer: _Tag
    area_dbu2: float
    bounds: _Window


class _DiffReport(TypedDict):
    geometry_equal: bool
    dbu_nm: float
    changes: list[_Change]
    right_sha256: str


class _DiffResult(_TaskResult):
    report: _DiffReport


class _Point(TypedDict):
    x: int
    y: int


class _Bounds(TypedDict):
    lower: _Point
    upper: _Point


class _WindowResult(TypedDict):
    cell: str
    window: _Bounds
    polygons: int
    references: NotRequired[int]


class _ClipReport(TypedDict):
    top: str
    dbu_meters: float
    dbu_nm: float
    output_kind: Literal["hierarchical", "flat_polygons"]
    tolerance_dbu: float
    windows: list[_WindowResult]
    retained_cells: NotRequired[int]


class _ClipResult(_TaskResult):
    report: _ClipReport


class _Artifact(TypedDict):
    file: str
    sha256: str
    size_bytes: int
    maintenance: NotRequired[_DoctorReport]
    clip: NotRequired[_ClipReport]


class _ExportResult(_TaskResult):
    report: _Artifact


@contextmanager
def _tool_errors() -> Iterator[None]:
    try:
        yield
    except (OSError, ValueError, RuntimeError, OverflowError) as error:
        raise ToolError(str(error)) from error


def _server(
    root: Path,
    max_file_bytes: int,
    oas_budget_bytes: int,
    placement_limit: int,
    output_root: Path | None = None,
) -> MCPServer:
    server = MCPServer("layouttk")
    read_only = ToolAnnotations(read_only_hint=True, open_world_hint=False)

    def source_file(path: str) -> Path:
        if not path:
            raise ToolError("Provide a GDSII or OASIS file path.")
        source = (root / path).resolve(strict=True)
        if not source.is_relative_to(root):
            raise ToolError("The file must be inside the configured root.")
        info = source.stat()
        if not stat.S_ISREG(info.st_mode):
            raise ToolError("The path must point to a regular file.")
        if info.st_size > max_file_bytes:
            raise ToolError(f"The file exceeds the {max_file_bytes}-byte input limit.")
        return source

    @server.tool(structured_output=True, annotations=read_only)
    def layout_metadata(path: str) -> _Result:
        """Read DBU in nanometres, top-cell names, layer/type pairs and embedded layer names.

        Pass a local GDSII or OASIS file path relative to the configured root or
        an absolute path within that root. The report scans all cell definitions.
        """
        with _tool_errors():
            report = json.loads(
                _inventory_summary_json(source_file(path), oas_budget_bytes)
            )
        return {"schema_version": 1, "status": "ok", "report": report}

    @server.tool(structured_output=True, annotations=read_only)
    def layout_audit(
        path: str,
        cell: str,
        required_layers: _Layers | None = None,
        grid_dbu: Annotated[int, Field(strict=True, ge=1, le=2**63 - 1)] | None = None,
        max_examples: Annotated[int, Field(strict=True, ge=0, le=1000)] = 20,
    ) -> _AuditResult:
        """Count placements and layer contents under one cell in a file inside the root.

        Require shapes with [layer, datatype] pairs. Optional grid_dbu checks
        placed vertices, path centerlines, circle centers and text origins.
        Read report.passes even on success. This does not run process DRC.
        """
        with _tool_errors():
            layout = Layout.read(source_file(path), oas_budget_bytes=oas_budget_bytes)
            report = audit(
                layout,
                cell,
                required_layers=required_layers or (),
                grid_dbu=grid_dbu,
                limit=placement_limit,
                max_examples=max_examples,
            )
        return {"schema_version": 1, "status": "ok", "report": cast(_Audit, report)}

    @server.tool(structured_output=True, annotations=read_only)
    def layout_check(
        path: str, to: Literal["gds", "oas"], regrid_factor: _Factor = 1
    ) -> _CheckResult:
        """Preflight a file inside the configured root without writing it.

        regrid_factor refines the grid exactly, preserving physical dimensions.
        Read report.can_write and diagnostics for target format constraints.
        """
        with _tool_errors():
            layout = Layout.read(source_file(path), oas_budget_bytes=oas_budget_bytes)
            rows = layout.diagnostics(to, regrid_factor=regrid_factor)
        # The Python API returns layer tuples. Match the CLI's named fields.
        for row in rows:
            if row["layer"] is not None:
                number, datatype = row["layer"]
                row["layer"] = {"number": number, "datatype": datatype}
        can_write = all(row["severity"] != "error" for row in rows)
        report: _Preflight = {
            "file": path,
            "target_format": to,
            "regrid_factor": regrid_factor,
            "can_write": can_write,
            "diagnostics": cast(list[_Diagnostic], rows),
        }
        if not can_write:
            report["code"] = "conversion_preflight_failed"
            report["message"] = "conversion preflight failed"
        return {
            "schema_version": 1,
            "status": "ok" if can_write else "error",
            "report": report,
        }

    @server.tool(structured_output=True, annotations=read_only)
    def layout_verify(
        left: str,
        right: str,
        left_top: str | None = None,
        right_top: str | None = None,
        layers: _Layers | None = None,
        tolerance_dbu: _Tolerance = 0.25,
    ) -> _VerifyResult:
        """Compare two files inside the configured root on matching physical grids.

        Specify the top for each file with multiple roots. Omit layers for all
        layers or pass [layer, datatype] pairs. tolerance_dbu controls path and
        circle sampling. A completed comparison returns equal or different.
        """
        with _tool_errors():
            report: _Verification = json.loads(
                _verify_json(
                    source_file(left),
                    source_file(right),
                    left_top,
                    right_top,
                    layers,
                    oas_budget_bytes,
                    placement_limit,
                    tolerance_dbu,
                )
            )
        equal = report["geometry_equal"] and report["stored_equal"]
        return {
            "schema_version": 1,
            "status": "equal" if equal else "different",
            "report": report,
        }

    def snapshot(path):
        return flow.snapshot(source_file(path), oas_budget_bytes=oas_budget_bytes)

    def result(digest, report):
        return {
            "schema_version": 1,
            "status": "ok",
            "input_sha256": digest,
            "report": report,
        }

    @server.tool(structured_output=True, annotations=read_only)
    def layout_query(
        path: str,
        cell: str,
        layers: _Layers | None = None,
        kind: Literal["circle", "polygon", "text", "path"] | None = None,
        source: str | None = None,
        text: str | None = None,
        window: _Window | None = None,
        min_area: float = 0,
        max_area: float | None = None,
        max_results: _Samples = 100,
        limit: Annotated[int, Field(strict=True, gt=0, le=2**63 - 1)] = 100_000,
    ) -> _QueryResult:
        """Select placed objects. Path rows give source cell, stored index and repetition ordinal.
        Window corners are DBU, full outline area is DBU squared. Check count and truncated. The server placement limit also applies.
        """
        with _tool_errors():
            digest, layout = snapshot(path)
            return result(
                digest,
                spatial.select(
                    layout,
                    cell,
                    layers=layers,
                    kind=kind,
                    source=source,
                    text=text,
                    window=window,
                    min_area=min_area,
                    max_area=max_area,
                    max_results=max_results,
                    limit=min(limit, placement_limit),
                ),
            )

    @server.tool(structured_output=True, annotations=read_only)
    def layout_measure(
        path: str, cell: str, layer: _Tag, other: _Tag | None = None
    ) -> _MeasureResult:
        """Measure merged area, perimeter, bounds and optional distance to another layer in DBU."""
        with _tool_errors():
            digest, layout = snapshot(path)
            return result(
                digest,
                spatial.measure(layout, cell, layer, other, limit=placement_limit),
            )

    def maintenance(layout, cell, simplify, deduplicate, optimize, fold_cells):
        if fold_cells and not optimize:
            raise ValueError("fold_cells requires optimize")
        if cell is not None:
            layout = layout.extract(cell)
        return flow.maintain(
            layout, simplify=simplify, deduplicate=deduplicate,
            optimize=optimize, fold_cells=fold_cells,
        )

    @server.tool(structured_output=True, annotations=read_only)
    def layout_doctor(
        path: str,
        cell: str | None = None,
        simplify: StrictBool = False,
        deduplicate: StrictBool = False,
        optimize: StrictBool = False,
        fold_cells: StrictBool = False,
    ) -> _DoctorResult:
        """Scan definitions or preview export flags without writing. Select cell with dependencies first.
        Removing duplicates includes references. Folding cells requires optimize and loses alias names.
        """
        with _tool_errors():
            digest, layout = snapshot(path)
            _, report = maintenance(layout, cell, simplify, deduplicate, optimize, fold_cells)
            return result(digest, report)

    @server.tool(structured_output=True, annotations=read_only)
    def layout_drc(
        path: str,
        cell: str,
        rules: Annotated[list[_Rule], Field(min_length=1, max_length=100)],
        max_results: _Samples = 100,
    ) -> _RuleResult:
        """Run geometric rules with layouttk[drc]. Minimum is in DBU, or DBU² for area/hole_area.
        Enclosure checks that layer surrounds other. Check passes, counts and truncated.
        """
        with _tool_errors():
            digest, layout = snapshot(path)
            return result(
                digest,
                drc.run(
                    layout, cell, rules, max_results=max_results, limit=placement_limit
                ),
            )

    @server.tool(structured_output=True, annotations=read_only)
    def layout_diff(
        path: str,
        right: str,
        cell: str,
        right_cell: str | None = None,
        layers: _Layers | None = None,
    ) -> _DiffResult:
        """Locate added and removed filled material in compatible DBU. Use layout_verify for records."""
        with _tool_errors():
            digest, layout = snapshot(path)
            other_hash, other = snapshot(right)
            report, _ = spatial.differences(
                layout,
                other,
                cell,
                right_cell=right_cell,
                layers=layers,
                limit=placement_limit,
            )
            return result(digest, dict(report, right_sha256=other_hash))

    def clip(
        path,
        cell,
        windows,
        layers,
        keep_hierarchy,
        limit,
        output_vertex_limit,
        digest=None,
    ):
        return flow.clip_snapshot(
            source_file(path),
            cell,
            windows,
            layers=layers,
            keep_hierarchy=keep_hierarchy,
            limit=min(limit, placement_limit),
            output_vertex_limit=output_vertex_limit,
            oas_budget_bytes=oas_budget_bytes,
            sha256=digest,
        )

    @server.tool(structured_output=True, annotations=read_only)
    def layout_clip(
        path: str,
        cell: str,
        windows: _Windows,
        layers: _Layers | None = None,
        keep_hierarchy: StrictBool = False,
        limit: _ClipLimit = 100_000,
        output_vertex_limit: _VertexLimit = 4_000_000,
    ) -> _ClipResult:
        """Preview 1..64 material windows in cell DBU, with lower and upper corners.
        No text or properties. Output counts are direct records per window. The server
        placement cap applies. Repeat the options and input_sha256 with layout_export.
        """
        with _tool_errors():
            digest, _, report = clip(
                path, cell, windows, layers, keep_hierarchy, limit, output_vertex_limit
            )
            return result(digest, report)

    if output_root is not None:

        @server.tool(
            structured_output=True,
            annotations=ToolAnnotations(
                read_only_hint=False, destructive_hint=False, open_world_hint=False
            ),
        )
        def layout_export(
            path: str,
            filename: str,
            input_sha256: str,
            cell: str | None = None,
            optimize: StrictBool = False,
            simplify: StrictBool = False,
            deduplicate: StrictBool = False,
            fold_cells: StrictBool = False,
            windows: _Windows | None = None,
            layers: _Layers | None = None,
            keep_hierarchy: StrictBool = False,
            limit: _ClipLimit = 100_000,
            output_vertex_limit: _VertexLimit = 4_000_000,
        ) -> _ExportResult:
            """Export to a new basename in the server output directory. Pin the input with layout_query's SHA-256.
            Preview the same flags with layout_doctor first. Optimize requires OASIS.
            For a material clip, use cell and windows with the same options as layout_clip,
            without maintenance flags. Deduplication includes references. Folding loses alias names. Never overwrites.
            """
            with _tool_errors():
                if (
                    not filename
                    or Path(filename).name != filename
                    or any(c in filename for c in "/\\:")
                ):
                    raise ValueError("use a plain output filename")
                if windows is not None:
                    if not cell or simplify or deduplicate or optimize or fold_cells:
                        raise ValueError("clip requires cell and no maintenance flags")
                    digest, layout, report = clip(
                        path,
                        cell,
                        windows,
                        layers,
                        keep_hierarchy,
                        limit,
                        output_vertex_limit,
                        input_sha256,
                    )
                    artifact = flow.publish(layout, output_root / filename)
                    return result(digest, dict(artifact, clip=report))
                if (
                    layers is not None
                    or keep_hierarchy
                    or limit != 100_000
                    or output_vertex_limit != 4_000_000
                ):
                    raise ValueError("clip options require windows")
                digest, layout = snapshot(path)
                if input_sha256 != digest:
                    raise ValueError("input fingerprint mismatch")
                report = None
                if simplify or deduplicate or optimize or fold_cells:
                    layout, report = maintenance(
                        layout, cell, simplify, deduplicate, optimize, fold_cells
                    )
                elif cell is not None:
                    layout = layout.extract(cell)
                artifact = flow.publish(layout, output_root / filename, compressed=optimize)
                if report is not None:
                    artifact["maintenance"] = report
                return result(digest, artifact)

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root", required=True, type=Path, help="Directory allowed for local reads."
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        help="Enable new-file exports to this existing directory only.",
    )
    parser.add_argument("--max-file-bytes", type=int, default=512 * 1024**2)
    parser.add_argument("--oas-budget-bytes", type=int, default=512 * 1024**2)
    parser.add_argument(
        "--placement-limit",
        type=int,
        default=1_000_000,
        help="Cap expanded placements and records per input, and points during grid audits.",
    )
    args = parser.parse_args()
    if args.max_file_bytes <= 0 or not 0 < args.oas_budget_bytes <= 2**63 - 1:
        parser.error(
            "Byte limits must be positive, and the OASIS budget must fit in 63 bits."
        )
    if not 0 < args.placement_limit <= 2**63 - 1:
        parser.error("--placement-limit must be positive and fit in 63 bits.")
    try:
        root = args.root.resolve(strict=True)
    except (OSError, RuntimeError) as error:
        parser.error(str(error))
    if not root.is_dir():
        parser.error("--root must point to an existing directory.")
    output_root = args.output_root.resolve() if args.output_root else None
    if output_root is not None and not output_root.is_dir():
        parser.error("--output-root must be an existing directory")
    _server(
        root,
        args.max_file_bytes,
        args.oas_budget_bytes,
        args.placement_limit,
        output_root,
    ).run()


if __name__ == "__main__":
    main()
