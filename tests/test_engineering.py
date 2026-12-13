"""Cross-check geometry, bounded execution and delivery with independent readers."""

import json
import math
import subprocess
import sys
from fractions import Fraction

import klayout.db as db
import klayout.rdb as rdb
import pytest

from layouttk import (
    Layout,
    Property,
    Layer,
    Region,
    design,
    drc,
    spatial,
    hierarchy,
    flow,
    tiles,
)
from layouttk.curves import CurveMask
from layouttk.photonics import Port, CrossSection


def sample():
    layout = Layout(dbu_nm=0.5)
    layout.add_cell("TOP")
    layout.add_cell("LEAF")
    layout.add_polygon("LEAF", (1, 0), [(0, 0), (10, 0), (10, 5), (0, 5)])
    layout.add_reference(
        "TOP", "LEAF", (-20, 0), columns=3, rows=1, column_step=(20, 0)
    )
    layout.add_text("TOP", (1, 1), (0, 0), "LABEL")
    layout.add_polygon("TOP", (2, 0), [(12, 0), (15, 0), (15, 5), (12, 5)])
    return layout


def test_witnesses_and_selection():
    a = Region([[(0, 0), (10, 0), (0, 10)]])
    b = Region.box((8, 7), (10, 9))
    d = a.distance(b)
    assert d.squared == Fraction(25, 2)
    assert d.point_a == (Fraction(11, 2), Fraction(9, 2))
    assert d.point_b == (8, 7)
    assert a.distance(Region.box((1, 1), (2, 2))).distance == 0
    assert (
        Region.box((0, 5), (20, 6)).distance(Region.box((4, 0), (6, 10))).distance == 0
    )
    assert (Region.box((0, 0), (50, 50)) - Region.box((5, 5), (20, 20))).distance(
        b
    ).distance == 2
    with pytest.raises(ValueError):
        b.distance(Region())
    with pytest.raises(ValueError):
        b.distance(a, limit=1)
    layout = sample()
    result = spatial.measure(layout, "TOP", (1, 0), (2, 0))
    assert result["distance_dbu"] == 2 and result["area_dbu2"] == 150
    assert result["perimeter_dbu"] == 90
    out = spatial.select(
        layout,
        "TOP",
        kind="polygon",
        source="LEAF",
        window=((0, 0), (20, 10)),
        min_area=50,
    )
    assert out["count"] == 1
    item = out["records"][0]
    assert item["path"] == [["TOP", 0, 1], ["LEAF", 0, 0]]
    assert item["placed_index"] == 1
    assert spatial.select(layout, "TOP", text="LAB")["count"] == 1
    assert spatial.select(layout, "TOP", max_results=0)["truncated"]
    with pytest.raises(ValueError):
        spatial.select(layout, "TOP", limit=1)


def test_drc_and_marker_roundtrip(tmp_path):
    layout = sample()
    rules = [
        dict(op=k, layer=[1, 0], minimum=n)
        for k, n in [
            ("width", 5),
            ("width", 6),
            ("space", 10),
            ("space", 11),
            ("area", 51),
            ("notch", 2),
            ("hole_area", 1),
            ("grid", 5),
        ]
    ]
    rules += [
        dict(op=op, layer=[1, 0], other=[2, 0], minimum=3)
        for op in ("separation", "enclosure", "overlap")
    ]
    result = drc.run(layout, "TOP", rules, max_results=3)
    assert result["counts"][:8] == [0, 3, 0, 2, 3, 0, 0, 0]
    assert result["counts"][8] > 0 and result["counts"][9] > 0
    assert result["truncated"] and not result["passes"]
    path = tmp_path / "rules.lyrdb"
    assert drc.write_markers(result, path) == 3
    other = rdb.ReportDatabase("verify")
    other.load(str(path))
    assert len(list(other.each_item())) == 3
    with pytest.raises(ValueError):
        drc.run(layout, "TOP", [dict(op="space", layer=[1, 0], minimum=0)])
    with pytest.raises(ValueError):
        drc.run(layout, "TOP", [dict(op="enclosure", layer=[1, 0], minimum=5)])


@pytest.mark.parametrize("suffix", ["oas", "gds"])
def test_tiled_windows_and_resume(suffix, tmp_path, monkeypatch):
    source = tmp_path / ("source." + suffix)
    layout = sample()
    layout.write(source)
    cache = tmp_path / "cache.sqlite"
    store = tiles.TileStore(source, "TOP", cache, size=10, layers=[(1, 0)], halo=2)
    material = Region()
    for _, core, tile in store.scan(((-20, 0), (30, 10)), workers=2, batch_size=2):
        material |= tile.cell("WIN_1").region(Layer(1)) & Region.box(*core)
    assert material == layout.cell("TOP").region(Layer(1))
    reopened = tiles.TileStore(source, "TOP", cache, size=10, layers=[(1, 0)], halo=2)
    with monkeypatch.context() as m:

        class Cached:
            from_bytes = Layout.from_bytes

        m.setattr(tiles, "Layout", Cached)
        assert reopened.fetch(-2, 0).cell_names == ["WIN_1"]
    with pytest.raises(ValueError, match="tile limit"):
        list(reopened.scan(((-100, 0), (100, 10)), max_tiles=1))
    source.write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed"):
        store.fetch(0, 0)


def test_maintenance_compaction_preserves_attributes(tmp_path):
    layout = Layout()
    layout.add_cell("TOP")
    layout.add_cell("DIE")
    layout.add_polygon("DIE", (1, 0), [(0, 0), (5, 0), (10, 0), (10, 10), (0, 10)])
    for i in range(120):
        layout.add_reference("TOP", "DIE", (i * 20, 0))
    for i in range(40):
        layout.add_polygon("TOP", (2, 0), [(0, i * 8), (4, i * 8), (4, i * 8 + 4)])
    layout.add_reference("TOP", "DIE", (0, 0))
    for i in range(2):
        layout.add_reference("TOP", "DIE", (-10, 0))
        layout.set_properties([Property.gds(1, b"keep")], cell="TOP", element=161 + i)
    cleaned, report = flow.maintain(
        layout, deduplicate=True, simplify=True, optimize=True
    )
    assert report["removed_duplicates"] == 1 and report["removed_vertices"] == 1
    assert report["compacted_runs"] == 2 and len(cleaned.elements("TOP")) == 4
    assert len(layout.elements("TOP")) == 163
    source = tmp_path / "orig.oas"
    output = tmp_path / "opt.oas"
    layout.write(source)
    cleaned.write_compressed_oasis(output)
    assert output.stat().st_size < source.stat().st_size
    a, b = db.Layout(), db.Layout()
    a.read(str(source))
    b.read(str(output))
    for n in (1, 2):

        def material(database):
            return db.Region(
                database.cell("TOP").begin_shapes_rec(database.layer(n, 0))
            )

        assert (material(a) ^ material(b)).is_empty()
    assert sum(i.size() for i in b.cell("TOP").each_inst()) == 122
    assert len([i for i in b.cell("TOP").each_inst() if i.property(1)]) == 2
    with pytest.raises(ValueError):
        cleaned.write_compressed_oasis(tmp_path / "bad.gds")


def test_component_cache_route_and_curves(tmp_path):
    layout = Layout()
    top = layout.add_cell("TOP")
    library = design.Library(layout)

    @library.component(revision="A")
    def device(cell, width=20):
        cell.add_region(Region.box((0, 0), (width, 30)), layer=Layer(1))

    assert device() is device(width=20)
    assert device(10).cell.name != device().cell.name
    assert len(library.manifest()) == 2
    top.add_reference(device().cell)
    section = CrossSection("M1", Layer(5), 4)
    path = design.connect(
        top,
        Port("a", (0, 0), 0, section, 1),
        Port("b", (100, 0), 180, section, 1),
        obstacles=[((30, -5), (80, 10))],
        clearance=3,
    )
    assert path[0] == (0, 0) and path[-1] == (100, 0)
    assert top.region(Layer(5)).distance(Region.box((30, -5), (80, 10))).distance >= 3
    with pytest.raises(ValueError):
        design.manhattan((0, 0), (100, 0), width=4, obstacles=[((-5, -5), (10, 10))])
    curve = CurveMask(([(0, 0), (0, 50), (50, 50), (50, 0)], [(50, 0), (0, 0)]))
    assert CurveMask.loads(curve.dumps()) == curve
    assert curve.curvature(0, 0.5) < 0
    points, bound = curve.sample(tolerance=1, max_segment=10)
    assert bound <= 1 and all(math.dist(a, b) <= 10 for a, b in zip(points, points[1:]))
    assert curve.add_polygon(top, Layer(2))["vertices"] > 4
    assert len(CurveMask.spline([(0, 0), (1, 1), (2, 1), (3, 2), (4, 5)]).segments) == 2
    with pytest.raises(ValueError):
        curve.sample(limit=2)
    target = tmp_path / "design.gds"
    layout.write(target)
    ref = db.Layout()
    ref.read(str(target))
    assert not ref.cell("TOP").shapes(ref.layer(2, 0)).is_empty()


def test_job_fingerprint_gate_and_directional_diff(tmp_path):
    a, b = sample(), sample()
    b.add_polygon("TOP", (3, 0), [(0, 0), (2, 0), (2, 2)])
    left, right = tmp_path / "a.oas", tmp_path / "b.oas"
    a.write(left)
    b.write(right)
    target = tmp_path / "delta.oas"
    job = dict(
        version=1,
        input=str(left),
        cell="TOP",
        output=str(target),
        operations=[dict(op="diff", right=str(right))],
    )
    plan = flow.execute(job, plan=True)
    assert not target.exists()
    job["sha256"] = plan["input_sha256"]
    output = flow.execute(job)
    assert output["results"][0]["changes"][0]["change"] == "added"
    assert Layout.read(target).cell("DIFF").region(Layer(1)).area == 2
    before = target.read_bytes()
    job["operations"] = [
        dict(op="optimize"),
        dict(op="audit", required_layers=[[100, 0]]),
    ]
    assert not flow.execute(job, replace=True)["passes"]
    assert target.read_bytes() == before
    job["sha256"] = "bad"
    proc = subprocess.run(
        [sys.executable, "-m", "layouttk.flow", "run", "-", "--replace"],
        input=json.dumps(job),
        text=True,
        capture_output=True,
    )
    assert (
        proc.returncode == 1
        and "fingerprint" in json.loads(proc.stdout)["report"]["message"]
    )
    assert target.read_bytes() == before


def test_fold_preserves_roots_and_compresses_two_dimensional_grid(tmp_path):
    layout = Layout()
    layout.add_cell("TOP")
    for name in ("A", "B", "C", "EXTRA"):
        layout.add_cell(name)
        layout.add_polygon(name, (3, 0), [(0, 0), (1, 0), (1, 1)])
    layout.set_properties([Property.gds(4, b"critical")], cell="C", element=0)
    for i in range(12):
        layout.add_reference("TOP", "AB"[i % 2], (i % 4 * 5, i // 4 * 8))
    layout.add_reference("TOP", "C", (22, 0))
    compact, stats = flow.maintain(layout, optimize=True, fold_cells=True)
    assert len(stats["cell_aliases"]) == 1
    assert set(compact.top_cells) == {"TOP", "EXTRA"} and "C" in compact.cell_names
    assert len(compact.elements("TOP")) == 2
    path = tmp_path / "fold.oas"
    compact.write_compressed_oasis(path)
    verify = db.Layout()
    verify.read(str(path))
    assert sorted(i.size() for i in verify.cell("TOP").each_inst()) == [1, 12]
    assert sorted(
        r["origin"] if r["kind"] == "text" else r["points"][0]
        for r in hierarchy.placed_elements(Layout.read(path), "TOP")
    ) == sorted([(i % 4 * 5, i // 4 * 8) for i in range(12)] + [(22, 0)])


def test_guard_against_oversized_expansion():
    layout = sample()
    layout.add_reference(
        "TOP", "LEAF", columns=10000, rows=10000, column_step=(30, 0), row_step=(0, 30)
    )
    with pytest.raises(ValueError, match="vertex limit"):
        spatial.measure(layout, "TOP", (1, 0))


def test_diagnose_crossing_and_explicit_grid_repair(tmp_path):
    layout = Layout()
    layout.add_cell("TOP")
    layout.add_polygon("TOP", (1, 0), [(0, 0), (10, 10), (0, 10), (10, 0)])
    assert flow.maintain(layout)[1]["findings"]["self_crossing"] == 1
    layout = Layout()
    layout.add_cell("TOP")
    layout.add_polygon("TOP", (1, 0), [(1, 1), (21, 1), (21, 21), (1, 21)])
    source = tmp_path / "off.oas"
    target = tmp_path / "on.oas"
    layout.write(source)
    report = flow.execute(
        dict(
            version=1,
            input=str(source),
            cell="TOP",
            output=str(target),
            operations=[{"op": "snap", "grid_dbu": 5}],
        )
    )
    assert not report["results"][0]["geometry_equal"]
    assert hierarchy.audit(Layout.read(target), "TOP", grid_dbu=5)["passes"]
    assert not hierarchy.audit(Layout.read(source), "TOP", grid_dbu=5)["passes"]


def test_snap_ties_preserve_dimensions_and_reject_collapsed_edges():
    source = Layout(dbu_nm=0.5)
    source.add_cell("TOP")
    source.add_path("TOP", (1, 0), [(-5, -3), (5, 7)], 3)
    source.add_circle("TOP", (2, 0), (5, 5), 3)
    snapped = source.snap_coordinates(2)
    path, circle = snapped.elements("TOP")
    assert path["points"] == [(-6, -4), (6, 8)]
    assert path["width"] == circle["radius"] == 3
    assert snapped.dbu_meters == source.dbu_meters
    with pytest.raises(ValueError):
        source.snap_coordinates(100)


def test_tile_cache_large_array(tmp_path, monkeypatch):
    path, cache = tmp_path / "big.oas", tmp_path / "tiles.sqlite"
    layout = Layout(dbu_nm=1)
    layout.add_cell("TOP")
    layout.add_cell("DIE")
    layout.add_polygon("DIE", (1, 0), [(0, 0), (10, 0), (0, 10)])
    layout.add_reference(
        "TOP", "DIE", (0, 0),
        columns=10_000, rows=10_000, column_step=(20, 0), row_step=(0, 20),
    )
    layout.write(path)

    class CachedOnly:
        from_bytes = staticmethod(Layout.from_bytes)

        @staticmethod
        def clip_file(*args, **kwargs):
            raise AssertionError("warm scan should not clip the input again")

    for warm in (False, True):
        if warm:
            monkeypatch.setattr(tiles, "Layout", CachedOnly)
        store = tiles.TileStore(path, "TOP", cache, size=100, limit=1000)
        seen = []
        for key, _, tile in store.scan(
            ((0, 0), (400, 400)), workers=2, batch_size=4
        ):
            lib = db.Layout()
            lib.read_bytes(tile.to_bytes("oas"))
            shapes = db.Region(lib.top_cell().begin_shapes_rec(lib.layer(1, 0)))
            assert shapes.area() == 1250 and shapes.count() == 25
            assert shapes.bbox().left == 100 * key[0]
            assert shapes.bbox().bottom == 100 * key[1]
            seen.append(key)
        assert seen == [(x, y) for y in range(4) for x in range(4)]
