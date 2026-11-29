---
name: layouttk
description: Generate, inspect, edit, extract, clip, compare, or convert GDSII and OASIS layouts with layouttk. Use its local CLI for polygon operations, binary masks, previews, and layout handoff.
---

# layouttk

Start with `layouttk --version` and `layouttk --help`. Use `layouttk <command> --help` or `layouttk <group> <method> --help` for arguments, a working example and the result format. Use `layouttk describe --json` for the local command index, or `layouttk describe --json query bounds` to retrieve only one command’s documentation when supported. Read an embedded guide with `layouttk guide --lang en` or `layouttk guide --lang zh-CN`. The corresponding Markdown is in `docs/en/command-line.md` and `docs/zh-CN/command-line.md` in the archive or source checkout.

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

## Analyze and edit from the CLI

- Use `layouttk boolean a.gds b.oas result.oas --op difference --left-top TOP --right-top TOP --left-layer 67/20 --right-layer 67/20 --output-layer 67/20`. Both inputs need the same grid. The output `TOP` contains the resulting filled polygons.
- Use `layouttk geometry --help` for calculations on JSON coordinates and `layouttk geometry <method> --help` for input examples. Pass `-` as the request filename to use stdin.
- Use `layouttk query bounds chip.oas --cell TOP` for placed bounds, `query elements` for records and `query polygons --placed` for packed material with `vertices` and `indptr`. Use `inventory` to find the cell and layer first.
- Use `layouttk edit --help` for cell, layer and element operations. `layouttk model export chip.oas` shows stored element, repetition and property records. Edits run in order and replace the target only after successful validation and encoding.
- Use `layouttk raster --help` for binary image exchange and PNG output, `layouttk view --help` for SVG or HTML, and `layouttk gds --help` for GDSII units, raw records and hashes. Choose actual commands shown by the installed version.
- Read the report status and check generated files with `inventory`, `verify`, or an independent reader. File-writing commands that finish with empty stdout still report success through the exit code.

## Work with geometry in Python

- Use `Layout.read(path, layers=[Layer(67, 20)], top="TOP")` for selective input. Coordinates are integer DBU. Carry the input `dbu_meters` to any output layout built from its coordinates.
- Use `PolygonBatch.from_layout(layout, cell, layer)` for local stored polygons. Use `PolygonBatch.from_region(layout.cell(cell).region(layer))` for filled material in root coordinates, including referenced geometry and hole preservation. `analysis.clip_windows()` can supply a bounded region to pack.
- `batch.to_numpy()` returns `(vertices, indptr)` as native `int64` arrays. Polygon `i` occupies `vertices[indptr[i]:indptr[i+1]]`. Insert new geometry with `PolygonBatch.from_numpy(vertices, indptr).add_to(layout, cell, layer)`. Each ring is independently filled. Array edits only affect the owned or shared buffers until insertion.
- For binary images, use `raster.add_mask(layout, cell, layer, mask, pixel_size=...)` and `raster.to_mask(layout, cell, layer, window, pixel_size=...)`. Row 0 is the top row. The write origin is the image's lower-left corner in cell-local DBU. The read window is expressed in root DBU and its dimensions must divide evenly by the pixel size. `raster.write_png()` uses the optional `layouttk[image]` extra.
- Read back the output and verify the intended layer, top cell and geometry. For fidelity checks use `analysis.compare_layouts()` to inspect geometry, structure, labels, and properties. A successful read alone only verifies that the file can be decoded.

The local CLI guide documents the version-1 input. Use `docs/en/python-api.md` or `docs/zh-CN/python-api.md` for in-process Python APIs.
