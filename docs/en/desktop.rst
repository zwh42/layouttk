Native desktop inspection and editing
=====================================

The read-only 0.6.0 viewer opens GDSII and OASIS for measurement, instance
tracing and comparison. It runs locally without a browser, server or MCP.
The Python package and CLI still work without a display.

Editing is available in source builds of ``codex/desktop-editing``. The
0.6.0 downloads below support inspection only.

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

For editing, check out ``codex/desktop-editing`` and build both the native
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
Drag to pan, use the wheel or pinch to zoom, and press Command+0 to fit.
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

Choose a canvas appearance (source builds only)
------------------------------------------------

Use the **View** menu on macOS, the **Canvas** list in the Windows inspector
or **Canvas Appearance** in the Linux header menu. Follow the system or
choose a light or dark canvas. The layer swatches, ruler and difference
outlines change together. The viewport, layer visibility and selection stay
in place. The choice has no effect on layer numbers, layout data or exports.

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

Edit a working copy (source builds only)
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
up. Direct shapes, array references, individual array members and preview
boxes cannot be moved.

**Which labels change?** Editing changes the stored TEXT record in its
defining cell. All placements and repetitions of that record change together.
Other labels with the same spelling stay intact. Use ASCII without NUL.
The anchor, style, repetition and properties stay unchanged.

**Save As** writes the entire working copy, including hidden layers, to a new
file such as ``moved.oas`` in an existing directory. The extension selects
GDSII (``.gds``, ``.gdsii``, ``.gds2``) or OASIS (``.oas``, ``.oasis``).
Preflight the target format before saving. Each save requires an unused name.
The original and existing files are protected from overwrite. Saving leaves
the original document open with its edits and history. Failed edits and
failed saves leave the previous working copy and history available.

Undo and redo share a limit of 100 edits and 8 MiB of old and new label
text combined. The oldest edits expire first. Editing after undo clears redo.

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
