# Work with geometry in Python

## Select layers and combine geometry

`Layer` and `LayerSet` support `+` or `|` for union, `&` for intersection, `-` for difference, and `^` for symmetric difference of layer pairs. Pass a `LayerSet` to `Layout.read`, `Layout.from_bytes`, `Layout.clip_file`, or an analysis filter. `layers=None` selects all layers and `LayerSet()` selects zero. Apply the same operators to `Region` values for filled geometry. A cell's region includes placed material from its dependencies in the cell's coordinates.

With `chip.oas` from the [offline batch](automation.md), combine two layers into a new layer and verify the written geometry.

```python
from layouttk import Layer, Layout

waveguide, marker = Layer(67, 20), Layer(20, 0)
layout = Layout.read("chip.oas", top="TOP", layers=waveguide + marker)
top = layout.cell("TOP")
combined = top.region(waveguide) + top.region(marker)
output_layer = Layer(900, 0)
top.add_region(combined, layer=output_layer)
layout.write("combined.oas")

restored = Layout.read("combined.oas", top="TOP", layers=[output_layer])
assert not (restored.cell("TOP").region(output_layer) ^ combined)
```

Coordinates are integer DBU. When creating a separate layout from input coordinates, carry over the source `dbu_meters`.

## Build a hierarchical mask

With layouttk 0.5.0 or later, build a six-die mask on a 1 nm grid. The block fits the annular device using its local bounds and stores the placements in one reference array.

```python
from layouttk import Layer, Layout, hierarchy, shapes, templates

device = Layer(7, 1)
layout = Layout("MASK", dbu_nm=1)
top, die = layout.add_cell("TOP"), layout.add_cell("DIE")
ring = shapes.disk((0, 0), 100, inner_radius=45, vertices=64)
die.add_region(ring, layer=device)
assert templates.add_block(top, die, ((0, 0), (840, 560)),
                           gap=(100, 100), margin=20) == 6

layout.write("mask.oas")
restored = Layout.read("mask.oas", top="TOP")
assert set(hierarchy.dependencies(restored, "TOP")) == {"DIE"}
placed = restored.cell("TOP").region(device)
assert placed.area == 6 * ring.area
assert placed.bounds == ((20, 20), (820, 520))
assert not placed.contains((120, 120))
```

Use `templates.add_range_block` for ordered variants, `templates.add_wafer_grid` for a circular clearance, and `templates.alignment_mark` and `templates.vernier` for marks on process layers. [Mask with alignment marks](https://github.com/zwh42/layouttk/blob/main/docs/en/python-workflows.md#build-a-hierarchical-mask-with-alignment-marks)

## Exchange polygons and masks

- Use `PolygonBatch.from_layout(layout, cell, layer)` for local stored polygons. Use `PolygonBatch.from_region(layout.cell(cell).region(layer))` for filled material in root coordinates, including referenced geometry and hole preservation. `analysis.clip_windows()` can supply a bounded region to pack, and `Layout.clip_file(..., keep_hierarchy=True)` prunes large arrays while retaining interior subcells and compact reference arrays inside each window.
- `batch.to_numpy()` returns `(vertices, indptr)` as native `int64` arrays. Polygon `i` occupies `vertices[indptr[i]:indptr[i+1]]`. Insert new geometry with `PolygonBatch.from_numpy(vertices, indptr).add_to(layout, cell, layer)`. Each ring is independently filled. Array edits only affect the owned or shared buffers until insertion.
- For binary images, use `raster.add_mask(layout, cell, layer, mask, pixel_size=...)` and `raster.to_mask(layout, cell, layer, window, pixel_size=...)`. Row 0 is the top row. The write origin is the image's lower-left corner in cell-local DBU. The read window is expressed in root DBU and its dimensions must divide evenly by the pixel size. `raster.write_png()` uses the optional `layouttk[image]` extra.
- Read back the output and verify the intended layer, top cell and geometry. For fidelity checks use `analysis.compare_layouts()` to inspect geometry, structure, labels, and properties. A successful read alone only verifies that the file can be decoded.

## Edit local vertices and export placed layers

Use a wheel from the current source. Start with the synthetic `chip.oas` and `edge.lyrdb` in [the offline exercise](workflows.en.md). WG is shared. This practice change is intended for all placements.

```python
from layouttk import Layout, SvgClipIndex, review_markers, write_svg_clip

db = Layout.read("chip.oas")
saved = db.polygon_info("WG", 0)
assert saved["referenced"] and saved["points"][2] == [200, 40]
points = [p[:] for p in saved["points"]]
points[2][0] += 10
db.edit_polygon(dict(action="replace", cell="WG", element=0, layer=saved["layer"],
                     expected=saved["points"], points=points))
db.write("modified.oas")
updated = Layout.read("modified.oas")
assert updated.polygon_info("WG", 0)["points"] == points
hit = review_markers(updated, "edge.lyrdb")["locations"][0]
box = hit["window"]
index = SvgClipIndex(updated)
result = write_svg_clip(index, "corner.svg", cell=hit["cell"], layers=[[67, 20]],
                        window=[box[:2], box[2:]])
assert result["paths"] == 1
```

Use `write_layer_view` for .lyp and `write_svg_clip(index, None, ...)` for a dry run. The index owns a snapshot. Recreate it after an edit. `replace_label` edits a stored string in place. `expand_for_gds(limit=...)` and `oas_text_anchors()` return a copy with a report. The latter discards local text styles.

## Change one occurrence

Generate `pair.oas` using [exercise 5](workflows.en.md#5-edit-the-right-guide-only). Read a fresh path from the active snapshot. Keep point coordinates local, before offsets and transforms.

```python
from layouttk import Layout, spatial

db = Layout.read("pair.oas")
hits = spatial.select(db, cell="TOP", source="WG", kind="polygon",
                      layers=[[67, 20]], window=[[590, 90], [820, 150]])
assert hits["count"] == 1 and not hits["truncated"]
src = db.polygon_info("WG", 0)
points = [p[:] for p in src["points"]]
points[2][0] += 10
action = dict(action="replace", cell="WG", element=0, layer=src["layer"],
              expected=src["points"], points=points)
result = db.edit_polygon_at(action, hits["records"][0]["path"])
assert result["created_cells"] == ["WG_U1"]
assert db.polygon_info("WG", 0)["points"] == src["points"]
assert db.polygon_info("WG_U1", 0)["points"] == points
db.write("right-only.oas")
```

A path starts at a true top cell and contains at most 64 steps. The copy budget is 16 MiB. After an edit, query the new revision before choosing another occurrence.

## Read only the desired pairs

```python
import layouttk as lt
scan = lt.scan_layers("chip.oas")
assert scan["top_cells"] == ["TOP"]
scene = lt.SvgClipIndex.from_file("chip.oas", layers=[(67, 20), (67, 21)])
report = lt.write_svg_clip(scene, None, cell="TOP", window=((190, 90), (350, 150)))
assert report["paths"] == 1 and report["labels"] == 1
```

This snapshot keeps references and selected records. Load the complete layout to look up source element indices or write a layout.
