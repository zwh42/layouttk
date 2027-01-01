# Run layouttk from a script

## Get a JSON report for one command

```sh
layouttk --format json extract chip.oas waveguide.gds --top TOP --layer 67/20
```

Read `schema_version`, `status`, and `report` together with the exit code. A successful write reports its path in `report.file`. For a failed operation, inspect `report.code` and `report.message`, then read stderr for diagnostics. For `verify`, `equal` exits 0 and `different` exits 1 with comparison details. An `error` means the comparison could not be completed. The bare conversion preflight object is still available through `check --json`.

## Run and verify an offline batch

Copy [sample.json](../assets/sample.json) and [batch.jsonl](../assets/batch.jsonl) into an empty working directory. The batch creates an OASIS file, extracts the waveguide layer to GDSII, then verifies the result against that layer in the source.

```sh
layouttk batch batch.jsonl > results.jsonl
```

Expect exit code 0 and three result rows in order. Requests `create` and `extract` return `ok` with `chip.oas` and `waveguide.gds` in `report.file`. Request `verify` returns `equal` with both `report.geometry_equal` and `report.stored_equal` set to `true`. The verification covers layer `67/20` under `TOP`.

Paths resolve relative to the working directory. Put the arguments in `args`, with each filename as one string and no executable name. To pass inline JSON, use `-` in the command's input position and add the JSON value as `input`. Use `layouttk batch -` to read requests from stdin. Each result has a one-based source `line` and copies the request's optional `id`.

By default, a failure or verification difference stops the batch and gives it exit code 1. With `--keep-going`, later requests run and the exit code still reports the failure. Earlier successful writes are available in either case. Each request line is limited to 1 MiB including its newline. Pass longer inputs by filename. Run `layouttk batch --help` for the installed version's rules.

## Compare flat and hierarchical window outputs

Use layouttk 0.5.0 or later and `chip.oas` from the batch above. The first window strictly contains the placed waveguide. The second cuts it on both sides.

```sh
layouttk clip chip.oas windows.oas --top TOP --layer 67/20 --keep-hierarchy --format json \
  --window=190,90,410,150 --window=260,80,340,150
layouttk inventory windows.oas --format json
layouttk query bounds windows.oas --cell WIN_2 --format json
```

Check `report.output_kind == "hierarchical"` and `report.retained_cells == 1`. The first window reports one reference and zero polygons, and its read-back inventory lists `WG` in `WIN_1`'s dependencies. The second window reports one polygon and zero references, with bounds `[[260,100],[340,140]]` in root DBU. Repeat the clip to a separate path without `--keep-hierarchy` to get two flat windows. A geometry comparison should find an empty XOR for matching windows, while their stored records can differ.

## Preview a window and pin its inputs

Use layouttk 0.10.0 or later. The following Flow request works with the sample created in [the offline exercise](workflows.en.md).

```json
{"version":1,"input":"chip.oas","cell":"TOP","output":"preview.svg","operations":[{"op":"svg","window":[[190,90],[350,150]],"layers":[[67,20],[67,21]]}]}
```

Run `layouttk-flow plan preview.json`. Check `report.results[0]` for the expected cell, layers, one path and one label. Put `report.input_sha256` in the job as `sha256` and run `layouttk-flow run preview.json`. If using a .lyp, pin its returned `lyp_sha256` inside the operation too. Hash digests establish file identity. Check design intent separately.

For MCP start `layouttk-mcp --root /absolute/review`. Use a separate existing `--output-root /absolute/output` for authorized writes. All file inputs, including profiles and reports, stay inside the input root. Write a plain new filename. Use the same window, layer pairs and flags on both calls.

```json
{"path":"chip.oas","cell":"TOP","svg_window":[[190,90],[350,150]],"layers":[[67,20],[67,21]]}
```

1. Pass this object to `layout_svg`. The result is metadata. Add `filename` set to `preview.svg` and the actual `input_sha256` for `layout_export`. When using a profile, supply `lyp` to both tools and include the returned `lyp_sha256` on export. The source and profile are checked again.
2. To inspect a location, call `layout_markers` with `path` and `lyrdb`. Check both hashes between pages. Inspect unsupported counts and follow `next_offset`. Use the location's own cell and split its four window coordinates into two corners.
3. For the WG edit, call `layout_polygon` with `path`, `cell="WG"` and `element=0`. Match the reviewed points to [vertex.json](../assets/vertex.json). Pass its inner `change` object as `polygon_edit` to `layout_check` with `to="oas"`. Only after reviewing `can_write`, diagnostics and `shared_polygon`, call `layout_export` with the same change, the pinned layout hash and a new `.oas` filename. WG is shared. Set `confirm_shared=true` only for an authorized all-placement change. Do not combine label and polygon edits.
4. For OASIS to GDSII, `expand_repetitions` counts emitted replacement records. For GDSII to OASIS, `oas_text_anchors=true` is a lossy option. Review `text_changes` with the recipient. Preserve the input, re-open the delivered file and record expected differences.

## Separate one placement

Use the [two-guide exercise](workflows.en.md#5-edit-the-right-guide-only) and [request](../assets/instance.json). Call `layout_query` with `path="pair.oas"`, `cell="TOP"`, `source="WG"`, `kind="polygon"`, `window=[[590,90],[820,150]]` and `layers=[[67,20]]`. Check the path and use `layout_polygon` to verify the local points. In Flow use a single `convert` action on TOP. In MCP use `layout_check`, then `layout_export` with an output root and matching input digest. In both cases pass the inner `change` as `polygon_edit` and the path as `occurrence`. Do not send `confirm_shared=true`. Review the new cell under `instance.created_cells`. Reopen the output. Wrong paths, missing guards and mismatched digests must stop the operation.

## Install and inspect the agent interface

Use `python -m pip install --find-links https://github.com/zwh42/layouttk/releases/expanded_assets/v0.12.0 "layouttk[mcp]==0.12.0"` with Python 3.11 or later. On an offline host use a vetted local wheelhouse containing the extra dependencies. `layouttk-skill install .agents/skills` creates a new `layouttk` subdirectory. `layouttk-skill check .agents/skills` compares the installed files. Standalone CLI users can run `layouttk skill local.zip` and extract the archive into a new directory.

```sh
layouttk-mcp --root . --print-config
layouttk-mcp --root .
```

Use a dedicated review directory. The first command prints client JSON. The second runs on stdio. Do not pass an output root unless new-file creation was requested. Read `layouttk://session` for limits, `layouttk://skill` for the workflow and `layouttk://examples/en` or `layouttk://examples/zh-CN` for exercises. The prompts `review_svg_clip` and `review_polygon` plan read-only reviews. Confirm scope and parameters explicitly before export.
