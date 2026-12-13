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
cp desktop/linux/{canvas,drawing,engine,smoke,viewer}.py desktop/linux/layouttk.png "$app/"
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

请保留解压目录的完整结构。在 Ubuntu 24.04 上进入此目录，执行上面的命令安装系统依赖并打开硅光示例。
使用 Ctrl+O 打开其他文件，Ctrl+0 显示整个单元，Ctrl+M 切换标尺，Ctrl+Shift+O 比较版图。

[English guide](https://layouttk.readthedocs.io/en/latest/desktop.html) · [中文手册](https://layouttk.readthedocs.io/en/latest/zh-CN/desktop.html) · [Engine limits](ENGINE.md#resource-bounds) · [Sample licenses](examples/README.md)
GUIDE
tar -C "$stage" -czf "$stage/$name.tar.gz" "$name"
mv "$stage/$name.tar.gz" "$out/"
echo "$out/$name.tar.gz"
