#!/bin/bash
# Package the verified app. The disk image and installer are not notarized.
set -euo pipefail
cd "$(dirname "$0")/../.."
app="${LAYOUTTK_TEST_APP:-$PWD/target/desktop/layouttk.app}"
out="${1:-$PWD/target/desktop}"
mkdir -p "$out"
codesign --verify --deep --strict "$app"
version=$(/usr/libexec/PlistBuddy -c 'Print LayouttkVersion' "$app/Contents/Info.plist")
arch="$(uname -m)"
if lipo "$app/Contents/MacOS/layouttk" -verify_arch arm64 && \
    lipo "$app/Contents/MacOS/layouttk" -verify_arch x86_64; then arch=universal; fi
name="layouttk-$version-macos-$arch"
stage="$(mktemp -d "$PWD/target/desktop/installer.XXXXXXXX")"
trap 'rm -rf "$stage"' EXIT
mkdir "$stage/disk"
ditto "$app" "$stage/disk/layouttk.app"
ln -s /Applications "$stage/disk/Applications"
cp docs/en/desktop.rst "$stage/disk/README.rst"
cp docs/zh-CN/desktop.rst "$stage/disk/README.zh-CN.rst"
mkdir -p "$stage/disk/examples/licenses"
cp tests/fixtures/public_layouts/{sky130-inv.gds,openebl-mzi.oas,README.md} "$stage/disk/examples/"
cp tests/fixtures/public_layouts/licenses/{SiEPIC-MIT,SKY130-Apache-2.0}.txt "$stage/disk/examples/licenses/"
cp docs/downloads/vertex/{change.lyrdb,CHANGES.txt} docs/downloads/splitter/ports.lyp "$stage/disk/examples/"
cp docs/en/layout-exchange.md "$stage/disk/layout-exchange.en.md"
cp docs/zh-CN/layout-exchange.md "$stage/disk/layout-exchange.zh-CN.md"
hdiutil create -quiet -volname "layouttk $version" -srcfolder "$stage/disk" \
    -format UDZO -fs HFS+ "$stage/$name.dmg"
hdiutil verify -quiet "$stage/$name.dmg"
pkgbuild --component "$app" --install-location /Applications \
    --identifier "$(/usr/libexec/PlistBuddy -c 'Print CFBundleIdentifier' "$app/Contents/Info.plist")" --version "$version" "$stage/$name.pkg"
pkgutil --payload-files "$stage/$name.pkg" | grep 'layouttk.app/Contents/MacOS/layouttk$'
mv "$stage/$name.dmg" "$stage/$name.pkg" "$out/"
