from math import cos, hypot, pi

import klayout.db as kdb
import pytest

import layouttk as lt


def area2(ring):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))


def kpolygon(ring):
    return kdb.Polygon([kdb.Point(x, y) for x, y in ring])


def material(region):
    # Fractured pieces have independent filled interiors, suitable for GDS.
    result = kdb.Region()
    for polygon in lt.fracture(region):
        assert area2(polygon) > 0
        result.insert(kpolygon(polygon))
    return result.merged()


def test_boolean_holes_islands_and_fracture():
    outside = lt.rectangle((-60, -50), (60, 50))
    openings = [lt.rectangle((x, -20), (x + 17, 20)) for x in (-50, -20, 10, 40)]
    island = lt.rectangle((12, -10), (20, 10))
    donut = lt.boolean([outside], openings, "difference")
    full = lt.boolean(donut, [island], "or")
    assert sum(area2(p) > 0 for p in full) == 2
    assert sum(area2(p) < 0 for p in full) == 4
    expected = kdb.Region(kpolygon(outside))
    for hole in openings:
        expected -= kdb.Region(kpolygon(hole))
    expected += kdb.Region(kpolygon(island))
    for cap in (3, 4, 199):
        actual = kdb.Region()
        for p in lt.fracture(full, cap):
            assert 3 <= len(p) <= cap and area2(p) > 0
            actual.insert(kpolygon(p))
        assert (expected ^ actual).is_empty()
    assert lt.inside([(-60, 0), (-42, 0), (15, 0), (0, 0), (10, 0)], full) == [
        True,
        False,
        True,
        True,
        True,
    ]
    assert lt.inside([(-60, 0), (10, 0)], full, include_boundary=False) == [
        False,
        False,
    ]


@pytest.mark.parametrize("operation", ["and", "or", "xor", "not"])
def test_concave_boolean_klayout_xor(operation):
    a = [(0, 0), (40, 0), (40, 10), (10, 10), (10, 40), (0, 40)]
    b = lt.rectangle((5, 5), (35, 35))
    left, right = kdb.Region(kpolygon(a)), kdb.Region(kpolygon(b))
    expected = {
        "and": left & right,
        "or": left | right,
        "xor": left ^ right,
        "not": left - right,
    }
    assert (material(lt.boolean([a], [b], operation)) ^ expected[operation]).is_empty()


def test_one_dbu_triangle_and_high_origin():
    high = (1 << 63) - 12
    triangle = [(high, high), (high + 1, high), (high, high + 1)]
    assert sum(map(area2, lt.boolean([triangle], [], "union"))) == 1
    assert sum(map(area2, lt.fracture([triangle]))) == 1
    assert lt.inside([(high, high), (0, 0)], [triangle]) == [True, False]
    assert lt.transform_points(triangle, origin=(high, high), angle_deg=90) == [
        (high, high),
        (high, high + 1),
        (high - 1, high),
    ]
    with pytest.raises(ValueError, match="i64"):
        lt.transform_points(triangle, translation=(42, 0))


def test_slice_and_offset_match_klayout():
    outer = lt.rectangle((0, 0), (100, 80))
    hole = lt.rectangle((20, 10), (80, 70))
    source = [outer, hole[::-1]]
    expected = kdb.Region(kpolygon(outer)) - kdb.Region(kpolygon(hole))
    for distance in (5, -3, 0, -50):
        actual = material(lt.offset(source, distance))
        assert (actual ^ expected.sized(distance)).is_empty()
    for axis in ("x", "y"):
        bins = lt.slice(source, [-4, 30, 30, 90, 200], axis)
        assert len(bins) == 6 and bins[0] == bins[2] == bins[-1] == []
        for part, lo, hi in zip(bins[1:-1], [-4, 30, 30, 90], [30, 30, 90, 200]):
            box = kdb.Box(lo, -1, hi, 101) if axis == "x" else kdb.Box(-1, lo, 101, hi)
            assert (material(part) ^ (expected & kdb.Region(box))).is_empty()


def test_primitive_tolerance_and_fillet():
    center, r = (100, 200), 100
    tight = lt.ellipse(center, r, r, tolerance=0.2)
    loose = lt.ellipse(center, r, r, tolerance=5)
    assert len(tight) > len(loose)
    for a, b in zip(tight, tight[1:] + tight[:1]):
        midpoint = ((a[0] + b[0]) / 2 - center[0], (a[1] + b[1]) / 2 - center[1])
        assert abs(r - hypot(*midpoint)) <= 0.2 + 2**-0.5
    assert lt.regular_polygon((0, 0), 10, 4, angle_deg=90) == [
        (0, 10),
        (-10, 0),
        (0, -10),
        (10, 0),
    ]
    square = lt.rectangle((100, 100), (0, 0))
    rounded = lt.fillet(square, 12)
    assert 0 < area2(rounded) < area2(square)
    assert (12, 0) in rounded and (0, 12) in rounded
    assert not lt.inside([(0, 0)], [rounded])[0]
    concave = [(0, 0), (80, 0), (80, 30), (30, 30), (30, 80), (0, 80)]
    assert lt.inside([(31, 31)], [lt.fillet(concave, 10)]) == [True]
    assert lt.transform_points(
        [(2, 1)],
        origin=(1, 1),
        translation=(10, 4),
        angle_deg=45,
        magnification=10,
        reflect_x=True,
    ) == [(11 + round(10 * cos(pi / 4)), 5 + round(10 * cos(pi / 4)))]


def test_empty_input_and_invalid_parameters():
    assert lt.boolean([], [], "union") == []
    assert lt.fracture([]) == lt.offset([], 9) == []
    assert lt.slice([], [-1, 4]) == [[], [], []]
    assert lt.inside([(3, 3)], []) == [False]
    square = [lt.rectangle((0, 0), (10, 10))]
    with pytest.raises(ValueError, match="sorted"):
        lt.slice(square, [4, 1])
    with pytest.raises(ValueError, match="three"):
        lt.boolean([[(0, 0), (1, 1)]], [], "union")
    with pytest.raises(ValueError, match="3"):
        lt.fracture(square, 2)
    with pytest.raises(ValueError, match="finite"):
        lt.offset(square, float("nan"))
    with pytest.raises(ValueError, match="tolerance"):
        lt.ellipse((0, 0), 20, 10, tolerance=0)


def test_fracture_survives_layout_write(tmp_path):
    layout = lt.Layout()
    layout.add_cell("TOP")
    outer = lt.rectangle((0, 0), (100, 90))
    inner = lt.rectangle((10, 40), (70, 80))
    for p in lt.fracture(lt.boolean([outer], [inner], "difference")):
        layout.add_polygon("TOP", (1, 0), p)
    for suffix in ("gds", "oas"):
        path = tmp_path / f"ring.{suffix}"
        layout.write(path)
        oracle = kdb.Layout()
        oracle.read(str(path))
        actual = kdb.Region(oracle.top_cell().begin_shapes_rec(oracle.layer(1, 0)))
        expect = kdb.Region(kpolygon(outer)) - kdb.Region(kpolygon(inner))
        assert (actual ^ expect).is_empty()
