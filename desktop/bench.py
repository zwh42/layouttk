"""Verify and time desktop engine snapshots from the repository root.

    cargo build --locked --release --manifest-path desktop/engine/Cargo.toml
    python desktop/bench.py

Install the layouttk wheel in the Python environment first. Timings include
JSON round trips through the pipes. The first overview includes process start
and open. Neither measurement includes native UI painting or reference clips.
Peak RSS is for the worker alone on macOS and Linux.
"""

import json
import os
import re
import subprocess
import sys
from collections import Counter
from math import ceil
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from xml.etree import ElementTree as ET

from layouttk import Layer, Layout, Region, SvgClipIndex, write_svg_clip

ENGINE = Path(__file__).resolve().parent / "engine/target/release/layouttk-engine"
if os.name == "nt":
    ENGINE = ENGINE.with_suffix(".exe")
LAYER = Layer(12, 0)
SIDE = 10_000


def fixture(path):
    # Same nested arrays as test_hierarchical_clip_prunes_huge_arrays_and_matches_klayout.
    layout = Layout("ARRAY_CHIP", dbu_nm=1)
    leaf = layout.add_cell("CELL")
    leaf.add_region(Region.box((0, 0), (10, 8)), layer=LAYER)
    macro = layout.add_cell("MACRO")
    macro.add_reference(leaf, columns=2, rows=2, column_step=(15, 0), row_step=(0, 12))
    layout.add_cell("TOP").add_reference(
        macro, columns=SIDE, rows=SIDE, column_step=(40, 0), row_step=(0, 30)
    )
    layout.write(path)


def finish(worker):
    worker.stdin.close()
    peak_mib = None
    if sys.platform in ("darwin", "linux"):
        _, status, usage = os.wait4(worker.pid, 0)
        worker.returncode = os.waitstatus_to_exitcode(status)
        peak_mib = round(
            usage.ru_maxrss / (2**20 if sys.platform == "darwin" else 1024), 3
        )
    else:
        worker.wait()
    if worker.returncode:
        raise subprocess.CalledProcessError(worker.returncode, worker.args)
    return peak_mib


def benchmark(path):
    fixture(path)
    # Overlapping windows in the interior. Vary both offsets relative to the grid.
    origins = [(200_005 + i * 19, 150_004 + i * 7) for i in range(64)]
    windows = [((x, y), (x + 200, y + 150)) for x, y in origins]
    clips = Layout.clip_file(
        path, "TOP", windows, layers=[LAYER], placement_limit=32_000
    )
    counts = Counter()
    frames = []
    latencies = []
    svg_times = []
    index = SvgClipIndex(Layout.read(path))

    def request(op, **fields):
        counts[op] += 1
        serial = counts.total()
        worker.stdin.write(json.dumps(dict(id=serial, op=op, **fields)) + "\n")
        worker.stdin.flush()
        reply = json.loads(worker.stdout.readline())
        if reply["id"] != serial or not reply["ok"]:
            raise RuntimeError(reply)
        return reply["report"]

    start = perf_counter()
    with subprocess.Popen(
        [ENGINE], stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8"
    ) as worker:
        info = request("open", path=str(path))
        opened = perf_counter()
        # No further successful reads by path are possible, including the overview.
        path.unlink()
        resume = perf_counter()
        bounds = next(row["bounds"] for row in info["cells"] if row["name"] == "TOP")
        if bounds != [0, 0, (SIDE - 1) * 40 + 25, (SIDE - 1) * 30 + 20]:
            raise RuntimeError(f"Unexpected array bounds {bounds}")
        overview = request("frame", cell="TOP", window=bounds, dbu_per_pixel=500)
        first = (opened - start) + (perf_counter() - resume)
        if overview["truncated"] or not any(
            item["kind"] == "proxy" for item in overview["items"]
        ):
            raise RuntimeError("Expected a complete overview with an array proxy")

        for low, high in windows:
            start = perf_counter()
            frame = request("frame", cell="TOP", window=low + high, dbu_per_pixel=0.25)
            latencies.append((perf_counter() - start) * 1000)
            frames.append(frame)
        for i, (low, high) in enumerate(windows, 1):
            svg = path.with_name(f"{path.suffix[1:]}-{i}.svg")
            start = perf_counter()
            request("export_svg", cell="TOP", path=str(svg), window=low + high, layers=[LAYER])
            svg_times.append((perf_counter() - start) * 1000)
            reference = path.with_name("python.svg")
            write_svg_clip(index, reference, cell="TOP", window=(low, high), layers=[LAYER])
            if svg.read_bytes() != reference.read_bytes():
                raise RuntimeError(f"Python SVG differs at {low}")
            reference.unlink()
            paths = ET.parse(svg).findall(".//{http://www.w3.org/2000/svg}path")
            rings = [[(low[0] + int(x), high[1] - int(y)) for x, y in
                      re.findall(r"[ML](-?\d+),(-?\d+)", item.attrib["d"])] for item in paths]
            if not rings or Region(rings) ^ clips.cell(f"WIN_{i}").region(LAYER):
                raise RuntimeError(f"SVG material mismatch at {low}")
        peak_mib = finish(worker)

    # The worker sends complete outlines. Clip them as the GUI would before XOR.
    for i, (window, frame) in enumerate(zip(windows, frames, strict=True), 1):
        items = frame["items"]
        if frame["truncated"] or any(
            item["kind"] != "polygon" or tuple(item["layer"]) != LAYER for item in items
        ):
            raise RuntimeError(f"Unexpected detail frame at {window}")
        placed = Region([list(map(tuple, item["points"])) for item in items])
        expected = clips.cell(f"WIN_{i}").region(LAYER)
        # Five by five macro periods, each with four 10 x 8 DBU rectangles.
        if (
            expected.area != 5 * 5 * 4 * 10 * 8
            or (placed & Region.box(*window)) ^ expected
        ):
            raise RuntimeError(f"Geometry mismatch at {window}")
    return {
        "format": path.suffix[1:],
        "macro_placements": SIDE**2,
        "engine_open_requests": counts["open"],
        "frames_after_unlink": counts["frame"],
        "windows_verified": len(frames),
        "first_overview_ms": round(first * 1000, 3),
        "detail_p50_ms": round(median(latencies), 3),
        "detail_p95_ms": round(sorted(latencies)[ceil(len(latencies) * 0.95) - 1], 3),
        "svg_clips_verified": counts["export_svg"],
        "svg_p50_ms": round(median(svg_times), 3),
        "svg_p95_ms": round(sorted(svg_times)[ceil(len(svg_times) * 0.95) - 1], 3),
        "worker_peak_mib": peak_mib,
    }


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        for suffix in ("gds", "oas"):
            print(json.dumps(benchmark(Path(directory).resolve() / f"array.{suffix}")))
