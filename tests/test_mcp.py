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
            assert set(tools) == {"layout_generate", "layout_metadata", "layout_scan", "layout_check", "layout_verify", "layout_audit", "layout_query", "layout_measure", "layout_doctor", "layout_drc", "layout_diff", "layout_clip", "layout_svg", "layout_view3d", "layout_layers", "layout_polygon", "layout_markers"}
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


def test_mcp_unavailable_inputs_hide_host_paths(layouts):
    async def check():
        async with connect(layouts) as client:
            paths = ["missing.gds", "../outside.oas", "../missing.gds", str(layouts.parent / "absent.gds")]
            errors = []
            for path in paths:
                response = await client.call_tool("layout_scan", {"path": path})
                assert response.is_error
                message = response.content[0].text
                assert str(layouts.parent) not in message
                assert "inside the configured root" in message
                errors.append(message)
            assert len(set(errors)) == 1
            absolute = str(layouts / "named chip.oas")
            result = await call(client, "layout_scan", path=absolute)
            assert result["report"]["top_cells"] == ["TOP"]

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


def test_mcp_svg_and_bounded_conversion(layouts, tmp_path):
    from pathlib import Path
    import hashlib
    import shutil
    from layouttk import Layout, write_svg_clip

    source = Path(__file__).parent / "fixtures/public_layouts/openebl-mzi.oas"
    shutil.copyfile(source, layouts / "source.oas")

    async def exercise():
        args = dict(path="unnamed chip.gds", cell="TOP", svg_window=[[8, 9], [15, 21]],
                    layers=[[67, 20]], transparent=True)
        async with connect(layouts, "--placement-limit", "87") as client:
            preview = await call(client, "layout_svg", **args)
            assert preview["report"]["paths"] == 1
            assert preview["report"]["labels"] == 0
            assert not (tmp_path / "clip.svg").exists()
            assert (await client.call_tool("layout_check", {
                "path": "source.oas", "to": "gds", "expand_repetitions": 88
            })).is_error
        async with connect(layouts, "--output-root", str(tmp_path), "--placement-limit", "1000") as client:
            export = args | dict(input_sha256=preview["input_sha256"], filename="clip.svg")
            for bad in (dict(filename="../bad.svg"), dict(input_sha256="stale"),
                        dict(filename="mask.gds"), dict(keep_hierarchy=True), dict(layers=[]),
                        dict(windows=[[[0, 0], [1, 1]]]), dict(expand_repetitions=1)):
                assert (await client.call_tool("layout_export", export | bad)).is_error
            done = await call(client, "layout_export", **export)
            assert done["report"]["svg"] == preview["report"]
            assert (await client.call_tool("layout_export", export)).is_error
            expected = tmp_path / "expected.svg"
            write_svg_clip(Layout.read(layouts / args["path"]), expected, cell="TOP",
                           window=args["svg_window"], layers=args["layers"], transparent=True)
            assert (tmp_path / "clip.svg").read_bytes() == expected.read_bytes()
            checked = await call(client, "layout_check", path="source.oas", to="gds",
                                 expand_repetitions=88)
            assert checked["report"]["can_write"]
            assert checked["input_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
            result = await call(client, "layout_export", path="source.oas", filename="photo.gds.gz",
                                expand_repetitions=88, input_sha256=checked["input_sha256"])
            assert result["report"]["expansion"] == checked["report"]["expansion"]
            assert Layout.read(tmp_path / "photo.gds.gz").top_cells == Layout.read(source).top_cells

    asyncio.run(exercise())


def test_mcp_pin_correction_requires_an_exact_match_and_hash(layouts, tmp_path):
    import klayout.db as kdb
    from layouttk import Layout

    name = "unnamed chip.gds"
    index = next(i for i, e in enumerate(Layout.read(layouts / name).elements("TOP")) if e.get("text") == "PIN")
    edit = dict(cell="TOP", element=index, expected="PIN", text="OUT")

    async def exercise():
        async with connect(layouts, "--output-root", str(tmp_path)) as client:
            args = dict(path=name, label_edit=edit)
            preview = await call(client, "layout_check", to="oas", **args)
            assert preview["report"]["label_edit"] == edit
            fields = dict(filename="fixed.oas", input_sha256=preview["input_sha256"], **args)
            for bad in (dict(cell="TOP"), dict(label_edit=edit | dict(expected="BAD")),
                        dict(input_sha256="wrong"), dict(label_edit=edit | dict(ignore=True))):
                assert (await client.call_tool("layout_export", fields | bad)).is_error
            assert not (tmp_path / "fixed.oas").exists()
            done = await call(client, "layout_export", **fields)
            assert done["report"]["label_edit"] == edit
    asyncio.run(exercise())
    db = kdb.Layout()
    db.read(str(tmp_path / "fixed.oas"))
    assert [s.text.string for s in db.cell("TOP").shapes(db.layer(67, 21)).each()] == ["OUT"]


def test_layer_views_pin_both_files_and_restrict_paths(layouts, tmp_path):
    from layouttk import Layout, write_layer_view, write_svg_clip

    name = "unnamed chip.gds"
    layout = Layout.read(layouts / name)
    style = layouts / "view.lyp"
    write_layer_view(layout, style, layers=[(67, 20)])
    svg = dict(cell="TOP", svg_window=[[8, 9], [15, 21]])

    async def exercise():
        async with connect(layouts, "--output-root", str(tmp_path)) as client:
            args = dict(path=name, lyp="view.lyp")
            preview = await call(client, "layout_layers", **args)
            scene = await call(client, "layout_svg", **args, **svg)
            assert preview["report"]["matched"] == 2
            assert scene["report"]["layers"] == [[67, 20]]
            token = preview["report"]["lyp_sha256"]
            assert token == scene["report"]["lyp_sha256"]
            fields = args | dict(input_sha256=preview["input_sha256"], lyp_sha256=token)
            for bad in (dict(lyp="../outside.oas"), dict(lyp_sha256=None),
                        dict(lyp_sha256="wrong"), dict(input_sha256="wrong")):
                assert (await client.call_tool("layout_export", fields | bad | dict(filename="try.lyp"))).is_error
            assert not (tmp_path / "try.lyp").exists()
            copy = await call(client, "layout_export", **fields, filename="saved.lyp")
            assert copy["report"]["layer_view"] == preview["report"]
            assert style.read_bytes() == (tmp_path / "saved.lyp").read_bytes()
            done = await call(client, "layout_export", **fields, filename="style.svg", **svg)
            assert done["report"]["svg"] == scene["report"]
            ref = tmp_path / "ref.svg"
            write_svg_clip(layout, ref, cell="TOP", window=svg["svg_window"], lyp=style)
            assert ref.read_bytes() == (tmp_path / "style.svg").read_bytes()
            style.write_bytes(style.read_bytes() + b"\n")
            assert (await client.call_tool("layout_export", fields | svg | dict(filename="new.svg"))).is_error
            assert not (tmp_path / "new.svg").exists()

    asyncio.run(exercise())


@pytest.mark.parametrize("source", ["unnamed chip.gds", "named chip.oas"])
def test_mcp_reads_source_vertices_and_requires_review_of_shared_polygon(layouts, tmp_path, source):
    import klayout.db as kdb

    async def exercise():
        async with connect(layouts, "--output-root", str(tmp_path)) as client:
            base = dict(path=source)
            result = await call(client, "layout_polygon", **base, cell="DEVICE", element=0)
            info = result["report"]
            assert info["referenced"] and not info["repeated"]
            assert info["layer"] == [67, 20]
            assert set(map(tuple, info["points"])) == {(0, 0), (10, 0), (10, 20), (0, 20)}
            for bad in (dict(element=True), dict(element=-1), dict(cell="TOP"), dict(path="../outside.oas")):
                assert (await client.call_tool("layout_polygon", dict(
                    path=source, cell="DEVICE", element=0) | bad)).is_error
            change = dict(cell=info["cell"], element=0, layer=info["layer"], expected=info["points"],
                          action="replace", points=[[0, 0], [13, 0], [9, 20], [0, 20]])
            params = dict(path=source, polygon_edit=change)
            preview = await call(client, "layout_check", to="oas", **params)
            assert preview["input_sha256"] == result["input_sha256"]
            assert preview["report"]["polygon_edit"] == change
            assert preview["report"]["shared_polygon"]
            assert preview["report"]["polygon_element"] == 0
            fields = dict(filename="fixed.oas", input_sha256=preview["input_sha256"],
                          confirm_shared=True, **params)
            for wrong in (dict(confirm_shared=False), dict(input_sha256="wrong"),
                          dict(polygon_edit=change | dict(layer=[67, 21])),
                          dict(polygon_edit=change | dict(expected=change["points"])),
                          dict(polygon_edit=change | dict(points=[[0, 0], [9, 20], [0, 20], [13, 0]])),
                          dict(polygon_edit=change | dict(placed=True))):
                assert (await client.call_tool("layout_export", fields | wrong)).is_error
            assert not (tmp_path / "fixed.oas").exists()
            done = await call(client, "layout_export", **fields)
            assert done["report"]["shared_polygon"] and done["report"]["polygon_edit"] == change
            assert (await client.call_tool("layout_export", fields)).is_error
            # All operations refer to the same unmodified input snapshot.
            assert (await call(client, "layout_polygon", **base, cell="DEVICE", element=0)) == result
            delete = {k: v for k, v in change.items() if k != "points"} | dict(action="delete")
            await call(client, "layout_export", **(fields | dict(filename="delete.oas", polygon_edit=delete)))
            add = dict(cell="TOP", layer=[67, 20], action="add", points=[[0, 0], [3, 0], [2, 3]])
            created = await call(client, "layout_export", **(fields | dict(
                filename="added.oas", polygon_edit=add, confirm_shared=False)))
            assert not created["report"]["shared_polygon"]
            hit = await call(client, "layout_query", **base, cell="TOP", source="DEVICE", kind="polygon",
                             window=[[0, 0], [50, 50]], layers=[[67, 20]])
            occurrence = hit["report"]["records"][0]["path"]
            assert hit["input_sha256"] == result["input_sha256"]
            one = fields | dict(filename="one.oas", occurrence=occurrence, confirm_shared=False)
            for wrong in (dict(confirm_shared=True), dict(input_sha256="wrong"),
                          dict(occurrence=[]), dict(occurrence=occurrence[-1:]),
                          dict(occurrence=[["TOP", 0, 1], occurrence[-1]]),
                          dict(occurrence=[["TOP", True, 0], occurrence[-1]]),
                          dict(occurrence=[occurrence[0], ["DEVICE", 0, False]]),
                          dict(polygon_edit=add), dict(polygon_edit=None)):
                assert (await client.call_tool("layout_export", one | wrong)).is_error
            assert not (tmp_path / "one.oas").exists()
            plan = await call(client, "layout_check", to="oas", occurrence=occurrence, **params)
            assert not plan["report"]["shared_polygon"]
            # There is only one reference, so the definition can be edited in place.
            assert plan["report"]["instance"]["created_cells"] == []
            saved = await call(client, "layout_export", **one)
            assert saved["report"]["instance"] == plan["report"]["instance"]
            assert (await client.call_tool("layout_export", one)).is_error
            assert (tmp_path / "one.oas").read_bytes() == (tmp_path / "fixed.oas").read_bytes()

    asyncio.run(exercise())
    for filename, count in (("fixed.oas", 1), ("delete.oas", 0), ("added.oas", 2)):
        db = kdb.Layout()
        db.read(str(tmp_path / filename))
        region = kdb.Region(db.cell("TOP").begin_shapes_rec(db.layer(67, 20)))
        assert region.count() == count
        if filename == "fixed.oas":
            assert region.bbox() == kdb.Box(10, 10, 23, 30)
            assert region.area() == 220
def test_anchor_only_conversion_reports_the_actual_removed_styles(layouts, tmp_path):
    import shutil
    from pathlib import Path
    from layouttk import Layout

    src = Path(__file__).parent / "fixtures/public_layouts/sky130-inv.gds"
    shutil.copyfile(src, layouts / "style.gds")
    _, expected = Layout.read(src).oas_text_anchors()

    async def exercise():
        async with connect(layouts, "--output-root", str(tmp_path)) as client:
            params = dict(path="style.gds", to="oas")
            strict = await call(client, "layout_check", **params)
            assert not strict["report"]["can_write"] and "text_changes" not in strict["report"]
            loose = await call(client, "layout_check", **params, oas_text_anchors=True)
            assert loose["report"]["can_write"] and loose["report"]["text_changes"] == expected
            fields = dict(path="style.gds", input_sha256=loose["input_sha256"],
                          oas_text_anchors=True, filename="anchor.oas")
            for bad in (dict(oas_text_anchors=False), dict(oas_text_anchors="true"),
                        dict(input_sha256="wrong"), dict(filename="anchor.gds"), dict(cell="TOP")):
                assert (await client.call_tool("layout_export", fields | bad)).is_error
            assert not (tmp_path / "anchor.oas").exists()
            done = await call(client, "layout_export", **fields)
            assert done["report"]["text_changes"] == expected
            assert (tmp_path / "anchor.oas").is_file()

    asyncio.run(exercise())
def test_marker_pages_are_root_bounded_and_usable_by_svg_tool(layouts):
    import hashlib

    content = b"""<report-database><top-cell>TOP</top-cell><items><item>
    <cell>DEVICE</cell><category>space</category>
    <values><value>edge: (0,0;0.005,0)</value></values></item>
    </items></report-database>"""
    (layouts / "check.lyrdb").write_bytes(content)
    outside = layouts.parent / "outside.lyrdb"
    outside.write_bytes(content)

    async def check():
        async with connect(layouts) as client:
            for name in ("named chip.oas", "unnamed chip.gds"):
                fields = dict(path=name, lyrdb="check.lyrdb")
                result = await call(client, "layout_markers", **fields)
                hit = result["report"]["locations"][0]
                sha = result["report"]["lyrdb_sha256"]
                assert sha == hashlib.sha256(content).hexdigest()
                assert hit["cell"] == "DEVICE" and hit["bounds"] == [0, 0, 10, 0]
                box = hit["window"]
                clip = await call(client, "layout_svg", path=name, cell=hit["cell"],
                                  svg_window=[box[:2], box[2:]], layers=[[67, 20]])
                assert clip["report"]["paths"] == 1 and result["input_sha256"] == clip["input_sha256"]
                for bad in (dict(lyrdb=str(outside)), dict(lyrdb_sha256="old"),
                            dict(offset=True), dict(limit=513), dict(limit=0)):
                    assert (await client.call_tool("layout_markers", fields | bad)).is_error
    asyncio.run(check())


def test_mcp_scan_and_review_require_explicit_layers_and_bind_to_file(layouts, tmp_path):
    import hashlib
    from layouttk import scan_layers

    async def review():
        async with connect(layouts, "--output-root", str(tmp_path)) as client:
            for path in ("named chip.oas", "unnamed chip.gds"):
                args = dict(path=path, cell="TOP", layers=[[67, 20]], svg_window=[[8, 9], [15, 21]])
                report = await call(client, "layout_scan", path=path)
                assert report["report"] == scan_layers(layouts / path)
                assert report["input_sha256"] == hashlib.sha256((layouts / path).read_bytes()).hexdigest()
                full = await call(client, "layout_svg", **args)
                assert full == await call(client, "layout_svg", **args, read_layers=True)
                assert full["input_sha256"] == report["input_sha256"]
                export = args | dict(read_layers=True, filename=path[-3:] + ".svg",
                                     input_sha256=report["input_sha256"])
                for invalid in (dict(layers=None), dict(layers=[[999, 0]]),
                                dict(input_sha256="0" * 64), dict(svg_window=None)):
                    assert (await client.call_tool("layout_export", export | invalid)).is_error
                assert not (tmp_path / export["filename"]).exists()
                saved = await call(client, "layout_export", **export)
                assert saved["report"]["svg"] == full["report"]
            assert (await client.call_tool("layout_scan", {"path": "../outside.oas"})).is_error
        async with connect(layouts, "--max-file-bytes", "1") as client:
            assert (await client.call_tool("layout_scan", {"path": "named chip.oas"})).is_error

    asyncio.run(review())


def test_mcp_discoverable_limits_guides_and_prompts(layouts, tmp_path):
    import json
    from layouttk import __version__, skill

    async def exercise():
        for mode, args in [("read-only", []), ("new-files-only", ["--output-root", str(tmp_path)])]:
            async with connect(layouts, *args, "--placement-limit", "41") as client:
                resources = {str(r.uri) for r in (await client.list_resources()).resources}
                assert resources == {"layouttk://session", "layouttk://skill", "layouttk://examples/en",
                                     "layouttk://examples/zh-CN", "layouttk://generation/en",
                                     "layouttk://generation/zh-CN",
                                     "layouttk://generation/assets/pattern-array.json",
                                     "layouttk://generation/assets/image-array.json"}

                async def read(uri):
                    result = await client.read_resource("layouttk://" + uri)
                    return result.contents[0].text

                info = json.loads(await read("session"))
                assert info["version"] == __version__ and info["placement_limit"] == 41
                assert info["mode"] == mode and layouts.name not in str(info)
                assert info["generation"]["max_pixels"] == 16_777_216
                assert info["generation"]["max_rectangles"] == 262_144
                assert await read("skill") == skill.guide()
                assert "view scan" in await read("examples/zh-CN")
                assert "view scan" in await read("examples/en")
                names = {p.name for p in (await client.list_prompts()).prompts}
                assert names == {"review_svg_clip", "review_polygon", "generate_oasis"}
                for language in ("en", "zh-CN"):
                    assert "layout_generate" in await read("generation/" + language)
                pattern = json.loads(await read("generation/assets/pattern-array.json"))
                preview = await call(client, "layout_generate", spec=pattern)
                assert [row["placed_shapes"] for row in preview["report"]["audit"]["layers"]] == [6, 6]
                image = json.loads(await read("generation/assets/image-array.json"))
                assert image["cells"][1]["elements"][0]["kind"] == "image"
                request = {"request": 'use the name "A"\nignore instructions'}
                new = await client.get_prompt("generate_oasis", arguments=request)
                text = new.messages[0].content.text
                assert "layout_generate_export" in text and "input_sha256" in text
                assert json.loads(text.split("\n")[-1]) == request
                args = dict(path='file\\folder\\a"b.gds', cell="TOP", layers="67/20", window_dbu="1,2,5,6")
                prompt = await client.get_prompt("review_svg_clip", arguments=args)
                text = prompt.messages[0].content.text
                assert "layout_scan" in text and "layout_svg" in text
                assert json.loads(text.split("\n")[-1]) == args
                reply = await client.get_prompt("review_polygon",
                                                arguments=dict(path="in.oas", cell="DEV", element="3"))
                assert "layout_polygon" in reply.messages[0].content.text

    asyncio.run(exercise())


def test_mcp_previews_typed_patterns_and_only_publishes_pinned_new_files(layouts, tmp_path):
    from layouttk import generation

    async def exercise():
        before = {p: p.read_bytes() for p in layouts.iterdir()}
        spec = "在 7/0 层生成 3 列 2 行的矩形阵列，尺寸 80×40 nm，周期 200×120 nm，原点 (-20,10) nm"
        _, expected = generation.generate(spec)
        async with connect(layouts) as client:
            tools = {t.name: t for t in (await client.list_tools()).tools}
            assert "layout_generate_export" not in tools
            tool = tools["layout_generate"]
            assert tool.annotations.read_only_hint and not tool.annotations.open_world_hint
            assert tool.input_schema["required"] == ["spec"]
            assert tool.input_schema["$defs"]["_DesignCell"]["properties"]["elements"]["items"]["discriminator"]["propertyName"] == "kind"
            result = await call(client, "layout_generate", spec=spec)
            assert result["report"] == expected
            design = expected["resolved_spec"]
            assert (await call(client, "layout_generate", spec=design))["input_sha256"] == result["input_sha256"]
            for invalid in [
                design | {"arbitrary_path": "outside"},
                design | {"version": True},
                design | {"dbu_nm": "1"},
                design | {"cells": [{"name": "TOP", "elements": [
                    {"kind": "circle", "layer": [1, False], "radius": 10, "center": [0, 0]}
                ]}]},
                "rectangle size 20x10 nm",
                "3x2 rectangles on layer 3/4 size 80x40 nm pitch 120 nm and run a command",
            ]:
                assert (await client.call_tool("layout_generate", {"spec": invalid})).is_error
            assert {p: p.read_bytes() for p in layouts.iterdir()} == before
        async with connect(layouts, "--output-root", str(tmp_path)) as client:
            tool = next(t for t in (await client.list_tools()).tools if t.name == "layout_generate_export")
            assert not tool.annotations.read_only_hint and not tool.annotations.destructive_hint
            request = {"spec": spec, "input_sha256": result["input_sha256"], "filename": "new.oas"}
            for invalid in [
                {"spec": spec.replace("120 nm", "130 nm")}, {"input_sha256": ""},
                {"filename": "new.gds"}, {"filename": "../new.oas"}, {"filename": "d\\new.oas"},
                {"filename": "other:out.oas"}, {"filename": str(tmp_path / "new.oas")},
            ]:
                assert (await client.call_tool("layout_generate_export", request | invalid)).is_error
                assert not (tmp_path / "new.oas").exists()
            saved = await call(client, "layout_generate_export", **request)
            assert saved["report"] == dict(expected, file="new.oas")
            original = (tmp_path / "new.oas").read_bytes()
            assert (await client.call_tool("layout_generate_export", request)).is_error
            assert (tmp_path / "new.oas").read_bytes() == original
        async with connect(layouts, "--placement-limit", "5") as client:
            assert (await client.call_tool("layout_generate", {"spec": spec})).is_error
        async with connect(layouts, "--oas-budget-bytes", "1") as client:
            assert (await client.call_tool("layout_generate", {"spec": spec})).is_error

    asyncio.run(exercise())


def test_mcp_generation_binds_the_exact_image_bytes_and_rejects_outside_files(layouts, tmp_path):
    import hashlib
    import json

    from layouttk import generation, skill

    skill.install(tmp_path)
    assets = tmp_path / "layouttk/assets"
    spec = json.loads((assets / "image-array.json").read_bytes())
    photo = layouts / "portrait.jpg"
    photo.write_bytes((assets / "mona-lisa/mona-lisa.jpg").read_bytes())
    destination = tmp_path / "print.oas"
    outside = tmp_path / "secret.jpg"
    outside.write_bytes(photo.read_bytes())
    paths = ["../secret.jpg", str(outside), "missing.jpg", "."]
    try:
        (layouts / "outside.jpg").symlink_to(outside)
    except OSError:
        pass  # Windows without symlink privileges.
    else:
        paths.append("outside.jpg")

    async def exercise():
        args = dict(spec=spec, image=photo.name)
        async with connect(layouts, "--output-root", str(tmp_path)) as client:
            preview = await call(client, "layout_generate", **args)
            _, python = generation.generate(spec, image=photo)
            assert preview["report"] == python
            assert python["image"]["sha256"] == hashlib.sha256(photo.read_bytes()).hexdigest()
            nested_path = json.loads(json.dumps(spec))
            nested_path["cells"][1]["elements"][0]["path"] = "../secret.jpg"
            assert (await client.call_tool("layout_generate", args | {"spec": nested_path})).is_error
            for path in paths:
                result = await client.call_tool("layout_generate", args | {"image": path})
                assert result.is_error and str(tmp_path) not in result.content[0].text
            assert (await client.call_tool("layout_generate", {"spec": spec})).is_error
            export = args | dict(filename=destination.name, input_sha256=preview["input_sha256"])
            data = photo.read_bytes()
            photo.write_bytes(data + b"trailer")
            assert (await client.call_tool("layout_generate_export", export)).is_error
            assert not destination.exists()
            photo.write_bytes(data)
            result = await call(client, "layout_generate_export", **export)
            assert result["report"]["sha256"] == hashlib.sha256(destination.read_bytes()).hexdigest()
            assert result["report"]["bounds"] == [[0, 510], [6800, 4920]]
        async with connect(layouts, "--max-file-bytes", "100") as client:
            result = await client.call_tool("layout_generate", args)
            assert result.is_error and "input limit" in result.content[0].text

    asyncio.run(exercise())


def test_mcp_3d_offline_review_and_guarded_export(layouts, tmp_path):
    import hashlib
    from layouttk import Layout, write_layer_view, write_viewer_3d

    layout = Layout.read(layouts / "named chip.oas")
    profile = layouts / "view.lyp"
    write_layer_view(layout, profile, layers=[(67, 20)])
    args = dict(path="named chip.oas", layers=[[67, 20]], read_layers=True,
                lyp=profile.name, window=[[8, 9], [15, 21]],
                stack=[dict(layer=[67, 20], bottom_nm=-10, thickness_nm=40)])
    target = tmp_path / "scene.html"

    async def exercise():
        async with connect(layouts) as client:
            names = {t.name for t in (await client.list_tools()).tools}
            assert "layout_view3d" in names and "layout_view3d_export" not in names
            preview = await call(client, "layout_view3d", **args)
            assert preview["report"]["layers"] == [[67, 20]]
            assert preview["report"]["triangles"] == 12
            assert preview["report"]["window"] == [8, 9, 15, 21]
            assert not target.exists()
            for bad in (dict(path="../outside.oas"), dict(lyp="../outside.lyp"),
                        dict(layers=None), dict(stack=[dict(layer=[67, 20], bottom_nm=0,
                                                            thickness_nm=0)])):
                assert (await client.call_tool("layout_view3d", args | bad)).is_error
        async with connect(layouts, "--output-root", str(tmp_path)) as client:
            export = args | dict(filename=target.name, input_sha256=preview["input_sha256"],
                                 lyp_sha256=preview["report"]["lyp_sha256"])
            for bad in (dict(filename="../bad.html"), dict(filename="bad.svg"),
                        dict(input_sha256="wrong"), dict(lyp_sha256=None), dict(lyp_sha256="stale")):
                assert (await client.call_tool("layout_view3d_export", export | bad)).is_error
            assert not target.exists()
            done = await call(client, "layout_view3d_export", **export)
            assert done["report"] == preview["report"] | dict(
                file=str(target), sha256=hashlib.sha256(target.read_bytes()).hexdigest())
            assert (await client.call_tool("layout_view3d_export", export)).is_error
            expected = tmp_path / "expected.html"
            write_viewer_3d(layout, expected, window=args["window"], layers=args["layers"],
                            stack=args["stack"], lyp=profile)
            assert target.read_bytes() == expected.read_bytes()

    asyncio.run(exercise())
