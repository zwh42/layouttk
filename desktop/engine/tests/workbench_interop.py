"""Independent checks of desktop workbench commands. Run via interop.py."""

import math
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import klayout.db as kdb
from drawing_interop import OPS, OUTPUT, A, B, check_files, draw_box


def exports(request, state):
    with TemporaryDirectory() as tmp:
        for suffix in ("gds", "oas"):
            path = Path(tmp).resolve() / f"edited.{suffix}"
            assert request("save_as", path=str(path)) == state
            layout = kdb.Layout()
            layout.read(str(path))
            assert layout.top_cell().name == "TOP" and abs(layout.dbu - 0.001) < 1e-12
            yield layout


def rectangle(shape):
    # An OASIS writer can encode a rectangle as a four-vertex polygon.
    assert shape.is_box() or (shape.is_polygon() and shape.polygon.is_box())
    return shape.bbox()


def check_records(request, state, expected):
    """Compare stored shapes, including path extensions and GDSII property owners."""
    for layout in exports(request, state):
        assert layout.cells() == 1
        actual = Counter()
        for index in layout.layer_indices():
            info = layout.get_info(index)
            for shape in layout.top_cell().shapes(index).each():
                geometry = shape.path if shape.is_path() else rectangle(shape)
                actual[(info.layer, info.datatype), geometry, shape.property(7)] += 1
        assert actual == Counter(expected), actual


def check_selection(folder, request):
    layout = kdb.Layout()
    layout.dbu = 0.001
    top = layout.create_cell("TOP")
    box = kdb.Box(-123, -51, -91, -11)
    path = kdb.Path([kdb.Point(-80, 3), kdb.Point(6, 3), kdb.Point(6, 26)], 8, 3, 9)
    records = [(A, box, "PAD"), (B, path, "BUS")]
    for tag, geometry, label in records:
        shape = top.shapes(layout.layer(*tag)).insert(geometry)
        shape.set_property(7, label)
    source = folder / "selection.gds"
    layout.write(str(source))
    original = source.read_bytes()
    start = request("open", path=str(source))
    selection = {"cell": "TOP", "elements": [1, 0]}
    # The joint centerline bounds have midpoint (-58.5, -12.5). Neither
    # custom end extensions nor stroke width participate in this pivot.
    for operation, move, options in (
        ("rotate_ccw", kdb.Trans(kdb.Trans.R90, -71, 46), {}),
        ("rotate_cw", kdb.Trans(kdb.Trans.R270, -46, -71), {}),
        ("flip_x", kdb.Trans(kdb.Trans.M90, -117, 0), {}),
        ("flip_y", kdb.Trans(kdb.Trans.M0, 0, -25), {}),
        ("rotate_ccw", kdb.Trans(kdb.Trans.R90, -14, -48), {"pivot": [17, -31]}),
    ):
        state = request("transform", **selection, operation=operation, **options)
        check_records(
            request,
            state,
            [(tag, geom.transformed(move), label) for tag, geom, label in records],
        )
        restored = request("undo")
        assert restored["revision"] == start["revision"] and not restored["dirty"]
        check_records(request, restored, records)

    for columns, rows, dx in ((1, 1, 0), (2, 1, 0), (2050, 1, 100), (4097, 1, 100)):
        request(
            "duplicate",
            **selection,
            columns=columns,
            rows=rows,
            dx=dx,
            dy=0,
            error="invalid_edit",
        )
    request("transform", **selection, operation="rotate_45", error="invalid_edit")
    state = request("duplicate", **selection, columns=3, rows=2, dx=-300, dy=210)
    assert not state["can_redo"]
    copies = []
    for row in range(2):
        for column in range(3):
            move = kdb.Trans(-300 * column, 210 * row)
            for tag, geometry, label in records:
                # Record order is row-major then source index, even with a
                # reversed selection. A reader can legally reorder exports.
                shape = request("geometry", cell="TOP", element=len(copies))
                expected = geometry.transformed(move)
                assert shape["layer"] == list(tag)
                points = [kdb.Point(*point) for point in shape["points"]]
                if tag == A:
                    assert kdb.Polygon(points).bbox() == expected
                else:
                    assert points == list(expected.each_point())
                copies.append((tag, expected, label))
    check_records(request, state, copies)
    changed = request("relayer", cell="TOP", elements=[10, 11], layer=[17, 6])
    relayered = copies[:-2] + [((17, 6), geom, label) for _, geom, label in copies[-2:]]
    check_records(request, changed, relayered)
    check_records(request, request("undo"), copies)
    check_records(request, request("undo"), records)
    check_records(request, request("redo"), copies)
    check_records(request, request("redo"), relayered)
    assert source.read_bytes() == original

    # Mixed parity: (-2.5, 6) snaps to (-2, 6) for rotation. Repeated
    # quarter-turns must not accumulate a half-grid displacement.
    request("new", cell="TOP", dbu_nm=1)
    mixed = kdb.Box(-9, 2, 4, 10)
    draw_box(request, A, mixed)
    for turn in range(4):
        state = request("transform", cell="TOP", elements=[0], operation="rotate_ccw")
        if turn == 0:
            rotated = mixed.transformed(kdb.Trans(kdb.Trans.R90, 4, 8))
            check_files(request, state, {A: kdb.Region(rotated)})
    check_files(request, state, {A: kdb.Region(mixed)})


def check_layer_boolean(folder, request):
    layout = kdb.Layout()
    layout.dbu = 0.001
    top = layout.create_cell("TOP")
    child = layout.create_cell("CHILD")
    child.shapes(layout.layer(*A)).insert(kdb.Box(0, 0, 100, 100))
    top.insert(kdb.CellInstArray(child.cell_index(), kdb.Trans(7000, 0)))
    top.shapes(layout.layer(*A)).insert(kdb.Text("KEEP", kdb.Trans(0, 0)))
    # Within each layer the inputs overlap. Their union leaves a fully enclosed
    # cutter and a disjoint second island which distinguishes XOR from A − B.
    boxes = {
        A: [kdb.Box(0, 0, 2400, 3000), kdb.Box(1600, 0, 4000, 3000)],
        B: [
            kdb.Box(1000, 1000, 2200, 2000),
            kdb.Box(1800, 1000, 3000, 2000),
            kdb.Box(4300, 0, 4600, 200),
        ],
    }
    inputs = {}
    for tag, rectangles in boxes.items():
        inputs[tag] = kdb.Region()
        for box in rectangles:
            top.shapes(layout.layer(*tag)).insert(box).set_property(7, "SOURCE")
            inputs[tag].insert(box)
    existing = kdb.Box(-200, -200, -100, -100)
    top.shapes(layout.layer(*OUTPUT)).insert(existing)
    source = folder / "layers.gds"
    layout.write(str(source))
    original = source.read_bytes()
    request("open", path=str(source))
    # Reflect just one rectangle about its own center. It still covers the
    # same area, but opposite windings must not cancel in the overlap.
    frame = request(
        "frame", cell="TOP", window=[-500, -500, 8000, 4000], dbu_per_pixel=1
    )
    first, _ = [
        item["element"]
        for item in frame["items"]
        if item["editable"] and item["layer"] == list(A)
    ]
    start = request("transform", cell="TOP", elements=[first], operation="flip_x")
    params = {"cell": "TOP", "left": A, "right": B, "layer": OUTPUT}

    def verify(state, result):
        for readback in exports(request, state):
            assert readback.cells() == 2 and readback.layers() == 3
            cell = readback.top_cell()
            (instance,) = cell.each_inst()
            assert instance.cell.name == "CHILD" and instance.trans == kdb.Trans(
                7000, 0
            )
            (placed,) = instance.cell.shapes(readback.find_layer(*A)).each()
            assert rectangle(placed) == kdb.Box(0, 0, 100, 100)
            for tag, rectangles in boxes.items():
                shapes = list(cell.shapes(readback.find_layer(*tag)).each())
                assert Counter(
                    (rectangle(s), s.property(7)) for s in shapes if not s.is_text()
                ) == Counter((box, "SOURCE") for box in rectangles)
                if tag == A:
                    assert [s.text.string for s in shapes if s.is_text()] == ["KEEP"]
            out = cell.shapes(readback.find_layer(*OUTPUT))
            assert all(shape.property(7) is None for shape in out.each())
            expected = kdb.Region(existing) | result
            actual = kdb.Region(out)
            assert (actual ^ expected).is_empty() and actual.area() == expected.area()
            assert sum(s.area() for s in out.each()) == expected.area()

    for operation, combine in OPS.items():
        changed = request("layer_boolean", **params, operation=operation)
        expected = combine(inputs[A].merged(), inputs[B].merged())
        verify(changed, expected)
        undone = request("undo")
        assert undone["revision"] == start["revision"]
        verify(undone, kdb.Region())
        verify(request("redo"), expected)
        request("undo")
    assert source.read_bytes() == original

    request("new", cell="TOP", dbu_nm=1)
    draw_box(request, A, kdb.Box(0, 0, 20, 20))
    before = draw_box(request, B, kdb.Box(30, 0, 50, 20))
    for invalid in ({"left": B}, {"layer": A}, {"right": [99, 4]}):
        request(
            "layer_boolean",
            **(params | invalid),
            operation="union",
            error="invalid_edit",
        )
    assert request("layer_boolean", **params, operation="intersection") == before
    request("draw", cell="TOP", kind="path", points=[[0, 0], [10, 0]], layer=A, width=4)
    request("layer_boolean", **params, operation="union", error="invalid_edit")
    assert request("undo")["revision"] == before["revision"]


def check_ring(request):
    parameters = {
        "cell": "TOP",
        "layer": A,
        "radius": 5000,
        "width": 500,
        "gap": 200,
        "length": 16000,
    }
    baseline = None
    for x, y in ((0, 0), (-123, 456)):
        start = request("new", cell="TOP", dbu_nm=1)
        changed = request("ring", **parameters, center=[x, y])
        undone = request("undo")
        assert undone["revision"] == start["revision"] and not undone["dirty"]
        check_files(request, undone, {})
        for invalid in ({"width": 499}, {"gap": 0}, {"radius": 250}, {"length": 10498}):
            request(
                "ring", **(parameters | invalid), center=[x, y], error="invalid_edit"
            )
        restored = request("redo")
        assert restored["revision"] == changed["revision"]
        for layout in exports(request, restored):
            assert layout.cells() == 1 and layout.layers() == 1
            shapes = layout.top_cell().shapes(layout.find_layer(*A))
            assert shapes.size() == 5
            material = kdb.Region(shapes).merged()
            assert material.count() == 2
            if baseline is None:
                baseline = material
            else:
                assert (material.moved(-x, -y) ^ baseline).is_empty()
            annulus, bus = sorted(
                material.each(), key=lambda p: p.holes(), reverse=True
            )
            assert annulus.holes() == 1 and bus.is_box()
            assert bus.bbox() == kdb.Box(x - 8000, y - 5950, x + 8000, y - 5450)
            for points, radius in (
                (annulus.each_point_hull(), 5250),
                (annulus.each_point_hole(0), 4750),
            ):
                contour = kdb.Polygon(list(points))
                assert contour.bbox() == kdb.Box(
                    x - radius, y - radius, x + radius, y + radius
                )
                assert all(
                    abs(math.hypot(p.x - x, p.y - y) - radius) <= 1
                    for p in contour.each_point_hull()
                )
            assert math.isclose(
                annulus.area(), math.pi * (5250**2 - 4750**2), rel_tol=0.001
            )
            # A strict KLayout separation rule at gap+1 must find a violation.
            core, guide = kdb.Region(annulus), kdb.Region(bus)
            assert core.separation_check(guide, 200).is_empty()
            assert not core.separation_check(guide, 201).is_empty()


def check_rules(request):
    request("new", cell="TOP", dbu_nm=1)
    first, second = kdb.Box(0, 0, 17, 100), kdb.Box(60, 0, 160, 100)
    draw_box(request, A, first)
    before = draw_box(request, A, second)
    options = {"cell": "TOP", "layer": A, "grid": 10, "min_width": 20, "min_space": 50}
    report = request("inspect_rules", **options)
    assert (report["checked"], report["skipped"], report["truncated"]) == (2, 0, False)
    assert sorted(
        (i["rule"], i["actual"], i["required"], i["elements"], i["bounds"])
        for i in report["issues"]
    ) == [
        ("off_grid", 3, 10, [0], [0, 0, 17, 100]),
        ("space", 43, 50, [0, 1], [0, 0, 160, 100]),
        ("width", 17, 20, [0], [0, 0, 17, 100]),
    ]
    request(
        "inspect_rules",
        cell="TOP",
        layer=A,
        grid=0,
        min_width=0,
        min_space=0,
        error="invalid_request",
    )
    for layout in exports(request, before):
        region = kdb.Region(layout.top_cell().shapes(layout.find_layer(*A)))
        assert (
            region.width_check(17).is_empty() and not region.width_check(18).is_empty()
        )
        assert (
            region.space_check(43).is_empty() and not region.space_check(44).is_empty()
        )
    request(
        "draw",
        cell="TOP",
        kind="path",
        layer=A,
        width=30,
        points=[[0, 200], [100, 200]],
    )
    # A path supports width/grid checks but is skipped for spacing.
    partial = request("inspect_rules", **options)
    assert (partial["checked"], partial["skipped"]) == (3, 1)
    assert partial["issues"] == report["issues"]
    assert request("undo")["revision"] == before["revision"]
