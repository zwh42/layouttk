"""Independent numeric checks for layouttk's path construction kernels."""

import math

import gdstk
import numpy as np
import pytest
from layouttk import Layout
from layouttk.paths import Curve, FlexPath, L1Path, Path, PolyPath, RobustPath


def xor_area(a, b):
    return sum(p.area() for p in gdstk.boolean(a, b, "xor", precision=0.001))


def max_distance_to_polyline(points, reference):
    reference = np.asarray(reference)
    d = np.diff(reference, axis=0)
    lengths = np.maximum((d * d).sum(axis=1), 1e-30)
    largest = 0.0
    for point in points:
        delta = point - reference[:-1]
        u = np.clip((delta * d).sum(axis=1) / lengths, 0, 1)
        largest = max(largest, np.linalg.norm(delta - u[:, None] * d, axis=1).min())
    return largest


def test_multitrack_miter_matches_gdstk_and_gdspy_fixture():
    pts = [(0, 0), (300, 0), (300, 300)]
    layout = FlexPath(
        pts, [40, 80], [-50, 80], joins="miter", layer=[1, 7], datatype=[2, 3]
    )
    ref = gdstk.FlexPath(pts, [40, 80], [-50, 80], joins="miter")
    for own, other in zip(layout.to_polygons(), ref.to_polygons()):
        assert xor_area([own], [other]) == 0
    assert layout.area(True) == {(1, 2): 28_000, (7, 3): 35_200}
    assert np.allclose(layout.path_spines(), ref.path_spines())


@pytest.mark.parametrize("join", ["miter", "bevel", "round", "smooth", "natural"])
@pytest.mark.parametrize("cap", ["flush", "extended", "round", "smooth", (80, 20)])
def test_cap_and_join_numeric(join, cap):
    pts = [(0, 0), (1000, 0), (1000, 600)]
    path = FlexPath(pts, 200, joins=join, ends=cap, tolerance=0.08)
    reference = gdstk.FlexPath(pts, 200, joins=join, ends=cap, tolerance=0.02)
    assert xor_area(path.to_polygons(), reference.to_polygons()) < 350


def test_commands_beziers_and_rotated_ellipse():
    commands = [
        "l",
        100,
        20,
        "C",
        135,
        10,
        150,
        60,
        170,
        20,
        "s",
        50,
        20,
        80,
        0,
        "Q",
        290,
        40,
        320,
        20,
        "t",
        50,
        10,
        "H",
        400,
        "v",
        20,
        "E",
        100,
        50,
        -0.6,
        1.9,
        0.35,
    ]
    ours = Curve((0, 0), tolerance=0.05).commands(*commands)
    ref = gdstk.Curve((0, 0), tolerance=0.01).commands(*commands)
    assert ours.end == pytest.approx(ref.points()[-1], abs=1e-8)
    assert max_distance_to_polyline(ours.points(), ref.points()) < 0.06
    assert max_distance_to_polyline(ref.points(), ours.points()) < 0.06
    box = FlexPath(
        [(0, 0), (1000, 0), (1000, 1000)], 30, bend_radius=250, tolerance=0.05
    )
    ref_bend = gdstk.FlexPath(
        [(0, 0), (1000, 0), (1000, 1000)], 30, bend_radius=250, tolerance=0.02
    )
    assert xor_area(box.to_polygons(), ref_bend.to_polygons()) < 500


@pytest.mark.parametrize("cycle", [False, True])
@pytest.mark.parametrize(
    "angles", [[None] * 4, [0.1, None, 1.2, None], [None, 0.9, None, None]]
)
def test_hobby_against_gdstk(cycle, angles):
    knots = [(0, 0), (180, 54), (40, 170), (-110, 72)]
    args = (knots[1:], angles, [1, 0.8, 1.4, 1], [1.2, 0.9, 1.0, 1.1], 0.7, 1.1, cycle)
    a = Curve(knots[0], tolerance=0.02).interpolation(*args).points()
    b = gdstk.Curve(knots[0], tolerance=0.005).interpolation(*args).points()
    # gdstk drops the duplicate last knot of a closed curve.
    if cycle:
        b = np.concatenate((b, b[:1]))
    assert max_distance_to_polyline(a, b) < 0.06


def test_legacy_constructed_shapes_and_parametric_profile():
    manhattan = L1Path((0, 0), "+x", 4, [30, 20, 30], [2, -1])
    expected = [
        (0, -2),
        (34, -2),
        (34, 18),
        (60, 18),
        (60, 22),
        (26, 22),
        (26, 2),
        (0, 2),
    ]
    assert xor_area(manhattan.to_polygons(), [expected]) == 0
    p = PolyPath([(0, 0), (100, 0), (200, 0)], [10, 20, 4], ends="flush")
    assert p.area() == 2700
    builder = (
        Path(20, (0, 0), number_of_paths=2, distance=40)
        .segment(200, "+x")
        .turn(50, "l")
    )
    assert builder.end == pytest.approx((250, 50))
    path = RobustPath((0, 0), 20, tolerance=0.1).parametric(
        lambda t: (500 * t, 0), width=lambda t: 20 + 50 * t * t
    )
    assert path.widths_at(0.5) == pytest.approx((32.5,))
    assert path.area() == pytest.approx(500 * (20 + 50 / 3), abs=180)
    assert path.position(0.5) == pytest.approx((250.0, 0.0))
    assert path.gradient(0.5) == pytest.approx((500.0, 0.0))


def test_robust_nontangent_curves_intersect_both_rails():
    ours = (
        RobustPath((300, 0), 80, tolerance=0.05)
        .arc(100, 0, math.pi / 2)
        .arc(100, 0, -math.pi / 2)
    )
    ref = gdstk.RobustPath((300, 0), 80, tolerance=0.01)
    ref.arc(100, 0, math.pi / 2).arc(100, 0, -math.pi / 2)
    assert xor_area(ours.to_polygons(), ref.to_polygons()) < 300


def test_callbacks_and_transforms_and_native_path():
    calls = []

    def bevel(a, u, b, v, center, width):
        assert math.hypot(*u) == pytest.approx(1)
        calls.append(center)
        return [a, b]

    def cap(a, u, b, v):
        return [a, b]

    p = FlexPath([(0, 0), (100, 0), (100, 100)], 20, joins=bevel, ends=cap)
    assert p.area() == 3950 and len(calls) == 1
    p.scale(2).mirror((0, 0), (1, 0)).translate(10, 10)
    assert p.area() == 15_800
    lib = Layout()
    lib.add_cell("T")
    f = FlexPath(
        [(0, 0), (120, 0)], 20, ends=(3, 9), scale_width=False, simple_path=True
    )
    f.scale(2).add_to(lib, "T")
    el = Layout.from_bytes(lib.to_bytes("gds")).elements("T")[0]
    assert el["width"] == 20 and el["absolute_width"]
    assert tuple(el["ends"]) == (6, 18)
    with pytest.raises(ValueError):
        FlexPath((0, 0), 20).segment((100, 0), width=40).add_to(
            lib, "T", simple_path=True
        )


def test_degenerate_inputs_and_sampling_limits():
    with pytest.raises(ValueError):
        Curve((0, 0), tolerance=0)
    with pytest.raises(ValueError):
        Curve((0, 0)).interpolation([(0, 0)])
    with pytest.raises(ValueError):
        Curve((0, 0)).arc(1e16, 0, math.pi)
    with pytest.raises(ValueError):
        FlexPath((0, 0), -1)
    with pytest.raises(ValueError):
        Curve((0, 0)).commands("C", 1, 2)
    with pytest.raises(ValueError):
        Curve((0, 0)).parametric(lambda t: (0, math.nan))
    with pytest.raises(ValueError):
        FlexPath([(0, 0), (15, 0), (15, 20), (30, 20)], 4, bend_radius=12).to_polygons()


def test_analytic_tangent_and_profile_legacy_workflows():
    path = Path(12, (100, 0), number_of_paths=2, distance=40, tolerance=0.1)
    path.parametric(
        lambda t: (100 * t, 40 * t * t),
        lambda t: (100, 80 * t),
        number_of_evaluations=5,
        final_width=lambda t: 12 + 4 * t,
        final_distance=lambda t: 40 - 8 * t,
    )
    assert path.end == pytest.approx((200, 40))
    assert path.widths == (16, 16)
    assert path.offsets == (-16, 16)
    path.smooth(
        [(100, 100), (220, 40)],
        relative=True,
        final_widths=[18, 20],
        final_distances=[38, 48],
    )
    assert path.end == pytest.approx((420, 80))
    assert path.widths == (20, 20)
    assert path.offsets == (-24, 24)
    # gdspy 1.6.13, tolerance 0.025 and max_points=0: each of the three
    # construction spans emits two independent tracks. Account for DBU snap.
    areas = [gdstk.Polygon(poly).area() for poly in path.to_polygons()]
    assert areas == pytest.approx(
        [1715.6595, 1378.2777, 2194.5870, 2958.4500, 2214.9897, 3210.3895], rel=0.015
    )
    r = RobustPath((0, 0), 10).parametric(
        lambda t: (100 * t, 100 * t * t), derivative=lambda t: (100, 200 * t)
    )
    assert r.gradient(0.37) == pytest.approx((100, 74))
    r.rotate(math.pi / 2).scale(2)
    assert r.gradient(0.37) == pytest.approx((-148, 200))
    with pytest.raises(ValueError, match="budget|intervals"):
        RobustPath((0, 0), 20, max_evals=8).parametric(
            lambda t: (t, math.sin(1000 * t))
        )


def test_user_bend_fracture_and_callback_exception():
    def circular(radius, initial, end, center):
        return [
            (center[0] + radius * math.cos(t), center[1] + radius * math.sin(t))
            for t in np.linspace(initial, end, 25)
        ]

    b = FlexPath(
        [(0, 0), (200, 0), (200, 200)],
        20,
        bend_radius=40,
        bend_function=circular,
        max_points=6,
    )
    assert all(3 <= len(p) <= 6 for p in b.to_polygons())

    def fail(*_):
        raise LookupError("test boundary")

    with pytest.raises(LookupError, match="test boundary"):
        FlexPath([(0, 0), (100, 0), (100, 100)], 20, joins=fail).to_polygons()


def test_normalized_crossing_and_numpy_user_boundaries():
    pts = [(0, 0), (100, 100), (0, 100), (100, 0)]

    def custom_join(a, u, b, v, center, width):
        return np.asarray([a, b])

    def custom_end(a, u, b, v):
        return np.asarray([a, b])

    path = FlexPath(pts, 10, joins=custom_join, ends=custom_end)
    ref = gdstk.FlexPath(pts, 10, joins="bevel")
    expected = gdstk.boolean(ref.to_polygons(), [], "or", precision=1)
    assert xor_area(path.to_polygons(), expected) < 80
    assert abs(path.area() - sum(p.area() for p in expected)) < 80
    assert all(len(set(p)) == len(p) for p in path.to_polygons())


def test_smooth_hobby_alias_for_flex_and_robust():
    for kind in (FlexPath, RobustPath):
        opts = dict(tolerance=0.1)
        knots = [(15, 35), (100, 20)]
        a = kind((0, 0), 5, **opts).smooth(knots, curl_start=0.7, t_out=1.4)
        b = kind((0, 0), 5, **opts).interpolation(
            knots, initial_curl=0.7, tension_out=1.4
        )
        assert a.to_polygons() == b.to_polygons()


def test_legacy_affine_scale_skew_and_continue():
    p = Path(10, (1.2, 2.2), number_of_paths=2, distance=20)
    p.segment(100, "+x", axis_offset=10, final_width=12, final_distance=22, layer=3)
    p.scale(2, 3, center=(1.2, 2.2)).segment(40, layer=5)
    assert p.end == pytest.approx((241.2, -27.8))
    assert p.direction == 0
    assert p.widths == (24, 24) and p.offsets == (-11, 11)
    assert p.length == pytest.approx(math.hypot(100, 10) + 40)
    # gdspy 1.6.13, same calls, with each continuous output vertex snapped to DBU.
    expected = {
        (3, 0): [
            [(1, 47), (1, 17), (201, -13), (201, 23)],
            [(1, -13), (1, -43), (201, -79), (201, -43)],
        ],
        (5, 0): [
            [(201, -5), (201, -29), (241, -29), (241, -5)],
            [(201, -27), (201, -51), (241, -51), (241, -27)],
        ],
    }
    for tag, polygons in p.get_polygons(True).items():
        assert xor_area(polygons, expected[tag]) == 0
    lib = Layout()
    lib.add_cell("T")
    with pytest.raises(ValueError, match="polygon"):
        p.add_to(lib, "T", simple_path=True)
    p.translate(15, 5).add_to(lib, "T")
    assert len(lib.elements("T")) == 4
    arc = Path(20).segment(42, "+x").turn(20, "l").scale(3).segment(10)
    assert arc.length == pytest.approx(52 + 10 * math.pi)
    # A contour below one DBU acquires a finite width when rescaled before emission.
    thin = Path(0.3, (0.25, 0)).segment(5).scale(4, 20)
    assert thin.area() == 120
    advance = Path(0).segment(8).segment(10, final_width=4)
    assert advance.length == 10 and advance.area() == 20


def test_acute_natural_join_matches_gdstk():
    pts = [(0, 0), (1000, 0), (310, 320)]
    ref = gdstk.FlexPath(pts, 120, joins="natural")
    ours = FlexPath(pts, 120, joins="natural")
    assert xor_area(ours.to_polygons(), ref.to_polygons()) < 590
    layout = Layout()
    layout.add_cell("T")
    with pytest.raises(ValueError, match="truncated natural"):
        ours.add_to(layout, "T", simple_path=True)
    FlexPath(pts, 120, joins="miter").add_to(layout, "T", simple_path=True)
    assert len(layout.elements("T")) == 1


def test_section_layers_are_independent_after_transform(tmp_path):
    import klayout.db as kdb

    p = (
        Path(8, (0, 0))
        .segment(100, "+x", layer=2, datatype=4)
        .segment(80, "+x", layer=7)
    )
    p.translate(12, 16)
    assert p.area(by_spec=True) == {(2, 4): 800, (7, 0): 640}
    for simple in (False, True):
        lib = Layout()
        lib.add_cell("T")
        p.add_to(lib, "T", simple_path=simple)
        output = tmp_path / f"tracks-{simple}.gds"
        lib.write(output)
        independent = kdb.Layout()
        independent.read(str(output))
        for tag, box in [((2, 4), (12, 12, 112, 20)), ((7, 0), (112, 12, 192, 20))]:
            (shape,) = independent.cell("T").shapes(independent.layer(*tag)).each()
            assert shape.is_path() == simple
            assert shape.bbox() == kdb.Box(*box)


@pytest.mark.parametrize("arm", [-1, 0, 1])
def test_track_arms_and_gradients_at_tapers_and_one_sided_joins(arm):
    p = RobustPath((0, 0), [20, 40], [-50, 30])
    p.segment((150, 0), width=[40, 60], offset=[-35, 60]).segment((150, 100))
    expected_pos = []
    expected_grad = []
    for off, slope, w in [(-42.5, 15, 30), (45, 30, 50)]:
        d = math.hypot(150, slope)
        normal = (-slope / d, 150 / d)
        expected_pos.append(
            (75 + arm * w * normal[0] / 2, off + arm * w * normal[1] / 2)
        )
        expected_grad.append((150 + arm * 10 * normal[0], slope + arm * 10 * normal[1]))
    assert np.allclose(p.track_positions(0.5, arm), expected_pos, atol=1e-7)
    assert np.allclose(p.track_gradients(0.5, arm), expected_grad, atol=1e-3)
    assert np.allclose(
        p.track_gradients(1, arm, from_below=True), expected_grad, atol=1e-3
    )
    assert np.allclose(
        p.track_gradients(1, arm, from_below=False), [(0, 100), (0, 100)], atol=1e-5
    )
    assert not np.allclose(
        p.track_positions(1, arm, from_below=True), p.track_positions(1, arm)
    )
    # Circular spine and both offset edges have exact known radii.
    curve = RobustPath((100, 0), 20, offset=[5]).arc(100, 0, math.pi / 2)
    r = 100 - 5 - arm * 10
    assert np.allclose(
        curve.track_positions(0.5, arm),
        [(r / math.sqrt(2), r / math.sqrt(2))],
        atol=1e-5,
    )
