"""Exercise the installed MCP server with an SDK client over stdio."""

import asyncio
import sys
from contextlib import asynccontextmanager

import pytest

pytest.importorskip("mcp")

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


@asynccontextmanager
async def connect(root, *options):
    params = StdioServerParameters(
        command=sys.executable,
        args=["-I", "-m", "layouttk.mcp", "--root", str(root), *options],
    )
    async with (
        stdio_client(params) as (read, write),
        ClientSession(read, write) as client,
    ):
        await client.initialize()
        yield client


async def call(client, tool, **arguments):
    result = await client.call_tool(tool, arguments)
    assert not result.is_error, result.content
    assert result.structured_content["schema_version"] == 1
    return result.structured_content


@pytest.fixture
def layouts(tmp_path):
    import klayout.db as kdb

    root = tmp_path / "layouts"
    root.mkdir()
    layout = kdb.Layout()
    layout.dbu = 0.0005
    top = layout.create_cell("TOP")
    child = layout.create_cell("DEVICE")
    top.insert(kdb.CellInstArray(child.cell_index(), kdb.Trans(10, 10)))
    top.shapes(layout.layer(kdb.LayerInfo(67, 21, "PORT"))).insert(
        kdb.Text("PIN", kdb.Trans())
    )
    child.shapes(layout.layer(kdb.LayerInfo(67, 20, "WG"))).insert(
        kdb.Box(0, 0, 10, 20)
    )
    for name in ("named chip.oas", "unnamed chip.gds"):
        layout.write(str(root / name))
    layout.write(str(tmp_path / "outside.oas"))
    (root / "invalid.oas").write_bytes(b"not a layout")
    return root


def test_mcp_lists_typed_metadata_and_reads_both_formats(layouts):
    async def check():
        async with connect(layouts) as client:
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}
            assert set(tools) == {"layout_metadata", "layout_check", "layout_verify"}
            for tool in tools.values():
                assert tool.annotations.read_only_hint
                assert not tool.annotations.open_world_hint
                assert "report" in tool.output_schema["required"]
            assert tools["layout_check"].input_schema["properties"]["to"]["enum"] == [
                "gds",
                "oas",
            ]
            assert tools["layout_verify"].input_schema["required"] == ["left", "right"]
            tool = tools["layout_metadata"]
            assert tool.input_schema["properties"]["path"]["type"] == "string"

            for path, format_name, shape_names, text_names in (
                ("named chip.oas", "oas", ["WG"], ["PORT"]),
                (str(layouts / "unnamed chip.gds"), "gds", [], []),
            ):
                result = await client.call_tool(tool.name, {"path": path})
                assert not result.is_error, result.content
                content = result.structured_content
                assert content["schema_version"] == 1
                assert content["status"] == "ok"
                report = content["report"]
                assert report["format"] == format_name
                assert report["dbu_nm"] == pytest.approx(0.5)
                assert report["top_cells"] == ["TOP"]
                assert report["selected_top"] is None
                assert report["layers"] == [
                    {
                        "number": 67,
                        "datatype": 20,
                        "has_shapes": True,
                        "has_text": False,
                        "shape_names": shape_names,
                        "text_names": [],
                    },
                    {
                        "number": 67,
                        "datatype": 21,
                        "has_shapes": False,
                        "has_text": True,
                        "shape_names": [],
                        "text_names": text_names,
                    },
                ]
                if format_name == "oas":
                    assert {
                        "name": "PORT",
                        "text": True,
                        "layers": [67, 67],
                        "datatypes": [21, 21],
                    } in report["layer_names"]
                else:
                    assert report["layer_names"] == []

    asyncio.run(check())


def test_mcp_rejects_non_layouts_and_paths_outside_root(layouts):
    async def check():
        async with connect(layouts) as client:
            for path, reason in (
                ("invalid.oas", "unrecognized file header"),
                ("../outside.oas", "inside the configured root"),
                (".", "regular file"),
            ):
                for name, arguments in (
                    ("layout_metadata", {"path": path}),
                    ("layout_check", {"path": path, "to": "gds"}),
                    ("layout_verify", {"left": path, "right": "named chip.oas"}),
                    ("layout_verify", {"left": "named chip.oas", "right": path}),
                ):
                    result = await client.call_tool(name, arguments)
                    assert result.is_error
                    assert reason in result.content[0].text

    asyncio.run(check())


@pytest.mark.parametrize(
    ("option", "reason"),
    [
        ("--max-file-bytes", "input limit"),
        ("--oas-budget-bytes", "budget"),
    ],
)
def test_mcp_applies_file_and_decoder_budgets(layouts, option, reason):
    async def check():
        async with connect(layouts, option, "1") as client:
            for name, arguments in (
                ("layout_metadata", {"path": "named chip.oas"}),
                ("layout_check", {"path": "named chip.oas", "to": "gds"}),
                (
                    "layout_verify",
                    {"left": "unnamed chip.gds", "right": "named chip.oas"},
                ),
            ):
                result = await client.call_tool(name, arguments)
                assert result.is_error
                assert reason in result.content[0].text

    asyncio.run(check())


def test_mcp_preflight_reports_locations_and_refines_without_writing(layouts):
    import klayout.db as kdb

    source = kdb.Layout()
    top = source.create_cell("TOP")
    top.shapes(source.layer(7, 3)).insert(
        kdb.Path([kdb.Point(0, 0), kdb.Point(20, 0)], 3)
    )
    source.write(str(layouts / "odd.gds"))
    before = {p: p.read_bytes() for p in layouts.iterdir()}

    async def check():
        async with connect(layouts) as client:
            args = {"path": "odd.gds", "to": "oas"}
            result = await call(client, "layout_check", **args)
            assert result["status"] == "error"
            report = result["report"]
            assert not report["can_write"]
            assert report["code"] == "conversion_preflight_failed"
            issue = next(
                row for row in report["diagnostics"] if row["field"] == "path.width"
            )
            assert issue["severity"] == "error"
            assert issue["cell"] == "TOP" and issue["element"] == 0
            assert issue["layer"] == {"number": 7, "datatype": 3}
            result = await call(client, "layout_check", regrid_factor=2, **args)
            assert result["status"] == "ok"
            assert result["report"]["can_write"]
            assert result["report"]["regrid_factor"] == 2
            for invalid in ({"regrid_factor": 0}, {"to": "svg"}):
                rejected = await client.call_tool("layout_check", args | invalid)
                assert rejected.is_error

    asyncio.run(check())
    assert {p: p.read_bytes() for p in layouts.iterdir()} == before


def test_mcp_verify_separates_text_geometry_and_incomplete_checks(layouts):
    import klayout.db as kdb

    layout = kdb.Layout()
    layout.read(str(layouts / "unnamed chip.gds"))
    top = layout.cell("TOP")
    top.shapes(layout.find_layer(67, 21)).clear()
    layout.write(str(layouts / "no label.gds"))
    top.shapes(layout.find_layer(67, 20)).insert(kdb.Box(0, 0, 2, 2))
    layout.write(str(layouts / "extra.gds"))
    layout.dbu *= 2
    layout.write(str(layouts / "another grid.gds"))

    async def check():
        async with connect(layouts) as client:
            pair = {"left": "unnamed chip.gds", "right": "no label.gds"}
            text = await call(client, "layout_verify", **pair)
            assert text["status"] == "different"
            report = text["report"]
            assert report["geometry_equal"] and not report["stored_equal"]
            assert report["cell_differences"][0]["texts"]
            assert not report["layer_differences"]
            filtered = await call(
                client,
                "layout_verify",
                **pair,
                layers=[[67, 20]],
                left_top="TOP",
                right_top="TOP",
                tolerance_dbu=0.5,
            )
            assert filtered["status"] == "equal"
            assert filtered["report"]["tolerance_dbu"] == 0.5
            assert filtered["report"]["stored_equal"]
            different = await call(
                client, "layout_verify", left=pair["left"], right="extra.gds"
            )
            assert different["status"] == "different"
            assert not different["report"]["geometry_equal"]
            assert different["report"]["layer_differences"] == [
                {"layer": {"number": 67, "datatype": 20}, "differing_contours": 1}
            ]
            for invalid in (
                {"right": "another grid.gds"},
                {"right_top": "ABSENT"},
                {"layers": []},
                {"layers": [[67, -1]]},
                {"tolerance_dbu": 0},
            ):
                result = await client.call_tool("layout_verify", pair | invalid)
                assert result.is_error
                assert result.structured_content is None

        async with connect(layouts, "--placement-limit", "1") as client:
            result = await client.call_tool(
                "layout_verify", {"left": "unnamed chip.gds", "right": "extra.gds"}
            )
            assert result.is_error
            assert "limit 1" in result.content[0].text

    asyncio.run(check())


def test_mcp_rejects_large_contours_before_expanding_repetitions(layouts):
    import klayout.db as kdb

    layout = kdb.Layout()
    layout.read(str(layouts / "unnamed chip.gds"))
    child = layout.cell("DEVICE")
    layout.cell("TOP").insert(
        kdb.CellInstArray(
            child.cell_index(), kdb.Trans(), kdb.Vector(30, 0), kdb.Vector(0, 30), 501, 500
        )
    )
    layout.write(str(layouts / "dense.oas"))

    async def check():
        async with connect(layouts) as client:
            pair = {"left": "unnamed chip.gds", "right": "dense.oas"}
            refused = await client.call_tool("layout_verify", pair)
            assert refused.is_error
            assert "vertex limit 1000000" in refused.content[0].text
            # The same server can still compare just the small cell.
            result = await call(
                client, "layout_verify", **pair, left_top="DEVICE", right_top="DEVICE"
            )
            assert result["report"]["geometry_equal"]

    asyncio.run(check())
