"""Inspect GDSII and OASIS over MCP stdio. Set --output-dir to enable new files."""

import argparse
import json
import os
import re
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, Literal, NotRequired, cast

from . import patterns
from ._native import Layout, _inventory_summary_json, _verify_json

try:
    from mcp.server import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp.types import ToolAnnotations
    from pydantic import Field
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


_Format = Literal["gds", "oas"]


class _OutputReport(TypedDict):
    target_format: _Format
    dbu_nm: float
    diagnostics: list[_Diagnostic]
    file: NotRequired[str]
    size_bytes: NotRequired[int]
    code: NotRequired[Literal["conversion_preflight_failed"]]
    message: NotRequired[str]


class _OutputResult(TypedDict):
    schema_version: Literal[1]
    status: Literal["ok", "error"]
    report: _OutputReport


_U32 = Annotated[int, Field(strict=True, ge=0, le=2**32 - 1)]
_Layers = Annotated[list[tuple[_U32, _U32]], Field(min_length=1)]
_Factor = Annotated[int, Field(strict=True, ge=1, le=2**32 - 1)]
_Tolerance = Annotated[float, Field(strict=True, gt=0, allow_inf_nan=False)]


_Dbu = Annotated[int, Field(strict=True, ge=-(2**63), le=2**63 - 1)]
_Point = tuple[_Dbu, _Dbu]
_Axis = Annotated[list[_Factor], Field(min_length=1, max_length=32)]


def _diagnostics(layout: Layout, to: _Format, factor: int = 1) -> list[_Diagnostic]:
    rows = layout.diagnostics(to, regrid_factor=factor)
    # The Python API returns layer tuples. Match the CLI's named fields.
    for row in rows:
        if row["layer"] is not None:
            number, datatype = row["layer"]
            row["layer"] = {"number": number, "datatype": datatype}
    return cast(list[_Diagnostic], rows)


def _output_format(name: str) -> _Format:
    # Accept a portable basename only. Block alternate data streams, device
    # names and Windows separators even when the server runs on Unix.
    if (
        not name
        or name != name.strip()
        or name.startswith(".")
        or re.search(r'[\x00-\x1f<>:"/\\|?*]', name)
        or re.fullmatch(
            r"CON|PRN|AUX|NUL|(?:COM|LPT)[0-9¹²³]|CONIN\$|CONOUT\$",
            name.split(".", 1)[0].rstrip(),
            re.IGNORECASE,
        )
    ):
        raise ToolError("Output must be a single, portable filename.")
    suffix = Path(name).suffix.lower()
    if suffix in (".gds", ".gdsii", ".gds2"):
        return "gds"
    if suffix in (".oas", ".oasis"):
        return "oas"
    raise ToolError("Output must have a GDSII or OASIS extension.")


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
    output_dir: Path | None = None,
    max_output_bytes: int = 512 * 1024**2,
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
    def layout_check(
        path: str, to: Literal["gds", "oas"], regrid_factor: _Factor = 1
    ) -> _CheckResult:
        """Preflight a file inside the configured root without writing it.

        regrid_factor refines the grid exactly, preserving physical dimensions.
        Read report.can_write and diagnostics for target format constraints.
        """
        with _tool_errors():
            layout = Layout.read(source_file(path), oas_budget_bytes=oas_budget_bytes)
            rows = _diagnostics(layout, to, regrid_factor)
        can_write = all(row["severity"] != "error" for row in rows)
        report: _Preflight = {
            "file": path,
            "target_format": to,
            "regrid_factor": regrid_factor,
            "can_write": can_write,
            "diagnostics": rows,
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

    if output_dir is None:
        return server

    directory = output_dir.stat()
    create_only = ToolAnnotations(
        read_only_hint=False, destructive_hint=False, open_world_hint=False
    )

    def publish(layout: Layout, output: str, target: _Format) -> _OutputResult:
        rows = _diagnostics(layout, target)
        report: _OutputReport = {
            "target_format": target,
            "dbu_nm": layout.dbu_nm,
            "diagnostics": rows,
        }
        if any(row["severity"] == "error" for row in rows):
            report["code"] = "conversion_preflight_failed"
            report["message"] = "conversion preflight failed"
            return {"schema_version": 1, "status": "error", "report": report}

        # Recheck the configured directory after decoding, before the native
        # writer stages its file. Never resolve the destination's final name.
        if output_dir.resolve(strict=True) != output_dir or not os.path.samestat(
            output_dir.stat(), directory
        ):
            raise ToolError("The configured output directory changed.")
        path = output_dir / output
        report["file"] = path.relative_to(root).as_posix()
        try:
            report["size_bytes"] = layout._write_new(path, max_output_bytes)
        except FileExistsError as error:
            raise ToolError("Output already exists. Choose a new filename.") from error
        return {"schema_version": 1, "status": "ok", "report": report}

    @server.tool(structured_output=True, annotations=create_only)
    def layout_convert(
        path: str, output: str, regrid_factor: _Factor = 1
    ) -> _OutputResult:
        """Convert the whole file to a new .gds or .oas filename in the output directory.

        An integer grid refinement preserves physical dimensions. A preflight
        error returns diagnostics without creating a file. Never overwrites.
        """
        with _tool_errors():
            target = _output_format(output)
            layout = Layout.read(source_file(path), oas_budget_bytes=oas_budget_bytes)
            if regrid_factor != 1:
                layout = layout.regrid(regrid_factor)
            return publish(layout, output, target)

    @server.tool(structured_output=True, annotations=create_only)
    def layout_extract(
        path: str,
        output: str,
        top: str | None = None,
        layers: _Layers | None = None,
        regrid_factor: _Factor = 1,
    ) -> _OutputResult:
        """Extract a cell tree and/or [layer, datatype] pairs to a new .gds or .oas filename.

        Preserve references and refine the grid exactly if requested. Never overwrites.
        """
        with _tool_errors():
            target = _output_format(output)
            if top is None and layers is None:
                raise ToolError("Provide top, layers or both.")
            layout = Layout.read(
                source_file(path),
                layers=layers,
                top=top,
                oas_budget_bytes=oas_budget_bytes,
            )
            if regrid_factor != 1:
                layout = layout.regrid(regrid_factor)
            return publish(layout, output, target)

    @server.tool(structured_output=True, annotations=create_only)
    def layout_clip(
        path: str,
        output: str,
        top: str,
        window: tuple[_Point, _Point],
        layers: _Layers | None = None,
        tolerance_dbu: _Tolerance = 0.25,
        keep_hierarchy: Annotated[bool, Field(strict=True)] = False,
    ) -> _OutputResult:
        """Clip material in [[xmin, ymin], [xmax, ymax]] root DBU into WIN_1.

        Use a new .gds or .oas filename. Omit labels. Optionally retain fully
        enclosed subcells. Never overwrites.
        """
        with _tool_errors():
            target = _output_format(output)
            layout = Layout.clip_file(
                source_file(path),
                top,
                [window],
                layers=layers,
                oas_budget_bytes=oas_budget_bytes,
                placement_limit=placement_limit,
                tolerance_dbu=tolerance_dbu,
                keep_hierarchy=keep_hierarchy,
            )
            return publish(layout, output, target)

    @server.tool(structured_output=True, annotations=create_only)
    def layout_line_space(
        output: str,
        widths: _Axis,
        gaps: _Axis,
        count: _Factor = 10,
        length: _Factor = 10_000,
        dbu_nm: _Tolerance = 1.0,
    ) -> _OutputResult:
        """Generate a line/space matrix in a new .gds or .oas file. Never overwrites.

        Use 1 to 32 distinct positive DBU values per axis. Each group has count
        vertical lines on 1/0, with length specified in DBU. Top cell is TOP.
        """
        with _tool_errors():
            target = _output_format(output)
            layout, _ = patterns.line_space_matrix(
                widths,
                gaps,
                count=count,
                length=length,
                dbu_nm=dbu_nm,
                limit=min(100_000, placement_limit),
            )
            return publish(layout, output, target)

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root", required=True, type=Path, help="Directory allowed for local reads."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="Enable new files in an existing directory inside --root. Relative to --root.",
    )
    parser.add_argument(
        "--max-output-bytes",
        type=int,
        default=512 * 1024**2,
        help="Maximum encoded bytes per output file (default 512 MiB).",
    )
    parser.add_argument("--max-file-bytes", type=int, default=512 * 1024**2)
    parser.add_argument("--oas-budget-bytes", type=int, default=512 * 1024**2)
    parser.add_argument(
        "--placement-limit",
        type=int,
        default=1_000_000,
        help="Placement limit for verification and clipping. Also bounds generated lines.",
    )
    args = parser.parse_args()
    if args.max_file_bytes <= 0 or not 0 < args.oas_budget_bytes <= 2**63 - 1:
        parser.error(
            "Byte limits must be positive, and the OASIS budget must fit in 63 bits."
        )
    if not 0 < args.placement_limit <= 2**63 - 1:
        parser.error("--placement-limit must be positive and fit in 63 bits.")
    if not 0 < args.max_output_bytes <= 2**63 - 1:
        parser.error("--max-output-bytes must be positive and fit in 63 bits.")
    output_dir = None
    try:
        root = args.root.resolve(strict=True)
        if args.output_dir is not None:
            output_dir = (root / args.output_dir).resolve(strict=True)
            if not output_dir.is_dir() or not output_dir.is_relative_to(root):
                parser.error(
                    "--output-dir must be an existing directory inside --root."
                )
    except (OSError, RuntimeError) as error:
        parser.error(str(error))
    if not root.is_dir():
        parser.error("--root must point to an existing directory.")
    _server(
        root,
        args.max_file_bytes,
        args.oas_budget_bytes,
        args.placement_limit,
        output_dir,
        args.max_output_bytes,
    ).run()


if __name__ == "__main__":
    main()
