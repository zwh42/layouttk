# layouttk for Windows

The Windows viewer uses WPF with the system Fluent theme and a local
[layouttk-engine](../engine/) process. It keeps GDSII and OASIS originals unchanged and writes new files.
The viewer needs no Python installation, web server or network connection.

Choose **English / 中文** at the bottom right to switch between the system default, English and Simplified Chinese. The app saves the choice in `%LOCALAPPDATA%\layouttk\language`. The installer follows Windows' language. For automated UI runs, `LAYOUTTK_LANGUAGE=en`, `zh-CN` or `system` overrides the initial choice.

可在右下角切换简体中文、英文或跟随系统。切换时保留当前选择和未保存的修改，安装程序沿用 Windows 的语言。

In layouttk 0.13.0, **3D** (Ctrl+4) opens the current window and visible layers directly in WPF Viewport3D. WPF uses the available rendering tier. Mesh construction runs in the background and camera changes reuse frozen geometry. Press **X** to cut. To share the original visible geometry, choose **Export 3D HTML…** under More in the main window. [Controls and limits](../../docs/en/viewer-3d.md)

按 Ctrl+4 在原生窗口中查看当前可见图层，按 X 剖切。Windows 使用 WPF Viewport3D，后台生成网格，切换视角时复用。在主窗口选择**导出 3D HTML…** 可另存离线网页。[中文操作说明](../../docs/zh-CN/viewer-3d.md)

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
The samples include a SKY130 inverter and the [SiEPIC openEBL interferometer](../../tests/fixtures/public_layouts/README.md).

Press Ctrl+Shift+L for a stored layer count and read-only selection. Choose one or more numeric pairs before exporting a window with Ctrl+3 or Ctrl+J. A full open is required to edit or verify a file.

## Install and edit with layouttk 0.13.0

The per-user setup program installs the self-contained application under LocalAppData. Uninstall an existing copy of this version first, or extract the portable ZIP and run `Layouttk.exe`. The installer has no publisher signature. Remove the installer build using the Start menu or Windows Settings. The uninstaller deletes the packaged files. Save layouts in a separate folder. Use Python 3.11+ and NSIS 3 (with `makensis` on PATH) to package the output of the build above.

```powershell
python desktop/windows/package.py
python desktop/check_volume.py target/windows/layouttk-engine.exe
```

* Choose **Inverter** at startup or **More → Edit inverter example** and press Q. The current selection is the 65/20 polygon. Enter local DBU coordinates or exact µm where available. Space cycles overlapping picks. Delete removes the selection. From a true top cell, **Only here** separates the chosen occurrence for Q and Delete. **All placements** affects every instance, including hidden ones.
* Ctrl+N opens a new TOP at 1 nm/DBU. P draws corners on a layer pair. Hold Shift for horizontal or vertical edges. Return or double-click closes the polygon. Backspace steps back and Esc cancels. Ctrl+Z undoes and Ctrl+Shift+Z redoes.
* Search for layers by number, pair or name. Type `1/0 1/10 1/99` and press Enter to show just those layers. Clearing the search keeps their visibility.
* Ctrl+J opens Go to area. Enter the lower-left and upper-right in DBU or paste `--window=53000,121000,108000,151000` to zoom or export SVG precisely.
* Ctrl+3 then drag exports the visible layers to one SVG. Use a numeric KLayout .lyp for colors, names and visibility. Load markers in the inspector to navigate a .lyrdb report. Ctrl+S saves a new layout copy with all cells and layers. Select a text anchor to rename its string in the copy.

在启动页选择 **反相器**，按 Q 修改顶点。P 逐点绘制，空格轮换重叠对象，Delete 删除。Ctrl+3 框选可见图层导出 SVG，Ctrl+S 另存全版图副本。[中英文示例与核验](../../docs/zh-CN/layout-exchange.md) · [Walkthrough](../../docs/en/layout-exchange.md)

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
  **Check** tests encoding of the whole document in the selected target
  format. Both checks include hidden layers.

## Windows smoke test

This command starts WPF and checks document loading, rendering, layer hiding,
zoom, self-comparison and preflight. It exits with code 1 on failure.

```powershell
$app = Start-Process target/windows/Layouttk.exe -PassThru -Wait `
  -ArgumentList '--smoke-test', 'tests/fixtures/public_layouts/sky130-inv.gds'
if ($app.ExitCode -ne 0) { throw 'Viewer smoke test failed.' }
```

For bilingual rendering checks, set `LAYOUTTK_UI_CAPTURE` to a fresh empty
directory before launching the smoke test. Inspect both languages for the
start screen, document, SVG window and coordinate grid. Use a different
directory per run. The test checks the X and Y column headers and widths,
then writes PNG files without replacing existing files. Use public examples
only when sharing these captures. Normal launches do not capture the UI.
