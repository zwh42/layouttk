# Inspect GDSII and OASIS in 3D

## Inspect the current desktop window

Install the [desktop app](https://github.com/zwh42/layouttk/releases/tag/v0.13.0) for your platform. Open a file, select the cell and layers in 2D, and zoom to the area of interest. Choose **3D View** or press **⌘4** on macOS and **Ctrl+4** on Windows or Linux.

![Native Metal view of the ASAP7 flip-flop, with physical window dimensions, orientation and layer controls](https://raw.githubusercontent.com/zwh42/layouttk/main/docs/images/viewer-3d.png)

The new window holds an independent snapshot of the current DBU window, visible pairs and applied edits. It works with selected layers opened read-only and with macOS design projects. Reopen 3D to include later edits. The toolbar shows the XY size of the window. The default heights and spacing are illustrative. A layer number cannot determine a fabrication process or electrical connectivity.

| Task | Native controls |
| --- | --- |
| Navigate | Drag to rotate, Shift-drag or right-drag to pan, scroll to zoom. With the canvas focused use **1**, **2**, **3** for orbit, top and front, **F** to fit. |
| Inspect a pair | Click a solid or find the pair in **Layers**. Choose **Isolate** or **All**, or change the checkboxes. |
| Adjust height | Edit **Bottom (nm)** and **Thickness (nm)**, then choose **Apply**. A negative bottom is valid. Thickness must be positive. Set spacing to zero and Z scale to 1× for the entered proportions. |
| Cut a section | **X** toggles sectioning. Choose X or Y, drag the slider or enter an absolute integer DBU coordinate and press Enter. **Flip** switches the retained side. |
| See inside | Adjust opacity, press **T** for translucency or **G** for the grid. **Reset** restores the initial snapshot. |

The 3D window runs without a WebView, a browser or a temporary HTML file. Rust clips placed polygons, merges overlapping masks and preserves holes. macOS uses Metal and Linux uses a GTK GLArea with OpenGL 3.3. Both upload a compact buffer once and cut on the GPU. Windows uses WPF Viewport3D and frozen meshes. Camera changes reuse the meshes, while a new cut is computed in the background. Rendering speed depends on the graphics driver. See [reproducible benchmarks](https://github.com/zwh42/layouttk/blob/main/desktop/benchmark.md#native-3d).

## Share an offline HTML view

In the main 2D window choose **Tools → Export 3D HTML…** on macOS, **More → Export 3D HTML…** on Windows and GTK 4, or **File → Export 3D HTML…** on GTK 3. Choose a new filename. This exports the original visible geometry of the current 2D viewport. Camera, clipping, visibility and height changes made inside a 3D window are local to that window. You can export even if native graphics are unavailable.

[Open the interactive ASAP7 example](https://layouttk.readthedocs.io/en/latest/asap7-3d.html) or open `docs/en/_extra/asap7-3d.html` directly from the standalone CLI archive or a checkout. Click a shape to identify its layer. Press **X**, choose **Y**, then click the coordinate and enter `540`. The orange outline marks the cut. Click a colored span below to select its layer in the model.

![ASAP7 flip-flop with a Y cut at 540 DBU and the section plotted along X](https://raw.githubusercontent.com/zwh42/layouttk/main/docs/images/viewer-3d-section.png)

The example uses nine pairs from the [ASAP7 standard-cell library](https://github.com/zwh42/layouttk/blob/main/tests/fixtures/public_layouts/README.md). The layer heights are illustrative. GDSII and OASIS give XY boundaries. Layer numbers alone do not specify a fabrication process, dielectric thickness or connectivity.

Use the [standalone CLI](https://github.com/zwh42/layouttk/releases/tag/v0.13.0) from 0.13.0 or later and run these examples from the extracted CLI directory or the repository root. Each output needs a new filename.

```sh
layouttk view 3d tests/fixtures/public_layouts/sky130-inv.gds inverter.html --format json
```

Open `inverter.html` in a modern browser. The file embeds the geometry, controls and renderer. It works offline without a server or extensions. The viewer uses WebGL 2 where available. The built-in software renderer draws the same triangles when WebGL 2 is unavailable or a large model would run on a known software WebGL adapter.

### Browser controls

| Action | Control |
| --- | --- |
| Rotate, pan, zoom | Drag, Shift-drag or right-drag, scroll. On touchscreens use one finger to rotate and two to pan or pinch. |
| Restore the camera | **1** for 3D, **2** for top, **3** for front, **F** to fit. Arrow keys rotate. Shift with arrows pans. |
| Find and isolate a pair | Search by pair or alias, then press Enter to show matches. Click the eye to toggle visibility, the swatch for color or the row to edit. |
| Separate adjacent layers | Increase **Explode** or **Z scale**. **T** toggles translucency and **G** toggles the grid. |
| Inspect a cut | **X** toggles the section. Choose X or Y, drag the slider or enter an absolute integer DBU coordinate. Flip the retained side with the arrows. |
| Cut at an angle | Click the diagonal line next to **Y**. Drag across the top view and release to return to 3D. The line extends to the window edges, from A to B. Move it parallel to itself with the slider or click the offset and enter a signed distance in DBU. Positive values move left as you face B from A. |
| Read a span | The scale measures distance from the window minimum for an axis cut or from A for a drawn line. Hover a bar for its width along the cut and its unscaled Z range. |
| Save a result | **PNG** captures the current picture, including an active cut. **HTML** saves the original model and initial settings. The download arrow next to **Layer stack** saves current heights as JSON. |

**Sharing a file.** Hiding a layer in the browser leaves it in the HTML. Restrict the data at export time with `--cell`, repeated `--layer` and `--window`. Choose PNG when only a picture is needed. A 3D preview cannot establish file equivalence, device behavior or design-rule compliance.

## Use known layer heights

By default, numeric pairs are sorted by layer and datatype. Broad upper masks start partly transparent to reveal covered detail. The model fits the selected material unless a window is given. The illustrative dimensions depend on that span. To use measurements, supply an array of elevations in nanometres. Save this small **synthetic** example as `stack.json`.

```json
[
  {"layer": [65, 20], "bottom_nm": -20, "thickness_nm": 20},
  {"layer": [66, 20], "bottom_nm":   0, "thickness_nm": 60}
]
```

```sh
layouttk view 3d tests/fixtures/public_layouts/sky130-inv.gds pair.html \
  --layer 65/20 --layer 66/20 --read-layers --stack stack.json --format json
```

Expect `report.view3d` to contain 3 placed shapes, 16 contour vertices, 52 triangles and `window: [320,105,1010,2615]`. The bottom of the first layer is −20 nm. Its top touches the second layer at 0 nm. Use **Explode** at zero and **Z scale** at 1× for an undistorted stack.

- Give every rendered pair exactly one entry. Extra pairs allow reuse across cells. Each pair consists of two unsigned 32-bit integers. Heights must be finite, thickness positive and the top distinguishable from the bottom. Overlapping Z intervals are allowed. No layer subtracts material from another.
- The CLI and browser accept stack files up to 1 MiB. The upload arrow next to **Layer stack** reads a local JSON file. Invalid input leaves the current stack intact. The saved JSON includes all loaded pairs and omits visual spacing, colors and opacity. **Reset** restores the embedded defaults.
- `--lyp colors.lyp` uses numeric KLayout names, colors and visibility. Explicit pairs override visibility. `--read-layers` requires explicit pairs and filters while decoding. Use `layouttk view scan INPUT` first on large files.

## Python and Rust

In a Python 3.11+ environment, run `python -m pip install layouttk==0.13.0`. Use a `Layout` or reuse a `SvgClipIndex` snapshot for several windows. Rebuild the index after editing. Omit the output path to compute only the report.

```python
import json
from pathlib import Path
from layouttk import Layout, SvgClipIndex, write_viewer_3d

index = SvgClipIndex(Layout.read("tests/fixtures/public_layouts/sky130-inv.gds"))
stack = json.loads(Path("stack.json").read_text(encoding="utf-8"))
options = dict(layers=[(65, 20), (66, 20)], stack=stack)
preview = write_viewer_3d(index, **options)
assert preview["triangles"] == 52
assert write_viewer_3d(index, "pair-python.html", **options) == preview
```

In Rust, enable the `viewer` feature, included by `cli` and `python`. The report and `as_bytes()` refer to the same HTML. To publish a new file, call `view.save_new("inverter-rust.html")?`.

```rust
use layouttk::hierarchy::scene::{SceneIndex, Viewer3dOptions};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let layout = layouttk::read("tests/fixtures/public_layouts/sky130-inv.gds", None)?;
    let index = SceneIndex::new(layout)?;
    let solids = index.solids_3d(None, None, Viewer3dOptions::default())?;
    assert!(solids.layers[0].twice_area() > 0);
    let view = index.viewer_3d(None, None, Viewer3dOptions::default())?;
    assert_eq!(view.report.layers.len(), 17);
    assert_eq!(view.as_bytes().len(), view.report.size_bytes);
    Ok(())
}
```

For a native renderer, `SceneIndex::solids_3d` returns merged masks in absolute integer DBU. Each `SolidLayer3d` exposes oriented `contours()`, `twice_area()` and counterclockwise cap `triangles()`. Only layers for which `only_boxes()` is true can be drawn entirely as independent boxes. A rectangular hole disqualifies a layer. The HTML path uses the same masks.

## Flow and MCP

Save the job as `view.json`. Run `layouttk-flow plan view.json` to preview and `layouttk-flow run view.json` to write. Check `report.results[0]` for the mesh counts. To pin the plan, set the job's `sha256` to the returned `input_sha256`. Use `view3d` as the only operation. Put optional `cell` and `limit` on the job, with `window`, `layers`, `stack`, `lyp`, `lyp_sha256`, `tolerance_dbu` and `read_layers` on the step. The optional step `budget_bytes` requires `read_layers`.

```json
{
  "version": 1,
  "input": "tests/fixtures/public_layouts/sky130-inv.gds",
  "output": "pair-flow.html",
  "operations": [{"op": "view3d", "layers": [[65,20],[66,20]], "read_layers": true}]
}
```

For MCP, set the review root to the sample directory. Call `layout_view3d` with `{"path":"sky130-inv.gds","layers":[[65,20],[66,20]],"read_layers":true}`. This returns the report and input digest without writing a file or sending the mesh. Only a server started with `--output-root` exposes `layout_view3d_export`. Repeat the same arguments with a new plain `filename` ending in `.html`, the returned `input_sha256` and any `report.lyp_sha256` as `lyp_sha256`. The read-only extension omits the export tool. Check the server tool list before use.

## Geometry and limits

- Specify a cell unless the layout has exactly one top. Windows use two ordered corners in that cell's integer DBU coordinates, for example `--window=320,105,1010,2615` or `[[320,105],[1010,2615]]` in Python, Flow and MCP. Rust and desktop reports use four values. Rust subtracts the lower window corner in integer DBU before conversion. The desktop buffer uses 32-bit floats normalized by the longer side. Features much smaller than the window can round to the same coordinate. Zoom into a smaller area in 2D and open a fresh 3D snapshot to recover that detail.
- The engine traverses real placements and repetitions. It outlines paths and curves with a default tolerance of 0.25 DBU, snaps to the grid, clips and merges filled contours within each pair. Holes retain their inner walls. The report counts placed shapes before union, vertices on the merged contours, and triangles on both caps and the sides. Text and other zero-area content produce no solids.
- The default and maximum `limit` is 100,000 placed shapes. The viewer allows up to 500,000 contour vertices, 4,096 rendered pairs and a span of 2^41 DBU per axis. Server budgets may be smaller. Empty or oversized selections fail without publishing a partial model. Choose fewer layers or a smaller window. Outputs must be new `.html` files, even with Flow's replace option.
- Visual opacity is composited in layer order. Intersecting translucent solids and subpixel features can be hard to distinguish. Isolate a pair or use a smaller window. Use layout geometry and an independent reader for verification.
