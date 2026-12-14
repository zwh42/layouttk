"""POSIX benchmark for repeated windows on non-array material.

Run with a release wheel and klayout installed. Each phase is a fresh process.
The filesystem cache is not flushed. RSS includes Python and the loaded extension.
"""

import argparse
import json
from pathlib import Path
import resource
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter


def generate(path, count, interleaved):
    import klayout.db as db

    if interleaved:
        # KLayout can spatially reorder shapes on write. Use a record-order writer
        # for this adversarial workload and retain KLayout as the independent reader.
        from layouttk import Layout

        layout = Layout()
        layout.add_cell("TOP")
        for k in range(count):
            i = count - 1 - k // 2 if k % 2 else k // 2
            x, y = i * 20, (i * 37) % 101
            layout.add_polygon(
                "TOP", (1, 0), [(x, y), (x + 10, y), (x + 10, y + 8), (x, y + 8)]
            )
        layout.write(path)
        return

    layout = db.Layout()
    shapes = layout.create_cell("TOP").shapes(layout.layer(1, 0))
    for i in range(count):
        x, y = i * 20, (i * 37) % 101
        shapes.insert(db.Box(x, y, x + 10, y + 8))
    options = db.SaveLayoutOptions()
    options.set_format_from_filename(str(path))
    options.oasis_compression_level = 0
    layout.write(str(path), options)


def measure(path, count, queries, phase):
    from layouttk import ClipIndex, Layout

    cache = path.with_suffix(".lti")
    start = perf_counter()
    index = None if phase == "direct" else ClipIndex(path, cache)
    opened = perf_counter()
    if index is not None:
        assert index.reused == (phase == "reopen")
    blocks = 0
    for j in range(queries):
        first = (count - 100) * j // (queries - 1)
        x = first * 20
        windows = [((x, -10), (x + 2000, 120))]
        if index is None:
            tile = Layout.clip_file(path, "TOP", windows)
        else:
            tile, read = index.clip("TOP", windows)
            blocks += read
        tile.write(path.parent / f"{phase}-{j}.oas")
    elapsed = perf_counter() - start
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(
        json.dumps(
            dict(
                phase=phase,
                seconds=elapsed,
                open_seconds=opened - start,
                peak_rss_bytes=peak if sys.platform == "darwin" else peak * 1024,
                blocks_read=blocks if index is not None else None,
                blocks=index.blocks if index is not None else None,
                index_bytes=cache.stat().st_size if index is not None else None,
            )
        )
    )


def verify(root, count, queries):
    import klayout.db as db

    for j in range(queries):
        first = (count - 100) * j // (queries - 1)
        expected = db.Region()
        for i in range(first, first + 100):
            x, y = i * 20, (i * 37) % 101
            expected.insert(db.Box(x, y, x + 10, y + 8))
        for phase in ("direct", "build", "reopen"):
            layout = db.Layout()
            layout.read(str(root / f"{phase}-{j}.oas"))
            actual = db.Region(
                layout.cell("WIN_1").begin_shapes_rec(layout.layer(1, 0))
            )
            assert actual.count() == 100 and (actual ^ expected).is_empty()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", type=int, default=1_000_000)
    parser.add_argument("--queries", type=int, default=8)
    parser.add_argument("--format", choices=("gds", "oas"), default="gds")
    parser.add_argument(
        "--interleaved", action="store_true", help="alternate left and right records"
    )
    parser.add_argument("--worker", nargs=2, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not 100 <= args.records <= 100_000_000 or args.queries < 2:
        parser.error("expected 100..100000000 records and at least two queries")
    if args.worker:
        path, phase = args.worker
        if phase == "generate":
            generate(Path(path), args.records, args.interleaved)
        else:
            measure(Path(path), args.records, args.queries, phase)
        return
    with TemporaryDirectory() as work:
        path = Path(work) / f"mask.{args.format}"
        base = [
            sys.executable,
            __file__,
            "--records",
            str(args.records),
            "--queries",
            str(args.queries),
            *(["--interleaved"] if args.interleaved else []),
            "--worker",
            str(path),
        ]
        subprocess.run([*base, "generate"], check=True)
        results = [
            json.loads(subprocess.check_output([*base, phase]))
            for phase in ("direct", "build", "reopen")
        ]
        verify(path.parent, args.records, args.queries)
        print(
            json.dumps(
                dict(
                    format=args.format,
                    records=args.records,
                    interleaved=args.interleaved,
                    queries=args.queries,
                    input_bytes=path.stat().st_size,
                    klayout_xor_empty=True,
                    results=results,
                ),
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
