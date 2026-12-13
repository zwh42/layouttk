"""Independent checks for snap targets, placement, DRC and microring PCells."""

import re
from collections import Counter

import klayout.db as kdb
from drawing_interop import OUTPUT, A, check_files, draw_box

RING = {"layer": [1, 0], "radius": 5000, "width": 500, "gap": 200, "length": 16000}
TUNED = {"layer": [12, 4], "radius": 4000, "width": 400, "gap": 150, "length": 12000}


def save_copies(folder, request, name, state):
    paths = []
    for suffix in ("gds", "oas"):
        path = folder / f"{name}.{suffix}"
        saved = request("save_as", path=str(path))
        assert saved == state
        paths.append(path)
    return paths


def check_snap(request):
    request("new", cell="TOP", dbu_nm=1)
    box = kdb.Box(0, 0, 31, 40)
    draw_box(request, A, box)
    spine = [[100, 10], [200, 10], [200, 50]]
    path = kdb.Path([kdb.Point(*p) for p in spine], 8)
    state = request(
        "draw", cell="TOP", kind="path", points=spine, layer=OUTPUT, width=8
    )
    check_files(
        request, state, {A: kdb.Region(box), OUTPUT: kdb.Region(path)}, path=path
    )
    # An odd width excludes horizontal midpoints. An open path has no closing
    # segment, and the stroke outline is never a source of snap candidates.
    rectangle = {(x, y, 0, int(y == 20)) for x in (0, 31) for y in (0, 20, 40)}
    centerline = {(x, y, 1, 0) for x, y in spine} | {(150, 10, 1, 1), (200, 30, 1, 1)}
    params = {"cell": "TOP", "dbu_per_pixel": 1, "window": [-100, -100, 250, 100]}
    for options, wanted in (
        ({}, rectangle | centerline),
        ({"layers": [OUTPUT]}, centerline),
        ({"window": [149, 9, 151, 11]}, {(150, 10, 1, 1)}),
        ({"window": [30, 20, 199, 40]}, {(31, 20, 0, 1), (31, 40, 0, 0)}),
    ):
        frame = request("frame", **(params | options))
        assert not frame["snap_truncated"]
        assert sorted(map(tuple, frame["snap_points"])) == sorted(wanted)
    request("duplicate", cell="TOP", elements=[0], columns=1500, rows=1, dx=60, dy=0)
    dense = request("frame", cell="TOP", dbu_per_pixel=1, window=[-1, -1, 90000, 60])
    assert dense["snap_truncated"] and len(dense["snap_points"]) <= 8192
    limited = request(
        "drc", cell="TOP", layer=A, grid=0, min_width=32, min_space=0, min_area=0
    )
    assert limited["truncated"] and len(limited["issues"]) == 256 and limited["notes"]

    # Integer anchors must survive coordinates beyond exact double precision.
    x = 2**62 + 17
    request("new", cell="TOP", dbu_nm=1)
    request(
        "draw", cell="TOP", layer=A, kind="rectangle", points=[[x, -41], [x + 42, 41]]
    )
    distant = request(
        "frame", cell="TOP", dbu_per_pixel=1, window=[x - 20, -100, x + 100, 100]
    )
    assert [x, -41, 0, 0] in distant["snap_points"]
    assert [x + 21, 41, 0, 1] in distant["snap_points"]


def placed_fixture(source, count=2):
    layout = kdb.Layout()
    layout.dbu = 0.001
    top = layout.create_cell("TOP")
    block = layout.create_cell("BLOCK")
    leaf = layout.create_cell("LEAF")
    shapes = leaf.shapes(layout.layer(*A))
    # The box lies inside the L's bounding box, but the real clearance is 30 DBU.
    corners = [(0, 0), (80, 0), (80, 20), (20, 20), (20, 80), (0, 80)]
    shapes.insert(kdb.Polygon([kdb.Point(*p) for p in corners]))
    shapes.insert(kdb.Box(50, 60, 60, 80))
    shapes.insert(kdb.Path([kdb.Point(120, 3), kdb.Point(160, 3)], 8))
    block.insert(
        kdb.CellInstArray(
            leaf.cell_index(),
            kdb.Trans.R180,
            kdb.Vector(1000, 0),
            kdb.Vector(0, 700),
            count,
            count,
        )
    )
    ref = top.insert(kdb.CellInstArray(block.cell_index(), kdb.Trans()))
    ref.set_property(7, "PLACEMENT")
    layout.write(str(source))


def verify_drc(layout, report):
    top = layout.top_cell()
    assert top.name == "TOP" and layout.cells() == 3
    (ref,) = top.each_inst()
    assert ref.trans == kdb.Trans(1, True, 1000, -200)
    assert ref.property(7) == "PLACEMENT"
    elbows, boxes = kdb.Region(), kdb.Region()
    expected = Counter()
    for item in top.begin_shapes_rec(layout.find_layer(*A)):
        shape = item.shape()
        if shape.is_path():
            path = shape.path.transformed(item.itrans())
            points = list(path.each_point())
            bounds = kdb.Box(*points)
            offset = max(min(v % 10, -v % 10) for p in points for v in (p.x, p.y))
            expected["off_grid", offset, 10, bounds] += 1
            expected["width", path.width, 15, bounds] += 1
        else:
            polygon = shape.polygon.transformed(item.itrans())
            if polygon.is_box():
                box = polygon.bbox()
                boxes.insert(polygon)
                expected["area", box.area(), 201, box] += 1
                expected["width", min(box.width(), box.height()), 15, box] += 1
            else:
                elbows.insert(polygon)
                expected["space", 30, 31, polygon.bbox()] += 1
    assert elbows.count() == boxes.count() == 4
    assert elbows.separation_check(boxes, 30).is_empty()
    assert not elbows.separation_check(boxes, 31).is_empty()
    assert (
        report["checked"] == 12 and report["skipped"] == 8 and not report["truncated"]
    )
    actual = Counter()
    sources = set()
    for issue in report["issues"]:
        actual[
            issue["rule"], issue["actual"], issue["required"], kdb.Box(*issue["bounds"])
        ] += 1
        if issue["rule"] == "space":
            # The focus spans the real gap inside the L-shaped notch, even
            # when the original pair of bounding boxes overlap.
            focus = kdb.Box(*issue["focus"])
            assert focus.width() == focus.height() == issue["actual"] == 30
            assert kdb.Box(*issue["bounds"]).contains(focus.center())
        else:
            assert "focus" not in issue
        assert len(issue["sources"]) == (2 if issue["rule"] == "space" else 1)
        for record, label in zip(issue["elements"], issue["sources"], strict=True):
            assert re.fullmatch(rf"LEAF#{record} @\d+", label), label
            sources.add(label)
    assert len(sources) == 12
    assert actual == expected, (actual, expected)


def check_placements(folder, request):
    source = folder / "placed.gds"
    placed_fixture(source)
    original = source.read_bytes()
    initial = request("open", path=str(source))
    assert request("instance", cell="BLOCK", element=0)["array"]
    request("remove_instance", cell="BLOCK", element=0, error="invalid_edit")
    request(
        "place",
        cell="LEAF",
        target="TOP",
        origin=[0, 0],
        angle=0,
        mirror=False,
        error="invalid_edit",
    )
    update = {
        "cell": "TOP",
        "element": 0,
        "origin": [1000, -200],
        "angle": 90,
        "mirror": True,
    }
    request("place", target="LEAF", **update, error="invalid_edit")
    edited = request("place", target="BLOCK", **update)
    assert request("instance", cell="TOP", element=0) == {
        "target": "BLOCK",
        "origin": [1000, -200],
        "angle": 90,
        "mirror": True,
        "magnification": 1,
        "array": False,
        "pcell": None,
    }
    removed = request("remove_instance", cell="TOP", element=0)
    for path in save_copies(folder, request, "removed", removed):
        layout = kdb.Layout()
        layout.read(str(path))
        assert layout.cells() == 3 and layout.cell("TOP").is_empty()
        assert {c.name for c in layout.top_cells()} == {"TOP", "BLOCK"}
    assert request("undo")["revision"] == edited["revision"]
    assert request("undo")["revision"] == initial["revision"]
    restored = request("redo")
    for path in save_copies(folder, request, "repositioned", restored):
        layout = kdb.Layout()
        layout.read(str(path))
        request("open", path=str(path))
        view = request(
            "frame", cell="TOP", dbu_per_pixel=1, window=[-3000, -3000, 3000, 3000]
        )
        assert view["items"] and not view["snap_points"] and not view["snap_truncated"]
        report = request(
            "drc",
            cell="TOP",
            layer=A,
            grid=10,
            min_width=15,
            min_space=31,
            min_area=201,
        )
        verify_drc(layout, report)
    assert source.read_bytes() == original
    request(
        "drc",
        cell="TOP",
        layer=A,
        grid=0,
        min_width=0,
        min_space=0,
        min_area=0,
        error="invalid_request",
    )

    # Unlike marker truncation, a traversal that cannot enumerate the selected
    # hierarchy must fail instead of reporting a partial pass.
    pressure = folder / "large-array.gds"
    placed_fixture(pressure, count=317)
    request("open", path=str(pressure))
    request(
        "drc",
        cell="TOP",
        layer=A,
        grid=1,
        min_width=0,
        min_space=0,
        min_area=0,
        error="invalid_layout",
    )


def verify_rings(path, plans):
    layout = kdb.Layout()
    layout.read(str(path))
    top = layout.top_cell()
    assert top.name == "TOP" and abs(layout.dbu - 0.001) < 1e-12
    assert layout.cells() == 1 + len({name for name, _, _ in plans})
    assert Counter((ref.cell.name, ref.trans) for ref in top.each_inst()) == Counter(
        (name, trans) for name, trans, _ in plans
    )
    expected = {}
    for name, trans, parameters in plans:
        tag = tuple(parameters["layer"])
        radius, width, gap, length = (
            parameters[key] for key in ("radius", "width", "gap", "length")
        )
        index = layout.find_layer(*tag)
        shapes = layout.cell(name).shapes(index)
        assert shapes.size() == 5
        marker = "layouttk:ring:1:" + ":".join(
            map(str, (*tag, radius, width, gap, length))
        )
        assert [
            s.property(126) for s in shapes.each() if s.property(126) is not None
        ] == [marker]
        # KLayout merges only polygons with equal properties. Check the
        # marker above, then compare the actual filled geometry separately.
        local = kdb.Region([shape.polygon for shape in shapes.each()]).merged()
        ring, bus = sorted(local.each(), key=lambda p: p.holes(), reverse=True)
        inner, outer = radius - width // 2, radius + width // 2
        assert ring.holes() == 1 and ring.bbox() == kdb.Box(
            -outer, -outer, outer, outer
        )
        hole = kdb.Polygon(list(ring.each_point_hole(0)))
        assert hole.bbox() == kdb.Box(-inner, -inner, inner, inner)
        y = -outer - gap
        assert bus.is_box() and bus.bbox() == kdb.Box(
            -length // 2, y - width, length // 2, y
        )
        expected[tag] = expected.get(tag, kdb.Region()) | local.transformed(trans)
    assert layout.layers() == len(expected)
    for tag, region in expected.items():
        placed = kdb.Region(
            [
                item.shape().polygon.transformed(item.itrans())
                for item in top.begin_shapes_rec(layout.find_layer(*tag))
            ]
        )
        assert (placed ^ region).is_empty()


def check_pcell(folder, request):
    request("new", cell="TOP", dbu_nm=1)
    request("ring_pcell", cell="TOP", center=[-20000, 0], parameters=RING)
    original = request("instance", cell="TOP", element=0)
    assert original["pcell"] == RING
    assert len(request("undo")["cells"]) == 1
    single = save_copies(folder, request, "single", request("redo"))
    name = original["target"]
    request("place", cell="TOP", target=name, origin=[20000, 0], angle=90, mirror=True)
    assert request("instance", cell="TOP", element=1)["pcell"] == RING
    # Reconfiguring only the mirrored placement must fork its definition.
    request("ring_pcell", cell="TOP", element=1, center=[23000, 500], parameters=TUNED)
    fork = request("instance", cell="TOP", element=1)
    assert fork["target"] != name and fork["pcell"] == TUNED
    assert request("instance", cell="TOP", element=0) == original
    first = name, kdb.Trans(-20000, 0), RING
    second = fork["target"], kdb.Trans(1, True, 23000, 500), TUNED
    shared = request("undo")
    for path in save_copies(folder, request, "shared", shared):
        verify_rings(path, [first, (name, kdb.Trans(1, True, 20000, 0), RING)])
    copies = save_copies(folder, request, "forked", request("redo"))
    for path in copies:
        verify_rings(path, [first, second])
        content = path.read_bytes()
        request("open", path=str(path))
        # Placement order can change on disk.
        refs = [request("instance", cell="TOP", element=i) for i in range(2)]
        assert original in refs
        index = refs.index(fork)
        selected = {"cell": "TOP", "element": index, "center": fork["origin"]}
        # A surviving marker alone must not authorize overwriting hand edits.
        request("translate", cell=fork["target"], elements=[0], dx=1, dy=0)
        assert request("instance", cell="TOP", element=index)["pcell"] is None
        request("ring_pcell", **selected, parameters=RING, error="invalid_edit")
        request("undo")
        # An unshared definition stays in place, even after re-opening.
        revised = TUNED | {"gap": 300}
        changed = request("ring_pcell", **selected, parameters=revised)
        assert request("instance", cell="TOP", element=index) == (
            fork | {"pcell": revised}
        )
        for updated in save_copies(
            folder, request, f"retuned-{path.suffix[1:]}", changed
        ):
            verify_rings(updated, [first, (fork["target"], second[1], revised)])
        assert path.read_bytes() == content

    for path in single:
        verify_rings(path, [first])
        check_external_pcell(request, path, original)


def check_external_pcell(request, path, original):
    # KLayout can reorder vertices and stores printable OASIS property values
    # with a different type. Only intact geometry is safe to reconfigure.
    layout = kdb.Layout()
    layout.read(str(path))
    external = path.with_name(f"klayout-{path.name}")
    options = kdb.SaveLayoutOptions()
    options.set_format_from_filename(str(external))
    options.oasis_write_std_properties = False
    layout.write(str(external), options)
    request("open", path=str(external))
    assert request("instance", cell="TOP", element=0) == original, external
    revised = RING | {"gap": 330}
    changed = request(
        "ring_pcell",
        cell="TOP",
        element=0,
        center=original["origin"],
        parameters=revised,
    )
    for saved in save_copies(
        path.parent, request, f"external-{path.suffix[1:]}", changed
    ):
        verify_rings(
            saved, [(original["target"], kdb.Trans(*original["origin"]), revised)]
        )
