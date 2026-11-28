from fractions import Fraction as F
from math import radians

import pytest

from layouttk import Layer, Layout, Property, PropertyValue, ValueType
from layouttk.polygons import Polygon, PolygonSet


def test_gdspy_chain_and_export_on_the_same_grid(tmp_path):
    gdspy = pytest.importorskip("gdspy")
    kdb = pytest.importorskip("klayout.db")
    points = [(0.375, 1.25), (12.25, 2.5), (10.0, 13.75), (-2.25, 9.125)]
    draft = Polygon(points, layer=(3, 7))
    reference = gdspy.Polygon(points, layer=3, datatype=7)
    draft.translate(0.375, -0.25).scale(1.25, 0.625, (2, 1)).mirror(
        (1, 2), (6, 5)
    ).rotate(27, (0.5, 1))
    reference.translate(0.375, -0.25).scale(1.25, 0.625, (2, 1)).mirror(
        (1, 2), (6, 5)
    ).rotate(radians(27), (0.5, 1))
    for actual, expected in zip(draft.points, reference.polygons[0]):
        assert list(map(float, actual)) == pytest.approx(expected, abs=1e-12)
    assert draft.area == pytest.approx(reference.area(), abs=1e-12)
    assert draft.snapped_points() == [
        tuple(map(round, pt)) for pt in reference.polygons[0]
    ]

    ours, theirs = tmp_path / "draft.gds", tmp_path / "reference.gds"
    layout = Layout()
    layout.add_cell("TOP")
    draft.add_to(layout, "TOP")
    layout.write(ours)
    library = gdspy.GdsLibrary(unit=1e-9, precision=1e-9)
    # Creating a gdspy.Cell directly avoids its process-global current_library.
    cell = gdspy.Cell("TOP", exclude_from_current=True)
    cell.add(reference)
    library.add(cell)
    library.write_gds(theirs)

    def material(path):
        doc = kdb.Layout()
        doc.read(str(path))
        return kdb.Region(doc.top_cell().begin_shapes_rec(doc.layer(3, 7)))

    assert (material(ours) ^ material(theirs)).is_empty()


def test_snap_only_at_output_and_ties():
    draft = Polygon.rectangle((-2.5, 0), (2.5, 4))
    assert draft.snapped_points() == [(-2, 0), (2, 0), (2, 4), (-2, 4)]
    draft.translate(0.4, 0.4).translate(0.4, 0.4)
    assert draft.snapped_points() == [(-2, 1), (3, 1), (3, 5), (-2, 5)]
    assert draft.bounds[0][0] == F(-5, 2) + 2 * F(0.4)


def test_exact_affine_chain_at_large_origin():
    x = 2**60 + 11
    draft = Polygon.rectangle((x, -x), (x + 7, -x + 11))
    before = draft.points
    draft.mirror((x, -x), (x + 3, -x + 7)).mirror((x, -x), (x + 3, -x + 7))
    draft.scale(F(1, 3), F(7, 3), (x, -x)).scale(3, F(3, 7), (x, -x))
    draft.rotate(90, (x, -x)).rotate(-90, (x, -x))
    assert draft.points == before and draft.area == 77
    assert draft.snapped_points()[1] == (x + 7, -x)
    with pytest.raises(ValueError, match="local DBU precision"):
        draft.rotate(45)
    assert draft.points == before
    with pytest.raises(ValueError, match="int or Fraction"):
        Polygon.rectangle((float(x), 0), (x + 4, 7))
    assert draft.copy().rotate(33, (x, -x)).area == pytest.approx(77)


def test_independent_members_properties_and_roundtrip():
    p = Property.gds(5, b"D1")
    a = Polygon.rectangle((0, 0), (10, 10), layer=(2, 4), properties=[p])
    b = Polygon.rectangle(
        (5, 5), (12, 12), layer=(2, 4), properties=[Property.gds(7, b"D2")]
    )
    c = Polygon.rectangle((2, 2), (8, 8), layer=(4, 0))
    draft = PolygonSet([a, b, c])
    a.translate(99, 99)
    p.values.clear()
    assert draft.area == 185
    assert draft.area_by_layer() == {Layer(2, 4): 149, Layer(4, 0): 36}
    independent = draft.copy()
    independent.polygons[0].properties[0].values.clear()
    independent.translate(12, 0)
    assert draft.bounds == ((0, 0), (12, 12))
    assert len(draft.polygons[0].properties[0].values) == 2
    dst = Layout()
    dst.add_cell("TOP")
    draft.add_to(dst, "TOP")
    for fmt in ("gds", "oas"):
        after = Layout.from_bytes(dst.to_bytes(fmt))
        restored = PolygonSet.from_layout(after, "TOP")
        assert [(s.layer, s.properties, s.points) for s in restored] == [
            (s.layer, s.properties, s.points) for s in draft
        ]


def test_independent_offset_vs_join_first_and_fractional_grid():
    a = Polygon.rectangle((0, 0), (20, 20), layer=(7, 0))
    b = a.copy().translate(20, 0)
    both = PolygonSet([a, b])
    assert both.offset(-3).area == 392
    assert both.offset(-3, join_first=True).area == 476
    b.properties = (Property.gds(2, b"inner"),)
    mixed = PolygonSet([a, b])
    assert len(mixed.offset(-3)) == 2
    with pytest.raises(ValueError, match="different properties"):
        mixed.offset(-3, join_first=True)
    assert mixed.offset(-3, join_first=True, properties=[]).area == 476
    x = 2**60
    fine = Polygon.rectangle((x + F(1, 4), F(1, 4)), (x + F(9, 4), F(9, 4)))
    grown = fine.offset(F(1, 4), precision=F(1, 4))
    assert grown.bounds == ((x, 0), (x + F(5, 2), F(5, 2)))
    assert grown.area == F(25, 4)
    assert grown.polygons[0].layer == Layer(0, 0)


def test_atomicity_and_empty_sets():
    layout = Layout()
    layout.add_cell("TOP")
    ok = Polygon.rectangle((0, 0), (2, 2))
    tiny = Polygon.rectangle((0, 0), (F(1, 10), F(1, 10)))
    with pytest.raises(ValueError, match="collapses"):
        PolygonSet([ok, tiny]).add_to(layout, "TOP")
    bad = Polygon.rectangle(
        (0, 0),
        (3, 3),
        properties=[Property("tag", False, [PropertyValue(ValueType.UNSIGNED, -1)])],
    )
    with pytest.raises(OverflowError):
        PolygonSet([ok, bad]).add_to(layout, "TOP")
    assert layout.elements("TOP") == []
    assert PolygonSet().bounds is None and PolygonSet().area == 0
    with pytest.raises(ValueError):
        ok.mirror((1, 2), (1, 2))
