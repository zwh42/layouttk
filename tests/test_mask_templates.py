from fractions import Fraction
from itertools import product

import klayout.db as kdb
import pytest
from layouttk import Layer, Layout, Region, hierarchy, shapes, templates


def test_mask_shape_geometry():
    frame = shapes.box((20, 14), (0, 0), width=3)
    assert frame.bounds == ((-1, -1), (22, 16))
    assert frame.area == 23 * 17 - 17 * 11
    assert not frame.contains((10, 7))
    assert shapes.box((0, 0), (4, 2), width=4).area == 48

    ring = shapes.disk((0, 0), 120, inner_radius=50)
    assert ring.bounds == ((-120, -120), (120, 120))
    assert not ring.contains((0, 0))
    assert ring.contains((100, 0))
    sector = shapes.ellipse(
        (0, 0), 100, 50, inner=(40, 20), start_deg=90, sweep_deg=-90
    )
    assert sector.bounds == ((0, 0), (100, 50))
    assert sector.contains((60, 10))
    assert not sector.contains((20, 5))
    arc = shapes.arc((0, 0), 100, width=20, sweep_deg=90)
    assert arc.bounds == ((0, 0), (110, 110))
    assert arc.contains((70, 70))
    assert not arc.contains((50, 50))
    outline = shapes.regular_outline((0, 0), 100, 4, width=20, angle_deg=45)
    assert outline.bounds == ((-81, -81), (81, 81))
    assert outline.area == 162**2 - 122**2

    with pytest.raises(ValueError, match="width"):
        shapes.arc((0, 0), 100, width=0)


def test_mark_and_strip_drafts():
    mark = templates.alignment_mark((50, 40), width=8)
    assert mark.bounds == ((-25, -20), (25, 20))
    assert mark.area == 8 * (50 + 40 - 8)
    lower, upper = Layer(7, 1), Layer(7, 2)
    ticks = templates.vernier(
        (4, 10), pitches=(10, 12), layers=(lower, upper), ticks_each_side=2, gap=6
    )
    assert ticks.area_by_layer() == {lower: 200, upper: 200}
    assert [p.bounds[0] for p in ticks if p.layer == lower] == [
        (i * 10 - 2, -13) for i in range(-2, 3)
    ]
    assert [p.bounds[0] for p in ticks if p.layer == upper] == [
        (i * 12 - 2, 3) for i in range(-2, 3)
    ]

    strips = templates.strip_array((0, 0), (24, 0), (4, 8), gap=3, layer=upper)
    assert strips.area_by_layer() == {upper: 96}
    assert [p.bounds for p in strips] == [
        ((Fraction(x, 2), -4), (Fraction(x, 2) + 4, 4)) for x in (6, 20, 34)
    ]
    start = 2**59 + 1
    vertical = templates.strip_array((start, -10), (start, 10), (4, 8), align="bottom")
    assert len(vertical) == 5
    assert vertical.bounds == ((start - 8, -10), (start, 10))
    diagonal = templates.strip_array((0, 0), (30, 40), (10, 8), gap=10, angle_deg=90)
    assert len(diagonal) == 3
    assert diagonal.polygons[1].bounds[0][0] == pytest.approx(8.6)
    assert len(templates.strip_array((0, 0), (3, 0), (4, 8))) == 0
    with pytest.raises(ValueError, match="polygon limit"):
        templates.strip_array((0, 0), (24, 0), (4, 8), limit=2)


def test_placement_templates_use_hierarchy_and_roll_back():
    layout = Layout()
    layer = Layer(3, 4)
    leaf = layout.add_cell("LEAF")
    die = layout.add_cell("DIE")
    block = layout.add_cell("BLOCK")
    sweep = layout.add_cell("SWEEP")
    leaf.add_region(Region.box((10, 20), (18, 24)), layer=layer)
    die.add_reference(leaf, angle_deg=90)
    assert (
        templates.add_block(block, die, ((100, 200), (123, 229)), gap=(3, 2), margin=2)
        == 6
    )
    assert block.region(layer).bounds == ((102, 202), (120, 220))
    assert block.region(layer).area == 6 * 32
    (reference,) = block.elements()
    assert reference["array"] == {
        "columns": 3,
        "rows": 2,
        "column_step": (7, 0),
        "row_step": (0, 10),
    }

    assert templates.add_range_block(
        sweep, [die, "LEAF"], ((0, 0), (20, 20)), gap=(2, 1), margin=1
    ) == (2, 3)
    assert sweep.region(layer).bounds == ((1, 1), (15, 18))
    snapshot = sweep.elements()
    with pytest.raises(ValueError, match="does not fit"):
        templates.add_range_block(sweep, [die, leaf], ((0, 0), (10, 20)))
    with pytest.raises(ValueError, match="cycle"):
        templates.add_range_block(sweep, [die, sweep], ((0, 0), (40, 30)))
    assert sweep.elements() == snapshot
    assert templates.add_block(sweep, die, ((0, 0), (2, 3))) == 0
    assert sweep.elements() == snapshot


@pytest.mark.parametrize("extension", ["gds", "oas"])
def test_wafer_and_marks_round_trip_in_klayout(tmp_path, extension):
    layout = Layout(dbu_nm=5)
    wafer, die = layout.add_cell("WAFER"), layout.add_cell("DIE")
    device, lower, upper, hole = Layer(1, 2), Layer(10), Layer(11), Layer(12)
    die.add_region(Region.box((-8, 2), (-3, 8)), layer=device)
    center = 70, -40
    usable = 32
    # The odd width shifts the footprint center +0.5 DBU on X.
    boxes = [
        kdb.Box(center[0] + x, center[1] + y, center[0] + x + 5, center[1] + y + 6)
        for i, j in product(range(-5, 6), repeat=2)
        for x, y in [(i * 10 - 2, j * 8 - 3)]
        if all(a * a + b * b <= usable**2 for a, b in product((x, x + 5), (y, y + 6)))
    ]
    with pytest.raises(ValueError, match="row limit"):
        templates.add_wafer_grid(
            wafer, die, center, 35, gap=(5, 2), edge_clearance=3, limit=1
        )
    assert not wafer.elements()
    assert templates.add_wafer_grid(
        wafer, die, center, 35, gap=(5, 2), edge_clearance=3
    ) == len(boxes)
    rows = wafer.elements()
    assert len(rows) < len(boxes)
    assert all(r["target"] == "DIE" for r in rows)

    templates.vernier(
        (4, 8), pitches=(10, 11), layers=(lower, upper), ticks_each_side=2, gap=6
    ).add_to(layout, wafer.name)
    ring = shapes.disk((-200, 100), 50, inner_radius=24)
    wafer.add_region(ring, layer=hole)
    path = tmp_path / f"wafer.{extension}"
    layout.write(path)
    assert hierarchy.dependencies(Layout.read(path), "WAFER") == ["DIE"]

    independent = kdb.Layout()
    independent.read(str(path))
    assert independent.dbu == pytest.approx(0.005)
    top = independent.cell("WAFER")
    assert len(list(top.each_inst())) == len(rows)

    def placed(layer):
        return kdb.Region(top.begin_shapes_rec(independent.layer(*layer)))

    assert (placed(device) ^ kdb.Region(boxes)).is_empty()
    assert placed(lower).area() == placed(upper).area() == 5 * 4 * 8
    assert placed(lower).bbox() == kdb.Box(-22, -11, 22, -3)
    assert placed(upper).bbox() == kdb.Box(-24, 3, 24, 11)
    assert (placed(hole) & kdb.Region(kdb.Box(-204, 96, -196, 104))).is_empty()
    assert placed(hole).area() == ring.area
