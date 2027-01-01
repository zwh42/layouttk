# Generate OASIS from a description or a picture

Check for `layouttk describe --json generate`, the `generate` operation in `layouttk-flow describe`, or the MCP tool `layout_generate`. The host agent interprets free-form requests. The short descriptions below also run through the offline parser. Work in a fresh directory with copies of [pattern-array.json](../assets/pattern-array.json), [image-array.json](../assets/image-array.json) and [mona-lisa.jpg](../assets/mona-lisa/mona-lisa.jpg).

With MCP only, read `layouttk://generation/assets/pattern-array.json` or `layouttk://generation/assets/image-array.json` and pass the edited JSON object as `spec`. Python can load the same designs with `generation.example("pattern-array")` and `generation.example("image-array")`. Bind the actual image separately.

## Start with a sentence

> Create a 3x2 array of rectangles on layer 7/0, size 80x40 nm, pitch 200x120 nm, origin (-20,10) nm. Save it as pads.oas.

Pass the filename separately. Check the geometry first and substitute the preview's `report.input_sha256` for `DIGEST`. The `report.resolved_spec` object can be replayed as a JSON file.

```sh
layouttk generate --prompt 'Create a 3x2 array of rectangles on layer 7/0, size 80x40 nm, pitch 200x120 nm, origin (-20,10) nm'
layouttk generate --prompt 'Create a 3x2 array of rectangles on layer 7/0, size 80x40 nm, pitch 200x120 nm, origin (-20,10) nm' --input-sha256 DIGEST -o pads.oas
layouttk inventory pads.oas --format json
layouttk query audit pads.oas --cell TOP --require-layer 7/0 --format json
layouttk query bounds pads.oas --cell TOP --format json
```

Expect one reference in `TOP` and six placements of `PATTERN`. Read `placements` in `report.audit.cells`. The width is 2 × 200 + 80 = 480 nm. The height is 120 + 40 = 160 nm. Bounds are `[[-20,10],[460,170]]` DBU. If the user says “spacing”, distinguish center pitch from edge gap. Here the gap is 120 × 80 nm. The same pitch can be written as `x pitch 200 nm, y pitch 120 nm`. For square arrays try `3x2 squares on layer 7/0, side 40 nm, pitch 100 nm`.

- Short prompts default to a 1 nm grid and origin (0,0). Columns grow along +X and rows along +Y. `3x2` means three columns and two rows. A rectangle starts at its lower left, a circle at its center. Try `4x3 circles on layer 12/3, diameter 7 nm, pitch 0.01 µm, grid 0.5 nm`. Specify lengths in nm or µm. Check the grid if an exact conversion fails.
- For custom designs use the version 1 object in `create --help`. Put rectangles, polygons, circles, paths and text on the intended layers in local integer DBU. Define a multi-layer motif once. Place it with a `reference` from the top cell. The `origin` is the first placement. The array's `column_step` and `row_step` are vectors in parent coordinates. Omit `array` for one placement. For dimensioned sketches construct the geometry from known dimensions and clarify missing dimensions.

## Composite cells and picture arrays

> Add a centered 20 nm square on layer 8/1 to each pad. Group both shapes in a shared PAD cell.

```sh
layouttk generate pattern-array.json
layouttk generate - --output contacts.oas < pattern-array.json
layouttk query audit contacts.oas --cell TOP --require-layer 7/0 --require-layer 8/1 --format json
```

Expect six shapes on each layer. The smaller square spans (30,10) to (50,30) locally. This example shows one-shot local writing. Include the matching `--input-sha256` when replaying a reviewed request.

> Use the JPEG's pixels at luma 128 and above on 67/20. Use 10 nm pixels and repeat twice along X with a 3.5 µm pitch.

```sh
layouttk generate image-array.json --image mona-lisa.jpg
layouttk generate image-array.json --image mona-lisa.jpg -o prints.oas
layouttk raster png prints.oas check.png --cell TOP --layer 67/20 --window=0,0,3300,4920 --pixel-size 10
```

For a single copy try `layouttk generate --image mona-lisa.jpg --prompt 'image on layer 67/20, pixel 10 nm, luma threshold 128, light'`. Stored row zero is at the top. The origin locates the lower-left corner of the entire picture. Light selects values ≥ threshold and dark selects values < threshold. A short prompt can use `luma >= 128` or `alpha < 128` directly. Inspect the resulting threshold and polarity in `report.image`. Luma and RGB channels ignore fully transparent pixels. Have the caller choose the threshold, channel and scale. For a specified total width divide by the column count and check that square pixels fit the grid exactly.

For this image expect 330 × 492 pixels, 29,714 filled pixels and 2,667 merged rectangles per copy. The array places 5,334 polygons. Sample the entire original window including blank margins. Compare the first copy pixel for pixel with the [reference mask](../assets/mona-lisa/mona-lisa-mask.png). Independently read 67/20 in KLayout and compare against the union of the two expected masks by XOR.

## MCP, Flow and Python

- Read `layouttk://session` first. Call `layout_generate` with `{"spec":"3x2 circles on layer 7/0, diameter 80 nm, pitch 200 nm"}` or supply a v1 object as `spec`. Bind the optional `image` argument separately to a local file under the read root. Only for a requested write with an enabled output root, repeat the arguments on `layout_generate_export` with `input_sha256` and a new `filename`. Compare `report.sha256`. In read-only mode return the preview and replayable parameters.
- Save `{"version":1,"operations":[{"op":"generate","spec":"3x2 circles on layer 7/0, diameter 80 nm, pitch 200 nm"}],"output":"dots.oas"}` as job.json. Run `layouttk-flow validate job.json`, then `layouttk-flow plan job.json`. Set job field `sha256` to the plan's `report.input_sha256`, then run `layouttk-flow run job.json`. Use job field `input` only for the image. Use one operation, omit `cell` and omit `--replace`.
- In Python use `from layouttk import generation`, then `layout, report = generation.generate(spec, image="mona-lisa.jpg")`. Repeat with `output="new.oas", input_sha256=report["input_sha256"]` to publish. Omit `image` for purely geometric designs.

Only new .oas or .oasis files. Use one root, unit scale and quarter turns. Limits are 256 cells, 256 layer pairs and by default one million non-root placements and one million placed shape/text records separately. Allow 1 MiB of JSON or a 4096-byte prompt. One PNG/JPEG may have up to 32 MiB, 65,536 pixels per side, 16,777,216 pixels total and 262,144 merged rectangles. MCP session limits also apply. Readback does not certify process rules.
