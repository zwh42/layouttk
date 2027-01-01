# Review a splitter and edit one inverter vertex

This guide uses layouttk 0.13.0. All operations run locally. Use an empty output directory and keep the original stream file, layer map and report together.

| Task | Result to check |
| --- | --- |
| Give a colleague a picture of the splitter | [One layered SVG](https://github.com/zwh42/layouttk/blob/main/docs/downloads/splitter/splitter.svg), a [layer view](https://github.com/zwh42/layouttk/blob/main/docs/downloads/splitter/ports.lyp) and [counts and hashes](https://github.com/zwh42/layouttk/blob/main/docs/downloads/splitter/review.json) |
| Move one corner 10 nm | [Edit request](https://github.com/zwh42/layouttk/blob/main/docs/downloads/vertex/edit.json), [KLayout difference marker](https://github.com/zwh42/layouttk/blob/main/docs/downloads/vertex/change.lyrdb) and [five readbacks](https://github.com/zwh42/layouttk/blob/main/docs/downloads/vertex/review.json) |
| Change the second splitter only | [Path and vertices](https://github.com/zwh42/layouttk/blob/main/docs/downloads/instance/edit.json), [edited window](https://github.com/zwh42/layouttk/blob/main/docs/downloads/instance/placement.svg) and [layer checks](https://github.com/zwh42/layouttk/blob/main/docs/downloads/instance/review.json) |
| Deliver to another layout system | Save a new GDSII or OASIS copy, inventory it and inspect any changes in storage or text |

## Run the examples

Start in the repository root. Build with Rust 1.95 or later and Python 3.11 or later in a fresh virtual environment. Activate it with `.venv\Scripts\activate` on Windows. The optional DRC extra supplies KLayout's independent reader. The MCP extra supplies the local stdio server.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install ".[drc,mcp]"
cargo build --release --locked --bin layouttk
cargo build --release --locked --manifest-path desktop/engine/Cargo.toml
```

The examples below use POSIX paths. Use the matching `.exe` paths on Windows. Add `target/release` to your PATH or use the binary's full path. The desktop has its own build and includes both [sample inputs and licenses](https://github.com/zwh42/layouttk/tree/main/tests/fixtures/public_layouts).

```sh
python examples/public_layouts/svg_clip.py splitter \
  --cli target/release/layouttk --flow layouttk-flow \
  --engine desktop/engine/target/release/layouttk-engine
python examples/public_layouts/polygon_edit.py vertex \
  --cli target/release/layouttk --flow layouttk-flow \
  --engine desktop/engine/target/release/layouttk-engine --mcp
python examples/public_layouts/instance_edit.py instance \
  --cli target/release/layouttk --flow layouttk-flow \
  --engine desktop/engine/target/release/layouttk-engine --mcp
```

Each script creates a new directory. Omit the optional clients to run just Python and the independent checks in the vertex example. Inspect `review.json` in each directory. Keep the sample license and change notice with derived data. The modified inverter is an exercise. It has no timing characterization or process approval.

## Drag a rectangle across three layers

1. Open `openebl-mzi.oas` and select `EBeam_LukasChrostowski_MZI`. Paste `1/0 1/10 1/99` into the layer search, press Return and check the three visible layers. Alternatively load `ports.lyp`. In a layer pair, the second number distinguishes datatypes or text types.
2. Zoom to the input splitter. Choose **SVG Clip** or press Cmd+3 on macOS, Ctrl+3 on Windows or Linux. Drag either diagonal with the primary button. The badge reports physical size. The edges round out to the enclosing integer grid. Press Esc to cancel.
3. Release, choose a new `.svg` name and save. Text and a dark canvas are the defaults. Hide labels to omit their strings from the export. A transparent background is useful on slides. A hidden group can still contain text, so review the file before sharing it.

Press **Cmd+J or Ctrl+J** and paste `--window=53000,121000,108000,151000`. Choose **Zoom to area** or **Export SVG**. You can also paste the four space-separated numbers from `data-window-dbu` in an SVG. Enter the lower-left X, Y followed by the upper-right X, Y in the active cell. One database unit (DBU) is 1 nm here. Both the desktop and the following CLI commands use integer DBU.

```sh
src=tests/fixtures/public_layouts/openebl-mzi.oas
cell=EBeam_LukasChrostowski_MZI
layouttk view layers "$src" review.lyp --layer 1/0 --layer 1/10 --layer 1/99
layouttk view svg "$src" review.svg --cell "$cell" \
  --window=53000,121000,108000,151000 --lyp review.lyp --format json
```

The drawing covers 55 × 30 µm, including blank space inside the rectangle. Expect `viewBox="0 0 55000 30000"`, three groups, 32 paths, 2,042 vertices and eight labels. Four overlapping labels are in initially hidden **Dense labels** groups. Each layer has an ID such as `layer-1-10`. The root records the original DBU window and scale. SVG coordinates use `x - x0` and `y1 - y`. Geometry is clipped from the indexed cell hierarchy. The screen grid, cursor, simplified outlines and array boxes never become paths. The result is a review drawing. Use `layouttk clip` for machine-readable geometry and `--keep-hierarchy` to preserve eligible subtrees.

A numeric KLayout `.lyp` can supply display names, RGB colors and visibility, including hidden parent groups. Check the match counts. Layout layers missing from the profile remain visible. Explicit layer pairs replace profile visibility. The supported subset is one numeric view up to 4 MiB, with a single source, such as `1/0@1` or `1/0@*`. Ambiguous duplicates, wildcard layer numbers and DTDs are rejected. Patterns, multiple tabs and technology rules do not round-trip. A display profile cannot perform a stream layer remap.

For repeated exports, keep one snapshot in Python. Rebuild the snapshot after modifying the layout. Passing `None` as the destination runs the same calculation without writing.

```python
from layouttk import Layout, SvgClipIndex, write_layer_view, write_svg_clip

db = Layout.read("tests/fixtures/public_layouts/openebl-mzi.oas")
view = write_layer_view(db, "repeat.lyp", layers=[(1, 0), (1, 10), (1, 99)])
index = SvgClipIndex(db)
options = dict(cell="EBeam_LukasChrostowski_MZI", lyp="repeat.lyp",
               window=((53000, 121000), (108000, 151000)))
plan = write_svg_clip(index, None, **options)
saved = write_svg_clip(index, "repeat.svg", lyp_sha256=plan["lyp_sha256"], **options)
assert plan == saved and saved["paths"] == 32
```

Use `--transparent` and `--no-labels` for a clear background and geometry alone. Without `--window` the CLI keeps the original fit-to-content drawing. Window export uses a 0.25 DBU curve tolerance by default and caps a request at 100,000 objects, 500,000 vertices, 4,096 layers, 2 MiB of text and one million traversal visits. Unknown layers, empty selections, no material or labels, and excessive work give an error. Narrow the area or select fewer layers. No partial drawing is accepted.

## Draw, select and change a polygon

Open `sky130-inv.gds`. Keep `65/20` visible. Use **Inspect**, click the upper active rectangle and press Space to cycle through overlaps until the inspector shows `sky130_fd_sc_hd__inv_1` and stored element 13. A stored index starts at zero and includes other record types. After changing the document or reopening an encoded file, query it again.

* **Q** opens the source cell's local coordinates. Choose point **3** in the preview. Change X from `1010` to `1020` DBU and leave Y at `2485`. At this grid, the same edit in µm is `1.010` to `1.020`. Press Apply. The optional µm mode requires an exactly supported integer-picometre grid. Input must land on grid. No implicit rounding occurs.
* **P** starts a polygon in the active cell. Check the layer pair. Click each corner, hold Shift for a horizontal or vertical edge and use Backspace to remove the last corner. Click the first corner, double-click or press Enter to finish. Esc abandons the draft.
* **Q** can insert or remove points. Use 3 to 8,190 vertices in a simple outline. The editor closes it. Avoid duplicate points, retracing, crossings and non-adjacent touches. Zoom in past array outlines. Paths, box proxies, holes and text have their own semantics.
* **Delete** removes a selected polygon, including its attached properties. Use Cmd/Ctrl+Z to undo, Cmd/Ctrl+Shift+Z to redo. Save a copy with Cmd/Ctrl+S. Session history is bounded by 64 actions and 16 MiB. Keep a file checkpoint before a long edit.

**Scope matters.** Replacing points preserves the polygon's layer, repetitions and attached properties. Editing a reused definition changes every placement, even those outside the view. Choose Only Here to preserve the other placements. A save includes hidden layers. The original file remains untouched.

```sh
inv=tests/fixtures/public_layouts/sky130-inv.gds
layouttk query polygon "$inv" --cell sky130_fd_sc_hd__inv_1 --element 13
layouttk edit "$inv" docs/downloads/vertex/edit.json changed.gds
layouttk query markers "$inv" --lyrdb docs/downloads/vertex/change.lyrdb
```

In Python, keep the original ordered points as a stale-edit guard. The edit mutates `db`. Supply `action="add"` with cell, layer and points for insertion, or `action="delete"` with cell, element, layer and expected points for removal.

```python
from layouttk import Layout, review_markers, write_svg_clip

db = Layout.read("tests/fixtures/public_layouts/sky130-inv.gds")
cell = "sky130_fd_sc_hd__inv_1"
poly = db.polygon_info(cell, 13)
assert not poly["referenced"] and not poly["repeated"]
new = [p[:] for p in poly["points"]]
new[2][0] += 10
db.edit_polygon(dict(action="replace", cell=cell, element=13,
                     layer=poly["layer"], expected=poly["points"], points=new))
db.write("vertex-copy.gds")
page = review_markers(db, "docs/downloads/vertex/change.lyrdb")
hit = page["locations"][0]
box = hit["window"]
write_svg_clip(db, "location.svg", cell=hit["cell"], layers=[(65, 20)],
               window=[box[:2], box[2:]])
```

KLayout reads both files and computes the symmetric difference (XOR) on each layer in [the example](https://github.com/zwh42/layouttk/blob/main/examples/public_layouts/polygon_edit.py). Only 65/20 changes. Its triangular difference is 5,000 DBU² or 0.005 µm². The other 21 layers and eight text labels agree. The generated `change.lyrdb` opens in KLayout and in **Load markers**. Check the source revision before using a report.

## Change the second splitter only

At the top of the SiEPIC interferometer, show just `68/0`. Press Cmd+J or Ctrl+J, zoom to `75000,120000,100000,150000` and pick the rectangle near (87.4, 132) µm. Press **Q**, leave **Only Here** selected and change Y of point 3 from 3500 to 3600 DBU. **All Placements** would change both splitters. Delete also offers a local choice. If isolation is unavailable, cancel and pick the real outline from an unreferenced top cell.

For automation, identify the placement by a spatial query, then read its original ordered points. The path is `[["EBeam_LukasChrostowski_MZI",4,1],["ebeam_y_1550",5,0]]`. Each step contains the cell name, stored record index and repetition ordinal. Both numbers are zero-based. Coordinates are local, before repetition offsets and ancestor transforms.

```sh
src=tests/fixtures/public_layouts/openebl-mzi.oas
layouttk query select "$src" --cell EBeam_LukasChrostowski_MZI \
  --kind polygon --source ebeam_y_1550 --layer 68/0 \
  --window=80000,128500,94800,135500
layouttk query polygon "$src" --cell ebeam_y_1550 --element 5
layouttk edit "$src" docs/downloads/instance/edit.json single.oas
```

```python
from layouttk import Layout, spatial

db = Layout.read("tests/fixtures/public_layouts/openebl-mzi.oas")
top, device = "EBeam_LukasChrostowski_MZI", "ebeam_y_1550"
hits = spatial.select(db, cell=top, source=device, kind="polygon", layers=[[68, 0]],
                      window=[[80000, 128500], [94800, 135500]])
assert hits["count"] == 1 and not hits["truncated"]
path = hits["records"][0]["path"]
src = db.polygon_info(device, 5)
points = [xy[:] for xy in src["points"]]
points[2][1] = 3600
change = dict(action="replace", cell=device, element=5,
              layer=[68, 0], expected=src["points"], points=points)
result = db.edit_polygon_at(change, path)
assert result["created_cells"] == ["ebeam_y_1550_U1"]
db.write("instance-copy.oas")
```

The kernel copies cells along the affected path starting at the first shared branch. A regular array becomes a singleton and up to four survivor blocks. Shape and reference properties stay attached. Paths take 1–64 steps with a 16 MiB copy budget. A replacement returns the new path. A deletion returns a null path. Adding still targets the active definition. Repeat queries after each edit. Cell names and record indices can change and older markers need review.

In the [readback report](https://github.com/zwh42/layouttk/blob/main/docs/downloads/instance/review.json), all five interfaces wrote identical files. KLayout found 21 cells instead of 20. Only layer `68/0` of eight gained a triangle of 0.74 µm². All 159 label strings and positions matched. This check covers geometry and labels. Verify device behavior and process rules separately.

For Flow, pass `occurrence` alongside `polygon_edit` in a `convert` operation and set the job's `cell` to the path root. For MCP take the record path from `layout_query`, then use the same `occurrence` and `polygon_edit` in `layout_check` and `layout_export`. Inspect the created cells and split groups under `instance`. Never combine a path with `confirm_shared=true`.

## Follow a marker back to the layout

The marker importer accepts a UTF-8 KLayout XML report up to 8 MiB. Boxes, polygons, edges and edge pairs provide bounds in local µm. Bounds round outward to DBU. The padded `window` also works for a line or a point. All four coordinates belong to the reported cell. This is useful for child definitions occurring more than once. A missing named top cell fails the import. Unmatched cells, unsupported values and unlocated items are counted separately. An empty page cannot establish a clean DRC run.

`offset` counts locatable items from zero. The default page size is 128, maximum 512. Follow `next_offset` until null. `item` is the original one-based report number. Python, Flow and MCP can pin the `lyrdb_sha256` across pages. The viewer leaves the layer filter intact. Enable the relevant layers before drawing a clip.

## Exchange with a different tool

* **OASIS to GDSII.** Start with strict preflight. The public MZI has 26 shape and three reference repetition issues. Only with an explicit budget may unsupported repetitions become individual records. A limit of 87 fails here, 88 succeeds. Representable arrays stay compact. The limit bounds emitted replacement records, alongside a 128 MiB expansion guard.
* **GDSII to OASIS.** The inverter has eight labels with local transforms and seven nondefault presentations. Strict conversion reports incompatibilities. If the recipient needs only strings and anchors, explicitly opt into `--oas-text-anchors` and inspect `text_changes`. This drops unsupported local presentation, transform, stroke width and path type while preserving anchor positions, strings, repetitions, properties and ancestor placement. Never use this option if text appearance is part of the contract.
* **Compressed streams.** Input recognizes an outer gzip stream by its header. Write `.gds.gz` or `.oas.gz` for gzip, with a 512 MiB ceiling on decoded input. Internal OASIS compression and raw GDS record offsets are separate features. Use uncompressed files for byte-offset operations.

```sh
layouttk check "$src" --to gds --expand-repetitions 88 --format json
layouttk convert "$src" mzi.gds.gz --expand-repetitions 88 --format json
layouttk check "$inv" --to oas --oas-text-anchors --format json
layouttk convert "$inv" pins.oas --oas-text-anchors --format json
```

Compare cells, units, dependencies, layer purposes, text and properties in the receiving reader. In the MZI test `geometry_equal` is true and `stored_equal` is false. A strict verification failure still merits review. A clean geometric XOR alone does not establish connectivity, rule compliance or mask readiness.

## Automate the same review

Save this job as `splitter.json`. Run `layouttk-flow plan splitter.json`, copy the returned `input_sha256` to the job's top-level `sha256`, then run `layouttk-flow run splitter.json`. Use a new output path. To use a layer profile, supply `lyp` and pin the returned `lyp_sha256` inside the operation.

```json
{
  "version": 1,
  "input": "tests/fixtures/public_layouts/openebl-mzi.oas",
  "cell": "EBeam_LukasChrostowski_MZI",
  "output": "flow.svg",
  "operations": [{
    "op": "svg",
    "window": [[53000, 121000], [108000, 151000]],
    "layers": [[1, 0], [1, 10], [1, 99]]
  }]
}
```

Use `polygon` with `element` or `markers` with `lyrdb` as a single read operation without output. The `layers` operation writes a display profile. A single `convert` operation accepts one `polygon_edit` or one `label_edit`, as well as applicable conversion options. To rename one stored label, supply `cell`, `element`, `expected` and `text`. Check every placement of shared definitions.

Start `layouttk-mcp --root /absolute/input` for read-only tools. An existing, separate `--output-root /absolute/review` enables new-file export. Use paths under the input root and a plain new filename under the output root.

1. Call `layout_layers` or `layout_markers`, then `layout_svg` with `path`, `cell`, `svg_window` (two corners) and `layers`. Check both input hashes agree. The preview returns counts, without sending the vector file.
2. Pass the reviewed options and `input_sha256` to `layout_export` with a new `.svg` filename. With `lyp` also pass the reviewed `lyp_sha256`. If either source changes, preview again.
3. For edits read `layout_polygon`, then call `layout_check` with `to` and `polygon_edit`. If `shared_polygon` is true, review all placements before explicitly setting `confirm_shared=true` on export. Use the same change and digest for the new layout. Reopen it independently.

The [repository Skill](https://github.com/zwh42/layouttk/tree/main/.agents/skills/layouttk) contains agent instructions. The [industry study](https://github.com/zwh42/layouttk/blob/main/docs/en/industry-workflows.md) links the design choices to product manuals, source code and public forum reports.
