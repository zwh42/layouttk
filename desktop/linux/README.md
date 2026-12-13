# layouttk on Linux

This desktop editor uses GTK 4.10+, Cairo, Python 3.11+ and the local [Rust engine](../engine/README.md). It uses system Python and never imports a layouttk wheel. From the repository root on Ubuntu 24.04, install the desktop dependencies, build the engine with Rust 1.95+ and launch the editor.

```sh
sudo apt-get install python3-gi python3-gi-cairo python3-cairo gir1.2-gtk-4.0
cargo build --release --locked --manifest-path desktop/engine/Cargo.toml
desktop/linux/layouttk-viewer tests/fixtures/public_layouts/openebl-mzi.oas
```

The launcher also accepts no arguments. Drop a local file into the window or choose **Open Example** to inspect the [SiEPIC MZI](../../tests/fixtures/public_layouts/README.md). To use a different engine, set `LAYOUTTK_ENGINE` to its absolute path. The launcher looks next for `layouttk-engine` beside the scripts, then in the release build directory.

| Task | Interaction |
| --- | --- |
| Start a layout | Ctrl+N creates an empty `TOP` cell at 1 nm per DBU. The initial view spans 10,000 DBU along its shorter side. |
| Open or compare a file | Ctrl+O or Ctrl+Shift+O |
| Create a cell | Ctrl+Shift+N or the plus beside **Cells** creates an independent empty definition and opens it. |
| Place a cell | Ctrl+Alt+P opens **Place Instance**. Choose a child, its origin, a rotation in degrees and whether to reflect across the X axis before rotating. |
| Enter and leave a definition | Select a placement, press Ctrl+] to **Enter Cell**, then Ctrl+[ or the back arrow to return to its parent and restore the prior camera. The header shows the current path. |
| Browse definitions | Expand the cell tree. Ctrl+F searches all names. Press Enter for the first match. |
| Change canvas colors | **Canvas Appearance** in the header menu offers **Follow System**, **Light** and **Dark**. Changes repaint the canvas, layer swatches, ruler and selection while preserving the current view. |
| Show or hide layers | Ctrl+B toggles the left sidebar. Ctrl+Shift+F searches layer numbers, datatypes and names without changing visibility. Use the checkboxes, **All** or **None**. The focus icon isolates one layer. The highlighted pencil shows the current drawing layer. **Restore** reinstates the previous visibility mask. |
| Choose a tool | Ctrl+1 through Ctrl+6 select **Select**, **Pan**, **Rectangle**, **Polygon**, **Path** and **Measure**, respectively. Ctrl+7 chooses **Marquee**. |
| Inspect the selection | Ctrl+I toggles the right Inspector. It shows cell or selection properties, relevant commands and drawing settings. **Tools** also provides the editing commands. |
| Set drawing parameters | In the Inspector, enter **Layer** and **Datatype**, or click the pencil on an existing layer. Enter a positive integer **Snap grid** and **Path width** in DBU. |
| Snap precisely | **Snap** (Ctrl+Shift+G) starts on. While drawing or dragging a vertex, hold Alt to bypass object snapping and keep the grid. |
| Draw | Drag a rectangle or click its opposite corners. For a polygon or path, click successive vertices, then double-click the endpoint or press Return. Backspace removes the last point. Escape cancels the draft. |
| Pan or zoom | Drag with **Pan**, middle-drag from any tool, use arrow keys, or scroll over the desired point. Ctrl++ and Ctrl+− zoom around the center. Ctrl+0 fits the selected cell. Zooming in shows a small overview when there is room. Click in the overview to recenter without changing zoom. |
| Inspect an object | Click a contour or label anchor. The status line shows the instance path, zero-based source record and local bounds. Hover over long text for the full value. |
| Select several shapes | With **Marquee** (Ctrl+7), drag a box around complete shapes. Shift+drag adds shapes. Shift+click toggles shapes in **Select**. The order of newly enclosed shapes follows their element numbers. |
| Transform the selection | **Transform** offers **Rotate 90° Left** (Ctrl+R), **Rotate 90° Right** (Ctrl+Shift+R) and flips left–right or top–bottom. Leave both pivot fields blank for the common center, or enter both coordinates in DBU. |
| Make an array | Ctrl+D opens **Duplicate**. Counts include the original. Signed pitches give the X displacement per column and Y displacement per row. Copies are independent records. |
| Change the layer | Ctrl+L assigns selected shapes to a layer and datatype, including a new pair. |
| Combine polygons | Select the first shape A. Shift+click the second shape B. Ctrl+Shift+B opens **Boolean**. Choose the operation, output layer, datatype and whether to **Keep originals**. |
| Combine layers | Ctrl+Alt+B opens **Layer Boolean**. Choose two distinct layers of direct polygons and a separate output layer. Source polygons are retained, including hidden layers. The result is appended to the destination. |
| Insert a ring | Ctrl+Alt+R creates a ring resonator and a straight bus below it from center coordinates, radius, width, edge gap and bus length in DBU. The viewport fits the result. |
| Inspect local geometry | Ctrl+Alt+I opens **Check Geometry**. Choose a layer and thresholds, using zero to disable an individual rule. Click a marker in the Inspector to zoom to its bounds. |
| Move or delete shapes | With **Select**, drag a selected shape to preview the move. The offset snaps to multiples of **Snap grid**. Release for a single undoable edit or press Escape to cancel. Ctrl+T opens **Translate** for signed integer ΔX and ΔY offsets. Press Delete with canvas focus to remove them. |
| Edit on the canvas | Select one direct shape and press Ctrl+Alt+E. Drag a vertex and release to commit. Click a midpoint diamond to insert a vertex. Select a vertex and press Delete to remove it. Each change is separately undoable. Handles stay active for the next edit. Escape cancels a drag or exits the mode. **Done Editing** also exits. |
| Change a shape | Select one shape and press Ctrl+Shift+E for **Edit Vertices**. Enter one signed integer `x,y` pair per line in DBU. A path uses its centerline and a separate width. Omit the repeated closing vertex of a polygon. |
| Edit a placement | Select a reference and use **Edit Instance** (Ctrl+Shift+P) to change its origin, rotation or reflection. **Remove Instance** removes only that placement and retains the child definition. |
| Edit a ring parametrically | Ctrl+Alt+C inserts a **Ring PCell**. Select one of its shapes and press Ctrl+Shift+C to edit that placement using the stored parameters. |
| Check placed geometry | Ctrl+Alt+K opens **Run DRC** for the displayed hierarchy. Enter thresholds in DBU and area in square DBU. Zero disables an individual check. Click a result to show its bounds and source records. |
| Move a placed instance | Select its contour or label and choose **Move Instance** in **Tools** (Ctrl+Shift+M). Enter signed integer ΔX and ΔY values in the displayed cell's DBU. |
| Edit a label | Click its anchor, then choose **Edit Label** (Ctrl+E). Review the source cell and record number before applying. |
| Undo or redo | Ctrl+Z and Ctrl+Shift+Z. Ctrl+Y also redoes a change. |
| Save a copy | Ctrl+Shift+S or Ctrl+S. Choose an unused local file name ending in `.gds` or `.oas`. |
| Measure | Ctrl+M toggles the ruler. Click two grid points. Escape clears the readout. |
| Preflight a file | In the header menu choose Check GDSII export or Check OASIS export. The check covers the whole file. |

Dense overview frames with more than 20 labels show only selectable text anchors. Zoom in or turn on **Show Dense Labels** in the header menu for expanded text. Overlapping labels may still be suppressed. Dashed outlines represent dense arrays. Zoom in to inspect individual instances. Measurements report cursor positions rounded to integer DBU. The engine compares the selected cell across all layers, including hidden layers, on a compatible physical grid. The geometry and stored-record results are independent. When locations are available, select a difference and choose **Show difference**. See the [engine limits](../engine/README.md#resource-bounds) before opening large files.

## Draw and combine shapes

Draw in the displayed cell. Smart Snap looks for the nearest visible direct vertex or integral midpoint within nine screen pixels and prefers a vertex on a tie. When dragging a vertex, the shape being edited cannot snap to itself. If no target is near, the point snaps to a multiple of **Snap grid** measured from the origin. A partial target list limits object snapping to the points returned by the engine. The canvas may skip grid lines at low zoom. Entering an unused layer and datatype adds that pair when the first shape is committed. Drawing reveals its destination layer. Hidden layers stay in the saved file.

The packaged example `examples/booleans/inputs.gds` contains overlapping rectangles on 1/0 and 2/0. Select 1/0 as A and Shift+click 2/0 as B. When the two overlap, Shift+click can pick B beneath A. Choose **Boolean**, **Difference** and output 3/0. **A − B** removes the overlap from A. The other choices are union, intersection and XOR. By default the result replaces both inputs, even if the result is empty. Enable **Keep originals** to retain the sources. Undo reverts the whole operation. Compare against the supplied output samples with **Keep originals** enabled.

## Workbench exercises

The package includes `examples/workbench/rings.gds` and `masks.gds`, matching OASIS layouts, and a bilingual walkthrough. Use **Marquee** on the lower-left resonator to select its four quadrants and bus, rotate the group, then undo. Selections are limited to 4,096 editable shapes. Marquee excludes hidden layers and partial shapes and refuses a truncated viewport. Zoom in before trying again.

The default pivot uses polygon vertices and path centerlines. Flips preserve the exact midpoint. Rotations preserve it when both coordinates are integers or both are half integers. If only one coordinate is a half integer, the engine picks the adjacent integer with the same parity as the other coordinate.

In the masks exercise, check layer 10/0 with grid 10, minimum width 100 and minimum spacing 100. The expected markers show width 80, spacing 60 and a grid offset of 3 DBU. The local advisory checks cover vertices and path joints for grid alignment, rectangles and paths for width, and axis-aligned rectangles for spacing. Checked and skipped counts may overlap when only some rules apply. Review the incomplete-coverage and truncation notices. These checks cannot establish foundry compliance.

## Precision exercises

The package includes `examples/precision/alignment.gds` and `ring_bank.gds` plus matching OASIS files and a bilingual guide.

* In `alignment`, zoom into the left feed and select the path at (−13000, −5700). Choose **Edit on Canvas**. Drag its right endpoint onto the adjacent rectangle’s edge midpoint (−10000, −5700). The width stays 500 DBU. Vertex handles come from the stored polygon or path centerline. Midpoint diamonds are shown only on edges with integer midpoints and at least 24 screen pixels of length.
* For `alignment` run **DRC** on 10/0 with minimum area 200000 DBU² and spacing 100 DBU. Set grid and minimum width to zero. The two expected markers are a 160000 DBU² square and a 60 DBU gap between that square and a bus in a child cell. Review the source paths and coverage counts. This advisory check cannot establish foundry compliance.
* In `ring_bank`, select the lower-left bus at (0, −5700), then **Edit Ring PCell**. Change the radius to 4800 DBU and gap to 400 DBU. The remaining five placements retain the original radius of 5000 DBU and gap of 200 DBU. Undo restores the original shared definition. **Ring Resonator** continues to insert ordinary flat geometry.

## Edit scope and file safety

Drawing, translation, transforms, duplication, layer changes, deletion and vertex editing affect the displayed definition and all of its placements. Geometry edits require direct, nonrepeated shapes. **Boolean** on a selection requires exactly two independent, eligible polygons or rectangles. For nested shapes, open their defining cell before editing. The editor reads vertices from the engine so dense outlines and preview geometry never become edit coordinates.

Selecting a nested object for a placement edit targets its **first direct parent reference in the displayed cell**. For example, in a view of `TOP` with a path `TOP / DEVICE / PIN`, moving a selected pin changes that placement of `DEVICE` and leaves sibling placements alone. Open `DEVICE` first to move a direct reference inside its definition. Every use of the edited parent definition reflects the change. Individual array members cannot be edited or removed. The reference target and magnification are fixed in **Edit Instance**. **Enter Cell** changes the editing scope to the shared child definition. Its edits affect every placement. Positive ΔX goes right and positive ΔY goes up.

**Edit Label** changes a stored TEXT record in its defining cell. All instances of the definition, including repeated labels, show the new text. Enter ASCII without NUL characters. The editor preserves the active viewport and visible layers across changes. Fit the cell again if a moved instance is outside the window. Comparison and conversion checks use the current in-memory document, including pending changes.

The source stays untouched. **Save a Copy** writes the entire layout, including hidden layers. Its extension selects the target encoder. The editor refuses existing files and links, keeps the original document open and retains history. If conversion fails, address the diagnostic or choose the source format. A dot beside the name marks changes since opening or saving a copy. Before closing or replacing a modified document, cancel, discard edits, or save a copy. Undo and redo can return to the last saved revision. The shared [engine](../engine/README.md) retains up to 100 changes with an 8 MiB history budget.

## Smoke tests

With the dependencies above and the release engine in place, run both formats on a virtual display. The smoke test checks light and dark colors with Cairo, drives GTK controls, edits labels, exercises direct movement on the hierarchical sample, checks unsaved-state guards and history, and compares a saved copy to the working layout. It then creates a new layout, draws all three shape types, checks the four Boolean operations with overlapping selections, checks drag previews, cancellation, numeric translation and deletion of pairs, edits a path centerline and width, and writes both file formats. It also verifies layer search and isolation, batch transforms, array duplication, layer changes, layer Boolean, rule markers, ring generation and overview navigation. Precision checks exercise snapped and cancelled path drags, new-cell undo, placement editing and removal, parent navigation, marker sources, editable ring parameters and undo from inside a generated definition. All writes go to a temporary directory. A successful check prints `GTK smoke passed` and exits with code 0.

```sh
sudo apt-get install xvfb xauth dbus-x11
for file in sky130-inv.gds openebl-mzi.oas; do
  GSK_RENDERER=cairo xvfb-run -a dbus-run-session -- desktop/linux/layouttk-viewer \
    --smoke-test "tests/fixtures/public_layouts/$file"
done
```
