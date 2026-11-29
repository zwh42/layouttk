---
name: layouttk
description: Generate, inspect, extract, convert, or verify GDSII and OASIS layouts with layouttk. Use for hierarchy-aware layer selection, NumPy or PyTorch polygon exchange, and converting between binary images and layout layers.
---

# layouttk

Use `layouttk --help` to discover the local CLI. In a source checkout, `cargo run --locked -- <subcommand>` runs the checked-out CLI. For scripted construction, geometry comparison, windows, or array manipulation, use `import layouttk` with the `layouttk[numpy]` or `layouttk[torch]` extra when needed.

## Work with files

- Scan a file with `layouttk inventory chip.oas --top TOP --layer 67/20` for stored counts, local repetition counts, and cell dependencies.
- Verify two files with `layouttk verify a.gds b.oas --left-top TOP --right-top TOP`. Read JSON for independent stored and placed geometry results.
- Clip placed material directly with `layouttk clip chip.oas roi.oas --top TOP --layer 67/20 --window=0,0,1000,800`. Read the JSON mapping from windows to flat output cells.
- Inspect using `layouttk inspect chip.oas`. Its JSON reports the DBU in meters, roots, layer/type pairs, and stored record counts.
- Extract using `layouttk extract chip.oas metal.gds --top TOP --layer 67/20`. Repeat `--layer` for multiple pairs. Selection keeps placement records and their cell definitions.
- Check conversion using `layouttk check chip.oas --to gds --json`. Read `can_write` and inspect the diagnostic `field`, `cell`, `element`, `layer`, and `reason`. A failed conversion preserves the destination. `--regrid-factor 2` is an exact physical-grid refinement for an odd-DBU PATH width when writing OASIS.
- Generate simple hierarchical layouts using `layouttk create spec.json target.oas` or `layouttk create - target.gds` with JSON on stdin. A minimal spec is below. If the installed CLI lacks `create`, use the source checkout or the Python `Layout` API.

```json
{"version":1,"name":"MASK","dbu_nm":1,"cells":[{"name":"TOP","elements":[{"kind":"rectangle","layer":[67,20],"corner1":[0,0],"corner2":[100,40]}]}]}
```

## Work with geometry in Python

- Use `Layout.read(path, layers=[Layer(67, 20)], top="TOP")` for selective input. Coordinates are integer DBU. Carry the input `dbu_meters` to any output layout built from its coordinates.
- Use `PolygonBatch.from_layout(layout, cell, layer)` for local stored polygons. Use `PolygonBatch.from_region(layout.cell(cell).region(layer))` for filled material in root coordinates, including referenced geometry and hole preservation. `analysis.clip_windows()` can supply a bounded region to pack.
- `batch.to_numpy()` returns `(vertices, indptr)` as native `int64` arrays. Polygon `i` occupies `vertices[indptr[i]:indptr[i+1]]`. Insert new geometry with `PolygonBatch.from_numpy(vertices, indptr).add_to(layout, cell, layer)`. Each ring is independently filled. Array edits only affect the owned or shared buffers until insertion.
- For binary images, use `raster.add_mask(layout, cell, layer, mask, pixel_size=...)` and `raster.to_mask(layout, cell, layer, window, pixel_size=...)`. Row 0 is the top row. The write origin is the image's lower-left corner in cell-local DBU. The read window is expressed in root DBU and its dimensions must divide evenly by the pixel size. `raster.write_png()` uses the optional `layouttk[image]` extra.
- Read back the output and verify the intended layer, top cell and geometry. For fidelity checks use `analysis.compare_layouts()` to inspect geometry, structure, labels, and properties. A successful read alone only verifies that the file can be decoded.

Read the [CLI generation reference](../../../docs/agent-workflows.zh-CN.md#从-json-生成版图) for the full version-1 input, or the [Python API reference](../../../docs/en/python-api.md) for more operations.
