---
name: layouttk
description: Process GDSII and OASIS locally. Use for checking top cells and layer pairs, extracting layers, clipping windows, comparing deliveries, editing geometry, or exchanging polygons and masks.
---

# layouttk

1. Check `layouttk --version`. Use `layouttk <command> --help` for a command and `layouttk describe --json query bounds` for a single machine-readable entry. Use `layouttk guide --lang zh-CN` or `layouttk guide --lang en` for the offline guide.
2. Start with `layouttk inventory INPUT` to read top cells, shape and text layers, and the grid in nm per DBU. Confirm the intended cell if several roots are possible. Express windows in the selected cell's integer DBU.
3. Use `extract` to retain hierarchy, `clip` to write flat window geometry, and `check --json` to preflight a format conversion. Write to the requested output path and preserve the input. Use `geometry --help`, `edit --help`, or `raster --help` for specialized tasks.
4. Read the output back. Confirm the requested file, cells and layers with `inventory`. Use `query bounds` or `query area` where placement matters. For `verify`, read JSON status and both `geometry_equal` and `stored_equal`. Report `different` as a measured difference and `error` as an incomplete comparison.

## Run from a script

Use `--format json` for one versioned report, including a written file path for quiet commands. Parse stdout and check the exit code. `layouttk batch job.jsonl` runs requests in order and emits one JSON record per request. Each line has `args`, optionally `id` and JSON `input` when the command reads `-`. Use `layouttk batch --help` for failure handling and limits.

## Load an example when needed

- Follow the [简体中文](references/workflows.zh-CN.md) or [English](references/workflows.en.md) examples for layer delivery, clipping a photonics window, and locating a delivery mismatch. Run them with [sample.json](assets/sample.json) and [shift.json](assets/shift.json).
- The [English public-layout guide](https://layouttk.readthedocs.io/en/latest/public-layouts.html) and [简体中文](https://layouttk.readthedocs.io/en/latest/zh-CN/public-layouts.html) show how to generate an ASAP7 OASIS array, render an openEBL layer to PNG, and write one rectangle per placed shape. Use the expected dimensions, box count, and source-layer verification fields as completion checks.
- [Python geometry and array workflows](references/python.md) covers NumPy, PyTorch and image-mask exchange.
- [Mona Lisa](assets/mona-lisa/README.md) includes a local JPEG, a Python script, and verified OASIS and PNG outputs for image-to-layout conversion.
