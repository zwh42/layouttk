"""Read the worker's saved geometry with KLayout. Run via interop.py."""

import operator
from pathlib import Path
from tempfile import TemporaryDirectory

import klayout.db as kdb

A = (1, 0)
B = (2, 0)
OUTPUT = (3, 0)
OPS = {
    "union": operator.or_,
    "intersection": operator.and_,
    "difference": operator.sub,
    "xor": operator.xor,
}


def frame(request):
    result = request(
        "frame", cell="TOP", window=[-10_000, -10_000, 10_000, 10_000], dbu_per_pixel=1
    )
    assert not result["truncated"]
    return {tuple(item["layer"]): item for item in result["items"]}


def check_files(
    request, state, expected, *, path=None, properties=None, unsupported=None
):
    """Verify every nonempty layer independently of the displayed outlines."""
    with TemporaryDirectory() as folder:
        for suffix in ("gds", "oas"):
            dest = Path(folder).resolve() / f"draw.{suffix}"
            if suffix == unsupported:
                request("save_as", path=str(dest), error="unsupported")
                assert not dest.exists()
                continue
            saved = request("save_as", path=str(dest))
            assert saved == state, (saved, state)
            layout = kdb.Layout()
            layout.read(str(dest))
            top = layout.top_cell()
            assert layout.cells() == 1 and top.name == "TOP"
            assert abs(layout.dbu - 0.001) < 1e-12
            actual = {}
            for index in layout.layer_indices():
                info = layout.get_info(index)
                if not top.shapes(index).is_empty():
                    actual[info.layer, info.datatype] = kdb.Region(
                        top.begin_shapes_rec(index)
                    )
            assert actual.keys() == expected.keys(), (dest, actual, expected)
            for layer, wanted in expected.items():
                found = actual[layer]
                assert (found ^ wanted).is_empty(), (dest, layer, found, wanted)
                assert found.area() == wanted.area()
            if path is not None:
                (shape,) = top.shapes(layout.find_layer(*OUTPUT)).each()
                assert shape.is_path() and shape.path == path, shape
            for layer, (key, value) in (properties or {}).items():
                (shape,) = top.shapes(layout.find_layer(*layer)).each()
                assert shape.property(key) == value, (layer, shape)


def draw_box(request, layer, box):
    return request(
        "draw",
        cell="TOP",
        layer=layer,
        kind="rectangle",
        points=[[box.left, box.bottom], [box.right, box.top]],
    )


def check_drawing(request):
    empty = request("new", cell="TOP", dbu_nm=1)
    assert empty["cells"][0]["bounds"] is None and not empty["dirty"]
    box = kdb.Box(-500, -100, -300, 200)
    polygon = [[0, 0], [100, 0], [100, 40], [60, 40], [60, 90], [0, 90]]
    spine = [[-40, -5], [20, -5], [20, 40]]
    path = kdb.Path([kdb.Point(*p) for p in spine], 8)
    draw_box(request, A, box)
    request("draw", cell="TOP", layer=B, kind="polygon", points=polygon)
    drawn = request(
        "draw", cell="TOP", layer=OUTPUT, kind="path", points=spine, width=8
    )
    expected = {
        A: kdb.Region(box),
        B: kdb.Region(kdb.Polygon([kdb.Point(*p) for p in polygon])),
        OUTPUT: kdb.Region(path.polygon()),
    }
    check_files(request, drawn, expected, path=path)
    items = frame(request)
    assert all(item["editable"] for item in items.values())
    assert {k for k, v in items.items() if v["boolean_eligible"]} == {A, B}
    first, second, route = (items[tag]["element"] for tag in (A, B, OUTPUT))
    moved = request("translate", cell="TOP", elements=[route, first], dx=33, dy=-17)
    shifted = {k: (r if k == B else r.moved(33, -17)) for k, r in expected.items()}
    shifted_path = path.transformed(kdb.Trans(33, -17))
    check_files(request, moved, shifted, path=shifted_path)
    removed = request("delete", cell="TOP", elements=[first, route])
    check_files(request, removed, {B: expected[B]})
    check_files(request, request("undo"), shifted, path=shifted_path)
    previous = request("undo")
    assert previous["revision"] == drawn["revision"] and previous["can_redo"]

    # Even a failed multi-selection must leave both the document and redo stack intact.
    for kind, points, options in (
        ("rectangle", [[0, 0], [0, 4]], {}),
        ("polygon", [[0, 0], [10, 10], [0, 10], [10, 0]], {}),
        ("path", spine, {"width": 0}),
    ):
        request(
            "draw",
            cell="TOP",
            layer=A,
            kind=kind,
            points=points,
            error="invalid_edit",
            **options,
        )
    request(
        "translate", cell="TOP", elements=[first, 999], dx=1, dy=1, error="invalid_edit"
    )
    request("delete", cell="TOP", elements=[second, second], error="invalid_edit")
    request(
        "boolean",
        cell="TOP",
        elements=[first, route],
        operation="union",
        layer=OUTPUT,
        keep_originals=False,
        error="invalid_edit",
    )
    check_files(request, previous, expected, path=path)
    check_files(request, request("redo"), shifted, path=shifted_path)
    check_files(request, request("redo"), {B: expected[B]})

    # Delete reindexed the surviving L-shaped polygon. Re-select after the edit.
    cutter = kdb.Box(40, -10, 50, 120)
    draw_box(request, A, cutter)
    items = frame(request)
    output = (17, 11)
    cut = request(
        "boolean",
        cell="TOP",
        elements=[items[B]["element"], items[A]["element"]],
        operation="difference",
        layer=output,
        keep_originals=False,
    )
    check_files(request, cut, {output: expected[B] - kdb.Region(cutter)})


def check_booleans(request):
    a = kdb.Box(0, 0, 4000, 3000)
    for b in (
        kdb.Box(2000, 1000, 6000, 4000),  # partial overlap
        kdb.Box(1000, 1000, 3000, 2000),  # A minus B must leave a hole
        kdb.Box(5000, 0, 6000, 1000),  # disjoint, empty intersection
        a,  # empty difference and XOR
    ):
        original = {A: kdb.Region(a), B: kdb.Region(b)}
        for operation, combine in OPS.items():
            request("new", cell="TOP", dbu_nm=1)
            draw_box(request, A, a)
            state = draw_box(request, B, b)
            items = frame(request)
            elements = [items[A]["element"], items[B]["element"]]
            params = {
                "cell": "TOP",
                "elements": elements,
                "operation": operation,
                "layer": OUTPUT,
            }
            changed = request("boolean", **params, keep_originals=False)
            result = combine(original[A], original[B])
            expected = {} if result.is_empty() else {OUTPUT: result}
            check_files(request, changed, expected)
            before = request("undo")
            assert before["revision"] == state["revision"]
            check_files(request, before, original)
            after = request("redo")
            assert after["revision"] == changed["revision"]
            check_files(request, after, expected)
            request("undo")
            kept = request("boolean", **params, keep_originals=True)
            check_files(request, kept, original | expected)
            if operation == "difference" and not result.is_empty():
                request("undo")
                reverse = request(
                    "boolean",
                    **(params | {"elements": elements[::-1]}),
                    keep_originals=False,
                )
                diff = original[B] - original[A]
                check_files(request, reverse, {} if diff.is_empty() else {OUTPUT: diff})


def check_attributes(folder, request):
    layout = kdb.Layout()
    layout.dbu = 0.001
    top = layout.create_cell("TOP")
    boxes = {A: kdb.Box(0, 0, 90, 50), B: kdb.Box(40, 20, 170, 70)}
    for tag, box in boxes.items():
        shape = top.shapes(layout.layer(*tag)).insert(box)
        if tag == A:
            shape.set_property(7, "KEEP")
    source = folder / "properties.gds"
    layout.write(str(source))
    content = source.read_bytes()
    state = request("open", path=str(source))
    items = frame(request)
    assert not items[A]["boolean_eligible"] and items[B]["boolean_eligible"]
    for op in OPS:
        request(
            "boolean",
            cell="TOP",
            elements=[items[B]["element"], items[A]["element"]],
            operation=op,
            layer=OUTPUT,
            keep_originals=False,
            error="invalid_edit",
        )
    expected = {k: kdb.Region(b) for k, b in boxes.items()}
    check_files(request, state, expected, properties={A: (7, "KEEP")})
    shifted = request(
        "translate", cell="TOP", elements=[items[A]["element"]], dx=53, dy=-11
    )
    check_files(
        request,
        shifted,
        {A: expected[A].moved(53, -11), B: expected[B]},
        properties={A: (7, "KEEP")},
    )
    check_files(request, request("undo"), expected, properties={A: (7, "KEEP")})
    assert source.read_bytes() == content


def check_reshape(source, request, *, rounded=False):
    original = [[-120, 20], [-30, 20], [-30, 100]]
    rerouted = [[-120, 20], [-60, 20], [-60, 80], [-20, 80]]
    corners = [[0, 0], [90, 0], [90, 50], [40, 50], [40, 70], [0, 70]]
    before = kdb.Box(0, 0, 90, 50)
    after = kdb.Polygon([kdb.Point(*p) for p in corners])
    # Round caps cannot be stored in OASIS PATH. Native named properties
    # cannot be stored in GDSII. Both features must survive same-format edits.
    properties = {A: (7, "KEEP"), OUTPUT: (8, "ROUTE")}
    unsupported = "oas" if rounded else None
    if source.suffix == ".oas":
        properties = {A: ("owner", "KEEP"), OUTPUT: ("purpose", "ROUTE")}
        unsupported = "gds"

    def route(points, width):
        # GDSII PATHTYPE 1 tracks the new half-width, PATHTYPE 4 keeps fixed ends.
        ends = (width // 2, width // 2) if rounded else (3, 7)
        return kdb.Path([kdb.Point(*p) for p in points], width, *ends, rounded)

    layout = kdb.Layout()
    layout.dbu = 0.001
    top = layout.create_cell("TOP")
    for tag, shape in ((A, before), (OUTPUT, route(original, 8))):
        stored = top.shapes(layout.layer(*tag)).insert(shape)
        stored.set_property(*properties[tag])
    layout.write(str(source))
    content = source.read_bytes()
    start = request("open", path=str(source))
    items = frame(request)
    polygon = {"cell": "TOP", "element": items[A]["element"]}
    path = {"cell": "TOP", "element": items[OUTPUT]["element"]}

    def verify(state, outline, spine, width):
        # The editor needs the centerline in record order, not a stroked preview.
        assert request("geometry", **path) == {
            "kind": "path",
            "layer": list(OUTPUT),
            "points": spine,
            "width": width,
        }
        record = request("geometry", **polygon)
        assert record["kind"] == "polygon" and record["width"] is None
        assert record["layer"] == list(A)
        if outline is after:
            assert record["points"] == corners
        else:
            found = kdb.Polygon([kdb.Point(*p) for p in record["points"]])
            assert (kdb.Region(found) ^ kdb.Region(before)).is_empty()
        expected = route(spine, width)
        check_files(
            request,
            state,
            {A: kdb.Region(outline), OUTPUT: kdb.Region(expected.polygon())},
            path=expected,
            properties=properties,
            unsupported=unsupported,
        )

    reshaped = request("reshape", **polygon, points=corners)
    verify(reshaped, after, original, 8)
    routed = request("reshape", **path, points=rerouted)
    verify(routed, after, rerouted, 8)
    widened = request("reshape", **path, points=rerouted, width=14)
    verify(widened, after, rerouted, 14)
    undone = request("undo")
    assert undone["revision"] == routed["revision"] and undone["can_redo"]
    for target, points, options in (
        (polygon, corners, {"width": 2}),
        (polygon, [[0, 0], [20, 20], [0, 20], [20, 0]], {}),
        (path, rerouted, {"width": 0}),
        (path, [[x, 0] for x in range(4097)], {}),
    ):
        request("reshape", **target, points=points, error="invalid_edit", **options)
    # Invalid edits and a no-op must keep the live geometry and redo entry.
    assert request("reshape", **path, points=rerouted) == undone
    verify(undone, after, rerouted, 8)
    verify(request("redo"), after, rerouted, 14)
    request("undo")
    verify(request("undo"), after, original, 8)
    restored = request("undo")
    assert restored["revision"] == start["revision"] and not restored["dirty"]
    verify(restored, before, original, 8)
    assert source.read_bytes() == content
