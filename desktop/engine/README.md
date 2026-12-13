# layouttk desktop engine

Each native window starts its own `layouttk-engine` child process with private stdin and stdout pipes. It keeps one decoded layout and a cached Rust `SceneIndex`. The shell owns the camera, selection, rendering, platform file dialogs and commands. The worker reads local files, never opens a network listener and never writes a layout. It exits at EOF. A restart requires another `open`.

Build and test from this directory.

```sh
cargo build --release --locked
cargo test --locked --all-features
```

The executable is `target/release/layouttk-engine` (`.exe` on Windows). It uses the library in the repository root with only the `maintenance` feature enabled. The command-line tool, Python installation and desktop runtime have separate dependency sets.

## Protocol v1

Write one UTF-8 JSON object followed by LF per request. Read exactly one compact JSON object followed by LF per request in order. There is no startup greeting. Requests carry a signed 64-bit integer `id` and an `op`. Use monotonically increasing IDs to discard stale frames. Keep one frame in flight and coalesce camera updates while it renders. A completed `open` replaces the worker's document even if the shell discards the reply, so serialize document changes separately from viewport updates.

```json
{"id":1,"op":"open","path":"/absolute/path/to/chip.oas"}
{"id":2,"op":"frame","cell":"TOP","window":[-20,-20,640,480],"layers":[[1,0],[10,0]],"dbu_per_pixel":1.5}
{"id":3,"op":"check","to":"gds"}
{"id":4,"op":"compare","cell":"TOP","path":"/absolute/path/to/revision.gds"}
```

Successful processing returns `{"id":3,"ok":true,"report":{"can_write":true,"diagnostics":[]}}`. A failed operation returns e.g. `{"id":2,"ok":false,"code":"no_document","error":"Open a layout first"}`. A malformed or oversized request without a recoverable ID uses 0. Failure codes include `invalid_request`, `request_limit`, `response_limit`, `no_document`, `not_file`, `file_limit`, `io`, `invalid_layout`, `unsupported` and `ambiguous_top`. A negative preflight or a measured difference is a successful operation. Read the report flags.

Coordinates are signed integer database units (DBU), positive Y upward. Bounds and windows use `[x0,y0,x1,y1]`. The GUI converts DBU to physical lengths using `dbu_nm` and maps Y into the platform's display coordinates.

### open

Supply an absolute path to a regular GDSII or OASIS file. Format detection uses file contents. The engine replaces its snapshot only after decoding, indexing and serializing the complete metadata report. If any step fails the previous document stays open. Subsequent changes on disk do not affect the loaded snapshot.

```json
{"dbu_nm":1.0,"top_cells":["TOP"],"cells":[{"name":"TOP","bounds":[0,0,50,20],"dependencies":[]}],"layers":[{"number":1,"datatype":0,"name":null}]}
```

`top_cells` contains every root. Each cell row lists its distinct direct dependencies. Bounds are conservative extents in that cell's own coordinates, including descendants and text anchors. Empty cells have null bounds. Allow a nonzero camera margin for point or line bounds. A layer name is the first applicable embedded shape or text name, or null. The numeric pair remains authoritative even for named layers.

### frame

Supply the cell to view, a nonempty window in its coordinates, and a positive finite scale in DBU per display pixel. `layers` is an allowlist of layer and datatype pairs. Omit it to show all layers. An empty list shows none.

```json
{"items":[{"kind":"polygon","layer":[1,0],"cell":"TOP","element":0,"path":"TOP","points":[[0,0],[50,0],[50,20],[0,20]],"text":null,"local_bounds":[0,0,50,20]}],"truncated":false}
```

- `polygon`, `path` and `circle` items carry complete, implicitly closed outlines in the selected cell's coordinates. Clip to the viewport while drawing. Curve sampling varies with scale.
- `text` carries a label and a single point at its transformed anchor.
- `proxy` represents a subpixel array block by a bounding box. Zoom in for individual objects. Treat proxy bounds and display approximations as preview data only.
- `cell` and zero-based `element` identify the source definition and stored record. `path` identifies the placement, including reference and repetition indices. `local_bounds` refers to the original definition before parent transformations and repetition, or is null for a proxy.
- `truncated` indicates incomplete coverage at a resource limit. Show the warning and ask the user to zoom in or filter layers.

### check

`to` accepts `gds` or `oas`. The shared target encoder's preflight checks the entire snapshot, including hidden layers. Each diagnostic contains `severity`, `cell`, `element`, `layer`, `field` and `reason`. Location fields can be null. Warnings alone leave `can_write` true. This operation checks format representation only.

### compare

Supply a selected `cell` and the absolute path of another layout on a compatible physical grid. The right-hand selection uses the same cell name if present, otherwise its sole root. Ambiguous fallback and incompatible grids fail explicitly. Comparison includes all layers under the selected cells regardless of visibility.

The report shares the CLI's `verify` fields, including separate `stored_equal` and `geometry_equal` flags, `cell_differences`, `layer_differences` and `library_properties_differ`. The extra `locations` array contains up to 128 bookmarks. Each has `cell`, `bounds` and `description`. Switch to that cell before fitting the bounds. Each XOR contour uses the left root's coordinates. A changed label uses a 1 DBU margin about the first changed anchor in its defining cell. Placement, property or missing-definition differences can exist without a bookmark. Report flags and rows always determine equality.

## Resource bounds

A request including LF is limited to 1 MiB. Oversized lines are drained before the next request. Report JSON is capped at 32 MiB before the terminating LF. Error messages are capped at 8192 UTF-8 bytes before JSON escaping. Each input file is limited to 512 MiB. The decoder separately enforces the library's default 512 MiB retained OASIS data budget. Larger layouts can be filtered or clipped with the CLI before inspection. These file and decoder limits do not cap process memory.

Frames allow 25,000 items, 500,000 output vertices, two million candidate contour points, 2 MiB of strings and one million traversal steps. The scene index allows four million layer memberships across all definitions. An instance path exceeding 8192 bytes fails its frame.

Verification uses a 250,000 expansion limit and 0.25 DBU contour tolerance. When geometry needs to be expanded, each side has a budget of 1,000,000 vertices. Before placing either side, the verifier estimates both copied points and outline vertices across nested arrays, including magnified circles, path joins and round caps. Shared definitions use the largest magnification seen, so the estimate can exceed the actual count. Normalized contours are counted again before XOR. Exceeding a budget fails the comparison. Select a smaller cell or clip a window to compare it separately. Identical geometry records with only text or property changes skip expansion. A preview frame never serves as verification input.

### doctor, repair and optimize

Send `{"id":5,"op":"doctor"}` to scan all stored definitions. Use `repair` for a dry run with simplification and deduplication, or `optimize` for a dry run of array compaction without folding cells. These operations never change the snapshot or write files. Each returns the Rust maintenance report with records_before, records_after, removed_duplicates, removed_vertices, compacted_runs, findings and up to 100 examples (cell, optional zero-based element, code).
