"""Separate one SiEPIC splitter from its other placement and verify with KLayout.

This is a review example using openEBL 2024-10, Lukas Chrostowski (MIT).
Keep the supplied SiEPIC license with any distributed results.
"""
import argparse
import asyncio
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

import klayout.db as kdb
from layouttk import Layout, spatial, write_svg_clip

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "public_layouts"
SOURCE = FIXTURES / "openebl-mzi.oas"
ROOT = "EBeam_LukasChrostowski_MZI"
CELL = "ebeam_y_1550"
LAYER = [68, 0]
BOX = [[80000, 128500], [94800, 135500]]
QUERY = dict(cell=ROOT, source=CELL, window=BOX, kind="polygon", layers=[LAYER])


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(file):
    """Check the entire placed design. Include text anchors on every layer."""
    before, after = kdb.Layout(), kdb.Layout()
    before.read(str(SOURCE))
    after.read(str(file))
    assert before.dbu == after.dbu == 0.001
    assert before.cells() == 20 and after.cells() == 21
    assert before.top_cell().name == after.top_cell().name == ROOT
    assert after.cell(CELL) is not None and after.cell(CELL + "_U1") is not None
    tags = lambda db: {(li.layer, li.datatype) for li in db.layer_infos()}
    assert tags(after) == tags(before)
    triangle = kdb.Region(kdb.Polygon([kdb.Point(x, y) for x, y in [
        (80000, 135500), (94800, 135500), (94800, 135600)]]))

    def shapes(db, pair):
        top, layer = db.top_cell(), db.layer(*pair)
        cursor = top.begin_shapes_rec(layer)
        labels = Counter()
        while not cursor.at_end():
            shape = cursor.shape()
            if shape.is_text():
                point = cursor.trans() * kdb.Point(shape.text.x, shape.text.y)
                labels[shape.text.string, point.x, point.y] += 1
            cursor.next()
        return kdb.Region(top.begin_shapes_rec(layer)), labels

    count = 0
    for pair in sorted(tags(before)):
        a, left = shapes(before, pair)
        b, right = shapes(after, pair)
        assert left == right, pair
        count += sum(left.values())
        delta = a ^ b
        if list(pair) == LAYER:
            assert (delta ^ triangle).is_empty() and delta.area() == 740000
        else:
            assert delta.is_empty(), pair
    assert count > 0
    return dict(sha256=sha(file), layers=len(tags(after)), labels=count, xor_dbu2=triangle.area(),
                cells_before=before.cells(), cells_after=after.cells())


def run(args, request=None, *, engine=False):
    data = None if request is None else json.dumps(request)
    if engine:
        data = "".join(json.dumps(r) + "\n" for r in request)
    out = subprocess.run(args, input=data, text=True, encoding="utf-8", check=True, stdout=subprocess.PIPE)
    if not engine:
        return json.loads(out.stdout)["report"]
    rows = [json.loads(line) for line in out.stdout.splitlines()]
    assert len(rows) == len(request) and all(row["ok"] for row in rows), rows
    return [row["report"] for row in rows]


async def via_mcp(directory, edit, instance):
    from mcp import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client

    root = directory / "input"
    root.mkdir()
    shutil.copyfile(SOURCE, root / SOURCE.name)
    output = directory / "mcp"
    output.mkdir()
    params = StdioServerParameters(command=sys.executable, args=[
        "-I", "-m", "layouttk.mcp", "--root", str(root), "--output-root", str(output)])
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        await session.initialize()

        async def call(name, **args):
            response = await session.call_tool(name, dict(path=SOURCE.name, **args))
            assert not response.is_error, response.content
            data = response.structured_content
            assert data["input_sha256"] == sha(SOURCE)
            return data["report"]

        result = await call("layout_query", **QUERY)
        assert result["records"][0]["path"] == edit["occurrence"]
        params = dict(polygon_edit=edit["change"], occurrence=edit["occurrence"])
        plan = await call("layout_check", to="oas", **params)
        assert plan["can_write"] and plan["instance"] == instance and not plan["shared_polygon"]
        saved = await call("layout_export", filename="instance.oas", input_sha256=sha(SOURCE), **params)
        assert saved["instance"] == instance
    return output / "instance.oas"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="A new output directory")
    parser.add_argument("--cli")
    parser.add_argument("--flow")
    parser.add_argument("--engine")
    parser.add_argument("--mcp", action="store_true")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True)
    shutil.copyfile(FIXTURES / "licenses/SiEPIC-MIT.txt", out / "SiEPIC-MIT.txt")
    db = Layout.read(SOURCE)
    result = spatial.select(db, **QUERY)
    assert not result["truncated"] and result["count"] == 1
    path = result["records"][0]["path"]
    assert path == [[ROOT, 4, 1], [CELL, 5, 0]]
    info = db.polygon_info(CELL, 5)
    points = [row[:] for row in info["points"]]
    assert points[2] == [7400, 3500]
    points[2][1] += 100
    change = dict(action="replace", cell=CELL, element=5, layer=LAYER, expected=info["points"], points=points)
    edit = dict(op="edit_polygon_at", change=change, occurrence=path)
    request = dict(version=1, operations=[edit])
    (out / "edit.json").write_text(json.dumps(request, indent=2) + "\n", encoding="utf-8")
    instance = db.edit_polygon_at(change, path)
    assert db.polygon_info(CELL, 5) == info
    assert instance["created_cells"] == [CELL + "_U1"] and instance["split_groups"] == 1
    db.write(out / "python.oas")
    report = dict(input_sha256=sha(SOURCE), occurrence=path, instance=instance, python=verify(out / "python.oas"))
    window = [[78400, 127300], [96200, 136800]]
    write_svg_clip(db, out / "placement.svg", cell=ROOT, window=window,
                   layers=[(68, 0), (1, 0), (1, 10)], labels=False)
    if args.cli:
        hit = run([args.cli, "query", "select", SOURCE, "--cell", ROOT, "--kind", "polygon",
                   "--source", CELL, "--window=80000,128500,94800,135500", "--layer", "68/0"])
        assert hit["result"]["records"][0]["path"] == path
        result_path = out / "cli.oas"
        subprocess.run([args.cli, "edit", SOURCE, out / "edit.json", result_path],
                       check=True, stdout=subprocess.PIPE)
        report["cli"] = verify(result_path)
    if args.flow:
        result_path = out / "flow.oas"
        op = dict(op="convert", to="oas", polygon_edit=change, occurrence=path)
        job = dict(version=1, input=str(SOURCE), cell=ROOT, output=str(result_path),
                   sha256=sha(SOURCE), operations=[op])
        for action in ("plan", "run"):
            response = run([args.flow, action, "-"], job)
            assert response["results"][0]["instance"] == instance
            assert result_path.exists() == (action == "run")
        report["flow"] = verify(result_path)
    if args.engine:
        result_path = out / "desktop.oas"
        rows = run([args.engine], [
            dict(id=1, op="open", path=str(SOURCE)),
            dict(id=2, op="frame", cell=ROOT, window=BOX[0] + BOX[1], layers=[LAYER], dbu_per_pixel=5),
            dict(id=3, op="edit_polygon", revision=0, occurrence=path, change=change),
            dict(id=4, op="export_copy", path=str(result_path)),
            dict(id=5, op="undo", revision=1),
            dict(id=6, op="compare", path=str(SOURCE), cell=ROOT),
            dict(id=7, op="redo", revision=2),
        ], engine=True)
        assert any(r.get("occurrence") == path for r in rows[1]["items"])
        assert rows[2]["instance"] == rows[6]["instance"] == instance
        assert rows[4]["focus_occurrence"] == path and rows[5]["stored_equal"] and rows[5]["geometry_equal"]
        report["desktop"] = verify(result_path)
    if args.mcp:
        report["mcp"] = verify(asyncio.run(via_mcp(out, edit, instance)))
    for key in ("cli", "flow", "desktop", "mcp"):
        if key in report:
            assert report[key] == report["python"], key
    assert report["input_sha256"] == sha(SOURCE)
    data = json.dumps(report, indent=2) + "\n"
    (out / "review.json").write_text(data, encoding="utf-8")
    print(data, end="")


if __name__ == "__main__":
    main()
