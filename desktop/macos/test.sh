#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
app=target/desktop/layouttk.app
test -x "$app/Contents/MacOS/layouttk" || bash desktop/macos/build.sh
codesign --verify --deep --strict "$app"
swiftc -swift-version 6 -warnings-as-errors -target "$(uname -m)-apple-macosx15.0" \
    desktop/macos/Sources/{Viewport,Engine,Workspace,Drawing,Precision,Workbench,Editing,CanvasAppearance}.swift desktop/macos/Tests/Smoke.swift \
    -o target/desktop/mac-smoke
target/desktop/mac-smoke
