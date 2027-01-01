# layouttk on Linux

This desktop client uses GTK 4.10+, Cairo, Python 3.11+ and the local [Rust engine](../engine/README.md). The viewer uses system Python and never imports a layouttk wheel. From the repository root on Ubuntu 24.04, install the desktop dependencies, build the engine with Rust 1.95+ and launch the viewer.

```sh
sudo apt-get install python3-gi python3-gi-cairo python3-cairo gir1.2-gtk-4.0
cargo build --release --locked --manifest-path desktop/engine/Cargo.toml
desktop/linux/layouttk-viewer tests/fixtures/public_layouts/openebl-mzi.oas
```

On minimal Ubuntu systems, install `fonts-noto-cjk` if Chinese labels appear as squares. The GTK 4 toolbar uses native text buttons so it works without an SVG icon loader.

The launcher also accepts no arguments. Drop a local file into the window or choose **Mach–Zehnder interferometer** to inspect the [SiEPIC MZI](../../tests/fixtures/public_layouts/README.md). To use a different engine, set `LAYOUTTK_ENGINE` to its absolute path. The launcher looks next for `layouttk-engine` beside the scripts, then in the release build directory.

Choose **English / 中文** at startup. With a file open, use **More → Language** on GTK 4 or the bottom-right language menu on GTK 3. The shells share `$XDG_CONFIG_HOME/layouttk/language` (default `~/.config/layouttk/language`). Set `LAYOUTTK_LANGUAGE=en`, `zh-CN` or `system` to override the initial choice for a launch.

启动页可切换简体中文和英文。如果 Ubuntu 上中文显示为方框，请安装 `fonts-noto-cjk`，再重新打开应用。打开文件后，GTK 4 使用右上角 **更多 → 语言**，GTK 3 使用右下角菜单。

| Task | Interaction |
| --- | --- |
| Open or compare a file | Ctrl+O or Ctrl+Shift+O |
| Browse definitions | Expand the cell tree. Ctrl+F searches all names. Press Enter for the first match. |
| Show or hide layers | Use the layer checkboxes or All and None. Ctrl+B toggles the sidebar. |
| Pan or zoom | Drag, use the arrow keys, or scroll over the desired point. Ctrl++ and Ctrl+− zoom around the center. Ctrl+0 fits the selected cell. |
| Inspect an object | Click a contour or label anchor. The status line shows the instance path, zero-based source record and local bounds. Hover over long text for the full value. |
| Measure | Ctrl+M toggles the ruler. Click two grid points. Escape clears the readout. |
| Preflight a file | In the header menu choose Check GDSII export or Check OASIS export. The check covers the whole file. |

Preview labels may be shortened or suppressed to avoid overlap. Dashed outlines represent dense arrays. Zoom in to inspect individual instances. Measurements report cursor positions rounded to integer DBU. The engine compares the selected cell across all layers, including hidden layers, on a compatible physical grid. The geometry and stored-record results are independent. When locations are available, select a difference and choose **Show difference**. See the [engine limits](../engine/README.md#resource-bounds) before opening large files.

Press Ctrl+Shift+L for a stored layer count and read-only selection. Choose one or more numeric pairs before exporting a window with Ctrl+3 or Ctrl+J. A full open is required to edit or verify a file.

In layouttk 0.13.0, **3D** (Ctrl+4) opens the current window and visible layers directly in Gtk.GLArea. The 3D view uses desktop OpenGL 3.3 and GTK’s libepoxy. Mesa software rendering is supported. Without a suitable context the 2D app and offline export remain available. Press **X** to cut. To share the original visible geometry, choose **Export 3D HTML…** under More (GTK 4) or File (GTK 3) in the main window. [Controls and limits](../../docs/en/viewer-3d.md)

按 Ctrl+4 在原生窗口中查看当前可见图层，按 X 剖切。Linux 使用 GTK GLArea 和 OpenGL 3.3。驱动不可用时仍可查看二维版图和导出网页。在主窗口选择**导出 3D HTML…** 可另存离线网页。[中文操作说明](../../docs/zh-CN/viewer-3d.md)

## Edit and deliver from layouttk 0.13.0

| Task | Interaction |
| --- | --- |
| New file | Ctrl+N starts a blank TOP at 1 nm/DBU. The first drawing layer is 1/0. |
| Inspect and edit | Choose **Inverter** to select the active polygon. For a manual selection, click and press Space to cycle. Press Q to inspect or change local coordinates. From a top cell, Q and Delete offer **Only here** for a placed polygon. Choose **All placements** to edit the original definition. |
| Draw | Press P, check the layer pair and click corners. Shift constrains axes. Enter or double-click closes the polygon. Esc cancels. |
| Undo or redo | Ctrl+Z or Ctrl+Shift+Z |
| Save | Ctrl+S opens Save layout copy for all cells, including hidden layers. Check shared instances. Text edits apply only to the exported copy. |
| Select layers | Type `1/0 1/10 1/99` in the layer search, then press Enter. Clear the search to see all rows without changing visibility. |
| Go to an area | Ctrl+J accepts integer DBU for the lower-left and upper-right. Paste `--window=53000,121000,108000,151000` to zoom or export exactly. |
| Draw a clip | Ctrl+3 then drag. The new SVG contains all visible layers. Use the menu to include labels, change the background or save and load a numeric KLayout .lyp. |
| Review a report | Open the matching layout. Load a KLayout .lyrdb and select a marker to fit the reported cell and window. |

The [inverter and splitter walkthrough](../../docs/en/layout-exchange.md) includes expected counts and independent checks. On GTK 3 use the labeled toolbar controls.

打开 **反相器** 后按 Q 修改选中多边形的局部坐标，P 逐点绘制，Delete 删除。在顶层选中真实轮廓，保留 **仅此处** 即可只改选中位置。Ctrl+S 另存完整副本，Ctrl+3 框出可见层 SVG，Ctrl+J 输入精确窗口坐标。[中文操作说明](../../docs/zh-CN/layout-exchange.md)

## Portable archives and native packages

The installer builder uses nFPM on PATH, Python 3.11+ and Rust musl targets. From the root, run the x86_64 builds below. Include the arm64 step and flag only with an ARM cross-linker or a configured Rust linker. The standalone archives are sufficient on machines with the corresponding GTK dependencies.

```sh
bash desktop/linux/build.sh --musl-x64
bash desktop/linux/build-el8.sh
python desktop/linux/package.py --preview
# Optional Ubuntu arm64 build
bash desktop/linux/build.sh --musl-arm64
python desktop/linux/package.py --preview --arm64
```

Run `sudo apt install ./FILE.deb` or `sudo dnf install ./FILE.rpm` with the exact package path. Start `layouttk-viewer` or use the applications menu. The package name is `layouttk-desktop`. Remove with `sudo apt remove layouttk-desktop` or `sudo dnf remove layouttk-desktop`. Keep your designs in your own folders.

## Smoke tests

With the dependencies above and the release engine in place, run both formats on a virtual display. A successful check prints `GTK smoke passed` and exits with code 0.

```sh
sudo apt-get install xvfb xauth dbus-x11
for file in sky130-inv.gds openebl-mzi.oas; do
  GSK_RENDERER=cairo xvfb-run -a dbus-run-session -- desktop/linux/layouttk-viewer \
    --smoke-test "tests/fixtures/public_layouts/$file"
done
```

## Enterprise Linux 8 x86_64 (GTK 3)

Use Ctrl+4 for native 3D (OpenGL 3.3 with libepoxy) and X for a cut. Heights are illustrative. File → Export 3D HTML… creates a separate offline file.

按 Ctrl+4 打开原生 3D 视图（OpenGL 3.3 和 libepoxy），按 X 剖切。默认层高仅作示意。选择“文件 → 导出 3D HTML…”另存离线网页。

Use the separate `layouttk-desktop-linux-el8-x86_64.tar.gz` archive on RHEL 8
or a compatible desktop. Extract the directory and keep all files together.

```sh
sudo dnf install python3 python3-gobject python3-cairo gtk3 librsvg2
./layouttk-viewer examples/sky130-inv.gds
```

This package contains a static musl engine and a GTK 3 shell using the system
Python 3.6 bindings. No layouttk wheel, Rust installation or GTK 4 is needed
at runtime. Select a cell, toggle layers, drag to pan and scroll to zoom.
Fit, Check GDS, Check OASIS and Compare use the same engine protocol.
The **File** and **Maintenance** menus group saving, checks, comparison and report loading. Choose **English / 中文** at the bottom right to change the interface language.

The compact shell includes picking, polygon editing, report navigation and SVG export. Ctrl+J accepts exact DBU bounds. From a top cell, Q and Delete can isolate one placement. All placements changes the shared definition. Use GTK 4 for a ruler and interactive comparison bookmarks.
To build, install the Rust x86_64-unknown-linux-musl target and musl-tools,
then run `bash desktop/linux/build-el8.sh` from the repository root.

EL8 兼容包内含静态 Rust 引擎，依赖系统 Python 3、GTK 3 和 Cairo。
解压后在包目录内执行上面的安装和启动命令。支持选择单元、分层显示、
拖拽平移、滚轮缩放、格式预检和比较报告。可点选、改点、加载标记、另存和框选 SVG。按 Ctrl+J 可输入精确的 DBU 窗口。按 Q 或 Delete 后选 Only here 可以只改当前放置。标尺和交互比较跳转需使用 GTK 4。
