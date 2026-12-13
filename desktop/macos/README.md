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

1. Press **⌘N** for a blank **TOP** cell at 1 nm per DBU. Open **Drawing Settings** at the right of the tool strip. Enter a layer, datatype, grid interval and path width. Click an existing layer in the sidebar to make it active. A new layer appears after the first shape is committed.
2. Drag opposite corners with **Rectangle**. With **Polygon** or **Path**, click each vertex and finish with Return or a double-click. Delete removes the last draft point. Escape cancels. Coordinates snap to integer multiples of the grid interval from the origin. Zooming out reduces the number of visible grid lines.
3. Use **Inspect** to select shape A and Shift-click to select B. The second click can reach a shape beneath A. In the inspector, choose union, intersection, A − B or exclusive OR. Click the **Result layer** value to set the output layer and datatype. This also changes the active drawing layer. **Keep originals** retains both inputs. By default both are replaced, even for an empty result.
4. Drag an already selected shape to preview a move of the entire selection. The dashed outline and ΔX/ΔY show the snapped displacement. Release to commit one undoable edit or press Escape to cancel. Dragging empty space pans the view. For exact signed integer DBU offsets, choose **Move…**. Positive X goes right and positive Y goes up.
5. With one editable shape selected, choose **Edit Vertices…**. Enter integer DBU in the X/Y fields or drag a vertex in the preview to snap it to the grid. Paths use centerline coordinates and a separate width. The editor reads the original geometry from the engine. It never writes back a simplified display contour.
6. Press Delete with the canvas focused to remove the selected geometry. **⌘Z** undoes an edit. **⇧⌘Z** redoes it. **⌘S** or **⇧⌘S** saves a copy to an unused GDSII or OASIS filename. The source file remains unchanged and the current editing session stays open.

Edits apply to the displayed cell definition and all of its placements. Move, vertex editing and deletion require direct, nonrepeated geometry. Booleans require two eligible polygons or rectangles without attached properties. To edit nested geometry, open its definition in **Cells**. **Move Instance…** acts on the first direct reference in the displayed cell, including its descendants. It cannot move a single member of an array. **Edit Label…** changes the text record in its defining cell.

## Select and organize geometry

Use **Marquee** (⌘7) to enclose direct editable shapes completely. A box orders records by index. Hold Shift to add a box. In **Inspect**, Shift-click adds or removes one shape. Repeated Shift-clicks at an overlap reach unselected shapes underneath. A partial frame or a selection above 4,096 shapes cancels the box operation. Zoom in or hide layers before trying again.

Search the layer list by number, datatype or name. The eye toggles one layer. The viewfinder isolates it and **Restore Visibility** returns to the previous mask. Changing visibility clears the selection. To navigate a zoomed cell, enable **Show Navigator** under the magnifying glass and drag in the overview. It appears in **Inspect** or **Pan** when there is room and part of the cell is outside the canvas.

| Inspector action | Effect |
| --- | --- |
| **Transform…** (⇧⌘T) | Rotate 90° or flip horizontally or vertically. Use the default shared center of the polygon vertices and path centerlines, or enter an integer DBU pivot. See [pivot rounding](../engine/README.md#transform-duplicate-and-change-layers). |
| **Duplicate…** (⌘D) | Create independent copies in rows and columns. Counts include the original. Use signed X and Y pitch, nonzero on repeated axes. Limits are 4,096 positions and 4,096 additional shapes. |
| **Change Layer…** (⇧⌘R) | Assign a new layer and datatype to the selection. |
| **Layer Boolean…** (⌥⌘B) | Combine two complete local layers and append to a third distinct layer. Both sources are preserved, including their properties. Visibility is ignored. Paths, circles and repetitions on either input block this operation. Text and instances are ignored. |
| **Insert Ring…** (⌥⌘R) | Enter the ring center, centerline radius, shared width, edge gap and straight bus length. Width and length must be positive and even in DBU. The five filled polygons can be undone together. This produces geometry only. |
| **Check Rules…** (⌥⌘K) | Check grid alignment of polygon vertices and path joints, rectangle and path widths, and spacing between axis-aligned rectangles in the displayed definition. Zero disables a check. Click a reported issue to reveal its layer and zoom to its bounds. |

Rule checks are advisory. A shape may be checked by one rule and skipped by another. Check the skipped count and truncation notice before interpreting the results. Foundry verification still requires the applicable process deck.

## Edit vertices on the canvas

Select one direct polygon or path, then choose **Edit on Canvas** (⇧⌘E). Drag a circle to move a vertex or a diamond to insert one. Zoom in to reveal midpoint handles on short edges. Each release commits a separate undo step and refreshes the handles for the next edit. Click a circle and press Delete to remove the vertex. Escape exits handle mode and cancels an unfinished drag. Undo exits handle mode and reverses one edit. The path handles follow its centerline and preserve the original width.

**Smart Snap** (⇧⌘G) starts enabled. When drawing or dragging a handle, the square marker identifies a vertex and the diamond marks an integer midpoint. Within nine screen points the closest visible target wins, with vertices preferred at equal distances. The shape being reshaped is excluded. Hold Option to use only the grid. Dense views can show **Partial snap targets**. Zoom in or hide layers to narrow the visible set.

## Cells, references and parameterized rings

1. Choose **New Cell…** (⇧⌘N) beside **Cells**, enter a unique printable ASCII name without spaces and draw in the new definition. Use **Back to Parent** (⌘[) to return to your previous view.
2. Choose **Place Instance…** (⇧⌘P). Pick the target definition, enter the origin in DBU and set the counterclockwise angle in degrees. Reflection across X occurs before rotation.
3. Select a placed shape to inspect its direct parent reference. **Edit Instance…** changes that placement's transform. **Remove Instance…** removes the reference while retaining its definition. Arrays are read-only. **Enter Cell** (⌘]) opens the referenced definition. Changes there affect all its placements.
4. Choose **Insert Ring PCell…** (⇧⌘I) for a parameterized ring in a child cell. Use **Edit Ring PCell…** on a recognized instance to change its parameters independently. Other references retain their own settings. **Insert Ring…** (⌥⌘R) still creates ordinary polygons in the displayed cell.

## Inspect a hierarchy

Use **Run DRC…** (⇧⌘K) to inspect placed geometry on one layer throughout the displayed cell and its descendants. Thresholds are in DBU, with area in DBU². Zero disables an individual rule. Click a marker to reveal the layer and zoom to the bounds. Each marker gives the source cell, its record number and the occurrence index in the placed view. Check the coverage details for skipped geometry and calculation limits. These checks are advisory and cover a subset of manufacturing rules.

## Shortcuts

| Action | Keys |
| --- | --- |
| Open, compare | ⌘O, ⇧⌘D |
| Inspect, measure, pan | ⌘1, ⌘2, ⌘3 |
| Rectangle, polygon, path | ⌘4, ⌘5, ⌘6 |
| Fit cell, zoom in, zoom out | ⌘0, ⌘=, ⌘− |
| Grid, labels, inspector | ⌘G, ⌘L, ⌥⌘I |
| Move instance, edit label | ⇧⌘M, ⇧⌘L |

Choose **Canvas Appearance** from the View menu or toolbar options for Light, Dark or Follow System. Light is the default. The selected appearance applies to the workspace and canvas together. Layer visibility affects the preview only. Preflight and saved copies include hidden layers.
