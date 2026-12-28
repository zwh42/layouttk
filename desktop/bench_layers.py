"""Benchmark a layer scan and a read-only view of a large flat GDSII file.

Run with NumPy and the current wheel. The default 4096 rows generate 1 GiB
of distinct boundary records, plus the header and trailer, in a private folder.
"""

import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from xml.etree import ElementTree as ET

import numpy as np

from bench import ENGINE, Layer, Layout, Region, finish


def fixture(path, rows):
    # Write a small valid stream, then repeat only the single BOUNDARY record
    # in 256 KiB rows. Each 8 × 8 rectangle has unique integer coordinates.
    model = Layout("REVIEW", dbu_nm=1)
    model.add_cell("TOP").add_region(Region.box((0, 0), (8, 8)), layer=Layer(2, 0))
    seed = path.with_name("seed.gds")
    model.write(seed)
    data = seed.read_bytes()
    seed.unlink()
    start = data.index(bytes.fromhex("0004080000060d02000200060e020000002c1003"))
    assert data[start + 60:] == bytes.fromhex("000411000004070000040400")
    strip = np.tile(np.frombuffer(data[start:start+64], dtype=np.uint8), (4096, 1))
    strip[::1024, 9] = 67  # keep four records per row
    coords = strip[:, 20:60].view(">i4")
    coords[:, ::2] += (np.arange(4096, dtype=np.int32) * 16)[:, None]
    with path.open("xb") as stream:
        stream.write(data[:start])
        for _ in range(rows):
            stream.write(strip)
            coords[:, 1::2] += 16
        stream.write(data[start + 64:])


# Independent readback uses only 67/0 so the reference also fits small hosts.
def check_clip(path, svg, rows):
    import klayout.db as kdb
    import re

    mapping = kdb.LayerMap()
    mapping.map("67/0", 0)
    options = kdb.LoadLayoutOptions()
    options.set_layer_map(mapping, False)
    db = kdb.Layout()
    db.read(str(path), options)
    assert db.layers() == 1
    expected = kdb.Region(db.top_cell().begin_shapes_rec(db.find_layer(67, 0)))
    assert expected.count() == rows * 4
    root = ET.parse(svg).getroot()
    height = int(root.attrib["viewBox"].split()[-1])
    check = kdb.Region()
    assert [g.get("data-layer") for g in root if "data-layer" in g.attrib] == ["67-0"]
    for item in root.iter("{http://www.w3.org/2000/svg}path"):
        points = re.findall(r"([0-9]+),([0-9]+)", item.attrib["d"])
        check.insert(kdb.Polygon([kdb.Point(int(x), height-int(y)) for x, y in points]))
    assert check.count() == rows * 4 and (expected ^ check).is_empty()


def benchmark(path, rows, label):
    svg = path.with_suffix(f".{label}.svg")
    bounds = [0, 0, 65536, rows * 16]
    serial = 0

    def request(op, **fields):
        nonlocal serial
        serial += 1
        worker.stdin.write(json.dumps(dict(id=serial, op=op, **fields)) + "\n")
        worker.stdin.flush()
        reply = json.loads(worker.stdout.readline())
        if reply["id"] != serial or not reply["ok"]:
            raise RuntimeError(reply)
        return reply["report"]

    start = perf_counter()
    with subprocess.Popen([ENGINE], stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8") as worker:
        scan = request("scan_layers", path=str(path))
        scanned = perf_counter()
        assert [(r["number"], r["shapes"]) for r in scan["layers"]] == [(2, 4092 * rows), (67, 4 * rows)]
        meta = request("open_layers", path=str(path), layers=[[67, 0]], stamp=scan["stamp"])
        opened = perf_counter()
        assert meta["read_only"] and len(meta["layers"]) == 1
        frame = request("frame", cell="TOP", window=[0, 0, 100, 256], dbu_per_pixel=1.0)
        viewed = perf_counter()
        assert not frame["truncated"] and len(frame["items"]) == min(16, rows)
        out = request("export_svg", path=str(svg), cell="TOP", window=bounds, layers=[[67, 0]])
        written = perf_counter()
        assert out["paths"] == rows * 4
        peak = finish(worker)
    check_clip(path, svg, rows)
    svg.unlink()
    return dict(run=label, file_bytes=path.stat().st_size, stored_shapes=rows * 4096,
                selected=out["paths"], peak_mib=peak, scan_s=round(scanned - start, 4),
                read_s=round(opened - scanned, 4), detail_ms=round((viewed - opened)*1000, 3),
                export_ms=round((written - viewed)*1000, 3), klayout_xor_dbu2=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=4096)
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()
    if not 1 <= args.rows <= 25000 or args.runs < 1:
        parser.error("use 1..25000 rows and a positive number of runs")
    with TemporaryDirectory() as temp:
        path = Path(temp).resolve() / "flat.gds"
        fixture(path, args.rows)
        for run in range(1, args.runs+1):
            print(json.dumps(benchmark(path, args.rows, run)), flush=True)
