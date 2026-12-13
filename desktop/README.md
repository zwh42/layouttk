# Native desktop inspection and editing

The 0.6.0 desktop downloads are read-only. For drawing and editing, use a development archive or build the native client and its private engine together from `codex/desktop-editing`.

[Build and usage](../docs/en/desktop.rst) · [中文指南](../docs/zh-CN/desktop.rst) · [Local protocol](engine/README.md) · [100 million placement benchmark](benchmark.md)

| Component | Responsibilities |
| --- | --- |
| [Shared Rust library](../src/lib.rs) | Decode GDSII and OASIS, preserve signed integer DBU, traverse hierarchy and arrays, query an indexed scene, run encoder preflight and compare geometry and stored records. |
| [Desktop engine](engine/) | Manage the working copy, spatial index, undo history and Save As for each open document. Serve bounded requests from a child process over private pipes. |
| [macOS](macos/) | SwiftUI split view, searchable sidebar, inspector and commands. AppKit and Core Graphics handle magnification, cursor input and drawing. |
| [Windows](windows/) | WPF with Fluent controls, native keyboard commands and vector drawing. |
| [Linux](linux/) | GTK 4, system Python, PyGObject and Cairo. The Python process here is a UI client. |

A client holds camera, layer visibility, selection and ruler state. On a pan it sends a DBU window and scale. The worker prunes unrelated cell bounds and regular array ranges before producing outlines. Keep one frame in flight and discard stale replies. A proxy, a simplified path or an omitted label must never become input for saving or comparison.

A zoomed canvas can show a cell overview. Clicking it recenters the main view at the same scale. On macOS, dragging in the navigator also pans the view. Compute the indicator from the visible canvas, excluding any extra area requested from the engine. Invalidate cached outlines after a document, cell, geometry or visibility change. Cell bounds alone still provide orientation when a complete preview is unavailable.

## Drawing in a cell

Start a blank `TOP` with Command+N on macOS or Ctrl+N on Windows and Linux. At 1 nm per DBU, a snap step of 1000 DBU gives a 1 µm grid. Choose a layer and datatype. Drag opposite rectangle corners, or click polygon vertices or path centerline points and press Return to finish. Escape cancels a draft. Editing a reused cell changes every placement of its definition.

- Keep draft points and ordered selections in the client. Send `draw` with snapped integer DBU points and a positive width for a path. The engine validates the submitted geometry.
- Use `editable` to enable `translate` and `delete` for nonrepeated rectangles, polygons and paths stored directly in the displayed cell. Pass stored element indices. Keep instance movement and text changes separate.
- In Inspect or Select, click a shape and Shift-click to toggle additional shapes. Release Shift, then drag a selected shape to preview a move. Snap the displacement to the grid, preserving the spacing and any original offsets from grid lines. Send a single `translate` on release for a nonzero move. Escape cancels. Drag on empty canvas or use Pan to navigate.
- For **Edit Vertices**, read `geometry` for one local record. Submit `reshape` with its exact polygon vertices or path centerline points and an optional positive path width. The original and replacement have a 4096-point limit each. Preserve layer, properties and path style. Zero-width paths cannot be reshaped.
- For **Edit on Canvas**, load the same `geometry`. Drag a vertex or insert one along an edge. A completed drag sends one `reshape`. Escape cancels without mutating the document.
- **Smart Snap** uses frame `snap_points` from visible direct geometry. Each tuple contains X, Y, source element and kind (0 for a vertex, 1 for an exact integer midpoint). Exclude the edited record. Within 9 screen pixels use the nearest target, preferring a vertex on a tie. Otherwise use the grid. Option or Alt temporarily bypasses object snapping. Commit the previewed coordinate without a second hover query. Respect `snap_truncated` at the 8192-target or 65,536-vertex limit.
- Select A and Shift-click B. For `boolean`, both picks must be distinct and `boolean_eligible`. Use their selection order for `difference` (A minus B). Pass the result layer and `keep_originals` explicitly. Union, intersection, difference and XOR can produce multiple polygons or an empty result. Replacing inputs and adding the result is a single undo step.
- Treat missing eligibility flags as false. Let the engine recheck the records. Never derive new geometry from rendered outlines or array proxies.

The [desktop walkthrough](../docs/en/desktop.rst) draws two 4 × 3 µm rectangles with a 2 × 2 µm overlap. It checks an 8 µm² difference in both file formats against independently constructed boxes. Development archives for macOS, Windows and Linux include `examples/booleans/inputs.oas`, the GDSII equivalent, all four results in both formats and `manifest.json`. To regenerate the [example](examples/boolean_shapes.py) in a new directory, build the engine in release mode and run `python3 desktop/examples/boolean_shapes.py work/booleans` from the repository root.

## Selecting and transforming geometry

**Marquee** selects visible, editable records in the displayed cell whose entire `local_bounds` fit inside the box. Order new matches by record index. Shift adds to the selection. Reject a truncated frame or more than 4096 selected records. Clear stale selections and markers on document, cell or layer visibility changes. Preserve click order for the two-shape Boolean commands.

- `transform` rotates ±90° or reflects left to right (`flip_x`) or top to bottom (`flip_y`). Pass an explicit integer DBU pivot or let the engine derive it from the bounds of all polygon vertices and path centerline points. Confirm four consecutive quarter turns restore the exact coordinates, including when one axis has a half-DBU midpoint.
- `duplicate` counts the original as the first position. Use nonzero signed pitches on repeated axes. It appends independent records by row, column and source index, up to 4096 positions and 4096 new records within the undo budget. `relayer` changes the selected layer pairs in place.
- `layer_boolean` combines all nonrepeated polygons on two distinct source layers in the displayed definition. Ignore text and references. Reject other geometry on either source layer. Append results to a separate layer. Preserve both sources and existing destination records.
- `ring` inserts four filled quadrants and a straight bus below the ring in one edit. Use a centerline radius and an edge-to-edge gap. For ports and connectivity, see [photonics design](../docs/en/photonics-design.rst).
- `inspect_rules` checks a single cell and layer. Report `checked`, `skipped` and `truncated` with the issue markers. Grid checks use vertices and path centerlines, width checks cover axis-aligned rectangles and paths, and spacing checks cover rectangle pairs. This is a local advisory check. Process signoff remains external.

The `examples/workbench` folder in development archives contains `rings.oas` and `masks.oas` and their GDSII counterparts. The [desktop guide](../docs/en/desktop.rst) reproduces the six-ring grid, layer subtraction and three local rule markers. To generate and independently check the examples from a source checkout, build the engine in release mode and run these commands at the repository root with a new output directory.

```sh
python3 desktop/examples/workbench.py work/workbench
uv run --no-project --python 3.11 --with klayout==0.30.14 python desktop/engine/tests/verify_workbench.py work/workbench
```

## Placing cells and checking a hierarchy

Use **New Cell** (Shift+Command+N on macOS, Ctrl+Shift+N on Windows and Linux) to create an empty definition. Draw there, select the parent, then use **Place Instance**. Entering the child and editing its geometry affects every use of that definition.

- `add_cell` takes a unique, nonempty name using printable ASCII without spaces. `place` references an existing definition. Supplying `element` updates only that reference's origin, rotation and reflection. Use absolute DBU in the parent and mirror about the local X axis before rotating counterclockwise. `remove_instance` leaves the child definition intact. Reject cycles, array edits and target changes.
- `instance` inspects the direct parent record. Use `pcell` only when the engine recognizes a complete ring. `ring_pcell` writes five generated polygons into a child and marks one with GDS property 126, version `layouttk:ring:1`. Other readers can display ordinary polygons and references. Parameter edits fork shared definitions. A change of center alone keeps the same target. Verify the marker, geometry and ownership after reading either format.
- `drc` checks one layer under a selected root, including transformed and repeated descendants. Marker bounds use root coordinates. Resolve source record indices against their named cells. Grid uses vertices and path joints. Width covers axis-aligned rectangles and paths, area covers individual simple polygons and spacing covers pairs of simple polygons with axis-aligned edges. Area thresholds are in DBU². Zero disables a check. Report skipped shapes and truncation, including partial coverage of checked shapes. The result is advisory.

The `examples/precision` folder in each development archive contains `ring_bank` and `alignment` in both formats. Use the first to test the six shared references, and the second to test midpoint snapping and the 60 DBU clearance between parent and child geometry. From a release engine build, create a fresh directory and verify it independently.

```sh
python3 desktop/examples/precision.py work/precision
uv run --no-project --python 3.11 --with klayout==0.30.14 python desktop/engine/tests/verify_precision.py work/precision
```

## Editing a working copy

- For **Move Instance**, pass the displayed cell and the selected item's `instance_element`. The engine moves one direct reference by signed integer DBU. It rejects arrays. A nested pick moves the first reference below the displayed cell.
- For **Edit Label**, pass the source `cell` and `element`. The replacement applies to every occurrence of that record. Other records with the same spelling keep their text.
- After an edit, undo or redo, invalidate selections, comparison results and stale frames. Preflight and comparison use the working copy. **Save As** writes the whole layout, including hidden layers, to a new file. It preserves the opening path and undo history. Prompt before discarding unsaved edits.

From the repository root, run the [independent KLayout checks](engine/tests/interop.py) on the built engine.

```sh
cargo build --release --locked --manifest-path desktop/engine/Cargo.toml
uv run --no-project --python 3.11 --with klayout==0.30.14 python desktop/engine/tests/interop.py
```

To verify the packaged exercise, pass one or more extracted `examples/booleans` directories to [the independent checker](engine/tests/verify_boolean_examples.py). It checks the file hashes and compares every layer with geometry constructed in KLayout. On macOS, `bash desktop/macos/test-canvas.sh` exercises AppKit input and the packaged engine in a hidden window.

```sh
uv run --no-project --python 3.11 --with klayout==0.30.14 python desktop/engine/tests/verify_boolean_examples.py work/booleans
```

## Native clients

Use platform controls for file access, keyboard traversal, focus, themes and accessibility. The macOS client follows the [Apple macOS design guidance](https://developer.apple.com/design/human-interface-guidelines/designing-for-macos) for the window, sidebar and toolbar. Keep high-contrast layer swatches accompanied by numeric layer identifiers. Use the same root cells, physical lengths, comparisons and diagnostics on every platform.

When adding a file operation, implement the semantics and tests in Rust first. Add a bounded [engine operation](engine/README.md), then connect the native commands. Keep the CLI, Python library and MCP independent of desktop dependencies. [Desktop CI](../.github/workflows/desktop.yml) checks the engine and native builds against the [licensed fixtures](../tests/fixtures/public_layouts/README.md).
