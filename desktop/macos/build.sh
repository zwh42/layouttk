#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
export MACOSX_DEPLOYMENT_TARGET=15.0
out="$PWD/target/desktop"
app="$out/layouttk.app"
contents="$app/Contents"
resources="$contents/Resources"
mkdir -p "$resources" "$contents/MacOS" "$contents/Helpers"
cargo build --manifest-path desktop/engine/Cargo.toml --release --locked
cp "${CARGO_TARGET_DIR:-desktop/engine/target}/release/layouttk-engine" "$contents/Helpers/"
cargo build --release --locked --bin layouttk
cp "${CARGO_TARGET_DIR:-target}/release/layouttk" "$contents/Helpers/layouttk-create"
version=$(awk -F '"' '/^version = / {print $2; exit}' Cargo.toml)
# Keep the SemVer suffix in a separate field. Finder requires three numbers.
sed -e "s/VERSION_PLACEHOLDER/${version%%[-+]*}/g" -e "s/SEMVER_PLACEHOLDER/$version/g" \
    desktop/macos/Resources/Info.plist > "$contents/Info.plist"
plutil -lint "$contents/Info.plist"
plutil -lint desktop/macos/Resources/zh-Hans.lproj/Localizable.strings
plutil -lint desktop/macos/Resources/en.lproj/Localizable.strings
cp -R desktop/macos/Resources/{en,zh-Hans}.lproj "$resources/"
# Precompile when Xcode's optional Metal toolchain is available. Other build
# hosts ship the same source for the system Metal compiler on first use.
cp desktop/macos/Resources/Layout3D.metal "$resources/"
if xcrun -sdk macosx metal --version >/dev/null 2>&1; then
    xcrun -sdk macosx metal -mmacosx-version-min=15.0 -c "$resources/Layout3D.metal" -o "$out/Layout3D.air"
    xcrun -sdk macosx metallib "$out/Layout3D.air" -o "$resources/Layout3D.metallib"
else
    rm -f "$resources/Layout3D.metallib"
fi
cp brand/{mark-light,lockup-light,lockup-dark}.png desktop/artwork/{photonic,inverter}.png "$resources/"
cp tests/fixtures/public_layouts/openebl-mzi.oas tests/fixtures/public_layouts/licenses/SiEPIC-MIT.txt "$resources/"
cp tests/fixtures/public_layouts/sky130-inv.gds tests/fixtures/public_layouts/licenses/SKY130-Apache-2.0.txt "$resources/"
cp docs/downloads/vertex/{change.lyrdb,CHANGES.txt} docs/downloads/splitter/ports.lyp "$resources/"
cp docs/en/layout-exchange.md "$resources/"
cp docs/zh-CN/layout-exchange.md "$resources/layout-exchange.zh-CN.md"
cp LICENSE NOTICE THIRD-PARTY-LICENSES.txt "$resources/"
cp -R licenses "$resources/"
swift desktop/macos/Icon.swift "$out/layouttk.iconset"
iconutil -c icns "$out/layouttk.iconset" -o "$resources/layouttk.icns"
swiftc -swift-version 6 -warnings-as-errors -target "$(uname -m)-apple-macosx15.0" -O \
    desktop/macos/Sources/*.swift -o "$contents/MacOS/layouttk"
codesign --force --sign - "$contents/Helpers/layouttk-engine"
codesign --force --sign - "$contents/Helpers/layouttk-create"
codesign --force --sign - "$app"
codesign --verify --deep --strict "$app"
echo "$app"
