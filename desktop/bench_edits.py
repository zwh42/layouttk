"""Measure Q edits with the same stored polygon count in flat and hierarchical chips.

Run with the current wheel installed. Includes the JSON request and full metadata
response. Excludes the subsequent viewport repaint. No GDS or OASIS downloads.
"""

import argparse
import json
from pathlib import Path
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter

from bench import ENGINE, finish
from layouttk import Layout


def fixture(dest, groups, per_group, flat, isolated):
    db = Layout("EDIT_CHIP", dbu_nm=1)
    db.add_cell("TOP")
    for i in range(groups):
        name = "TOP" if flat else f"CELL_{i:04d}"
        if not flat:
            db.add_cell(name)
            if isolated and i == 0:
                db.add_reference("TOP", name, (0, 0), columns=2, column_step=(0, -2000))
            else:
                db.add_reference("TOP", name, (i * 5000, 0))
        for j in range(per_group):
            x = j % 100 * 40 + (i * 5000 if flat else 0)
            y = j // 100 * 50
            db.add_polygon(name, (7, 0), [(x, y), (x + 30, y), (x + 30, y + 40), (x, y + 40)])
    db.write(dest)


def measure(engine, path, groups, per_group, flat, rounds, isolated):
    fixture(path, groups, per_group, flat, isolated)
    size = path.stat().st_size
    serial = rev = 0

    def request(op, **fields):
        nonlocal serial
        serial += 1
        child.stdin.write(json.dumps(dict(op=op, id=serial, **fields)) + "\n")
        child.stdin.flush()
        reply = json.loads(child.stdout.readline())
        if reply["id"] != serial or not reply["ok"]:
            raise RuntimeError(reply)
        return reply["report"]

    def change(op, **fields):
        nonlocal rev
        start = perf_counter()
        report = request(op, revision=rev, **fields)
        elapsed = (perf_counter() - start) * 1000
        rev += 1
        assert report["revision"] == rev
        return elapsed, report

    start = perf_counter()
    with subprocess.Popen([engine], text=True, encoding="utf-8", stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as child:
        metadata = request("open", path=str(path))
        opened = (perf_counter() - start) * 1000
        assert metadata["top_cells"] == ["TOP"]
        where = dict(cell="TOP" if flat else "CELL_0000", element=0)
        current = request("polygon_info", **where)
        ring = current["points"]
        moved = [p[:] for p in ring]
        moved[2][0] += 4
        edits, undos = [], []
        dy = -2000 if isolated else 0
        window = [31, dy + 1, 36, dy + 39]
        placed = [[x, y + dy] for x, y in moved]
        scope = dict(confirm_shared=not flat)
        if isolated:
            pick = request("frame", cell="TOP", window=[1, dy + 1, 28, dy + 39], dbu_per_pixel=0.1)
            assert not pick["truncated"] and len(pick["items"]) == 1
            scope = dict(occurrence=pick["items"][0]["occurrence"])
        for _ in range(rounds):
            timing, edited = change("edit_polygon", **scope, change=dict(
                **where, action="replace", layer=[7, 0], expected=ring, points=moved))
            edits.append(timing)
            if isolated:
                assert edited["instance"]["split_groups"] == 1
                assert len(edited["instance"]["created_cells"]) == 1
                assert request("polygon_info", **where)["points"] == ring
                assert not request("frame", cell="TOP", window=[31, 1, 36, 39], dbu_per_pixel=0.1)["items"]
            assert request("polygon_info", cell=edited["focus_cell"], element=0)["points"] == moved
            frame = request("frame", cell="TOP", window=window, dbu_per_pixel=0.1)
            assert not frame["truncated"] and any(s["points"] == placed for s in frame["items"])
            timing, report = change("undo")
            assert not report["modified"] and not report["can_undo"] and report["can_redo"]
            assert request("polygon_info", **where)["points"] == ring
            assert not request("frame", cell="TOP", window=window, dbu_per_pixel=0.1)["items"]
            undos.append(timing)
        same = request("compare", path=str(path), cell="TOP")
        assert same["stored_equal"] and same["geometry_equal"]
        peak = finish(child)
    return dict(format=path.suffix[1:], flat=flat, isolated=isolated, polygons=groups*per_group, cells=len(metadata["cells"]),
                rounds=rounds, size_bytes=size, open_ms=round(opened, 3),
                edit_p50_ms=round(median(edits), 3), undo_p50_ms=round(median(undos), 3),
                worker_peak_mib=peak, stored_equal=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine", type=Path, default=ENGINE)
    p.add_argument("--groups", type=int, default=128)
    p.add_argument("--per-group", type=int, default=2048)
    p.add_argument("--rounds", type=int, default=9)
    p.add_argument("--isolate", action="store_true", help="measure Only Here on one member of a two-placement array")
    p.add_argument("--format", choices=["gds", "oas", "both"], default="both")
    args = p.parse_args()
    if min(args.groups, args.per_group, args.rounds) < 1:
        p.error("all counts must be positive")
    with TemporaryDirectory() as tmp:
        for ext in (["gds", "oas"] if args.format == "both" else [args.format]):
            for flat in ((False,) if args.isolate else (False, True)):
                result = measure(args.engine.resolve(), Path(tmp).resolve() / ("chip." + ext),
                                 args.groups, args.per_group, flat, args.rounds, args.isolate)
                print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
