GDSII and OASIS layout gallery
================================================

Start with a public CMOS, BiCMOS or silicon-photonics layout. Each example links to the commands or Python script and shows what to verify in the output.
The layout inputs, upstream revisions and license texts are listed in the `public layout fixtures <https://github.com/zwh42/layouttk/tree/main/tests/fixtures/public_layouts>`_.

For a Python API walkthrough with actual output screenshots, see :doc:`Python examples on real GDSII and OASIS layouts <python-visual-workflows>`.

.. container:: layout-gallery

   .. container:: layout-gallery-card

      .. image:: ../images/sky130-inverter-layer-extraction.png
         :alt: SKY130 high-density inverter layout with metal layer 68/20 highlighted in teal

      .. rubric:: SKY130 inverter layer extraction

      Extract GDSII layer ``68/20`` from the Google/SkyWater high-density inverter and write OASIS. KLayout verifies its 1.38 × 3.20 µm bounds.

      `Run the SKY130 GDSII extraction <public-layouts.html#more-layouts-to-try>`_

   .. container:: layout-gallery-card

      .. image:: ../images/siepic-openebl-mzi-delay-lines.png
         :alt: Detail of the folded waveguide delay lines in the SiEPIC openEBL Mach–Zehnder interferometer on OASIS layer 1/0

      .. rubric:: SiEPIC openEBL silicon photonics

      Rasterize a Mach–Zehnder interferometer from an openEBL submission. The preview zooms in on the waveguides. The full ``1/0`` layer render is 1210 × 820 pixels at 500 nm per pixel.

      `Render the MZI from OASIS to PNG <public-layouts.html#render-an-oasis-layer-as-png>`_

   .. container:: layout-gallery-card

      .. image:: ../images/asap7-inverter-array-oasis.png
         :alt: Four instances of an ASAP7 predictive standard-cell inverter on layer 10/0 in an OASIS row

      .. rubric:: ASAP7 standard-cell array

      Place four inverters from the ASU/Arm predictive library in one compact OASIS array. Check the 728 DBU pitch at 0.25 nm per DBU.

      `Build the ASAP7 OASIS array <public-layouts.html#generate-oasis-from-a-7-nm-predictive-cell-library>`_

   .. container:: layout-gallery-card

      .. image:: ../images/caravel-sky130-corner-window.png
         :alt: Metal 71/20 clipped from a 150 micrometre square corner of the Caravel SKY130 user-project wrapper

      .. rubric:: Caravel chip wrapper clip

      Clip the SKY130 shuttle wrapper to a 150 × 150 µm window. The result contains 13 polygons on layer ``71/20``.

      `Clip the Caravel GDSII window <public-layouts.html#more-layouts-to-try>`_

   .. container:: layout-gallery-card

      .. image:: ../images/ihp-sg13g2-inverter.png
         :alt: IHP SG13G2 BiCMOS standard-cell inverter with the extracted 8/0 metal layer highlighted

      .. rubric:: IHP SG13G2 inverter

      Export layer ``8/0`` of the open 130 nm SiGe BiCMOS inverter to OASIS. Compare its placed material with the GDSII source in KLayout.

      `Run the SG13G2 layer extraction <public-layouts.html#more-layouts-to-try>`_

   .. container:: layout-gallery-card

      .. image:: ../images/gdstk-oasis-layer-to-gdsii.png
         :alt: Two-layer gdstk OASIS input and filtered GDSII output retaining the same placed rectangle on layer 7/0

      .. rubric:: Convert gdstk OASIS to GDSII

      Select one layer while reading a gdstk file. The resulting GDSII keeps the child cell and its placement. KLayout verifies the shape with XOR.

      `Run the gdstk-to-KLayout exchange example <interoperability.html#extract-a-gdstk-layer-and-verify-it-in-klayout>`_

Move an existing gdspy, gdstk or KLayout workflow
--------------------------------------------------

* **gdspy.** Map ``GdsLibrary``, ``CellReference`` and polygon operations to
  layouttk. :doc:`gdspy API migration table <gdspy-coverage>`
* **gdstk.** Exchange GDSII and OASIS files. Convert user units to integer DBU
  and preflight structures before changing format.
  :doc:`gdstk units and file conversion <interoperability>`
* **KLayout Python or Ruby.** Map layer indices and recursive shape iteration
  to ``Layer`` and ``Cell.region()``. Verify material with ``klayout.db.Region``.
  :doc:`KLayout database API mapping <python-api>`
