# layouttk on Linux

This desktop editor uses GTK 4.10+, Cairo, Python 3.11+ and the local [Rust engine](../engine/README.md). The viewer uses system Python and never imports a layouttk wheel. From the repository root on Ubuntu 24.04, install the desktop dependencies, build the engine with Rust 1.95+ and launch the viewer.

```sh
sudo apt-get install python3-gi python3-gi-cairo python3-cairo gir1.2-gtk-4.0
cargo build --release --locked --manifest-path desktop/engine/Cargo.toml
desktop/linux/layouttk-viewer tests/fixtures/public_layouts/openebl-mzi.oas
```

The launcher also accepts no arguments. Drop a local file into the window or choose **Open Example** to inspect the [SiEPIC MZI](../../tests/fixtures/public_layouts/README.md). To use a different engine, set `LAYOUTTK_ENGINE` to its absolute path. The launcher looks next for `layouttk-engine` beside the scripts, then in the release build directory.

| Task | Interaction |
| --- | --- |
| Open or compare a file | Ctrl+O or Ctrl+Shift+O |
| Browse definitions | Expand the cell tree. Ctrl+F searches all names. Press Enter for the first match. |
| Change canvas colors | **Canvas Appearance** in the header menu offers **Follow System**, **Light** and **Dark**. Changes repaint the canvas, layer swatches, ruler and selection while preserving the current view. |
| Show or hide layers | Use the layer checkboxes or All and None. Ctrl+B toggles the sidebar. |
| Pan or zoom | Drag, use the arrow keys, or scroll over the desired point. Ctrl++ and Ctrl+− zoom around the center. Ctrl+0 fits the selected cell. |
| Inspect an object | Click a contour or label anchor. The status line shows the instance path, zero-based source record and local bounds. Hover over long text for the full value. |
| Move a placed instance | Select its contour or label and choose **Move Instance** in the header menu (Ctrl+Shift+M). Enter signed integer ΔX and ΔY values in the displayed cell's DBU. |
| Edit a label | Click its anchor, then choose **Edit Label** (Ctrl+E). Review the source cell and record number before applying. |
| Undo or redo | Ctrl+Z and Ctrl+Shift+Z. Ctrl+Y also redoes a change. |
| Save a copy | Ctrl+Shift+S or Ctrl+S. Choose an unused local file name ending in `.gds` or `.oas`. |
| Measure | Ctrl+M toggles the ruler. Click two grid points. Escape clears the readout. |
| Preflight a file | In the header menu choose Check GDSII export or Check OASIS export. The check covers the whole file. |

Preview labels may be shortened or suppressed to avoid overlap. Dashed outlines represent dense arrays. Zoom in to inspect individual instances. Measurements report cursor positions rounded to integer DBU. The engine compares the selected cell across all layers, including hidden layers, on a compatible physical grid. The geometry and stored-record results are independent. When locations are available, select a difference and choose **Show difference**. See the [engine limits](../engine/README.md#resource-bounds) before opening large files.

## Edit scope and file safety

Moving a nested object moves its **first direct parent reference in the displayed cell**. For example, in a view of `TOP` with a path `TOP / DEVICE / PIN`, moving a selected pin changes that placement of `DEVICE` and leaves sibling placements alone. Open `DEVICE` first to move a direct reference inside its definition. Every use of the edited parent definition reflects the change. Individual array members cannot be moved. Positive ΔX goes right and positive ΔY goes up.

**Edit Label** changes a stored TEXT record in its defining cell. All instances of the definition, including repeated labels, show the new text. Enter ASCII without NUL characters. The editor preserves the active viewport and visible layers across changes. Fit the cell again if a moved instance is outside the window. Comparison and conversion checks use the current in-memory document, including pending changes.

The source stays untouched. **Save a Copy** writes the entire layout, including hidden layers. Its extension selects the target encoder. The editor refuses existing files and links, keeps the original document open and retains history. If conversion fails, address the diagnostic or choose the source format. A dot beside the name marks changes since opening or saving a copy. Before closing or replacing a modified document, cancel, discard edits, or save a copy. Undo and redo can return to the last saved revision. The shared [engine](../engine/README.md) retains up to 100 changes with an 8 MiB label budget.

## Smoke tests

With the dependencies above and the release engine in place, run both formats on a virtual display. The smoke test checks light and dark colors with Cairo, drives GTK controls, edits labels, exercises direct movement on the hierarchical sample, checks unsaved-state guards and history, and compares a saved copy to the working layout. All writes go to a temporary directory. A successful check prints `GTK smoke passed` and exits with code 0.

```sh
sudo apt-get install xvfb xauth dbus-x11
for file in sky130-inv.gds openebl-mzi.oas; do
  GSK_RENDERER=cairo xvfb-run -a dbus-run-session -- desktop/linux/layouttk-viewer \
    --smoke-test "tests/fixtures/public_layouts/$file"
done
```
