"""Independent KLayout geometry oracle for the layouttk SVG writer. No host layout data."""

import json
import random
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

import klayout.db as k
import pytest

import layouttk as lt

PAIRS = [(10, 0), (10, 1), (27, 8)]
SEED = 184276
SVG = "{http://www.w3.org/2000/svg}"


def fixture():
    db = k.Layout()
    db.dbu = 0.0005
    top, sub, device = [db.create_cell(n) for n in ("TOP", "ROW", "DEVICE")]
    metal, gate, trace = [db.layer(*p) for p in PAIRS]
    dark = db.layer(23, 0)
    ring = k.Polygon(k.Box(-81, -60, 85, 68))
    ring.insert_hole(k.Box(-40, -28, 51, 43))
    device.shapes(metal).insert(ring)
    device.shapes(gate).insert(
        k.Polygon(
            [
                k.Point(x, y)
                for x, y in [
                    (10, 0),
                    (10, 86),
                    (27, 86),
                    (27, 29),
                    (48, 29),
                    (48, 86),
                    (72, 86),
                    (72, 0),
                ]
            ]
        )
    )
    device.shapes(trace).insert(k.Path([k.Point(-92, 83), k.Point(-92, -73), k.Point(75, -73)], 8))
    device.shapes(dark).insert(k.Box(-777, -777, 777, 777))
    for i in range(4):
        sub.insert(k.CellInstArray(device.cell_index(), k.Trans(i, bool(i % 2), i * 231, 0)))
    for i in range(2):
        top.insert(
            k.CellInstArray(
                sub.cell_index(),
                k.Trans(2 * i, bool(i), 0, i * 276),
                k.Vector(1080, 9),
                k.Vector(15, 683),
                4,
                3,
            )
        )
    return db


def parse(file, box):
    doc = ET.parse(file).getroot()
    x0, y0, x1, y1 = box
    assert doc.get("data-window-dbu") == " ".join(map(str, box))
    assert doc.get("viewBox") == f"0 0 {x1 - x0} {y1 - y0}"
    assert abs(float(doc.get("data-dbu-nm")) - 0.5) < 1e-8
    seen = {p: k.Region() for p in PAIRS}
    for layer in doc.findall(SVG + "g"):
        pair = tuple(map(int, layer.get("data-layer").split("-")))
        assert pair in PAIRS, pair
        for path in layer.findall(SVG + "path"):
            # Recombine the exterior and hole contours of each separate
            # rectilinear path. Different placements on a layer can overlap.
            piece = k.Region()
            for contour in path.get("d").strip("Z").split("Z"):
                pts = [
                    k.Point(int(x) + x0, y1 - int(y))
                    for x, y in re.findall(r"[ML](-?\d+),(-?\d+)", contour)
                ]
                assert len(pts) >= 3
                assert all(x0 <= p.x <= x1 and y0 <= p.y <= y1 for p in pts)
                piece ^= k.Region(k.Polygon(pts))
            seen[pair] += piece
    return seen


def run(folder, ext):
    path = folder / f"input.{ext}"
    fixture().write(str(path))
    db = k.Layout()
    db.read(str(path))
    top = db.cell("TOP")
    full = lt.SvgClipIndex(lt.Layout.read(path))
    selected = lt.SvgClipIndex.from_file(path, layers=PAIRS)
    original = {p: k.Region(top.begin_shapes_rec(db.layer(*p))).merged() for p in PAIRS}
    assert all(len(r) > 0 for r in original.values())
    rng = random.Random(SEED)
    cases = [
        (-2000, -2000, 5000, 3100),
        (-82, -61, 86, 69),
        (-81, -60, 85, 68),
        (-41, -29, 52, 44),
        (27, 31, 48, 200),
        (-2200, -2100, -2180, -2090),
        (-40, -28, 51, 43),
        (0, -113, 1, 112),
    ]
    for _ in range(248):
        x, y = rng.randint(-950, 3880), rng.randint(-180, 1760)
        cases.append((x, y, x + rng.randint(1, 739), y + rng.randint(1, 415)))
    out = folder / "drawing.svg"
    partial = folder / "selected.svg"
    empty = paths = vertices = comparisons = 0
    for i, bounds in enumerate(cases):
        box = k.Region(k.Box(*bounds))
        expected = {p: region & box for p, region in original.items()}
        options = dict(cell="TOP", window=(bounds[:2], bounds[2:]), layers=PAIRS, labels=False)
        if not any(r.area() for r in expected.values()):
            for index, target in [(full, out), (selected, partial)]:
                try:
                    lt.write_svg_clip(index, target, **options)
                    raise AssertionError(("Expected empty material", bounds))
                except ValueError as e:
                    assert "no visible geometry" in str(e), e
                    assert not target.exists()
            empty += 1
            continue
        report = lt.write_svg_clip(full, out, **options)
        assert report == lt.write_svg_clip(selected, partial, **options)
        assert out.read_bytes() == partial.read_bytes()
        observed = parse(out, bounds)
        for p in PAIRS:
            delta = observed[p] ^ expected[p]
            assert delta.is_empty(), (ext, i, p, bounds, delta.bbox(), delta.area())
            comparisons += 1
        paths += report["paths"]
        vertices += report["vertices"]
        out.unlink()
        partial.unlink()
    return dict(
        format=ext,
        seed=SEED,
        windows=len(cases),
        empty_rejected=empty,
        byte_equal=len(cases) - empty,
        layer_xor_checks=comparisons,
        xor_area_dbu2=0,
        svg_paths=paths,
        svg_vertices=vertices,
        layouttk=lt.__version__,
        klayout=k.__version__,
    )


@pytest.mark.parametrize("extension", ["gds", "oas"])
def test_svg_against_klayout_windows(tmp_path, extension):
    summary = run(tmp_path, extension)
    assert summary["windows"] == 256
    assert summary["empty_rejected"] == 47
    assert summary["byte_equal"] == 209
    assert summary["layer_xor_checks"] == 627


if __name__ == "__main__":
    with TemporaryDirectory() as work:
        for extension in ("gds", "oas"):
            print(json.dumps(run(Path(work), extension)), flush=True)
