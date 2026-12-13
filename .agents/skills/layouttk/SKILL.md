---
name: layouttk
description: Process GDSII and OASIS locally with layouttk. Use for reading DBU, top cells, layer pairs and names, extracting layers, clipping windows, verifying deliveries, running JSONL batches, or exchanging Python geometry and masks.
---

# layouttk

1. Check `layouttk --version`. These automation and Python examples use 0.5.0 or later. Run `layouttk <command> --help` for options and `layouttk describe --json query bounds` for a machine-readable entry with input and output conventions. Read the offline manual with `layouttk guide --lang zh-CN` or `layouttk guide --lang en`.
2. Start with `layouttk inventory INPUT --summary --format json` for metadata with layouttk 0.5.1 or later. If the MCP tool `layout_metadata` is available, call it with `{"path":"INPUT"}` and read its `structuredContent`. Both expose the fields below. Use full `inventory` when you need cell dependencies or repetition counts. Resolve the intended cell before acting if several roots are possible. Express windows in the selected cell's integer DBU.
3. Use `extract` to retain hierarchy, `clip` to write flat window geometry (or `clip --keep-hierarchy` to preserve interior subcells and compact reference arrays), and `check --json` to preflight a format conversion. Write to the requested output path and preserve the input. Use `geometry --help`, `edit --help`, or `raster --help` for specialized tasks.
4. Read the output back. Confirm the requested file, cells and layers with `inventory`. Use `query bounds` or `query area` where placement matters. For `verify`, read JSON status and both `geometry_equal` and `stored_equal`. Report `different` as a measured difference and `error` as an incomplete comparison.

## File metadata

- Read `report.dbu_nm` as nm per DBU and return every name in `report.top_cells`.
- Return `report.layers` as rows with `number`, `datatype`, `has_shapes`, `has_text`, `shape_names` and `text_names`. For text, the second number is the texttype. An empty name array means no matching embedded name for that record type, including in GDSII.
- Use `report.layer_names` for unused or ranged OASIS declarations. Its bounds are inclusive, with `null` for an open end. Preserve the numeric pair even when names are present.
- If an older CLI lacks `--summary`, use `layouttk inventory INPUT --format json` for `dbu_nm`, `top_cells`, `shape_layers` and `text_layers`. Report names only when the output supplies them.

## Run from a script

For a single operation, use `--format json` and read `schema_version`, `status`, and `report` from stdout. Check the exit code and use `report.file` to locate the output of a write. For several operations, run `layouttk batch job.jsonl` and match each result by its source `line` or request `id`. See [CLI automation](references/automation.md) for an offline batch you can run and verify.

## Read-only MCP checks

When listed by the server, call `layout_check` with `{"path":"chip.oas","to":"gds"}` and inspect `structuredContent.report.can_write` and `diagnostics`. Call `layout_verify` with `{"left":"chip.oas","right":"copy.gds","layers":[[7,0]]}` to compare layer 7/0. Omit `layers` to include all layers. Set `left_top` and `right_top` for inputs with multiple roots. Both files must resolve inside the configured root and use compatible physical grids. Check `geometry_equal` and `stored_equal` separately. MCP `isError` means the operation did not complete. The 0.6.0 server is read-only. Use the CLI or Python for writes with that release.

## Create new files over MCP (development source only)

Use the server's tool list. Builds from `codex/desktop-editing` expose four additional tools only when started with `--output-dir`. For example, with an existing `results` directory under `/path/to/layouts`, configure `layouttk-mcp --root /path/to/layouts --output-dir results`. The output directory must resolve inside the root. Use a single unused filename for `output` with a `.gds`, `.gdsii`, `.gds2`, `.oas` or `.oasis` extension. No overwrites. `--max-output-bytes` defaults to 512 MiB per file.

- `layout_line_space` with `{"output":"lines.oas","widths":[100],"gaps":[150]}` makes ten lines on `1/0` at 1 nm per DBU. Each axis accepts 1–32 distinct positive integer DBU values. Total lines are limited to the smaller of 100,000 and `--placement-limit`.
- `layout_convert` with `{"path":"results/lines.oas","output":"lines.gds"}` converts the entire file. Use `layout_extract` with `{"path":"results/lines.oas","output":"group.oas","top":"W100_S150","layers":[[1,0]]}` for a subset. Supply `top`, `layers` or both for extraction. Both tools support exact grid refinement with `regrid_factor`.
- `layout_clip` with `{"path":"results/lines.oas","output":"roi.oas","top":"TOP","window":[[0,0],[100,10000]],"layers":[[1,0]]}` clips one window to `WIN_1`. Set `keep_hierarchy` to retain eligible interior references. Clipping omits labels and source properties and respects `--placement-limit` and 4,000,000 output vertices.

After each call, check `isError` first. A preflight refusal gives `structuredContent.status` of `error` with `report.diagnostics` and no `report.file`. On `ok`, check `schema_version` is 1. Read `report.file` relative to `--root` and inspect `target_format`, `size_bytes`, `dbu_nm` and `diagnostics` in the report. Pass `report.file` unchanged to `layout_metadata`. Verify the conversion with `layout_verify` and expect both equality flags to be true for this example. From the root, check `layouttk query bounds results/group.oas --cell W100_S150` for a width of 2350 DBU and `layouttk query bounds results/roi.oas --cell WIN_1` for 100 DBU.

## Load an example when needed

- Follow the [简体中文](references/workflows.zh-CN.md) or [English](references/workflows.en.md) examples for layer delivery, clipping a photonics window, and locating a delivery mismatch. Use [CLI automation](references/automation.md#compare-flat-and-hierarchical-window-outputs) to verify which window retains a child reference.
- The [English public-layout guide](https://layouttk.readthedocs.io/en/latest/public-layouts.html) and [简体中文](https://layouttk.readthedocs.io/en/latest/zh-CN/public-layouts.html) show how to generate an ASAP7 OASIS array, render an openEBL layer to PNG, and write one rectangle per placed shape. Use the expected dimensions, box count, and source-layer verification fields as completion checks.
- [Python workflows](references/python.md) covers `LayerSet` filters, `Region` geometry, and NumPy, PyTorch and binary mask exchange.
- [Mona Lisa](assets/mona-lisa/README.md) includes a local JPEG, a Python script, and verified OASIS and PNG outputs for image-to-layout conversion.
