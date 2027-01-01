Native desktop review and polygon editing
=========================================

Open GDSII or OASIS locally, including ``.gds.gz`` and ``.oas.gz``.
The native app includes its own engine. Python, CLI and MCP also run
without a display.

For desktop editing and SVG export use the matching 0.13.0 application
and engine. See :doc:`agents` for headless review.

Inspect a 3D section from the current view
------------------------------------------

In layouttk 0.13.0 or later, choose
**3D View** or press Cmd+4 on macOS and Ctrl+4 on Windows or Linux.
This opens a native snapshot of the cell, visible pairs and current
viewport, including selected-layer read-only sessions. macOS uses Metal,
Windows uses WPF Viewport3D and Linux uses GTK OpenGL 3.3. No browser,
WebView or temporary HTML is involved.

.. image:: ../images/viewer-3d.png
   :alt: Native macOS 3D view of nine layers with the XY window size and height controls
   :width: 95%

Drag to rotate, Shift-drag to pan and scroll to zoom. Click a shape to
find its layer. Press **X** for an axis cut. Adjust the position in
integer DBU. Heights are illustrative until supplied in nm. The separate
**Export 3D HTML…** action writes a new offline viewer from the 2D
window. See :doc:`viewer-3d` for controls, limits and stack JSON.

Language and examples
----------------------

.. image:: ../images/desktop-launch.png
   :alt: The interferometer opens a photonic design. The inverter opens a selected polygon.
   :width: 90%

The default follows the system. Choose **English**, **简体中文** or
**System** from the start window. With a layout open, use **layouttk →
Language** on Mac, the bottom-right menu on Windows and Enterprise
Linux 8, or **More → Language** on GTK 4.

Switching language keeps your cell, selected polygon, layer visibility
and undo history. The app remembers the choice per user. With a single
cell, the cell list shrinks to leave more room for layers. Cell and layer
names, labels, DBU values and file contents stay as supplied. System
dialogs follow the operating system. Reports can contain original engine
diagnostics and KLayout descriptions.

Open **Mach–Zehnder interferometer** to clip visible layers to SVG.
Open **Inverter** to select a polygon, then press **Q**. Both examples
are local files. The example images on the start screen are thumbnails.

Open selected layers on a smaller machine
-----------------------------------------

Press **Cmd+Shift+L** on Mac or **Ctrl+Shift+L** on Windows or Linux
and select a file. For files over 512 MiB the regular open command
also starts a layer scan. The table counts stored shapes and labels.
An array counts once. Enter ``1/0 1/10 1/99``, choose **Select Matches**
and check the selected rows. Open 1 to 4096 pairs read-only.

The second pass keeps references and selected records. Colors and
placement coordinates stay aligned with the full layout. You can zoom,
measure, follow report markers, use a layer profile and export a window
as SVG. Open the complete file for source element numbers, editing,
verification or layout delivery. A size or modification-time change
requires a new scan. Use an unchanged local copy throughout.

The retained-data budget is 512 MiB. Buffers and indexes need more
memory. A gzip stream must also fit the 512 MiB decompressed limit.
For the 1 GiB test and its limitations see the
`benchmark <https://github.com/zwh42/layouttk/blob/v0.13.0/desktop/benchmark.md>`_.

Export all visible layers in one rectangle
-------------------------------------------

Open the photonics example. Enter ``1/0 1/10 1/99`` in the layer search
and press Return or click **Only**. You can also load
:download:`ports.lyp <../downloads/splitter/ports.lyp>`.
Search for ``1`` to find every datatype on layer 1, or use part of
a layer name. Separate alternatives with spaces or commas. Typing filters
the list. **Hide** switches off matches. Clearing the search keeps
visibility unchanged. Check the visible layers before exporting, since
some of the terms may have no matches.

Zoom into the splitter and choose **SVG Clip** (Cmd+3 or Ctrl+3).
Drag from either corner. Check the dimensions and release to select
a new file. Esc cancels. Layers stay aligned and can be toggled
independently in a layer-aware SVG editor.

.. image:: ../images/svg-clip-desktop.png
   :alt: A 55 by 30 micrometre box across three visible layers of a SiEPIC splitter
   :width: 100%

**Use the exact same rectangle again.** Cmd+J or Ctrl+J opens **Go to area or export SVG**.
The dialog starts with your last box in the current cell, or the visible area.
Enter ``53000,121000,108000,151000`` in the splitter example. These are the
lower-left and upper-right corners in integer DBU. You can paste an entire
``--window=…`` token or the space-separated value from SVG ``data-window-dbu``.
Choose **Zoom to area** to see the surroundings or **Export SVG** to use the
exact rectangle. Match the original file, cell, layers, labels and background.

:download:`SVG drawing <../downloads/splitter/splitter.svg>` ·
:download:`Expected report <../downloads/splitter/review.json>` ·
:download:`SiEPIC license <../downloads/splitter/SiEPIC-MIT.txt>`

Turn labels off to exclude strings. Overlapping labels can remain in a
hidden group when text is enabled. Review sensitive names before sharing.
Use the transparent background for slides. A dense export can fail.
Shrink the box or show fewer layers. For exact DBU bounds and a script,
see :doc:`layout-exchange`.

Select a polygon and press Q
-----------------------------

Choose **Inverter** on the start screen or open the inverter from the
examples menu. This selects record 13 on layer 65/20.
In another file click the polygon with the inspection tool. Space cycles
through overlaps. Zoom in past array boxes.

.. image:: ../images/polygon-selected.png
   :alt: White handles mark the selected active polygon among overlapping SKY130 layers
   :width: 100%

Press **Q** or use **Edit vertices**. Click numbered point 3, change
X from 1010 to 1020 DBU and apply. Add or remove points with the row
controls. The table uses coordinates local to the owning cell.
Where supported, switch to µm for exact decimal entry. Off-grid input
needs correction. For a shared polygon, choose the scope as shown below.

.. image:: ../images/polygon-editor.png
   :alt: Vertex 3 on 65/20 highlighted at its new coordinates of 1020, 2485 DBU
   :width: 90%

* Press **P**, enter a layer/datatype pair and click successive corners.
  Hold Shift for horizontal or vertical edges. Backspace removes the last
  point. Click the first point, double-click or press Enter to close. Esc cancels.
* **Delete** removes the selection and its properties. Cmd/Ctrl+Z undoes.
  Cmd/Ctrl+Shift+Z redoes. Cmd/Ctrl+S saves a **new layout copy**.
  Select a label before saving to change its string in the exported file.
  A copy includes all cells and layers, including hidden layers.
* On Windows and Linux, Ctrl+N starts a blank TOP cell at 1 nm/DBU.
  On macOS, Cmd+N creates an editable design project with separate save
  and export actions, described below.

Change just one of two splitters
----------------------------------

#. Open the SiEPIC interferometer at the top cell. Type ``68/0`` in the layer
   search field and press Enter. Zoom to the rectangle centered at
   (87.4, 132) µm, click it and press **Q**.
#. Check that the dialog shows ``ebeam_y_1550``, record 5. Leave **Only Here**
   selected. Change Y for point 3 from 3500 to 3600 DBU. The table shows
   local coordinates. The canvas shows the placed polygon.
#. Apply. This splitter now uses ``ebeam_y_1550_U1``. The other still uses
   the original cell. Undo restores the array. Redo and save a new OASIS
   file. Delete also lets you remove just one placed polygon.

.. image:: ../images/instance-editor.png
   :alt: Only Here selected with the third Y coordinate set to 3600 DBU
   :width: 90%

**All Placements** changes the shared definition, including hidden and
off-screen instances. If only the global confirmation is available, cancel
and pick the actual contour from a true top cell. New polygons always
belong to the active definition. Isolation may change cell names, record
indices and hierarchy. Review dependent scripts and markers before delivery.

:download:`Request <../downloads/instance/edit.json>` ·
:download:`Edited window <../downloads/instance/placement.svg>` ·
:download:`Readback <../downloads/instance/review.json>` ·
:download:`License <../downloads/instance/SiEPIC-MIT.txt>`

Check the result in KLayout
---------------------------

Choose **Load Markers** in the macOS options menu, Windows inspector
or Linux actions (Maintenance on EL8). Open the difference report below.
A red outline marks its extent in the owning cell. Check layer visibility,
revision and grid before drawing a clip. Unlocated entries have a separate count.

.. image:: ../images/marker-review.png
   :alt: KLayout difference located in the inverter cell with bounds in red
   :width: 100%

:download:`Before <../downloads/vertex/before.svg>` ·
:download:`After <../downloads/vertex/after.svg>` ·
:download:`KLayout report <../downloads/vertex/change.lyrdb>` ·
:download:`Verification <../downloads/vertex/review.json>` ·
:download:`Modification note <../downloads/vertex/CHANGES.txt>` ·
:download:`SKY130 license <../downloads/vertex/SKY130-Apache-2.0.txt>`

The example changes a public standard cell for review. Keep the result
separate from your PDK or fabrication library.

Install layouttk 0.13.0
-------------------------

Download the package for your platform. Compare its SHA-256 with the
release manifest. Installers have no publisher signature or Apple
notarization. Keep the app and its engine together.

* **macOS 15+ · Apple silicon / Intel** · `DMG <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-macos-universal.dmg>`_ · `PKG <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-macos-universal.pkg>`_ · `ZIP <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-macos-universal.zip>`_
* **Windows x64** · `Installer <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-windows-x64-setup.exe>`_ · `Portable ZIP <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-windows-x64.zip>`_
* **Ubuntu 24.04 · GTK 4** · `DEB x86_64 <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop_0.13.0-1_amd64.deb>`_ · `DEB ARM64 <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop_0.13.0-1_arm64.deb>`_ · `tar.gz x86_64 <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-linux-x86_64.tar.gz>`_ · `tar.gz ARM64 <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-linux-aarch64.tar.gz>`_
* **Enterprise Linux 8 · GTK 3** · `RPM x86_64 <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-0.13.0-1.el8.x86_64.rpm>`_ · `tar.gz EL8 <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-linux-el8-x86_64.tar.gz>`_
* `Offline kit <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-offline.zip>`_ · `SHA256SUMS <https://github.com/zwh42/layouttk/releases/download/v0.13.0/SHA256SUMS>`_

On macOS drag the app from the DMG into Applications or use the PKG.
Windows setup installs for the current user. The ZIP includes the .NET
runtime. Start ``Layouttk.exe`` after extraction. On Linux use
``sudo apt install ./FILE.deb`` or ``sudo dnf install ./FILE.rpm`` with
the actual package name. Launch ``layouttk-viewer``. To run from a
tar archive, install the GTK dependencies listed below first.

Build from source and use the viewer
------------------------------------

Use the current source tree. Run your platform's commands from the repository root with Rust 1.95 or later.
If you downloaded a desktop archive, skip compilation.

**macOS 15 or later** uses Swift 6, SwiftUI, AppKit and Core Graphics.
Install Xcode or the command line tools with Swift 6. The build creates
an ad hoc signed app for the host architecture.

.. code-block:: sh

   bash desktop/macos/build.sh
   bash desktop/macos/test.sh
   bash desktop/macos/test-canvas.sh
   open target/desktop/layouttk.app

**Start a layout on macOS**

In the new design window, use these project editing commands.

#. Choose New Layout or press Command+N. Enter a top cell, DBU in nm and initial layers, for example TOP, 0.5 and ``1/0 7/2``. Coordinates and dimensions must be multiples of this unit. Snapping can be changed separately. Older projects use 1 nm per DBU.
#. Press B and drag or click opposite corners. Hold Shift for a square. Enter the lower left, width and height in nm to place or adjust a precise box. Press P to add polygon vertices and click the first vertex or press Return to finish.
#. Press Shift+P to draw a flush path with the width entered in nm (an even number of DBU). Click each bend and press Return. Press T to enter and place text. Shift constrains an ellipse to a circle. Both export as polygons with up to 96 vertices.
#. Press S, select a shape and choose Make Cell. Press I to place additional instances in the top cell. Use Edit cell to change the shared definition across all placements. One level of child cells is supported.
#. Command+S saves an editable ``.ltkdesign`` project. Command+O reopens it. Finish drawing before using Export to write GDSII or OASIS. Hidden geometry is included. Empty layers stay in the project. Rulers and unfinished vertices are temporary.

**Selection, vertices and measurement**

* Press S and drag from empty space to enclose visible shapes completely. Move the selection together, duplicate with Command+B or remove with Delete. Space cycles overlapping shapes. Right-click a layer to delete it and its geometry from every cell. Deleting the last layer creates an empty replacement. Command+Z undoes the operation.
* Press Q to browse selected objects. Switch between nm and integer DBU. Insert or remove polygon and path vertices using the row controls. Boxes expose two opposite corners and can be converted to polygons. The canvas previews edits live. Apply commits all changes together and Cancel discards them. E moves individual points on the canvas.
* Press R and click twice or drag. Toggle edge and vertex snapping independently of grid snapping. Green indicates geometry capture. Choose Free, HV (horizontal or vertical) or HVD (also 45° diagonals). Hold Shift for HV, Control for HVD or both for free angles. Command+K clears the ruler.

With canvas focus, F3 opens tool options.
G and Shift+G refine and coarsen snapping. F2 fits the cell and Shift+F2 fits the selection.
Esc cancels, Delete removes, Command+B duplicates, Command+Z undoes and Command+Y redoes.
Drawing keys follow the `KLayout community keyboard map <https://www.klayout.de/forum/uploads/editor/if/fm8o8g0y0apb.pdf>`_. Personal bindings are not imported.

**Inspect existing files** Open the bundled SiEPIC interferometer on the welcome screen. Use Command+O or drop a GDSII or OASIS file onto the viewer.
Search the sidebar for a cell or right-click a layer to show it alone.
Drag to pan, use the wheel or pinch to zoom, and press Command+0 to fit.
Command+1 selects the inspection tool. Option+Command+I toggles the inspector.
Press Command+2, then drag or pick two points to measure. Hold Shift to constrain
the axis. With canvas focus use arrows to pan and Return to pick the center.
Escape clears the selection. Shift+Command+D compares a second file.

In a ``.ltkdesign`` window, finish the current shape, set visibility,
then choose **Export & Tools** or press Cmd+3 to drag. Cmd+J accepts
exact DBU bounds. The vector clip uses the current cell, child placements
and project colors. A private temporary OASIS snapshot is removed after
the export attempt. Saving GDSII or OASIS includes hidden layers too.

**Windows x64** uses WPF and Fluent controls. Install the .NET 10 SDK,
Rust with the MSVC toolchain and Visual Studio C++ build tools. In PowerShell
run the following command. Keep the entire ``target/windows`` directory
together when launching ``Layouttk.exe`` again.

.. code-block:: powershell

   .\desktop\windows\build.ps1 -Run -Path tests\fixtures\public_layouts\openebl-mzi.oas

Use Ctrl+O to open a file and the wheel to zoom. With the canvas focused
press F to fit or M to measure between two points. Use **Compare** for
differences. Select GDSII or OASIS and choose **Check** to test whether
the document can be saved in that format.

.. figure:: ../images/desktop-windows-vertices.png
   :alt: X and Y in DBU alongside a numbered polygon and edit scope on Windows
   :width: 90%

   Windows · Double-click a coordinate to change it. **Only here**
   separates this placement. **All placements** edits the shared cell.

**Linux** uses system Python 3.11+, GTK 4.10+, PyGObject and Cairo.
The viewer runs independently of the layouttk wheel. On Ubuntu 24.04 run

.. code-block:: sh

   sudo apt-get install python3-gi python3-gi-cairo python3-cairo gir1.2-gtk-4.0
   cargo build --release --locked --manifest-path desktop/engine/Cargo.toml
   desktop/linux/layouttk-viewer tests/fixtures/public_layouts/openebl-mzi.oas

If Chinese characters appear as squares, install a CJK font with
``sudo apt install fonts-noto-cjk`` and reopen the viewer. Sidebar, zoom
and fit controls work without an SVG icon theme.

To make a portable Linux archive for the build machine’s architecture, run
``bash desktop/linux/build.sh``. The script prints the archive path.

Use Ctrl+O to open, Ctrl+F to find a cell, Ctrl+0 to fit, Ctrl+M to toggle
the ruler and Ctrl+Shift+O to compare. Use **More** for conversion checks.

.. figure:: ../images/desktop-gtk.png
   :alt: A single SKY130 cell and the layer list on Ubuntu in English
   :width: 100%

   Ubuntu · The inverter opens with a polygon on 65/20 selected.
   Use **Vertices (Q)** to inspect its four corners.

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

Enterprise Linux 8
--------------------------------------

Version 0.7.0 adds a separate `EL8 x86_64 <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-linux-el8-x86_64.tar.gz>`_
archive. It bundles a static musl engine. Install the distribution's GTK 3
bindings with ``sudo dnf install python3 python3-gobject python3-cairo gtk3 librsvg2``.
Extract the whole directory and launch ``./layouttk-viewer examples/sky130-inv.gds``.
The compact shell supports cell and layer selection, pan, zoom, fit, preflight
and comparison reports. The GTK 3 app also supports picking, Q edits, marker navigation
and SVG clips. Use GTK 4 for the ruler and interactive comparison bookmarks. The shell uses system Python 3.6 on EL8. The library
still requires 3.11+. See the
`build instructions <https://github.com/zwh42/layouttk/blob/main/desktop/linux/README.md>`_.

Inspect stored records
-------------------------

Use **Doctor** in the desktop app to scan all stored cells. **Preview repair** simulates ``layouttk repair mask.oas --simplify --deduplicate`` and **Preview optimization** simulates ``layouttk optimize mask.oas``. Both leave the open snapshot unchanged.

Use Layout Diagnostics on macOS, the check selector on Windows or **More** on GTK 4 (**Maintenance** on EL8). Reports include up to 100 examples with zero-based record indices.
