# layouttk for Windows

The Windows viewer uses WPF with the system Fluent theme and a local
[layouttk-engine](../engine/) process. It opens GDSII and OASIS files read-only.
The viewer needs no Python installation, web server or network connection.

## Build and run

On Windows x64 install the .NET 10 SDK, Rust 1.95+ with the MSVC toolchain and
Visual Studio C++ build tools. Run PowerShell from the repository root.

```powershell
.\desktop\windows\build.ps1 -Run -Path tests\fixtures\public_layouts\openebl-mzi.oas
```

The script builds the Rust engine and publishes the self-contained app in
`target/windows`. Keep the whole directory together. Launch `Layouttk.exe`
with an optional layout path. The app looks for `layouttk-engine.exe` next to
itself or in the source tree's release build. For development, set
`LAYOUTTK_ENGINE` to a trusted absolute executable path to override this.
The example is the [SiEPIC openEBL interferometer](../../tests/fixtures/public_layouts/README.md).

## Inspect a layout

- Open with **Ctrl+O** or drop a file. Choose a cell in the tree and toggle
  layers. The initial view uses the first top cell.
- Drag to pan and use the wheel to zoom around the pointer. Click a shape
  for its source cell, element index, instance path and bounds. Dashed
  outlines stand for arrays. Zoom in before measuring individual features.
- With the viewport focused, use the arrow keys to pan, **+** and **−** to zoom,
  **F** to fit and **Enter** to select the center.
- Press **M** and choose two points for a straight-line distance. Press
  **Escape** to clear the ruler. Measurements are pointer estimates in DBU
  and physical units, independent of text presentation.
- **Compare** checks the selected cell and its descendants against a second
  file on a compatible grid. Use a listed difference to focus the canvas.
  **Preflight** checks encoding of the whole document in the selected target
  format. Both checks include hidden layers.

## Windows smoke test

This command starts WPF and checks document loading, rendering, layer hiding,
zoom, self-comparison and preflight. It exits with code 1 on failure.

```powershell
$app = Start-Process target/windows/Layouttk.exe -PassThru -Wait `
  -ArgumentList '--smoke-test', 'tests/fixtures/public_layouts/sky130-inv.gds'
if ($app.ExitCode -ne 0) { throw 'Viewer smoke test failed.' }
```
