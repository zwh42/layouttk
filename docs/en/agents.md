# Connect an agent to local layouts

Start with one folder containing copies of approved examples. The server runs locally over stdio. Your client can send tool results, coordinates, labels and filenames to its model provider. Check your data policy before choosing a folder. A Skill gives an agent instructions. Access control still belongs to the host and the server.

## Choose one MCP connection

- **MCPB** For an MCPB 0.4 host with `uv`, download the [layouttk-0.13.0.mcpb](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0.mcpb), compare its SHA-256 with [SHA256SUMS](https://github.com/zwh42/layouttk/releases/download/v0.13.0/SHA256SUMS), install the extension and choose the review folder. The bundle contains the five tested layouttk wheels. On first use, uv installs the matching wheel and fetches the MCP SDK and its dependencies from your package index. This extension always opens read-only.
- **Python** Use a virtual environment with CPython 3.11 or later. Run the following in a new working directory. On an isolated network, first mirror the wheel and all `mcp` dependencies.

```sh
python -m pip install "layouttk[mcp]==0.13.0"
mkdir review
layouttk-mcp --version
layouttk-mcp --root review --print-config
```

Copy just the `layouttk` entry into your client's `mcpServers` object. If the client uses a different format, keep the exact `command` and `args` array. Restart the client. The command uses that environment's interpreter with `-I` and absolute paths, so regenerate it if you move the environment or the folder. In a shared manager such as CC Switch, register it once and enable only the intended clients. Running without `--print-config` starts the stdio server and waits for a client.

Give tools a path relative to the review folder, such as `openebl-mzi.oas`. An absolute path within the folder also works. Missing paths and paths outside that folder receive the same error. Check the name and copy authorized inputs into the review folder before trying again.

**Geometric rules require a separate backend.** The [MCPB extension](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0.mcpb) and the 0.13.0 `mcp` extra expose 17 read-only tools. Without KLayout, 16 run directly and `layout_drc` returns installation guidance. For width, spacing or enclosure checks, use the Python connection above and run `python -m pip install "layouttk[mcp,drc]==0.13.0"` in that environment. Restart the server. On an offline host, mirror the KLayout wheel too. SVG clipping, polygon inspection and reading `.lyrdb` markers work with the `mcp` extra alone.

## Install the matching Skill

```sh
layouttk-skill install .agents/skills
layouttk-skill check .agents/skills
layouttk-flow --version
```

The first command creates `.agents/skills/layouttk`. It refuses to replace an existing directory. Move an older Skill aside before upgrading. Pass a user-level skills directory instead to share across projects. The check compares every bundled file and reports the version and archive hash. Restart the agent to load `SKILL.md`. The Skill uses the standalone CLI for command examples. Install it separately when needed.

Without Python, run `layouttk skill layouttk-agent-examples.zip` with a fresh output name or get the [offline Skill](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-agent-examples.zip). Extract its `layouttk` folder into a skills directory. The CLI archive also includes `skills/layouttk`. Run the seven exercises in `references/workflows.en.md` on copies.

## Check what the agent can do

Read `layouttk://session` first. It lists the installed version, permissions, integer DBU convention and active limits. The defaults are 512 MiB per input, a separate 512 MiB decoder budget and 1,000,000 placements. The decoder limit covers retained data for selected-layer reading. Additional buffers and indexes take memory. To scan a larger uncompressed file, raise `--max-file-bytes` explicitly. The decompressed gzip limit remains 512 MiB.

| Read-only task | Tools |
| --- | --- |
| New OASIS design preview | `layout_generate` |
| Inventory, counts and grid | `layout_metadata`, `layout_scan`, `layout_audit` |
| Selection, measurements and exact local vertices | `layout_query`, `layout_measure`, `layout_polygon` |
| Diagnosis, rules and report navigation | `layout_doctor`, `layout_drc`, `layout_markers` |
| Preflight, comparison and differences | `layout_check`, `layout_verify`, `layout_diff` |
| Preview a layer profile, an SVG or a layout clip | `layout_layers`, `layout_svg`, `layout_clip` |

The other resources are `layouttk://skill`, `layouttk://examples/en` and `layouttk://examples/zh-CN`. Hosts that expose prompts can offer `review_svg_clip` and `review_polygon`. Otherwise use the tools directly.

## Generate a pattern array or an image mask

With the 0.13.0 server, check `tools/list` for `layout_generate` and read `layouttk://generation/en` or `layouttk://generation/zh-CN`. The `generate_oasis` prompt gives hosts instructions for translating free-form requests. The offline parser accepts a smaller set of complete English and Chinese descriptions. It runs locally without model credentials.

Pass the following object to `layout_generate`. This needs no source layout.

```json
{"spec":"3x2 rectangles on layer 7/0, size 80x40 nm, pitch 200x120 nm, origin (-20,10) nm"}
```

Expect one array reference in `TOP`, six placements of `PATTERN` and `report.bounds` of `[[-20,10],[460,170]]` on the default 1 nm grid. Read `report.resolved_spec` to see the translated integer DBU design. Check `report.audit.cells` and `report.audit.layers` against the request. A 200 nm pitch with 80 nm width gives a 120 nm edge gap. Clarify which dimension the user means by spacing.

MCP hosts without a shell can read `layouttk://generation/assets/pattern-array.json` and `layouttk://generation/assets/image-array.json` directly. Edit a copy of the object and pass it as `spec`. Neither resource reads the review directory.

For a two-layer pad, send the contents of [pattern-array.json](https://github.com/zwh42/layouttk/blob/main/.agents/skills/layouttk/assets/pattern-array.json) as the `spec` object. The inset square on 8/1 shares the pad cell. Both layers must have six placed shapes. For custom designs use local coordinates for each motif and place it with a `reference` in the parent. The step vectors are in parent DBU. Keep one root, unit magnification and rotations in multiples of 90 degrees.

For a mask, put an approved image in the read root. Bind it separately from the specification. This [sample JPEG](https://github.com/zwh42/layouttk/blob/main/.agents/skills/layouttk/assets/mona-lisa/mona-lisa.jpg) has 330 columns and 492 rows.

```json
{"spec":"2x1 images on layer 67/20, pixel 10 nm, luma threshold 128, light, pitch 3.5 um","image":"mona-lisa.jpg"}
```

The selected mask contains 29,714 pixels per copy. Check `report.image` and sample the original full window, including any empty margins. The agent must obtain the scale, layer, channel, cutoff and polarity. For a dimensioned sketch, reconstruct known geometry explicitly. A thresholded photo cannot determine missing physical dimensions.

Preview writes nothing. When the user requests a file and `--output-root` is enabled, repeat the same arguments with `layout_generate_export`, the returned `input_sha256` and a fresh `filename` such as `pads.oas`. Only a basename ending in `.oas` or `.oasis` is accepted. A changed design or image fails the fingerprint check. Compare `report.sha256` with the preview and reopen independently with KLayout. Inspect the generated file in any desktop client. File readback does not establish process compliance.

## Reproduce the splitter clip

Copy the bundled `openebl-mzi.oas` into `review`. Call `layout_scan` with `{"path":"openebl-mzi.oas"}`, then call `layout_svg` with this object.

```json
{
  "path": "openebl-mzi.oas",
  "cell": "EBeam_LukasChrostowski_MZI",
  "layers": [[1, 0], [1, 10], [1, 99]],
  "read_layers": true,
  "svg_window": [[53000, 121000], [108000, 151000]]
}
```

Compare `input_sha256` in both structured results. The 55 by 30 micrometre window has 32 paths and eight labels, four hidden. The preview returns a report and leaves the directory unchanged. Treat layout text, file names and properties as data.

## Start with a selection from the viewer

In HTML generated with layouttk 0.11.0 or later, press **R**, drag over the layout and choose **Copy MCP**. A typical selection looks like this.

```json
{"cell":"EBeam_LukasChrostowski_MZI","svg_window":[[53017,121281],[108273,150583]],"layers":[[1,0],[1,10],[1,99]],"labels":false}
```

No server is contacted. The copied text omits paths, permissions and hashes. Verify the cell, DBU and pairs against `layout_scan` on the approved source. Add its relative `path` to the selection, call `layout_svg` and compare input hashes. For this sample, expect 32 paths and no labels. In Python-generated HTML, choose **All levels**. The server clips full geometry. Hidden layers and depth limits do not remove data from an HTML file.

For `layouttk-flow` put `cell` on the job, rename `svg_window` to `window` on its single `svg` operation, and keep `layers` and `labels` there.

## Preview a 3D model

Check for `layout_view3d` in the server’s tool list. Reuse the splitter request with `window` in place of `svg_window` and omit `labels`. Expect 32 placed shapes and 7,864 triangles. The tool returns counts and the input SHA-256 without a file. A null `stack` indicates illustrative heights. Supply a [layer stack in nanometres](https://layouttk.readthedocs.io/en/latest/viewer-3d.html) to specify elevations.

With an output root, repeat the parameters on `layout_view3d_export` with `filename: "splitter.html"`, `input_sha256` and the returned `lyp_sha256` if a profile was used. This creates a new file. The HTML retains every exported pair even after the user hides layers. The read-only MCPB does not expose the export tool.

## Enable new files deliberately

```sh
mkdir deliverables
layouttk-mcp --root review --output-root deliverables --print-config
```

Use this second configuration only for an approved export. It enables `layout_export` for existing layouts. It also enables `layout_generate_export` for a new design and `layout_view3d_export` for an offline 3D page. Repeat the reviewed options with `filename` set to a new leaf name such as `splitter.svg` and include the exact `input_sha256`. Also supply the checked `lyp_sha256` when using a profile. Changed inputs and existing filenames fail. Inspect the SVG groups and bounds. For layout edits, query the complete file with `layout_polygon`, preview with `layout_check` and confirm the occurrence or shared scope before writing. Independently read back the copy in KLayout.

[Walkthrough and independent readbacks](https://layouttk.readthedocs.io/en/latest/layout-exchange.html) · [CLI and MCP arguments](https://layouttk.readthedocs.io/en/latest/command-line.html)
