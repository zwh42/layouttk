import klayout.db as kdb
import pytest

import layouttk as lt
from layouttk.analysis import compare_layouts, clip_windows, query_window


L = (12, 3)
WINDOW = ((5, 0), (15, 10))


def add_box(layout, cell, corners, layer=L):
    layout.add_polygon(cell, layer, lt.rectangle(*corners))


def kregion(region):
    out = kdb.Region()
    for ring in region.polygons():
        out.insert(kdb.Polygon([kdb.Point(x, y) for x, y in ring]))
    return out


def test_windows_through_hole_and_reflected_reference(tmp_path):
    layout = lt.Layout()
    layout.add_cell("TOP")
    layout.add_cell("DEVICE")
    # One GDS boundary with a doubled bridge between the outer and inner ring.
    layout.add_polygon(
        "DEVICE",
        L,
        [
            (0, 0),
            (50, 0),
            (50, 50),
            (0, 50),
            (0, 0),
            (10, 10),
            (10, 40),
            (40, 40),
            (40, 10),
            (10, 10),
        ],
    )
    layout.add_reference(
        "TOP",
        "DEVICE",
        (20, -10),
        angle_deg=90,
        reflect_x=True,
        columns=3,
        rows=2,
        column_step=(65, 3),
        row_step=(-2, 60),
    )
    add_box(layout, "TOP", ((-20, -20), (30, 60)), layer=(0, 0))
    layout.add_text("TOP", L, (40, 0), "MARK")
    path = tmp_path / "oracle.gds"
    layout.write(path)
    oracle = kdb.Layout()
    oracle.read(str(path))
    all_shapes = kdb.Region(oracle.top_cell().begin_shapes_rec(oracle.layer(*L)))
    windows = [
        ((0, -5), (35, 100)),
        ((35, -5), (100, 100)),
        ((35, 20), (50, 30)),
        ((-200, -200), (-190, -190)),
    ]
    maps = clip_windows(layout, "TOP", windows, layers=[L])
    assert len(maps) == 4 and maps[-1] == {}
    for window, layers in zip(windows, maps):
        (x, y), (u, v) = window
        expected = all_shapes & kdb.Region(kdb.Box(x, y, u, v))
        actual = kregion(layers[L]) if layers else kdb.Region()
        assert (actual ^ expected).is_empty()
        assert set(layers) <= {L}


def test_query_returns_whole_shapes_and_excludes_touching():
    layout = lt.Layout()
    layout.add_cell("TOP")
    add_box(layout, "TOP", ((0, 0), (10, 10)))
    add_box(layout, "TOP", ((15, 0), (20, 10)))
    # A concave outline whose bbox intersects the window, but whose material does not.
    layout.add_polygon(
        "TOP", (4, 0), [(0, -5), (20, -5), (20, 0), (1, 0), (1, 10), (0, 10)]
    )
    matches = query_window(layout, "TOP", WINDOW)
    assert matches == [(L, lt.rectangle((0, 0), (10, 10)))]
    assert clip_windows(layout, "TOP", [WINDOW])[0][L].area == 50
    assert clip_windows(layout, "TOP", []) == []


def test_billion_column_array_pruned_negatively_stepped_geometry():
    layout = lt.Layout()
    layout.add_cell("TOP")
    layout.add_cell("LEAF")
    add_box(layout, "LEAF", ((0, 0), (8, 12)))
    layout.add_reference("TOP", "LEAF", (0, 0), columns=10**9, column_step=(-25, 1))
    last = 10**9 - 1
    x, y = -25 * last, last
    window = ((x + 1, y + 1), (x + 7, y + 10))
    hits = query_window(layout, "TOP", window, limit=10)
    assert len(hits) == 1
    assert clip_windows(layout, "TOP", [window], limit=10)[0][L].area == 54
    assert layout.elements("TOP")[0]["array"]["columns"] == 10**9
    with pytest.raises(lt.LayoutError, match="limit"):
        query_window(layout, "TOP", ((x - 2, 0), (10, y + 15)), limit=10)


def test_irregular_shape_offsets_and_curve_tolerance():
    layout = lt.Layout()
    layout.add_cell("TOP")
    layout.add_circle("TOP", L, (0, 0), 100)
    layout.set_repetition("TOP", 0, [(500, 0), (-500, 0)])
    w = ((-610, -110), (-390, 110))
    tight = query_window(layout, "TOP", w, tolerance=0.1)
    coarse = query_window(layout, "TOP", w, tolerance=6)
    assert len(tight) == len(coarse) == 1 and len(tight[0][1]) > len(coarse[0][1])
    assert all(-600 <= x <= -400 for x, y in tight[0][1])
    for options in ({"limit": 0}, {"tolerance": float("inf")}):
        with pytest.raises(ValueError):
            clip_windows(layout, "TOP", [w], **options)
    with pytest.raises(ValueError, match="positive area"):
        query_window(layout, "TOP", ((1, 1), (0, 0)))


def definition(*, dx=0, label="A", dose=1, columns=2):
    layout = lt.Layout()
    layout.add_cell("TOP")
    layout.add_cell("LEAF")
    add_box(layout, "LEAF", ((0, 0), (10 + dx, 10)))
    layout.add_text("LEAF", (2, 1), (3, 4), label)
    layout.set_properties([lt.Property.named("DOSE", dose)], cell="LEAF", element=0)
    layout.add_reference("TOP", "LEAF", columns=columns, column_step=(20, 0))
    return layout


def test_comparison_separates_geometry_hierarchy_labels_and_properties():
    a = definition()
    b = definition(dx=1, label="B", dose=1.0, columns=3)
    b.set_properties([lt.Property.named("LOT", "B")])
    b.set_properties([lt.Property.named("CELL", "tag")], cell="LEAF", cell_name=True)
    b.add_layer_name("ETCH", (12, 12), (3, 3))
    delta = compare_layouts(a, b)
    assert not delta.equal and not delta.geometry_error
    assert set(delta.cells["LEAF"]) == {
        "polygon",
        "text",
        "element_properties",
        "name_properties",
    }
    assert set(delta.cells["TOP"]) == {"reference"}
    assert set(delta.library) == {"properties", "layer_names"}
    assert delta.xor["TOP"][L].area == 130
    assert compare_layouts(a, b, layers=[(2, 1)]).xor == {}
    # Changed labels + typed properties on an otherwise-identical enormous array
    # can be compared without touching a single occurrence.
    a = definition(columns=10**9)
    b = definition(label="B", dose=1.0, columns=10**9)
    delta = compare_layouts(a, b, limit=2)
    assert delta.xor == {} and set(delta.cells["LEAF"]) == {
        "text",
        "element_properties",
    }
    assert compare_layouts(a, a, limit=1).equal


def test_equivalent_geometry_reorganization_and_grid_mismatch():
    direct = lt.Layout()
    direct.add_cell("TOP")
    add_box(direct, "TOP", ((0, 0), (20, 10)))
    split = lt.Layout()
    split.add_cell("TOP")
    split.add_cell("SUB")
    add_box(split, "SUB", ((0, 0), (10, 10)))
    split.add_reference("TOP", "SUB", columns=2, column_step=(10, 0))
    change = compare_layouts(direct, split)
    assert change.xor == {} and change.cells["SUB"]["present"].left is False
    other_grid = lt.Layout(dbu_meters=2e-9)
    other_grid.add_cell("TOP")
    change = compare_layouts(direct, other_grid)
    assert change.geometry_error and not change.equal and "dbu_meters" in change.library


def test_comparison_ignores_timestamps_and_record_order(tmp_path):
    from datetime import datetime

    a, b = lt.Layout(), lt.Layout()
    for layout, xs in ((a, [0, 30, 60]), (b, [30, 0, 60])):
        layout.add_cell("TOP")
        for x in xs:
            add_box(layout, "TOP", ((x, 0), (x + 3, 7)))
    before = tmp_path / "old.gds"
    after = tmp_path / "new.gds"
    a.write(before)
    b.write(after)
    lt.set_gdsii_timestamp(after, datetime(2002, 3, 4))
    delta = compare_layouts(lt.Layout.read(before), lt.Layout.read(after))
    assert delta.equal and delta.geometry_equal is True


def test_subgrid_query_hit_can_collapse_during_clipping():
    layout = lt.Layout()
    layout.add_cell("TOP")
    layout.add_polygon("TOP", L, [(0, 0), (100, 1), (100, 2)])
    window = ((1, 0), (2, 1))
    assert len(query_window(layout, "TOP", window)) == 1
    assert clip_windows(layout, "TOP", [window]) == [{}]


def test_curved_window_against_gdstk_and_klayout():
    import gdstk
    from math import pi

    layout = lt.Layout()
    layout.add_cell("TOP")
    layout.add_circle("TOP", L, (30, -10), 200)
    window = ((30, -220), (250, 210))
    reference = gdstk.ellipse((30, -10), 200, tolerance=0.05)
    oracle = kdb.Region(
        kdb.Polygon([kdb.Point(round(x), round(y)) for x, y in reference.points])
    )
    oracle &= kdb.Region(kdb.Box(30, -220, 250, 210))
    for tolerance in (0.15, 1.0, 3.0):
        part = clip_windows(layout, "TOP", [window], tolerance=tolerance)[0][L]
        actual = kregion(part)
        # The symmetric difference lies in the ring swept by both approximation
        # errors plus independent Cartesian grid rounding of the two polygons.
        max_area = 2 * pi * 200 * (0.05 + tolerance + 2 * 2**-0.5)
        assert (actual ^ oracle).area() <= max_area
