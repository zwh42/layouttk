# layouttk on Linux

This read-only desktop viewer uses GTK 4.10+, Cairo, Python 3.11+ and the local [Rust engine](../engine/README.md). The viewer uses system Python and never imports a layouttk wheel. From the repository root on Ubuntu 24.04, install the desktop dependencies, build the engine with Rust 1.95+ and launch the viewer.

```sh
sudo apt-get install python3-gi python3-gi-cairo python3-cairo gir1.2-gtk-4.0
cargo build --release --locked --manifest-path desktop/engine/Cargo.toml
desktop/linux/layouttk-viewer tests/fixtures/public_layouts/openebl-mzi.oas
```

The launcher also accepts no arguments. Drop a local file into the window or choose **Open Example** to inspect the [SiEPIC MZI](../../tests/fixtures/public_layouts/README.md). To use a different engine, set `LAYOUTTK_ENGINE` to its absolute path. The launcher looks next for `layouttk-engine` beside the scripts, then in the release build directory.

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

Use the separate `layouttk-desktop-linux-el8-x86_64.tar.gz` archive on RHEL 8
or a compatible desktop. Extract the directory and keep all files together.

```sh
sudo dnf install python3 python3-gobject python3-cairo gtk3
./layouttk-viewer examples/sky130-inv.gds
```

This package contains a static musl engine and a GTK 3 shell using the system
Python 3.6 bindings. No layouttk wheel, Rust installation or GTK 4 is needed
at runtime. Select a cell, toggle layers, drag to pan and scroll to zoom.
Fit, Check GDS, Check OASIS and Compare use the same engine protocol.
The compact shell omits GTK4's picking, ruler and interactive difference list.
To build, install the Rust x86_64-unknown-linux-musl target and musl-tools,
then run `bash desktop/linux/build-el8.sh` from the repository root.

EL8 兼容包内含静态 Rust 引擎，依赖系统 Python 3、GTK 3 和 Cairo。
解压后在包目录内执行上面的安装和启动命令。支持选择单元、分层显示、
拖拽平移、滚轮缩放、格式预检和比较报告。无标尺、拾取和差异跳转。
