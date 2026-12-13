Product goals and development roadmap
=====================================

The goal is to design, review and deliver GDSII and OASIS layouts with one
toolkit. An engineer could generate test patterns or photonic devices from a
Python parameter sweep, inspect dimensions and hierarchy in a desktop app,
then rerun checks and prepare a tapeout package through the CLI or MCP.
All interfaces should agree on physical dimensions, instance positions and
diagnostics for the same file.

What ships in 0.6.0
-------------------

* The :doc:`desktop viewer <desktop>` has read-only native interfaces for
  macOS (SwiftUI), Windows (WPF) and Linux (GTK4). The Rust core provides
  indexed viewport queries, layout comparison and format preflight. The
  `100 million placement benchmark <https://github.com/nanoOPC/layouttk/blob/main/desktop/benchmark.md>`_
  checks 64 small viewports per format. MCP
  adds two read-only tools, ``layout_check`` and ``layout_verify``.
* In Python, ``patterns`` generates :doc:`line and space patterns <test-patterns>`
  and a manifest. The ``photonics`` module
  :doc:`connects devices by port <photonics-design>` and reads and writes
  PinRec and DevRec markers.
* The :doc:`handoff module <handoff>` ties manually supplied external check
  results to the layout digest. Process signoff remains external.
  The 0.6.0 MCP tools are read-only. Native MULTIGON remains open.

Development branch features
------------------------------

Build the :doc:`native clients and engine <desktop>` from ``codex/desktop-editing``
to start an empty layout or edit a working copy. Draw rectangles, polygons
and paths on a DBU grid. Select shapes by click or box, drag by a snapped
offset or enter exact values. Edit vertices and path widths, rotate, flip,
duplicate, change layers or delete shapes. Move direct references and
edit shared labels separately. Undo and redo apply to these edits. Save
the full layout under a new name. The canvas supports system, light and
dark appearances. Click the overview to recenter a zoomed view.
The 0.6.0 desktop downloads remain read-only.

The development archives include two exercises in ``examples/workbench``.
Build six ring resonators from one device, subtract two mask layers and
inspect local grid, width and spacing issues. For Boolean operations on
two individual shapes, use ``examples/booleans``.

In ``examples/precision``, drag a path endpoint to a rectangle midpoint.
Run a hierarchy check to locate an undersized polygon and a narrow gap
between parent and child geometry. Create a cell, place it and edit its
transform. Change one ring's parameters in the six-instance bank, save
and reopen both formats. These checks do not establish process compliance.

To check the Python additions, install the same branch from source.

#. Enable a dedicated output directory in the :doc:`MCP example <command-line>`.
   Generate a test matrix, extract, clip, convert and read the results back.
   Reusing a filename must leave the existing file intact.
#. Run the :doc:`ring example <photonics-design>` with ``--audit``. Expect 15
   pairs and six external terminals. Swapping two port IDs leaves the core
   geometry intact but produces two missing and two unexpected pairs.
#. Follow the :doc:`report attachment check <handoff>`. Replace one report
   while leaving the layout unchanged. Expect ``mismatch`` and a false
   ``complete`` flag. The receiver still supplies the process and signoff rules.

Capabilities and gaps at the 0.5.1 release
------------------------------------------

This baseline describes **layouttk 0.5.1** as reviewed on 2026-12-12.
The milestones below preserve the original priorities and acceptance tests.

**Migrating gdspy and gdstk scripts.** Python's ``Layout``, ``Cell``, ``Region``,
``FlexPath`` and ``RobustPath`` support hierarchy, Booleans, offsets and
variable-width paths. Polygon data can move between layouttk, NumPy and
PyTorch. Migration requires API changes and checks of units, angles,
rounding, arrays and properties in each script. Reusable parameter sweeps
and device examples come first. See :doc:`gdspy-coverage` and
:doc:`interoperability`.

**KLayout workflows.** layouttk can filter layers during decoding, clip
windows while retaining hierarchy, compare layers by XOR and export SVG or
interactive offline HTML. Direct file opening, continuous navigation of
large layouts, measurement and tracing a selection to its source instance
are desktop goals. KLayout remains an independent reader for verification.

**Test masks and photonics.** The ``shapes`` and ``templates`` modules cover
strips, alignment marks, two-layer verniers, device arrays and wafer grids.
Test engineers still need a way to look up the position, parameters and
expected dimensions of each numbered structure. The :doc:`python-workflows`
guide includes a mirrored, rotated GDSII taper with port labels. The
repository also includes a SiEPIC openEBL interferometer in OASIS.
Placing, connecting and checking devices requires process-specific port,
cross-section and connectivity conventions. See :doc:`silicon-photonics`.

**Format conversion and tapeout.** OASIS 1.0 support includes native circles,
repetitions, name tables and typed properties. Path construction can sample
curves at a chosen tolerance. Native MULTIGON needs its own data model,
reader and writer, with measurable error bounds for polygon export.
``check`` identifies fields the target encoder cannot represent. ``verify``
compares placed geometry and stored records separately. Tapeout also
requires checking the process layer map, manufacturing grid, top cell and
manifest, and collecting the external reports required by the foundry.

One core, four interfaces
-------------------------

The Rust core and public crate handle file I/O, hierarchy, geometry, grid
conversion and target-format validation. Stored coordinates use signed
integer database units (DBU). Results should identify the physical size of
one DBU, the selected root and layers, and whether coordinates are local to
a cell or refer to a placed instance. Grid changes call for an explicit
choice of exact conversion or rounding.

* **Python.** ``pip install layouttk`` installs the Python 3.11+ library from
  PyPI for design and editing. NumPy, PyTorch, image and MCP dependencies
  are optional.
* **CLI.** The separately distributed binary runs in terminals, CI and
  offline environments. Preserve existing arguments, exit codes,
  ``--format json`` and JSONL ``batch`` behavior. The
  `agent skill <https://github.com/nanoOPC/layouttk/blob/main/.agents/skills/layouttk/SKILL.md>`_
  provides reproducible examples.
* **Local MCP server.** Install ``layouttk[mcp]`` for three read-only tools.
  ``layout_metadata`` shares the scanner behind ``inventory --summary``.
  ``layout_check`` preflights conversion and ``layout_verify`` compares files.
  Source builds with writes enabled return root-relative paths and byte counts.
* **Desktop GUI.** The native clients manage the viewport, layer styles and
  selection. On the editing branch, the shared engine manages the working
  copy, history and file writes. Python, CLI and MCP remain headless.

Two checks to run today
-----------------------

Run the 0.6.0 CLI at the repository root with a fresh work directory.
The `public fixtures <https://github.com/nanoOPC/layouttk/tree/main/tests/fixtures/public_layouts>`_
include provenance, hashes and licenses.

.. code-block:: sh

   mkdir -p work
   layouttk extract tests/fixtures/public_layouts/sky130-inv.gds work/sky130-metal.oas \
     --top sky130_fd_sc_hd__inv_1 --layer 68/20
   layouttk query bounds work/sky130-metal.oas --cell sky130_fd_sc_hd__inv_1
   layouttk verify tests/fixtures/public_layouts/sky130-inv.gds work/sky130-metal.oas --layer 68/20

On a 1 nm grid the bounds are ``[[0,-240],[1380,2960]]`` DBU.
``geometry_equal`` and ``stored_equal`` are both true for the selected
``68/20`` layer. The comparison covers that layer alone.

.. code-block:: sh

   layouttk check tests/fixtures/public_layouts/openebl-mzi.oas --to gds --json

**Expect exit code 1** and ``can_write`` set to false. GDSII cannot directly
represent 26 shape repetitions and 3 irregular placement offset lists in
the full file. For review, :doc:`public-layouts` shows how to add bounding
boxes for 108 placed shapes in OASIS and verify the original ``1/0`` layer.
Ports, text and properties need separate checks.

Proposed milestones and acceptance tests
----------------------------------------

Start with a test layout whose dimensions can be checked by hand. It
should expose both a shift that preserves area and a label change that
preserves geometry.
Desktop review, MCP and photonic design can then proceed in parallel using
the same regression case. A tapeout pilot needs a specific process.
MULTIGON work depends on the specification and independent samples.

1. Reproduce a line and space test mask
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Generate a 3 × 3 matrix from a Python parameter table on a 1 nm grid. Each
non-overlapping group occupies one subcell with ten vertical 10 µm lines on
``1/0``. Combine widths of 80, 100 and 120 nm with edge-to-edge gaps of
100, 150 and 200 nm. Place IDs, alignment marks and two-layer verniers on
other layers. These dimensions are regression inputs only. The
:doc:`line and space example <test-patterns>` includes the script and two modified copies for
comparison.

* Deliver the script, GDSII, OASIS and a manifest listing each ID, subcell,
  origin in top-cell coordinates, width, gap and layer. Repeated runs with
  the same parameters must reproduce the IDs and geometry.
* Build a reference independently from the table in KLayout. Require empty
  XOR on each layer, 9 groups, 90 lines and 90 µm² of material on ``1/0``.
  The 100 nm group with 150 nm gaps spans ``10 × 100 + 9 × 150 = 2350`` nm.
  Check each ID, position and reference.
* For migration testing, use the same table and grid to compare against
  gdspy GDSII and gdstk GDSII and OASIS outputs. Add a separate rotated
  array case and check pitch, orientation, labels and geometry by layer.
  Document API changes and any fields that cannot be preserved.
* Compare the original against two separate copies across all layers,
  including the ID labels. In one copy, change one TEXT ID. Expect
  ``geometry_equal`` to be true, ``stored_equal`` to be false and the report
  to name the cell containing the label. In the other copy, move one
  vertical line horizontally by 1 DBU. The total area stays constant and
  the XOR area on ``1/0`` must be 20,000 DBU². Start from the
  `mask template tests <https://github.com/nanoOPC/layouttk/blob/main/tests/test_mask_templates.py>`_.

2. Inspect and edit layouts on the desktop
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Open both formats directly. Provide a cell tree, layer toggles, pan, zoom,
measurement, picking and navigation to differences. Reuse file inventory
and window queries, caching hierarchy bounds and spatial indexes. A selection
should identify the instance path, array index and local and top coordinates.

Open the original GDSII and OASIS files from step 1 without exporting HTML.
Measure the 2350 nm span in both. Compare each with its modified copies and
navigate to the moved strip and renamed label. Pan across adjacent small
windows in the
`100-million-placement test <https://github.com/nanoOPC/layouttk/blob/main/tests/test_file_workflows.py>`_.
Compare each window with a reference clip. Record time to first display,
subsequent viewport latency, peak memory and scan count. Panning must avoid
per-frame file rescans and full instance expansion. Cancelled requests must
never overwrite the current view.

**Drawing acceptance.** Follow the :doc:`desktop exercise <desktop>` on
each platform. The macOS, Windows and Linux development archives include
the exercise in ``examples/booleans``. Two 4 × 3 µm rectangles overlap
by 2 × 2 µm. Expect 20 µm² for union, 4 µm² for intersection, 8 µm²
for A minus B and 16 µm² for XOR. Read back GDSII and OASIS with KLayout.
Compare the contours by layer because swapping A and B keeps the
difference area unchanged.
Test both replacement and preservation of inputs. One undo must recover
the original records. Draw, translate and delete a polygon and a path.
Change a vertex and path width, then verify the layer, properties and path
style survive. Cancelling a draft must leave the layout unchanged.

**Drag acceptance.** Start with two shapes between grid lines. Select both
and drag one. The same snapped displacement must apply to both on release.
One undo restores both records. Pressing Escape before release must leave
the layout and history unchanged. Panning must affect only the view.
Click a distant device in the overview. Verify that the canvas recenters
without changing scale, selection or geometry.

**Selection and photonics.** Verify that a marquee excludes partially
enclosed and hidden shapes, and fails on a truncated frame. Select all
five pieces of a ring and bus. Duplicate to three columns and two rows.
Flip the upper row about y = 16000 DBU. Check all 30 independent shapes
in both formats, including the 200 nm gap. Moving the five lower-left
pieces to another layer must leave the other 25 in place. Undo once.

**Layer operations and markers.** On the mask sample, subtract ``2/0``
from ``1/0`` into a fresh layer. Require six rectangles with a total area
of 19.2 µm² and an empty XOR against ``3/0``. Recheck the sources and
any pre-existing destination records. On ``10/0`` the exercise must locate
a 3 DBU grid offset, an 80 DBU width and a 60 DBU gap. Verify incomplete
coverage is visible when records are skipped or results truncated.

**Precision edits.** In ``alignment.oas`` snap the endpoint to
``(-10000, -5700)``. Verify a single undo restores the 1000 DBU gap.
Repeat with grid-only mode and test cancellation. Hidden shapes, the
edited shape and nonintegral midpoints must never supply targets. On
``10/0``, compare local and placed checks. Only the placed check should
find the 60 DBU gap and the 160,000 DBU² rectangle. Show both source
records, six checked shapes and four skipped for spacing.

**Definitions and parameters.** Create a cell and place it twice. Reject
a duplicate name or a cyclic reference without changing history. Remove
both references and verify the definition remains available. On the
six-instance ring bank, change only the first radius and gap. Require a
new definition for that placement, the original shared by five others
and an unchanged bus. Read both formats independently. Reopen each in
the editor, check the saved parameters and reject stale markers.

**Editing acceptance.** Place one subcell twice and rotate one reference.
Move one direct reference and verify the other stays put. Edit a shared
label and check both placements while preserving a separate label with the
same spelling. Undo both changes and require identical placed geometry and
stored records. Redo and read the saved files independently with KLayout.
Reject array moves and overwrites. A failed save must leave the working copy,
history, original bytes and any existing destination intact.

Run the engine tests and the independent GDSII and OASIS checks from the
editing branch's repository root.

.. code-block:: sh

   cargo test --locked --manifest-path desktop/engine/Cargo.toml
   cargo build --release --locked --manifest-path desktop/engine/Cargo.toml
   uv run --no-project --python 3.11 --with klayout==0.30.14 python desktop/engine/tests/interop.py

3. Reproduce checks and deliveries through MCP
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Add read-only queries, preflight and comparison first, followed by creation,
extraction, clipping and conversion. Define the output directory, destination
and overwrite policy for writes. Apply input size, decoding and expansion
limits.

Use a real stdio client and compare fields, cells, layers and diagnostics
with CLI results for the same files. Cover equality, measured differences,
an unrepresentable conversion and an incomplete comparison. Reject paths
outside the allowed directory, unauthorized overwrites and over-budget
requests. Preserve the previous destination on failure. See the
`MCP tests <https://github.com/nanoOPC/layouttk/blob/main/tests/test_mcp.py>`_.

4. Connect photonic devices by port
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Start with `SiEPIC PinRec and DevRec <https://github.com/SiEPIC/SiEPIC-Tools/wiki/Component-and-PCell-Layout>`_
and the layer map and cross-sections from a selected process design kit
(PDK). Connect straight waveguides, tapers and bends by port, then generate
ring resonators with varying coupling gaps. Store each port's name, center,
orientation, width and cross-section ID.

The taper in :doc:`python-workflows` marks ports with TEXT alone. Add PinRec
paths and labels and a DevRec outline following the PDK. Read cross-section IDs from the
process mapping or a sidecar manifest. Read GDSII back in SiEPIC and check
ports and connections after reflection and rotation. Expect the input at
``(3000, 2000)`` DBU facing 270° and the output at ``(3000, 12000)`` DBU
facing 90°. Measure angled joins and ring gaps, recording sampling tolerance,
grid snap error and final dimensions separately. Removing a recognition
label or connecting incompatible cross-sections must identify the affected
port even when the core layer XOR is empty.

5. Pilot a tapeout package for one process
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Choose a PDK, rule deck revision and recipient submission requirements.
Check imported cell name collisions, missing references, layer mappings,
the manufacturing grid and die-to-reticle transforms. Deliver the target
layout, a manifest with its SHA-256 digest, independent read-back results
and external verification reports.

A successful format preflight establishes only that the target encoder can
write the file. Ask the recipient to verify the top cell, units, layer purposes, dimensions,
text and properties against the manifest. Tie applicable design rule checks
(DRC), layout versus schematic (LVS) and photonic connectivity checks to
the same file digest. Record each as passed, failed, unrun or inapplicable.
Replacing the file or omitting a required check must prevent a passing
result. Record acceptance only for the process and version the recipient
confirms.

Parallel work on native MULTIGON
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The `SEMI P49 catalogue <https://store-us.semi.org/products/p04900-semi-p49-specification-for-experimental-curvilinear-multigon-extension-to-semi-p39>`_
describes an experimental curvilinear extension to OASIS. Confirm the
revision used by the target tool and obtain independent regression samples
and a reference reader. Implement native reading, lossless round trips and
explicit polygon approximation in that order.

Check curve segments, control points, connectivity, closure, transforms
and properties in another tool supporting that revision. For conventional
OASIS or GDSII export, require a caller-specified tolerance and measure
maximum contour deviation and critical gaps on the destination grid.
Report the location of any tolerance failure and preserve the destination.
