"""Validate one or more extracted examples/precision packs using only KLayout."""

import argparse
import hashlib
import json
import math
from pathlib import Path

import klayout.db as kdb
from verify_workbench import MAGIC, disk, require

CHILD = "LTK_RING_1"
BANK = [[x, y] for y in (0, 16000) for x in (0, 20000, 40000)]
METADATA = {
    "top": "TOP",
    "dbu_nm": 1,
    "child": CHILD,
    "ring": {"radius": 5000, "width": 500, "gap": 200, "length": 16000},
    "ring_bank": {"layer": [1, 0], "centers": BANK, "mirror_row_y": 16000},
    "alignment": {
        "path": [[-15000, -5700], [-11000, -5700]],
        "snap_midpoint": [-10000, -5700],
        "drc": {
            "layer": [10, 0],
            "grid": 0,
            "min_width": 0,
            "min_space": 100,
            "min_area": 200000,
        },
        "expected_actual": {"area": 160000, "space": 60},
    },
}
# Each layer has this many direct TOP records and this total placed area in DBU².
LAYERS = {
    "ring_bank": {1: (8, 216021540), 2: (40, 94801136)},
    "alignment": {1: (7, 43871606), 2: (20, 47400568), 10: (1, 23866850)},
}


def check_instances(path, layout, top):
    placements = []
    for instance in top.each_inst():
        transform = instance.cplx_trans
        require(
            instance.cell.name == CHILD and not instance.is_regular_array(),
            f"{path}: expected direct ring placement",
        )
        require(
            transform.angle == 0 and transform.mag == 1, f"{path}: unexpected transform"
        )
        placements.append((transform.disp.x, transform.disp.y, transform.is_mirror()))
    centers = BANK if path.stem == "ring_bank" else [[0, 0]]
    require(
        sorted(placements) == sorted((x, y, y == 16000) for x, y in centers),
        f"{path}: wrong placement or mirror",
    )

    child = layout.cell(CHILD)
    layer = 1 if path.stem == "ring_bank" else 10
    shapes = list(child.shapes(layout.find_layer(layer, 0)).each())
    require(
        sum(child.shapes(i).size() for i in layout.layer_indices()) == len(shapes) == 5,
        f"{path}: wrong child records",
    )
    marker = f"layouttk:ring:1:{layer}:0:5000:500:200:16000"
    marked = [
        (s.bbox(), s.property(126)) for s in shapes if s.property(126) is not None
    ]
    require(
        marked == [(kdb.Box(0, 0, 5250, 5250), marker)],
        f"{path}: wrong PCell identity or marker owner",
    )

    # Compare complete material independently of the property on one quadrant.
    actual = kdb.Region()
    for shape in shapes:
        require(
            shape.is_polygon() or shape.is_box(), f"{path}: expected filled ring pieces"
        )
        actual.insert(shape.polygon)
    expected = disk(5250) - disk(4750)
    expected.insert(kdb.Box(-8000, -5950, 8000, -5450))
    require((actual ^ expected).is_empty(), f"{path}: wrong ring or bus")


def check_alignment(path, direct, placed):
    paths = [s.path for s in direct.each() if s.is_path()]
    spine = [kdb.Point(-15000, -5700), kdb.Point(-11000, -5700)]
    require(paths == [kdb.Path(spine, 500)], f"{path}: wrong editable path")
    target = kdb.Box(-10000, -5950, -8000, -5450)
    require(
        any(
            s.bbox() == target and s.polygon.area() == target.area()
            for s in direct.each()
        ),
        f"{path}: missing rectangle midpoint",
    )
    gap = kdb.Region(kdb.Box(-11000, -5950, -10000, -5450))
    require((placed[1] & gap).is_empty(), f"{path}: snap gap has been closed")

    square = kdb.Box(8060, -5900, 8460, -5500)
    small = [(p.bbox(), p.area()) for p in placed[10].each() if p.area() < 200000]
    require(small == [(square, 160000)], f"{path}: wrong small-area marker")
    distances = [e.distance() for e in placed[10].merged().space_check(100).each()]
    require(distances == [60], f"{path}: expected 60 DBU clearance to placed bus")


def read(path):
    layout = kdb.Layout()
    layout.read(str(path))
    require(
        math.isclose(layout.dbu, 0.001, abs_tol=1e-14, rel_tol=0),
        f"{path}: expected 1 nm DBU",
    )
    top = layout.top_cell()
    require(
        layout.cells() == 2 and top.name == "TOP", f"{path}: expected TOP and one child"
    )
    expected = LAYERS[path.stem]
    layers = {
        (layout.get_info(i).layer, layout.get_info(i).datatype): i
        for i in layout.layer_indices()
    }
    require(
        layers.keys() == {(number, 0) for number in expected}, f"{path}: wrong layers"
    )
    check_instances(path, layout, top)
    placed = {}
    for number, (count, area) in expected.items():
        index = layers[number, 0]
        require(
            top.shapes(index).size() == count,
            f"{path}: wrong TOP shape count on {number}/0",
        )
        region = kdb.Region(top.begin_shapes_rec(index))
        require(
            region.area() == area and sum(p.area2() for p in region.each()) == 2 * area,
            f"{path}: wrong placed area on {number}/0",
        )
        placed[number] = region
    if path.stem == "alignment":
        check_alignment(path, top.shapes(layers[1, 0]), placed)
    else:
        for y in (-5700, 21700):
            channel = kdb.Region(kdb.Box(-8000, y - 250, 48000, y + 250))
            require(
                (channel - placed[1]).is_empty(), f"{path}: interrupted bus at Y={y}"
            )
    return placed


def verify(folder):
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    digests = manifest.pop("sha256")
    require(manifest == METADATA, f"{folder}: incorrect exercise parameters")
    files = {f"{name}.{ext}" for name in LAYERS for ext in MAGIC}
    require(set(digests) == files, f"{folder}: wrong manifest files")
    require(
        {p.name for p in folder.iterdir()} == files | {"README.md", "manifest.json"},
        f"{folder}: unexpected contents",
    )
    baseline = {}
    for filename in sorted(files):
        path = folder / filename
        data = path.read_bytes()
        require(data.startswith(MAGIC[path.suffix[1:]]), f"{path}: wrong format")
        require(
            hashlib.sha256(data).hexdigest() == digests[filename],
            f"{path}: SHA-256 mismatch",
        )
        layers = read(path)
        first = baseline.setdefault(path.stem, layers)
        for layer, found in layers.items():
            require(
                (first[layer] ^ found).is_empty(),
                f"{path}: GDSII/OASIS mismatch on {layer}/0",
            )
    print(
        f"PASS {folder} | 4 layouts, 6 shared placements, PCell property, snap midpoint, area 160000, spacing 60"
    )
    return digests


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directories", nargs="+", type=Path)
    args = parser.parse_args()
    try:
        reference = verify(args.directories[0])
        for directory in args.directories[1:]:
            require(verify(directory) == reference, f"{directory}: layout bytes differ")
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"FAIL {error}") from error
