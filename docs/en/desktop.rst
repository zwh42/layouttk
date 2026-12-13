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
In overviews with more than 20 labels, Linux shows selectable anchors by default.
Zoom in or turn on **Show Dense Labels** in that menu to see text. Overlapping
labels may still be hidden.

Choose a canvas appearance (development builds)
-----------------------------------------------

Use the **View** menu on macOS, the appearance list at the bottom right
on Windows or **Canvas Appearance** in the Linux header menu. Follow the
system or choose a light or dark canvas. Layer swatches, ruler and difference
outlines change together. The viewport, layer visibility and selection stay
in place. The choice has no effect on layer numbers, layout data or exports.

Navigate a large cell (development builds)
-------------------------------------------

Zoom in until only part of the cell fits on screen. Click a location in
the overview to center the canvas there without changing zoom. The box
indicates the current view. The overview may show simplified or partial
outlines, or just the cell bounds. Use the main canvas for picking and
the original records for verification.

* **macOS** shows the navigator in Inspect and Pan when any part of the
  cell is out of view. The canvas must be at least 430 × 300 points.
  Drag in the navigator to pan or click its fit button to see the whole
  cell. Toggle **Show Navigator** in **View** or the magnifying glass menu.
* **Windows** shows the overview at the upper right when zoomed in on
  a canvas of at least 390 × 255 logical pixels.
* **Linux** shows it at the lower right when zoomed in on a canvas of
  at least 292 × 192 logical pixels. Use Ctrl+B and Ctrl+I to hide the
  sidebar and inspector if space is tight.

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
  for Path. Command+7 selects Marquee. Set the layer, datatype, snap step
  and path width in Drawing Settings beside the tools.
* **Windows** uses V for Select, B for Marquee, H for Pan, R for Rectangle,
  P for Polygon, L for Path and M for Measure with the canvas focused.
  Set the output layer and datatype below the layer list. Grid and path
  width are in the toolbar. Ctrl+F finds cells and Ctrl+L finds layers.
  Use the **Selection** tab for edits and **Checks** for results.
* **Linux** uses Ctrl+1 through Ctrl+7 for Select, Pan, Rectangle, Polygon,
  Path, Measure and Marquee, respectively. Ctrl+I toggles the inspector
  with the drawing fields. Ctrl+Shift+F finds layers.

Drag between opposite corners for a rectangle. For a polygon click at least
three vertices, leaving the closing edge to the editor. Avoid repeated
vertices, crossings and self-contact. For a path set a positive integer
width in DBU and click at least two points along its centerline.
Consecutive segments must have nonzero length and must not double back.
Double-click the final point or press Return after the last click to finish.
Escape cancels the draft.

Select shapes by click or box
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Use Inspect or Select to pick the first shape. Shift-click to add or remove
other shapes. Pick A before B when the order matters. To isolate a layer,
click its viewfinder icon on macOS or its eye button on Windows or Linux.
Restore the previous visibility before selecting across layers. Switching
documents, cells or layer visibility clears the selection.

With **Marquee**, drag around the shapes. Shift-drag adds to the selection.
Only visible, directly stored, nonrepeated rectangles, polygons and paths
whose full local bounds fit inside the box qualify. The box picks in record
order. If the frame is truncated or the selection would exceed 4096 shapes,
zoom in, narrow the box or filter the layers and try again.

Move or delete local shapes
~~~~~~~~~~~~~~~~~~~~~~~~~~~

In Inspect or Select, release Shift, then drag any selected shape to preview
the move. Release the mouse button to apply it in one undo step, or press
Escape during the drag to cancel. Drag on empty canvas or use Pan to move
the view.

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

Insert and repeat a microring (development builds)
--------------------------------------------------

Use ``examples/workbench/rings.oas`` in the development archive as a
reference. The same folder contains GDSII, the mask exercise below and
a manifest. To generate both exercises locally, run these commands at
the repository root with Python 3.11+ and a new output directory.

.. code-block:: sh

   cargo build --release --locked --manifest-path desktop/engine/Cargo.toml
   python3 desktop/examples/workbench.py work/workbench

Where to find the commands
~~~~~~~~~~~~~~~~~~~~~~~~~~

* **macOS** has Transform (Shift+Command+T), Duplicate (Command+D) and
  Change Layer (Shift+Command+R). In **Tools**, use Option+Command+R for
  Insert Ring, Option+Command+B for Layer Boolean and Option+Command+K for
  Check Rules.
* **Windows** has Transform, Duplicate (Ctrl+D) and Move to output layer
  in **Edit**. Set the output pair first. **Tools** has Ring resonator,
  Layer Boolean and Inspect rules.
* **Linux** offers Transform, Duplicate (Ctrl+D) and Change Layer (Ctrl+L)
  in **Tools** and the inspector. Use Ctrl+R to rotate 90° left and
  Ctrl+Shift+R to rotate 90° right. Ctrl+Alt+R opens Ring Resonator,
  Ctrl+Alt+B opens Layer Boolean and Ctrl+Alt+I opens Check Geometry.

Build the six devices
~~~~~~~~~~~~~~~~~~~~~

#. Start a new ``TOP`` at 1 nm per DBU. Insert a ring on ``1/0`` centered at
   ``(0, 0)`` with centerline radius 5000, width 500, edge gap 200 and bus
   length 16000, all in DBU. The bottom of the ring is at y = −5250.
   The horizontal bus below it spans x = −8000 to 8000 and y = −5950 to
   −5450. Check the 200 nm gap at x = 0.
#. Fit the cell. Marquee the whole device, including the bus. Expect five
   editable polygons, four ring quadrants and the bus. Choose **Duplicate**
   with 3 columns, 2 rows, X pitch 20000 and Y pitch 16000. Fit again.
   There are now 30 independent records.
#. Marquee just the upper row. With **Transform**, flip top to bottom
   about the explicit pivot ``(20000, 16000)``. All three upper buses should
   now face outwards. The full bounds are ``[[-8000,-5950],[48000,21950]]``
   DBU. Save a new copy as ``six.oas``. With the standalone CLI, confirm with
   ``layouttk query bounds six.oas --cell TOP``.
#. Select the five lower-left pieces with a box from ``(-8100, -6050)``
   to ``(8100, 5350)``. Move them to layer ``7/1``, isolate that layer and
   check that only one device appears. Restore visibility and undo once.

The width applies to ring and bus. Width and length must be positive even
integers. Radius must exceed half the width, gap must be positive and
length must span the outer diameter (twice the radius plus width).
The ring uses a 0.25 DBU sampling tolerance before rounding to the grid,
with up to 4096 vertices per quadrant. The combined span on either axis
cannot exceed 2⁴¹ DBU. This command creates geometry only. For ports,
markers and connectivity, follow :doc:`photonics-design`.

How copies and transforms work
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Counts include the original. Use two columns and one row for a single
horizontal copy. Each repeated axis needs a nonzero signed pitch. Negative
pitches extend left or down. Copies are independent shapes, appended by row,
column and source record order. Use 2 to 4096 positions and add at most
4096 records. For example, six positions of five shapes add 25 records.
The undo memory limit also applies.

A transform acts on the selection as one group. Rotate 90° either way,
flip left to right (reverse X) or flip top to bottom (reverse Y).
By default the pivot comes from the combined bounds of polygon vertices
and path centerline points. Flips use the exact midpoint. Quarter turns
keep that midpoint when both coordinates are integers or both are half
integers. If just one coordinate is a half integer, it snaps to the
adjacent integer with the same parity as the other coordinate.
For example, ``(0.5, 1)`` uses ``(1, 1)``. Supply an integer pivot to
control the axis explicitly. Transforms and layer changes preserve
properties and path styles.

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

The selection Boolean requires exactly two distinct rectangles or simple
polygons stored directly in the displayed cell, without repetitions or
attached properties. Paths, circles, instances and preview boxes are ineligible.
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

Subtract mask layers and locate rule issues (development builds)
------------------------------------------------------------------

Open ``examples/workbench/masks.oas`` or ``masks.gds`` at ``TOP``.
Both exercises use a 1 nm grid.

Subtract two whole layers
~~~~~~~~~~~~~~~~~~~~~~~~~~

Isolate layer ``3/0`` to see the reference result. Restore visibility, open
**Layer Boolean** and choose Difference with A = ``1/0``, B = ``2/0`` and
output ``4/0``. Isolate ``4/0``. The two 9000 × 1200 DBU bars each lose two
500 DBU wide strips. Expect six rectangles covering
``2 × (9000 − 2 × 500) × 1200 = 19,200,000`` DBU², or 19.2 µm².
Save as ``cuts.oas`` in a new location. Use
``layouttk query area cuts.oas --cell TOP`` to check both result layers.

Layer Boolean reads the displayed definition, including hidden layers.
It ignores the selection, labels and child instances. Choose two distinct
layers containing direct, nonrepeated polygons. It combines the filled
material on each layer independently, then applies union, intersection,
A minus B or XOR. A path, circle or repeated shape on either source layer
rejects the operation. The sources keep their properties. New polygons
have no copied properties and are appended to a third layer, preserving
any existing records. An empty result leaves the layout unchanged.

Check local grid, width and spacing
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Restore visibility and open the local rule check. Choose ``10/0``, grid 10,
minimum width 100 and minimum spacing 100, all in DBU. Expect four checked
records, zero skipped and three issues without truncation. Select each
issue to zoom to its bounds. The left bar is 80 DBU wide. The gap between
the middle bars is 60 DBU. The right bar starts at x = 7003, 3 DBU off grid.

These advisory checks cover direct material in one cell and layer.
They exclude text and hierarchy. An empty layer is an error. Set a rule
to zero to disable it. Use nonnegative integers and enable at least one
rule. Path markers bound the centerline. Spacing markers span both boxes.

* **Grid** reports the largest X or Y distance from a polygon vertex or
  path centerline point to its nearest grid line. It ignores path edges,
  caps and width.
* **Width** checks the shorter side of an axis-aligned rectangle or the
  full stored width of a path.
* **Spacing** checks the shortest Euclidean distance between pairs of
  axis-aligned rectangles. Touching or overlapping rectangles have zero
  clearance. Only the reported distance is rounded down to whole DBU.

A record can be both checked and skipped when only some enabled rules
apply. Each native circle or compact repetition counts as one skipped
record. Treat a zero checked count, any skipped records or a truncated
report as incomplete.
The limits are 1,000,000 scanned records, 2,000,000 vertices, 1,000,000
candidate rectangle pairs and 256 issues. Use the foundry's rule deck
and signoff flow for fabrication decisions.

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
* **Windows** offers both edits in **Selection**. Use Ctrl+Z to undo,
  Ctrl+Y to redo and Ctrl+Shift+S to save a copy.
* **Linux** offers both edits in **Tools**. Use Ctrl+Shift+M to move,
  Ctrl+E to edit text, Ctrl+Z to undo, Ctrl+Shift+Z to redo and
  Ctrl+Shift+S to save a copy.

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

The editor accepts up to 4096 selected records and 4096 vertices per drawn
shape or input polygon. New geometry and combined Boolean inputs may span
at most 2⁴¹ DBU on either axis. For two selected shapes, the product of
their edge counts cannot exceed 1,048,576. For whole layers, the combined
limits are 4096 polygons, 65,536 vertices and 8,388,608 potential edge pairs.
Pairs count when polygon bounds overlap, including within one layer.
Both Boolean modes round intersections to integer DBU and limit the result
to 100,000 vertices before and after splitting into polygons.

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
