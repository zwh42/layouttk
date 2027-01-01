# Work with layouts on an internal network

Exercises 1–3 work with layouttk 0.3.1 and later. The layout is synthetic, with dimensions and layer numbers chosen for practice. Copy the commands yourself or give the quoted task to an internal agent that can run local commands.

## Prepare the sample

1. Run `layouttk --version` to check that it starts.
2. Create a practice folder and copy [sample.json](../assets/sample.json) and [shift.json](../assets/shift.json) from the bundle’s `assets` folder into it.
3. Open a terminal in the practice folder. The first command creates `chip.oas`. The second opens it again and lists its cells and layers.

```sh
layouttk create sample.json chip.oas
layouttk inventory chip.oas
```

The inventory should show `TOP` in `top_cells`. It has shapes on `20/0` and `67/20`, with text on `67/21`. Each grid step, or DBU, is 1 nm. Exercises 1–4 start with this file. In KLayout, you can see how `TOP` places the `WG` child cell.

## 1. Deliver only the waveguide layer

> In the current folder, extract layer `67/20` from `TOP` in `chip.oas`. Keep its child cell and save the result as `waveguide.gds`. Confirm the layer in the local inventory first. Read the output back, compare it with the same layer in the source, and report the output filename, the retained cells, and the verification result.

```sh
layouttk inventory chip.oas
layouttk extract chip.oas waveguide.gds --top TOP --layer 67/20
layouttk inventory waveguide.gds
layouttk verify chip.oas waveguide.gds --left-top TOP --right-top TOP --layer 67/20
```

**What to check.** `waveguide.gds` contains shapes only on `67/20`, and its inventory still lists `TOP` and `WG`. With comparison scoped to `67/20`, expect `status: equal` and both `geometry_equal` and `stored_equal` set to `true`. Record that comparison scope in the handoff.

## 2. Clip a photonics simulation window

> Clip waveguide layer `67/20` in `TOP` of `chip.oas`. Use (260, 80) nm as the lower-left corner and (340, 150) nm as the upper-right. Check the grid before writing `window.oas`. Report the output cell, the actual bounds, and the area with units.

```sh
layouttk inventory chip.oas
layouttk clip chip.oas window.oas --top TOP --layer 67/20 --window=260,80,340,150
layouttk query bounds window.oas --cell WIN_1
layouttk query area window.oas --cell WIN_1
```

**What to check.** Each grid step in this file is 1 nm, so the command uses the requested numbers directly. The clip report maps the window to `WIN_1` and keeps the `TOP` coordinates. The clipped waveguide has bounds `[[260,100],[340,140]]` and covers 3,200 nm². Open `window.oas` in KLayout on layer `67/20` under `WIN_1` to see that rectangle.

## 3. Verify a delivery and locate a difference

> Compare both proposed deliveries, `delivery.oas` and `shifted.oas`, against `chip.oas`. Say whether each one passes. For a difference, name the affected cell and layer, and preserve the inputs for review.

First create the two candidates. The first copies the layout. The second moves the waveguide in `TOP` 10 nm to the right.

```sh
layouttk convert chip.oas delivery.oas
layouttk edit chip.oas shift.json shifted.oas
layouttk verify chip.oas delivery.oas --left-top TOP --right-top TOP
layouttk verify chip.oas shifted.oas --left-top TOP --right-top TOP
```

**How to read the reports.** The first comparison returns `status: equal` and exit code 0. The second returns `status: different` and exit code 1. `cell_differences` points to a placement change in `TOP` and `layer_differences` lists `67/20`. If the status is `error`, read the error and report that the comparison could not be completed.

With your own files, start by finding the filename, top cell, layer, and grid step. Run `layouttk clip --help` to check the coordinate order or `layouttk describe --json query bounds` to retrieve one command’s documentation.

## 4. Export a layered clip and change one local point

Use layouttk 0.10.0 or later for this exercise. Check `layouttk describe --json view svg` for `window`. Copy [vertex.json](../assets/vertex.json) and [edge.lyrdb](../assets/edge.lyrdb) into the practice folder.

> Save a drawing with the waveguide and label only. Locate the reported corner. Move the third point in WG 10 DBU right in a new OASIS copy. All placements of WG are in scope for this exercise.

```sh
layouttk view layers chip.oas ports.lyp --layer 67/20 --layer 67/21 --format json
layouttk view svg chip.oas port.svg --cell TOP --window=190,90,350,150 --lyp ports.lyp --format json
layouttk query markers chip.oas --lyrdb edge.lyrdb
layouttk query polygon chip.oas --cell WG --element 0
layouttk edit chip.oas vertex.json changed.oas
layouttk query polygon changed.oas --cell WG --element 0
```

Check `report.svg.layers`, `paths` and `labels`. The clip spans 160 by 60 DBU with a waveguide path and one label. Layer 20/0 is absent. The KLayout marker belongs to WG. Its local bounds are `[190,30,210,50]`. Use its padded `window` with WG if you need another clip. The field `referenced` is true. The third point changes from `[200,40]` to `[210,40]`. In the desktop app, select the polygon, press Q, change point 3 and save a copy. A pre-existing name or different point order requires a fresh review.

## 5. Edit the right guide only

Use layouttk 0.10.0 or later. Copy [pair.json](../assets/pair.json) and [instance.json](../assets/instance.json) into a new folder.

> Keep the left guide unchanged. Move the third vertex of the right guide by 10 DBU in X. Return the new cell name, both local coordinates and the path you used.

```sh
layouttk create pair.json pair.oas
layouttk query select pair.oas --cell TOP --source WG --kind polygon --layer 67/20 --window=590,90,820,150
layouttk query polygon pair.oas --cell WG --element 0
layouttk edit pair.oas instance.json separate.oas
layouttk query polygon separate.oas --cell WG --element 0
layouttk query polygon separate.oas --cell WG_U1 --element 0
```

The query should find exactly one path, `[["TOP",1,0],["WG",0,0]]`. Match it and the ordered points to the request before editing. In `separate.oas`, point 3 of WG stays at [200,40] and point 3 of WG_U1 moves to [210,40]. Only the right guide’s corner moves from [800,140] to [810,140] in TOP. In the desktop client click the right guide and choose **Q → Only here**. Query paths again after an edit.

## 6. Review selected layers without loading the others

Use the original `chip.oas` from the first step and layouttk 0.10.0 or later.

```sh
layouttk view scan chip.oas --format json
layouttk view svg chip.oas selected.svg --cell TOP --window=190,90,350,150 --layer 67/20 --layer 67/21 --read-layers --format json
```

Expect two cells, one reference, two stored shapes and one text across three pairs. The SVG contains one path on 67/20 and one label on 67/21. It excludes 20/0. In the desktop app use Ctrl/⌘+Shift+L, select both pairs, then Ctrl/⌘+J with the same bounds. To plan with MCP, call `layout_scan` and `layout_svg` with `read_layers=true`, `layers=[[67,20],[67,21]]` and `svg_window=[[190,90],[350,150]]`. Reject differing input hashes. Only a server launched with an output root can create a new SVG.

### From a local HTML selection

With layouttk 0.11.0 or later, run `layouttk view html chip.oas review.html --cell TOP`. Open it locally, enter `67/20 67/21` in the layer filter and press Enter. Press R and drag across the port. **Copy bounds** gives four DBU integers for the same desktop cell. **Copy MCP** gives two corners, visible pairs, the cell and, if text is hidden, `labels=false`. Confirm the approved input and its digest before adding `path` and calling `layout_svg`. To share only that region, export a new SVG. Hidden data stays in the HTML.

## 7. Open a 3D cross section

In the desktop app, open `chip.oas`, select 20/0 and 67/20 and press Cmd/Ctrl+4. In the native window choose X and enter 300 DBU. Both layers should remain visible across the cut. For a separate offline file use the following CLI workflow.

Check that `layouttk view 3d --help` is available in your build. Use the full practice file from step 1.

```sh
layouttk view 3d chip.oas chip.html --cell TOP --format json
```

Open the new HTML locally. Press **X**, select the X axis and move the cut to 300 DBU. Both layers cross this plane. The report under `report.view3d` should show layers 20/0 and 67/20, two placed shapes, 24 triangles and the window `[180,60,400,180]`. The label adds no volume. A null `stack` means the heights are illustrative. Use **PNG** for the current picture. The HTML download retains all original geometry.
