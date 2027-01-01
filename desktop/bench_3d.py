"""Measure the desktop 3D wire format and optionally the actual Metal draw path.

Run after a release engine build, with a current layouttk wheel installed.
All files, including the optional Swift test executable, go in a private
temporary directory. No browser, interactive window or screen capture is used.
"""

import argparse
import json
import os
from pathlib import Path
from platform import machine
from statistics import median
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

from layouttk import Layout

from bench import ENGINE, finish

HERE = Path(__file__).resolve().parent


def fixture(path):
    layout = Layout("CONTACTS", dbu_nm=1)
    tile = layout.add_cell("TILE")
    tile.add_polygon([(0, 0), (0, 8), (10, 8), (10, 0)], layer=(7, 1))
    layout.add_cell("TOP").add_reference(
        tile, origin=(40, -55), columns=1000, rows=100, column_step=(20, 0), row_step=(0, 20)
    )
    layout.write(path)


def measure(path, runs):
    worker = subprocess.Popen([ENGINE], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    times = []
    window = [40, -55, 20030, 1933]
    try:
        for idx in range(runs + 1):
            args = dict(id=idx, op="mesh_3d", cell="TOP", layers=[[7, 1]], window=window)
            if idx == 0:
                args = dict(id=0, op="open", path=str(path))
            start = perf_counter()
            worker.stdin.write(json.dumps(args).encode() + b"\n")
            worker.stdin.flush()
            reply = json.loads(worker.stdout.readline())
            if not reply["ok"] or reply["id"] != idx:
                raise RuntimeError(reply)
            if idx == 0:
                open_ms = (perf_counter() - start) * 1000
                continue
            report = reply["report"]
            assert report["encoding"] == "xy-f32le-v1" and report["byte_length"] == 1_600_000
            data = worker.stdout.read(report["byte_length"])
            times.append(1000 * (perf_counter() - start))
            assert report["triangles"] == 1_200_000 and report["vertices"] == 400_000
            assert report["layers"][0]["boxes"] == 100_000 and report["window"] == window
            # Verify every placed box against the integer array definition,
            # outside the timed section. Float32 can round by a fraction of a DBU.
            if idx == 1:
                coords = {tuple(round(v * 19990) for v in row) for row in struct.iter_unpack("<4f", data)}
                assert coords == {(x, y, x + 10, y + 8) for x in range(0, 20000, 20) for y in range(0, 2000, 20)}
    finally:
        peak = finish(worker)
    print(json.dumps(dict(case="contacts", rectangles=100_000, bytes=len(data),
                          open_ms=round(open_ms, 2), median_mesh_ms=round(median(times), 2),
                          mesh_ms=[round(t, 2) for t in times], worker_peak_mib=peak)), flush=True)


def metal(path):
    mac = HERE / "macos"
    exe = path.parent / "bench-metal"
    sources = [mac / "Sources" / (name + ".swift") for name in ("Language", "Engine", "MetalStack")]
    subprocess.run(["swiftc", "-swift-version", "6", "-warnings-as-errors", "-O",
                    "-target", f"{machine()}-apple-macosx15.0", *sources,
                    mac / "Tests" / "StackBenchmark.swift", "-o", exe], check=True)
    subprocess.run([exe, ENGINE, mac / "Resources", path,
                    HERE.parent / "tests/fixtures/public_layouts/openebl-mzi.oas"], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metal", action="store_true", help="time offscreen Metal rendering on macOS")
    parser.add_argument("--runs", type=int, default=5)
    args = parser.parse_args()
    if args.metal and sys.platform != "darwin":
        parser.error("--metal requires macOS")
    if not 1 <= args.runs <= 100:
        parser.error("--runs must be between 1 and 100")
    with TemporaryDirectory() as directory:
        path = Path(os.path.abspath(directory)) / "contacts.oas"
        fixture(path)
        measure(path, args.runs)
        if args.metal:
            metal(path)


if __name__ == "__main__":
    main()
