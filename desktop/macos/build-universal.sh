#!/bin/bash
# Requires Rust std for both Apple targets. Keep the ordinary native app untouched.
set -euo pipefail
cd "$(dirname "$0")/../.."
host="$(uname -m)"
case "$host" in
    arm64) arch=x86_64; target=x86_64-apple-darwin ;;
    x86_64) arch=arm64; target=aarch64-apple-darwin ;;
    *) echo "Unsupported host: $host" >&2; exit 1 ;;
esac
bash desktop/macos/build.sh
out="$PWD/target/desktop"
stage="$(mktemp -d "$out/universal.XXXXXXXX")"
trap 'rm -rf "$stage"' EXIT
native="$out/layouttk.app"
app="$stage/layouttk.app"
ditto "$native" "$app"
export MACOSX_DEPLOYMENT_TARGET=15.0
cargo build --release --locked --target "$target" --manifest-path desktop/engine/Cargo.toml
cargo build --release --locked --target "$target" --bin layouttk
swiftc -swift-version 6 -warnings-as-errors -target "$arch-apple-macosx15.0" -O \
    desktop/macos/Sources/*.swift -o "$stage/desktop"
merge_binary() {
    local relative="$1" other="$2"
    lipo -create "$native/Contents/$relative" "$other" -output "$app/Contents/$relative"
    lipo "$app/Contents/$relative" -verify_arch arm64
    lipo "$app/Contents/$relative" -verify_arch x86_64
    codesign --force --sign - "$app/Contents/$relative"
}
merge_binary MacOS/layouttk "$stage/desktop"
merge_binary Helpers/layouttk-engine "${CARGO_TARGET_DIR:-desktop/engine/target}/$target/release/layouttk-engine"
merge_binary Helpers/layouttk-create "${CARGO_TARGET_DIR:-target}/$target/release/layouttk"
codesign --force --sign - "$app"
codesign --verify --deep --strict "$app"
mkdir -p "$out/universal"
ditto "$app" "$out/universal/layouttk.app"
LAYOUTTK_TEST_APP="$out/universal/layouttk.app" bash desktop/macos/test.sh
