GDSII and OASIS layout toolkit
==============================

Open a chip, mask or photonic layout. Inspect the layers, edit polygon vertices
or export one region as SVG. The desktop app, Python, CLI and MCP share
the same Rust engine and integer database units (DBU).

.. container:: quicklinks

   :doc:`Desktop app <desktop>`
   :doc:`Python <getting-started>`
   :doc:`CLI <command-line>`
   :doc:`Agents and MCP <agents>`

.. image:: ../images/svg-clip-desktop.png
   :alt: The SVG Clip tool selecting a 55 by 30 micrometre region across three layers
   :width: 100%
   :target: desktop.html

Try the examples
----------------

- **Export three layers.** Open the interferometer, enter ``1/0 1/10 1/99``
  in the layer search, press Enter and drag with **SVG Clip**.
- **Edit one corner.** Open the inverter and press **Q**. Choose a vertex,
  type its new coordinates and save a copy. :doc:`layout-exchange` covers
  both tasks in Python, the CLI and MCP, with KLayout readback.
- **Inspect a large file.** Press Cmd+Shift+L or Ctrl+Shift+L to open selected
  layers read-only. See :doc:`industry-workflows` for the scope and limits.

The screenshots show the bilingual source preview. The 0.10.0 installers
use the previous interface. See :doc:`desktop` for installation and language
settings.

Design and delivery
-------------------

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

`Project homepage <https://zwh42.github.io/layouttk/en/>`_ ·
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
