# layouttk · GDSII and OASIS layout toolkit

[Simplified Chinese README](https://github.com/zwh42/layouttk/blob/main/README.zh-CN.md)

[![PyPI](https://img.shields.io/pypi/v/layouttk)](https://pypi.org/project/layouttk/)
[![crates.io](https://img.shields.io/crates/v/layouttk)](https://crates.io/crates/layouttk)
[![CI](https://github.com/zwh42/layouttk/actions/workflows/ci.yml/badge.svg)](https://github.com/zwh42/layouttk/actions/workflows/ci.yml)

Read, write, extract, and verify hierarchical GDSII and OASIS files with Python, Rust, or a headless CLI. Select layers during decoding, clip windows directly from a file, and keep design coordinates on the integer database grid. Use Clipper2 polygon operations and exchange packed coordinates with NumPy or PyTorch.

[Project homepage](https://zwh42.github.io/layouttk/) · [English manual](https://layouttk.readthedocs.io/) · [Simplified Chinese manual](https://layouttk.readthedocs.io/en/latest/zh-CN/) · [AI documentation index](https://zwh42.github.io/layouttk/llms.txt)

[Generate OASIS and run agent examples on public layouts](#public-layouts-and-agent-examples) · [See the Mona Lisa go from a NumPy array to OASIS](#from-a-numpy-array-to-oasis--mona-lisa)

## Quick start

Install the package with CPython 3.11 or newer.

```sh
python -m pip install layouttk
```

Save this as `first_mask.py` and run `python first_mask.py`. It writes `pad.gds` and `pad.oas`, then reopens both files and checks a placed rectangle on layer `7/0`.

```python
from layouttk import Layer, Layout, Region

layout = Layout("MASK", dbu_nm=1)
metal = Layer(7, 0)
pad = layout.add_cell("PAD")
pad.add_region(Region.box((0, 0), (1000, 500)), layer=metal)
layout.add_cell("TOP").add_reference(pad, (2000, 3000))

for filename in ("pad.gds", "pad.oas"):
    layout.write(filename)
    restored = Layout.read(filename)
    expected = Region.box((2000, 3000), (3000, 3500))
    assert not (restored.cell("TOP").region(metal) ^ expected)
```

To inspect and extract layers from the command line, put the standalone executable on your `PATH` and run these commands in the same directory. [Download the CLI](https://github.com/zwh42/layouttk/releases/latest)

```sh
layouttk inventory pad.oas
layouttk extract pad.oas metal.oas --top TOP --layer 7/0
layouttk check metal.oas --to gds --json
layouttk convert metal.oas metal.gds
layouttk verify pad.gds metal.gds
layouttk clip pad.oas roi.oas --top TOP --layer 7/0 --window 2100,3100,2600,3400
```

[Getting started](https://docs.rs/layouttk/0.4.1/layouttk/guides/getting_started/) · [File exchange with gdspy, gdstk and KLayout](https://layouttk.readthedocs.io/en/latest/interoperability.html)

## Installation

The `numpy` and `torch` extras install the optional array dependencies. The `image` extra adds NumPy and Pillow for PNG output. Install the command-line tool with `cargo install layouttk --locked`, or add the Rust library to a Cargo project with `cargo add layouttk`.

Download a prebuilt wheel for Linux x86_64, macOS arm64, or Windows x64 and install it offline with `python -m pip install --no-index --no-deps PATH_TO_WHEEL.whl`. Core layout I/O and geometry require no third-party Python packages. [GitHub Release downloads](https://github.com/zwh42/layouttk/releases/latest)

The same platforms have standalone CLI archives. Unpack one and run the executable with no Python or Rust installation. Archives include English and Simplified Chinese command guides and an Agent Skill. Use `layouttk guide --lang en` for the built-in guide. On an internal network, agents can use `layouttk describe --json query bounds` to read one command’s options and example. The static Linux x86_64 baseline binary runs without AVX/AVX2 and has been tested on Linux 3.2. The project Homebrew tap installs the CLI on Apple Silicon macOS and Linux x86_64. [Standalone CLI and source archives](https://github.com/zwh42/layouttk/releases/latest)

Since 0.4.1, the CLI supports `--format json` for a versioned report and `layouttk batch` for an ordered JSONL request stream. Run `layouttk batch --help` locally or follow the create, extract, and verify example in the guide. [Command-line guide](https://docs.rs/layouttk/0.4.1/layouttk/guides/command_line/#run-a-sequence-of-commands)

```sh
brew tap zwh42/layouttk https://github.com/zwh42/layouttk
brew install zwh42/layouttk/layouttk
```

Practice layer delivery, photonics window clipping and delivery verification with the supplied sample. Each exercise includes a prompt for an internal agent and results you can check. [English examples](https://github.com/zwh42/layouttk/blob/main/.agents/skills/layouttk/references/workflows.en.md) · [Download the offline examples](https://zwh42.github.io/assets/files/layouttk-agent-examples.zip)

## Build from source

Use Rust 1.95 or newer. The Python package targets GIL-enabled CPython 3.11+ and uses maturin through PEP 517. From the repository root:

```sh
cargo install --locked --path .
python -m pip install .
```

## Inspect, extract, and verify layouts

```sh
layouttk inventory chip.oas --top CHIP
layouttk extract chip.oas metal.oas --top CHIP --layer 67/20 --layer 68/20
layouttk check metal.oas --to gds --json
layouttk clip chip.oas roi.oas --top CHIP --layer 67/20 --window=0,0,1000,800
```

`inventory` scans the file and reports the grid, selected cells, layer/type pairs, local repetitions and dependencies without loading the shapes into a layout. `verify` compares stored records and placed mask XOR separately. `clip` scans twice and writes flat material cells under an explicit placement and output budget. Repeating `--layer` selects multiple pairs. Extraction keeps placements and their target cells, including cells that become empty. A top-cell selection retains its dependency tree after decoding. `check` runs the target encoder and reports its first error without creating a file.

Use `layouttk create mask.json mask.oas` to generate a layout from a versioned JSON description. The command also accepts `-` for standard input. [Command-line guide](https://docs.rs/layouttk/0.4.1/layouttk/guides/command_line/)

Use `boolean` to combine or subtract placed layers, `query` to inspect shapes and cell details, and `edit` to apply multiple changes in one write. Use `raster` for masks and PNG, or `view` for an SVG or self-contained HTML preview. Run `layouttk --help` to see all groups.

## Python

```python
from layouttk import Layer, Layout, Property, Region

chip = Layout("MASK", dbu_nm=1)
leaf = chip.add_cell("CONTACT")
metal = Layer(67, 20)
opening = Region.box((0, 0), (100, 100)) - Region.box((20, 20), (80, 80))
leaf.add_region(opening, layer=metal)
leaf.set_properties([Property.gds(7, b"contact")], element=0)

top = chip.add_cell("TOP")
top.add_reference(leaf, (300, -100))
chip.set_repetition("TOP", 0, [(50, 30), (-40, 10)])  # additional parent-frame offsets
chip.write("chip.oas")
restored = Layout.read("chip.oas", layers=[metal], top="TOP")
assert restored.cell("TOP").layers() == (metal,)
assert restored.get_properties(cell="CONTACT", element=0)[0].values[1].value == b"contact"
```

`Layer(67, 20) + Layer(68, 20)` produces a `LayerSet` that can be passed directly to `Layout.read(..., layers=...)`. To combine filled geometry, get a `Region` with `cell.region(layer)`, then use `+`, `|`, `&`, `-`, or `^`. [Python API](https://docs.rs/layouttk/0.4.1/layouttk/guides/python_api/)

Lengths and widths are integer database units (DBU). File transforms and geometry functions with an `angle_deg` parameter accept degrees. The curve/path drawing language accepts radians. Polygon boundaries close implicitly. A cell handle retains its layout. A snapshot returned by `elements()` or `get_properties()` can be edited independently. A repetition retains an implicit origin and preserves duplicate placements.

Use `Property.named("PROCESS", 12, 5.0, b"raw")` for a named OASIS property. Use `PropertyValue` for explicit signedness or string kind, or `fractions.Fraction` for exact rational values. File, cell, cell-name, layer-name and element properties have separate scopes. When equal strings refer to different annotated OASIS table entries, `TableRef(value, reference)` keeps their identities distinct from literal values. Use `Layout.table_properties` and `lookup_table_properties` to inspect the entries. Python raises `UnsupportedFeatureError` for unrepresentable features, `LayoutError` for invalid layouts and `OSError` for I/O failures.

`Polygon` and `PolygonSet` keep drafting coordinates until an explicit grid conversion or insertion. This lets a sequence of transforms preserve off-grid construction points. The [polygon drafting guide](https://docs.rs/layouttk/0.4.1/layouttk/guides/polygon_drafts/) covers ownership, rounding and temporary operation grids. `elliptic_sector` supports solid and annular elliptical sectors, with either a sampling tolerance or a fixed vertex count.

The [Python workflow guide](https://docs.rs/layouttk/0.4.1/layouttk/guides/python_workflows/) has executable examples for photonics, extraction, KLayout region comparison and tensor exchange. The [gdspy functionality matrix](https://docs.rs/layouttk/0.4.1/layouttk/guides/gdspy_coverage/) maps the gdspy 1.6.13 drawing, hierarchy, file and viewer workflows to their layouttk equivalents and explains differences.

### NumPy and PyTorch

Install NumPy support with `python -m pip install "layouttk[numpy]"` or install both array frameworks with `python -m pip install "layouttk[torch]"`. Basic layout operations can run without either dependency.

```python
import numpy as np
from layouttk import Layout, PolygonBatch

xy = np.array([[0, 0], [20, 0], [0, 20]], dtype=np.int64)
indptr = np.array([0, 3], dtype=np.int64)
batch = PolygonBatch.from_numpy(xy, indptr, copy=False)
mask = Layout()
mask.add_cell("TOP")
batch.add_to(mask, "TOP", (1, 0))
snapshot = PolygonBatch.from_layout(mask, "TOP", (1, 0))
vertices, boundaries = snapshot.to_numpy(copy=False)
assert vertices.shape == (3, 2) and boundaries.tolist() == [0, 3]
```

Packed contours use CPU buffers with native-endian integer data. `copy=False` requests sharing between supported arrays. Insertion copies coordinates into the Rust layout. An exported batch owns its buffers and remains usable after the layout is released. Writable CPU tensors can share storage through `PolygonBatch.from_torch`, `to_torch` or DLPack. To work on a PyTorch device, use `batch.to_torch(device="mps", copy=True)` or specify a CUDA device, then bring the two result tensors back with `PolygonBatch.from_torch(points, starts, copy=True)`. Boolean results may include holes. Use `fracture()` to produce independent filled polygons for layout insertion. The buffer exchange follows the published [NumPy DLPack](https://numpy.org/doc/stable/reference/generated/numpy.from_dlpack.html) and [PyTorch DLPack](https://docs.pytorch.org/docs/stable/generated/torch.from_dlpack.html) conventions.

Use `raster.add_mask()` to insert a two-dimensional NumPy image on a layer, `raster.to_mask()` to sample a placed window, and `raster.write_png()` to save that window. [Binary image tutorial](https://docs.rs/layouttk/0.4.1/layouttk/guides/raster_images/)

## Public layouts and agent examples

Run these commands from the repository root with both the layouttk Python package and CLI installed.

**Generate OASIS.** Read layer `10/0` from an inverter in the ASU/Arm ASAP7 predictive 7 nm cell library and place four instances in an array. The resulting top cell is `INV_ROW`, with a 0.25 nm DBU. [ASAP7 cell library](https://github.com/The-OpenROAD-Project/asap7sc7p5t_28)

```sh
mkdir -p work
gzip -dc tests/fixtures/public_layouts/asap7-stdcell.gds.gz > work/asap7.gds
python examples/public_layouts/asap7_row.py work/asap7.gds work/asap7-row.oas
layouttk inventory work/asap7-row.oas
```

**Render PNG and add bounding boxes.** The input is a Mach–Zehnder interferometer submitted to SiEPIC openEBL for fabrication. Ask Pi to render layer `1/0` as a 1210 × 820 PNG, or ask OpenCode to write a bounding rectangle for each of that layer's 108 placed shapes to the new layer `900/0`. [Original OASIS submission](https://github.com/SiEPIC/openEBL-2024-10/blob/090cd97ceaf7805570ad756166686133b5eefe04/submissions/EBeam_LukasChrostowski_MZI.oas)

<img src="https://raw.githubusercontent.com/zwh42/layouttk/main/docs/images/openebl-mzi-1-0.png" width="605" alt="Layer 1/0 rendered by layouttk from the SiEPIC openEBL MZI OASIS layout">

Configure a model for the agent, then run its command from the checkout root.

```sh
pi --skill .agents/skills/layouttk/SKILL.md -p '/skill:layouttk Use layouttk to render tests/fixtures/public_layouts/openebl-mzi.oas, cell EBeam_LukasChrostowski_MZI, layer 1/0, to work/mzi.png. Use window 0,0,605000,410000 DBU and 500 DBU per pixel. Create work if needed and confirm the PNG dimensions.'
opencode run 'Load the layouttk skill. Use examples/public_layouts/pattern_boxes.py to add one bounding rectangle per placed shape on layer 1/0 of EBeam_LukasChrostowski_MZI in tests/fixtures/public_layouts/openebl-mzi.oas. Create work if needed. Write layer 900/0 in work/mzi-boxes.oas, read back the rectangles, and verify the source layer.'
```

[Examples and expected results](https://layouttk.readthedocs.io/en/latest/public-layouts.html) · [Simplified Chinese](https://layouttk.readthedocs.io/en/latest/zh-CN/public-layouts.html) · [Fixture sources and licenses](https://github.com/zwh42/layouttk/tree/main/tests/fixtures/public_layouts) · [KLayout Python and Ruby mapping](https://layouttk.readthedocs.io/en/latest/python-api.html#from-klayout-python-or-ruby)

## From a NumPy array to OASIS · Mona Lisa

| Source image | OASIS open in KLayout |
| :---: | :---: |
| <img src="https://raw.githubusercontent.com/zwh42/layouttk/main/.agents/skills/layouttk/assets/mona-lisa/mona-lisa.jpg" width="220" alt="Mona Lisa by Leonardo da Vinci"> | <img src="https://raw.githubusercontent.com/zwh42/layouttk/main/.agents/skills/layouttk/assets/mona-lisa/mona-lisa-klayout.png" width="360" alt="KLayout with mona-lisa.oas open, displaying layer 67/20 in cell TOP"> |

Run `python -m pip install "layouttk[image]"` in a terminal. Save the image as `mona-lisa.jpg` and run this Python code in the same folder. [Download the source image](https://raw.githubusercontent.com/zwh42/layouttk/main/.agents/skills/layouttk/assets/mona-lisa/mona-lisa.jpg)

```python
import numpy as np
from PIL import Image

from layouttk import Layer, Layout, raster

with Image.open("mona-lisa.jpg") as image:
    mask = np.asarray(image.convert("L")) >= 128

layout = Layout("MONA_LISA", dbu_nm=1)
layout.add_cell("TOP")
raster.add_mask(layout, "TOP", Layer(67, 20), mask, pixel_size=10)
layout.write("mona-lisa.oas")
```

If you already have a 2D NumPy array, pass it to `raster.add_mask` as `mask`. Zero means background and any nonzero value means fill. The example fills grayscale values of 128 or higher on layer `67/20` of cell `TOP`. Each pixel is 10 nm square. Open `mona-lisa.oas` in KLayout to view the result.

The full script reads the OASIS file back, verifies every pixel, and writes a binary PNG. The screenshot shows `mona-lisa.oas` open in KLayout. [Full script and instructions](https://github.com/zwh42/layouttk/tree/main/.agents/skills/layouttk/assets/mona-lisa) · [Download the generated OASIS](https://raw.githubusercontent.com/zwh42/layouttk/main/.agents/skills/layouttk/assets/mona-lisa/mona-lisa.oas) · [Download the offline examples](https://zwh42.github.io/assets/files/layouttk-agent-examples.zip)

The source image is a C2RMF reproduction of Leonardo da Vinci's public-domain painting. [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Mona_Lisa,_by_Leonardo_da_Vinci,_from_C2RMF_retouched.jpg)

## Rust

```rust
use std::collections::BTreeSet;
use layouttk::{Format, Layer};

fn extract() -> layouttk::Result<()> {
    let layers = BTreeSet::from([Layer { number: 67, datatype: 20 }]);
    let mut chip = layouttk::read("chip.gds", Some(&layers))?;
    chip.retain_tree("TOP")?;
    layouttk::check_write(&chip, Format::Oasis)?;
    layouttk::write(&chip, "metal.oas")
}
```

`read_from` accepts a reader without seeking. `write_to` accepts a writer and an explicit format. Path-based writes finish encoding to a temporary file in the destination directory before replacing the target. A failed format check leaves the previous output intact. For a split-library workflow, read with `allow_external_references=True`, inspect `external_references` and supply the missing definitions. A normal file write validates the full reference graph.

### Conversion and analysis

`Layout.diagnostics("gds")` and `layouttk check input.oas --to gds --json` enumerate conversion diagnostics with cell, element, layer, field and severity. File writes use the strict encoder. For an odd-width GDSII path, `layouttk convert input.gds output.oas --regrid-factor 2` refines the grid while preserving the physical width. Use `Layout.resample(target_dbu_meters)` for an arbitrary target grid. By default it requires exact representability. `Layout.reinterpret_dbu(...)` keeps the numeric coordinates unchanged and deliberately changes their physical size. Passing `rounding="nearest"` to `resample` explicitly snaps each dimension to the nearest target DBU with ties away from zero.

`analysis.compare_layouts` reports structural, metadata and per-layer geometry differences. `analysis.query_window` returns complete intersecting contours. `analysis.clip_windows` cuts geometry at the window boundaries. Export a single cell or element as SVG with `svg_fragment`, or embed raw GDSII records using `gds_tools.cell_bytes` and `gds_tools.element_bytes`. The [benchmark report](https://docs.rs/layouttk/0.4.1/layouttk/guides/benchmarks/) measures layer filtering and includes the generator, data hashes, memory and elapsed time.

## Format coverage

| Area | Implemented behavior | Limits of this release |
| --- | --- | --- |
| GDSII | BOUNDARY, PATH including absolute widths and path caps/extensions, TEXT presentation and transforms, SREF, regular AREF, ordered numeric element properties, multi-XY long boundaries. Streamed cell writing, raw cells, unit inspection, timestamp edits and canonical content hashes. | Signed 32-bit output coordinates, integral array steps. BOX imports as a rectangle polygon and retains its boxtype and properties. NODE and absolute STRANS produce diagnostics. Even-length property payloads ending in NUL are ambiguous with padding and require a representability check. |
| OASIS 1.0 | Native circles, rectangles, polygons, trapezoids, paths, text, placements, all regular and explicit repetition families, CBLOCK and signature verification. Typed properties, repeated names, forward references, property modals, name tables and layer-name intervals. | Trapezoids are written back as polygons or rectangles. Derived file offsets and width bounds are normalized. Exact record order, timestamps and compression bytes can change. |
| Interchange | Units, cell references, layer/type pairs, integer geometry and compatible attributes. The OASIS standard GDS property carrier preserves numeric attribute IDs and payload bytes. | General OASIS properties, native circles and irregular repetitions require an explicit representation change to reach GDSII. Styled GDSII text and absolute-width or round-cap paths cannot be represented directly in OASIS. An odd full-width PATH requires a finer output grid. |
| Metadata | GDSII keeps the library name and writes a micrometre display unit and deterministic timestamps. OASIS input uses the library name `LIBRARY`. | OASIS has no equivalent field for a GDSII library name. File properties, cell-body properties and cell-name table properties remain distinct. |

Layer filtering limits retained geometry. `inspect` still materializes the selected layout. For OASIS the default accounting budget for retained data is 512 MiB. Configure it with Rust `ReadOptions`, Python `oas_budget_bytes=` or CLI `--oas-budget-bytes`. This budget excludes decoder buffers and allocator overhead. Each compressed or uncompressed CBLOCK is limited to 64 MiB and individual strings to 1 MiB. Units and arbitrary rotations use floating-point real numbers. Hierarchy validation and layer selection preserve compact arrays. Polygon booleans use a signed winding rule. The experimental P49 MULTIGON codec is skipped pending an accessible specification and independent interoperability samples. See the [development roadmap](https://docs.rs/layouttk/0.4.1/layouttk/guides/upstream_research_and_roadmap/).

## Silicon photonics

Use [silicon photonics layout and handoff](https://docs.rs/layouttk/0.4.1/layouttk/guides/silicon_photonics/) to plan layer extraction for optical ports, tight curves, simulator windows and foundry handoff.

## Development and releases

Run Rust tests with `cargo test --locked`. For independent Python interoperability checks, build with `maturin build --release --locked`, install the wheel and test dependencies in a clean environment, and run `python -m pytest tests`. The Rust and Python distributions take their version from Cargo.toml. The release workflow verifies a matching tag, builds and checks the distributions, and publishes via registry trusted publishers. See the [three-platform wheel verification guide](https://docs.rs/layouttk/0.4.1/layouttk/guides/ci/) for the exact test matrix, artifact downloads and reproduction commands, and the [release guide](https://docs.rs/layouttk/0.4.1/layouttk/guides/releasing/) for registry setup.

The [upstream study and roadmap](https://docs.rs/layouttk/0.4.1/layouttk/guides/upstream_research_and_roadmap/) and [community requests with acceptance criteria](https://docs.rs/layouttk/0.4.1/layouttk/guides/community_needs/) document the public use cases behind the API.

## License and acknowledgments

layouttk is released under the [MIT License](https://github.com/zwh42/layouttk/blob/main/LICENSE). Its design draws on **Lucas H. Gabrielli’s gdspy and gdstk**, the contributors who built them, and the users who shared layout examples, bug reports and format expertise. The ASCII glyphs derive from gdspy.Text and the Hobby spline implementation adapts the equations in gdspy. We also thank Matthias Köfferlein and the KLayout contributors for their database API, region operations and independent file readers. Python layer identifiers, hierarchical queries and region operators draw on those conventions. See [gdspy](https://github.com/heitzmann/gdspy), [gdstk](https://github.com/heitzmann/gdstk), [KLayout database API](https://www.klayout.de/doc/programming/database_api.html), [KLayout Region](https://www.klayout.de/doc/code/class_Region.html), [project attribution](https://github.com/zwh42/layouttk/blob/main/NOTICE), [third-party license texts](https://docs.rs/crate/layouttk/0.4.1/source/THIRD-PARTY-LICENSES.txt), and [Rust standard-library notices](https://docs.rs/crate/layouttk/0.4.1/source/licenses/RUST-STDLIB-1.100.1.html).
