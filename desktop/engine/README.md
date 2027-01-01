# layouttk desktop engine

Each document window starts its own `layouttk-engine` child process with private stdin and stdout pipes. It keeps one decoded layout and a cached Rust `SceneIndex`. The shell owns the camera, selection, rendering, platform file dialogs and commands. The worker reads local files, never opens a network listener and writes only explicitly requested new files. It exits at EOF. A restart requires another `open`.

Build and test from this directory.

```sh
cargo build --release --locked
cargo test --locked --all-features
```

The executable is `target/release/layouttk-engine` (`.exe` on Windows). It uses the library in the repository root with the `maintenance` and `viewer` features enabled. The command-line tool, Python installation and desktop runtime have separate dependency sets.

## Protocol v1

Write one UTF-8 JSON object followed by LF per request. Read one compact JSON object followed by LF per request in order. Only a successful `mesh_3d` adds a length-delimited binary payload immediately after that LF. Use one buffered byte reader for both parts. There is no startup greeting. Requests carry a signed 64-bit integer `id` and an `op`. Use monotonically increasing IDs to discard stale frames. Keep one frame in flight and coalesce camera updates while it renders. A completed `open` replaces the worker's document even if the shell discards the reply, so serialize document changes separately from viewport updates.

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

### scan_layers and open_layers

Scan without replacing the current session. In the next request substitute the returned opaque `report.stamp` verbatim. The table contains `format`, `dbu_nm`, `cells`, `top_cells`, `references` and `layers` rows of `number`, `datatype`, `shapes` and `texts`. Counts cover stored records, including one per array.

```json
{"id":20,"op":"scan_layers","path":"/work/top.gds"}
{"id":21,"op":"open_layers","path":"/work/top.gds","layers":[[67,0]],"stamp":"STAMP_FROM_20"}
```

Submit 1 to 4096 existing pairs. Set `discard_changes` only after confirmation when replacing a dirty session. Both passes compare length and modification time at the start and end. On `stale_scan` rescan and reconfirm. The stamp detects common changes, not content identity. The previously open document survives failures.

`read_only: true` means a partial scene. Use `frame`, `markers`, `layer_view`, `export_layers`, `export_svg`, `mesh_3d` and `export_3d`, or open another layout. The remaining operations return `partial_view`, including source record lookup, edits, undo/redo, verification and layout copies. Filtered ordinals cannot identify full-file elements. A full open is limited to 512 MiB of input. Selective reads allow larger uncompressed files with a 512 MiB retained-data budget plus buffers and indexes. The gzip inflation limit stays at 512 MiB. Scan supports at most 100,000 distinct pairs.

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

### edit_polygon, polygon_info, undo and redo

A native client can start a blank `TOP` on a 1 nm grid or open an existing layout. Opening also accepts outer gzip streams. The first inventory carries `dbu_nm` and an optional exact `dbu_pm` for typed µm input. A layer entry may include its name, RGB color and visibility. A successful open or new document resets the revision to zero. A modified session returns `unsaved` unless the user explicitly authorized `discard_changes: true`.

```json
{"id":10,"op":"new_layout"}
{"id":11,"op":"edit_polygon","revision":0,"change":{"action":"add","cell":"TOP","layer":[7,0],"points":[[0,0],[40,0],[40,20],[0,20]]}}
{"id":12,"op":"polygon_info","cell":"TOP","element":0}
{"id":13,"op":"edit_polygon","revision":1,"change":{"action":"replace","cell":"TOP","layer":[7,0],"element":0,"expected":[[0,0],[40,0],[40,20],[0,20]],"points":[[0,0],[40,0],[44,20],[0,20]]}}
{"id":14,"op":"undo","revision":2}
{"id":15,"op":"redo","revision":3}
{"id":16,"op":"edit_polygon","revision":4,"change":{"action":"delete","cell":"TOP","layer":[7,0],"element":0,"expected":[[0,0],[40,0],[44,20],[0,20]]}}
```

Use `polygon_info` with the frame's source `cell` and zero-based `element`. It returns exact local points, layer, property and sharing flags. Pass those original ordered points back as `expected` for replace and delete. Use 3–8,190 vertices without duplicating the first. Never invert or save a frame outline. Replacement retains attached properties and repetitions. Definition-wide deletion removes the complete record.

For a definition-wide edit of a referenced cell or repeated record, explain the impact to the user before sending `confirm_shared: true`. Otherwise the worker returns `shared_definition`. An old revision yields `stale_revision`. A no-op is `unchanged`. Invalid rings and history limits fail without committing. Every successful change, undo or redo increments the revision. The result contains the refreshed inventory plus `focus_cell`, optional `focus_element`, `revision`, `modified`, `can_undo` and `can_redo`. Refresh the frame before enabling selection. The worker retains at most 64 edits and a 16 MiB serialized history budget per document. New changes clear redo.

A real placed polygon in a `frame` may have an `occurrence` array. Each step is `[cell name, stored record index, repetition ordinal]`, zero-based and ordered from an unreferenced top cell to the polygon. Display strings and overview boxes are never machine paths. If the field is absent, leave isolation unavailable. For a shared pick with a path, default to **Only here**. Send the path unchanged alongside `change` for replace or delete. Add always targets a definition.

```json
{"id":17,"op":"edit_polygon","revision":0,"occurrence":[["EBeam_LukasChrostowski_MZI",4,1],["ebeam_y_1550",5,0]],"change":{"action":"replace","cell":"ebeam_y_1550","element":5,"layer":[68,0],"expected":[[-7400,-3500],[7400,-3500],[7400,3500],[-7400,3500]],"points":[[-7400,-3500],[7400,-3500],[7400,3600],[-7400,3500]]}}
```

Run this request on a fresh `openebl-mzi.oas`. The example copies `ebeam_y_1550_U1` and splits one repetition. Local points precede all offsets and transforms. A valid path takes 1–64 steps. The copy budget is 16 MiB. On success, `instance` describes the forward edit, including `created_cells`, `split_groups`, the affected cell and index, and the new path or null for deletion. Refresh the cell list, preserving zoom. Re-select via `focus_occurrence` when present, including the original path after undo. Do not reuse earlier record indices. Combining a path with `confirm_shared: true` fails with `invalid_scope`. On any failure keep the prior scene, revision and history.

### layer_view, export_layers and export_svg

```json
{"id":20,"op":"layer_view","path":"/absolute/path/to/ports.lyp"}
{"id":21,"op":"export_layers","path":"/absolute/path/to/subset.lyp","layers":[[1,0],[1,10]]}
{"id":22,"op":"export_svg","path":"/absolute/path/to/review.svg","cell":"TOP","window":[-20,-20,640,480],"layers":[[1,0],[1,10]],"labels":true,"transparent":false}
```

Omit `path` on `layer_view` to reset. Report the matched and unmatched numeric layer tags. A profile affects display and drawing only. Resend the actual visible layers explicitly on frame and export. The single-view XML profile is limited to 4 MiB. A new drawing contains one aligned group per requested layer, regardless of the screen scale. Read `paths`, `labels`, `hidden_labels`, `vertices` and `size_bytes` on success. Reject an empty window, unknown layers and incomplete coverage. The drawing budget is 100,000 objects, 500,000 vertices, 4,096 layers, 2 MiB of strings and one million visits. Native colors and names or the active profile apply.

### mesh_3d

```json
{"id":31,"op":"mesh_3d","cell":"TOP","window":[-20,-20,640,480],"layers":[[1,0]]}
```

The native 3D action sends this request once per snapshot. It uses the same cell, window, numeric pairs, optional `stack`, layer profile, exact placements and bounds as `export_3d`. It accepts no path and writes no file. On success the JSON report contains `encoding: "xy-f32le-v1"`, `byte_length`, `cell`, `window`, `dbu_nm`, `explicit_heights`, `shapes`, `vertices`, `triangles` and an ordered `layers` array. Read **exactly** `byte_length` bytes (1 byte through 32 MiB) after the LF, with no trailing separator. Coordinate bytes may contain LF. All errors and other operations remain line-only.

Each layer has `pair`, `name`, `color`, `shapes`, `bottom_nm`, `thickness_nm`, `opacity`, `boxes`, `caps` and `edges`. Its bytes follow in this order, concatenated in layer order.

| Count | Record in little-endian float32 | Bytes each |
| --- | --- | ---: |
| `boxes` | Lower-left and upper-right XY of an independent rectangle | 16 |
| `caps` | Three XY points of a counterclockwise top triangle | 24 |
| `edges` | Start and end XY of an oriented contour edge | 16 |

Validate the sum of the byte counts before uploading. Only entirely rectangular layers with no holes use boxes. Other layers use cap triangles and directed edges, including clockwise holes. Subtract the lower window corner in integer DBU, then divide both coordinates by the longer window side. Negative Z origins are allowed. Without a stack, each layer is 14% of that longer side in nm divided by the larger of four or the number of layers. Above the first layer, masks covering at least 35% of the viewport start at 15% opacity. Spacing and Z magnification are display settings. Geometry remains local to the native window for the remainder of the session.

### export_3d

```json
{"id":23,"op":"export_3d","path":"/absolute/path/to/review.html","cell":"TOP","window":[-20,-20,640,480],"layers":[[1,0]],"stack":[{"layer":[1,0],"bottom_nm":0,"thickness_nm":80}]}
```

This operation uses the open snapshot, including committed edits. It accepts an absolute path for a new local HTML file, an explicit cell, an ordered DBU window and a nonempty list of loaded numeric pairs. It uses colors and names from the active profile. Omit `stack` for illustrative heights. Otherwise supply a finite `bottom_nm` and positive `thickness_nm` for every rendered pair. The report contains `cell`, `window`, `dbu_nm`, rendered `layers`, `stack`, placed `shapes`, merged contour `vertices`, solid `triangles` and `size_bytes`. The worker never launches a browser.

Text and frame proxies are excluded. The view is limited to 100,000 placed shapes, 500,000 contour vertices, 4,096 pairs and 2^41 DBU per axis. An empty or oversized selection fails without creating a partial file. The desktop shells send this request only for an explicit HTML export. The new file retains every exported pair, including layers hidden later in the browser.

### markers

```json
{"id":23,"op":"markers","path":"/absolute/path/to/check.lyrdb","offset":0,"limit":128}
```

KLayout UTF-8 XML is limited to 8 MiB. Page over locatable items only, up to 512 at a time. Follow `next_offset` until null. Each location includes one-based `item`, `category`, `description`, `cell`, outward-rounded DBU `bounds` and padded `window`. Switch to that cell before fitting. Preserve the user's layer filter. Surface `unlocated`, `unsupported_values` and `unmatched_cells`. A matching top name cannot verify the file revision.

### export_copy

```json
{"id":24,"op":"check","to":"gds","expand_repetitions":88}
{"id":25,"op":"export_copy","path":"/absolute/path/to/result.gds.gz","expand_repetitions":88}
```

The encoder infers the format and optional gzip wrapper from the suffix. Apply matching options to `check` and `export_copy`. Strict mode is the default. For GDSII set `expand_repetitions` to a replacement budget of 1–100,000. For OASIS the explicit `oas_text_anchors: true` option removes local text appearance and reports `text_changes`. To rename a stored label in the copy only, pass `label_edit` with `cell`, `element`, `expected` and `text`. Every placement of that label changes. All hidden layers and cells are included.

The worker stages a file beside the destination and reopens it. It compares DBU, cell names, record kinds by layer, label strings and anchors, and placement targets and origins. This basic check omits polygon XOR and full transform and property comparisons. Use an independent reader for release. A no-replace rename or a hard-link fallback publishes a new file. An existing destination stays intact. Saving without a label override marks the current polygon revision saved. Saving with an override preserves its prior modified status. Neither action switches the open input path.

### compare

Supply a selected `cell` and the absolute path of another layout on a compatible physical grid. The right-hand selection uses the same cell name if present, otherwise its sole root. Ambiguous fallback and incompatible grids fail explicitly. Comparison includes all layers under the selected cells regardless of visibility.

The report shares the CLI's `verify` fields, including separate `stored_equal` and `geometry_equal` flags, `cell_differences`, `layer_differences` and `library_properties_differ`. The extra `locations` array contains up to 128 bookmarks. Each has `cell`, `bounds` and `description`. Switch to that cell before fitting the bounds. Each XOR contour uses the left root's coordinates. A changed label uses a 1 DBU margin about the first changed anchor in its defining cell. Placement, property or missing-definition differences can exist without a bookmark. Report flags and rows always determine equality.

## Resource bounds

A request including LF is limited to 1 MiB. Oversized lines are drained before the next request. Report JSON is capped at 32 MiB before the terminating LF. A successful `mesh_3d` has a separate 32 MiB limit for binary data. Error messages are capped at 8192 UTF-8 bytes before JSON escaping. Each input file is limited to 512 MiB. The decoder separately enforces the library's default 512 MiB retained OASIS data budget. Larger layouts can be filtered or clipped with the CLI before inspection. These file and decoder limits do not cap process memory.

Frames allow 25,000 items, 500,000 output vertices, two million candidate contour points, 2 MiB of strings and one million traversal steps. The scene index allows four million layer memberships across all definitions. An instance path exceeding 8192 bytes fails its frame.

Verification uses a 250,000 expansion limit and 0.25 DBU contour tolerance. When geometry needs to be expanded, each side has a budget of 1,000,000 vertices. Before placing either side, the verifier estimates both copied points and outline vertices across nested arrays, including magnified circles, path joins and round caps. Shared definitions use the largest magnification seen, so the estimate can exceed the actual count. Normalized contours are counted again before XOR. Exceeding a budget fails the comparison. Select a smaller cell or clip a window to compare it separately. Identical geometry records with only text or property changes skip expansion. A preview frame never serves as verification input.

### doctor, repair and optimize

Send `{"id":5,"op":"doctor"}` to scan all stored definitions. Use `repair` for a dry run with simplification and deduplication, or `optimize` for a dry run of array compaction without folding cells. These operations never change the snapshot or write files. Each returns the Rust maintenance report with records_before, records_after, removed_duplicates, removed_vertices, compacted_runs, findings and up to 100 examples (cell, optional zero-based element, code).
