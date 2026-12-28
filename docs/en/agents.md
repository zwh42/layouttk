# Connect an agent to local layouts

Start with one folder containing copies of approved examples. The server runs locally over stdio. Your client can send tool results, coordinates, labels and filenames to its model provider. Check your data policy before choosing a folder. A Skill gives an agent instructions. Access control still belongs to the host and the server.

## Choose one MCP connection

- **MCPB** For an MCPB 0.4 host with `uv`, download the [layouttk-0.11.0.mcpb](https://github.com/zwh42/layouttk/releases/download/v0.11.0/layouttk-0.11.0.mcpb), compare its SHA-256 with [SHA256SUMS](https://github.com/zwh42/layouttk/releases/download/v0.11.0/SHA256SUMS), install the extension and choose the review folder. On first use, uv needs access to the pinned layouttk package and its dependencies. This extension always opens read-only.
- **Python** Use a virtual environment with CPython 3.11 or later. Run the following in a new working directory. On an isolated network, first mirror the wheel and all `mcp` dependencies.

```sh
python -m pip install "layouttk[mcp]==0.11.0"
mkdir review
layouttk-mcp --version
layouttk-mcp --root review --print-config
```

Copy just the `layouttk` entry into your client's `mcpServers` object. If the client uses a different format, keep the exact `command` and `args` array. Restart the client. The command uses that environment's interpreter with `-I` and absolute paths, so regenerate it if you move the environment or the folder. In a shared manager such as CC Switch, register it once and enable only the intended clients. Running without `--print-config` starts the stdio server and waits for a client.

Give tools a path relative to the review folder, such as `openebl-mzi.oas`. An absolute path within the folder also works. Missing paths and paths outside that folder receive the same error. Check the name and copy authorized inputs into the review folder before trying again.

**Geometric rules require a separate backend.** The [registered MCPB extension](https://registry.modelcontextprotocol.io/v0.1/servers/io.github.zwh42%2Flayouttk/versions/0.11.0) and the `mcp` extra expose 15 read-only tools. Without KLayout, 14 run directly and `layout_drc` returns installation guidance. For width, spacing or enclosure checks, use the Python connection above and run `python -m pip install "layouttk[mcp,drc]==0.11.0"` in that environment. Restart the server. On an offline host, mirror the KLayout wheel too. SVG clipping, polygon inspection and reading `.lyrdb` markers work with the `mcp` extra alone.

## Install the matching Skill

```sh
layouttk-skill install .agents/skills
layouttk-skill check .agents/skills
layouttk-flow --version
```

The first command creates `.agents/skills/layouttk`. It refuses to replace an existing directory. Move an older Skill aside before upgrading. Pass a user-level skills directory instead to share across projects. The check compares every bundled file and reports the version and archive hash. Restart the agent to load `SKILL.md`. The Skill uses the standalone CLI for command examples. Install it separately when needed.

Without Python, run `layouttk skill layouttk-agent-examples.zip` with a fresh output name or get the [offline Skill](https://github.com/zwh42/layouttk/releases/download/v0.11.0/layouttk-agent-examples.zip). Extract its `layouttk` folder into a skills directory. The CLI archive also includes `skills/layouttk`. Run the six exercises in `references/workflows.en.md` on copies.

## Check what the agent can do

Read `layouttk://session` first. It lists the installed version, permissions, integer DBU convention and active limits. The defaults are 512 MiB per input, a separate 512 MiB decoder budget and 1,000,000 placements. The decoder limit covers retained data for selected-layer reading. Additional buffers and indexes take memory. To scan a larger uncompressed file, raise `--max-file-bytes` explicitly. The decompressed gzip limit remains 512 MiB.

| Read-only task | Tools |
| --- | --- |
| Inventory, counts and grid | `layout_metadata`, `layout_scan`, `layout_audit` |
| Selection, measurements and exact local vertices | `layout_query`, `layout_measure`, `layout_polygon` |
| Diagnosis, rules and report navigation | `layout_doctor`, `layout_drc`, `layout_markers` |
| Preflight, comparison and differences | `layout_check`, `layout_verify`, `layout_diff` |
| Preview a layer profile, an SVG or a layout clip | `layout_layers`, `layout_svg`, `layout_clip` |

The other resources are `layouttk://skill`, `layouttk://examples/en` and `layouttk://examples/zh-CN`. Hosts that expose prompts can offer `review_svg_clip` and `review_polygon`. Otherwise use the tools directly.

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

## Enable new files deliberately

```sh
mkdir deliverables
layouttk-mcp --root review --output-root deliverables --print-config
```

Use this second configuration only for an approved export. It adds a sixteenth tool, `layout_export`. Repeat the reviewed options with `filename` set to a new leaf name such as `splitter.svg` and include the exact `input_sha256`. Also supply the checked `lyp_sha256` when using a profile. Changed inputs and existing filenames fail. Inspect the SVG groups and bounds. For layout edits, query the complete file with `layout_polygon`, preview with `layout_check` and confirm the occurrence or shared scope before writing. Independently read back the copy in KLayout.

[Walkthrough and independent readbacks](https://layouttk.readthedocs.io/en/latest/layout-exchange.html) · [CLI and MCP arguments](https://layouttk.readthedocs.io/en/latest/command-line.html)
