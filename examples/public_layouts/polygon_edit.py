"""Move a single vertex of the public SKY130 inverter, for review only.

The modified example is not a characterized or rule-checked standard cell.
Keep the supplied Apache 2.0 license and change note with any derived file.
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
import klayout.rdb as rdb
from layouttk import Layout, review_markers, write_svg_clip

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "public_layouts"
SOURCE = FIXTURES / "sky130-inv.gds"
CELL = "sky130_fd_sc_hd__inv_1"
LAYER = [65, 20]
ELEMENT = 13
WINDOW = [[930, 2390], [1110, 2570]]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compare(file, marker=None):
    """Ask an independent reader about every layer, every label and the precise delta."""
    before, after = kdb.Layout(), kdb.Layout()
    before.read(str(SOURCE))
    after.read(str(file))
    assert before.dbu == after.dbu == 0.001
    for db in (before, after):
        assert [cell.name for cell in db.each_cell()] == [CELL]
        assert not list(db.top_cell().each_inst())
    pairs = lambda db: {(li.layer, li.datatype) for li in db.layer_infos()}
    assert pairs(before) == pairs(after)
    moved = kdb.Region(kdb.Polygon([kdb.Point(*xy) for xy in
                                    [(1010, 1485), (1010, 2485), (1020, 2485)]]))
    labels = 0
    for pair in sorted(pairs(before)):
        def shapes(db):
            cell = db.top_cell()
            layer = db.layer(*pair)
            texts = Counter(str(s.text) for s in cell.shapes(layer).each() if s.is_text())
            return kdb.Region(cell.begin_shapes_rec(layer)), texts

        a, names = shapes(before)
        b, check = shapes(after)
        assert names == check
        labels += sum(names.values())
        delta = a ^ b
        if list(pair) == LAYER:
            assert delta.area() == 5000 and (delta ^ moved).is_empty()
        else:
            assert delta.is_empty(), pair
    assert labels == 8
    if marker:
        report = rdb.ReportDatabase("layouttk vertex review")
        report.top_cell_name = CELL
        report.description = "Modified example only. Layer 65/20, vertex 3 moved +10 nm in X."
        category = report.create_category("65/20 XOR")
        cell = report.create_cell(CELL)
        item = report.create_item(cell.rdb_id(), category.rdb_id())
        item.add_value(next(moved.each()).to_dtype(after.dbu))
        item.add_value("X = 1.010 to 1.020 µm. Area changed by 0.005 µm².")
        report.save(str(marker))
        check = rdb.ReportDatabase("")
        check.load(str(marker))
        assert check.num_items() == 1 and check.top_cell_name == CELL
    return dict(layers=len(pairs(before)), labels=labels, xor_dbu2=5000, sha256=digest(file))


def launch(args, jobs=None, lines=False):
    text = None if jobs is None else (
        "".join(json.dumps(j) + "\n" for j in jobs) if lines else json.dumps(jobs))
    result = subprocess.run(args, input=text, text=True, encoding="utf-8",
                            check=True, stdout=subprocess.PIPE)
    if lines:
        output = [json.loads(line) for line in result.stdout.splitlines()]
        assert len(output) == len(jobs) and all(row["ok"] for row in output)
        return [row["report"] for row in output]
    return json.loads(result.stdout)["report"]


async def mcp_change(output, change, original, sha, markers):
    """Use an ephemeral stdio server restricted to this one sample and a new directory."""
    from mcp import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client

    root = output / "input"
    root.mkdir()
    shutil.copyfile(SOURCE, root / SOURCE.name)
    shutil.copyfile(output / "change.lyrdb", root / "change.lyrdb")
    out = output / "mcp"
    out.mkdir()
    params = StdioServerParameters(command=sys.executable, args=[
        "-I", "-m", "layouttk.mcp", "--root", str(root), "--output-root", str(out)])
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        await session.initialize()

        async def call(name, **fields):
            reply = await session.call_tool(name, {"path": SOURCE.name, **fields})
            assert not reply.is_error, reply.content
            return reply.structured_content

        query = await call("layout_polygon", cell=CELL, element=ELEMENT)
        assert query["report"] == original and query["input_sha256"] == sha
        page = await call("layout_markers", lyrdb="change.lyrdb", lyrdb_sha256=markers["lyrdb_sha256"])
        assert page["report"] == markers and page["input_sha256"] == sha
        loc = markers["locations"][0]
        box = loc["window"]
        options = dict(cell=loc["cell"], svg_window=[box[:2], box[2:]], layers=[LAYER])
        view = await call("layout_svg", **options)
        assert view["input_sha256"] == sha and view["report"]["paths"] == 1
        await call("layout_export", filename="marker.svg", input_sha256=sha, **options)
        assert digest(out / "marker.svg") == digest(output / "marker.svg")
        preview = await call("layout_check", to="gds", polygon_edit=change)
        assert preview["input_sha256"] == sha and preview["report"]["can_write"]
        assert not preview["report"]["shared_polygon"]
        await call("layout_export", filename="edited.gds", polygon_edit=change, input_sha256=sha)
    return out / "edited.gds"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="A new output directory")
    parser.add_argument("--cli")
    parser.add_argument("--flow")
    parser.add_argument("--engine")
    parser.add_argument("--mcp", action="store_true")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True)
    shutil.copyfile(FIXTURES / "licenses/SKY130-Apache-2.0.txt", output / "SKY130-Apache-2.0.txt")
    (output / "CHANGES.txt").write_text(
        "Derived from the public SKY130 inverter. Review example only.\n"
        "Moved vertex 3 of stored element 13 on 65/20 by +10 nm in X.\n"
        "Do not substitute for a characterized cell or send for fabrication.\n", encoding="utf-8")
    sha = digest(SOURCE)
    db = Layout.read(SOURCE)
    original = db.polygon_info(CELL, ELEMENT)
    assert original["layer"] == LAYER and original["points"][2] == [1010, 2485]
    assert not original["referenced"] and not original["repeated"]
    moved = [p[:] for p in original["points"]]
    moved[2][0] += 10
    change = dict(action="replace", cell=CELL, element=ELEMENT, layer=LAYER,
                  expected=original["points"], points=moved)
    edit = output / "edit.json"
    edit.write_text(json.dumps(dict(version=1, operations=[dict(op="edit_polygon", change=change)]),
                               indent=2) + "\n", encoding="utf-8")
    clip = dict(cell=CELL, layers=[LAYER], window=WINDOW)
    write_svg_clip(db, output / "before.svg", **clip)
    assert db.edit_polygon(change) == ELEMENT
    write_svg_clip(db, output / "after.svg", **clip)
    revised = output / "edited.gds"
    db.write(revised)
    lyrdb = output / "change.lyrdb"
    result = dict(input_sha256=sha, change=change, python=compare(revised, lyrdb))
    # Navigate the KLayout difference report on the unmodified file, like the desktop viewer.
    source = Layout.read(SOURCE)
    markers = review_markers(source, lyrdb)
    assert markers["located"] == 1 and markers["unlocated"] == 0
    loc = markers["locations"][0]
    assert loc["cell"] == CELL and loc["bounds"] == [1010, 1485, 1020, 2485]
    box = loc["window"]
    write_svg_clip(source, output / "marker.svg", cell=loc["cell"], layers=[LAYER],
                   window=[box[:2], box[2:]])
    result["markers"] = markers
    native = {key: val for key, val in markers.items() if key != "lyrdb_sha256"}
    if args.cli:
        info = launch([args.cli, "query", "polygon", SOURCE, "--cell", CELL, "--element", str(ELEMENT)])
        assert info["result"] == original
        assert launch([args.cli, "query", "markers", SOURCE, "--lyrdb", lyrdb])["result"] == native
        path = output / "cli.gds"
        subprocess.run([args.cli, "edit", SOURCE, edit, path], check=True, stdout=subprocess.PIPE)
        result["cli"] = compare(path)
    if args.flow:
        path = output / "flow.gds"
        job = dict(version=1, cell=CELL, input=str(SOURCE), output=str(path), sha256=sha,
                   operations=[dict(op="convert", to="gds", polygon_edit=change)])
        planned = launch([args.flow, "plan", "-"], job)
        assert not path.exists() and not planned["results"][0]["shared_polygon"]
        assert launch([args.flow, "run", "-"], job)["results"] == planned["results"]
        read = dict(version=1, cell=CELL, input=str(SOURCE), sha256=sha,
                    operations=[dict(op="markers", lyrdb=str(lyrdb), lyrdb_sha256=digest(lyrdb))])
        assert launch([args.flow, "run", "-"], read)["results"] == [markers]
        result["flow"] = compare(path)
    if args.engine:
        path = output / "desktop.gds"
        reports = launch([args.engine], [
            dict(id=1, op="open", path=str(SOURCE)),
            dict(id=2, op="polygon_info", cell=CELL, element=ELEMENT),
            dict(id=3, op="edit_polygon", revision=0, change=change),
            dict(id=4, op="export_copy", path=str(path)),
            dict(id=5, op="undo", revision=1),
            dict(id=6, op="compare", cell=CELL, path=str(SOURCE)),
            dict(id=7, op="markers", path=str(lyrdb)),
        ], lines=True)
        assert reports[1] == original and reports[2]["modified"]
        assert reports[5]["stored_equal"] and reports[5]["geometry_equal"]
        assert reports[6] == native
        result["desktop"] = compare(path)
    if args.mcp:
        result["mcp"] = compare(asyncio.run(mcp_change(output, change, original, sha, markers)))
    for key in ("cli", "flow", "desktop", "mcp"):
        if key in result:
            assert result[key] == result["python"], key
    assert digest(SOURCE) == sha
    report = json.dumps(result, indent=2) + "\n"
    (output / "review.json").write_text(report, encoding="utf-8")
    print(report, end="")


if __name__ == "__main__":
    main()
