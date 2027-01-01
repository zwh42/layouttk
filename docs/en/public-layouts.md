# Public layouts and agent workflows

Use these examples to generate an OASIS file from a published standard cell, inspect a silicon-photonics submission, or crop a chip wrapper. The repository includes five small, licensed layout inputs, upstream revisions, SHA-256 hashes, and a KLayout readback test suite. Run the commands from the root of a layouttk checkout. The Python examples require `python -m pip install --find-links https://github.com/zwh42/layouttk/releases/expanded_assets/v0.12.0 "layouttk==0.12.0"`. Install the standalone CLI or use `cargo install --git https://github.com/zwh42/layouttk --tag v0.12.0 --locked layouttk`. [Fixture provenance and licenses](https://github.com/zwh42/layouttk/tree/main/tests/fixtures/public_layouts) · [CLI installation](https://layouttk.readthedocs.io/en/latest/command-line.html)

```sh
mkdir -p work
layouttk --version
```

## Choose the interface

| Task | Python | Terminal and coding agents |
| --- | --- | --- |
| Read a layout and discover its DBU, cells, and layers | `Layout.read()`, `dbu_nm`, `top_cells`, `layers` | `layouttk inventory INPUT` |
| Walk a cell definition or resolve placements | `Cell.elements()`, `hierarchy.polygons()` | `layouttk query elements INPUT --cell TOP [--placed]` |
| Write or verify a delivery | `Layout.write()`, `analysis.compare_layouts()` | `layouttk check`, `layouttk extract`, `layouttk verify` |
| Export a region as pixels | `raster.write_png()` with the `image` extra | `layouttk raster png` |

A `Layout` owns named cell definitions and a physical grid. `Layer(number, datatype)` selects a pair in the file. Stored shapes use cell-local coordinates. A placed query resolves references and repetitions into the selected cell's coordinate system. Sizes and windows in this guide are integer DBU. For the KLayout Python and Ruby equivalents, see the [Python API reference](https://layouttk.readthedocs.io/en/latest/python-api.html).

For automation, run `layouttk describe --json raster png` to inspect one command. An `inventory` or `query` result provides `schema_version`, `status`, and a `report` on success. Use the exit code first. `verify` also returns a nonzero exit code for `status: "different"`. Inspect `report.geometry_equal` for placed material and `report.stored_equal` for stored records. After a quiet layout write such as `extract`, inventory the output. For `raster png`, verify that the output image opens and check its dimensions.

## Generate OASIS from a 7 nm predictive cell library

The input is the regular-threshold 7.5-track ASAP7 library from Arizona State University and Arm. The example reads layer `10/0` of `INVx1_ASAP7_75t_R` and makes a new top cell, `INV_ROW`. The Python script places one compact four-instance array. It derives the 728 DBU pitch from the inverter's layer bounds and a 20 nm gap. [ASAP7 standard-cell release](https://github.com/The-OpenROAD-Project/asap7sc7p5t_28) · [ASU predictive PDK](https://asap.asu.edu/)

```sh
gzip -dc tests/fixtures/public_layouts/asap7-stdcell.gds.gz > work/asap7.gds
python examples/public_layouts/asap7_row.py work/asap7.gds work/asap7-row.oas
layouttk inventory work/asap7-row.oas
layouttk query bounds work/asap7-row.oas --cell INV_ROW
```

Expect one top cell, one stored array with four placements, and only shape layer `10/0`. At 0.25 nm per DBU the row has bounds `[[0,-88],[2832,1168]]`. The regression test reads both formats with KLayout and checks the four placements using a geometry XOR.

## Render an OASIS layer as PNG

Lukas Chrostowski submitted this Mach–Zehnder interferometer to the October 2024 SiEPIC openEBL silicon-photonics run. Render the recorded `1/0` layer at 500 DBU per pixel. With a 1 nm input grid, the 605 µm × 410 µm window produces a 1210 × 820 grayscale PNG. Filled pixels are white and row zero is at the top. [Original openEBL submission](https://github.com/SiEPIC/openEBL-2024-10/blob/090cd97ceaf7805570ad756166686133b5eefe04/submissions/EBeam_LukasChrostowski_MZI.oas)

```sh
layouttk inventory tests/fixtures/public_layouts/openebl-mzi.oas
layouttk raster png tests/fixtures/public_layouts/openebl-mzi.oas work/mzi.png \
  --cell EBeam_LukasChrostowski_MZI --layer 1/0 \
  --window=0,0,605000,410000 --pixel-size 500
```

On success, the CLI writes `work/mzi.png` silently. The [preview rendered from this layout](https://github.com/zwh42/layouttk/blob/main/docs/images/openebl-mzi-1-0.png) contains 47,161 white pixels.

### Run the PNG task with Pi

Set up [Pi](https://docs.pi.dev/latest/cli) with a model and run from the checkout root. Pass the repository skill explicitly.

```sh
pi --skill .agents/skills/layouttk/SKILL.md -p '/skill:layouttk Use layouttk to inventory tests/fixtures/public_layouts/openebl-mzi.oas and render EBeam_LukasChrostowski_MZI layer 1/0 to work/mzi.png. Create work if needed. Use window 0,0,605000,410000 DBU and 500 DBU per pixel. Read the PNG file and return its path and dimensions.'
```

## Put one bounding rectangle per pattern on another layer

For this task a pattern is one placed shape on the source layer. The script uses `hierarchy.polygons()` to get individual contours in the top cell's DBU, including instances and repetitions. It writes one filled, axis-aligned rectangle per contour to `900/0` on the top cell. Overlapping shapes still get separate rectangles. For a path or circle, the contour comes from the geometry sampler. For bounds of connected material, start with `Cell.region()` and choose the connected components explicitly.

```sh
python examples/public_layouts/pattern_boxes.py \
  tests/fixtures/public_layouts/openebl-mzi.oas work/mzi-boxes.oas \
  --cell EBeam_LukasChrostowski_MZI --source-layer 1/0 --target-layer 900/0
layouttk query elements work/mzi-boxes.oas \
  --cell EBeam_LukasChrostowski_MZI --kind polygon --layer 900/0
layouttk verify tests/fixtures/public_layouts/openebl-mzi.oas work/mzi-boxes.oas --layer 1/0
```

The script reports `box_count: 108`. The rectangle query returns 108 stored records. The layer-scoped comparison reports `geometry_equal: true` and `stored_equal: true` for the source layer. The KLayout test also compares each rectangle's coordinates with its independently placed source contour.

### Run the bounding-box task with OpenCode

Run [OpenCode](https://opencode.ai/docs/cli/) from the checkout root with a configured model. The [project skill](https://opencode.ai/docs/skills/) is in `.agents/skills/layouttk/SKILL.md`.

```sh
opencode run 'Load the layouttk skill. From tests/fixtures/public_layouts/openebl-mzi.oas, use examples/public_layouts/pattern_boxes.py to put one bounding rectangle per placed pattern from layer 1/0 onto new layer 900/0 in EBeam_LukasChrostowski_MZI. Create work if needed and save to work/mzi-boxes.oas. Read back rectangle records and verify the original layer with layouttk. Report the output path, count, and geometry_equal and stored_equal values.'
```

## More layouts to try

| Dataset and local input | Reproducible case | Readback |
| --- | --- | --- |
| Google/SkyWater SKY130 open high-density cell library, `sky130-inv.gds` | Extract `68/20` from `sky130_fd_sc_hd__inv_1` and write OASIS. | Bounds `[[0,-240],[1380,2960]]` at 1 nm per DBU. |
| IHP SG13G2 open 130 nm SiGe BiCMOS library, `ihp-stdcell.gds.gz` | Decompress and extract `8/0` from `sg13g2_inv_1`. | Bounds `[[0,-220],[1440,4000]]` at 1 nm per DBU. |
| Efabless Caravel SKY130 shuttle template, `caravel-wrapper.gds.gz` | Clip `71/20` in `user_project_wrapper` to the 150 µm × 150 µm corner window below. | `WIN_1` with 13 output polygons on `71/20`. |

```sh
layouttk extract tests/fixtures/public_layouts/sky130-inv.gds work/sky130-metal.oas \
  --top sky130_fd_sc_hd__inv_1 --layer 68/20
gzip -dc tests/fixtures/public_layouts/ihp-stdcell.gds.gz > work/ihp.gds
layouttk extract work/ihp.gds work/ihp-metal.oas --top sg13g2_inv_1 --layer 8/0
gzip -dc tests/fixtures/public_layouts/caravel-wrapper.gds.gz > work/caravel.gds
layouttk clip work/caravel.gds work/caravel-corner.oas --top user_project_wrapper \
  --layer 71/20 --window=-50000,-50000,100000,100000
```

### Advanced-node research downloads

The ICCAD 2016 N7M2EUV benchmark provides four OASIS layouts. The authors scaled contest geometries to a 16 nm critical dimension for EUV simulation. The repository lists no explicit data license, so reach it through the authors' distribution. The example below renders the design layer. Layer `10000/0` marks the clip sites. [Authors' dataset](https://github.com/phdyang007/ICCAD16-N7M2EUV/tree/66e100385b1becde060723ac857481e526ced40f)

```sh
curl -fL https://raw.githubusercontent.com/phdyang007/ICCAD16-N7M2EUV/66e100385b1becde060723ac857481e526ced40f/testcase1.oas \
  -o work/iccad16-testcase1.oas
layouttk raster png work/iccad16-testcase1.oas work/iccad16-testcase1.png \
  --cell TOPCELL --layer 1000/0 --window=-66628,-134500,-64748,-132988 --pixel-size 4
```

Expect a 470 × 378 image at 4 nm per pixel. ASAP5 is a 5 nm predictive PDK whose linked repository provides technology and device resources. The pinned tree has no GDSII or OASIS layout input for this guide. [ASAP5 repository](https://github.com/The-OpenROAD-Project/asap5/tree/97962f34ae9754fabd119cfbb88137f9779acbfb)

## Verify the local examples

Install `pytest`, `klayout`, and `layouttk[image]` in the same Python environment. Run `python -m pytest tests/test_public_layouts.py` from the checkout root. The test suite reads the bundled inputs with no network access.

[KLayout scripting guide](https://www.klayout.de/doc-qt5/programming/index.html) · [klayout-tools real-cell and agent examples](https://klayout-tools.org/#quick-start) · [layouttk skill](https://github.com/zwh42/layouttk/blob/main/.agents/skills/layouttk/SKILL.md)
