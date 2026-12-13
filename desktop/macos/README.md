# layouttk on macOS

[简体中文](README.zh-CN.md) · [Desktop manual](../../docs/en/desktop.rst) · [Engine protocol](../engine/README.md)

The native editor uses SwiftUI for the workspace and AppKit for pointer input and drawing. Its bundled Rust process owns the layout, history, and file operations. The app runs on macOS 15 or later without a Python installation.

## Build and test

From the repository root on macOS, use a Swift 6 toolchain with the macOS SDK and Rust 1.95 or later.

~~~sh
bash desktop/macos/build.sh
bash desktop/macos/test.sh
bash desktop/macos/test-canvas.sh
open target/desktop/layouttk.app
~~~

The build produces a locally signed app. The smoke tests exercise the bundled engine, including a Save As round trip. The canvas test sends AppKit events to a hidden test window. Launching the app opens the bundled [SiEPIC photonics example](../../tests/fixtures/public_layouts/README.md). Drop a GDSII or OASIS file onto the canvas to replace it.

## Draw and edit

1. Press **⌘N** for a blank **TOP** cell at 1 nm per DBU. Open **Drawing Settings** at the right of the tool strip. Enter a layer, datatype, grid interval and path width. Control-click an existing layer in the sidebar to make it active. A new layer appears after the first shape is committed.
2. Drag opposite corners with **Rectangle**. With **Polygon** or **Path**, click each vertex and finish with Return or a double-click. Delete removes the last draft point. Escape cancels. Coordinates snap to integer multiples of the grid interval from the origin. Zooming out reduces the number of visible grid lines.
3. Use **Inspect** to select shape A and Shift-click to select B. The second click can reach a shape beneath A. In the inspector, choose union, intersection, A − B or exclusive OR. Click the **Result layer** value to set the output layer and datatype. This also changes the active drawing layer. **Keep originals** retains both inputs. By default both are replaced, even for an empty result.
4. Drag an already selected shape to preview a move of the entire selection. The dashed outline and ΔX/ΔY show the snapped displacement. Release to commit one undoable edit or press Escape to cancel. Dragging empty space pans the view. For exact signed integer DBU offsets, choose **Move…**. Positive X goes right and positive Y goes up.
5. With one editable shape selected, choose **Edit Vertices…**. Enter integer DBU in the X/Y fields or drag a vertex in the preview to snap it to the grid. Paths use centerline coordinates and a separate width. The editor reads the original geometry from the engine. It never writes back a simplified display contour.
6. Press Delete with the canvas focused to remove the selected geometry. **⌘Z** undoes an edit. **⇧⌘Z** redoes it. **⌘S** or **⇧⌘S** saves a copy to an unused GDSII or OASIS filename. The source file remains unchanged and the current editing session stays open.

Edits apply to the displayed cell definition and all of its placements. Move, vertex editing and deletion require direct, nonrepeated geometry. Booleans require two eligible polygons or rectangles without attached properties. To edit nested geometry, open its definition in **Cells**. **Move Instance…** acts on the first direct reference in the displayed cell, including its descendants. It cannot move a single member of an array. **Edit Label…** changes the text record in its defining cell.

## Shortcuts

| Action | Keys |
| --- | --- |
| Open, compare | ⌘O, ⇧⌘D |
| Inspect, measure, pan | ⌘1, ⌘2, ⌘3 |
| Rectangle, polygon, path | ⌘4, ⌘5, ⌘6 |
| Fit cell, zoom in, zoom out | ⌘0, ⌘=, ⌘− |
| Grid, labels, inspector | ⌘G, ⌘L, ⌥⌘I |
| Move instance, edit label | ⇧⌘M, ⇧⌘L |

Choose **Canvas Appearance** from the View menu or toolbar options for Light, Dark or Follow System. The canvas starts in Light. The window controls follow macOS. Layer visibility affects the preview only. Preflight and saved copies include hidden layers.
