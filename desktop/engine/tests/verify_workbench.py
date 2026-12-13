"""Check extracted examples/workbench directories independently with KLayout."""

import argparse
import hashlib
import json
import math
from pathlib import Path

import klayout.db as kdb

MAGIC = {"gds": b"\x00\x06\x00\x02", "oas": b"%SEMI-OASIS\r\n"}


def require(condition, why):
    if not condition:
        raise ValueError(why)


def disk(radius):
    # Build complete disks, independently of the engine's four quadrant seams.
    # The maximum chord error before rounding is 0.25 DBU.
    count = 4 * math.ceil(math.pi / (4 * math.acos(1 - 0.25 / radius)))
    points = []
    for i in range(count):
        angle = math.tau * i / count
        points.append(
            kdb.Point(round(radius * math.cos(angle)), round(radius * math.sin(angle)))
        )
    return kdb.Region(kdb.Polygon(points))


def references():
    annulus = disk(5250) - disk(4750)
    rings = kdb.Region()
    for x in (0, 20000, 40000):
        for y, bottom in ((0, -5950), (16000, 21450)):
            rings += annulus.moved(x, y)
            rings.insert(kdb.Box(x - 8000, bottom, x + 8000, bottom + 500))
    bars = kdb.Region(kdb.Box(0, 0, 9000, 1200))
    bars += bars.moved(0, 2400)
    slots = kdb.Region(kdb.Box(2000, -400, 2500, 4000))
    slots += slots.moved(4500, 0)
    practice = kdb.Region()
    for left, right in [(0, 80), (3000, 3800), (3860, 4660), (7003, 8000)]:
        practice.insert(kdb.Box(left, -3000, right, -1500))
    return {
        "rings": {(1, 0): (30, rings)},
        "masks": {
            (1, 0): (2, bars),
            (2, 0): (2, slots),
            (3, 0): (6, bars - slots),
            (10, 0): (4, practice),
        },
    }


def check_issues(region, path):
    require(
        [e.distance() for e in region.width_check(100).each()] == [80], f"{path}: width"
    )
    require(
        [e.distance() for e in region.space_check(100).each()] == [60],
        f"{path}: spacing",
    )
    # KLayout reports the two corner points. The engine reports one affected record.
    points = {
        (e.bbox().left, e.bbox().bottom) for e in region.grid_check(10, 10).each()
    }
    require(points == {(7003, -3000), (7003, -1500)}, f"{path}: off-grid vertices")


def check_layout(path, expected):
    layout = kdb.Layout()
    layout.read(str(path))
    require(
        math.isclose(layout.dbu, 0.001, rel_tol=0, abs_tol=1e-14),
        f"{path}: expected 1 nm DBU",
    )
    require(
        layout.cells() == 1 and layout.top_cell().name == "TOP", f"{path}: expected TOP"
    )
    top = layout.top_cell()
    require(not any(True for _ in top.each_inst()), f"{path}: unexpected instances")
    require(len(layout.layer_indices()) == len(expected), f"{path}: wrong layer count")
    for tag, (count, target) in expected.items():
        index = layout.find_layer(*tag)
        require(index is not None, f"{path}: missing layer {tag}")
        shapes = top.shapes(index)
        require(shapes.size() == count, f"{path}: wrong record count on {tag}")
        # Half-DBU² quadrant areas must not be truncated before summing.
        area2 = 0
        for shape in shapes.each():
            require(
                shape.is_box() or shape.is_polygon(),
                f"{path}: unexpected shape on {tag}",
            )
            area2 += shape.polygon.area2()
        region = kdb.Region(shapes)
        require(area2 == target.area() * 2, f"{path}: wrong raw area on {tag}")
        require((region ^ target).is_empty(), f"{path}: geometry differs on {tag}")
        if tag == (10, 0):
            check_issues(region, path)


def verify(folder, expected):
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    files = {f"{name}.{ext}" for name in expected for ext in MAGIC}
    require(
        {p.name for p in folder.iterdir()} == files | {"README.md", "manifest.json"},
        f"{folder}: unexpected contents",
    )
    digests = manifest.pop("sha256")
    metadata = {
        "top": "TOP",
        "dbu_nm": 1,
        "rings": {
            "ring": {
                "layer": [1, 0],
                "center": [0, 0],
                "radius": 5000,
                "width": 500,
                "gap": 200,
                "length": 16000,
            },
            "array": {"columns": 3, "rows": 2, "dx": 20000, "dy": 16000},
            "top_row": {"operation": "flip_y", "pivot": [20000, 16000]},
            "records": 30,
            "expected_area_dbu2": expected["rings"][1, 0][1].area(),
        },
        "masks": {
            "layer_boolean": {
                "left": [1, 0],
                "right": [2, 0],
                "operation": "difference",
                "layer": [3, 0],
            },
            "expected_area_dbu2": expected["masks"][3, 0][1].area(),
            "inspect_rules": {
                "layer": [10, 0],
                "grid": 10,
                "min_width": 100,
                "min_space": 100,
            },
            "expected_issue_actual_dbu": {"width": 80, "space": 60, "off_grid": 3},
        },
    }
    require(manifest == metadata, f"{folder}: incorrect example parameters")
    require(set(digests) == files, f"{folder}: wrong digest list")
    for filename in sorted(files):
        path = folder / filename
        data = path.read_bytes()
        require(data.startswith(MAGIC[path.suffix[1:]]), f"{path}: wrong format")
        require(
            hashlib.sha256(data).hexdigest() == digests[filename],
            f"{path}: SHA-256 mismatch",
        )
        check_layout(path, expected[path.stem])
    print(
        f"PASS {folder} | 4 layouts, 6 rings, 19.2 um^2 difference, width 80 / space 60 / off-grid 3 nm"
    )
    return digests


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directories", nargs="+", type=Path)
    args = parser.parse_args()
    try:
        reference = references()
        baseline = verify(args.directories[0], reference)
        for directory in args.directories[1:]:
            require(
                verify(directory, reference) == baseline,
                f"{directory}: inconsistent manifests or layout bytes",
            )
    except (OSError, KeyError, RuntimeError, TypeError, ValueError) as error:
        raise SystemExit(f"FAIL {error}") from error
