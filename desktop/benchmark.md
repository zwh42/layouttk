# Desktop performance

Install the current wheel in a Python 3.11+ environment, then run from the
repository root. The programs emit one JSON record per case.

```sh
cargo build --locked --release --manifest-path desktop/engine/Cargo.toml
python desktop/bench.py
python desktop/bench_edits.py
python desktop/bench_layers.py --rows 4096 --runs 3
python desktop/bench_3d.py
```

## Native 3D

[bench_3d.py](bench_3d.py) opens one OASIS array of 1,000 × 100 disjoint
contacts. It requests the full 3D snapshot five times from a release worker.
Each request includes placement, mesh construction, header parsing and
transfer of the complete binary buffer over a pipe. Outside the timer, the
script checks all 100,000 rectangles against the array definition.

On macOS with a Metal device and Swift 6, run
`python desktop/bench_3d.py --metal` to also time the native renderer.
[Three runs](benchmark-3d-m4.jsonl) on 2027-01-01 used an Apple M4, macOS
26.7.3, Rust 1.100.1 and Python 3.11.15. Values are the median across the
three runs for each statistic.

| Contact array | Result |
| --- | ---: |
| Worker launch and open | 1.43 ms |
| Build and transfer, p50 | 65.19 ms |
| Geometry payload | 1,600,000 bytes |
| Peak worker RSS | 117.72 MiB |

| Scene | Placed shapes | Metal GPU time p50 | p95 |
| --- | ---: | ---: | ---: |
| Contact array | 100,000 | 7.29 ms | 10.02 ms |
| [OpenEBL interferometer](../tests/fixtures/public_layouts/README.md) | 550 | 1.38 ms | 1.72 ms |

The [offscreen test](macos/Tests/StackBenchmark.swift) rotates the camera
at 1600 × 1000 with 4× MSAA. It reuses the uploaded geometry, warms up
eight frames, then measures 60 Metal command buffers with GPU timestamps.
These timings exclude initial upload, shader compilation, input, presentation
and UI compositing. They measure GPU work only. Dense overlapping polygons,
many layers, display resolution and other drivers can change the results.
The table gives no frame-rate estimate for Windows or Linux.

## 2D measurements

[Raw results](benchmark-m4.json) from 2026-12-27 used an Apple M4, macOS
26.7.3, Rust 1.100.1 and Python 3.11.15. Each entry below is the median of
three runs of that statistic. Each case launches a new release worker.
Timings include standard I/O and JSON processing. They exclude native
drawing, the reference checks and fixture creation. Peak memory is the
worker's maximum resident set size from `wait4` on macOS or Linux. Other
platforms report `null`. A warm file cache and a cold process can coexist.

## Selected layers in a 1 GiB flat file

[Three runs](benchmark-layers-m4.jsonl) on the same M4 on 2026-12-28 used
1,073,741,932 bytes of uncompressed GDSII. There are 16,777,216 distinct
8 × 8 DBU rectangles. Exactly 16,384 belong to 67/0. Each fresh engine
scans the file once and reads it again to keep 67/0. It returns a frame
of 16 rectangles and exports the whole selected layer in a single SVG.
The independent reader compares the SVG geometry to that source layer
in KLayout. The XOR area was zero on all three runs.

| Stage | Median |
| --- | ---: |
| Process launch and stored counts | 1.5367 s |
| Read selected pair and index | 1.5434 s |
| Detail frame over stdio | 0.126 ms |
| Export 16,384 paths | 8.088 ms |
| Peak worker RSS | 19.094 MiB |

The highest RSS was 19.109 MiB. Selecting a denser layer, filtering a
compressed file or reading over a network can change both time and memory.
These results exclude GUI drawing and the memory used by the Python
fixture generator and independent checker. They do not establish the
cost of a full editable open or foundry-scale performance.

## Panning across 100 million placements

[bench.py](bench.py) uses the [nested array fixture](../tests/test_file_workflows.py).
Each macro has four rectangles. One compact 10,000 × 10,000 array places
that macro across the chip. The script deletes the source after `open`.
The same worker must return an overview, 64 overlapping 200 × 150 DBU windows
and 64 SVG files. The first overview includes process launch, decode and
index construction. SVG timings include creating new files.

| Format | First overview (ms) | Detail p50 / p95 (ms) | SVG p50 / p95 (ms) | Peak MiB |
| --- | ---: | ---: | ---: | ---: |
| GDSII | 5.155 | 0.353 / 0.802 | 0.295 / 0.717 | 3.656 |
| OASIS | 6.588 | 0.367 / 0.863 | 0.272 / 0.694 | 3.781 |

Every window covers five periods on each axis. Its expected area is
8,000 DBU². The script clips frame outlines, parses the SVG paths back
into DBU and requires empty XORs against flat `Layout.clip_file` results.
It also compares the SVG bytes with Python. A proxy or truncated detail
frame fails the benchmark. Both formats passed all 64 windows in each run.
This test measures the ability to skip distant repetitions. It says little
about the cost of reading 100 million independent boundaries.

## Editing one of 262,144 stored polygons

[bench_edits.py](bench_edits.py) builds either one flat cell or a root referencing
128 cells of 2,048 rectangles each. Nine times, move the third vertex of
the first polygon by 4 DBU, then undo. Query the changed boundary in the
root after each operation and compare geometry and storage with the original
after the last undo. Peak memory includes that comparison. All runs passed.

| Format | Cells | Rebuild edit p50 (ms) | Incremental edit p50 (ms) | Incremental undo p50 (ms) | Peak MiB, rebuild / incremental |
| --- | ---: | ---: | ---: | ---: | ---: |
| GDSII | 129 | 26.551 | 0.144 | 0.115 | 161.797 / 120.500 |
| GDSII | 1 | 49.213 | 0.019 | 0.012 | 625.891 / 149.469 |
| OASIS | 129 | 25.664 | 0.087 | 0.082 | 168.047 / 112.688 |
| OASIS | 1 | 46.706 | 0.022 | 0.012 | 652.922 / 142.688 |

`rebuild` is an earlier prototype from the same development session that
rebuilt the scene index for every change. No released version is used as a
baseline. The current `refit` implementation updates the affected branches
and returns refreshed cell metadata. `--engine PATH` selects another binary.
These are engine round trips. Allow extra time for an interactive redraw,
large vertex lists, changed cell extents, adding or deleting records and
writing an output file. Test representative designs and storage before
choosing resource limits.

## Isolating a single placement

Run `python desktop/bench_edits.py
python desktop/bench_layers.py --rows 4096 --runs 3 --isolate` to place the first of the
128 cells twice, at Y = 0 and −2,000 DBU. The program picks the second
occurrence, edits one vertex in a new copy of its 2,048-polygon cell,
checks both placements and restores the original array. It repeats nine
times per run. After undo, the document must match the original geometry
and stored records. This measures **Only here**, including the cell copy
and updated inventory. The drawing and final file encoding are separate.

| Format | Edit p50, rescan / cached (ms) | Undo p50, rescan / cached (ms) | Peak MiB, rescan / cached |
| --- | ---: | ---: | ---: |
| GDSII | 4.237 / 0.440 | 2.038 / 0.143 | 121.453 / 121.438 |
| OASIS | 4.740 / 0.368 | 2.181 / 0.146 | 113.625 / 113.438 |

The rescan prototype walked every record to reconstruct the dependency
graph on each edit. The current engine caches direct dependency counts
and updates the changed parent and new definitions. A change to a large
parent or a large shared suffix can still be expensive. A 16 MiB copy
budget bounds the amount of data a single edit may duplicate.
