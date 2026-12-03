layouttk vs gdspy, gdstk, and KLayout
=====================================

**layouttk** is an actively maintained, headless GDSII and OASIS toolkit backed
by a single Rust core, shipping as zero-dependency Python 3.11+ wheels, a Rust
crate, and a standalone static CLI. Engineers adopt it as a modern alternative
to unmaintained ``gdspy`` scripts, as a Rust-powered counterpart to ``gdstk``
for large-file streaming and conversion diagnostics, and as a lightweight
headless companion to ``KLayout`` in CI pipelines, air-gapped Linux servers,
NumPy/PyTorch workflows, and AI coding agents.

Side-by-side comparison
-----------------------

.. list-table::
   :header-rows: 1
   :widths: 20 22 18 18 22

   * - Capability
     - layouttk
     - gdspy
     - gdstk
     - KLayout
   * - **Maintenance & runtime**
     - Actively maintained Rust core; prebuilt Python ``abi3`` wheels (CPython 3.11+), Rust crate, and static CLI
     - Archived / unmaintained (C++ / Python)
     - C++ / Python library; slower upstream cadence
     - Actively maintained C++ / Qt GUI + ``klayout.db`` Python & Ruby API
   * - **Supported layout formats**
     - GDSII (``.gds``) & OASIS 1.0 (``.oas``) with strict conversion preflight (``check --json``)
     - GDSII only
     - GDSII & OASIS
     - GDSII, OASIS, DXF, CIF, DEF/LEF, Gerber, etc.
   * - **Coordinate model**
     - Exact signed 64-bit integer DBU (``dbu_nm`` / ``dbu_meters``); explicit ``resample`` / ``--regrid-factor``
     - Floating-point user units
     - Floating-point user units
     - Integer DBU (``Box``) with micron ``dbu`` float
   * - **Large-file layer filtering & clipping**
     - Decode-time layer filter (``extract``), zero-materialization ``inventory``, two-pass ``clip --keep-hierarchy`` with recursive array pruning
     - Loads full file into memory
     - Full read / cell-level filtering; no built-in hierarchical file clipper
     - Fast C++ engine via ``klayout.db`` scripting
   * - **Standalone CLI & AI automation**
     - Single static binary (Linux 3.2 musl, macOS arm64, Windows x64), ``--format json``, JSONL ``batch``, ``describe --json``, bundled Agent Skill
     - None (Python library only)
     - None (Python library only)
     - Batch scripts via ``klayout -b -r script.py``
   * - **NumPy, PyTorch & image masks**
     - Packed ``PolygonBatch`` (NumPy / PyTorch / DLPack) and pixel-aligned ``raster.add_mask`` / ``to_mask`` / PNG
     - Manual polygon vertex loops
     - Manual polygon vertex loops
     - Manual shape iteration
   * - **Interactive GUI, DRC & LVS**
     - Headless only (offline SVG / HTML preview); pair with KLayout for GUI inspection, DRC, and LVS
     - Basic Tkinter ``LayoutViewer``
     - SVG export only
     - Full interactive viewer, editor, DRC, and LVS engine

Choosing the right tool
-----------------------

Migrating from gdspy
~~~~~~~~~~~~~~~~~~~~

``gdspy`` is archived and does not support OASIS or modern zero-compiler Python
3.11–3.13+ deployment cleanly. ``layouttk`` covers the core ``gdspy`` drawing,
path, cell, reference, Boolean, GDSII record-inspection, and offline viewer
workflows while adding OASIS 1.0, exact integer DBU semantics, and prebuilt
``abi3`` wheels across Linux, macOS, and Windows.

- Start with :doc:`gdspy-coverage` for the function-by-function mapping across
  gdspy 1.6.13's public API.
- Read :doc:`interoperability` to map user units (for example, ``1 µm`` user
  unit at ``1 nm`` precision = multiply by ``1,000`` DBU) and verify outputs in
  KLayout.

Coming from gdstk
~~~~~~~~~~~~~~~~~

``gdstk`` remains a solid C++/Python library for programmatic polygon and curve
construction. Reach for ``layouttk`` (either alongside ``gdstk`` via file
interchange or directly) when you need:

- **Decode-time layer filtering** and low-memory ``inventory`` on multi-gigabyte
  OASIS/GDSII files without loading unrelated layers.
- **Hierarchy-preserving window clipping** (``clip --keep-hierarchy`` /
  ``Layout.clip_file(..., keep_hierarchy=True)``) that prunes massive regular
  arrays and keeps interior subcells intact.
- **Strict OASIS-to-GDSII preflight diagnostics** (``check --json`` /
  ``layout.diagnostics("gds")``) that pinpoint every unrepresentable circle,
  named property, odd-width path, or irregular repetition before writing.
- **Standalone CLI automation**, Rust library access, or packed NumPy/PyTorch
  polygon arrays and binary image-to-OASIS mask conversion.

See :doc:`interoperability` for a runnable example that writes OASIS with
``gdstk``, extracts a layer to GDSII with ``layouttk``, and verifies zero XOR
difference in KLayout.

Using layouttk alongside KLayout
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

``layouttk`` is designed to **complement KLayout, not replace KLayout's GUI,
DRC, or LVS**. Many teams run ``layouttk`` in headless CI jobs, Docker
containers, air-gapped compute nodes, Python ML pipelines, and AI coding-agent
loops where a single zero-dependency CLI binary or ``pip install layouttk`` is
simpler to deploy, then open or independently XOR-verify deliveries in KLayout:

- In ``layouttk``, layers use file ``Layer(number, datatype)`` pairs directly
  (no internal database layer index lookup).
- ``cell.region(Layer(7, 0))`` matches a recursive KLayout ``Region`` from
  ``begin_shapes_rec``; ``hierarchy.polygons`` returns individual placed shapes.
- Every release of ``layouttk`` is regression-tested against ``klayout.db`` on
  public SKY130, ASAP7, IHP SG13G2, Caravel, and SiEPIC openEBL fixtures.

Frequently asked questions
--------------------------

What is the best maintained Python alternative to gdspy and gdstk?
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

``layouttk`` is an actively maintained, MIT-licensed Python and Rust toolkit
for GDSII and OASIS layouts. It ships prebuilt CPython 3.11+ ``abi3`` wheels
with zero required Python dependencies, covers gdspy's core drawing, path,
cell, Boolean, and GDSII inspection workflows, and adds native OASIS 1.0
support, exact integer DBU coordinates, and a standalone CLI.

How does layouttk differ from KLayout?
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

KLayout is a full interactive GUI layout viewer, editor, and DRC/LVS platform.
``layouttk`` is a headless Rust engine exposed as a standalone single-binary
CLI, Python library, and Rust crate focused on deterministic GDSII/OASIS
generation, decode-time layer extraction, hierarchical window clipping,
conversion preflight, NumPy/PyTorch tensor exchange, and agent automation. Use
both together: process layouts headlessly with ``layouttk`` and inspect or run
DRC/LVS in KLayout.

How do I convert OASIS to GDSII without silent data loss?
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Run ``layouttk check input.oas --to gds --json`` (or ``layout.diagnostics("gds")``
in Python) before converting. ``layouttk`` inspects every cell, shape, text,
repetition, and property against the GDSII encoder rules and reports exact
locations for features that cannot encode directly (such as native OASIS
circles, irregular repetitions, or named properties). Once clean, run
``layouttk convert input.oas output.gds`` and verify with
``layouttk verify input.oas output.gds``.

How do I extract one layer or clip a window from a huge GDSII or OASIS file?
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Use ``layouttk extract chip.oas metal.oas --top TOP --layer 67/20`` to filter
layers during decoding while keeping only the target cell's dependency tree. To
cut one or more regions of interest without expanding giant unrelated arrays,
run ``layouttk clip chip.oas roi.oas --top TOP --layer 67/20 --window 0,0,100000,100000 --keep-hierarchy``
(or ``Layout.clip_file(..., keep_hierarchy=True)`` in Python).

How do I convert a NumPy array or PNG image into a GDSII or OASIS mask?
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Install ``layouttk[image]`` (or ``layouttk[numpy]``), pass a 2D boolean or
numeric NumPy mask to ``raster.add_mask(layout, "TOP", Layer(67, 20), mask, pixel_size=10)``,
and save with ``layout.write("mask.oas")`` or ``layout.write("mask.gds")``. Use
``raster.to_mask()`` or ``raster.write_png()`` to rasterize any layout window
back onto an exact pixel grid. See :doc:`raster-images`.

Can AI coding agents run layouttk reliably in offline or CI environments?
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Yes. The standalone CLI supports machine-readable ``--format json`` envelopes,
ordered JSONL ``layouttk batch`` execution, offline command schema discovery via
``layouttk describe --json``, built-in bilingual manuals via ``layouttk guide``,
and a bundled Agent Skill (``.agents/skills/layouttk/SKILL.md``). Static Linux
x86_64 musl, macOS arm64, and Windows x64 archives run without Python, Rust, or
network access.

Next steps
----------

- :doc:`getting-started` — create and verify your first GDSII and OASIS layout.
- :doc:`interoperability` — unit conversion and KLayout/gdstk exchange recipe.
- :doc:`gdspy-coverage` — complete gdspy 1.6.13 API migration table.
- :doc:`gallery` — verified SKY130, ASAP7, IHP SG13G2, Caravel, and SiEPIC openEBL examples.
