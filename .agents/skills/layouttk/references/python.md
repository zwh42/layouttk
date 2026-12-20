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
