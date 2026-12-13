Connect silicon photonic components
====================================

Run ``python -m pip install "layouttk==0.6.0"`` with Python 3.11 or later.
The example follows the
`SiEPIC PinRec and DevRec conventions <https://github.com/SiEPIC/SiEPIC-Tools/wiki/Component-and-PCell-Layout>`_
for two-port components. The layer numbers and dimensions are synthetic.
Replace them with your process design kit (PDK) definitions before use.

Build and connect a taper
-------------------------

Run in a new directory. All distances are integer database units (DBU).
Here 1 DBU is 1 nm. Angles are counterclockwise degrees from +X.

.. code-block:: python

   from layouttk import Layer, Layout
   from layouttk import photonics as pic

   chip = Layout("CHIP", dbu_nm=1)
   top = chip.add_cell("TOP")
   layers = pic.Recognition(pin=Layer(1, 10), device=Layer(68),
                            pin_length=100, margin=500)
   strip = pic.CrossSection("strip", Layer(1), 450)
   wide = pic.CrossSection("wide", Layer(1), 900)
   taper = pic.taper(chip, "TAPER", strip, wide, 10_000, recognition=layers)
   bend = pic.bend(chip, "BEND", wide, 5000, recognition=layers)
   placed = taper.place(top, (3000, 2000), angle_deg=90, reflect_x=True)
   assert placed["opt2"].center == (3000, 12000)
   turn = bend.connect(top, placed["opt2"])
   pic.check_connection(placed["opt2"], turn["opt1"])
   chip.write("connected.gds")

   restored = Layout.read("connected.gds")
   local = pic.read_ports(restored.cell("TAPER"), layers,
                          {"opt1": strip, "opt2": wide})
   assert local["opt2"].center == (10000, 0)

Each builder creates a new named cell. A component holds its cell and a
snapshot of local ports. Placement adds a reference and returns a dictionary
of ports in the parent frame. Reflection about X precedes rotation.
Use the same parent frame when mating ports. Choose the moving terminal
with ``port="opt2"`` to connect a component backwards. An incompatible DBU,
section ID, layer, width or snapped terminal edge fails before insertion.
``check_connection`` also checks coincident centers and opposite directions.

* ``straight`` and ``taper`` take a total length greater than the marker length.
  The taper includes straight leads half a marker long at both ends.
* ``bend`` makes a 90° left turn. Set ``reflect_x=True`` on placement for a right
  turn. Both leads add half the marker length to the footprint.
* ``ring_bus`` uses a centerline radius, an edge-to-edge gap and a bus length.
  Both curved builders default to ``tolerance=0.25`` DBU before grid snapping.
  The radius must exceed half the width.

Use even widths and marker lengths so the centers and edges are on-grid.
The local PinRec PATH points out of DevRec, with the port label at its
midpoint. The margin expands the device box away from its port faces.
``read_ports`` checks the local, axis-aligned two-point markers, labels,
DevRec crossings and core widths at the terminals. Supply the expected
section for each label from the PDK or manifest. The stream cannot identify
a process from geometry alone. After editing a cell, read the ports again.

To inspect an existing device, pass the local cell and its validated ports to
``pic.Component(cell, local)``. The openEBL MZI regression reads 35 local
ports across 17 cells, including repeated OASIS pin paths. It replays the
placements reported by KLayout and checks 26 pairs of coincident, opposing
ports. See the :doc:`public layout samples <public-layouts>`.

Verify a coupling-gap sweep
---------------------------

Download :download:`ring_sweep.py <../../examples/photonics/ring_sweep.py>`
and :download:`verify_siepic.py <../../examples/photonics/verify_siepic.py>`
or use the copies under ``examples/photonics/``. Adjust the script paths
below if you saved them elsewhere. Choose a new output directory. Generation needs
only layouttk. The second command uses the separately installed CLI.

.. code-block:: sh

   python examples/photonics/ring_sweep.py work/rings
   layouttk verify work/rings/ring-sweep.gds work/rings/ring-sweep.oas

Open ``RING_SWEEP`` on layer ``1/0``. The three rows use gaps of 150, 200 and
250 nm from bottom to top. Expect three continuous access paths and three
closed rings. Each ring has a 5 µm centerline radius and a 450 nm width.
Both comparison flags should be true. The companion ``pins.json`` lists the
36 placed ports across 18 references in top coordinates.

The regression in ``tests/test_photonics.py`` measures the saved geometry in
KLayout. With a 0.25 DBU sampling tolerance before snapping, the maximum
radial deviation at the saved vertices is below 0.61 DBU on the outer
boundary and 0.48 DBU on the inner one. Each gap is exact at the closest
point. A separate 45° join of two 10,000 DBU straights lands at (7071, 7071),
less than 0.10 DBU from its ideal center. The final width is about 449.72 DBU.
For the same dimensions at 35°, the snapped edges disagree and the
connection is rejected.

For an independent pin check, use a separate environment with KLayout
and SiEPIC-Tools. The optional script calls ``find_pins()`` on each file
and compares names, centers, directions and widths against the manifest.

.. code-block:: sh

   python -m pip install "klayout==0.30.14" "SiEPIC==0.5.31"
   python examples/photonics/verify_siepic.py work/rings

This checks geometric connections and recognition data. Optical performance,
process rules, model library mapping and fabrication approval require the
selected process and its tools. See :doc:`silicon-photonics`.

Audit circuit connections (source builds only)
-----------------------------------------------

Install the Python library from the root of the ``codex/desktop-editing``
checkout with ``python -m pip install .`` in a new environment. The following
API and the example's ``--audit`` option are unavailable in 0.6.0.

Run the taper example above, then check the whole circuit. Each key identifies
one placed terminal, even if several instances use the same local port name.
Both placement dictionaries must use the same parent coordinates and DBU grid.

.. code-block:: python

   terminals = {f"taper.{name}": p for name, p in placed.items()}
   terminals.update({f"bend.{name}": p for name, p in turn.items()})
   report = pic.audit_connections(
       terminals,
       external=["taper.opt1", "bend.opt2"],
       expected=[("taper.opt2", "bend.opt1")],
   )
   assert report["ok"], report["issues"]
   assert report["connections"] == [["bend.opt1", "taper.opt2"]]

Every ``external`` port must stand alone. Each other terminal needs exactly
one peer at its integer DBU center. ``check_connection`` verifies their
directions, cross sections and, when available, snapped edges.
Use ``expected`` for the complete list of intended pairs. This catches swapped
logical connections even when all the physical seams align. Omit it to
discover compatible pairs. An empty list means that no internal pairs are
allowed.

The JSON-ready report lists observed ``connections``, declared ``external``
IDs and ``issues``. Each issue has a ``code``, affected ``ports`` and a
``message``. For example, a 1 DBU gap produces two ``open`` terminals and a
``missing_pair`` if the pair was expected. Three or more coincident terminals
produce ``multiple``. Duplicate declarations, mixed grids and an empty input
raise ``ValueError``.

.. code-block:: sh

   python examples/photonics/ring_sweep.py --audit work/rings-audited

The ``connectivity`` section of ``pins.json`` records 15 pairs and six external
terminals. The example checks placement snapshots before export. After
editing, rebuild the snapshots. For a separate check,
``tests/test_photonics_connectivity.py`` reconstructs all 36 terminals from
the saved GDSII and OASIS files with KLayout. This audit covers connections
between components. Internal routing and optical coupling require separate checks.
