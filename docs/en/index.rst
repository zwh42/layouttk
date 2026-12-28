GDSII and OASIS layout toolkit
==============================

layouttk is an open-source Python library, Rust crate and CLI for generating,
inspecting and converting hierarchical GDSII and OASIS files. It can filter by
layer during decoding and extract a top cell with its dependencies. Coordinates
use integer database units (DBU), and the physical grid spacing travels with
the layout.

**Try layouttk 0.10.0.** In the :doc:`desktop app <desktop>`,
drag a rectangle to export one layered SVG, or open the inverter example
and press Q to change a vertex. :doc:`layout-exchange` repeats both tasks
in Python, the CLI and MCP and checks the result in KLayout. Read the
:doc:`industry study <industry-workflows>` for the workflow and limits.

.. image:: ../images/svg-clip-desktop.png
   :alt: Dragging the SVG Clip tool over the three visible splitter layers
   :width: 100%

For a large file, press Cmd+Shift+L or Ctrl+Shift+L to inspect selected layers.
Follow :doc:`agents` to connect an MCP client or install the bundled Skill.

Generate a :doc:`ring sweep <photonics-design>` or a
:doc:`line and space matrix <test-patterns>`, inspect and compare the results,
then check the :doc:`handoff manifest <handoff>`.

Browse the :doc:`GDSII and OASIS layout gallery <gallery>` for SKY130, ASAP7
and silicon-photonics examples. Use :doc:`getting-started` to create and
verify a layout, or use
:doc:`command-line` to inspect, extract or convert an existing file. If you
already work with gdspy, gdstk or KLayout, compare capabilities in
:doc:`alternatives` and see :doc:`interoperability` for coordinate units, API
mappings and an exchange example.

For window deliveries, use ``clip --keep-hierarchy`` to retain subcells and
compact regular sub-arrays strictly inside the window. To build a mask, the
Python workflows show how to place die arrays, alignment marks and verniers.
See :doc:`command-line`, :doc:`python-workflows` and
:doc:`python-visual-workflows`.

`Project homepage <https://layouttk.readthedocs.io/>`_ ·
`GitHub <https://github.com/zwh42/layouttk>`_ ·
`layouttk Python package on PyPI <https://pypi.org/project/layouttk/>`_ ·
`crates.io <https://crates.io/crates/layouttk>`_ ·
`AI documentation index <llms.txt>`_ ·
`Full AI context (llms-full.txt) <llms-full.txt>`_

.. toctree::
   :maxdepth: 2
   :caption: Getting started

   getting-started
   alternatives
   gallery
   command-line
   agents
   desktop
   layout-exchange

.. toctree::
   :maxdepth: 2
   :caption: User guide

   engineering
   public-layouts
   python-visual-workflows
   python-workflows
   test-patterns
   photonics-design
   handoff
   interoperability
   silicon-photonics
   polygon-drafts
   raster-images
   gdspy-coverage

.. toctree::
   :maxdepth: 2
   :caption: Reference

   python-api
   Rust API <https://docs.rs/layouttk/latest/layouttk/>
   benchmarks

.. toctree::
   :maxdepth: 1
   :caption: Development

   roadmap
   community-needs
   industry-workflows
   upstream-research-and-roadmap
   ci
   releasing
