<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/nanoOPC/layouttk/9f6f8d709863fa04585fc468abec30a508003ecf/brand/lockup-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/nanoOPC/layouttk/9f6f8d709863fa04585fc468abec30a508003ecf/brand/lockup-light.png">
    <img src="https://raw.githubusercontent.com/nanoOPC/layouttk/9f6f8d709863fa04585fc468abec30a508003ecf/brand/lockup.png" width="340" alt="layouttk">
  </picture>
</h1>
<p align="center"><strong>Build, inspect and verify GDSII and OASIS layouts</strong></p>
<p align="center">
  <strong>English</strong> · <a href="https://github.com/nanoOPC/layouttk/blob/codex/desktop-editing/README.zh-CN.md">Simplified Chinese</a> ·
  <a href="https://layouttk.readthedocs.io/en/latest/">Manual</a> ·
  <a href="https://github.com/nanoOPC/layouttk/releases/tag/v0.6.0">Downloads</a> ·
  <a href="https://layouttk.readthedocs.io/en/latest/gallery.html">Gallery</a> ·
  <a href="https://layouttk.readthedocs.io/en/latest/roadmap.html">Roadmap</a>
</p>
<p align="center">
  <a href="https://pypi.org/project/layouttk/"><img alt="PyPI version" src="https://img.shields.io/pypi/v/layouttk?logo=pypi&amp;logoColor=white"></a>
  <a href="https://crates.io/crates/layouttk"><img alt="crates.io version" src="https://img.shields.io/crates/v/layouttk?logo=rust"></a>
  <a href="https://github.com/nanoOPC/layouttk/actions/workflows/ci.yml"><img alt="CI status" src="https://github.com/nanoOPC/layouttk/actions/workflows/ci.yml/badge.svg"></a>
</p>

**layouttk** uses one Rust core for chip, mask and photonic layouts. Generate a design in Python, inspect it in a native viewer and compare the exported files from the command line. The Python library, CLI and MCP server run without a display.

**Native editor · [development branch](https://github.com/nanoOPC/layouttk/blob/codex/desktop-editing/docs/en/desktop.rst).** Draw rectangles, polygons and paths on macOS, Windows and Linux. Drag vertices and path joints on the canvas, snap to vertices or exact midpoints, or enter coordinates directly. Create cells, place and transform instances, enter a shared definition and return to the parent view. Edits support undo, redo and Save As to a new GDSII or OASIS file. The 0.6.0 downloads below are read-only.

**Try the packaged examples.**

- Open `examples/precision/ring_bank.oas` and select the lower-left microring. Set its radius to 4800 DBU and gap to 400 DBU. Only this reference gets a new definition. Reopen a saved copy to edit the parameters again. The editor recognizes layouttk's ring PCells with intact metadata and geometry.
- In `examples/precision/alignment.gds`, snap the left path endpoint to the adjacent rectangle's edge midpoint. Run hierarchy DRC on `10/0` with spacing 100 DBU and area 200000 DBU². Inspect the 60 DBU gap and undersized square. Check coverage before interpreting results. Curved spacing and foundry signoff require separate checks.
- In `examples/workbench/rings.oas`, box-select the loose shapes and rotate, mirror, duplicate or change layers. In `masks.gds`, subtract layer `2/0` from `1/0` into `4/0` and compare with `3/0` (19.2 µm²). Layer operations use direct, nonrepeated polygons and preserve both inputs. For a two-shape Boolean, select the rectangles in `examples/booleans/inputs.oas` with Shift-click.

**Python features on the same branch.** Build from the checkout with `python -m pip install ".[mcp]"` in a fresh environment with Rust 1.95+ and Python 3.11+. Use `photonics.audit_connections()` to compare placed ports with the intended pairs and `handoff.verify_delivery()` to check the actual report files against the receiver’s requirements. These additions are outside the 0.6.0 release.

## Get layouttk

| Use | Install or download |
| --- | --- |
| [Python library](https://pypi.org/project/layouttk/) | `python -m pip install layouttk` for CPython 3.11+. Core geometry and file I/O have no third-party Python dependencies. |
| [Standalone CLI](https://layouttk.readthedocs.io/en/latest/command-line.html) | [macOS arm64](https://github.com/nanoOPC/layouttk/releases/download/v0.6.0/layouttk-0.6.0-aarch64-apple-darwin.tar.gz) · [Windows x64](https://github.com/nanoOPC/layouttk/releases/download/v0.6.0/layouttk-0.6.0-x86_64-pc-windows-msvc.zip) · [Linux x86_64](https://github.com/nanoOPC/layouttk/releases/download/v0.6.0/layouttk-0.6.0-x86_64-unknown-linux-musl.tar.gz) |
| [Desktop viewer](https://layouttk.readthedocs.io/en/latest/desktop.html) · read-only preview | [macOS 15+ arm64](https://github.com/nanoOPC/layouttk/releases/download/v0.6.0/layouttk-desktop-macos-arm64.zip) · [Windows x64](https://github.com/nanoOPC/layouttk/releases/download/v0.6.0/layouttk-desktop-windows-x64.zip) · [Linux x86_64](https://github.com/nanoOPC/layouttk/releases/download/v0.6.0/layouttk-desktop-linux-x86_64.tar.gz) |
| [Rust crate](https://crates.io/crates/layouttk) | `cargo add layouttk` for the library or `cargo install layouttk --locked` for the CLI. Requires Rust 1.95+. |
| [MCP server](https://layouttk.readthedocs.io/en/latest/command-line.html#preflight-and-compare-over-mcp) | `python -m pip install "layouttk[mcp]"` |

The CLI and desktop viewer are separate downloads. Extract the full viewer directory and keep the bundled engine alongside the app. Linux desktops require GTK 4.10+, PyGObject and Cairo. For a first look, open the included SiEPIC interferometer, isolate layer `1/0` and select a waveguide to trace its placement.

<details>
<summary>Python extras, Homebrew, offline installs and source builds</summary>

- Install `layouttk[numpy]` for arrays, `layouttk[torch]` for tensors or `layouttk[image]` for NumPy and Pillow. For example, run `python -m pip install "layouttk[image]"`.
- For Homebrew on Apple Silicon or Linux x86_64, run `brew tap nanoopc/layouttk https://github.com/nanoOPC/layouttk` followed by `brew install nanoopc/layouttk/layouttk`.
- Download a [wheel](https://pypi.org/project/layouttk/0.6.0/#files) for macOS arm64, Windows x64 or Linux x86_64 (glibc 2.28+). Install offline with `python -m pip install --no-index --no-deps PATH_TO_WHEEL.whl`.
- The static Linux x86_64 CLI targets Linux 3.2+ without AVX or AVX2. CLI archives include both language guides, a command schema and the Agent Skill.
- From the repository root, build the CLI with `cargo install --locked --path .` and the Python library with `python -m pip install .`.

</details>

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

[Getting started](https://docs.rs/layouttk/0.6.0/layouttk/guides/getting_started/) · [CLI guide](https://docs.rs/layouttk/0.6.0/layouttk/guides/command_line/) · [Migration from gdspy, gdstk and KLayout](https://docs.rs/layouttk/0.6.0/layouttk/guides/interoperability/)

## Photonics and test patterns

Use the [ring sweep](https://github.com/nanoOPC/layouttk/blob/v0.6.0/examples/photonics/ring_sweep.py) and [line-space matrix](https://github.com/nanoOPC/layouttk/blob/v0.6.0/examples/test_patterns/line_space.py) from the repository root with the Python library and CLI installed. Choose new output directories.

```sh
python examples/photonics/ring_sweep.py work/rings
layouttk verify work/rings/ring-sweep.gds work/rings/ring-sweep.oas
python examples/test_patterns/line_space.py work/lines --variants
```

- **[Silicon photonics](https://layouttk.readthedocs.io/en/latest/photonics-design.html)** · In `RING_SWEEP`, the three waveguide-to-ring gaps measure 150, 200 and 250 nm from bottom to top. The [KLayout regression](https://github.com/nanoOPC/layouttk/blob/v0.6.0/tests/test_photonics.py) measures the exported geometry. The [SiEPIC check](https://github.com/nanoOPC/layouttk/blob/v0.6.0/examples/photonics/verify_siepic.py) compares all 36 placed ports against `pins.json`. Replace the example layers and cross-sections with those from your PDK.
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

For large files, `inventory` scans records without materializing shapes. `clip` uses two passes and skips array blocks outside the window. See the [layer filtering measurements](https://docs.rs/layouttk/0.6.0/layouttk/guides/benchmarks/) and [100 million placement viewport test](https://github.com/nanoOPC/layouttk/blob/v0.6.0/desktop/benchmark.md).

| SiEPIC openEBL MZI rendered directly to PNG | NumPy image array converted to OASIS (viewed in KLayout) |
| :---: | :---: |
| <img src="https://raw.githubusercontent.com/nanoOPC/layouttk/main/docs/images/openebl-mzi-1-0.png" width="400" alt="Layer 1/0 rendered by layouttk from the SiEPIC openEBL MZI OASIS layout"> | <img src="https://raw.githubusercontent.com/nanoOPC/layouttk/main/.agents/skills/layouttk/assets/mona-lisa/mona-lisa-klayout.png" width="320" alt="KLayout with mona-lisa.oas open, displaying layer 67/20 in cell TOP"> |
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

[Python workflows](https://docs.rs/layouttk/0.6.0/layouttk/guides/python_workflows/) · [Polygon drafting and rounding](https://docs.rs/layouttk/0.6.0/layouttk/guides/polygon_drafts/)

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

[Python API and memory sharing](https://docs.rs/layouttk/0.6.0/layouttk/guides/python_api/)

</details>

<details>
<summary>Convert a binary image to OASIS</summary>

Install `layouttk[image]` and download [mona-lisa.jpg](https://raw.githubusercontent.com/nanoOPC/layouttk/main/.agents/skills/layouttk/assets/mona-lisa/mona-lisa.jpg). This example chooses its own threshold. Each nonzero pixel fills a 10 nm square, with row zero at the top of the image.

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

[Round-trip script and OASIS output](https://github.com/nanoOPC/layouttk/tree/main/.agents/skills/layouttk/assets/mona-lisa) · [Raster guide](https://docs.rs/layouttk/0.6.0/layouttk/guides/raster_images/) · [Public domain C2RMF scan](https://commons.wikimedia.org/wiki/File:Mona_Lisa,_by_Leonardo_da_Vinci,_from_C2RMF_retouched.jpg)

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

Use `layouttk::file_workflows::{inventory, verify, clip_file}` for file scanning, verification and two-pass clipping. [Rust API](https://docs.rs/layouttk/0.6.0/layouttk/)

</details>

## Automation

Pass `--format json` to read a structured CLI result or use `layouttk batch job.jsonl` for ordered jobs. Explore commands offline with `layouttk describe --json query bounds` and `layouttk guide --lang en`.

Register `layouttk-mcp --root /path/to/layouts` as a local stdio server. Its read-only tools `layout_metadata`, `layout_check` and `layout_verify` inspect files under that directory. Check `report.can_write` after preflight, and `geometry_equal` and `stored_equal` after comparison. In 0.6.0 use the CLI or Python for writes. A source build also offers `layout_convert`, `layout_extract`, `layout_clip` and `layout_line_space` when started with `--output-dir out`. Create `out` under the root first. Each output needs a new filename. The default limit is 512 MiB per file.

[Agent Skill](https://github.com/nanoOPC/layouttk/blob/main/.agents/skills/layouttk/SKILL.md) · [ASAP7 and SiEPIC examples](https://layouttk.readthedocs.io/en/latest/public-layouts.html) · [Offline exercises](https://github.com/nanoOPC/layouttk/blob/main/.agents/skills/layouttk/references/workflows.en.md) · [Example bundle](https://raw.githubusercontent.com/nanoOPC/layouttk/main/docs/downloads/layouttk-agent-examples.zip) · [llms.txt](https://layouttk.readthedocs.io/en/latest/llms.txt) · [Full index](https://layouttk.readthedocs.io/en/latest/llms-full.txt)

## Format limits and migration

When porting a gdspy or gdstk script, check units, angle conventions and rounding rules. Use KLayout to read the exported file independently. Compare labels, properties and instance placement as well as filled geometry.

[Tool comparison](https://layouttk.readthedocs.io/en/latest/alternatives.html) · [gdspy coverage](https://docs.rs/layouttk/0.6.0/layouttk/guides/gdspy_coverage/) · [Silicon photonics interchange](https://docs.rs/layouttk/0.6.0/layouttk/guides/silicon_photonics/) · [CI checks](https://docs.rs/layouttk/0.6.0/layouttk/guides/ci/) · [Release process](https://docs.rs/layouttk/0.6.0/layouttk/guides/releasing/)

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

layouttk is released under the [MIT License](https://github.com/nanoOPC/layouttk/blob/main/LICENSE). Its design draws on **Lucas H. Gabrielli’s [gdspy](https://github.com/heitzmann/gdspy) and [gdstk](https://github.com/heitzmann/gdstk)** (the ASCII polygon font derives from `gdspy.Text` and the Hobby spline adapts `gdspy`’s equations) and on **Matthias Köfferlein and the [KLayout](https://www.klayout.de/doc/programming/database_api.html) community** (layer identifiers, hierarchical queries, region operators, and independent file verification).

[Attribution](https://github.com/nanoOPC/layouttk/blob/main/NOTICE) · [Third-party licenses](https://docs.rs/crate/layouttk/0.6.0/source/THIRD-PARTY-LICENSES.txt) · [Rust stdlib notices](https://docs.rs/crate/layouttk/0.6.0/source/licenses/RUST-STDLIB-1.100.1.html)
