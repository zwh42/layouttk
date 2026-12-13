# Panning across 100 million placements

Run from the repository root with the current layouttk wheel installed in a
Python 3.11+ environment.

```sh
cargo build --locked --release --manifest-path desktop/engine/Cargo.toml
python desktop/bench.py
```

[bench.py](bench.py) writes temporary GDSII and OASIS copies of the
[nested array fixture](../tests/test_file_workflows.py). Each contains a
10,000 × 10,000 macro array with four rectangles per macro. The script starts
one release worker per format, sends one `open`, then removes the source before
requesting any frames. Each worker must return a complete overview and 64
overlapping 200 × 150 DBU windows without reopening the path. The JSON counts
protocol requests. It does not trace system calls.

For each window the script clips the returned outlines to the viewport and
checks for an empty XOR against a flat `Layout.clip_file` reference. Every
window covers five periods on both axes, so its filled area must also be
8,000 DBU². Truncation, detail proxies and mismatches fail the run.

## Example measurements

On 2026-12-12, macOS 26.7.3 on an Apple M4 with Rust 1.100.1 and Python
3.11.15 returned the following results on a repeat run. Both formats passed
all 64 windows.

| Format | First overview (ms) | Detail median (ms) | Detail p95 (ms) | Worker peak RSS (MiB) |
| --- | ---: | ---: | ---: | ---: |
| GDSII | 2.386 | 0.266 | 0.494 | 2.609 |
| OASIS | 2.333 | 0.266 | 0.494 | 2.656 |

The overview includes process launch, decoding, indexing and the first
overview reply. Startup varied considerably. The first GDSII overview on a
preceding run after a build took 135.497 ms. GDSII always runs first. Both
timings include pipe I/O and JSON processing and exclude reference generation,
file removal and native drawing. Peak RSS comes from `wait4` on macOS and
Linux and is reported as `null` elsewhere.
