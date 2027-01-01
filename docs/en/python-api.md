# Python API reference by task

Import the public types from `layouttk`. Import `analysis` or `hierarchy` from the same package for operations on an existing layout. The tables use `layout` for a `Layout` instance and `cell` for a `Cell` handle. Arguments identified as points, pitches, widths or windows are in integer DBU unless a drawing operation explicitly accepts fractional coordinates. For copy-and-run scripts, see [Getting started](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/getting-started.md) and the [workflow examples](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/python-workflows.md).

See the [illustrated Python examples on real GDSII and OASIS layouts](https://layouttk.readthedocs.io/en/latest/python-visual-workflows.html) for these API families in use, with screenshots and independent KLayout readback.

## Generate a checked OASIS layout

In layouttk 0.13.0, use `generation.generate(spec, *, image=None, output=None, input_sha256=None, limit=1_000_000, oas_budget_bytes=536870912)`. The result is a new `Layout` decoded from the encoded OASIS bytes and a separate JSON-ready report. Editing that layout does not modify the report or the file.

```python
from layouttk import generation

spec = "3x2 rectangles on layer 7/0, size 80x40 nm, pitch 200x120 nm"
layout, preview = generation.generate(spec)
assert preview["bounds"] == [[0, 0], [480, 160]]
assert preview["audit"]["layers"][0]["placed_shapes"] == 6
_, saved = generation.generate(
    preview["resolved_spec"], output="pads.oas", input_sha256=preview["input_sha256"]
)
assert saved["sha256"] == preview["sha256"]
```

Call `generation.example("pattern-array")` for an editable two-layer motif or `generation.example("image-array")` for a repeated mask. Each call returns a fresh dictionary from the bundled Skill without extracting files.

Pass a short English or Chinese prompt or a version 1 design dictionary. Prompt lengths use physical units, with a default 1 nm grid. Dictionary coordinates and step vectors use integer DBU. A single `image` element requires a PNG or JPEG path or encoded `bytes` in the separate `image` argument. Use `generation.validate(spec, has_image=True)` to check syntax and binding before loading an image. Omit `has_image` for a geometric design. Complete checks including hierarchy, representability and readback run in `generate`.

Omit `output` for a preview. The optional fingerprint covers the normalized design and image bytes. Only a new `.oas` or `.oasis` file can be published. The limit caps non-root placements and placed shape/text records separately. Read `generation.LIMITS` for built-in defaults and maximum sizes. `oas_budget_bytes` bounds retained data during readback. The shared Rust API is `layouttk::generation::Request` with feature `generation`. Use `from_prompt` or `from_json`, then `generate`, inspect `report()`, and call `save_new` to publish the same bytes.

## Inspect a 3D stack from Python

`write_viewer_3d(layout, path=None, *, cell=None, window=None, layers=None, stack=None, tolerance_dbu=0.25, limit=100_000, lyp=None, lyp_sha256=None)`

Pass a `Layout` or `SvgClipIndex` snapshot. Omit `path` to preview or give a new `.html` filename. The default is a unique top and the tight bounds of the selected material. Use two integer DBU corners for `window` and numeric pairs for `layers`. Each optional `stack` dictionary has `layer`, `bottom_nm` and `thickness_nm`. The result reports `cell`, `window`, `dbu_nm`, `layers`, `stack`, `shapes`, `vertices`, `triangles`, `size_bytes` and, for a layer profile, `lyp_sha256`. A null stack means illustrative heights. See the [working example](https://layouttk.readthedocs.io/en/latest/viewer-3d.html).

## Read only the layers needed for an SVG

`scan_layers(path, *, budget_bytes=536870912)` returns a dictionary with `format`, `dbu_nm`, `cells`, `top_cells`, `references` and `layers`. Each row has `number`, `datatype`, `shapes` and `texts`. Counts refer to stored records, including one per repeated record. Parsing validates the other layers too. At most 100,000 distinct layer pairs are counted.

`SvgClipIndex.from_file(path, *, layers, budget_bytes=536870912)` creates a read-only snapshot of selected pairs and their placement hierarchy. Use nonempty integer pairs. Missing pairs raise an error. Buffer and index memory is additional. Rebuild after a source change. Use the full layout for element ordinals and edits.

```python
from layouttk import SvgClipIndex, scan_layers, write_svg_clip

path = "openebl-mzi.oas"
print(scan_layers(path)["layers"])
pairs = [[1, 0], [1, 10], [1, 99]]
index = SvgClipIndex.from_file(path, layers=pairs)
report = write_svg_clip(index, "selected.svg", cell="EBeam_LukasChrostowski_MZI",
                        layers=pairs, window=[[53000, 121000], [108000, 151000]])
assert (report["paths"], report["labels"], report["hidden_labels"]) == (32, 8, 4)
```

## Window drawings and guarded edits in 0.13.0

The [two-file walkthrough](https://github.com/zwh42/layouttk/blob/main/docs/en/layout-exchange.md) includes runnable code and independent checks.

| API | Inputs and result |
| --- | --- |
| `SvgClipIndex(layout)` | Owns a snapshot of a decoded layout. Rebuild after edits. This in-memory drawing index is distinct from `ClipIndex` for layout extraction. |
| `write_svg_clip(layout, path, *, cell, window, layers=None, labels=True, transparent=False, tolerance_dbu=0.25, limit=100_000, lyp=None, lyp_sha256=None)` | Accepts a Layout or SvgClipIndex. Two ordered integer DBU corners in the selected cell. New layered SVG path, or `None` to dry run. Returns cell, window, scale, layers, paths, label counts including hidden labels, vertices and bytes. Empty and oversized exports raise an error. |
| `write_layer_view(layout, path=None, *, layers=None, lyp=None, lyp_sha256=None)` | Resolve names, RGB and visibility against numeric KLayout tags. Profile input is a path or XML bytes up to 4 MiB. Explicit layers override visibility. Write a new .lyp only with an output path. |
| `review_markers(layout, lyrdb, *, offset=0, limit=128, lyrdb_sha256=None)` | Read a path or up to 8 MiB of KLayout XML bytes. Follow `next_offset`. Check unlocated items. Each location has a local cell, bounds and padded window. Pass `[box[:2], box[2:]]` to `write_svg_clip`. Both sidecar APIs return the input digest when provided. |
| `layout.polygon_info(cell, element)`, `layout.cell_is_referenced(cell)` | Read a stored polygon by zero-based index. Its local `points` are a copy. Inspect `layer`, `referenced`, `repeated` and property count. |
| `layout.edit_polygon(change)` | Mutate one definition and return its affected index. Require `action`, `cell` and `layer`. For add or replace supply `points`. For replace or delete supply `element` and exact ordered `expected` points. Use 3–8,190 signed integer DBU points with implicit closure and no self-intersection. Replacement keeps repetitions and properties. Deletion removes them. All placements change. |
| `layout.edit_polygon_at(change, occurrence)` | Replace or delete one placed polygon in memory. Use the same local DBU guard and a `spatial.select` path of 1–64 zero-based `[cell, record, ordinal]` steps from an unreferenced top. Copy budget 16 MiB. Returns `cell`, `element`, `created_cells`, `split_groups` and `path` (`None` on deletion). Query again before another edit. |
| `layout.replace_label(cell, element, expected, text)` | Replace one stored string in place only if it still matches. Shared placements see the new text. |
| `layout.expand_for_gds(limit=100_000)` | Return an independent copy and report. Bound the number of emitted replacements for unsupported repetitions. Review `diagnostics("gds")` on the copy. |
| `layout.oas_text_anchors()` | Return an independent copy and text-style loss report. Preserve strings, anchors, properties, repetitions and ancestor transforms. Only use after accepting the loss of local label appearance. |

`Layout.read` detects outer gzip streams. `layout.write` recognizes compound suffixes such as `.gds.gz` and `.oas.gz`. The decoded stream limit is 512 MiB. Use a new destination for exchange. The normal layout writer can replace existing files.

## Test patterns, photonic components and handoff

Import the modules with `from layouttk import patterns, photonics, handoff`. All three ship with the core Python package as of 0.8.0.

| Task | API | Result |
| --- | --- | --- |
| [Generate a line and space matrix](https://layouttk.readthedocs.io/en/latest/test-patterns.html) | `patterns.line_space_matrix(widths, gaps, count=10, length=10_000)` | A new layout and a JSON-ready manifest with dimensions, group IDs and positions in top-cell DBU. |
| [Connect photonic components](https://layouttk.readthedocs.io/en/latest/photonics-design.html) | `photonics.straight`, `taper`, `bend`, `ring_bus`, `Component.place`, `Component.connect` | Place a reusable component and obtain a dictionary of transformed ports in the parent cell. Use `read_ports` for local recognition and `check_connection` for a placed pair. |
| [Check a submission](https://layouttk.readthedocs.io/en/latest/handoff.html) | `handoff.manifest(path, **policy)`, `handoff.Evidence`, `handoff.verify(path, receipt)` | A file digest, checklist and status for each supplied external report. Verification returns a Boolean. Foundry signoff remains external. |

## From KLayout Python or Ruby

KLayout exposes the same database model through `klayout.db` in standalone Python and `RBA` in Ruby macros. Use the mapping below to translate file and geometry operations to layouttk Python or to a shell command. [KLayout scripting interfaces](https://www.klayout.de/doc-qt5/programming/index.html) · [KLayout database model](https://www.klayout.de/doc-qt5/programming/database_api.html)

| Task | KLayout Python | KLayout Ruby | layouttk Python |
| --- | --- | --- | --- |
| Create a database | `kdb.Layout()` | `RBA::Layout.new` | `Layout()` |
| Set a 1 nm DBU | `layout.dbu = 0.001` | `layout.dbu = 0.001` | `Layout(dbu_nm=1)` |
| Read a layout | `layout.read(path)` | `layout.read(path)` | `Layout.read(path)` |
| Create or get a cell | `layout.create_cell("TOP")`, `layout.cell("TOP")` | `layout.create_cell("TOP")`, `layout.cell("TOP")` | `layout.add_cell("TOP")`, `layout.cell("TOP")` |
| Select layer and datatype | `layout.layer(7, 0)` | `layout.layer(7, 0)` | `Layer(7, 0)` |
| Resolve filled geometry through hierarchy | `kdb.Region(cell.begin_shapes_rec(index))` | `RBA::Region.new(cell.begin_shapes_rec(index))` | `cell.region(Layer(7, 0))` |

KLayout returns an internal index from `layout.layer` and expresses `dbu` in micrometres. layouttk passes the file's layer pair directly and expresses `dbu_nm` in nanometres. Both write a layout with `layout.write(path)`. As a first independent check, read the output with a second reader and compare the physical grid and placed geometry. [File-exchange example](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/interoperability.md) · [CLI and agent examples](https://layouttk.readthedocs.io/en/latest/public-layouts.html)

## Files and coordinates

| Call | Result and use |
| --- | --- |
| `Layout(name, dbu_nm=1)` | Create an empty layout with the physical length of one DBU in nanometres. `Layout()` defaults to 1 nm. Use either `dbu_nm` or `dbu_meters`. Both are available as read-only properties. |
| `Layout.read(path, layers=..., top=...)` | Detect the input format, filter layer/type pairs while decoding, then retain the named root and its dependencies. Omitting both selections loads all supported content. |
| `Layout.clip_file(path, top, windows, layers=..., keep_hierarchy=False)` | Scan a seekable input twice with recursive compact-array pruning and return window cells named `WIN_1`, `WIN_2`, and so on in root DBU. Set `keep_hierarchy=True` to preserve subcells and compact sub-arrays strictly inside a window. Limits bound placement expansion and total output vertices. |
| `ClipIndex(path, cache, layers=..., oas_budget_bytes=...)` | New in 0.9.0. Open or create a trusted local `.lti` material snapshot. Reopening checks source contents, version, layers and budget. Read `reused` and `blocks`. |
| `index.clip(top, windows, keep_hierarchy=False)` | Return `(layout, blocks_read)`. Same root DBU, window order and defaults as `Layout.clip_file` for `placement_limit` (1,000,000), `output_vertex_limit` (4,000,000) and `tolerance_dbu` (0.25). Each layout is independent. Reopen the index to recheck the source. |
| `Layout.from_bytes(data, layers=...)` / `layout.to_bytes("oas")` | Decode or produce a complete in-memory file. To select a root after decoding bytes, call `extract(name)`. |
| `layout.write(path, regrid_factor=1)` | Use the output filename extension to select the encoder. A successful path-based write replaces the destination after encoding. |
| `layout.diagnostics("gds")` / `layout.check_write("gds")` | Enumerate field-level conversion issues or run the target encoder and raise on the first failure. Inspect severity, cell, element, layer and field where applicable. |
| `layout.resample(dbu_meters, rounding="exact")` | Return a new layout with the same physical geometry on the target grid. Exact resampling rejects unrepresentable coordinates. Explicit `"nearest"` rounds ties away from zero. |
| `layout.regrid(factor)` / `layout.reinterpret_dbu(dbu_meters)` | Refine the grid by an integer factor to preserve physical size, or change the physical meaning of the existing integers. |

Use `allow_external_references=True` for a deliberately incomplete input, then inspect `external_references` and resolve the targets before writing a complete file. `oas_budget_bytes` controls accounting for retained OASIS data. Decoder buffers and allocator overhead contribute additional RSS. `UnsupportedFeatureError` identifies a representation the library cannot encode or decode, `LayoutError` covers invalid layouts, and `OSError` covers filesystem errors.

## Cells, layers and placements

| Call | Result and use |
| --- | --- |
| `layout.add_cell(name)` / `layout.cell(name)` | Create or retrieve a live handle to a definition owned by this layout. |
| `layout.cell_names` / `layout.top_cells` / `layout.layers` | List defined names, roots or file layer/type pairs. `Layer(number, datatype=0)` is a tuple-like pair. Text uses its texttype as the second component. |
| `cell.elements()` / `cell.layers(recursive=False)` | Get snapshots of directly stored elements or their layer inventory. `cell.layers()` includes referenced children by default. |
| `cell.add_reference(target, origin, angle_deg=..., reflect_x=...)` | Place a name or a handle from the same layout. A regular array also takes `columns`, `rows`, `column_step` and `row_step`. |
| `layout.set_repetition(name, index, offsets)` | Set extra OASIS placements for a stored record. The original location is implicit. Duplicate offsets preserve multiplicity. Omit repetition arguments to clear it. |
| `hierarchy.audit(layout, "TOP", required_layers=[(7, 0)], grid_dbu=5, limit=1_000_000, max_examples=20)` | Development version. Returns a detached dictionary matching CLI `report.result`. Read `cells` for placement counts and `passes` for required shape layers and coordinate checks. By default no layers are required and no grid traversal runs. |
| `hierarchy.dependencies(layout, name)` / `layout.extract(name)` | Find referenced definitions without expanding arrays, or return a separate layout containing the root and its dependency tree. |
| `hierarchy.import_cells(dst, src, roots, conflict="rename")` | Return the source-to-destination name mapping. The default conflict policy raises an error. Use `names`, `layers` and `text_layers` for explicit simultaneous mappings. |
| `hierarchy.placed_elements`, `labels`, `paths`, `polygons` | Traverse placed data with a depth or expansion limit. `hierarchy.tags` can inventory layers without expanding every placement. |
| `hierarchy.copy_cell`, `rename_cell`, `remove_cell`, `replace_references`, `flatten` | Edit the reference graph. Reacquire name-bound handles after rename. Review the handling of instance properties before flattening. |

On `Layer` and `LayerSet`, `+` and `|` take the union, `&` the intersection, `-` the difference, and `^` the symmetric difference of layer/type pairs. Both operands can be individual layers or sets, and the result is an immutable `LayerSet`. Pass it directly to `layers=` in `Layout.read`, `Layout.from_bytes`, `Layout.clip_file`, or the filters in `analysis`. An empty `LayerSet()` selects zero layers. `layers=None` selects all layers.

```python
from layouttk import Layer, LayerSet, Layout

metal, via, dummy = Layer(67, 20), Layer(68, 20), Layer(67, 44)
selected = (metal + via + dummy) - dummy
chip = Layout.read("chip.oas", top="TOP", layers=selected)
other_layers = LayerSet(chip.cell("TOP").layers()) - metal
```

## Geometry, curves and labels

| Representation | Construction and operations | Result |
| --- | --- | --- |
| Integer cell geometry | `cell.add_polygon(points, layer=...)`, `layout.add_path(name, layer, points, width)`, `layout.add_circle(name, layer, center, radius)` | Stored records on the layout grid. A native circle is an OASIS feature. |
| Filled area | `Region.box(p0, p1)`, `cell.region(layer)`, `+` or `\|` for union, `&` for intersection, `-` for difference, `^` for XOR, `sized`, `contains` | These operators act on filled geometry. A `Region` can represent holes and can be inserted into any destination layer with `cell.add_region(result, layer=...)`. `area` is net square DBU, `bounds` is the bounding box. `polygons(max_points=...)` fractures into independently filled pieces. |
| Independent drafts | `Polygon`, `PolygonSet`, `copy`, `translate`, `rotate`, `mirror`, `scale`, `offset`, `add_to` | Affine editing can retain fractional coordinates until insertion. For these drafts grid ties round to even. [Drafting conventions](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/polygon-drafts.md) |
| Sampled contours | `rectangle`, `ellipse`, `elliptic_sector`, `regular_polygon`, `fillet`, `fracture`, `boolean`, `slice`, `inside` | Operate directly on points and rings. Use a sampling tolerance or sector vertex count when approximating curves. |
| Routes and centrelines | `Curve`, `FlexPath`, `RobustPath`, `Path`, `PolyPath`, `L1Path` and `PathBuilder` | Generate straight and curved segments, offset tracks and width profiles. Choose polygon outlines or a representable native PATH when adding routes to a cell. |
| Text | `layout.add_text(name, layer, origin, text, angle_deg=...)`, `polygon_text`, `add_polygon_text` | A label keeps its string and anchor. Polygon glyphs contribute filled material and can participate in Booleans. |

## Mask shapes and templates from gdsCAD workflows

The `shapes` and `templates` modules use layouttk's integer DBU, layer pairs and layout-owned cells. The table maps the drawing, editing and mask assembly workflows in the [gdsCAD guide](https://github.com/hohlraum/gdsCAD/blob/c9594b8b2a5697c5bb4e6eb9bd6127badf06ef29/doc/source/userguide.rst) and [template source](https://github.com/hohlraum/gdsCAD/blob/c9594b8b2a5697c5bb4e6eb9bd6127badf06ef29/gdsCAD/templates.py).

| gdsCAD workflow | layouttk API |
| --- | --- |
| Layout, Cell, CellReference, CellArray, GdsImport | `Layout.read`, `layout.add_cell`, `cell.add_reference`, `layout.write`, `hierarchy.import_cells`. The destination layout owns the cell definitions and carries the physical DBU. |
| Boundary, Path, Elements | `Polygon`, `PathBuilder`, `PolygonSet`. Draft transforms can be chained. `Region` represents the filled union and supports Boolean operators, including shapes with holes. |
| Rectangle, Box, RegPolygon, RegPolyline | `Region.box`, `shapes.box(..., width=...)`, `regular_polygon`, `shapes.regular_outline(..., width=...)`. Outline widths are centered on the specified perimeter. An odd box width shifts the stroke centerline by half a DBU in both axes. |
| Disk, Circle, Ellipse | `shapes.disk`, `shapes.arc`, `shapes.ellipse`. Angles are degrees, positive sweeps are counterclockwise, and a full annulus preserves its hole. Set either `tolerance` in DBU (default 0.25) or a sampling `vertices` budget. Use `cell.add_region` to insert the result on a layer. |
| Text, Label, LineLabel, show | `layout.add_text` for file annotations, `add_polygon_text` for printable glyphs using layouttk's polygon font, and `write_viewer` or `write_svg` for visual output. |
| StripArray, AlignmentMarks, Verniers | `templates.strip_array` and `templates.vernier` return editable `PolygonSet` drafts. Set the strip layer or both vernier layer pairs when constructing them and insert with `add_to`. `templates.alignment_mark` returns a cross-shaped `Region`; choose its layer at insertion. |
| Block, RangeBlock_1D, Wafer_GridStyle | `templates.add_block`, `templates.add_range_block`, `templates.add_wafer_grid` append references in an existing cell. Use `shapes.disk`, marks and text on separate process layers as needed. |
| Transform, split, relayer, slice, flatten | Draft transforms, `Layout.read(..., layers=...)`, `hierarchy.remap_layers`, `slice` and `hierarchy.flatten`. |

Block windows use ordered lower-left and upper-right corners in the destination cell. A block packs one target from the lower-left margin, a range block packs one column per target in input order, and a wafer grid packs a lattice of one target inside a circular edge clearance. `gap=(x, y)` separates placed target bounds. Placement templates include shapes in descendants when computing a target footprint. They return instance counts and keep the definitions shared. `limit` bounds footprint traversal and the number of columns examined for a range block or rows examined for a wafer grid. The existing format encoders enforce file limits, including the GDSII AREF limit of 32,767 per axis.

When migrating dimensions, convert the source user units by dividing their physical length by `layout.dbu_meters` and quantize placement values to integer DBU. Existing top-level `ellipse` and `elliptic_sector` still return point lists. The namespaced shape helpers return `Region`, so a hole stays intact through Boolean operations and fracture. See the [Python workflow examples](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/python-workflows.md).

## Properties, regions of interest and output

- Attach ordered element properties with `cell.set_properties(properties, element=index)`. Use `cell.get_properties(element=index)` for readback. Omitting the element selects the cell body. `layout.set_properties(properties)` selects the file scope. A cell-name table entry can have distinct metadata.
- Use `Property.gds(attribute, payload_bytes)` for numeric GDSII element properties. Use `Property.named(name, *values)` for OASIS. `PropertyValue` and `ValueType` preserve explicit signedness, exact ratios and string kinds. A `TableRef` selects a numbered OASIS name or string entry with its own annotations.
- `analysis.query_window(layout, name, ((xmin, ymin), (xmax, ymax)))` returns complete contours with positive-area intersection in root coordinates. `analysis.clip_windows(layout, name, windows)` returns one mapping of layer to clipped `Region` per input window.
- `analysis.compare_layouts(left, right)` returns separate library, cell and per-layer XOR differences. Read `geometry_equal` for filled area and `equal` for the complete comparison. Incompatible grids can give `geometry_equal is None`. Inspect `geometry_error` and select a common physical grid.
- `write_viewer(layout, path, cell=...)` writes standalone HTML. Switch languages, press M to measure or R to select integer DBU bounds. Choose **All levels** before copying [MCP arguments](https://layouttk.readthedocs.io/en/latest/agents.html). The page includes hidden cells and layers. `write_svg` writes a static drawing and `svg_fragment` produces an embeddable drawing for a cell or element. `write_viewer` and `write_svg` use UTF-8 with LF line endings and keep the order of cell definitions stable across Python hash seeds. Use `GdsWriter` for streaming complete GDS definitions, `get_binary_cells` for raw structures, and `gdsii_hash` for a content hash that ignores GDS timestamps.

## NumPy, PyTorch and memory ownership

`PolygonBatch` represents a set of local polygons on a single layer as `vertices` of shape `(N, 2)` and `indptr` of shape `(P + 1,)`. Both arrays use native-endian `int64`. Polygon `i` occupies `vertices[indptr[i]:indptr[i+1]]`. Omit a duplicated closing vertex. These buffers carry neither per-element properties nor cell placements.

| Call | Ownership |
| --- | --- |
| `PolygonBatch.from_numpy(vertices, indptr, copy=False)` | Borrow compatible contiguous arrays. Request a copy for an independent batch or supported integer conversion. |
| `batch.to_numpy(copy=False)` / `batch.to_torch(copy=False)` | Return buffer views. Writable CPU tensors may share storage, so edits can be visible through the other representation. |
| `batch.to_torch(device="cuda", copy=True)` / `PolygonBatch.from_torch(points, starts, copy=True)` | Explicitly transfer both buffers. The same pattern applies to supported MPS devices. Geometry insertion takes CPU coordinates. |
| `batch.add_to(layout, name, layer)` / `PolygonBatch.from_layout(layout, name, layer)` | Insertion copies into the Rust layout. Export creates a writable snapshot of directly stored local polygons. Use a hierarchy query when placed descendants are required. |
| `PolygonBatch.from_region(cell.region(layer))` | Create a writable snapshot of placed material in root coordinates. The method fractures holes into independently filled polygons. It also accepts clipped regions from `analysis.clip_windows()`. |

## Binary images and layout windows

| Call | Result |
| --- | --- |
| `raster.add_mask(layout, cell, layer, mask, origin=(0, 0), pixel_size=1)` | Insert filled pixels as polygons in one cell and layer. The 2-D boolean or integer array uses zero for empty, nonzero for filled, and row zero at the top. `origin` is the lower-left corner in cell-local DBU. |
| `raster.to_mask(layout, cell, layer, window, pixel_size=1)` | Return a NumPy `bool` array of placed material for a window in root DBU. Both dimensions must be exact multiples of the pixel size. Rasterization samples pixel centers with half-open scanlines. |
| `raster.write_png(layout, cell, layer, window, path, pixel_size=1)` | Export the same window as a grayscale PNG with white material and a black background. The `image` extra installs Pillow and NumPy. |

For full signatures while scripting, run `help(Layout.read)`, `help(hierarchy.import_cells)` or `help(PolygonBatch.from_torch)` in your interpreter. The wheel also supplies Python typing information for editor completion.

## Locate grid findings in KLayout

Install the optional dependency with `python -m pip install klayout`. The audit itself needs only layouttk. Substitute your input file and cell name.

```python
from layouttk import Layout, hierarchy

layout = Layout.read("mask.oas")
report = hierarchy.audit(layout, "TOP", required_layers=[(67, 20)], grid_dbu=5)
print(report["passes"], report["missing_layers"])
shown = hierarchy.write_grid_markers(report, "review.lyrdb")
print(shown, report["grid"]["off_grid_points"])
```

Open the same layout and cell in KLayout and load `review.lyrdb` in the Marker Browser. Each example box extends one DBU around a sampled point. The function returns the exported count, capped by the audit sample size (20 by default). Missing layers have no location. A CLI JSON `report.result` or MCP `report` from a grid audit also works. Successful writes replace the existing report.
