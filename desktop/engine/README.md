# layouttk desktop engine

Each native window starts its own `layouttk-engine` child process with private stdin and stdout pipes. It keeps one decoded layout and a cached Rust `SceneIndex`. The shell owns the camera, selection, rendering, platform file dialogs and commands. The worker reads local files and performs edits in memory. Only `save_as` writes a new local layout, always at an unused path. No network listener is opened. At EOF the worker exits and discards its working copy, so prompt before replacing or closing a modified document.

Build and test from this directory.

```sh
cargo build --release --locked
cargo test --locked --all-features
# Optional round trip with an independent reader.
uv run --no-project --python 3.11 --with klayout==0.30.14 python tests/interop.py
```

The executable is `target/release/layouttk-engine` (`.exe` on Windows). It uses the library in the repository root with all default features disabled. The command-line tool, Python installation and desktop runtime have separate dependency sets.

## Protocol v1

Write one UTF-8 JSON object followed by LF per request. Read exactly one compact JSON object followed by LF per request in order. There is no startup greeting. Requests carry a signed 64-bit integer `id` and an `op`. Use monotonically increasing IDs to discard stale frames. Keep one frame in flight and coalesce camera updates while it renders. A successful `open` or `new` replaces the worker's document even if the shell discards the reply, so serialize document changes separately from viewport updates. Invalidate selections, stale frames and comparison bookmarks on document changes. Request a fresh frame after a successful edit, undo or redo.

```json
{"id":1,"op":"open","path":"/absolute/path/to/chip.oas"}
{"id":2,"op":"frame","cell":"TOP","window":[-20,-20,640,480],"layers":[[1,0],[10,0]],"dbu_per_pixel":1.5}
{"id":3,"op":"check","to":"gds"}
{"id":4,"op":"compare","cell":"TOP","path":"/absolute/path/to/revision.gds"}
```

Successful processing returns `{"id":3,"ok":true,"report":{"can_write":true,"diagnostics":[]}}`. A failed operation returns e.g. `{"id":2,"ok":false,"code":"no_document","error":"Open a layout first"}`. A malformed or oversized request without a recoverable ID uses 0. Failure codes include `invalid_request`, `request_limit`, `response_limit`, `no_document`, `not_file`, `file_limit`, `io`, `invalid_layout`, `unsupported`, `ambiguous_top`, `invalid_edit`, `history_empty`, `history_limit` and `target_exists`. A negative preflight or a measured difference is a successful operation. Read the report flags.

Coordinates are signed integer database units (DBU), positive Y upward. Bounds and windows use `[x0,y0,x1,y1]`. The GUI converts DBU to physical lengths using `dbu_nm` and maps Y into the platform's display coordinates.

### open and new

For `open`, supply an absolute path to a regular GDSII or OASIS file. Format detection uses file contents. The engine replaces its snapshot only after decoding, indexing and serializing the complete metadata report. If any step fails the previous document stays open. Subsequent changes on disk do not affect the loaded snapshot.

For a blank document, send `{"id":1,"op":"new","cell":"TOP","dbu_nm":1.0}`. The cell name must contain one or more printable ASCII characters without spaces. Choose a positive finite grid size in nanometers. The document starts with one empty cell, null bounds, no layers, no history and no source path. Both operations return an inventory. For example, a file containing a single rectangle could return the following report.

```json
{"revision":0,"dirty":false,"can_undo":false,"can_redo":false,"dbu_nm":1.0,"top_cells":["TOP"],"cells":[{"name":"TOP","bounds":[0,0,50,20],"dependencies":[]}],"layers":[{"number":1,"datatype":0,"name":null}]}
```

`top_cells` contains every root. Each cell row lists its distinct direct dependencies. Bounds are conservative extents in that cell's own coordinates, including descendants and text anchors. Empty cells have null bounds. Allow a nonzero camera margin for point or line bounds. A layer name is the first applicable embedded shape or text name, or null. The numeric pair remains authoritative even for named layers.

### frame

Supply the cell to view, a nonempty window in its coordinates, and a positive finite scale in DBU per display pixel. `layers` is an allowlist of layer and datatype pairs. Omit it to show all layers. An empty list shows none.

```json
{"items":[{"kind":"polygon","layer":[1,0],"cell":"TOP","element":0,"instance_element":null,"editable":true,"boolean_eligible":true,"path":"TOP","points":[[0,0],[50,0],[50,20],[0,20]],"text":null,"local_bounds":[0,0,50,20]}],"truncated":false}
```

- `polygon`, `path` and `circle` items carry complete, implicitly closed outlines in the selected cell's coordinates. Clip to the viewport while drawing. Curve sampling varies with scale.
- `text` carries a label and a single point at its transformed anchor.
- `proxy` represents a subpixel array block by a bounding box. Zoom in for individual objects. Treat proxy bounds and display approximations as preview data only.
- `cell` and zero-based `element` identify the source definition and stored record. `path` identifies the placement, including reference and repetition indices. `local_bounds` refers to the original definition before parent transformations and repetition, or is null for a proxy.
- `instance_element` is the zero-based index of the first reference in the selected root, even if the selected object is nested deeper in the hierarchy. Direct shapes, direct text and array proxies have a null value. Never parse `path` to infer an edit target.
- `editable` marks direct nonrepeated polygons and paths available for translation or deletion. `boolean_eligible` marks direct polygons with no attached properties. Treat missing flags as false. The engine checks the records, coordinates and limits separately for each operation.
- `truncated` indicates incomplete coverage at a resource limit. Show the warning and ask the user to zoom in or filter layers.

### Smart snap and vertex handles

The additive frame fields `snap_points` and `snap_truncated` provide exact anchors for the drawn records. Each row is `[x,y,element,kind]` in the displayed cell's DBU. Kind 0 is an original vertex, kind 1 an exact integral edge midpoint. Direct nonrepeated polygons contribute their closing edge. Paths contribute their **open centerline** only. The query excludes hidden layers, descendants, proxies, repetitions and points outside the requested window. Never generate candidates from a rendered outline.

Use a screen-space radius near 9 logical pixels and prefer vertices at equal distance. Exclude the edited record while dragging. Fall back to grid snapping when no candidate matches or object snapping is off. The advisory points are bounded separately from frame items. Clear stale candidates on changes to the document, cell or visible layers. The client fetches `geometry` before displaying handles and sends one `reshape` on release, including the original width for a path. Refresh the handles from committed geometry for consecutive edits. Escape cancels the preview without a write.

### Drawing and editing local shapes

All shape edits target the named **cell definition**. They change every placement of that definition. To edit a child shape, navigate into its cell first. Send coordinates in the definition's DBU grid. Use the current frame's local `element` indices. Deleting or replacing records can shift other indices, so refresh the frame before selecting again. Each changing request creates one undo step and returns an updated inventory. No-op requests preserve the revision and redo branch.

```json
{"id":10,"op":"new","cell":"TOP","dbu_nm":1.0}
{"id":11,"op":"draw","cell":"TOP","layer":[1,0],"kind":"rectangle","points":[[0,0],[100,100]]}
{"id":12,"op":"draw","cell":"TOP","layer":[1,0],"kind":"polygon","points":[[20,20],[80,20],[50,80]]}
{"id":13,"op":"draw","cell":"TOP","layer":[3,1],"kind":"path","points":[[0,120],[100,120]],"width":10}
{"id":14,"op":"geometry","cell":"TOP","element":2}
{"id":15,"op":"reshape","cell":"TOP","element":2,"points":[[0,120],[60,120],[60,170]],"width":8}
{"id":16,"op":"translate","cell":"TOP","elements":[0,1],"dx":-10,"dy":5}
{"id":17,"op":"delete","cell":"TOP","elements":[2]}
{"id":18,"op":"boolean","cell":"TOP","elements":[0,1],"operation":"difference","layer":[2,0],"keep_originals":false}
```

- `draw` appends a stored shape on `[layer,datatype]`. A rectangle takes two opposite corners with nonzero extent on both axes. A polygon takes at least three vertices with implicit closure. A path takes at least two centerline points and a positive integer `width` in DBU. Only paths accept a width. The OASIS encoder requires even DBU widths. Use `check` before export.
- `geometry` reads the stored vertices or path centerline, independent of display scale. Request 14 above returns `{"kind":"path","points":[[0,120],[100,120]],"layer":[3,1],"width":10}` as its report. Rectangles and polygons return `"kind":"polygon"` with a null width. This query leaves history unchanged.
- `reshape` replaces the complete vertex list in place. Omit `width` to keep a path's width. The element index, layer, properties, cap and extension styles, and absolute-width flag are preserved. Both `geometry` and `reshape` require a local nonrepeated polygon or positive-width path.
- `translate` and `delete` take a nonempty list of distinct local record indices. Translation changes only coordinates, preserving any attached properties. Delete removes the selected records and their properties. An invalid member or coordinate overflow rejects the entire request.
- `boolean` takes exactly two different, local, nonrepeated polygons without properties. Rectangles qualify. Choose `union`, `intersection`, `difference` (first minus second) or `xor`. The kernel snaps intersections to the integer DBU grid, so sub-grid slivers can collapse. Results are appended to the specified output layer as independent filled polygons. Regions with holes are fractured into pieces. With `keep_originals:false` both inputs are removed, even for an empty result. With `keep_originals:true` an empty result leaves the document untouched.

New and reshaped polygons and Boolean inputs must be simple, without self-crossing, self-contact, or a repeated closing point. Paths may cross. Both paths and polygons reject zero-length segments and adjacent edges that double back.

### Transform, duplicate and change layers

Marquee selection is a client gesture. Only select visible, editable records fully enclosed by their local bounds. Reject incomplete frames and oversized selections. Send the record indices, never screen points or simplified display contours. The engine validates all selected records against the current definition before committing one reversible edit.

This example creates three independent copies of a rectangle, rotates the four records as a group and moves the two records from the original second row to another layer.

```json
{"id":20,"op":"new","cell":"TOP","dbu_nm":1.0}
{"id":21,"op":"draw","cell":"TOP","layer":[1,0],"kind":"rectangle","points":[[0,0],[600,300]]}
{"id":22,"op":"duplicate","cell":"TOP","elements":[0],"columns":2,"rows":2,"dx":1000,"dy":800}
{"id":23,"op":"transform","cell":"TOP","elements":[0,1,2,3],"operation":"rotate_ccw","pivot":[800,550]}
{"id":24,"op":"relayer","cell":"TOP","elements":[2,3],"layer":[2,0]}
```

- `duplicate` includes the original at row and column zero. Copies are appended in row-major order, then original record order. Each copy is translated by `[column × dx, row × dy]`. Pitches are signed and must be nonzero on each repeated axis. Specify 2–4,096 grid positions and at most 4,096 added records. Each new shape is independently editable, with the source properties and path styles.
- `transform` accepts `rotate_ccw` or `rotate_cw` for quarter turns, `flip_x` for left/right reflection and `flip_y` for up/down reflection. Omit the integer DBU `pivot` to use the center of the joint bounds of polygon vertices and path centerlines. Reflections use the exact center. Rotations also use the exact center if both coordinates are integral or both fall on half units. With a mixed center, the half-unit coordinate goes to the neighboring integer matching the other coordinate's parity. This keeps every point on the DBU grid and avoids drift after four turns.
- `relayer` changes the layer and datatype together. Transforms and layer changes preserve record positions, path widths, end styles and attached properties. A coordinate overflow or invalid member rejects the entire edit.

### Layer operations, photonic geometry and local checks

```json
{"id":25,"op":"layer_boolean","cell":"TOP","left":[1,0],"right":[2,0],"operation":"union","layer":[3,0]}
{"id":26,"op":"ring","cell":"TOP","layer":[7,0],"center":[25000,0],"radius":5000,"width":500,"gap":200,"length":16000}
{"id":27,"op":"inspect_rules","cell":"TOP","layer":[1,0],"grid":10,"min_width":400,"min_space":100}
```

- `layer_boolean` operates on all direct material on two distinct source layers in the specified definition, independent of visibility. Each polygon is filled independently, including nested and oppositely wound records. The operation names match `boolean`. Both inputs must contain simple, nonrepeated polygons. A path, native circle or repeated shape on either input rejects the operation with a record location. Text and placements are ignored. Sources and their properties stay intact. Append plain result polygons to a third distinct layer, preserving existing contents. An empty result leaves history unchanged.
- `ring` draws a circular waveguide and a straight horizontal bus below it on a common layer. Specify centerline radius, shared width, edge-to-edge gap and bus length in DBU. Both width and length must be positive and even. The radius must exceed half the width, the gap must be positive, and the bus must span the outer diameter. The sampler targets 0.25 DBU chord error before rounding. Four filled sectors and one bus rectangle form a single undo step. This provides geometry only, with no process definition or port labels.
- `inspect_rules` is read-only. Supply nonnegative thresholds in integer DBU. Zero disables an individual rule. At least one rule must be active. Only the selected layer in the named definition is checked. Text and references are ignored, native circles and compact repetitions are skipped. Grid checks inspect polygon vertices and path centerline points. Width checks use a rectangle's shorter dimension or the stored path width. Spacing checks compare pairs of axis-aligned rectangle records before merging. Touching or overlapping boxes have zero clearance. The exact squared Euclidean distance determines a violation and the reported gap is rounded down to whole DBU.

For request 27, the report contains two width markers. A marker carries `rule` (`off_grid`, `width` or `space`), source `elements`, cell-local `bounds`, `actual` and `required`. Grid markers report the largest coordinate deviation from the nearest grid line, with the grid step as `required`. Bounds cover the marked polygon, path centerline or both rectangles. Invalidate markers after editing or switching cells.

`checked` counts records that received at least one check. `skipped` counts records with at least one unsupported enabled check, so a path may count in both totals. A missing layer or one without local material fails explicitly. Show partial coverage when `skipped` is positive, `truncated` is true or `checked` is zero. These local diagnostics do not certify process compliance.

### Cell definitions and placements

These requests build a hierarchy from a blank document. A reference's `element` is its record index in its **parent definition**. Use the first `instance_element` on a picked item, even if the item is several levels down. Refresh the selection after each change.

```json
{"id":30,"op":"new","cell":"TOP","dbu_nm":1}
{"id":31,"op":"add_cell","name":"PAD"}
{"id":32,"op":"draw","cell":"PAD","layer":[4,1],"kind":"rectangle","points":[[0,0],[60,30]]}
{"id":33,"op":"place","cell":"TOP","target":"PAD","origin":[100,200],"angle":90,"mirror":true}
{"id":34,"op":"instance","cell":"TOP","element":0}
{"id":35,"op":"place","cell":"TOP","element":0,"target":"PAD","origin":[200,200],"angle":0,"mirror":false}
{"id":36,"op":"drc","cell":"TOP","layer":[4,1],"grid":0,"min_width":0,"min_space":0,"min_area":2000}
{"id":37,"op":"remove_instance","cell":"TOP","element":0}
```

- `add_cell` creates an empty root in the current document, with the same naming rules as `new`. An existing definition or an orphan CELLNAME with matching annotations blocks creation. Undo can remove the active definition, so fall back to a surviving root when applying a new inventory.
- `instance` reports `target`, absolute parent-local `origin`, counterclockwise `angle` in degrees, `mirror` (reflect across X before rotating), `magnification`, whether it is an `array`, and recognized `pcell` parameters or null. Open the target by name to edit **all** placements of that definition. Return to its parent to edit a single reference.
- `place` without `element` appends a reference to an existing cell, with unit magnification. With `element`, it edits an existing reference's transform, preserving magnification, properties and target. `remove_instance` drops the reference but keeps its target definition. Reject a cyclic hierarchy or a change to a compact array. All placements of the edited parent see the change.

### Persistent ring PCells

Use `ring` for five loose shapes or `ring_pcell` for a child definition and reference. The latter takes the same dimensions in the child's local DBU. `center` sets the reference origin in the parent. The following session shares one ring definition between two references, retunes the first, inspects the unchanged second and undoes the split.

```json
{"id":40,"op":"new","cell":"TOP","dbu_nm":1}
{"id":41,"op":"ring_pcell","cell":"TOP","center":[0,0],"parameters":{"layer":[1,0],"radius":5000,"width":500,"gap":200,"length":16000}}
{"id":42,"op":"instance","cell":"TOP","element":0}
{"id":43,"op":"place","cell":"TOP","target":"LTK_RING_1","origin":[20000,0],"angle":0,"mirror":false}
{"id":44,"op":"ring_pcell","cell":"TOP","element":0,"center":[0,0],"parameters":{"layer":[1,0],"radius":4800,"width":500,"gap":400,"length":16000}}
{"id":45,"op":"instance","cell":"TOP","element":1}
{"id":46,"op":"undo"}
```

Read the generated target from `instance`. This example starts from a new layout so the first available name is `LTK_RING_1`. The parameter object requires all five fields. On update, keep the reference's orientation, scale and properties. A geometry change forks the child if other references use it, or regenerates it in place when unshared. A center-only edit keeps the original geometry. An update and its rebind form one undo step.

Persistence uses a GDS attribute 126 on one ring sector. The ASCII payload is `layouttk:ring:1:layer:datatype:radius:width:gap:length`. Recognition requires the intact marker, matching local geometry of all five polygons and no conflicting metadata. Missing or altered geometry, ambiguous annotations or foreign PCell conventions leave an ordinary cell. No scripts, libraries or device models are evaluated. KLayout can open the physical hierarchy as ordinary geometry.

### Placed design rule checks

`drc` inspects **one layer** across all occurrences below the requested cell, including that cell, regardless of visibility. `inspect_rules` still checks only directly stored records. A zero threshold disables its rule. Supply nonnegative integers with at least one active rule. Request 36 above returns the following report.

```json
{"checked":1,"skipped":0,"truncated":false,"issues":[{"rule":"area","elements":[0],"bounds":[200,200,260,230],"actual":1800,"required":2000,"sources":["PAD#0 @0"]}]}
```

- Grid uses placed vertices and path joints. Width uses the shorter side of an axis-aligned rectangle or the path width. Area is per simple polygon in DBU². Spacing uses Euclidean distance between two simple Manhattan polygons. Touching, overlapping and nested filled shapes have zero clearance. The checker does not merge touching material or infer nets. Reported areas and distances round down to integers.
- Marker bounds are in displayed root DBU. For a positive spacing violation, use the optional `focus` box to zoom and highlight the gap between nearest edges. Keep `bounds` as the combined extent and as the fallback for other markers. Each `sources` entry is a display label with the source cell, zero-based record and zero-based occurrence in this layer traversal. `elements` refer to **source definitions** and must never be used as parent edit indices. Invalidate markers on changes.
- Unsupported shapes or rules, including native circles and spacing on curves, can produce partial coverage. A shape may count as both checked and skipped. Always surface incomplete results when `skipped` or `truncated` is nonzero. Optional `notes` explain limitations. An empty layer or failed traversal returns an error. These checks cannot establish foundry compliance.

### move, set_text, undo and redo

The following example assumes the selected root `TOP` contains a reference at index 2 and its child `PAD` has a label at index 1.

```json
{"id":5,"op":"move","cell":"TOP","element":2,"dx":25,"dy":-10}
{"id":6,"op":"set_text","cell":"PAD","element":1,"text":"OUT"}
{"id":7,"op":"undo"}
{"id":8,"op":"redo"}
{"id":9,"op":"save_as","path":"/absolute/path/to/chip-revision.oas"}
```

- To move the first placement under the displayed cell, pass the **displayed cell** as `cell` and the item's `instance_element` as `element`. The displacement is in that cell's signed integer DBU. It changes one direct reference record and leaves the target definition and sibling placements alone. If the displayed cell itself is reused elsewhere, each occurrence of that definition reflects the change. Array moves, wrong record types, unknown records and coordinate overflow are rejected.
- To rename a label, use the **source definition** from the text item's `cell` and `element`. The replacement must be ASCII without NUL. This changes the entire stored text record, including every occurrence of a repeated label and every placement of that cell. It preserves position, style, repetition and record properties. The new string is detached from the original OASIS TEXTSTRING alias. The old table entry and its properties stay intact, and undo restores the binding. A new value that would implicitly capture unrelated table annotations is rejected.
- Each successful command in this example returns the same inventory schema as `open`, including refreshed bounds and history flags. `revision` is zero when newly opened. Each actual edit gets a new revision within that session. Undo and redo restore previous revision numbers. An edit after undo discards the redo branch. Zero displacement or a replacement equal to the old text leaves the timeline unchanged.
- `dirty` means the current revision differs from the opening revision. A save writes a copy and leaves `dirty`, `revision`, `can_undo`, `can_redo`, the source identity and the working document unchanged. To suppress a close prompt after a successful save, compare the current revision against the most recent saved revision for that document. Reset that saved marker on a successful `open` or `new`.
- The engine validates and indexes the candidate before publishing the new state. An invalid edit, failed save or empty undo/redo leaves the previous working copy and history usable. `frame`, `check` and `compare` always use the current working copy.

### save_as

Supply an absolute local path. Its extension selects the target format, case insensitive (`.gds`, `.gdsii`, `.gds2`, `.oas` or `.oasis`). The parent directory must exist. Select a fresh name, even when exporting a second copy of the same revision. The operation rejects the original path and any existing destination, including links and dangling symlinks.

The shared encoder writes all definitions, properties and layers, regardless of visibility. Encoding and flushing a temporary file in the destination directory precede publication without overwrite. If another writer creates the path in the meantime, the worker fails and leaves that file intact. Run `check` to inspect target-format limitations before saving. Neither preflight nor saving changes grid precision, expands compact arrays or converts the displayed outlines back into shapes.

### check

`to` accepts `gds` or `oas`. The shared target encoder's preflight checks the entire snapshot, including hidden layers. Each diagnostic contains `severity`, `cell`, `element`, `layer`, `field` and `reason`. Location fields can be null. Warnings alone leave `can_write` true. This operation checks format representation only.

### compare

Supply a selected `cell` and the absolute path of another layout on a compatible physical grid. The right-hand selection uses the same cell name if present, otherwise its sole root. Ambiguous fallback and incompatible grids fail explicitly. Comparison includes all layers under the selected cells regardless of visibility.

The report shares the CLI's `verify` fields, including separate `stored_equal` and `geometry_equal` flags, `cell_differences`, `layer_differences` and `library_properties_differ`. The extra `locations` array contains up to 128 bookmarks. Each has `cell`, `bounds` and `description`. Switch to that cell before fitting the bounds. Each XOR contour uses the left root's coordinates. A changed label uses a 1 DBU margin about the first changed anchor in its defining cell. Placement, property or missing-definition differences can exist without a bookmark. Report flags and rows always determine equality.

## Resource bounds

A request including LF is limited to 1 MiB. Oversized lines are drained before the next request. Report JSON is capped at 32 MiB before the terminating LF. Error messages are capped at 8192 UTF-8 bytes before JSON escaping. Each input and saved copy is limited to 512 MiB. The decoder separately enforces the library's default 512 MiB retained OASIS data budget. Larger layouts can be filtered or clipped with the CLI before inspection. These file and decoder limits do not cap process memory.

The worker inspects up to 65,536 direct vertices for snapping and sends at most 8,192 targets. `snap_truncated` also propagates frame truncation. Clients can still snap to returned points. The limits never remove preview shapes.

Placed DRC bounds expansion at 100,000 instances and 100,000 material occurrences, one million input points and two million record visits. Exceeding traversal limits fails the request. The checking phase limits edge-pair work to 2²⁴, spacing candidates to one million and findings to 256. It marks an unfinished result as truncated.

A selection for translation, deletion, transformation, copying or changing layers accepts 1–4,096 distinct editable records. Drawing, vertex queries, reshaping and Boolean operations allow up to 4,096 vertices per input record, including the original and replacement for a reshape. New shapes, replacement vertices and the combined Boolean inputs must span at most 2⁴¹ DBU along each axis. For a two-record Boolean operation, the product of the two edge counts must be at most 1,048,576. The result is limited to 100,000 vertices before and after fracture.

A layer operation accepts up to 4,096 polygons with at most 65,536 vertices in total. For each pair of polygons whose bounds intersect, the engine charges the product of their edge counts, including pairs on the same layer. The total cannot exceed 8,388,608. Ring sectors have the same 4,096-vertex limit as other editable polygons. Local checks report `truncated` when they cannot finish within one million stored records, two million vertices, one million candidate pairs or 256 markers.

Undo and redo share a history of at most 100 edits and an estimated 8 MiB of retained edit data. This includes label bytes, changed vertex lists, selection indices and inserted or removed records with their properties. A single edit that exceeds the budget fails with `history_limit`. Older changes are evicted first. If the opening revision is no longer reachable, undoing all retained edits still leaves `dirty` true. History entries retain only changed fields, while applying an edit, undo or redo temporarily requires both the existing model and the candidate with their spatial indices.

Frames allow 25,000 items, 500,000 output vertices, two million candidate contour points, 2 MiB of strings and one million traversal steps. The scene index allows four million layer memberships across all definitions. An instance path exceeding 8192 bytes fails its frame.

Verification uses a 250,000 expansion limit and 0.25 DBU contour tolerance. When geometry needs to be expanded, each side has a budget of 1,000,000 vertices. Before placing either side, the verifier estimates both copied points and outline vertices across nested arrays, including magnified circles, path joins and round caps. Shared definitions use the largest magnification seen, so the estimate can exceed the actual count. Normalized contours are counted again before XOR. Exceeding a budget fails the comparison. Select a smaller cell or clip a window to compare it separately. Identical geometry records with only text or property changes skip expansion. A preview frame never serves as verification input.
