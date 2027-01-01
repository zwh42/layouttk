#!/usr/bin/env bash
# Build a relocatable GTK application. Use --musl-x64 for the static x86-64 worker.
set -euo pipefail
cd "$(dirname "$0")/../.."
if [[ "${1:-}" == "--musl-x64" || "${1:-}" == "--musl-arm64" ]]; then
    arch=x86_64
    machine=x86-64
    if [[ "$1" == --musl-arm64 ]]; then arch=aarch64; machine='ARM aarch64|aarch64'; fi
    target="$arch-unknown-linux-musl"
    cargo build --release --locked --manifest-path desktop/engine/Cargo.toml --target "$target"
    binary="${CARGO_TARGET_DIR:-desktop/engine/target}/$target/release/layouttk-engine"
    file "$binary" | grep -E "ELF 64-bit.*($machine).*(statically linked|static-pie linked)"
    name="layouttk-desktop-linux-$arch"
else
    [[ "$(uname -s)" == Linux ]] || { echo 'Build on Linux or use --musl-x64.' >&2; exit 1; }
    cargo build --release --locked --manifest-path desktop/engine/Cargo.toml
    binary="${CARGO_TARGET_DIR:-desktop/engine/target}/release/layouttk-engine"
    name="layouttk-desktop-linux-$(uname -m)"
fi
out="$PWD/target/desktop"
mkdir -p "$out"
stage=$(mktemp -d "$out/stage.XXXXXXXX")
trap 'rm -rf "$stage"' EXIT
app="$stage/$name"
mkdir -p "$app/examples/licenses" "$app/artwork"
cp desktop/linux/{start,ui_text}.py desktop/zh-CN.json "$app/"
cp desktop/artwork/{inverter,photonic}.png brand/lockup-{light,dark}.png "$app/artwork/"
install -m 755 "$binary" \
  desktop/linux/layouttk-viewer "$app/"
cp desktop/linux/{canvas,delivery,drawing,engine,polygons,native3d,stack_gl,smoke,smoke_delivery,viewer}.py desktop/linux/layouttk.png "$app/"
cp LICENSE NOTICE THIRD-PARTY-LICENSES.txt "$app/"
cp -R licenses "$app/"
cp desktop/engine/README.md "$app/ENGINE.md"
cp tests/fixtures/public_layouts/{openebl-mzi.oas,sky130-inv.gds,README.md} "$app/examples/"
cp tests/fixtures/public_layouts/licenses/{SiEPIC-MIT,SKY130-Apache-2.0}.txt "$app/examples/licenses/"
cp docs/downloads/vertex/{change.lyrdb,CHANGES.txt} docs/downloads/splitter/ports.lyp "$app/examples/"
cp docs/en/layout-exchange.md "$app/layout-exchange.en.md"
cp docs/zh-CN/layout-exchange.md "$app/layout-exchange.zh-CN.md"
cat > "$app/README.md" <<'GUIDE'
# layouttk for Linux

Keep the extracted directory together. The local Rust engine is included.
The viewer requires GTK 4.10+, PyGObject, Cairo and system Python 3.11+.
On Ubuntu 24.04 run the following commands from this directory.

```sh
sudo apt-get install python3-gi python3-gi-cairo python3-cairo gir1.2-gtk-4.0
./layouttk-viewer examples/openebl-mzi.oas
```

Use **English / 中文** at startup or **Layout actions → Language** while reviewing a layout.
在启动页或 **版图操作 → 语言** 中切换简体中文和英文。

Ctrl+4 opens the visible layers in a native GTK OpenGL 3.3 view. Press X to cut. Heights are illustrative. Choose More → Export 3D HTML… to create a separate offline file.

按 Ctrl+4 在 GTK OpenGL 3.3 原生窗口中查看可见图层，按 X 剖切。默认层高仅作示意。选择“更多 → 导出 3D HTML…”另存离线网页。

For editing, choose **Inverter**, then press Q. P draws a polygon. Space cycles overlaps. Delete removes the selection. Ctrl+Z undoes. Ctrl+S opens Save layout copy. From a top cell, choose Only here to preserve other instances. All placements edits the shared definition. [Local guide](layout-exchange.en.md)

选 **反相器** 后按 Q 即可改点。P 逐点绘制，空格轮换重叠对象，Delete 删除。Ctrl+Z 撤销，Ctrl+S 另存。从顶层选中多边形后可选“仅此处”单独修改，也可选择“所有实例”修改共享定义。[中文操作与核验](layout-exchange.zh-CN.md)

Use Ctrl+J to enter exact DBU bounds. Use Ctrl+3 to draw a box and save the visible layers to a new SVG. The menu includes KLayout layer views (.lyp) and Save layout copy (Ctrl+Shift+E). A copy includes hidden layers. Select a text anchor before saving to edit that label across its instances.

请保留解压目录的完整结构。在 Ubuntu 24.04 上进入此目录，执行上面的命令安装系统依赖并打开硅光示例。
使用 Ctrl+O 打开其他文件，Ctrl+0 显示整个单元，Ctrl+M 切换标尺，Ctrl+Shift+O 比较版图。按 Ctrl+3 拖框导出可见层 SVG。按 Ctrl+J 输入精确 DBU 边界，可定位或导出。菜单可读写 KLayout 图层配置 (.lyp)。Ctrl+Shift+E 保存含隐藏层的全版图副本，事先选中文字锚点还可在副本中修改所有实例的该条文字。

[English guide](https://layouttk.readthedocs.io/en/latest/desktop.html) · [中文手册](https://layouttk.readthedocs.io/en/latest/zh-CN/desktop.html) · [Engine limits](ENGINE.md#resource-bounds) · [Sample licenses](examples/README.md)
GUIDE
COPYFILE_DISABLE=1 tar -C "$stage" -czf "$stage/$name.tar.gz" "$name"
mv "$stage/$name.tar.gz" "$out/"
echo "$out/$name.tar.gz"
