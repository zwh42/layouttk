#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
test -x target/desktop/layouttk.app/Contents/Helpers/layouttk-engine || bash desktop/macos/build.sh
src=desktop/macos/Sources
swiftc -swift-version 6 -warnings-as-errors -target "$(uname -m)-apple-macosx15.0" \
    "$src"/{Viewport,Engine,Workspace,Drawing,Precision,Workbench,Editing,CanvasAppearance,LayoutCanvas,CanvasHandles,OverviewNavigator}.swift \
    desktop/macos/Tests/CanvasEvents.swift -o target/desktop/canvas-events
target/desktop/canvas-events
