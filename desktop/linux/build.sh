#!/usr/bin/env bash
# Build a relocatable GTK application for the running Linux architecture.
set -euo pipefail
cd "$(dirname "$0")/../.."
[[ "$(uname -s)" == Linux ]] || { echo 'Build the GTK bundle on Linux.' >&2; exit 1; }

cargo build --release --locked --manifest-path desktop/engine/Cargo.toml
name="layouttk-desktop-linux-$(uname -m)"
out="$PWD/target/desktop"
mkdir -p "$out"
stage=$(mktemp -d "$out/stage.XXXXXXXX")
trap 'rm -rf "$stage"' EXIT
app="$stage/$name"
mkdir -p "$app/examples/licenses"
install -m 755 "${CARGO_TARGET_DIR:-desktop/engine/target}/release/layouttk-engine" \
  desktop/linux/layouttk-viewer "$app/"
python3 desktop/examples/boolean_shapes.py --engine "$app/layouttk-engine" "$app/examples/booleans"
python3 desktop/examples/workbench.py --engine "$app/layouttk-engine" "$app/examples/workbench"
python3 desktop/examples/precision.py --engine "$app/layouttk-engine" "$app/examples/precision"
cp desktop/linux/{canvas,drawing,engine,inspector,overview,smoke,viewer,workflows}.py desktop/linux/layouttk.png "$app/"
cp LICENSE NOTICE THIRD-PARTY-LICENSES.txt "$app/"
cp -R licenses "$app/"
cp desktop/engine/README.md "$app/ENGINE.md"
cp tests/fixtures/public_layouts/{openebl-mzi.oas,sky130-inv.gds,README.md} "$app/examples/"
cp tests/fixtures/public_layouts/licenses/{SiEPIC-MIT,SKY130-Apache-2.0}.txt "$app/examples/licenses/"
cat > "$app/README.md" <<'GUIDE'
# layouttk for Linux

Keep the extracted directory together. The local Rust engine is included.
The viewer requires GTK 4.10+, PyGObject, Cairo and system Python 3.11+.
On Ubuntu 24.04 run the following commands from this directory.

```sh
sudo apt-get install python3-gi python3-gi-cairo python3-cairo gir1.2-gtk-4.0
./layouttk-viewer examples/openebl-mzi.oas
```

Ctrl+N creates an empty TOP cell at 1 nm per DBU. Set the layer, datatype, snap grid and path width in the sidebar. Select a drawing tool, then drag a rectangle or click vertices and press Return. For a Boolean exercise, open `examples/booleans/inputs.gds`, select one shape, Shift+click another and choose **Boolean**. Ctrl+S saves a copy to a new file. Explore the layouts in `examples/workbench/` with Marquee (Ctrl+7), Tools and the right Inspector (Ctrl+I).

请保留解压目录的完整结构。在 Ubuntu 24.04 上进入此目录，执行上面的命令安装系统依赖并打开硅光示例。
使用 Ctrl+O 打开其他文件，Ctrl+0 显示整个单元，Ctrl+M 切换标尺，Ctrl+Shift+O 比较版图。
Ctrl+N 新建 TOP 单元，每个 DBU 为 1 nm。侧栏可设置图层、数据类型、吸附网格与路径宽度。选择工具后拖出矩形，或逐点单击并按回车完成多边形和路径。
打开 `examples/booleans/inputs.gds` 练习布尔运算。先选图形 A，再按住 Shift 单击图形 B，选择 **Boolean**。按 Ctrl+S 另存到新文件。可在 `examples/workbench/` 中打开练习文件，试用框选（Ctrl+7）、Tools 菜单和右侧检查器（Ctrl+I）。

[English guide](https://layouttk.readthedocs.io/en/latest/desktop.html) · [中文手册](https://layouttk.readthedocs.io/en/latest/zh-CN/desktop.html) · [Engine limits](ENGINE.md#resource-bounds) · [Sample licenses](examples/README.md)
GUIDE
tar -C "$stage" -czf "$stage/$name.tar.gz" "$name"
mv "$stage/$name.tar.gz" "$out/"
echo "$out/$name.tar.gz"
