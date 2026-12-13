# layouttk for Windows

The Windows app uses WPF with the system Fluent theme and a local
[layouttk-engine](../engine/) process. It edits a working snapshot and saves new GDSII or OASIS files.
The editor needs no Python installation, web server or network connection.

## Build and run

On Windows x64 install the .NET 10 SDK, Rust 1.95+ with the MSVC toolchain and
Visual Studio C++ build tools. Run PowerShell from the repository root.

```powershell
.\desktop\windows\build.ps1 -Run -Path tests\fixtures\public_layouts\openebl-mzi.oas
```

The script builds the Rust engine and publishes the self-contained app in
`target/windows`. Keep the whole directory together. Launch `Layouttk.exe`
with an optional layout path. The app looks for `layouttk-engine.exe` next to
itself or in the source tree's release build. For development, set
`LAYOUTTK_ENGINE` to a trusted absolute executable path to override this.
The example is the [SiEPIC openEBL interferometer](../../tests/fixtures/public_layouts/README.md).

## Inspect a layout

- Open with **Ctrl+O** or drop a file. Choose a cell in the tree and toggle
  layers. The initial view uses the first top cell. Use **Ctrl+F** to find a
  cell by name and **Ctrl+L** to find a layer by number, datatype or name.
  Filtering the list leaves visibility unchanged. Click the eye beside a
  layer to isolate it, then **Restore visible layers** to return to the
  previous mask.
- The appearance selector in the footer follows Windows app colors by default. Choose
  **Light** or **Dark** to override the viewport and layer swatches. The
  surrounding Fluent controls continue to follow Windows. Switching colors
  preserves the selected shape, active ruler, camera and visible layers.
- Drag to pan and use the wheel to zoom around the pointer. Click a shape
  for its source cell, element index, instance path and bounds. Dashed
  outlines stand for arrays. Zoom in before measuring individual features.
- With the viewport focused, use the arrow keys to pan, **+** and **−** to zoom,
  **F** to fit and **Enter** to select the center. When the cell exceeds the
  viewport, click the top-right overview to recenter without changing zoom.
  The overview uses cached full-cell contours when available and otherwise
  shows the cell bounds. It hides in small viewports.
- Press **M** and choose two points for a straight-line distance. Press
  **Escape** to clear the ruler. Measurements are pointer estimates in DBU
  and physical units, independent of text presentation.
- **Compare** checks the selected cell and its descendants against a second
  file on a compatible grid. Use a listed difference to focus the canvas.
  **Preflight** checks encoding of the whole document in the selected target
  format. Both checks include hidden layers. Open **Checks** in the inspector
  for the results and location buttons.
- **Tools → Inspect rules…** reports advisory checks on one local layer,
  including hidden geometry. Grid checks use polygon vertices and path
  joints. Width checks cover rectangles and paths. Spacing covers pairs of
  axis-aligned rectangles. Enter integer DBU and set a rule to zero to disable
  it. A record can contribute to both checked and skipped counts when only
  some rules apply. Check the coverage and truncation status, then click an
  issue to fit and highlight its bounds. Foundry verification is separate.

## Create and draw

- **Ctrl+N** starts a blank `TOP` cell with 1 nm per DBU. In an open document,
  choose a cell in the hierarchy. Changes affect all placements of that cell.
- Enter the layer number and datatype under **Output layer** below the layer
  list or click a numeric layer label. A new pair appears in the list after the first shape is added. The
  checkbox controls visibility. Drawing and Boolean operations reveal their
  output layer.
- Set **Grid** to a positive integer step in DBU. The default is 1. Snapping
  uses the nearest grid multiple on each axis, with ties rounded away from
  zero. The viewport can show a coarser multiple at low zoom. The toolbar
  overflow menu holds any controls that do not fit the window.
- Press **R** and drag opposite corners for a rectangle. Press **P** for a
  polygon or **L** for a path. Click each vertex, then double-click the final
  point or press **Enter**. Press **Escape** to cancel and return to selection.
  Paths use **Width** in DBU. Choose a positive even width for OASIS.
- **Tools → Ring resonator…** inserts a ring and a straight bus below it.
  Set the center, centerline radius, shared width, edge gap and bus length
  in DBU. The width and length must be even and the bus must span the
  outer diameter. The engine creates filled polygons as one edit and the
  viewer fits the cell. This geometry carries no PDK or optical model.
- Press **H** to pan or **V** to select. **Shift+click** toggles additional
  editable shapes. A second click with Shift can reach an underlying shape.
  With two shapes the inspector shows A first and B second.
- Press **B** for **Marquee**. Drag around entire bounds of visible direct
  editable shapes. Hold **Shift** to extend the selection. New records join
  in element-index order. A truncated or stale frame and a selection over
  4,096 records leave the previous selection unchanged.

## Edit a working copy

- Select direct, nonrepeated polygons, rectangles or paths.
  In **Select**, drag an already selected shape without holding Shift.
  The preview shows the displacement snapped to the grid. Release to move
  all selected shapes in one undoable step or press **Escape** to cancel.
  Dragging empty space pans the view. **Pan** also pans over selected shapes.
  **Translate…** accepts exact signed integer offsets in DBU. **Delete**
  removes the selection and its attached properties.
- For a single shape, **Edit Vertices…** reads the stored polygon vertices or
  path centerline. Enter one `X,Y` pair per line, omitting the closing vertex.
  Positive-width paths also expose the width. Editing is limited to 4,096
  vertices per shape.
- **Transform…** rotates by 90° or flips the selection left/right or
  top/bottom. Leave both pivot coordinates blank to share the center of
  the polygon vertices and path joints. The engine adjusts quarter-turns
  to preserve integer DBU coordinates. Enter both X and Y for a fixed pivot.
- **Duplicate…** (**Ctrl+D**) appends independent copies. Counts include
  the original. Use signed nonzero pitches on repeated axes. A 2 × 1
  arrangement makes one extra copy. The limits are 4,096 positions and
  4,096 new records.
- **Move to…** changes the selected shapes to the current output layer
  and datatype in place.
- **Selection Boolean** takes two local rectangles or polygons without properties.
  Choose **Union**, **Intersection**, **Difference (A − B)** or **XOR**.
  Verify the output pair in **Apply to…**. With **Keep originals** unchecked,
  both inputs are removed even if the result is empty. The result may contain
  multiple polygons. See the [engine limits](../engine/README.md).
- **Tools → Layer Boolean…** combines the direct polygons on two distinct
  source layers and appends to a third layer. This includes hidden geometry.
  Existing records and their properties stay intact. Text and instances are
  ignored. Unsupported geometry on either source layer blocks the operation.
- Pick a shape in an instance and choose **Move instance…** in the inspector.
  The dialog identifies the direct reference by its zero-based record number in
  the viewed cell, even if you picked geometry several levels below. Enter
  signed integer offsets in DBU. Positive X moves right and positive Y moves up. If you edit a child
  cell, every placement of that child reflects the edit. Moving a single
  array member is unsupported.
- Pick a label and choose **Edit label…**. Check the defining cell and record
  in the dialog. Replacement text must be ASCII without NUL. Changes apply
  to every placement and repetition of the stored label.
- Use **Ctrl+Z** to undo or **Ctrl+Y** to redo. The camera and layer mask stay
  in place. Preflight and comparison operate on the current working copy.
- Press **Ctrl+Shift+S** for **Save As…**, then choose a new name and format.
  Existing files are protected. The original stays open with its undo history.
  An asterisk indicates changes since the original or most recent saved copy.
  Before closing or opening a different layout, choose **Yes** to save a
  new copy, **No** to discard changes or **Cancel** to keep working.

## Windows smoke test

This command starts WPF and checks document loading, rendering, layer hiding,
light and dark colors, selection, ruler, zoom, self-comparison and preflight. On the two public samples it also checks
label edits, undo/redo, viewport and layer preservation, copy readback and
overwrite refusal. The interferometer exercises a 29, −36 DBU instance move.
The test also creates a blank layout, checks grid snapping, draws all three
shape types, selects overlapping inputs in order and exercises stored vertex
editing, snapped dragging, cancellation, translation, deletion and all four
Boolean operations. It covers marquee safety, layer isolation, search,
overview navigation, transformation, duplication, layer changes, layer
Booleans, ring geometry and local rule diagnostics. It verifies both GDSII
and OASIS output against the working geometry.
The test exits with code 1 on failure.

```powershell
foreach ($file in 'sky130-inv.gds', 'openebl-mzi.oas') {
  $app = Start-Process target/windows/Layouttk.exe -PassThru -Wait `
    -ArgumentList '--smoke-test', "tests/fixtures/public_layouts/$file"
  if ($app.ExitCode -ne 0) { throw "Smoke test failed for $file" }
}
```
