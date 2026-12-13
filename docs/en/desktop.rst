Native desktop inspection
=========================

The read-only viewer opens GDSII and OASIS files for measurement, instance
tracing and comparison. It runs locally without a browser, server or MCP.
The Python package and CLI still work without a display.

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

For a local build, unpack the
`0.6.0 source tree <https://github.com/nanoOPC/layouttk/archive/refs/tags/v0.6.0.tar.gz>`_
and run the commands for your platform from its root with Rust 1.95 or later.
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

Comparison uses the loaded snapshot and covers the selected cell, descendants
and hidden layers. The peer must have a matching cell name or a single fallback
root, and a compatible physical grid. XOR bookmarks use the selected root's
coordinates. Label bookmarks use their defining cell's coordinates. The report
returns at most 128 bookmarks and some changes, such as properties, have no
location. Check both equality flags and the difference rows.

Large files
-----------

The worker keeps the decoded model and spatial index in memory and queries
the viewport on each pan. There is a 512 MiB limit per file and a separate
OASIS decoding budget. Process memory may exceed either. A frame can display
up to 25,000 items and 500,000 vertices. Dashed boxes summarize dense arrays.
Labels may be shortened or suppressed. Zoom in or filter layers if coverage
is incomplete. Comparison uses the model, with limits of 250,000 expansions
and 1,000,000 estimated contour vertices per side. Exceeding a comparison
limit returns an error. Reduce large inputs with ``clip`` or ``extract``
in the :doc:`command-line` guide.
