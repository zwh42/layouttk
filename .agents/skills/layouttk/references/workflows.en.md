# Work with layouts on an internal network

These examples work with layouttk 0.3.1 and later. The layout is synthetic, with dimensions and layer numbers chosen for practice. Copy the commands yourself or give the quoted task to an internal agent that can run local commands.

## Prepare the sample

1. Run `layouttk --version` to check that it starts.
2. Create a practice folder and copy [sample.json](../assets/sample.json) and [shift.json](../assets/shift.json) from the bundle’s `assets` folder into it.
3. Open a terminal in the practice folder. The first command creates `chip.oas`. The second opens it again and lists its cells and layers.

```sh
layouttk create sample.json chip.oas
layouttk inventory chip.oas
```

The inventory should show `TOP` in `top_cells`. It has shapes on `20/0` and `67/20`, with text on `67/21`. Each grid step, or DBU, is 1 nm. All three exercises start with this file. In KLayout, you can see how `TOP` places the `WG` child cell.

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
