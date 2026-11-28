"""Run isolated POSIX benchmark processes; bulk data and builds live in a temporary directory."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request
import zlib


ROOT = Path(__file__).resolve().parents[1]
MIB = 1 << 20
GIB = 1 << 30
PUBLIC_URL = (
    "https://raw.githubusercontent.com/The-OpenROAD-Project/OpenROAD-flow-scripts/"
    "8ba54e723175036fbe1a3541c7a1141cfc4f83b9/flow/platforms/ihp-sg13g2/gds/sg13g2_io.gds"
)
PUBLIC_SHA = "4281a855377b6a1ca46356e9391258dc14e8efc3b8051a65befc0fe9db3c7825"
PATHS_PER_BLOCK = 100

# This helper uses only the public Rust API. In particular, postfilter really loads
# every shape before retaining a layer in place. It never rebuilds through Python.
RUST = r"""
use layouttk::{Layer, ReadOptions};
use std::{collections::BTreeSet, env, path::Path, time::Instant};
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<_> = env::args().collect();
    let mode = &args[1];
    let layer = Layer {
        number: args[3].parse()?,
        datatype: args[4].parse()?,
    };
    let selected = BTreeSet::from([layer]);
    let empty = BTreeSet::new();
    let options = ReadOptions {
        layers: match mode.as_str() {
            "scan" => Some(&empty),
            "filter" | "convert" => Some(&selected),
            "full" | "postfilter" => None,
            _ => panic!("unknown phase"),
        },
        oas_budget_bytes: args[6].parse()?,
    };
    let t = Instant::now();
    let mut layout = options.read(Path::new(&args[2]))?;
    if mode == "postfilter" {
        for cell in &mut layout.cells {
            cell.elements
                .retain(|e| e.layer().is_none_or(|tag| tag == layer));
        }
    }
    if mode == "convert" {
        layouttk::write(&layout, &args[5])?;
    }
    let elapsed = t.elapsed().as_secs_f64();
    let count: usize = layout.cells.iter().map(|c| c.elements.len()).sum();
    if matches!(mode.as_str(), "filter" | "postfilter") {
        layouttk::write(&layout, &args[5])?;
    }
    println!("{elapsed} {} {count}", layout.cells.len());
    Ok(())
}
"""


def sha256(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def uint(value):
    out = bytearray()
    while value >= 128:
        out.append((value & 127) | 128)
        value >>= 7
    out.append(value)
    return bytes(out)


def sint(value):
    return uint((abs(value) << 1) | int(value < 0))


def cblock(data):
    codec = zlib.compressobj(level=0, wbits=-15)
    compressed = codec.compress(data) + codec.flush()
    return b"\x22\x00" + uint(len(data)) + uint(len(compressed)) + compressed


def specimen_blocks():
    # General OASIS deltas, with a monotonic X coordinate and alternating Y.
    # Each 129-vertex path fits GDSII's signed 32-bit grid.
    dx = 1_000_002
    deltas = b"".join(
        uint((dx << 2) | 1) + sint(20_000_001 if i % 2 == 0 else -20_000_001)
        for i in range(128)
    )
    point_list = b"\x04" + uint(128) + deltas
    records = []
    for i in range(PATHS_PER_BLOCK):
        # PATH, all modal fields explicit, flush ends, width 4 DBU.
        records.append(
            b"\x16\xfb\x02\x00\x02\x05" + point_list + sint(-7) + sint(23 + i)
        )
    # Inline property name RUN, two typed values (unsigned 42, ASCII "mask").
    prop = b"\x1c\x24\x03RUN\x08\x2a\x0a\x04mask"
    prefix = b"".join(records[:-1])
    last = records[-1]
    hit = last[:2] + b"\x01" + last[3:]
    return cblock(prefix + hit + prop), cblock(prefix + last + prop)


def synthetic(path, tier, base_bytes):
    header = b"%SEMI-OASIS\r\n\x01\x031.0\x00" + uint(1000) + bytes(13) + b"\x0e\x03TOP"
    end = b"\x02" + uint(252) + bytes(253)
    hit, miss = specimen_blocks()
    assert len(hit) == len(miss) and len(end) == 256
    groups = (base_bytes - len(header) - len(end)) // len(hit)
    if not groups:
        raise ValueError("input needs at least one CBLOCK")
    length = len(header) + groups * tier * len(hit) + len(end)
    if shutil.disk_usage(path.parent).free < length + GIB:
        raise RuntimeError(f"need {length + GIB:,} free bytes to create this tier")
    group = hit + miss * (tier - 1)
    with path.open("wb") as out:
        out.write(header)
        for _ in range(groups):
            out.write(group)
        out.write(end)
    assert path.stat().st_size == length
    return groups, groups * tier * PATHS_PER_BLOCK


def rust_runner(directory):
    # Reuse versions pinned by the checkout; Cargo adds only the local runner entry.
    project = directory / "rust-runner"
    (project / "src").mkdir(parents=True)
    (project / "src/main.rs").write_text(RUST)
    manifest = project / "Cargo.toml"
    manifest.write_text(
        '[package]\nname = "layouttk-benchmark"\nversion = "0.0.0"\nedition = "2024"\n'
        + "[dependencies]\nlayouttk = { path = "
        + json.dumps(str(ROOT))
        + ", default-features = false }\n"
    )
    shutil.copyfile(ROOT / "Cargo.lock", project / "Cargo.lock")
    subprocess.run(["cargo", "fetch", "--locked"], cwd=ROOT, check=True)
    subprocess.run(
        [
            "cargo",
            "build",
            "--release",
            "--offline",
            "--manifest-path",
            str(manifest),
            "--target-dir",
            str(project / "target"),
        ],
        check=True,
    )
    return project / "target/release/layouttk-benchmark"


def python_phase(source, number, datatype, out):
    from layouttk import Layout

    start = time.perf_counter()
    result = Layout.read(source, layers=[(number, datatype)])
    elapsed = time.perf_counter() - start
    result.write(out)
    print(elapsed, len(result.cell_names), -1)


def sample(command, directory):
    # wait4 returns this child's own high-water RSS, even after it exits.
    log = directory / "sample.log"
    with log.open("w+") as handle:
        worker = subprocess.Popen(command, stdout=handle)
        try:
            _, status, usage = os.wait4(worker.pid, 0)
        except BaseException:
            worker.terminate()
            worker.wait()
            raise
        worker.returncode = os.waitstatus_to_exitcode(status)
        if worker.returncode:
            raise subprocess.CalledProcessError(worker.returncode, command)
        handle.seek(0)
        elapsed, cells, count = handle.read().split()
    divisor = MIB if sys.platform == "darwin" else 1024
    return float(elapsed), usage.ru_maxrss / divisor, int(cells), int(count)


def verify_synthetic_result(output, expected_count):
    import gdstk
    import numpy as np

    layout = gdstk.read_oas(output, unit=1e-9)
    (cell,) = layout.cells
    assert cell.name == "TOP" and len(cell.paths) == expected_count
    expected_spine = [
        (-7 + i * 1_000_002, 122 + (i % 2) * 20_000_001) for i in range(129)
    ]
    for path in cell.paths:
        assert path.layers == (1,) and path.datatypes == (0,)
        assert path.get_property("RUN") == [42, b"mask"]
        assert np.allclose(path.spine(), expected_spine, atol=1e-6, rtol=0)
        assert np.allclose(path.widths(), 4, atol=1e-12, rtol=0)


def verify_public_result(source, output):
    import gdstk

    original = gdstk.read_gds(source, unit=1e-9, filter={(1, 0)})
    selected = gdstk.read_oas(output, unit=1e-9)
    assert {c.name for c in original.cells} == {c.name for c in selected.cells}
    assert {c.name for c in original.top_level()} == {
        c.name for c in selected.top_level()
    }

    def inventory(cell):
        rings = []
        for polygon in cell.polygons:
            points = tuple((round(x), round(y)) for x, y in polygon.points)
            rings.append(
                min(
                    p[i:] + p[:i] for p in (points, points[::-1]) for i in range(len(p))
                )
            )
        instances = []
        for ref in cell.references:
            offsets = list(ref.repetition.get_offsets()) or [(0, 0)]
            instances.extend(
                (
                    ref.cell_name,
                    round(ref.origin[0] + x),
                    round(ref.origin[1] + y),
                    round(ref.rotation or 0, 12),
                    ref.magnification,
                    ref.x_reflection,
                )
                for x, y in offsets
            )
        return sorted(rings), sorted(instances)

    for cell in original.cells:
        assert inventory(cell) == inventory(selected[cell.name]), cell.name


def benchmark(path, name, exe, rounds, synthetic_counts=None, full_10x_budget_gib=None):
    directory = path.parent
    output = directory / "checked.oas"
    phases = ["scan", "filter", "python-filter", "convert"]
    if name != "synthetic-10x" or full_10x_budget_gib:
        phases.extend(["full", "postfilter"])
    # Pre-read once before each dataset. No OS-level cold-cache reset is made.
    with path.open("rb") as fp:
        while fp.read(4 * MIB):
            pass
    reference = None
    verified_geometry = False
    for mode in phases:
        records = []
        digest = None
        output_bytes = 0
        for _ in range(rounds):
            output.unlink(missing_ok=True)
            if mode == "python-filter":
                cmd = [
                    sys.executable,
                    str(Path(__file__).resolve()),
                    "_python",
                    str(path),
                    "1",
                    "0",
                    str(output),
                ]
            else:
                budget = (full_10x_budget_gib or 4) * GIB
                cmd = [str(exe), mode, str(path), "1", "0", str(output), str(budget)]
            measurement = sample(cmd, directory)
            records.append(measurement)
            if synthetic_counts and mode != "python-filter":
                kept, total = synthetic_counts
                expected = total if mode == "full" else 0 if mode == "scan" else kept
                assert measurement[3] == expected, (mode, measurement, expected)
            if mode in {"filter", "postfilter", "python-filter", "convert"}:
                digest = sha256(output)
                output_bytes = output.stat().st_size
                if reference is None:
                    reference = digest
                assert digest == reference, (mode, digest, reference)
                if not verified_geometry:
                    if synthetic_counts:
                        verify_synthetic_result(output, synthetic_counts[0])
                    else:
                        verify_public_result(path, output)
                    verified_geometry = True
        median = statistics.median(row[0] for row in records)
        report = dict(
            dataset=name,
            phase=mode,
            bytes=path.stat().st_size,
            seconds=median,
            mib_per_s=path.stat().st_size / MIB / median,
            peak_rss_mib=statistics.median(row[1] for row in records),
            cells=records[-1][2],
            stored=records[-1][3] if mode != "python-filter" else None,
            output_bytes=output_bytes,
            sha256=digest,
            samples=[[round(t, 6), round(mem, 3)] for t, mem, _, _ in records],
        )
        print(json.dumps(report), flush=True)
    return reference


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-dir", type=Path, default=None)
    parser.add_argument(
        "--public", type=Path, help="use a local copy of the pinned public GDS"
    )
    parser.add_argument(
        "--base-mib", type=int, default=1024, help="reduce for a smoke run"
    )
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument(
        "--datasets",
        nargs="+",
        choices=["public", "1x", "10x"],
        default=["public", "1x", "10x"],
    )
    parser.add_argument(
        "--full-10x-budget-gib",
        type=int,
        help="also materialize the larger input with this retained-model budget",
    )
    args = parser.parse_args()
    if args.full_10x_budget_gib is not None and args.full_10x_budget_gib < 1:
        parser.error("full-10x-budget-gib must be positive")
    if args.rounds < 1 or args.base_mib < 1:
        parser.error("rounds and base-mib must be positive")
    with tempfile.TemporaryDirectory(
        dir=args.work_dir, prefix="layouttk-perf-"
    ) as temp:
        directory = Path(temp)
        exe = rust_runner(directory)
        if "public" in args.datasets:
            path = directory / "public.gds"
            if args.public:
                shutil.copyfile(args.public, path)
            else:
                with (
                    urllib.request.urlopen(PUBLIC_URL, timeout=120) as src,
                    path.open("wb") as out,
                ):
                    shutil.copyfileobj(src, out)
            if sha256(path) != PUBLIC_SHA:
                raise ValueError("public source checksum mismatch")
            benchmark(path, "public", exe, args.rounds)
            path.unlink()
        digests = set()
        for option, tier in [("1x", 1), ("10x", 10)]:
            if option in args.datasets:
                path = directory / "synthetic.oas"
                counts = synthetic(path, tier, args.base_mib * MIB)
                print(
                    json.dumps(
                        {
                            "dataset": "synthetic-" + option,
                            "stored_paths": counts[1],
                            "selected_paths": counts[0],
                            "bytes": path.stat().st_size,
                        }
                    ),
                    flush=True,
                )
                digests.add(
                    benchmark(
                        path,
                        "synthetic-" + option,
                        exe,
                        args.rounds,
                        counts,
                        args.full_10x_budget_gib if tier == 10 else None,
                    )
                )
                path.unlink()
        assert len(digests) <= 1, "selected outputs differ between synthetic tiers"


if __name__ == "__main__":
    if sys.argv[1:2] == ["_python"]:
        python_phase(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5])
    else:
        main()
