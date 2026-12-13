#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
target=x86_64-unknown-linux-musl
cargo build --manifest-path desktop/engine/Cargo.toml --target "$target" --release --locked
binary="${CARGO_TARGET_DIR:-desktop/engine/target}/$target/release/layouttk-engine"
file "$binary" | grep -E 'ELF 64-bit.*x86-64.*(statically linked|static-pie linked)'
name=layouttk-desktop-linux-el8-x86_64
mkdir -p target/desktop
stage=$(mktemp -d target/desktop/el8.XXXXXXXX)
trap 'rm -rf "$stage"' EXIT
app="$stage/$name"
mkdir -p "$app/examples/licenses"
install -m755 "$binary" "$app/layouttk-engine"
install -m755 desktop/linux/el8.py "$app/layouttk-viewer"
cp desktop/linux/{engine,drawing}.py desktop/linux/layouttk.png LICENSE NOTICE THIRD-PARTY-LICENSES.txt "$app/"
sed -n '/^## Enterprise Linux 8/,$p' desktop/linux/README.md >"$app/README.md"
cp -R licenses "$app/"
cp desktop/engine/README.md "$app/ENGINE.md"
cp tests/fixtures/public_layouts/{openebl-mzi.oas,sky130-inv.gds,README.md} "$app/examples/"
cp tests/fixtures/public_layouts/licenses/{SiEPIC-MIT,SKY130-Apache-2.0}.txt "$app/examples/licenses/"
tar -czf "$stage/$name.tar.gz" -C "$stage" "$name"
mv "$stage/$name.tar.gz" target/desktop/
