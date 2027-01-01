<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/zwh42/layouttk/v0.13.0/brand/lockup-dark.png">
    <img src="https://raw.githubusercontent.com/zwh42/layouttk/v0.13.0/brand/lockup-light.png" width="250" alt="layouttk">
  </picture>
</h1>
<p align="center">
  <strong>GDSII and OASIS for chips, masks and photonics</strong><br>
  <a href="https://github.com/zwh42/layouttk/blob/main/README.zh-CN.md">简体中文</a> ·
  <a href="https://layouttk.readthedocs.io/en/latest/">Manual</a> ·
  <a href="https://layouttk.readthedocs.io/en/latest/gallery.html">Gallery</a> ·
  <a href="https://github.com/zwh42/layouttk/releases/tag/v0.13.0">Downloads</a>
</p>
<p align="center">
  <a href="https://pypi.org/project/layouttk/"><img alt="PyPI version" src="https://img.shields.io/pypi/v/layouttk?logo=pypi&amp;logoColor=white"></a>
  <a href="https://crates.io/crates/layouttk"><img alt="crates.io version" src="https://img.shields.io/crates/v/layouttk?logo=rust"></a>
  <a href="https://github.com/zwh42/layouttk/actions/workflows/ci.yml"><img alt="CI status" src="https://github.com/zwh42/layouttk/actions/workflows/ci.yml/badge.svg"></a>
</p>

<p align="center">
  <a href="https://layouttk.readthedocs.io/en/latest/asap7-3d.html"><img src="https://raw.githubusercontent.com/zwh42/layouttk/v0.13.0/docs/images/viewer-3d.png" alt="The native macOS Metal view of an ASAP7 flip-flop with nine layers and their height controls" width="100%"></a>
  <br>
  <a href="https://layouttk.readthedocs.io/en/latest/asap7-3d.html"><strong>Open the interactive web demo</strong></a> · <sub>Native macOS view above · ASAP7 flip-flop · 9 layers · 185 shapes · illustrative heights</sub>
</p>

<p align="center">
  <a href="#viewer-3d">3D viewer</a> · <a href="#gui">Desktop</a> · <a href="#installation">Install</a> · <a href="#first-layout">Quick start</a> · <a href="#automation">Automation</a>
</p>

Design a hierarchy, inspect placed geometry and compare revisions. The desktop app, Python, CLI and MCP use one Rust core and integer database units (DBU).

<a name="viewer-3d"></a>

## Inspect a layout in 3D

**Native desktop.** Open a layout, choose the visible layers and press **⌘4** on macOS or **Ctrl+4** on Windows and Linux. Drag to orbit, click a shape to find its layer, then press **X** to cut through the stack. The app draws the viewport in Metal, WPF 3D or GTK OpenGL, with no WebView or temporary HTML. [Controls and limits](https://layouttk.readthedocs.io/en/stable/viewer-3d.html) · [Performance measurements](https://github.com/zwh42/layouttk/blob/v0.13.0/desktop/benchmark.md#native-3d)

**Offline HTML.** Choose **Export 3D HTML…** in the main window or run the [standalone CLI](#installation) from the repository root. Open `inverter.html` locally to draw an angled section, import a height profile or save a PNG.

```sh
layouttk view 3d tests/fixtures/public_layouts/sky130-inv.gds inverter.html
```

For your own file, use `layouttk view 3d chip.oas chip.html --cell TOP`. Heights are illustrative until you [supply a stack in nanometres](https://github.com/zwh42/layouttk/blob/main/docs/en/viewer-3d.md). The [bundled example](https://github.com/zwh42/layouttk/blob/main/docs/en/_extra/asap7-3d.html) also works offline.

<details>
<summary>Reproduce the nine-layer view and inspect a cross section</summary>

```sh
layouttk view 3d tests/fixtures/public_layouts/asap7-stdcell.gds.gz asap7.html \
  --cell DFFHQNx3_ASAP7_75t_R --layer 2/0 --layer 7/0 --layer 10/0 --layer 16/0 \
  --layer 17/0 --layer 18/0 --layer 19/0 --layer 20/0 --layer 21/0
```

![Cross section through the flip-flop at Y = 540 DBU](https://raw.githubusercontent.com/zwh42/layouttk/v0.13.0/docs/images/viewer-3d-section.png)

Select **Section → Y** and set `540` DBU. **PNG** saves this view. **HTML** saves every layer originally exported, including layers you hide later. [ASAP7 source and BSD license](https://github.com/zwh42/layouttk/blob/main/tests/fixtures/public_layouts/README.md).

</details>

<a name="gui"></a>

## Review and edit on the desktop

Select English or Simplified Chinese on the start screen. Try either built-in example before opening your own file.

| Task | Try it |
| --- | --- |
| Share a detail | Open the SiEPIC interferometer. Filter to `1/0 1/10 1/99` and drag with **SVG Clip**. |
| Edit a vertex | Open the SKY130 inverter. Select a polygon, press **Q** and save a copy. |
| Open a large layout | Press **⌘⇧L** or **Ctrl+Shift+L** to scan and open selected pairs read-only. |

**layouttk 0.13.0** · [Install and use](https://github.com/zwh42/layouttk/blob/main/docs/en/desktop.rst) · [Try three workflows](https://github.com/zwh42/layouttk/blob/main/docs/en/layout-exchange.md)

| System | Desktop downloads |
| --- | --- |
| macOS 15+ · Apple silicon / Intel | [DMG](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-macos-universal.dmg) · [PKG](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-macos-universal.pkg) · [ZIP](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-macos-universal.zip) |
| Windows x64 | [Installer](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-windows-x64-setup.exe) · [Portable ZIP](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-windows-x64.zip) |
| Ubuntu 24.04 · GTK 4 | [DEB x86_64](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop_0.13.0-1_amd64.deb) · [DEB ARM64](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop_0.13.0-1_arm64.deb) · [tar.gz x86_64](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-linux-x86_64.tar.gz) · [tar.gz ARM64](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-linux-aarch64.tar.gz) |
| Enterprise Linux 8 · GTK 3 | [RPM x86_64](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-0.13.0-1.el8.x86_64.rpm) · [tar.gz EL8](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-linux-el8-x86_64.tar.gz) |

[Offline kit](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-offline.zip) · [SHA256SUMS](https://github.com/zwh42/layouttk/releases/download/v0.13.0/SHA256SUMS) · Installers lack publisher signatures and Apple notarization. Check the hashes and follow your organization's installation policy.

<details>
<summary>Desktop screenshots, offline 2D review and verified edits</summary>

![The SVG Clip tool framing a 55 by 30 micrometre splitter across three visible layers](https://raw.githubusercontent.com/zwh42/layouttk/v0.13.0/docs/images/svg-clip-desktop.png)

**Share one detail.** Open the SiEPIC interferometer. Type `1/0 1/10 1/99` in the layer search and press Return. Choose **SVG Clip** and drag a rectangle. Press Cmd+J or Ctrl+J to paste exact bounds. The [resulting SVG](https://github.com/zwh42/layouttk/blob/main/docs/downloads/splitter/splitter.svg) keeps the layer groups aligned. Pass along the [KLayout layer view](https://github.com/zwh42/layouttk/blob/main/docs/downloads/splitter/ports.lyp) and [DBU bounds](https://github.com/zwh42/layouttk/blob/main/docs/downloads/splitter/review.json) to reproduce the drawing.

**Change one vertex.** Open the inverter example and press **Q**. Click a numbered point, edit X or Y, then save a copy. **P** draws a polygon, **Space** cycles overlaps and **Delete** removes a selection. All Placements changes the shared definition. [See the coordinate editor](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/images/polygon-editor.png) or [inspect the verified 10 nm edit](https://github.com/zwh42/layouttk/blob/main/docs/downloads/vertex/review.json).

**Change just one of two splitters.** Pick its polygon from the top cell, press **Q** and leave [Only Here](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/images/instance-editor.png) selected. On the SiEPIC example, layouttk copies one cell. [Layer-by-layer checks in KLayout](https://github.com/zwh42/layouttk/blob/main/docs/downloads/instance/review.json) show the other splitter is unchanged.

**Open a large layout.** Press **Cmd+Shift+L** or **Ctrl+Shift+L** to count stored shapes and labels, then open selected layer pairs read-only. On an M4, selecting 67/0 from a 1 GiB synthetic GDSII took 1.54 s to scan and 1.54 s to open. The engine peaked below 20 MiB in three runs. [Method and data](https://github.com/zwh42/layouttk/blob/v0.13.0/desktop/benchmark.md)

**Review offline.** `layouttk view html chip.oas review.html --cell TOP` creates a self-contained page. Press **R** to select an area, then copy the DBU bounds or [arguments for MCP](https://github.com/zwh42/layouttk/blob/main/docs/en/agents.md). Hidden layers remain in the HTML. Share the clipped SVG to show just the selected region.

![layouttk on macOS showing a SiEPIC interferometer, the cell tree, layers and the selected waveguide’s instance path](https://raw.githubusercontent.com/zwh42/layouttk/v0.13.0/docs/images/desktop-macos.png)

**Trace a waveguide.** Open the bundled `openebl-mzi.oas`, isolate layer `1/0` and select the folded waveguide near the top. The inspector shows its cell, instance path and bounds before and after placement. Switch to the ruler to measure a gap.

**Draw on macOS.** Press ⌘N to start a design, B for a box, P for a polygon or I to place an instance. Save an editable `.ltkdesign` project and export GDSII or OASIS. Use Cmd+3 in the design window to clip the visible project layers into one SVG.

Extract the full desktop archive to keep the local engine with the app. The CLI is optional. Standard Linux builds use GTK 4.10+ and the EL8 build uses GTK 3. [Dependencies, shortcuts and file comparison](https://layouttk.readthedocs.io/en/latest/desktop.html)

[Industry workflows and design decisions](https://github.com/zwh42/layouttk/blob/main/docs/en/industry-workflows.md)

</details>

<a name="installation"></a>

## Install Python, CLI, Rust or MCP

Get **0.13.0** from [GitHub Releases](https://github.com/zwh42/layouttk/releases/tag/v0.13.0). The standalone CLI needs no Python, Node.js, KLayout or Homebrew libraries. The Linux build uses static musl, Windows links the C runtime statically and macOS uses system libraries.

<details>
<summary>0.13.0 packages and installation commands by platform</summary>

| Use | Install or download |
| --- | --- |
| [Python library](https://pypi.org/project/layouttk/0.13.0/) | `python -m pip install "layouttk==0.13.0"` for CPython 3.11+. Core geometry and file I/O have no third-party Python dependencies. |
| [Standalone CLI](https://layouttk.readthedocs.io/en/latest/command-line.html) | [macOS arm64](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-aarch64-apple-darwin.tar.gz) · [macOS Intel](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-x86_64-apple-darwin.tar.gz) · [Windows x64](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-x86_64-pc-windows-msvc.zip) · [Linux x86_64](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-x86_64-unknown-linux-musl.tar.gz) · [Linux ARM64](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-aarch64-unknown-linux-musl.tar.gz) |
| [npm CLI](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0.tgz) | Node.js 18+ · `npm install -g ./layouttk-0.13.0.tgz` |
| [Rust crate](https://crates.io/crates/layouttk/0.13.0) | `cargo add layouttk@0.13.0` for the library or `cargo install layouttk --version 0.13.0 --locked` for the CLI. Requires Rust 1.95+. |
| [MCP & Skill](https://layouttk.readthedocs.io/en/latest/agents.html) | `python -m pip install "layouttk[mcp]==0.13.0"` · [MCPB](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0.mcpb) · [Skill ZIP](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-agent-examples.zip) |

</details>

<details>
<summary>Python extras, Homebrew, offline installs and source builds</summary>

- Install `layouttk[numpy]` for arrays, `layouttk[torch]` for tensors or `layouttk[image]` for NumPy and Pillow. For example, run `python -m pip install "layouttk[image]==0.13.0"`.
- For Homebrew on macOS or Linux (x86_64 and ARM64), run `brew tap zwh42/layouttk https://github.com/zwh42/layouttk` followed by `brew install zwh42/layouttk/layouttk`.
- Download a [wheel](https://github.com/zwh42/layouttk/releases/tag/v0.13.0) for macOS (ARM64 or x86_64), Linux (ARM64 or x86_64, glibc 2.28+) or Windows x64. Install offline with `python -m pip install --no-index --no-deps PATH_TO_WHEEL.whl`.
- The static Linux x86_64 CLI targets Linux 3.2+ without AVX or AVX2. CLI archives include both language guides, a command schema and the Agent Skill.

</details>

<a name="first-layout"></a>

## Write a layout and check it

Save this as `first_mask.py` and run `python first_mask.py` in an empty directory. Each database unit (DBU) represents 1 nm. The `PAD` cell defines a 1 × 0.5 µm rectangle. The `TOP` cell places its lower-left corner at (2, 3) µm on layer `7/0`.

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

The script verifies both files by checking that the exclusive OR (XOR) with the expected placed rectangle is empty. With the CLI on your `PATH`, inspect the files, extract the layer and clip a window in the same directory.

```sh
layouttk inventory pad.oas
layouttk extract pad.oas metal.oas --top TOP --layer 7/0
layouttk check metal.oas --to gds --json
layouttk convert metal.oas metal.gds
layouttk verify pad.gds metal.gds
layouttk clip pad.oas roi.oas --top TOP --layer 7/0 --window 2100,3100,2600,3400
```

`check` reports whether the target encoder can represent the data. `verify` checks placed geometry and stored records separately. A renamed label can change the records even if the mask is identical.

[Getting started](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/getting-started.md) · [CLI guide](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/command-line.md) · [Migration from gdspy, gdstk and KLayout](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/interoperability.md)

## Photonics and test patterns

Use the [ring sweep](https://github.com/zwh42/layouttk/blob/v0.13.0/examples/photonics/ring_sweep.py) and [line-space matrix](https://github.com/zwh42/layouttk/blob/v0.13.0/examples/test_patterns/line_space.py) from the repository root with the Python library and CLI installed. Choose new output directories.

```sh
python examples/photonics/ring_sweep.py work/rings
layouttk verify work/rings/ring-sweep.gds work/rings/ring-sweep.oas
python examples/test_patterns/line_space.py work/lines --variants
```

- **[Silicon photonics](https://layouttk.readthedocs.io/en/latest/photonics-design.html)** · In `RING_SWEEP`, the three waveguide-to-ring gaps measure 150, 200 and 250 nm from bottom to top. The [KLayout regression](https://github.com/zwh42/layouttk/blob/v0.13.0/tests/test_photonics.py) measures the exported geometry. The [SiEPIC check](https://github.com/zwh42/layouttk/blob/v0.13.0/examples/photonics/verify_siepic.py) compares all 36 placed ports against `pins.json`. Replace the example layers and cross-sections with those from your PDK.
- **[Test patterns](https://layouttk.readthedocs.io/en/latest/test-patterns.html)** · Open `work/lines/original.gds` in the viewer and select `TOP`. The center group, `W100_S150`, spans 2350 nm. Compare with `text.oas` to find a changed label or `shift.oas` to locate a 1 nm line displacement that leaves total area unchanged.
- **[Handoff](https://layouttk.readthedocs.io/en/latest/handoff.html)** · `handoff.manifest()` records the file digest, grid, top cells, layer pairs and external check results. `handoff.verify()` detects a changed file or incomplete checklist. Run DRC, LVS and process signoff with the tools and rules required by the foundry.

## Working with existing layouts

| Task | CLI | Python |
| --- | --- | --- |
| Inspect cells, layers and repetitions | `inventory`, `inventory --summary` | `Layout.read()`, `cell.layers()` |
| Filter layers while decoding and retain a root's dependencies | `extract --layer 7/0 --top TOP` | `Layout.read(path, layers=[Layer(7, 0)], top="TOP")` |
| Clip multiple windows and preserve interior cell arrays | `clip --keep-hierarchy` | `Layout.clip_file(path, "TOP", windows, keep_hierarchy=True)` |
| Preflight a conversion or compare files | `check --json`, `verify` | `layout.diagnostics("gds")`, `analysis.compare_layouts(a, b)` |
| Create geometry and combine layers | `create`, `edit`, `boolean` | `shapes`, `templates`, `FlexPath`, `RobustPath`, `Region` |
| Exchange polygons with numerical code | `query polygons --placed` | `PolygonBatch.from_layout()`, `PolygonBatch.from_region()` |
| Render a window or export a preview | `raster png`, `view html` | `raster.to_mask()`, `raster.write_png()`, `to_svg()`, `write_viewer()` |
| Inspect layer heights and cross sections | `view 3d` | `write_viewer_3d()` |

For large files, `inventory` scans records without materializing shapes. `clip` uses two passes and skips array blocks outside the window. See the [layer filtering measurements](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/benchmarks.md) and [100 million placement viewport test](https://github.com/zwh42/layouttk/blob/v0.13.0/desktop/benchmark.md).

For repeated windows on the same file, use `clip --index mask.lti`, Python `ClipIndex` or `TileStore(..., index="mask.lti")`. See [indexed clipping and MCP preview](https://github.com/zwh42/layouttk/blob/main/docs/en/engineering.md) for snapshot checks, limits and disk costs.

| SiEPIC openEBL MZI rendered directly to PNG | NumPy image array converted to OASIS (viewed in KLayout) |
| :---: | :---: |
| <img src="https://raw.githubusercontent.com/zwh42/layouttk/main/docs/images/openebl-mzi-1-0.png" width="400" alt="Layer 1/0 rendered by layouttk from the SiEPIC openEBL MZI OASIS layout"> | <img src="https://raw.githubusercontent.com/zwh42/layouttk/main/.agents/skills/layouttk/assets/mona-lisa/mona-lisa-klayout.png" width="320" alt="KLayout with mona-lisa.oas open, displaying layer 67/20 in cell TOP"> |
| [Public layout examples](https://layouttk.readthedocs.io/en/latest/public-layouts.html) · [Visual Python workflows](https://layouttk.readthedocs.io/en/latest/python-visual-workflows.html) | [NumPy-to-OASIS Mona Lisa walkthrough](https://layouttk.readthedocs.io/en/latest/raster-images.html) |

<details>
<summary>Build a mask with a hole, properties and repeated placements</summary>

Use `Region` for Boolean operations and combine `Layer` values into an immutable `LayerSet` for filtering. The example writes a repeated reference with a typed property on the source geometry.

```python
from layouttk import Layer, Layout, Property, Region

chip = Layout("MASK", dbu_nm=1)
metal = Layer(67, 20)
leaf = chip.add_cell("CONTACT")
opening = Region.box((0, 0), (100, 100)) - Region.box((20, 20), (80, 80))
leaf.add_region(opening, layer=metal)
leaf.set_properties([Property.gds(7, b"contact")], element=0)

top = chip.add_cell("TOP")
top.add_reference(leaf, (300, -100))
chip.set_repetition("TOP", 0, [(50, 30), (-40, 10)])
chip.write("chip.oas")

restored = Layout.read("chip.oas", layers=metal + Layer(68, 20), top="TOP")
assert restored.cell("TOP").layers() == (metal,)
```

[Python workflows](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/python-workflows.md) · [Polygon drafting and rounding](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/polygon-drafts.md)

</details>

<details>
<summary>Exchange integer polygon coordinates with NumPy, PyTorch and DLPack</summary>

`PolygonBatch.from_layout()` takes an independent snapshot of local polygons in a cell. Use `PolygonBatch.from_region(cell.region(layer))` for placed material. Compatible CPU arrays can share the packed `int64` buffers with `copy=False`. Inserting into a layout copies the coordinates. GPU transfers require an explicit copy.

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

[Python API and memory sharing](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/python-api.md)

</details>

<details>
<summary>Convert a binary image to OASIS</summary>

Install `layouttk[image]` and download [mona-lisa.jpg](https://raw.githubusercontent.com/zwh42/layouttk/main/.agents/skills/layouttk/assets/mona-lisa/mona-lisa.jpg). This example chooses its own threshold. Each nonzero pixel fills a 10 nm square, with row zero at the top of the image.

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

[Round-trip script and OASIS output](https://github.com/zwh42/layouttk/tree/main/.agents/skills/layouttk/assets/mona-lisa) · [Raster guide](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/raster-images.md) · [Public domain C2RMF scan](https://commons.wikimedia.org/wiki/File:Mona_Lisa,_by_Leonardo_da_Vinci,_from_C2RMF_retouched.jpg)

</details>

<details>
<summary>Extract a layer in Rust</summary>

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

Use `layouttk::file_workflows::{inventory, verify, clip_file}` for file scanning, verification and two-pass clipping. [Rust API](https://docs.rs/layouttk/0.13.0/layouttk/)

</details>

## Generate an OASIS array from text or a picture

Use the standalone CLI from the 0.13.0 release. The first command previews six rectangles. The second writes one compact reference array to a new file. The third previews a PNG you supply.

```sh
layouttk generate --prompt '3x2 rectangles on layer 7/0, size 80x40 nm, pitch 200x120 nm'
layouttk generate --prompt '3x2 rectangles on layer 7/0, size 80x40 nm, pitch 200x120 nm' -o pads.oas
layouttk generate --image logo.png --prompt 'image on layer 67/20, pixel 10 nm, luma threshold 128, dark'
```

Check the layer, grid, placed counts and bounds before writing. To pin a preview, repeat with `--input-sha256` and the returned `report.input_sha256`. For a compound motif, the host agent translates your request to [a v1 design](https://github.com/zwh42/layouttk/blob/main/.agents/skills/layouttk/assets/pattern-array.json). The [generation guide](https://github.com/zwh42/layouttk/blob/main/.agents/skills/layouttk/references/generation.en.md) covers Python `generation.generate`, Flow `generate`, MCP `layout_generate` and the opt-in `layout_generate_export`. Check for these names before using an installed package.

## Automation

Run `layouttk-skill install .agents/skills` to install a fresh project Skill. With the MCP extra, `layouttk-mcp --root review --print-config` generates a read-only client entry for an existing folder. Check `layouttk://session`. For an existing file start with `layout_scan`. Ask for a picture with `layout_svg` or a layout file with `layout_clip`. Use `layout_markers` to locate KLayout findings and `layout_polygon` to inspect original vertices before editing. Exporting an edited copy requires `layout_export`, the checked input hash, an enabled output directory and a new filename. [Local Agent Skill](https://github.com/zwh42/layouttk/tree/main/.agents/skills/layouttk) · [MCP example with readback](https://github.com/zwh42/layouttk/blob/main/examples/public_layouts/polygon_edit.py)

For `layout_drc`, run `python -m pip install "layouttk[mcp,drc]==0.13.0"` in the server environment and restart the Python server. The [MCPB 0.13.0 extension](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0.mcpb) uses the base MCP dependencies. It can preview clips and read KLayout markers without the optional rule engine.

Pass `--format json` to read a structured CLI result or use `layouttk batch job.jsonl` for ordered jobs. Explore commands offline with `layouttk describe --json query bounds` and `layouttk guide --lang en`.

Register `layouttk-mcp --root /path/to/layouts` as a local stdio server. Check required layers and the grid with `layout_audit`. Use `layouttk query audit mask.oas --cell TOP --require-layer 7/0 --format json` or `hierarchy.audit(layout, "TOP", required_layers=[(7, 0)])` to count devices and detect missing material. Check `report.can_write` after preflight, and `geometry_equal` and `stored_equal` after comparison. Preview repairs and optimization with `layout_doctor` or in all three desktop apps. [Export a new file](https://layouttk.readthedocs.io/en/latest/engineering.html) with `layout_export` only when `--output-root` is set. The default `layout_query` limit is now 100,000.

**Engineering workflows** · [Spatial queries, repair, optimization, DRC, tiles, routing, curves and JSON jobs](https://github.com/zwh42/layouttk/blob/main/docs/en/engineering.md).

[Agent Skill](https://github.com/zwh42/layouttk/blob/main/.agents/skills/layouttk/SKILL.md) · [ASAP7 and SiEPIC examples](https://layouttk.readthedocs.io/en/latest/public-layouts.html) · [Offline exercises](https://github.com/zwh42/layouttk/blob/main/.agents/skills/layouttk/references/workflows.en.md) · [Example bundle](https://raw.githubusercontent.com/zwh42/layouttk/main/docs/downloads/layouttk-agent-examples.zip) · [llms.txt](https://layouttk.readthedocs.io/en/latest/llms.txt) · [Full index](https://layouttk.readthedocs.io/en/latest/llms-full.txt)

## Format limits and migration

When porting a gdspy or gdstk script, check units, angle conventions and rounding rules. Use KLayout to read the exported file independently. Compare labels, properties and instance placement as well as filled geometry.

[Tool comparison](https://layouttk.readthedocs.io/en/latest/alternatives.html) · [gdspy coverage](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/gdspy-coverage.md) · [Silicon photonics interchange](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/silicon-photonics.md) · [CI checks](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/ci.md) · [Release process](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/releasing.md) · [Roadmap](https://layouttk.readthedocs.io/en/latest/roadmap.html)

<details>
<summary>Format coverage &amp; technical limits</summary>

| Area | Implemented behavior | Limits of this release |
| --- | --- | --- |
| **GDSII** | `BOUNDARY`, `PATH` (including absolute widths & end extensions), `TEXT` presentation/transforms, `SREF`, regular `AREF`, ordered numeric properties, multi-XY long boundaries, streamed cell writing, raw cells, timestamp edits & canonical SHA-1 hashes. | Signed 32-bit output coordinates, integral array steps. `BOX` imports as a rectangle polygon. `NODE` and absolute `STRANS` produce diagnostics. Even-length property payloads ending in NUL are checked for padding ambiguity. |
| **OASIS 1.0** | Native circles, rectangles, polygons, trapezoids, paths, text, placements, all regular & explicit repetition families, `CBLOCK`, CRC32/checksum32 verification, typed properties, repeated names, forward refs, name-table aliases & layer-name intervals. | Trapezoids write back as polygons/rectangles. Derived offsets & width bounds are normalized. Record order, timestamps & compression bytes may differ. Native SEMI P49 MULTIGON remains unsupported. |
| **Interchange** | Units, cell hierarchy, layer/type pairs, integer geometry & `S_GDS_PROPERTY` carrier. Strict encoder preflight via `diagnostics()` / `check --json`. Exact `--regrid-factor` and rational `resample()`. | General OASIS properties, native circles & irregular repetitions require explicit conversion for GDSII. Styled GDSII text and round-cap/absolute-width paths cannot encode directly in OASIS. Odd full-width paths need `--regrid-factor 2`. |
| **Resource budgets** | Decode-time layer filtering, low-memory `inventory`, and two-pass `clip` with recursive compact-array pruning. Default OASIS retained-data budget is 512 MiB (`--oas-budget-bytes` / `oas_budget_bytes`). | Per-`CBLOCK` limit is 64 MiB. Individual strings are limited to 1 MiB. Budget tracks retained model data separately from decoder buffers and allocator overhead. |

</details>

## License and acknowledgments

[LithoView](https://github.com/AuroralDiffraction/LithoView-GDS-Renderer) inspired the layer controls and cross sections in the 3D viewer. The mesh comes from layouttk’s Rust geometry engine.

layouttk is released under the [MIT License](https://github.com/zwh42/layouttk/blob/main/LICENSE). Its design draws on **Lucas H. Gabrielli’s [gdspy](https://github.com/heitzmann/gdspy) and [gdstk](https://github.com/heitzmann/gdstk)** (the ASCII polygon font derives from `gdspy.Text` and the Hobby spline adapts `gdspy`’s equations) and on **Matthias Köfferlein and the [KLayout](https://www.klayout.de/doc/programming/database_api.html) community** (layer identifiers, hierarchical queries, region operators, and independent file verification).

[Attribution](https://github.com/zwh42/layouttk/blob/main/NOTICE) · [Third-party licenses](https://github.com/zwh42/layouttk/blob/v0.13.0/THIRD-PARTY-LICENSES.txt) · [Rust stdlib notices](https://github.com/zwh42/layouttk/blob/v0.13.0/licenses/RUST-STDLIB-1.100.1.html)
