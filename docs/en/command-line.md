# GDSII and OASIS command-line tools

Use `layouttk` to inspect GDSII files (`.gds`, `.gdsii`) and OASIS files (`.oas`, `.oasis`), extract layer pairs, convert formats, or clip a layout window. Run `inventory` first to find the top cell, layers, and physical grid spacing.

Download the standalone CLI or use the Homebrew instructions below. On an internal network, you can use an archive your team has already imported. Examples use layouttk 0.13.0. [GitHub Releases](https://github.com/zwh42/layouttk/releases)

The standalone CLI and the Rust desktop engine use static musl on Linux, a statically linked C runtime on Windows, and only system libraries on macOS. Text and image generation in the CLI works offline without Python, Node.js, KLayout or external image codecs. The graphical applications have their own platform requirements.

## Open a local 3D viewer

Run `layouttk view 3d chip.oas stack.html --cell TOP --format json`. Open the new file locally and press **X** to inspect a section. Check `report.view3d` for the window, pairs and mesh counts. Omit `--cell` for a unique top. Restrict sharing with `--window=0,0,2000,1500` and repeated `--layer 7/0`. Add `--read-layers` to filter while decoding or `--lyp colors.lyp` to load names, colors and visibility.

Heights are illustrative unless a `--stack stack.json` file covers every rendered pair. See [3D viewer](https://layouttk.readthedocs.io/en/latest/viewer-3d.html) for the JSON format, input limits and the single `view3d` operation in `layouttk-flow`. The existing `view html` command opens the 2D review workflow.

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

Use the standalone CLI for seven exercises including SVG export, marker navigation, polygon editing, selected-layer reads and a 3D cross section. Extract a layer for delivery, clip a photonics window, or locate a difference between two candidate deliveries. Unpack the examples and open `layouttk/references/workflows.en.md`. Each exercise includes a sample request for a coding agent, commands to copy, and the results to check. [Download the offline examples](https://raw.githubusercontent.com/zwh42/layouttk/main/docs/downloads/layouttk-agent-examples.zip)

## Scan and open only the needed layers

For the photonics example in the desktop download, run these commands in the folder with `openebl-mzi.oas`. The first command counts stored geometry and labels. The second keeps selected layers during decoding. Repeated records count once. The SVG comes from the placed geometry in the DBU window.

```sh
layouttk view scan openebl-mzi.oas --format json
layouttk view svg openebl-mzi.oas selected.svg --cell EBeam_LukasChrostowski_MZI --window=53000,121000,108000,151000 --layer 1/0 --layer 1/10 --layer 1/99 --read-layers --format json
```

Supply numeric `--layer` pairs with `--read-layers` and a window. Filtering during read is opt-in. `--oas-budget-bytes` controls the retained-data budget for either format in this mode (default 512 MiB). The table, parser buffers and indexes cost additional memory. Reopen the complete file for edits.

With `layouttk-flow` use a single `scan` operation without a cell or output. For an SVG set `read_layers` on `svg` with explicit pairs. Both accept `budget_bytes`. Run `layouttk-flow plan job.json` to preview. A write needs a separate output path. For `layout_scan` and `layout_svg` see [Agent setup](https://layouttk.readthedocs.io/en/latest/agents.html).

```json
{"version":1,"input":"openebl-mzi.oas","operations":[{"op":"scan"}]}
```

```json
{"version":1,"input":"openebl-mzi.oas","cell":"EBeam_LukasChrostowski_MZI","operations":[{"op":"svg","layers":[[1,0],[1,10],[1,99]],"read_layers":true,"window":[[53000,121000],[108000,151000]]}]}
```

## Draw visible layers, navigate a marker and edit one point

Check that `layouttk describe --json view svg` lists `window`.

Prepare `chip.oas` from the preceding example. Copy `edge.lyrdb` and `vertex.json` from the Skill assets into the same directory.

```sh
layouttk view layers chip.oas ports.lyp --layer 67/20 --layer 67/21 --format json
layouttk view svg chip.oas port.svg --cell TOP --window=190,90,350,150 --lyp ports.lyp --format json
layouttk query markers chip.oas --lyrdb edge.lyrdb
layouttk query polygon chip.oas --cell WG --element 0
layouttk edit chip.oas vertex.json changed.oas
layouttk query polygon changed.oas --cell WG --element 0
```

A window is `x0,y0,x1,y1` in integer DBU of the selected cell. Use the equals sign for negative numbers. The window creates a new layered SVG. Without the window the old drawing fits the contents. Repeat `--layer number/datatype` for multiple layers or load numeric KLayout colors and visibility with `--lyp`. Explicit layers override visibility. Add `--transparent` for slides and `--no-labels` to omit strings. Check `report.svg` for the window, both layer pairs, one path and one label. SVG is a review drawing. For design data use `clip`.

`query markers` accepts `--offset 0 --limit 128`. Use each location's own cell and padded window. The example marker belongs to WG. Check unlocated items and follow `next_offset`. `query polygon` reads a zero-based stored element. The edit changes point 3 from (200, 40) to (210, 40) in local DBU on 67/20. All placements of WG change. `layouttk edit --help` lists the add, replace and delete payloads, and `replace_label` for guarded text changes. Always carry over the current layer and ordered point list as `expected` on replace and delete.

To edit just one occurrence, use `layouttk query select` or `layout_query` at the top cell and inspect the matching record’s `path`. With `layouttk edit` choose `op="edit_polygon_at"` and supply `change` plus `occurrence`. In Flow `convert` and MCP `layout_check` and `layout_export`, supply `polygon_edit` and the same `occurrence`. Omit `confirm_shared=true` for this scope. Check the new cells and split groups under `instance`. Query again before another edit.

### Prepare a copy for another system

The file reader accepts outer gzip by content. A `.gds.gz` or `.oas.gz` suffix selects gzip output. Decoded input is limited to 512 MiB. Raw byte-offset tools require uncompressed GDSII. Start with `layouttk check INPUT --to gds --format json` or `--to oas`. Read the encoder diagnostics.

- For GDSII, repeat `--expand-repetitions N` on check and convert only if the recipient accepts explicit records. The budget counts **replacement records**, including text and references. Compatible compact arrays remain.
- For OASIS, repeat `--oas-text-anchors` on check and convert only if local text appearance may be lost. Inspect `text_changes` before writing a new file. Preserve anchors, strings and ancestor transforms. Both conversion options are off by default.
- [Three reproducible examples](https://github.com/zwh42/layouttk/blob/main/docs/en/layout-exchange.md) show the 88-record MZI budget, SKY130 text changes, independent KLayout checks and matching Python, Flow and MCP calls.

### Run through Flow or MCP

Install `python -m pip install "layouttk[mcp]==0.13.0"`. Use `layouttk-flow describe` for `scan`, `svg`, `layers`, `markers`, `polygon` and `convert`. Plan first, pin `sha256`, require `passes` and verify the output. For a profile also pin `lyp_sha256`. Flow uses `window` as two DBU corners. MCP uses `svg_window` for a picture and `windows` for layout clips.

Call `layout_layers`, `layout_markers`, `layout_svg`, `layout_polygon` or `layout_check` for previews under the server input root. A separate `--output-root` enables `layout_export` to new filenames only. Resend the preview options and `input_sha256`. Supply `lyp_sha256` with any profile. For shared polygons explicitly review every placement before setting `confirm_shared=true`. Pin `lyrdb_sha256` while paging through reports.

## Other ways to install

With Node.js 18+, download the [npm CLI](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0.tgz) and run `npm install -g ./layouttk-0.13.0.tgz`. Its five binaries need no post-install download.

With Rust installed, you can run `cargo install layouttk --version 0.13.0 --locked`.

On macOS and Linux (ARM64 and x86_64), the project Homebrew tap installs the prebuilt CLI and checks its SHA-256 digest.

```sh
brew tap zwh42/layouttk https://github.com/zwh42/layouttk
brew install zwh42/layouttk/layouttk
```

## Linux x86_64 baseline

Choose the `x86_64-unknown-linux-musl.tar.gz` archive for older x86_64 Linux systems. It is a statically linked executable with the original x86-64 instruction baseline, including SSE2. It requires neither AVX/AVX2 nor a system glibc or musl installation. Unpack the archive and run its `layouttk` executable directly.

The Linux CLI release check boots Debian Wheezy's Linux 3.2.0-4-amd64 kernel in QEMU with the newer instruction features disabled. It verifies GDSII creation, OASIS layer extraction, comparison, window clipping, and inventory. The CPython wheel has its own platform requirements. [QEMU CPU models](https://www.qemu.org/docs/master/system/qemu-cpu-models.html)

## Generate a new OASIS design from a prompt or a specification

Use the standalone 0.13.0 CLI. Check support and read `report.cli.limits` with `layouttk describe --json generate`.

```sh
layouttk generate --prompt '3x2 rectangles on layer 7/0, size 80x40 nm, pitch 200x120 nm, origin (-20,10) nm'
layouttk generate --prompt '4x3 circles on layer 12/3, diameter 7 nm, pitch 0.01 um, grid 0.5 nm' -o dots.oas
layouttk generate --image logo.png --prompt 'image on layer 67/20, pixel 10 nm, luma threshold 128, dark' -o logo.oas
```

Use a fresh output name and supply your own PNG. Omit `-o` / `--output` to encode, reopen and check the local records in memory. The versioned JSON report contains `audit`, placed material `bounds` in root DBU, `size_bytes`, output `sha256` and `input_sha256` covering the normalized design and optional image bytes. Short prompts also return a replayable `resolved_spec`. The first example has bounds `[[-20,10],[460,170]]`. After review, repeat with `--input-sha256 DIGEST -o pads.oas` using the returned input digest. Existing files and other extensions fail. Errors return a nonzero status.

The offline shorthand accepts a rectangle (size or width and height), square (side), circle (radius or diameter) or image. Supply a layer/datatype pair, dimensions in nm or um, optionally a grid (default 1 nm) and origin (default zero). The origin is the first lower-left corner or the first circle center. Counts are columns by rows along positive X and Y. `pitch` is the step between origins. `gap` is the clear edge distance. Image arrays require pitch. A single pitch applies to both axes. For different steps write `x pitch 200 nm, y pitch 120 nm` or `pitch 200x120 nm`. An edge gap of zero gives touching motifs. Lengths must be exact multiples of the selected grid with whole-picometre precision. Ambiguous, conflicting or unrecognized fields fail.

For custom cells use `layouttk generate design.json` or `layouttk generate - -o contacts.oas < design.json`. Start with the version 1 format below or [a two-layer motif](https://github.com/zwh42/layouttk/blob/main/.agents/skills/layouttk/assets/pattern-array.json). Store the motif once, reference it with parent-space step vectors, and omit `array` for a single occurrence. With `--image`, include exactly one element such as the following. Repeat its cell for an array.

```json
{"kind":"image","layer":[67,20],"origin":[0,0],"pixel_size":10,"channel":"luma","threshold":128,"foreground":"dark"}
```

Input limits are 4,096 UTF-8 bytes of text or 1 MiB of JSON. Use one top cell, at most 256 cells and 256 layer pairs, unit scale and quarter turns. `--limit` defaults to 1,000,000 each for non-root placements and placed shapes plus texts. `--oas-budget-bytes` controls readback (default 512 MiB). Image limits are 32 MiB of PNG/JPEG, 65,536 pixels per side, 16,777,216 pixels overall and 262,144 merged rectangles. See [image selection and orientation](https://layouttk.readthedocs.io/en/latest/raster-images.html). Use `create` below for other transforms, roots or output formats.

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

Use `--oas-budget-bytes` to set the OASIS retained-data budget for input. See the [KLayout read-back example](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/interoperability.md) for an independent geometry check. Query windows, compare geometry by XOR, and make pixel masks with the [Python workflows](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/python-workflows.md) and [binary image tutorial](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/raster-images.md).

### Convert OASIS to GDSII

Try this with `mask.oas` from the [quick start](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/getting-started.md) or substitute your OASIS file. The preflight uses the GDSII encoder. Proceed when `can_write` is true.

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

Install the optional extra with `python -m pip install "layouttk[mcp]==0.13.0"` or run `python -m pip install ".[mcp]"` from a source checkout. Register the local stdio server with your MCP client. For Codex, use the following command.

```sh
codex mcp add layouttk -- /path/to/venv/bin/layouttk-mcp --root /path/to/layouts
```

Call `layout_metadata` with `{"path":"mask.oas"}`. Its `structuredContent` has the same fields as `inventory --summary --format json`.

### Preflight and compare over MCP

Check the server's tool list before use. See [engineering jobs](https://github.com/zwh42/layouttk/blob/main/docs/en/engineering.md) for query, measurement, DRC, doctor, directional differences and optional exports. All tools accept relative paths under `--root` or absolute paths inside it. Each input must resolve to a regular file within that directory, including after symlink resolution.

| Tool | Example arguments | Read from `structuredContent` |
| --- | --- | --- |
| `layout_clip` (0.9.0) | `{"path":"mask.oas","cell":"TOP","windows":[[[0,0],[40,100]]]}` | Read `report.windows` and `input_sha256`. For export, repeat these arguments with that digest and a new `filename` in `layout_export`. |
| `layout_audit` | `{"path":"mask.oas","cell":"TOP","required_layers":[[67,20]],"grid_dbu":5}` | Inspect `report.passes`, `report.missing_layers` and `report.grid`. |
| `layout_check` | `{"path":"mask.gds","to":"oas","regrid_factor":2}` | `report.can_write` and field-level `report.diagnostics`. A target constraint gives `status: "error"` and `can_write: false`. The server creates no file. |
| `layout_verify` | `{"left":"mask.gds","right":"mask.oas","left_top":"TOP","right_top":"TOP","layers":[[67,20]]}` | `status` is `equal` or `different`. Check `report.geometry_equal`, `report.stored_equal`, `report.cell_differences` and `report.layer_differences` separately. |

`to` accepts `gds` or `oas`. The default `regrid_factor` is 1. Verification requires compatible grids. Omit the top name for any file with a single root. Omit `layers` to compare all layers. The default `tolerance_dbu` of 0.25 controls path and circle sampling.

The server applies `--max-file-bytes` and `--oas-budget-bytes` per input, each defaulting to 512 MiB. Verification can retain both layouts. The OASIS budget covers decoded data retained by the reader. The default `--placement-limit` is 1,000,000 per input when verification must expand placements and shapes. Before expanding geometry, MCP also checks a fixed budget of 1,000,000 estimated outline vertices per input. Shared cells use their largest placement scale for this estimate. A rejected path, invalid request, read failure, incompatible grid or exceeded budget sets MCP's `isError` flag with a reason in `content`. A completed preflight or comparison returns a structured report even when it finds an incompatibility or difference.

## Count devices and check coordinates

```sh
layouttk query audit mask.oas --cell TOP --require-layer 67/20 --grid-dbu 5 --format json
layouttk describe --json query audit
```

Find the device by name in `report.result.cells` and read `placements`. The selected root counts once. Each path to a shared cell contributes separately. Summing across hierarchy levels double counts devices. `reference_records` counts incoming records in reachable definitions. `direct_instances` multiplies each record by its own array size. If TOP places BLOCK twice and BLOCK contains one three-column DIE array, DIE has 6 placements, 1 reference record and 3 direct instances.

`empty_definition` means no stored records. `has_shapes` and `has_text` include descendants. Each layer has root-only `direct_shapes` and `direct_texts`, plus recursive `placed_shapes` and `placed_texts`. Overlaps count separately. The sum of `placed_polygons`, `placed_paths` and `placed_circles` equals `placed_shapes`. Counts use decoded types, with rectangles counted as polygons. Repeat `--require-layer` to require material on several pairs. Text alone leaves a pair in `missing_layers`. Completed queries exit 0. Test `report.result.passes` in automation. Counts exceeding u64 or traversal limits fail the query.

Omitting `--grid-dbu` gives a null `grid` and avoids expansion. A pitch checks all polygon vertices, path centerline points, circle centers and text origins after transformation and rounding to integer DBU, relative to the origin. Path edges, radii and process rules remain unchecked. `--limit` (MCP `--placement-limit`, default 1,000,000) caps expanded instances, emitted records and checked points separately. `--max-examples` (MCP `max_examples`, default 20, range 0 to 1000) caps samples only. Read `off_grid_points` for the full count. Each sample gives `xy` in root DBU, `placed_index` into unfiltered `query elements --placed` and zero-based `point_index`. Never use a placed index for stored edits.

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

**New in 0.9.0.** Check `layouttk clip --help` for `--index`. Use a different output from the input. For repeated requests with the same layers and OASIS budget, choose a fresh local cache path.

```sh
layouttk clip mask.oas left.oas --top TOP --window=-5,0,25,100 --index mask.lti --format json
layouttk clip mask.oas right.oas --top TOP --window=45,0,75,100 --index mask.lti --format json
```

The first call decodes once and creates a compressed material snapshot. The second reads the source bytes to check its fingerprint and decodes only candidate blocks from the index. Inspect `report.index.reused`, `blocks_read` and `blocks`. A different source, version, layer selection or read budget requires a new cache path. The index is never replaced. It can outlive a failed output operation and may be larger than the input. Use trusted local caches only. Omit `--index` for ordinary two-pass clipping.

Try retaining a reference with `mask.oas` from [Getting started](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/en/getting-started.md). This window strictly contains the placed `PAD` on layer `7/0`.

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
| Share a drawing that opens in a browser | `view svg`, `view html`, or `view fragment`. Press R in the HTML file to select DBU bounds. |
| Inspect a 3D cross section | `view 3d` writes one new offline HTML. Press X to cut. |
| Check GDSII units or compare content across timestamp changes | `gds units`, `gds index`, `gds hash`, and `gds timestamp`. Use `gds --help` for binary cell and record operations. |

### Combine two layers and open the result

This subtracts layer `8/0` in `b.oas` from layer `7/0` in `a.oas` and writes one flat `TOP` cell on layer `7/0` in `result.gds`. Set the top cell and layer pair separately for each input. The two files must use the same grid. The output contains filled polygons.

```sh
layouttk boolean a.oas b.oas result.gds --op difference --left-top TOP --right-top TOP --left-layer 7/0 --right-layer 8/0 --output-layer 7/0
layouttk inventory result.gds
layouttk view html result.gds result.html --cell TOP
```

Open `result.gds` in KLayout or `result.html` in a browser. If the subtraction leaves no material, `TOP` still exists and the result has zero polygons.

### Select a region in an offline HTML file

Open `result.html` locally. The top right menu switches between the browser language, English and Simplified Chinese. The CLI includes the placed geometry of the requested cell. Python's `write_viewer` also lets you switch cells and hierarchy depth.

1. Press **/**, type layer pairs such as `1/0 1/10` and press Enter to show just those pairs. Use **Fill** and **Edges** to see overlaps. Use **M** to measure, Shift-drag to zoom, and **F** to fit.
2. Press **R** and drag across the region. **Copy bounds** gives `x0,y0,x1,y1` in integer DBU, from bottom left to top right. The viewer rounds outwards. Use Ctrl+J or Cmd+J in the same desktop cell, or paste the values after `--window=` in `view svg`. Pass each selected pair with `--layer` and add `--no-labels` if needed.
3. **Copy MCP** prepares [arguments for the agent](https://layouttk.readthedocs.io/en/latest/agents.html). Use the original, unchanged source for the actual clip. The HTML contains hidden geometry. Share the exported SVG if the recipient should only see the window.

The page runs locally without network access. It remembers the language when the browser allows local storage. If clipboard access is unavailable, the page selects the text for manual copying.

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

The built-in preview expands placements up to `--limit`. SVG is a drawing of placed geometry and labels. The raster commands sample pixel centers in the chosen cell coordinates and require the window dimensions to be multiples of `--pixel-size`. Large requests are subject to expansion and image budgets. Use `clip` to extract an area first if you only need a small part of a large file.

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
