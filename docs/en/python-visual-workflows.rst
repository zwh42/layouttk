Python examples on real GDSII and OASIS layouts
==================================================

Use these cases to see what each Python operation reads, changes and writes. The input files come from the public ASAP7, SKY130, IHP SG13G2, Caravel and SiEPIC openEBL projects. Each output is validated before capture. The figures are raw KLayout viewport exports or Chrome captures of layouttk's own offline viewer. Paired KLayout views use the same coordinates and scale.

Run these commands from the repository root with Python 3.11 or later to install the image extra and run every case.

.. code-block:: sh

   python -m pip install --find-links https://github.com/zwh42/layouttk/releases/expanded_assets/v0.12.0 "layouttk[image]==0.12.0" klayout==0.30.14
   python examples/public_layouts/python_visual_workflows.py all work/python-layouts

Replace ``all`` with the case name shown under a heading to run it separately. Each case writes its files and ``report.json`` under its own output directory. For the optional CPU PyTorch version, install the ``torch`` extra and run ``arrays`` or ``all`` with ``--torch``.

:download:`Download the example script <../../examples/public_layouts/python_visual_workflows.py>` · `Input files and licenses <https://github.com/zwh42/layouttk/tree/main/tests/fixtures/public_layouts>`_

.. contents:: Cases
   :local:
   :depth: 1

.. _python-visual-cells:

Read layers and place an ASAP7 cell array
------------------------------------------------

**APIs** ``Layout``, ``LayerSet``, ``Cell.add_reference()``, ``hierarchy`` · **Case** ``cells``

Read layer ``10/0`` from the public ASAP7 7.5-track inverter, then add a parent with one regular array. At 0.25 nm per DBU, the pitch is 728 DBU (182 nm), including a 20 nm gap. KLayout reads four placements from one array and verifies the placed layer with XOR.

.. code-block:: python

   layout = Layout.read(source, top=ASAP7_CELL, layers=LayerSet(metal))
   top = layout.add_cell("INV_ROW")
   top.add_reference(ASAP7_CELL, columns=4, column_step=(pitch, 0))

.. container:: layout-gallery

   .. figure:: ../images/python-workflows/cells-before.png
      :alt: KLayout viewport of a single ASAP7 inverter on layer 10/0

      One source inverter at the left, on layer ``10/0``.

   .. figure:: ../images/python-workflows/cells-after.png
      :alt: KLayout viewport showing four ASAP7 inverter instances across the same camera

      Same view after adding one four-column reference array.

.. _python-visual-polygons:

Expand a SKY130 layer with PolygonSet and Region
------------------------------------------------

**APIs** ``Polygon``, ``PolygonSet.from_layout()``, ``offset()``, ``Cell.region()``, ``Region`` · **Case** ``polygons``

Layer ``67/20`` of the SKY130 high-density inverter contains six stored polygons. The draft offset joins them on this layer and grows the union by 100 DBU (100 nm). Subtract the original material to isolate the 1,686,600 square DBU expansion band. KLayout checks the band against its own sizing result.

.. code-block:: python

   original = cell.region(metal)
   expanded = PolygonSet.from_layout(layout, cell.name).offset(100, join_first=True)
   for polygon in expanded:
       polygon.layer = added
   expanded.add_to(layout, cell.name)
   added_material = cell.region(added) - original

.. container:: layout-gallery

   .. figure:: ../images/python-workflows/polygons-before.png
      :alt: KLayout viewport of the original SKY130 layer 67/20 in teal

      Original ``67/20`` material.

   .. figure:: ../images/python-workflows/polygons-after.png
      :alt: KLayout viewport of the same original teal polygons with an orange 100 nanometre expansion band

      Orange added material on ``900/0`` around the original teal polygons.

.. _python-visual-windows:

Query, clip and compare a Caravel corner
------------------------------------------------

**APIs** ``analysis.query_window()``, ``clip_windows()``, ``compare_layouts()``, ``hierarchy.remove_elements()`` · **Case** ``windows``

Use a 150 × 150 µm window on layer ``71/20`` of the Caravel user-project wrapper. The query returns 13 full contours that intersect the window. Clipping trims material at its edges and still yields 13 contours. The two results have a nonempty geometry XOR. KLayout independently intersects the source layer with the same rectangle.

.. code-block:: python

   hits = analysis.query_window(original, name, window, layers=[metal])
   (clips,) = analysis.clip_windows(original, name, [window], layers=[metal])
   comparison = analysis.compare_layouts(Layout.read(query_path), Layout.read(clip_path), layers=[metal])

.. container:: layout-gallery

   .. figure:: ../images/python-workflows/windows-before.png
      :alt: KLayout view of Caravel conductors extending beyond the orange query window

      Query result, with continuing shapes beyond the orange window.

   .. figure:: ../images/python-workflows/windows-after.png
      :alt: KLayout view of Caravel conductors cut exactly at the orange window boundary

      Clipped output. The orange frame is a display aid on ``900/0``.

.. _python-visual-paths-text:

Add a path and labels at a SiEPIC optical port
------------------------------------------------

**APIs** ``FlexPath``, ``quadratic()``, ``Layout.add_text()``, ``add_polygon_text()``, ``hierarchy.labels()`` · **Case** ``paths-text``

Find the original ``opt1`` label in the SiEPIC openEBL Mach–Zehnder interferometer at (60,000, 205,000) DBU. Draw a review path with a quadratic section on ``900/0`` and printable glyphs on ``901/0``. A separate GDSII/OASIS text label, ``REVIEW_NOTE``, is verified on readback. The guide and glyphs are review overlays. KLayout verifies zero XOR on the source waveguide layer ``1/0``.

.. code-block:: python

   label = next(e for e in hierarchy.labels(layout, MZI_CELL, layer=ports) if e["text"] == "opt1")
   x, y = label["origin"]
   route = FlexPath([(x, y), (x + 46_000, y + 27_000)], 1_800, layer=guide.number)
   route.quadratic([(x + 66_000, y + 28_000), (x + 83_000, y + 47_000)])
   route.add_to(layout, MZI_CELL)
   layout.add_text(MZI_CELL, ports, position, "REVIEW_NOTE")
   add_polygon_text(layout, MZI_CELL, captions, "PORT REVIEW", 8_000, position)

.. container:: layout-gallery

   .. figure:: ../images/python-workflows/paths-text-before.png
      :alt: KLayout viewport of the source SiEPIC layout around optical port opt1

      Source waveguide layer near the optical port.

   .. figure:: ../images/python-workflows/paths-text-after.png
      :alt: KLayout viewport with an orange curved review guide and white polygon text beside teal SiEPIC waveguides

      Orange review path and white polygon text over the source waveguide.

.. _python-visual-arrays:

Edit IHP SG13G2 metal with NumPy or PyTorch
------------------------------------------------

**APIs** ``PolygonBatch.from_layout()``, ``to_numpy()``, ``to_torch()``, ``add_to()`` · **Case** ``arrays``

Export the four local polygons of layer ``8/0`` from the SG13G2 inverter. The ``int64`` vertex buffer has shape ``(24, 2)`` and ``indptr`` has shape ``(5,)``. Shift every x coordinate by 2,300 DBU, then insert the result on ``900/0``. ``to_numpy(copy=True)`` makes an independent copy. The optional CPU tensor returned with ``copy=False`` shares the edited batch buffer. KLayout verifies the shift and the original layer.

.. code-block:: python

   vertices, indptr = batch.to_numpy(copy=True)
   moved = PolygonBatch.from_numpy(vertices, indptr, copy=False)
   if torch:
       xy, _ = moved.to_torch(copy=False)
       xy[:, 0].add_(2_300)
   else:
       vertices[:, 0] += 2_300
   moved.add_to(layout, IHP_CELL, translated)

.. figure:: ../images/python-workflows/arrays-after.png
   :alt: KLayout viewport with the original teal SG13G2 metal and its orange translated copy

   Left in teal, source layer ``8/0``. Right in orange, the 2.3 µm shift on ``900/0``.

.. _python-visual-raster:

Round-trip an openEBL waveguide through pixels
------------------------------------------------

**APIs** ``raster.to_mask()``, ``write_png()``, ``add_mask()`` · **Case** ``raster``

Sample the SiEPIC openEBL ``1/0`` layer at 500 nm per pixel. The full mask is 820 rows by 1,210 columns with 47,161 filled pixels. The cropped mask matches the corresponding slice of the full mask. Reconstruct the pixels as OASIS polygons and re-sample on the same grid for exact pixel equality. The figure zooms in to show the change from curves to pixel steps.

.. code-block:: python

   mask = raster.to_mask(layout, MZI_CELL, core, full, pixel_size=500)
   raster.write_png(layout, MZI_CELL, core, full, output / "mzi-mask.png", pixel_size=500)
   raster.add_mask(rebuilt, "PIXELS", core, mask, pixel_size=500)

.. container:: layout-gallery

   .. figure:: ../images/python-workflows/raster-before.png
      :alt: KLayout viewport of smooth original SiEPIC waveguide bends

      Original vector bends.

   .. figure:: ../images/python-workflows/raster-after.png
      :alt: KLayout viewport of the same waveguide bends as steps after the mask round trip

      Rebuilt OASIS on the 500 nm pixel grid, in the same view.

:download:`Download the full rasterized mask PNG <../images/openebl-mzi-1-0.png>`

.. _python-visual-templates:

Tile real SKY130 features inside a circular mask
------------------------------------------------

**APIs** ``templates.add_wafer_grid()``, ``alignment_mark()``, ``shapes.arc()`` · **Case** ``templates``

Use the extracted ``68/20`` layer of a SKY130 inverter as the tile in a circular placement example. The radius is 9 µm, with 0.5 µm of edge clearance. The case fits 23 inverters in three compact array rows. The blue ring shows the outer boundary and the orange cross is an alignment mark. KLayout verifies every placed footprint corner against the usable radius.

.. code-block:: python

   n = templates.add_wafer_grid(wafer, SKY130_CELL, (0, 0), 9_000,
                                gap=(450, 550), edge_clearance=500)
   wafer.add_region(shapes.arc((0, 0), 9_000, width=120, tolerance=12), layer=outline)
   marks.add_region(templates.alignment_mark((1_200, 1_200), width=240), layer=mark)

.. figure:: ../images/python-workflows/templates-after.png
   :alt: KLayout viewport of a blue circular mask outline with 23 SKY130 instances and an orange alignment cross

   Circular placement example using real 68/20 geometry as the tile.

.. _python-visual-gds-metadata:

Preserve GDSII cell bytes and attach a SKY130 property
------------------------------------------------------

**APIs** ``Property.gds()``, ``Cell.set_properties()``, ``gds_tools``, ``GdsWriter`` · **Case** ``gds-metadata``

Copy the SKY130 GDSII cell from its original structure bytes with matching precision. Its timestamp-independent cell hash matches. In a separate output, attach GDS property ``42=REVIEW`` to stored polygon 27. KLayout reads back the property and finds empty geometry XOR on ``67/20``. The figure shows the file's visible geometry. Check the property and hash results in ``report.json``.

.. code-block:: python

   unit, dbu = gds_tools.get_gds_units(SKY130)
   raw = gds_tools.get_binary_cells(SKY130)
   with gds_tools.GdsWriter(raw_copy, name=layout.name, unit=unit, precision=dbu) as writer:
       writer.write_binary_cells(raw.values())
   review = Property.gds(42, b"REVIEW")
   cell.set_properties([*cell.get_properties(element=element), review], element=element)

.. figure:: ../images/python-workflows/gds-metadata-after.png
   :alt: KLayout viewport of the real SKY130 cell reopened from GDSII after attaching property 42

   SKY130 GDSII output reopened after writing the element property.

.. _python-visual-viewer:

Inspect SiEPIC hierarchy in the offline viewer
------------------------------------------------

**APIs** ``write_viewer()``, ``write_svg()``, ``svg_fragment()`` · **Case** ``viewer``

Open the generated ``viewer.html``. Use the top right menu to switch languages. Set **Depth** to **All levels** or **0**. The source layer ``1/0`` and port layer ``1/10`` can be toggled independently. The full view resolves the SiEPIC waveguides and port labels. Depth 0 shows reference outlines around the top-level placements. The script also writes a standalone SVG and an SVG group for a stored reference.

Press **R** and drag around the splitter. Copy the outward-rounded DBU bounds for the desktop app. With all levels shown and at least one visible layer, **Copy MCP** prepares the selection for ``layout_svg``. Supply the original source path separately. The page runs offline. Hidden data remains in the HTML.

The viewer draws distant, compact cells around a local origin. It adds the
integer offset back when you copy a window. Keep the DBU values as integers
when passing them to other programs. If the local bounds exceed the browser's
safe integer range, enter the exact coordinates in the desktop app or CLI.

.. code-block:: python

   write_viewer(layout, output / "viewer.html", cell=MZI_CELL, colors=colors, label_size=4200)
   write_viewer(layout, output / "depth-zero.html", cell=MZI_CELL, depth=0,
                colors=colors, label_size=4200)
   write_svg(layout, output / "mzi.svg", cell=MZI_CELL, label_size=4200, scaling=0.001)
   fragment = svg_fragment(layout, MZI_CELL, element=0, id_prefix="mzi-reference")

.. container:: layout-gallery

   .. figure:: ../images/python-workflows/viewer-full.png
      :alt: Browser screenshot of layouttk's viewer with SiEPIC waveguides and ports at full hierarchy depth

      Actual offline HTML viewer in Chrome at full depth.

   .. figure:: ../images/python-workflows/viewer-depth-zero.png
      :alt: Browser screenshot of the same layouttk HTML viewer with dashed reference outlines at depth zero

      Same file geometry viewed at depth 0 through a second HTML export.
