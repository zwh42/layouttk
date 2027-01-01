import AppKit
import Metal
import SwiftUI

/// Exercise the real NSView off screen. Replace the save panel and keep the 3D window off screen.
@main struct ClipGesture {
    @MainActor static func main() async throws {
        _ = NSApplication.shared
        let root = URL(fileURLWithPath: FileManager.default.currentDirectoryPath)
        let app = ProcessInfo.processInfo.environment["LAYOUTTK_TEST_APP"] ?? "target/desktop/layouttk.app"
        let binary = URL(fileURLWithPath: app).appendingPathComponent("Contents/Helpers/layouttk-engine")
        let engine = try Engine(binary: binary)
        let source = root.appendingPathComponent("tests/fixtures/public_layouts/openebl-mzi.oas")
        let meta = try await engine.open(source)
        precondition(meta.dbuPm == 1000)
        for pm in [1, 250, 1000, 5000, Int(UInt32.max)] {
            let units = Microns(pm: pm)
            for dbu in [Int.min, Int.max, -1000000, -1, 0, 1, 123456789] {
                precondition(units.parse(units.format(dbu)) == dbu)
            }
        }
        let units = Microns(pm: 5000)
        precondition(units.parse("-.025") == -5 && units.parse("+.1") == 20)
        for invalid in ["-", ".", "1.0000001", "0.001", "1e3", "2.3.2", "2mm", "1_000"] {
            precondition(units.parse(invalid) == nil)
        }
        let model = Workspace()
        model.metadata = meta
        model.file = source
        model.cell = meta.topCells[0]
        for (index, layer) in meta.layers.enumerated() {
            model.colors[layer.id] = Ink.layer(index)
            model.layerOrder[layer.id] = index
        }
        model.visible = [[1, 0], [1, 10], [1, 99]]
        let size = CGSize(width: 1152, height: 640)
        let view = Viewport(anchor: [80500, 136000], dbuPerPoint: 62.5, size: size)
        model.viewport = view
        let exact = Viewport.parseArea("53000,121000,108000,151000")!
        model.zoomToArea(exact)
        precondition(model.viewport.world(CGPoint(x: 576, y: 320)) == [80500, 136000])
        precondition(model.viewport.window[0] < exact[0] && model.viewport.window[3] > exact[3])
        model.viewport = view
        model.scene = try await engine.frame(cell: model.cell, window: view.window,
                                              layers: Array(model.visible), scale: view.dbuPerPoint)
        let picker = Bindable(model).projectedValue.toolbarTool
        model.loading = "Checking"
        picker.wrappedValue = .svg
        precondition(model.tool == .inspect)
        model.loading = nil
        picker.wrappedValue = .svg
        precondition(model.tool == .svg && picker.wrappedValue == .svg)
        var clips = [[Int]]()
        let canvas = DrawingView(model) { clips.append($0) }
        let window = NSWindow(contentRect: CGRect(origin: .zero, size: size), styleMask: .borderless,
                              backing: .buffered, defer: false)
        window.contentView = canvas
        func refresh() {
            canvas.refresh(version: 1, viewport: model.viewport, visible: model.visible, labels: true,
                           grid: true, tool: model.tool, measurement: nil, selection: nil,
                           highlight: nil, cell: model.cell)
        }
        func event(_ type: NSEvent.EventType, _ p: CGPoint) -> NSEvent {
            NSEvent.mouseEvent(with: type, location: p, modifierFlags: [], timestamp: 0,
                               windowNumber: window.windowNumber, context: nil, eventNumber: 1,
                               clickCount: 1, pressure: 1)!
        }
        let lo = view.screen([53000, 121000]), hi = view.screen([108000, 151000])
        refresh()
        canvas.mouseDown(with: event(.leftMouseDown, hi))
        canvas.mouseDragged(with: event(.leftMouseDragged, lo))
        let image = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int(size.width),
                                     pixelsHigh: Int(size.height), bitsPerSample: 8, samplesPerPixel: 4,
                                     hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
                                     bytesPerRow: 0, bitsPerPixel: 0)!
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: image)
        canvas.draw(canvas.bounds)
        NSGraphicsContext.restoreGraphicsState()
        let directory = root.appendingPathComponent("target/desktop")
        try image.representation(using: .png, properties: [:])!.write(to: directory.appendingPathComponent("drag.png"))
        canvas.mouseUp(with: event(.leftMouseUp, lo))
        precondition(clips == [[53000, 121000, 108000, 151000]] && model.viewport == view)
        canvas.mouseDown(with: event(.leftMouseDown, lo))
        canvas.mouseUp(with: event(.leftMouseUp, lo))
        canvas.mouseDown(with: event(.leftMouseDown, lo))
        canvas.mouseDragged(with: event(.leftMouseDragged, hi))
        model.tool = .inspect
        refresh()
        canvas.mouseUp(with: event(.leftMouseUp, hi))
        precondition(clips.count == 1)
        let file = directory.appendingPathComponent(UUID().uuidString + ".svg")
        defer { try? FileManager.default.removeItem(at: file) }
        let clip = try await engine.exportSVG(to: file, cell: model.cell, window: clips[0],
                                               layers: Array(model.visible), labels: true, transparent: false)
        precondition(clip.window == clips[0] && Set(clip.layers) == model.visible && clip.paths > 0)
        print("AppKit drag, overlay and cancellation passed · \(clip.paths) paths · \(clip.labels) labels")

        let scan = try await engine.scanLayers(source)
        precondition(scan.cells == 20 && scan.layers.count == 8 && scan.layers[1].texts == 35)
        let choice = LayerChoice(scan: scan, file: source.lastPathComponent)
        let selector = NSHostingView(rootView: LayerReview(choice: choice))
        let reviewPanel = NSWindow(contentRect: .init(origin: .zero, size: selector.fittingSize),
                             styleMask: .borderless, backing: .buffered, defer: false)
        reviewPanel.contentView = selector
        selector.layoutSubtreeIfNeeded()
        precondition(!choice.canOpen && choice.matches.count == 8)
        choice.query = "1/10"
        choice.addMatches()
        choice.query = "1/0，1/99"
        choice.addMatches()
        choice.query = "404"
        precondition(!choice.canSelectAll && choice.canOpen && Set(choice.layers) == model.visible)
        choice.query = "1"
        precondition(choice.matches.count == 3)
        let partial = try await engine.openLayers(source, layers: choice.layers, stamp: scan.stamp)
        precondition(partial.readOnly == true && partial.layers.count == 3 && partial.cells.count == 20)
        let selected = directory.appendingPathComponent(UUID().uuidString + ".svg")
        defer { try? FileManager.default.removeItem(at: selected) }
        _ = try await engine.exportSVG(to: selected, cell: model.cell, window: clips[0],
                                       layers: choice.layers, labels: true, transparent: false)
        let exactFile = try Data(contentsOf: file), filtered = try Data(contentsOf: selected)
        precondition(exactFile == filtered)
        model.metadata = partial
        picker.wrappedValue = .polygon
        precondition(picker.wrappedValue == .inspect)
        model.beginCopy()
        precondition(model.readOnly && model.tool == .inspect && model.delivery == nil)
        print("Selected layers · \(scan.layers.count) pairs · read-only SVG matches the full file")

        // Use a real worker and event handlers, including the current selection.
        let editor = Workspace()
        let drawing = DrawingView(editor)
        window.contentView = drawing
        window.makeFirstResponder(drawing)
        editor.resize(size)
        let resources = URL(fileURLWithPath: app).appendingPathComponent("Contents/Resources")
        editor.open(resources.appendingPathComponent("sky130-inv.gds"), using: binary, selectElement: 13)
        func ready(_ predicate: () -> Bool) async throws {
            for _ in 0..<800 {
                try await Task.sleep(for: .milliseconds(10))
                if let error = editor.error ?? editor.edits.issue { throw EngineError(message: error) }
                if editor.loading == nil && predicate() { return }
            }
            throw EngineError(message: "No reply from the polygon editor")
        }
        func key(_ value: String, code: UInt16, flags: NSEvent.ModifierFlags = []) {
            let event = NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: flags, timestamp: 0,
                                         windowNumber: window.windowNumber, context: nil, characters: value,
                                         charactersIgnoringModifiers: value, isARepeat: false, keyCode: code)!
            if !drawing.performKeyEquivalent(with: event) { drawing.keyDown(with: event) }
        }
        func click(_ p: CGPoint) {
            drawing.mouseDown(with: event(.leftMouseDown, p))
            drawing.mouseUp(with: event(.leftMouseUp, p))
        }
        try await ready { editor.selection?.element == 13 }
        precondition(editor.selection?.layer == [65, 20])
        var preview: Mesh3D?
        let originalLayers = editor.visible
        editor.visible = [[65, 20]]
        editor.view3D { preview = $0 }
        try await ready { preview != nil }
        let mesh = preview!
        precondition(mesh.layers.map(\.pair) == [[65, 20]] && mesh.window == editor.viewport.window)
        precondition(mesh.bytes?.count == mesh.byteLength && mesh.triangles > 0)
        editor.visible = originalLayers
        if MTLCreateSystemDefaultDevice() != nil {
            let gpu = try StackGPU(resources: resources)
            let viewer = try View3D(mesh, gpu: gpu)
            viewer.window.contentView?.layoutSubtreeIfNeeded()
            let state = viewer.state, canvas = state.canvas
            let buffer = canvas.geometry
            precondition(canvas.isPaused && canvas.enableSetNeedsDisplay)
            state.changeHeight(0, bottom: "-6", thickness: "-1")
            precondition(state.issue != nil && !state.edited)
            state.changeHeight(0, bottom: "-6", thickness: "20")
            precondition(state.issue == nil && state.edited && state.options.layers[0].bottom == -6)
            state.options.layers[0].visible = false
            precondition(canvas.placement.opaque.isEmpty && canvas.placement.transparent.isEmpty)
            state.show(only: 0)
            state.options.layers[0].opacity = 0.4
            precondition(canvas.placement.transparent.count == 1)
            state.reset()
            canvas.camera.preset(.top, size: canvas.options.size)
            let point = mesh.bytes!.withUnsafeBytes { bytes -> CGPoint in
                let xy = bytes.bindMemory(to: Float.self)
                let n = mesh.layers[0].boxes == 0 ? 3 : 2
                var center = SIMD2<Float>.zero
                for i in 0..<n { center += SIMD2(xy[2*i], xy[2*i+1]) / Float(n) }
                let lens = StackProjection(canvas.options, depth: canvas.placement.depth,
                                           camera: canvas.camera, size: canvas.bounds.size)
                return CGPoint(x: Double(1+(center.x-lens.center.x)*lens.right.x) * canvas.bounds.width/2,
                               y: Double(1+(center.y-lens.center.y)*lens.up.y) * canvas.bounds.height/2)
            }
            precondition(canvas.bounds.width > 50 && canvas.bounds.contains(point))
            state.selected = nil
            canvas.identify(at: point)
            try await ready { state.selected == 0 }
            state.sectionAxis = 2
            precondition(canvas.options.axis == 2 && canvas.options.flip)
            state.options.slice = 0.25
            state.sectionAxis = 1
            precondition(canvas.options.axis == 1 && !canvas.options.flip && canvas.options.slice == 0.5)
            state.options.slice = 0
            canvas.identify(at: point)
            try await ready { state.selected == nil }
            state.options.flip = true
            canvas.identify(at: point)
            try await ready { state.selected == 0 }
            canvas.camera.orbit(dx: 2, dy: 3)
            canvas.camera.zoom(by: 1.2, around: .zero)
            precondition(canvas.geometry === buffer && canvas.camera.zoom == 1.2)
            viewer.window.close()

            // A cut coincident with the front wall of a triangular prism
            // must leave no selectable wall on the discarded side.
            let layer = MeshLayer(pair: [10, 0], name: "metal1", color: "#00ff00", shapes: 1,
                                  boxes: 0, caps: 1, edges: 3, bottomNm: 0, thicknessNm: 10, opacity: 1)
            let points: [Float] = [0,0, 1,0, 0.5,1,  0,0, 1,0,  1,0, 0.5,1,  0.5,1, 0,0]
            let bytes = points.withUnsafeBytes { Data($0) }
            let prism = Mesh3D(encoding: "xy-f32le-v1", cell: "TRIANGLE", window: [0,0,100,100], dbuNm: 1,
                               explicitHeights: true, shapes: 1, vertices: 3, triangles: 8,
                               byteLength: bytes.count, layers: [layer], bytes: bytes)
            let edge = try StackSession(prism, gpu: gpu)
            edge.query = "1"
            precondition(edge.rows.isEmpty)
            edge.query = "METAL"
            precondition(edge.rows == [0])
            edge.canvas.frame = CGRect(x: 0, y: 0, width: 400, height: 300)
            edge.canvas.camera.preset(.front, size: edge.options.size)
            let center = CGPoint(x: 200, y: 150)
            edge.selected = nil
            edge.canvas.identify(at: center)
            try await ready { edge.selected == 0 }
            edge.options.axis = 2
            edge.options.slice = 0
            edge.canvas.identify(at: center)
            try await ready { edge.selected == nil }
            edge.options.flip = true
            edge.canvas.identify(at: center)
            try await ready { edge.selected == 0 }
            print("Metal · offscreen window, GPU picking, section, height, visibility and buffer reuse passed")
        } else {
            print("No Metal adapter. 3D protocol verified, GPU tests skipped.")
        }
        key("q", code: 12)
        try await ready { editor.edits.properties != nil }
        precondition(editor.edits.properties?.points[2] == [1010, 2485])
        editor.edits.properties = nil
        editor.open(source, using: binary)
        try await ready { editor.cell == "EBeam_LukasChrostowski_MZI" && !editor.scene.items.isEmpty }
        key("p", code: 35)
        precondition(editor.tool == .polygon)
        editor.edits.layer = [100, 7]
        let corners = [CGPoint(x: 370, y: 212), CGPoint(x: 632, y: 212),
                       CGPoint(x: 622, y: 364), CGPoint(x: 450, y: 412)]
        for p in corners { click(p) }
        let vertices = editor.edits.points
        precondition(vertices.count == 4)
        key("\r", code: 36)
        try await ready { editor.edits.modified && editor.selection?.layer == [100, 7] }
        editor.setLayers([[100, 7]])
        try await ready { editor.scene.items.count == 1 }
        drawing.refresh(version: editor.frameVersion, viewport: editor.viewport, visible: editor.visible,
                        labels: true, grid: true, tool: editor.tool, measurement: nil,
                        selection: nil, highlight: nil, cell: editor.cell)
        editor.clearSelection()
        click(CGPoint(x: 501, y: 300))
        precondition(editor.selection?.kind == "polygon")
        key("q", code: 12)
        try await ready { editor.edits.properties != nil }
        let properties = editor.edits.properties!
        precondition(properties.points == vertices && !properties.shared)
        let panel = NSHostingView(rootView: PolygonPanel(model: editor, info: properties))
        let sheet = NSWindow(contentRect: .init(x: 0, y: 0, width: 680, height: 455), styleMask: .borderless,
                             backing: .buffered, defer: false)
        sheet.contentView = panel
        sheet.appearance = NSAppearance(named: .aqua)
        panel.wantsLayer = true
        try await Task.sleep(for: .milliseconds(100))
        panel.layoutSubtreeIfNeeded()
        sheet.displayIfNeeded()
        guard let bitmap = panel.bitmapImageRepForCachingDisplay(in: panel.bounds) else {
            throw EngineError(message: "Unable to render the coordinate table")
        }
        panel.cacheDisplay(in: panel.bounds, to: bitmap)
        if let layer = panel.layer, let cg = NSGraphicsContext(bitmapImageRep: bitmap)?.cgContext {
            cg.setFillColor(NSColor.windowBackgroundColor.cgColor)
            cg.fill(panel.bounds)
            if panel.isFlipped {
                cg.translateBy(x: 0, y: panel.bounds.height)
                cg.scaleBy(x: 1, y: -1)
            }
            layer.render(in: cg)
        }
        try bitmap.representation(using: .png, properties: [:])!.write(to: directory.appendingPathComponent("vertices.png"))
        var replacement = vertices
        replacement[2][0] += 135
        func textFields(_ view: NSView) -> [NSTextField] {
            if let text = view as? NSTextField, text.isEditable { return [text] }
            return view.subviews.flatMap { textFields($0) }
        }
        let fields = textFields(panel)
        guard fields.count == vertices.count * 2,
              let field = fields.first(where: { $0.stringValue == String(vertices[2][0]) }),
              sheet.makeFirstResponder(field), let edit = field.currentEditor() as? NSTextView else {
            throw EngineError(message: "Cannot focus vertex 3 in the coordinate table")
        }
        edit.selectAll(nil)
        edit.insertText(String(replacement[2][0]), replacementRange: edit.selectedRange())
        try await Task.sleep(for: .milliseconds(100))
        sheet.makeFirstResponder(nil)
        precondition(field.stringValue == String(replacement[2][0]))
        let enter = NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: [], timestamp: 0,
                                     windowNumber: sheet.windowNumber, context: nil, characters: "\r",
                                     charactersIgnoringModifiers: "\r", isARepeat: false, keyCode: 36)!
        precondition(sheet.performKeyEquivalent(with: enter))
        try await ready { editor.edits.revision == 2 && editor.selection?.points == replacement }
        key("\u{7F}", code: 51)
        try await ready { editor.edits.revision == 3 && editor.layerOrder[[100, 7]] == nil }
        key("z", code: 6, flags: .command)
        try await ready { editor.edits.revision == 4 && editor.selection?.points == replacement }
        key("z", code: 6, flags: [.command, .shift])
        try await ready { editor.edits.revision == 5 && editor.layerOrder[[100, 7]] == nil }
        key("p", code: 35)
        click(corners[0])
        key("\u{1B}", code: 53)
        precondition(editor.edits.points.isEmpty && editor.edits.revision == 5)
        print("AppKit P, click, Return, pick, Q, vertex replacement, Delete, undo, redo and cancellation passed")

        editor.setLayers([[68, 0]])
        editor.fit()
        func splitters() -> [DrawItem] {
            editor.scene.items.filter { $0.cell == "ebeam_y_1550" && $0.element == 5 }
        }
        try await ready { splitters().count == 2 }
        let target = splitters().first { $0.occurrence?.first?.member == 1 }!
        let other = splitters().first { $0.occurrence?.first?.member == 0 }!
        editor.select([target])
        key("q", code: 12)
        try await ready { editor.edits.properties != nil }
        let shared = editor.edits.properties!
        precondition(shared.shared && shared.occurrence == target.occurrence)
        let local = NSHostingView(rootView: PolygonPanel(model: editor, info: shared))
        sheet.contentView = local
        try await Task.sleep(for: .milliseconds(130))
        local.layoutSubtreeIfNeeded()
        guard let third = textFields(local).first(where: { $0.stringValue == "3500" }),
              sheet.makeFirstResponder(third), let input = third.currentEditor() as? NSTextView else {
            throw EngineError(message: "Missing the selected splitter vertex")
        }
        input.selectAll(nil)
        input.insertText("3600", replacementRange: input.selectedRange())
        try await Task.sleep(for: .milliseconds(120))
        sheet.makeFirstResponder(nil)
        precondition(sheet.performKeyEquivalent(with: enter))
        try await ready { editor.edits.revision == 6 && editor.selection?.cell == "ebeam_y_1550_U1" }
        precondition(editor.selection?.points[2] == [94800, 135600])
        precondition(splitters().count == 1 && splitters()[0].points == other.points)
        key("z", code: 6, flags: .command)
        try await ready { splitters().count == 2 && editor.selection?.occurrence == target.occurrence }
        precondition(editor.cells["ebeam_y_1550_U1"] == nil)
        key("z", code: 6, flags: [.command, .shift])
        try await ready { editor.selection?.points[2] == [94800,135600] }
        print("Q · Only Here separated one SiEPIC splitter and reselected it after undo and redo")
    }
}
