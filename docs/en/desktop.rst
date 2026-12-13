Native desktop inspection and editing
=====================================

The read-only 0.6.0 viewer opens GDSII and OASIS for measurement, instance
tracing and comparison. It runs locally without a browser, server or MCP.
The Python package and CLI still work without a display.

To draw and edit, use a development archive built from ``codex/desktop-editing``
or compile that branch locally. The 0.6.0 downloads below support inspection only.

Download the 0.6.0 preview
---------------------------

The viewer ships separately from the Python package and CLI. Choose a
desktop archive from the `GitHub release <https://github.com/nanoOPC/layouttk/releases/tag/v0.6.0>`_,
check its digest against ``SHA256SUMS`` and extract it. Keep the viewer and
its private ``layouttk-engine`` together.

* `macOS arm64 ZIP <https://github.com/nanoOPC/layouttk/releases/download/v0.6.0/layouttk-desktop-macos-arm64.zip>`_.
  Open ``layouttk.app`` on Apple Silicon with macOS 15 or later.
  The preview is ad hoc signed and has no Apple notarization.
* `Windows x64 ZIP <https://github.com/nanoOPC/layouttk/releases/download/v0.6.0/layouttk-desktop-windows-x64.zip>`_.
  Run ``Layouttk.exe`` from the extracted directory. The unsigned package
  includes the .NET runtime.
* `Linux x86_64 tar.gz <https://github.com/nanoOPC/layouttk/releases/download/v0.6.0/layouttk-desktop-linux-x86_64.tar.gz>`_.
  Install the GTK dependencies below, then run ``./layouttk-viewer`` in the
  extracted directory. This archive includes a compiled engine.

Build from source and use the viewer
------------------------------------

For a local editor build, check out ``codex/desktop-editing`` and build the native
client and its engine from that checkout. To reproduce the read-only viewer,
use the `0.6.0 source tree <https://github.com/nanoOPC/layouttk/archive/refs/tags/v0.6.0.tar.gz>`_.
Run the commands for your platform at the source root with Rust 1.95 or later.
If you downloaded a desktop archive, skip compilation.

**macOS 15 or later** uses Swift 6, SwiftUI, AppKit and Core Graphics.
Install Xcode or the command line tools with Swift 6. The build creates
an ad hoc signed app for the host architecture.

.. code-block:: sh

   bash desktop/macos/build.sh
   bash desktop/macos/test.sh
   open target/desktop/layouttk.app

The bundled SiEPIC interferometer opens on launch. Use Command+O or drop a file.
Search the sidebar for a cell or right-click a layer to show it alone.
Drag on empty canvas to pan, use the wheel or pinch to zoom, and press Command+0 to fit.
Command+1 selects the inspection tool. Option+Command+I toggles the inspector.
Press Command+2, then drag or pick two points to measure. Hold Shift to constrain
the axis. With canvas focus use arrows to pan and Return to pick the center.
Escape clears the selection. Shift+Command+D compares a second file.

**Windows x64** uses WPF and Fluent controls. Install the .NET 10 SDK,
Rust with the MSVC toolchain and Visual Studio C++ build tools. In PowerShell
run the following command. Keep the entire ``target/windows`` directory
together when launching ``Layouttk.exe`` again.

.. code-block:: powershell

   .\desktop\windows\build.ps1 -Run -Path tests\fixtures\public_layouts\openebl-mzi.oas

Use Ctrl+O to open a file and the wheel to zoom. With the canvas focused
press F to fit or M to measure between two points. Use **Compare** for
differences and **Preflight** to check encoding.

**Linux** uses system Python 3.11+, GTK 4.10+, PyGObject and Cairo.
The viewer runs independently of the layouttk wheel. On Ubuntu 24.04 run

.. code-block:: sh

   sudo apt-get install python3-gi python3-gi-cairo python3-cairo gir1.2-gtk-4.0
   cargo build --release --locked --manifest-path desktop/engine/Cargo.toml
   desktop/linux/layouttk-viewer tests/fixtures/public_layouts/openebl-mzi.oas

To make a portable Linux archive for the build machine’s architecture, run
``bash desktop/linux/build.sh``. The script prints the archive path.

Use Ctrl+O to open, Ctrl+F to find a cell, Ctrl+0 to fit, Ctrl+M to toggle
the ruler and Ctrl+Shift+O to compare. The header menu offers conversion checks.

Choose a canvas appearance (development builds)
-----------------------------------------------

Use the **View** menu on macOS, the **Canvas** list in the Windows inspector
or **Canvas Appearance** in the Linux header menu. Follow the system or
choose a light or dark canvas. The layer swatches, ruler and difference
outlines change together. The viewport, layer visibility and selection stay
in place. The choice has no effect on layer numbers, layout data or exports.

Draw in a cell (development builds)
-----------------------------------

Press Command+N on macOS or Ctrl+N on Windows or Linux to start an empty
``TOP`` at 1 nm per DBU. New shapes belong to the displayed cell. If you
open a reused cell for editing, all its placements reflect the change.
Set a layer number and datatype, such as ``1/0``. You can enter a new pair.
The snap step defaults to 1 DBU. Changing it affects drawing coordinates
and leaves the physical size of a DBU unchanged.

* **macOS** uses Command+1 for Inspect, Command+2 for Measure, Command+3
  for Pan, Command+4 for Rectangle, Command+5 for Polygon and Command+6
  for Path. Use the drawing settings beside the tools for layer, datatype,
  snap step and path width.
* **Windows** uses V for Select, H for Pan, R for Rectangle, P for Polygon,
  L for Path and M for Measure when the canvas has focus. Set the layer,
  datatype, grid and path width in the toolbar.
* **Linux** uses Ctrl+1 through Ctrl+6 for Select, Pan, Rectangle, Polygon,
  Path and Measure, respectively. Set the layer, datatype, grid and path
  width in the sidebar.

Drag between opposite corners for a rectangle. For a polygon click at least
three vertices, leaving the closing edge to the editor. Avoid repeated
vertices, crossings and self-contact. For a path set a positive integer
width in DBU and click at least two points along its centerline.
Consecutive segments must have nonzero length and must not double back.
Double-click the final point or press Return after the last click to finish.
Escape cancels the draft.

Move or delete local shapes
~~~~~~~~~~~~~~~~~~~~~~~~~~~

Switch to Inspect or Select. Click a shape and optionally Shift-click a
second. Release Shift, then drag either selected shape to preview the move.
Release the mouse button to apply the move in one undo step, or press Escape
during the drag to cancel. Drag on empty canvas or use Pan to move the view.

The displacement snaps to the grid. All selected points move by the same
offset, including those between grid lines. For example, with a 100 DBU
step, a drag of ``(120, -80)`` DBU moves a vertex at ``(25, -10)`` to
``(125, -110)``. Positive Y points up.

For exact X and Y offsets in DBU, use **Move** on macOS, **Translate** on
Windows or Ctrl+T on Linux. With the canvas focused, Delete removes the
selection. These actions apply to nonrepeated rectangles, polygons and
paths stored directly in this cell. For a placed instance or a shared
label, use the separate commands below.

Edit exact vertices
~~~~~~~~~~~~~~~~~~~

Select a single local rectangle, polygon or positive-width path. Open
**Edit Vertices** in the macOS or Windows inspector, or press Ctrl+Shift+E
on Linux. The editor loads the stored polygon vertices or path centerline
in the displayed cell's integer DBU. On macOS edit X and Y in a row or
drag a handle in the editor's preview to snap it to the grid. On Windows
and Linux enter one ``x,y`` pair per line. Typed coordinates and offsets
accept integer DBU directly, even between snap points. Leave polygons
implicitly closed. For a path you can also change the width.

For example, draw a path of width 100 DBU through ``(0, 0)``, ``(2000, 0)``
and ``(2000, 1000)``. Change the last point to ``(2000, 1500)`` and set
the width to 200 DBU. Apply the edit, then reselect the path and reopen
**Edit Vertices** to check the new endpoint and width.
One undo restores the original points and width. The layer, properties and
path style stay intact. Source and replacement each have a 4096-point limit.
Legacy zero-width paths cannot be reshaped.

Combine two rectangles and verify the result
---------------------------------------------

The macOS, Windows and Linux development archives include the exercise
in ``examples/booleans``. Open ``inputs.oas`` or ``inputs.gds`` from that
folder to begin at step 3. The folder also contains reference outputs for
all four operations with both inputs retained, plus ``manifest.json``.
Save your own results in a separate folder. To draw the inputs yourself,
start at step 1.

#. Start a new layout in the development build. Set the snap step to 1000 DBU
   (1 µm). Pan or zoom out to see both corners of each rectangle.
#. Draw **A** on ``1/0`` from ``(0, 0)`` to ``(4000, 3000)``. Draw **B** on
   ``2/0`` from ``(2000, 1000)`` to ``(6000, 4000)``. Coordinates are in DBU.
#. Set the active layer to ``3/0``. Switch to Inspect or Select. Click A
   near ``(1000, 1000)``, then Shift-click B near ``(5000, 3000)`` to avoid
   ambiguity in the overlap. On macOS and Windows use the Boolean controls
   in the inspector. On Linux press Ctrl+Shift+B and confirm the output
   layer in the dialog.
#. Choose **Difference** (A minus B), enable **Keep originals** and apply.
   Isolate ``3/0`` to see the L-shaped result. Use **Save As** twice, first
   for ``difference.gds`` and then for ``difference.oas``. Hidden layers
   are included in both files.
#. Show both source layers and undo once. Reselect A and B to try the
   other operations. Each rectangle covers 4 × 3 = 12 µm² and the overlap
   covers 2 × 2 = 4 µm². The result layer alone should have the following
   area.

.. list-table::
   :header-rows: 1

   * - Operation
     - Area on ``3/0``
   * - Union
     - 12 + 12 − 4 = 20 µm²
   * - Intersection
     - 4 µm²
   * - Difference (A minus B)
     - 12 − 4 = 8 µm²
   * - XOR
     - 12 + 12 − 2 × 4 = 16 µm²

Boolean operations require two distinct, simple rectangles or polygons
stored directly in the displayed cell, without repetitions or attached
properties. Paths, circles, instances and preview boxes are ineligible.
The result can contain multiple polygons or be empty. With **Keep originals**
off, both inputs are removed even for an empty result. One undo restores
the replaced inputs. With the option on, an empty result changes nothing.

Generate the same files from source
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

To start from the two inputs or check all four results without drawing
by hand, run these commands from the branch root with a fresh output path.
The script uses Python 3.11+ and the local engine. On Windows use ``py -3.11``
in place of ``python3`` if needed.

.. code-block:: sh

   cargo build --release --locked --manifest-path desktop/engine/Cargo.toml
   python3 desktop/examples/boolean_shapes.py work/booleans

Open ``work/booleans/inputs.oas`` to begin at the selection step above.
The directory includes both file formats for the inputs and each operation,
plus ``manifest.json`` with the expected areas and file hashes. Use a
different folder when saving your own copies.

Check the saved difference with KLayout
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

In this example, A minus B and B minus A have equal areas at different locations.
To check both position and area, install ``klayout==0.30.14`` in a Python
environment and run this independent check in the directory containing
both saved files. KLayout expresses its DBU in micrometres. Two boxes
describe the expected L without using the editor's Boolean operation.

.. code-block:: python

   import klayout.db as kdb

   a = kdb.Region(kdb.Box(0, 0, 4000, 3000))
   b = kdb.Region(kdb.Box(2000, 1000, 6000, 4000))
   expected = kdb.Region(kdb.Box(0, 0, 4000, 1000))
   expected.insert(kdb.Box(0, 1000, 2000, 3000))

   for filename in ("difference.gds", "difference.oas"):
       layout = kdb.Layout()
       layout.read(filename)
       assert abs(layout.dbu - 0.001) < 1e-12
       top = layout.top_cell()
       assert top.name == "TOP"
       for layer, reference, area in ((1, a, 12), (2, b, 12), (3, expected, 8)):
           index = layout.find_layer(layer, 0)
           actual = kdb.Region(top.begin_shapes_rec(index))
           assert (actual ^ reference).is_empty(), (filename, layer)
           assert actual.area() == area * 1_000_000

Inspect a photonic circuit
--------------------------

#. Open ``openebl-mzi.oas`` at the top cell ``EBeam_LukasChrostowski_MZI``.
   Isolate layer ``1/0`` for the waveguides and add ``1/10`` for the pin markers.
   Zoom in for labels. Pick a waveguide and follow its instance path to the
   defining cell. A child definition uses local coordinates while the top view
   shows the transformed placement.
#. Preflight GDSII export. This example produces 29 diagnostics. Hiding layers
   leaves the result unchanged. Preflight checks the entire file against the
   target encoder. Process qualification is separate.
#. Follow the :doc:`photonics guide <photonics-design>` to build a ring sweep. Inspect the core
   at the three nominal gaps of 150, 200 and 250 nm. The ruler rounds pointer
   positions to integer DBU. For quantitative checks measure the contours
   read back from the exported file.

Locate two different changes
----------------------------

Generate the :doc:`line and space sample <test-patterns>` with ``--variants``.
Open ``original.gds`` and select ``TOP``. The center group spans 2350 nm.
Return to ``TOP`` before each comparison.

* Compare with ``text.oas``. Geometry matches and stored records differ.
  Choose the text bookmark to find the renamed label.
* Compare with ``shift.oas``. Both checks differ. Choose an XOR contour
  on ``1/0`` and zoom in on the third line, which moved by 1 DBU.

Comparison uses the current working copy and covers the selected cell, descendants
and hidden layers. The peer must have a matching cell name or a single fallback
root, and a compatible physical grid. XOR bookmarks use the selected root's
coordinates. Label bookmarks use their defining cell's coordinates. The report
returns at most 128 bookmarks and some changes, such as properties, have no
location. Check both equality flags and the difference rows.

Edit a working copy (development builds)
----------------------------------------

Open ``original.gds`` from the :doc:`line and space sample <test-patterns>`,
display ``TOP`` and pick a line in the center group ``W100_S150``.
Choose **Move Instance** and enter ΔX = 25 and ΔY = -10. All ten lines
in the reference move 25 nm right and 10 nm down on this 1 nm grid.
Undo, redo and compare with ``original.gds`` to inspect the displacement.
Pick a label anchor on ``10/0`` and choose **Edit Label** to change its text.

* **macOS** uses Shift+Command+M to move, Shift+Command+L to edit text,
  Command+Z to undo, Shift+Command+Z to redo and Shift+Command+S to save a copy.
* **Windows** offers both edits in the inspector. Use Ctrl+Z to undo,
  Ctrl+Y to redo and Ctrl+Shift+S to save a copy.
* **Linux** uses Ctrl+Shift+M to move, Ctrl+E to edit text, Ctrl+Z to undo,
  Ctrl+Shift+Z to redo and Ctrl+Shift+S to save a copy.

**Which placement moves?** For a pick along ``TOP/DEVICE/PIN`` with ``TOP``
displayed, the move changes the direct reference to ``DEVICE``. Other
references to ``DEVICE`` stay put. To move the pin inside the definition,
display ``DEVICE`` first. Every use of that definition will reflect the change.
Displacements use signed integer DBU in the displayed cell, with positive Y
up. **Move Instance** excludes direct shapes, array references, individual
array members and preview boxes.

**Which labels change?** Editing changes the stored TEXT record in its
defining cell. All placements and repetitions of that record change together.
Other labels with the same spelling stay intact. Use ASCII without NUL.
The anchor, style, repetition and properties stay unchanged.

**Save As** writes the entire working copy, including hidden layers, to a new
file such as ``moved.oas`` in an existing directory. The extension selects
GDSII (``.gds``, ``.gdsii``, ``.gds2``) or OASIS (``.oas``, ``.oasis``).
Preflight the target format before saving. Each save requires an unused name.
The original and existing files are protected from overwrite. Saving leaves
the working copy open with its edits and history. Failed edits and
failed saves leave the previous working copy and history available.

Undo and redo share a history of up to 100 edits and an estimated 8 MiB
of changes. The oldest edits expire first. A single edit larger than this
budget is rejected. Editing after undo clears redo.

The engine accepts up to 4096 vertices per drawn shape or Boolean input and
up to 4096 records per translation or deletion. A drawing or combined
Boolean input may span at most 2^41 DBU on either axis. The product of
the two input edge counts cannot exceed 1,048,576. Boolean output is
limited to 100,000 vertices before and after splitting into polygons.

Large files
-----------

The worker keeps the decoded model and spatial index in memory and queries
the viewport on each pan. Each input or saved copy has a 512 MiB limit.
OASIS decoding has a separate budget. Process memory may exceed either.
Edits, undo and redo temporarily hold two models and their indexes. A frame can display
up to 25,000 items and 500,000 vertices. Dashed boxes summarize dense arrays.
Labels may be shortened or suppressed. Zoom in or filter layers if coverage
is incomplete. Comparison uses the model, with limits of 250,000 expansions
and 1,000,000 estimated contour vertices per side. Exceeding a comparison
limit returns an error. Reduce large inputs with ``clip`` or ``extract``
in the :doc:`command-line` guide.
