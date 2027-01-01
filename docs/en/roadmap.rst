Product goals and development roadmap
=====================================

The goal is to design, review and deliver GDSII and OASIS layouts with one
toolkit. An engineer could generate test patterns or photonic devices from a
Python parameter sweep, inspect dimensions and hierarchy in a desktop app,
then rerun checks and prepare a tapeout package through the CLI or MCP.
All interfaces should agree on physical dimensions, instance positions and
diagnostics for the same file.

Version 0.13.0
----------------------

* Open the current viewport in native 3D on macOS, Windows and Linux.
  Pick layers, edit their heights and cut X or Y sections.
* Share a self-contained HTML model from the desktop, CLI or Python.
  See :doc:`viewer-3d` for stack units, limits, automation and an
  interactive ASAP7 example.

Version 0.12.0
----------------------

* Preview a new OASIS pattern array from English, Chinese or a PNG or JPEG
  image. Check the layer, grid, bounds and compact reference count before
  writing a new file. See :doc:`agents` and :doc:`command-line`.
* Standalone CLI archives include the examples and use system libraries on
  macOS and Windows or static musl on Linux. The MCPB includes the matching
  Python wheels.

Version 0.11.0
----------------------

* The :doc:`desktop` start screen opens a SiEPIC interferometer or a
  SKY130 inverter. Switch between English and Simplified Chinese without
  losing the current cell, layers, selection or unsaved polygon edits.
* The :doc:`offline viewer <python-visual-workflows>` also supports both
  languages. Press **R** and drag to select integer DBU bounds. Paste them
  into the desktop app or verify the selection with :doc:`MCP <agents>`
  against the original layout. Hidden geometry remains in the HTML file.
* The desktop apps, installers, manuals and project site share the new
  layouttk mark. The language choice leaves identifiers and JSON unchanged.

Version 0.10.0
----------------------

The :doc:`industry review <industry-workflows>` prioritizes a small change
that can be handed off and checked. See :doc:`desktop` and
:doc:`layout-exchange` to reproduce these examples.

* Scan before loading and review selected layer pairs read-only.
  Use the same window with :doc:`agents` or the CLI. Verify the installed
  Skill and start the MCP server read-only.
* Export one aligned SVG for a visible multilayer window. Reuse a numeric
  KLayout layer view. Follow .lyrdb items to their source cells.
* Select, draw or delete a polygon on macOS, Windows or Linux. Press Q
  to edit exact local vertices. Check the impact on referenced cells,
  undo and redo, then save a new file. The SKY130 example checks a single
  10 nm move by reading five outputs in KLayout. The SiEPIC example
  isolates one placed polygon, checks all eight layers and preserves
  the 159 label strings and positions.
* Keep strict conversion by default. Report deliberate expansions and
  the loss of local text appearance. Test separate installer formats and
  disposable volumes as part of handoff.

Still open are multi-object instance edits, hole editing,
full technology and report semantics, verified 100 GB workloads,
publisher signing, machine-specific formats and process signoff.

Next milestones
---------------

Prioritize spatial measurement, repair, differences and bounded file processing.
Develop lightweight rules, hierarchy compression, parametric routing, curve
exchange, agent workflows and an EL8 desktop target alongside them. Later
milestones cover density, fill, process definitions, pattern search, physical
connectivity and lithography metrics. See the
`acceptance matrix (Chinese) <https://github.com/zwh42/layouttk/blob/main/docs/development-plan.zh-CN.md>`_.

Version 0.9.0 adds a reusable disk index, standalone clip jobs,
MCP previews and restricted window exports. See :doc:`engineering` and the
:doc:`benchmarks` for 1 GiB GDSII and one million OASIS rectangles.
Raw record reuse and 100 GB validation remain open.

What ships in 0.9.0
-------------------

* The :doc:`desktop viewer <desktop>` has read-only native interfaces for
  macOS (SwiftUI), Windows (WPF) and Linux (GTK4). The Rust core provides
  indexed viewport queries, layout comparison and format preflight. The
  `100 million placement benchmark <https://github.com/zwh42/layouttk/blob/main/desktop/benchmark.md>`_
  checks 64 small viewports per format. MCP
  adds two read-only tools, ``layout_check`` and ``layout_verify``.
* In Python, ``patterns`` generates :doc:`line and space patterns <test-patterns>`
  and a manifest. The ``photonics`` module
  :doc:`connects devices by port <photonics-design>` and reads and writes
  PinRec and DevRec markers.
* The :doc:`handoff module <handoff>` ties manually supplied external check
  results to the layout digest. Process signoff remains external.
  macOS supports creating and exporting designs. MCP exports require an
  explicit output root. Editing existing files on desktop and native
  MULTIGON exchange remain open.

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

* **Python.** The :doc:`getting-started` guide installs the Python 3.11+
  library from the GitHub release for design and editing. NumPy, PyTorch, image and MCP dependencies
  are optional.
* **CLI.** The separately distributed binary runs in terminals, CI and
  offline environments. Preserve existing arguments, exit codes,
  ``--format json`` and JSONL ``batch`` behavior. The
  `agent skill <https://github.com/zwh42/layouttk/blob/main/.agents/skills/layouttk/SKILL.md>`_
  provides reproducible examples.
* **Local MCP server.** Install ``layouttk[mcp]`` for a server that defaults to read-only access.
  ``layout_metadata`` shares the scanner behind ``inventory --summary``.
  ``layout_check`` preflights conversion and ``layout_verify`` compares files.
  Version 0.7.0 adds ``layout_audit`` to count devices and check required layers and coordinates.
  Explicit output roots enable new-file exports. See :doc:`engineering`.
* **Desktop GUI.** The separately distributed read-only interfaces manage
  the viewport, layer styles and selection. Planned edits and writes will
  use the shared core. Python, CLI and MCP workflows remain
  headless.

Two checks to run today
-----------------------

Run the 0.9.0 CLI at the repository root with a fresh work directory.
The `public fixtures <https://github.com/zwh42/layouttk/tree/main/tests/fixtures/public_layouts>`_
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
  `mask template tests <https://github.com/zwh42/layouttk/blob/main/tests/test_mask_templates.py>`_.

2. Locate differences in a standalone desktop app
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Open both formats directly. Provide a cell tree, layer toggles, pan, zoom,
measurement, picking and navigation to differences. Reuse file inventory
and window queries, caching hierarchy bounds and spatial indexes. A selection
should identify the instance path, array index and local and top coordinates.

Open the original GDSII and OASIS files from step 1 without exporting HTML.
Measure the 2350 nm span in both. Compare each with its modified copies and
navigate to the moved strip and renamed label. Pan across adjacent small
windows in the
`100-million-placement test <https://github.com/zwh42/layouttk/blob/main/tests/test_file_workflows.py>`_.
Compare each window with a reference clip. Record time to first display,
subsequent viewport latency, peak memory and scan count. Panning must avoid
per-frame file rescans and full instance expansion. Cancelled requests must
never overwrite the current view.

Once review works, add instance moves, label edits, undo, redo and Save As.
Place one subcell twice and move only the selected instance. Undo must
restore both geometry and records. A failed write must leave the original
file byte-for-byte intact.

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
`MCP tests <https://github.com/zwh42/layouttk/blob/main/tests/test_mcp.py>`_.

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
