Line and space test patterns
============================

Run ``python -m pip install --find-links https://github.com/zwh42/layouttk/releases/expanded_assets/v0.12.0 "layouttk==0.12.0"`` with Python 3.11 or later.
The :download:`line_space.py script <../../examples/test_patterns/line_space.py>`
uses ``layouttk.patterns.line_space_matrix()``. Run it from the repository
root with a new output directory. If you downloaded the script separately,
replace ``examples/test_patterns/line_space.py`` with its local path.

.. code-block:: sh

   python examples/test_patterns/line_space.py work/lines --variants
   layouttk verify work/lines/original.gds work/lines/original.oas --format json

The script writes the original layout in GDSII and OASIS and reports the path
to ``manifest.json`` on stdout. The manifest describes the original design.
Generation refuses an existing directory and stages the files together
before moving them into place. The standalone CLI is installed separately.

Inspect the result
------------------

Open either original in the desktop viewer or KLayout. Select ``TOP`` on the
1 nm grid. There are nine groups of ten vertical lines on ``1/0``. The three
columns use widths 80, 100 and 120 nm. The three rows use edge-to-edge gaps
100, 150 and 200 nm. Each line is 10 µm long. The total line area is 90 µm².
These values are for regression testing. Consult the chosen process rules
before preparing a manufacturing layout.

* Measure the center group ``W100_S150`` from its leftmost edge at x = 10000
  to its rightmost edge at x = 12350 DBU. Ten widths and nine gaps total
  2350 nm. Its TEXT anchor is at (10000, 32000) on ``10/0``.
* The ``ALIGN`` cross on ``11/0`` is centered at (0, −5000). The two rows of
  ``VERNIER`` on ``12/0`` and ``13/0`` share a center at (10000, −5000) and
  have pitches of 600 and 620 DBU.

With ``--variants``, the script also generates two comparison cases in each
format. Run the following commands individually. Both should return
``different`` and exit with code 1. Compare all layers to include the text.

.. code-block:: sh

   layouttk verify work/lines/original.gds work/lines/text.gds --format json
   layouttk verify work/lines/original.oas work/lines/shift.oas --format json

The text case changes only the center ID to ``CHANGED``. Expect
``geometry_equal`` true and ``stored_equal`` false. The shift case moves the
third line of the center group 1 DBU to the right. Both flags are false.
The total area stays the same, but an independent XOR on ``1/0`` measures
20,000 DBU² across two slivers.

Customize the matrix
--------------------

.. code-block:: python

   import json
   from layouttk import Layer, patterns

   layout, manifest = patterns.line_space_matrix(
       widths=[70, 90], gaps=[80, 100, 120], count=12, length=8_000,
       dbu_nm=0.5, line_layer=Layer(27, 3),
   )
   layout.write("custom.oas")
   print(json.dumps(manifest["groups"][0]))

All lengths and positions are integers in DBU. Here a width of 70 DBU means
35 nm. ``widths`` and ``gaps`` each take distinct positive values in the desired
order. ``count`` is at least two per group. The default ``limit=100_000`` bounds
the total line count. To set the step between groups, supply ``pitch=(dx, dy)``
in DBU. The X step must exceed the widest group and the Y step must exceed
``length + 2000`` to clear the text anchors. Omit it for automatic spacing.
Use distinct layers for ``line_layer``, ``label_layer``, ``alignment_layer`` and
both entries of ``vernier_layers``.

The second return value is a JSON-ready snapshot with schema version 1.
Each group records the ID, cell name, line layer, width, gap, span, origin
and label anchor in top-cell coordinates. Later layout edits leave the
snapshot unchanged.

The `migration tests <https://github.com/zwh42/layouttk/blob/main/tests/test_patterns.py>`_
also place the center group in a rotated 2 × 2 array. For a 90° rotation,
spacing (5000, 13000) in gdspy and gdstk becomes parent-coordinate steps
(0, 5000) and (−13000, 0) in layouttk. gdspy and layouttk use degrees for
reference rotations, while gdstk uses radians. The tests compare placed
geometry and label anchors using KLayout. See :doc:`interoperability`.
