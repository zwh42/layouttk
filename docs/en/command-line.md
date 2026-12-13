# GDSII and OASIS command-line tools

Use `layouttk` to inspect GDSII files (`.gds`, `.gdsii`) and OASIS files (`.oas`, `.oasis`), extract layer pairs, convert formats, or clip a layout window. Run `inventory` first to find the top cell, layers, and physical grid spacing.

Install the CLI using Cargo or the Homebrew instructions below. On an internal network, you can use an archive your team has already imported. The examples use layouttk 0.6.0. [GitHub Releases](https://github.com/nanoOPC/layouttk/releases)

## Extract one layer from an existing layout

1. If your team has already installed `layouttk`, open a terminal in the folder containing your layout and use the commands below as written. If you unpacked the archive yourself, copy your layout file into the unpacked folder and open a terminal there. Start each command with `./layouttk` on Linux or macOS, or `.\layouttk.exe` in Windows PowerShell.
2. Run `layouttk --version` to check that it starts. Then run `layouttk inventory chip.oas`, replacing `chip.oas` with your filename. Put filenames that contain spaces in double quotes. In the results, `top_cells` lists top cells and `shape_layers` lists layers containing shapes. Each layer has a `number` and a `datatype`.
3. Run the command below. Replace `TOP` and `7/0` with the top cell and layer pair you want. `metal.gds` is the output file. Choose a filename that is free to use.

   ```sh
   layouttk extract chip.oas metal.gds --top TOP --layer 7/0
   ```

4. Look for `metal.gds` in the same folder. Run `layouttk inventory metal.gds` to check its layer, or open it in KLayout to check the shapes. If you cannot find the output, check the filename, top cell and layer against the inventory.

Run `layouttk --help` for other commands or `layouttk extract --help` for options for this command.

## Practice with a sample layout

Try three complete tasks with the standalone CLI. Extract a layer for delivery, clip a photonics window, or locate a difference between two candidate deliveries. Unpack the examples and open `layouttk/references/workflows.en.md`. Each exercise includes a sample request for a coding agent, commands to copy, and the results to check. [Download the offline examples](https://raw.githubusercontent.com/nanoOPC/layouttk/main/docs/downloads/layouttk-agent-examples.zip)

## Other ways to install

With Rust installed, you can run `cargo install layouttk --locked`.

On Apple Silicon macOS or Linux x86_64, the project Homebrew tap installs the prebuilt CLI and checks its SHA-256 digest.

```sh
brew tap nanoopc/layouttk https://github.com/nanoOPC/layouttk
brew install nanoopc/layouttk/layouttk
```

## Linux x86_64 baseline

Choose the `x86_64-unknown-linux-musl.tar.gz` archive for older x86_64 Linux systems. It is a statically linked executable with the original x86-64 instruction baseline, including SSE2. It requires neither AVX/AVX2 nor a system glibc or musl installation. Unpack the archive and run its `layouttk` executable directly.

The Linux CLI release check boots Debian Wheezy's Linux 3.2.0-4-amd64 kernel in QEMU with the newer instruction features disabled. It verifies GDSII creation, OASIS layer extraction, comparison, window clipping, and inventory. The CPython wheel has its own platform requirements. [QEMU CPU models](https://www.qemu.org/docs/master/system/qemu-cpu-models.html)

## Create a hierarchical layout

Save the following as `mask.json`. The parent places `PAD` on a one-nanometre grid. Coordinates are integer DBU and layers are `[layer, datatype]`.

```json
{
  "version": 1,
  "name": "MASK",
  "dbu_nm": 1,
  "cells": [
    {"name": "TOP", "elements": [
      {"kind": "reference", "target": "PAD", "origin": [300, -100]}
    ]},
    {"name": "PAD", "elements": [
      {"kind": "rectangle", "layer": [67, 20], "corner1": [0, 0], "corner2": [100, 40]}
    ]}
  ]
}
```

```sh
layouttk create mask.json mask.oas
layouttk create - mask.gds < mask.json
layouttk inspect mask.oas
```

`create` accepts a JSON file or standard input (`-`). The output extension selects GDSII or OASIS. A cell may refer to another definition later in the same request. Omitting the cell's `elements` creates an empty definition. GDSII stores `name` as the library name. OASIS reads back with the name `LIBRARY`.

Provide one positive grid spacing. Use `dbu_nm` for nanometres per DBU. Version-1 input with `dbu_meters` remains accepted.

| `kind` | Required fields | Optional fields |
| --- | --- | --- |
| `rectangle` | `layer`, `corner1`, `corner2` | |
| `polygon` | `layer`, `points` with an implicit closing edge | |
| `path` | `layer`, `points`, nonnegative `width` in DBU | |
| `circle` | `layer`, `center`, `radius` in DBU, for OASIS output | |
| `text` | `layer` with texttype as its second item, `origin`, `text` | |
| `reference` | `target`, `origin` | `angle_deg` (default `0`), `reflect_x` (default `false`), `magnification` (default `1`), `array` |

An `array` contains `columns`, `rows`, `column_step`, and `row_step`. Steps are vectors in the containing cell's coordinates. A path in this short format has flush ends. Use `model export` to see the full stored record structure, including end styles, label styles, typed properties, and other repetitions.

## Inspect, extract, and convert

```sh
layouttk inspect mask.oas
layouttk extract mask.oas metal.gds --top TOP --layer 67/20
layouttk check metal.gds --to oas --json
layouttk convert metal.gds metal.oas
```

- `inspect` prints JSON with `dbu_meters`, `top_cells`, `layers`, and stored counts. A compact array counts as one stored record.
- `extract` applies layer selection while decoding, then keeps the selected root and its dependencies. Repeat `--layer` to retain several layer/type pairs.
- `check --json` reports `can_write` and field-level diagnostics. A failed check exits nonzero. Parse JSON from stdout and read stderr for the process error.
- `create`, `extract`, and `convert` use the target encoder before replacing the destination. To encode a flush path with an odd total width in OASIS, use `--regrid-factor 2` to keep the physical size while doubling integer coordinates.

Use `--oas-budget-bytes` to set the OASIS retained-data budget for input. See the [KLayout read-back example](https://docs.rs/layouttk/0.6.0/layouttk/guides/interoperability/) for an independent geometry check. Query windows, compare geometry by XOR, and make pixel masks with the [Python workflows](https://docs.rs/layouttk/0.6.0/layouttk/guides/python_workflows/) and [binary image tutorial](https://docs.rs/layouttk/0.6.0/layouttk/guides/raster_images/).

### Convert OASIS to GDSII

Try this with `mask.oas` from the [quick start](https://docs.rs/layouttk/0.6.0/layouttk/guides/getting_started/) or substitute your OASIS file. The preflight uses the GDSII encoder. Proceed when `can_write` is true.

```sh
layouttk check mask.oas --to gds --json
layouttk convert mask.oas converted.gds
layouttk verify mask.oas converted.gds
```

For the quick-start layout, expect `geometry_equal` and `stored_equal` to be true. For your own file, inspect the diagnostics if the target format cannot represent a field. A verification difference in stored records can coexist with matching placed material. For GDSII-to-OASIS conversion, use `--to oas` for the preflight and an `.oas` output path.

## Inventory and verify a handoff

```sh
layouttk inventory mask.oas --summary --format json
```

Read `report.dbu_nm` for nanometres per DBU and `report.top_cells` for all root cell names. Each row in `report.layers` gives one observed `number` and `datatype` pair, sorted by those fields. For text, `datatype` holds the texttype. A pair used by geometry and text can produce the following row.

```json
{"number":67,"datatype":20,"has_shapes":true,"has_text":true,"shape_names":["WG"],"text_names":["PORT"]}
```

Name arrays contain the matching embedded OASIS names in sorted order, with duplicates removed. GDSII and unnamed pairs have empty name arrays. The scan reads names from the layout file itself. The file-wide `report.layer_names` table includes unused and ranged declarations. Its `layers` and `datatypes` ranges are inclusive `[low, high]` pairs with `null` for an unbounded end. `text` identifies text-name declarations.

```sh
layouttk inventory mask.oas --top TOP --layer 67/20
layouttk verify mask.gds mask.oas --left-top TOP --right-top TOP --layer 67/20
```

`inventory` retains the reference graph and counts shapes and text while decoding. `--top` scopes the observed layers to a cell and its dependencies, and `--layer` selects pairs. `top_cells` and `layer_names` cover the entire file. The full report also includes cell definitions in the selected scope, unresolved references, and per-cell occurrence counts for local repetitions.

`verify` compares the selected dependency trees on compatible physical grids. It compares stored records by cell name and category in their stored order, and separately reports placed mask XOR by layer. Different cell names or record representations can yield different stored results with equal placed material. Grid incompatibility requires explicit resampling before verification. Paths and circles are outlined at `--tolerance-dbu`, and `--limit` bounds each expansion when the placed geometry must be evaluated.

Both commands report `schema_version`, `status`, and `report` in JSON. Verification exits successfully on `equal` and exits nonzero on `different` or an operational `error`. Argument validation errors are reported by the CLI parser.

### Read the same metadata over MCP

Install the optional extra with `python -m pip install "layouttk[mcp]"` or run `python -m pip install ".[mcp]"` from a source checkout. Register the local stdio server with your MCP client. For Codex, use the following command.

```sh
codex mcp add layouttk -- /path/to/venv/bin/layouttk-mcp --root /path/to/layouts
```

Call `layout_metadata` with `{"path":"mask.oas"}`. Its `structuredContent` has the same fields as `inventory --summary --format json`.

### Preflight and compare over MCP

The 0.6.0 server offers three read-only tools. Check the server's tool list before use. All three tools accept relative paths under `--root` or absolute paths inside it. Each input must resolve to a regular file within that directory, including after symlink resolution.

| Tool | Example arguments | Read from `structuredContent` |
| --- | --- | --- |
| `layout_check` | `{"path":"mask.gds","to":"oas","regrid_factor":2}` | `report.can_write` and field-level `report.diagnostics`. A target constraint gives `status: "error"` and `can_write: false`. The server creates no file. |
| `layout_verify` | `{"left":"mask.gds","right":"mask.oas","left_top":"TOP","right_top":"TOP","layers":[[67,20]]}` | `status` is `equal` or `different`. Check `report.geometry_equal`, `report.stored_equal`, `report.cell_differences` and `report.layer_differences` separately. |

`to` accepts `gds` or `oas`. The default `regrid_factor` is 1. Verification requires compatible grids. Omit the top name for any file with a single root. Omit `layers` to compare all layers. The default `tolerance_dbu` of 0.25 controls path and circle sampling.

The server applies `--max-file-bytes` and `--oas-budget-bytes` per input, each defaulting to 512 MiB. Verification can retain both layouts. The OASIS budget covers decoded data retained by the reader. The default `--placement-limit` is 1,000,000 per input when verification must expand placements and shapes. Before expanding geometry, MCP also checks a fixed budget of 1,000,000 estimated outline vertices per input. Shared cells use their largest placement scale for this estimate. A rejected path, invalid request, read failure, incompatible grid or exceeded budget sets MCP's `isError` flag with a reason in `content`. A completed preflight or comparison returns a structured report even when it finds an incompatibility or difference.

### Write new files over MCP (development source only)

The `codex/desktop-editing` branch keeps MCP read-only by default. To enable four output tools, install from that checkout in a fresh Python 3.11+ environment with Rust 1.95 or later available. Create an empty `results` directory under `/path/to/layouts` first. Register the executable from the same environment with your stdio client.

```sh
python -m pip install ".[mcp]"
codex mcp add layouttk-output -- /path/to/venv/bin/layouttk-mcp --root /path/to/layouts --output-dir results
```

`--output-dir` must resolve to an existing directory inside `--root`. Relative directory names are resolved from `--root`. Pass a single unused filename as `output`. The suffix selects GDSII (`.gds`, `.gdsii`, `.gds2`) or OASIS (`.oas`, `.oasis`). The server rejects paths with subdirectories, names starting with a dot, Windows device names and overwrites. `--max-output-bytes` defaults to 512 MiB per output file. Input limits still apply when reading the result.

Call these tools in order, checking each response before continuing. A subsequent input `path` is relative to `--root`, so it includes `results/`.

| Tool | Arguments |
| --- | --- |
| `layout_line_space` | `{"output":"lines.oas","widths":[100],"gaps":[150]}` |
| `layout_convert` | `{"path":"results/lines.oas","output":"lines.gds"}` |
| `layout_extract` | `{"path":"results/lines.oas","output":"group.oas","top":"W100_S150","layers":[[1,0]]}` |
| `layout_clip` | `{"path":"results/lines.oas","output":"roi.oas","top":"TOP","window":[[0,0],[100,10000]],"layers":[[1,0]]}` |

- `layout_line_space` creates one group per width and gap combination. Each axis takes 1 to 32 distinct positive integer DBU values. Defaults are `count=10` lines per group (minimum 2), `length=10000` DBU and `dbu_nm=1.0`. The total line count cannot exceed the smaller of 100,000 and `--placement-limit`.
- `layout_convert` converts the entire file. `layout_extract` requires `top`, a nonempty list of `layers` or both. Both tools accept `regrid_factor` (default 1) to refine the grid exactly while preserving physical dimensions.
- `layout_clip` requires `top` and one `window` in that cell's integer DBU, written as `[[xmin,ymin],[xmax,ymax]]`. Omit `layers` to include all layers. The result uses `WIN_1` in the original coordinates. The defaults are `tolerance_dbu=0.25` and `keep_hierarchy=false`. Set `keep_hierarchy` to `true` to retain eligible interior references. Clipping omits labels and source properties. It respects `--placement-limit` and a maximum of 4,000,000 output vertices.

On success, `structuredContent` has `schema_version: 1`, `status: "ok"` and a `report` with `file` (relative to `--root`), `target_format`, `size_bytes`, `dbu_nm` and `diagnostics`. An encoder preflight refusal returns `status: "error"` with diagnostics and no `report.file`. Other failures set `isError`. Read `content` for the reason.

Read back `report.file` with `layout_metadata`. Compare the conversion with `layout_verify` using `{"left":"results/lines.oas","right":"results/lines.gds"}` and expect both `geometry_equal` and `stored_equal` to be true. An OASIS `library.name` warning is expected when creating `lines.oas` because the format has no library name field. With the standalone CLI, run the following checks from `--root`. Expect `[[0,0],[2350,10000]]` DBU for the ten lines and `[[0,0],[100,10000]]` DBU for the clipped first line.

```sh
layouttk query bounds results/group.oas --cell W100_S150
layouttk query bounds results/roi.oas --cell WIN_1
```

## Clip windows from a large file

```sh
layouttk clip mask.oas clips.oas --top TOP --layer 67/20 \
  --window=300,-100,350,-60 --window=650,0,700,200
layouttk clip mask.oas clips-hier.oas --top TOP --layer 67/20 \
  --window=0,0,1000,1000 --keep-hierarchy
```

Corners are ordered `x0,y0,x1,y1` in root DBU. A seekable source is scanned twice. The first pass retains the reference graph and conservative cell bounds; the second pass skips unrelated cells and clips only shapes that overlap a requested window. Compact regular arrays (both cell references and OASIS shape repetitions) are pruned recursively before expansion, so small windows can be clipped out of very large arrays without hitting `--placement-limit`.

Output is one atomically replaced file with window cells `WIN_1`, `WIN_2`, and so on in original root coordinates. Empty and repeated windows retain their positions in the JSON report. By default, output is flat filled polygons (`output_kind: "flat_polygons"`). Pass `--keep-hierarchy` to preserve subcells and compact regular sub-arrays that lie strictly inside a window (`output_kind: "hierarchical"`), clipping only shapes and subtrees that straddle a window boundary.

Use `--output-vertex-limit` to limit the total stored vertices across output cells. Paths and circles clipped at boundaries are outlined at `--tolerance-dbu`, and labels and source properties are omitted. Use the in-memory `analysis.clip_windows` for already loaded layouts and `extract` when you need full labels and properties.

Try retaining a reference with `mask.oas` from [Getting started](https://docs.rs/layouttk/0.6.0/layouttk/guides/getting_started/). This window strictly contains the placed `PAD` on layer `7/0`.

```sh
layouttk clip mask.oas roi-hier.oas --top TOP --layer 7/0 --window=1900,2900,3100,3600 --keep-hierarchy --format json
layouttk inventory roi-hier.oas --top WIN_1 --format json
```

The clip report should show `output_kind: "hierarchical"` and one reference in `WIN_1`. Read back the file and check that the inventory lists `PAD` in the dependencies of `WIN_1`.

Check the placed bounds with `layouttk query bounds roi-hier.oas --cell WIN_1`. The result is `[[2000,3000],[3000,3500]]` in the original root DBU. Clipping the same window without `--keep-hierarchy` gives the same placed material with flat records. When comparing the two files with `verify`, check `geometry_equal` separately from `stored_equal`.

## Find a command for your task

Run `layouttk --help` for the commands in your installed version. For a particular task, run the command with `--help` to see what to enter, a copyable example, and what the result means. For example, `layouttk geometry offset --help` shows the JSON for growing or shrinking shapes. Use `layouttk create -h` or `layouttk edit -h` for a short reminder.

On an internal network, run `layouttk guide --lang en` for this guide or `layouttk guide --lang zh-CN` for Simplified Chinese. An agent can run `layouttk describe --json` for the command index, or `layouttk describe --json query bounds` for just one command’s options and example.

| What you want to do | Command |
| --- | --- |
| Combine two layers or cut one from another | `boolean` for two layout files. Use `--op union`, `intersection`, `difference`, or `xor`. |
| Draw polygons, generate curves and tracks, or calculate on coordinates | `geometry` with one method and a JSON request. Use `-` as the filename to read from standard input. |
| Find the size, area, layers, references, or labels in a cell | `query bounds`, `area`, `layers`, `dependencies`, `reference-boxes`, or `elements --kind label`. |
| Get whole shapes that overlap a window or exchange packed polygon arrays | `query window` keeps the full outlines. `query polygons` returns `vertices` and `indptr`. Use `clip` to trim shapes at the edge of the window. |
| Rename, import, or flatten cells, map layers, or change properties and repetitions | `edit` takes an ordered list of changes. Run `layouttk edit --help` for all operation names and fields. |
| Save or restore the full set of stored records | `model export` and `model import` exchange versioned JSON, including typed properties and compact repetitions. |
| Change grid spacing | `resample` keeps physical size. `reinterpret-dbu` changes physical size and keeps the coordinate numbers. Both take `--dbu-nm`. |
| Build a layout from a black-and-white mask or view a layout window as pixels | `raster add-mask`, `raster to-mask`, or `raster png`. Row 0 is the top of the image. |
| Share a drawing | `view html` for an interactive offline preview, `view svg` for a static drawing, or `view fragment` for a group to embed in another SVG. |
| Check GDSII units or compare content across timestamp changes | `gds units`, `gds index`, `gds hash`, and `gds timestamp`. Use `gds --help` for binary cell and record operations. |

### Combine two layers and open the result

This subtracts layer `8/0` in `b.oas` from layer `7/0` in `a.oas` and writes one flat `TOP` cell on layer `7/0` in `result.gds`. Set the top cell and layer pair separately for each input. The two files must use the same grid. The output contains filled polygons.

```sh
layouttk boolean a.oas b.oas result.gds --op difference --left-top TOP --right-top TOP --left-layer 7/0 --right-layer 8/0 --output-layer 7/0
layouttk inventory result.gds
layouttk view html result.gds result.html --cell TOP
```

Open `result.gds` in KLayout or `result.html` in a browser. If the subtraction leaves no material, `TOP` still exists and the result has zero polygons.

### Share an offline preview of one cell

```sh
layouttk view html chip.oas chip.html --cell TOP --layer 7/0 --layer 8/0
```

Send just `chip.html`. It contains the placed outlines and labels of `TOP` on the two selected layers, including shapes from child cells. Omit `--layer` to include every layer. The sidebar toggles visibility within the exported drawing. To switch between cell definitions or change hierarchy depth in the browser, export with Python's `write_viewer`.

Open the file locally with JavaScript enabled. In the source build, choose **System**, **Light** or **Dark**. Drag to pan, scroll to zoom and press **F** to fit the cell. Toggle the grid with **G** and text labels with **L**. Press **M** and click two points to estimate their physical separation. The cursor shows coordinates in DBU. Press **P** to resume panning.

All three `view` commands require `--cell`. The default `--limit 1000000` caps expanded placements and records. A request over the limit fails. Use `clip` first for a small area of a large design. The default curve outline tolerance is `--tolerance-dbu 0.25`. Check critical dimensions against the original layout.

### Automation reference

Use `--format json` before or after a subcommand to get one JSON document on stdout. For example, `layouttk --format json extract chip.oas metal.gds --top TOP --layer 7/0` reports the written path in `report.file`. Successful reads put their data in `report`. For `check`, the same field holds `can_write` and `diagnostics`. For `model export` without `--output`, it holds the model document. Diagnostics also go to stderr.

| `status` | Exit code | Meaning |
| --- | --- | --- |
| `ok` | 0 | The command completed. |
| `equal` | 0 | Both stored records and placed geometry matched in `verify`. |
| `different` | 1 | `verify` completed and found a difference. |
| `error` | 1 or 2 | Processing failed (1) or the command arguments were invalid (2). Read `report.code` and `report.message`. |

The envelope uses `schema_version: 1`. Direct `--help` and `--version` still print text. Omitting `--format json` uses each command’s existing output. For example, `check --json` returns the preflight object directly, plain `model export` returns a document that can be piped into `model import -`, and `extract` is quiet on success. The command index reports the applicable conventions in `report.cli.stdin` and `report.cli.stdout`.

Most point lists are `[x,y]` pairs. `model` and `query elements` use the structured record representation, with coordinates as objects and explicit property value types. `query polygons --placed` packs unioned material as independent filled polygons. `edit` can insert the packed result using `add_packed_polygons`; each ring starts at an entry in `indptr`, the first entry is zero and the last is the vertex count. Model JSON and polygon arrays are file exchange formats. NumPy, PyTorch, DLPack object sharing, and user-supplied function callbacks are in-process Python or Rust APIs. Sampled coordinates and profiles can be passed to CLI geometry methods.

The raster commands sample pixel centers in the chosen cell coordinates and require the window dimensions to be multiples of `--pixel-size`. Large requests are subject to expansion and image budgets. Use `clip` to extract an area first if you only need a small part of a large file.

### Run a sequence of commands

Save these three JSON lines as `job.jsonl`. Each `args` array starts with the subcommand. Pass filenames with spaces as a single string and omit the executable name.

```json
{"id":"create","args":["create","-","chip.oas"],"input":{"version":1,"name":"MASK","dbu_nm":1,"cells":[{"name":"TOP","elements":[{"kind":"rectangle","layer":[7,0],"corner1":[0,0],"corner2":[100,40]}]}]}}
{"id":"extract","args":["extract","chip.oas","metal.gds","--top","TOP","--layer","7/0"]}
{"id":"verify","args":["verify","chip.oas","metal.gds"]}
```

```sh
layouttk batch job.jsonl > results.jsonl
```

Read `results.jsonl` one record at a time. In this example the statuses are `ok`, `ok`, and `equal`. Each result carries its one-based source `line` and optional request `id`. A command gets its own optional JSON `input` as stdin when its input argument is `-`. Omit the batch filename or use `batch -` to receive requests from stdin. Paths are relative to the current working directory. The batch’s `--oas-budget-bytes` is inherited unless a request supplies its own.

The process exits 1 if any request fails or reports `different`. By default it stops on the first such result. With `--keep-going` it continues, and earlier successful writes remain available in either case. Blank lines are skipped. Each line is limited to 1 MiB, including its newline. Pass a file path for larger inputs. Nested batches are invalid. If the request stream itself cannot be opened or read, the diagnostic goes to stderr and the batch exits 1.
