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
            assert set(tools) == {"layout_metadata", "layout_check", "layout_verify", "layout_audit", "layout_query", "layout_measure", "layout_doctor", "layout_drc", "layout_diff", "layout_clip"}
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


def test_mcp_audit_matches_python_and_rejects_invalid_requests(layouts):
    from layouttk import Layout, hierarchy

    async def check():
        args = dict(path="named chip.oas", cell="TOP", grid_dbu=3,
                    required_layers=[[67, 21]], max_examples=1)
        async with connect(layouts) as client:
            result = await call(client, "layout_audit", **args)
            assert result["status"] == "ok" and not result["report"]["passes"]
            assert result["report"] == hierarchy.audit(
                Layout.read(layouts / args["path"]), "TOP", grid_dbu=3,
                required_layers=[(67, 21)], max_examples=1,
            )
            for invalid in ({"path": "../outside.oas"}, {"grid_dbu": 0},
                            {"cell": "MISSING"}, {"max_examples": 1001},
                            {"required_layers": [[1, -1]]}):
                assert (await client.call_tool("layout_audit", args | invalid)).is_error
        async with connect(layouts, "--placement-limit", "1") as client:
            assert (await client.call_tool("layout_audit", args)).is_error
            await call(client, "layout_audit", path=args["path"], cell="TOP")

    asyncio.run(check())


def test_agent_queries_and_exclusive_export(layouts, tmp_path):
    async def check():
        base = {"path": "named chip.oas", "cell": "TOP"}
        async with connect(layouts) as client:
            data = await call(client,"layout_query",**base,kind="polygon")
            assert data["report"]["records"][0]["path"][-1][0]=="DEVICE"
            measured=await call(client,"layout_measure",**base,layer=[67,20])
            assert measured["report"]["area_dbu2"]==200
            checked=await call(client,"layout_drc",**base,rules=[
                {"op":"width","layer":[67,20],"minimum":11}])
            assert not checked["report"]["passes"]
            diff=await call(client,"layout_diff",**base,right="unnamed chip.gds")
            assert diff["report"]["geometry_equal"]
            assert (await call(client,"layout_doctor",path=base["path"]))["report"]["records_before"]==3
        async with connect(layouts,"--output-root",str(tmp_path)) as client:
            args=dict(**base,input_sha256=data["input_sha256"],filename="clean.oas",optimize=True)
            for bad in ({"filename":"../bad.oas"},{"input_sha256":"stale"},{"filename":"outside.oas"}):
                assert (await client.call_tool("layout_export",args|bad)).is_error
            done=await call(client,"layout_export",**args)
            assert (tmp_path/"clean.oas").stat().st_size==done["report"]["size_bytes"]
            assert (await client.call_tool("layout_export",args)).is_error

    asyncio.run(check())


def test_maintenance_preview_matches_exclusive_export(layouts, tmp_path):
    import klayout.db as db

    source = layouts / "duplicates.gds"
    layout = db.Layout()
    top = layout.create_cell("TOP")
    layer = layout.layer(1, 0)
    for _ in range(2):
        top.shapes(layer).insert(db.Box(0, 0, 10, 10))
    layout.write(str(source))
    original = source.read_bytes()

    async def check():
        args = dict(path=source.name, cell="TOP", simplify=True, deduplicate=True)
        async with connect(layouts) as client:
            preview = await call(client, "layout_doctor", **args)
            assert preview["report"]["removed_duplicates"] == 1
            assert preview["report"]["records_after"] == 1
            assert (await client.call_tool("layout_doctor", args | {"fold_cells": True})).is_error
            assert (await client.call_tool("layout_query", {"path": source.name, "cell": "TOP", "limit": 1})).is_error
        async with connect(layouts, "--output-root", str(tmp_path)) as client:
            export = args | dict(filename="fixed.gds", input_sha256=preview["input_sha256"])
            assert (await client.call_tool("layout_export", export | {"fold_cells": True})).is_error
            assert not (tmp_path / "fixed.gds").exists()
            result = await call(client, "layout_export", **export)
            assert result["report"]["maintenance"] == preview["report"]
            assert (await client.call_tool("layout_export", export)).is_error

    asyncio.run(check())
    assert source.read_bytes() == original
    fixed = db.Layout()
    fixed.read(str(tmp_path / "fixed.gds"))
    assert fixed.top_cell().shapes(fixed.layer(1, 0)).size() == 1


@pytest.mark.parametrize("name", ["named chip.oas", "unnamed chip.gds"])
def test_clip_preview_matches_restricted_export(layouts, tmp_path, name):
    import klayout.db as db
    from layouttk import flow

    async def check():
        params = dict(
            cell="TOP",
            windows=[[[8, 8], [16, 17]], [[-5, -5], [0, 0]]],
            layers=[[67, 20]],
        )
        args = dict(path=name, **params)
        async with connect(layouts) as client:
            preview = await call(client, "layout_clip", **args)
            assert preview["report"]["windows"][0]["polygons"] == 1
            assert preview["report"]["windows"][1]["polygons"] == 0
            assert (
                preview["report"]
                == flow.execute(
                    dict(
                        version=1,
                        input=str(layouts / name),
                        cell="TOP",
                        operations=[
                            dict(
                                op="clip",
                                windows=params["windows"],
                                layers=params["layers"],
                            )
                        ],
                    )
                )["results"][0]
            )
            for invalid in (
                {"windows": []},
                {"windows": [[[0, 0], [1, 0]]]},
                {"output_vertex_limit": 3},
                {"path": "../outside.oas"},
                {"windows": [[[False, 0], [5, 6]]]},
            ):
                assert (await client.call_tool("layout_clip", args | invalid)).is_error
        async with connect(layouts, "--placement-limit", "1") as client:
            assert (
                await client.call_tool("layout_clip", args | {"limit": 100})
            ).is_error
        target = tmp_path / "clip.oas"
        async with connect(layouts, "--output-root", str(tmp_path)) as client:
            export = dict(
                **args, input_sha256=preview["input_sha256"], filename=target.name
            )
            for bad in (
                dict(input_sha256="stale"),
                dict(cell=None),
                dict(optimize=True),
                dict(windows=None),
                dict(filename="../clip.oas"),
            ):
                assert (await client.call_tool("layout_export", export | bad)).is_error
                assert not target.exists()
            done = await call(client, "layout_export", **export)
            assert done["report"]["clip"] == preview["report"]
            assert (await client.call_tool("layout_export", export)).is_error
        result = db.Layout()
        result.read(str(target))
        assert result.dbu == pytest.approx(0.0005)
        assert result.cell("WIN_1").bbox() == db.Box(10, 10, 16, 17)
        assert result.cell("WIN_2").is_empty()

    asyncio.run(check())
