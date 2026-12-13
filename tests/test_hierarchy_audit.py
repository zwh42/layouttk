"""Independent hierarchy and placed-coordinate checks against KLayout."""

import klayout.db as kdb
import pytest

from layouttk import Layout, LayoutError, hierarchy


@pytest.mark.parametrize("extension", ["oas", "gds"])
def test_audit_nested_shared_and_other_root(tmp_path, extension):
    path = str(tmp_path / f"nested.{extension}")
    db = kdb.Layout()
    top, other, block, die = [db.create_cell(n) for n in ("TOP", "OTHER", "BLOCK", "DIE")]
    die.shapes(db.layer(7, 0)).insert(kdb.Box(0, 0, 10, 15))
    top.shapes(db.layer(7, 1)).insert(kdb.Text("only", kdb.Trans()))
    other.insert(kdb.CellInstArray(die.cell_index(), kdb.Trans()))
    block.insert(kdb.CellInstArray(
        die.cell_index(), kdb.Trans(), kdb.Vector(21, 0), kdb.Vector(0, 30), 3, 1
    ))
    top.insert(kdb.CellInstArray(
        block.cell_index(), kdb.Trans(1, False, -100, 0),
        kdb.Vector(100, 0), kdb.Vector(0, 100), 2, 1
    ))
    top.insert(kdb.CellInstArray(die.cell_index(), kdb.Trans(200, 0)))
    db.write(path)
    source = Layout.read(path)
    audit = hierarchy.audit(source, "TOP", required_layers=[(7, 1), (7, 0)], grid_dbu=5)
    cells = {c["name"]: c for c in audit["cells"]}
    assert list(cells) == ["BLOCK", "DIE", "TOP"]
    assert cells["TOP"]["has_text"] and cells["TOP"]["has_shapes"]
    assert cells["BLOCK"]["placements"] == 2
    assert cells["DIE"]["placements"] == 7
    assert cells["DIE"]["direct_instances"] == 4
    assert audit["missing_layers"] == [{"number": 7, "datatype": 1}]
    assert not audit["passes"]
    assert audit["layers"][0]["direct_shapes"] == 0
    assert audit["layers"][0]["placed_polygons"] == 7
    assert audit["layers"][1]["direct_texts"] == 1
    ref = kdb.Layout()
    ref.read(path)
    region = kdb.Region(ref.cell("TOP").begin_shapes_rec(ref.layer(7, 0)))
    polygons = list(region.each())
    assert len(polygons) == audit["layers"][0]["placed_shapes"] == 7
    expected = sorted(
        (p.x, p.y) for poly in polygons for p in poly.each_point_hull()
        if p.x % 5 or p.y % 5
    )
    grid = audit["grid"]
    assert grid["checked_points"] == 29
    assert grid["off_grid_points"] == len(expected) == 16
    assert sorted(tuple(row["xy"]) for row in grid["examples"]) == expected
    assert hierarchy.audit(source, "DIE", grid_dbu=5)["passes"]


def test_compact_counts_overflow_limits_and_empty_subtree():
    layout = Layout()
    for name in ("TOP", "BLOCK", "EMPTY", "OUTER", "LARGE"):
        layout.add_cell(name)
    for parent, child in (("TOP", "BLOCK"), ("BLOCK", "EMPTY"),
                          ("OUTER", "TOP"), ("LARGE", "OUTER")):
        layout.add_reference(parent, child, columns=10_000, rows=10_000,
                             column_step=(1, 0), row_step=(0, 1))
    report = hierarchy.audit(layout, "TOP", limit=1)
    block, empty, top = report["cells"]
    assert empty["placements"] == 10**16
    assert empty["reference_records"] == 1 and empty["direct_instances"] == 10**8
    assert empty["empty_definition"] and not block["empty_definition"]
    assert not top["has_shapes"] and not top["has_text"]
    with pytest.raises(LayoutError, match="limit"):
        hierarchy.audit(layout, "TOP", grid_dbu=1, limit=1)
    with pytest.raises(LayoutError, match="u64"):
        hierarchy.audit(layout, "OUTER")
    with pytest.raises(LayoutError, match="unknown cell"):
        hierarchy.audit(layout, "ABSENT")


def test_control_points_repetitions_and_truncation():
    layout = Layout()
    layout.add_cell("A")
    layout.add_circle("A", (2, 3), (-1, 0), 7)
    layout.set_repetition("A", 0, columns=3, rows=1, column_step=(5, 0))
    layout.add_path("A", (2, 3), [(0, 0), (5, 5)], 3)
    layout.add_text("A", (2, 3), (-1, -1), "x")
    report = hierarchy.audit(layout, "A", grid_dbu=5, max_examples=1)
    assert report["layers"][0]["direct_shapes"] == 4
    assert report["layers"][0]["placed_paths"] == 1
    assert report["layers"][0]["placed_circles"] == 3
    assert report["grid"]["checked_points"] == 6
    assert report["grid"]["off_grid_points"] == 4
    assert [p["xy"] for p in report["grid"]["examples"]] == [[-1, 0]]
    for kwargs in ({"grid_dbu": 0}, {"grid_dbu": True}, {"max_examples": 1001},
                   {"limit": 0}, {"required_layers": [(1, -1)]}):
        with pytest.raises(ValueError):
            hierarchy.audit(layout, "A", **kwargs)
    with pytest.raises(LayoutError, match="grid point limit"):
        hierarchy.audit(layout, "A", grid_dbu=5, limit=5)


def test_marker_roundtrip_and_preserved_target(tmp_path):
    import klayout.rdb as rdb

    layout = Layout(dbu_nm=0.5)
    layout.add_cell("ROOT")
    layout.add_text("ROOT", (3, 4), (-11, 21), "mark")
    layout.add_text("ROOT", (3, 4), (11, -21), "mark")
    target = tmp_path / "grid.lyrdb"
    report = hierarchy.audit(layout, "ROOT", grid_dbu=5, max_examples=1)
    assert hierarchy.write_grid_markers(report, target) == 1
    db = rdb.ReportDatabase("readback")
    db.load(str(target))
    assert db.top_cell_name == "ROOT" and "1 of 2" in db.description
    assert [category.name() for category in db.each_category()] == ["3/4"]
    items = list(db.each_item())
    assert len(items) == 1
    box = next(items[0].each_value()).box()
    assert box.center().x == pytest.approx(-0.0055)
    assert box.center().y == pytest.approx(0.0105)
    original = target.read_bytes()
    with pytest.raises(ValueError, match="grid_dbu"):
        hierarchy.write_grid_markers(hierarchy.audit(layout, "ROOT"), target)
    assert target.read_bytes() == original
