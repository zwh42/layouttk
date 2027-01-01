#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
app="${LAYOUTTK_TEST_APP:-target/desktop/layouttk.app}"
test -x "$app/Contents/Helpers/layouttk-engine" || bash desktop/macos/build.sh
swiftc -swift-version 6 -warnings-as-errors -target "$(uname -m)-apple-macosx15.0" \
    desktop/macos/Sources/{Language,MetalStack,Native3D,Workspace,LayerReview,LayoutCanvas,Viewport,Engine,SaveLayoutCopy,Design,DesignGeometry,VertexEditor,PolygonPanel}.swift \
    desktop/macos/Tests/ClipGesture.swift -o target/desktop/clip-gesture
target/desktop/clip-gesture
