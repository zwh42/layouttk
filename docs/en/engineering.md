# Inspect, modify and validate a layout

Install `layouttk==0.12.0` for the Python library and `layouttk-flow`, or `layouttk[drc]==0.12.0` for the optional KLayout backend. Download the standalone CLI from [GitHub Releases](https://github.com/zwh42/layouttk/releases/tag/v0.12.0).

Run the Python example under **Calculate and check** first to create mask.oas in a fresh working directory.

## Review and edit files with layouttk 0.12.0

The [splitter and inverter walkthrough](https://github.com/zwh42/layouttk/blob/main/docs/en/layout-exchange.md) is reproducible from the repository root. Use matching binaries, wheel and desktop engine.

Use `layouttk view scan INPUT --format json` to decide which numeric pairs to load. The Rust equivalent is `LayerScan::read_from(reader, budget)` followed by `SceneIndex::read_layers(reader, &pairs, budget)` on a fresh stream. A nonempty `layer_scan()` marks a partial scene. Use the complete file for edits and source indices. Python exposes `scan_layers` and `SvgClipIndex.from_file`. Flow uses `scan` and `svg` with `read_layers`. [Agent setup](https://layouttk.readthedocs.io/en/latest/agents.html) covers MCP and the Skill.

| Question | CLI or Python | Flow or MCP |
| --- | --- | --- |
| Which layer colors and purposes apply? | `layouttk view layers`, `write_layer_view`. Review matched and missing .lyp tags. | `layers`, `layout_layers` |
| What is in this rectangle? | `layouttk view svg … --window=…`, `write_svg_clip`. For repeated windows reuse a fresh `SvgClipIndex`. | `svg` with `window`, `layout_svg` with `svg_window`. Use two ordered DBU corners. |
| Where did the verifier find a problem? | `layouttk query markers … --lyrdb …`, `review_markers`. Check the top and owning cell, unlocated items and report revision. | `markers`, `layout_markers`. Page by `next_offset`. |
| Which stored vertices will change? | `layouttk query polygon`, `layout.polygon_info`. Retain the exact layer and local point order. | `polygon`, `layout_polygon`. Review all repetitions and placements. |
| Will the result transfer? | `layouttk edit`, `check`, `convert`. Python can edit a definition or label in memory and make a separate conversion copy. | `convert`, `layout_check`. Use `polygon_edit` or `label_edit`. Review `shared_polygon`, `expansion` and `text_changes` before export. |

To edit just one occurrence, use `layouttk query select` or `layout_query` at the top cell and inspect the matching record’s `path`. With `layouttk edit` choose `op="edit_polygon_at"` and supply `change` plus `occurrence`. In Flow `convert` and MCP `layout_check` and `layout_export`, supply `polygon_edit` and the same `occurrence`. Omit `confirm_shared=true` for this scope. Check the new cells and split groups under `instance`. Query again before another edit.

The five Flow operations above each run alone. Keep a separate output per step. Pin `sha256` to the plan's input digest. MCP `layout_export` accepts only a new filename under an enabled output root. Supply `input_sha256`, the same options, and `lyp_sha256` when applying a layer view. Explicitly acknowledge shared changes with `confirm_shared=true` only after verifying scope. For .lyrdb pagination, pin `lyrdb_sha256` and compare the input digests. Pinning prevents a silent change between calls. It cannot prove an external verification report belongs to the layout.

## Find the source of a shape

```sh
layouttk query select mask.oas --cell TOP --kind polygon --layer 1/0 --window=0,0,200,200 --min-area 20 --format json
layouttk doctor mask.oas --format json
layouttk repair mask.oas --simplify --deduplicate --format json
layouttk repair mask.oas clean.oas --simplify --format json
layouttk optimize clean.oas packed.oas --format json
layouttk verify clean.oas packed.oas --format json
```

Read `report.result.count` for all matches, `truncated` for sampling and `records` for witnesses. Each path step is [definition name, stored index, repetition ordinal], starting at zero. A stored edit affects every instance. Re-query after editing. Use `--source` to select a definition, `--text` for a substring, or repeat `--layer`. Text anchors use half-open bounds. Shapes require positive-area overlap. Area filters use the full outline in DBU² with 0.25 DBU curve tolerance. This query enumerates placements (100,000 default), caps processed outlines at four million vertices and returns 100 samples by default. Use tiles for sparse windows in dense hierarchies.

Doctor scans decoded stored records, including unplaced cells. Review duplicate records, redundant vertices, degenerate polygons, proper self-crossings, zero-width paths, zero-length path edges and empty definitions. A crossing scan exceeding ten million candidate comparisons reports `crossing_check_incomplete`. Touching vertices and collinear overlaps are outside that test. Repair and optimize preview without an output argument. Supplying an output replaces that distinct target atomically. Simplification removes redundant polygon points. Explicit deduplication also removes identical references and labels. Both skip annotated records. Neither attempts to infer the intent of crossing edges.

Optimize detects adjacent regular rows and grids of at least three translated references, polygons or native circles and requests maximum DEFLATE compression. `--fold-cells` explicitly discards alias names for identical unannotated non-root definitions. Read `cell_aliases` before using stored names. File size may increase. Check both byte counts and `geometry_equal`. Compaction can change `stored_equal` and the verify exit code.

## Calculate and check

```python
from layouttk import Layout, Layer, Region, drc, spatial, flow

layout = Layout(dbu_nm=1)
cell = layout.add_cell("TOP")
for x in (0, 50):
    cell.add_region(Region.box((x, 0), (x+20, 100)), layer=Layer(1))
layout.write("mask.oas")
assert spatial.measure(layout, "TOP", [1, 0])["area_dbu2"] == 4000
assert spatial.select(layout, "TOP", kind="polygon")["count"] == 2
clean, findings = flow.maintain(layout, simplify=True)
rules = [{"op": "space", "layer": [1, 0], "minimum": 31}]
report = drc.run(layout, "TOP", rules)
assert report["counts"] == [1]
drc.write_markers(report, "review.lyrdb")
```

`Region.distance(other)` returns the filled Euclidean distance, exact squared distance and rational witnesses. Intersection or containment gives zero. Empty inputs and exceeded edge-pair limits raise errors. `spatial.measure` merges material, counts holes in perimeter and accepts `other` for distance and overlap. Its JSON numbers are approximate. `spatial.differences(a,b,cell)` returns directional area and bounds plus a DIFF layout. Each changed layer and direction uses a separate overlay layer listed in `changes`. Compare texts, properties and hierarchy separately with verify. Resample incompatible grids explicitly.

The rule runner uses KLayout Region operations on merged Rust outlines, including sampled paths and circles. Width, space, notch, area, hole_area and grid take one layer. For enclosure, separation and overlap add `other`. Enclosure checks the first layer around the second and also reports uncovered material. Overlap checks existing overlaps. Minimum is a positive integer in DBU or DBU² for area rules. Grid checks merged polygon vertices. Audit instead checks placed control points. Empty layers may pass rules, so require material explicitly with audit. Counts refer to findings, which can include several edge pairs on one shape. No process signoff is implied.

Measurement, differences and DRC reject estimated placed outlines above one million vertices per selected tree. DRC also requires coordinates strictly inside ±2³⁰ DBU. Up to 100 rules are accepted. The first 100 findings are returned by default (maximum 1,000). Marker export includes only returned findings.

## Process large files

```python
from layouttk.tiles import TileStore

store = TileStore("mask.oas", "TOP", "windows.sqlite", size=50, halo=5)
for index, core, tile in store.scan(((0, 0), (100, 100)), workers=2):
    print(index, core, tile.cell_names)
```

By default each batch of misses uses the two-pass Rust window reader and stores a flat OASIS WIN_1 in root coordinates. The SQLite index includes the full-file SHA-256, version, filters, pitch, halo and budgets. Reopen the same cache to resume. Use `fetch(i,j)` for random access. The scan returns whole aligned tiles intersecting the window. Trim halo and boundary tiles before summing. A halo needs to cover the interaction radius of the operation. Parallelism multiplies per-worker budgets. This is a cache of clipped material, without labels or hierarchy. It does not index raw source offsets. A batch shares one set of clip budgets. Set `batch_size` to 1–64 (default 8).

### Reuse a source index across different windows (0.12.0)

Use the 0.12.0 CLI and wheel. The examples use mask.oas from **Calculate and check**. A SQLite cache reuses finished tiles. A separate `.lti` file lets new windows share the source decode.

```python
from layouttk import ClipIndex
from layouttk.tiles import TileStore

idx = ClipIndex("mask.oas", "mask.lti")
roi, read = idx.clip("TOP", [((-5, 0), (25, 100)), ((45, 0), (75, 100))])
print(idx.reused, read, idx.blocks)
assert roi.cell_names == ["WIN_1", "WIN_2"]
store = TileStore("mask.oas", "TOP", "windows.sqlite", size=50, halo=5, index="mask.lti")
for key, core, tile in store.scan(((0, 0), (100, 100)), workers=2, batch_size=1):
    print(key, core, tile.cell_names)
```

The first open decodes the source once. Reopening checks all source bytes, the package version, selected layers and OASIS read budget. A mismatch or damaged directory fails without replacing the index. Use a new path after changing the source. An open handle reads a snapshot, including across worker threads. Each request checks the selected blocks before decoding. Use only trusted local files and keep them stable during operations. Checksums detect corruption and do not authenticate a cache.

The index stores compressed material blocks in source order, with up to four local bounding boxes per block, the reference graph and compact repetitions. Entries point into the cache. Interleaved shapes can make most blocks overlap the same window. Allow disk space for the cache, which can exceed a compressed input. Memory includes the graph, block directory, per-worker decoding buffers and output. The encoded directory is limited to 512 MiB and an uncompressed block to 256 MiB. These are separate from the OASIS read budget. Rust exposes `file_workflows::ClipIndex::open` with the `maintenance` feature. Use `index.read_options()` for `ClipOptions.read`. Both indexed and ordinary clipping account for absolute-width GDSII paths in reduced instances.

Save this standalone job as clip.json. Run `layouttk-flow validate clip.json`, `layouttk-flow plan clip.json` and `layouttk-flow run clip.json`. Plan reads the inventory and fingerprint without creating files. Run skips a full in-memory load. Explicit `index` builds a cache even when the layout output is omitted. Inspect `report.results[0].windows` and the optional `index` statistics.

```json
{"version":1,"input":"mask.oas","cell":"TOP","operations":[{"op":"clip","windows":[[[-5,0],[25,100]],[[45,0],[75,100]]],"index":"mask.lti"}],"output":"pair.oas"}
```

Use 1–64 pairs of ordered corners in root DBU. Optional fields are `layers`, `keep_hierarchy`, `output_vertex_limit` (4 million), `tolerance_dbu` (0.25) and `oas_budget_bytes` (512 MiB). The job placement `limit` defaults to 100,000. Text and source properties are omitted. Window rows count direct records, with separate reference counts in hierarchical mode.

For MCP, preview `layout_clip` with `{"path":"mask.oas","cell":"TOP","windows":[[[-5,0],[25,100]],[[45,0],[75,100]]]}`. With an enabled output root, pass the same arguments, the returned `input_sha256` and a new `filename` to `layout_export`. Compare `report.clip` to the preview report. MCP always uses two passes, accepts no cache path or maintenance flags for clipping, fixes tolerance at 0.25 DBU, caps output at 4 million vertices and applies the server read and placement limits. The default request limit is 100,000.

## Design and curves

```python
from layouttk import Layout, Layer, Region, design
from layouttk.curves import CurveMask

chip = Layout()
top = chip.add_cell("TOP")
library = design.Library(chip)

@library.component(revision="A")
def pad(cell, width=20):
    cell.add_region(Region.box((0, 0), (width, 40)), layer=Layer(1))

for i, w in enumerate((20, 30, 20)):
    top.add_reference(pad(w).cell, (i*100, 0))
assert len(library.manifest()) == 2
points = design.manhattan((0, 80), (200, 80), width=4,
                          obstacles=[((70, 60), (110, 100))], clearance=5)
chip.add_path("TOP", (2, 0), points, 4)
curve = CurveMask(([(0, 0), (0, 50), (50, 50), (50, 0)], [(50, 0), (0, 0)]))
print(curve.add_polygon(top, Layer(3), tolerance=1))
chip.write("design.oas")
```

Use JSON parameters and bump the revision when the factory changes. The decorator builds in an isolated layout and can return a port mapping. Keep cached cells immutable. `design.connect(cell, left, right)` inserts an orthogonal PATH for compatible cardinal ports. Supply rectangular obstacles explicitly. Routing minimizes Manhattan length plus `bend_cost` per turn on a finite grid. It does not enforce optical bend radii.

CurveMask supports connected linear, quadratic and cubic Bézier segments, uniform non-clamped cubic B-splines via `spline`, and signed curvature. `sample` subdivides until the distances between corresponding control points of each span and its rounded, degree-elevated chord satisfy the DBU tolerance. This bounds pointwise deviation in real arithmetic. It does not certify topology. Preserve the versioned control net with `dumps` and `loads`. The file receives polygons. Native SEMI P49 MULTIGON exchange remains pending.

## Agent jobs

### Start a new OASIS file

Save this as `design-job.json`. Check `layouttk-flow describe` for `generate`.

```json
{"version":1,"operations":[{"op":"generate","spec":"3x2 circles on layer 7/0, diameter 80 nm, pitch 200 nm"}],"output":"dots.oas"}
```

Run `layouttk-flow validate design-job.json` to check fields, then `layouttk-flow plan design-job.json` to encode and check in memory. Inspect `report.results[0]`. Copy `report.input_sha256` into the top-level job field `sha256`, then run `layouttk-flow run design-job.json`. The pin covers the normalized design and image bytes. With `output` omitted, run also leaves no file.

Use exactly one step and no `cell`. Duplicate JSON keys are rejected for generation jobs. A version 1 design object can replace the prompt. For its one image element, specify a PNG/JPEG path in the top-level `input`. Otherwise omit `input`. Paths are relative to the working directory. The default placement and placed record limits are each 1,000,000. Generation always rejects `--replace`. For the same workflow on MCP use `layout_generate` and, when enabled, `layout_generate_export`.

### Work on an existing file

Save the following as job.json after creating mask.oas above.

```json
{"version":1,"input":"mask.oas","cell":"TOP","operations":[{"op":"optimize"},{"op":"audit","required_layers":[[1,0]]},{"op":"drc","rules":[{"op":"space","layer":[1,0],"minimum":30}]}],"output":"checked.oas"}
```

```sh
layouttk-flow describe
layouttk-flow validate job.json
layouttk-flow plan job.json
layouttk-flow run job.json
```

Validate checks structure and operation fields. Plan reads the input, estimates placed records and returns `input_sha256`. Copy it to job field `sha256` to pin the input. Run executes ordered operations in memory. Paths are relative to the working directory. A job may have up to 100 steps. The default `limit` is 100,000. Omit output for dry runs. Publishing reopens the encoded file and checks cell names and layers. Existing targets require `--replace`. Exit 0 means completion, 1 means error, 2 means a failed audit, snap or DRC gate with no output. Inspect `results` even on success. Doctor and diff report observations only. Run checks after edits. Repair, snap and optimize change the whole library. The selected cell scopes queries and the snap comparison. Snap rounds stored coordinates and repetition vectors to multiples of `grid_dbu`, halfway away from zero, keeping widths and radii. Review geometry changes before delivery. A single diff step accepts `right` and optional `right_cell` and produces an overlay. Curve expects a control net object in `control`. Route accepts the rectangular obstacles shown above.

The default MCP tool set is read-only. In addition to metadata, audit, check and verify, use `layout_query`, `layout_measure`, `layout_drc`, `layout_doctor` and `layout_diff`. These five return `input_sha256`. Explicitly passing `--output-root DIR` enables `layout_export` with `path`, `filename`, `input_sha256`, optional `cell` and `optimize`. The target must be a new basename in that existing directory. No overwrite or arbitrary script execution is supported. Use trusted local directories that are stable during operations.


## Preview and export

Use **Doctor** in the desktop app to scan all stored cells. **Preview repair** simulates `layouttk repair mask.oas --simplify --deduplicate` and **Preview optimization** simulates `layouttk optimize mask.oas`. Both leave the open snapshot unchanged.

Call `layout_doctor` with `{"path":"mask.oas","simplify":true,"deduplicate":true}`. Inspect `report.examples` and `removed_duplicates` because duplicate references may be intentional. To apply the preview, start the server with `--output-root DIR`, pass the same arguments to `layout_export` and add the returned `input_sha256` and a new `filename` such as `clean.oas`. Compare `report.maintenance` with the preview. Optional `cell` selects a cell and its dependencies before maintenance. With `optimize:true`, choose OASIS output. Set `fold_cells:true` only with optimization and only if losing alias names is acceptable.

In 0.8.0 the default expansion limit for `layout_query` changes from the server limit (normally 1,000,000) to 100,000, matching Python and the CLI. Pass `limit` to change it. The server's `--placement-limit` remains an upper bound.
