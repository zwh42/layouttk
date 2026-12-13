import AppKit

// Exercise the actual AppKit event handlers against the packaged Rust engine.
// Nothing is sent to the user's active window, and no recent files are recorded.
@main
struct CanvasEvents {
    @MainActor
    static func main() async throws {
        _ = NSApplication.shared
        NSApp.setActivationPolicy(.prohibited)
        let binary = URL(fileURLWithPath: FileManager.default.currentDirectoryPath)
            .appendingPathComponent("target/desktop/layouttk.app/Contents/Helpers/layouttk-engine")
        let model = Workspace(binary: binary)
        let view = DrawingView(model)
        let size = CGSize(width: 1000, height: 780)
        let window = NSWindow(contentRect: NSRect(origin: .zero, size: size), styleMask: [.titled, .resizable],
                              backing: .buffered, defer: false)
        window.isReleasedWhenClosed = false
        window.contentView = view
        window.setContentSize(size)
        view.layoutSubtreeIfNeeded()
        model.resize(size)

        func waitFor(_ condition: () -> Bool, line: UInt = #line) async throws {
            for _ in 0..<1000 {
                if let problem = model.error ?? model.frameError ?? model.vertexError ?? model.instanceReadError {
                    throw EngineError(message: "Canvas test line \(line) failed: \(problem)")
                }
                if condition() { return }
                try await Task.sleep(for: .milliseconds(10))
            }
            throw EngineError(message: "Timed out at canvas test line \(line), \(model.scene.items.count) items")
        }
        func frame(_ count: Int, line: UInt = #line) async throws {
            try await waitFor({ model.ready && model.scene.items.count == count }, line: line)
            view.refresh(palette: .light, version: model.frameVersion, viewport: model.viewport,
                         visible: model.visible, labels: model.labels, grid: model.grid,
                         tool: model.tool, measurement: model.measurement, selection: model.selection,
                         secondary: model.secondary, draft: model.draft, cursor: model.draftCursor,
                         width: model.pathWidth, step: model.snapStep, highlight: model.highlight, cell: model.cell)
        }
        func mouse(_ type: NSEvent.EventType, _ point: [Int], _ flags: NSEvent.ModifierFlags = [], _ count: Int = 1) {
            let p = model.viewport.screen(point)
            precondition(view.bounds.contains(p))
            let event = NSEvent.mouseEvent(with: type, location: view.convert(p, to: nil),
                                          modifierFlags: flags, timestamp: 0, windowNumber: window.windowNumber,
                                          context: nil, eventNumber: 0, clickCount: count, pressure: 1)!
            switch type {
            case .mouseMoved: view.mouseMoved(with: event)
            case .leftMouseDown: view.mouseDown(with: event)
            case .leftMouseDragged: view.mouseDragged(with: event)
            case .leftMouseUp: view.mouseUp(with: event)
            default: preconditionFailure()
            }
        }
        func click(_ x: Int, _ y: Int, shift: Bool = false, count: Int = 1) {
            mouse(.leftMouseDown, [x, y], shift ? .shift : [], count)
            mouse(.leftMouseUp, [x, y], shift ? .shift : [], count)
        }
        func marquee(_ first: [Int], _ last: [Int], shift: Bool = false) {
            let flags: NSEvent.ModifierFlags = shift ? .shift : []
            mouse(.leftMouseDown, first, flags)
            mouse(.leftMouseDragged, last, flags)
            mouse(.leftMouseUp, last, flags)
        }
        func key(_ code: UInt16) {
            view.keyDown(with: NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: [],
                                               timestamp: 0, windowNumber: window.windowNumber, context: nil,
                                               characters: "", charactersIgnoringModifiers: "",
                                               isARepeat: false, keyCode: code)!)
        }

        func testSmartSnap() async throws {
            // The nearby pointer is one grid step away after rounding. An
            // object snap must win at hover, mouse-down and commit.
            precondition(model.smartSnap)
            let previous = model.metadata?.revision
            mouse(.mouseMoved, [4070, 12])
            precondition(model.snapTarget?.point == [4000, 0] && model.snapTarget?.midpoint == false)
            mouse(.mouseMoved, [4070, 12], .option)
            precondition(model.snapTarget == nil && model.cursor == [4100, 0])
            mouse(.mouseMoved, [2070, 12])
            precondition(model.snapTarget?.point == [2000, 0] && model.snapTarget?.midpoint == true)
            model.smartSnap = false
            mouse(.mouseMoved, [2070, 12])
            precondition(model.snapTarget == nil && model.cursor == [2100, 0])
            model.smartSnap = true
            let layers = model.visible
            model.setLayers([[2, 0]])
            try await frame(1)
            mouse(.mouseMoved, [4070, 12])
            precondition(model.snapTarget == nil && model.cursor == [4100, 0])
            model.setLayers(layers)
            try await frame(2)
            mouse(.leftMouseDown, [2070, 12])
            precondition(model.draft == [[2000, 0]])
            mouse(.leftMouseDragged, [5930, 3990])
            precondition(model.snapTarget?.point == [6000, 4000])
            mouse(.leftMouseUp, [5930, 3990])
            try await frame(3)
            precondition(model.scene.items.contains { $0.element == 2 && $0.localBounds == [2000, 0, 6000, 4000] })
            // At equal distance the new vertex wins over the old midpoint.
            mouse(.mouseMoved, [2070, 12])
            precondition(model.snapTarget?.point == [2000, 0] && model.snapTarget?.midpoint == false)
            model.undo()
            try await frame(2)
            precondition(model.metadata?.revision == previous)
        }

        func testPolygonHandles() async throws {
            let previous = model.metadata?.revision
            let camera = model.viewport
            click(1000, 1500)
            model.requestVertices(onCanvas: true)
            try await waitFor { model.handles?.element == 0 }
            precondition(model.handles?.original.points.contains([0, 0]) == true)
            mouse(.mouseMoved, [0, 0])
            precondition(model.hoveredHandle?.midpoint == false)
            mouse(.leftMouseDown, [0, 0])
            mouse(.leftMouseDragged, [70, 12])
            precondition(model.snapTarget == nil, "A handle snapped to its own polygon")
            mouse(.leftMouseDragged, [2070, 1010])
            precondition(model.snapTarget?.point == [2000, 1000])
            key(53)
            mouse(.leftMouseUp, [2070, 1010])
            precondition(model.handles == nil && model.snapTarget == nil && model.ready)
            precondition(model.metadata?.revision == previous && model.viewport == camera)

            click(1000, 1500)
            model.requestVertices(onCanvas: true)
            try await waitFor { model.handles?.element == 0 }
            mouse(.leftMouseDown, [0, 0])
            mouse(.leftMouseDragged, [2070, 1010])
            mouse(.leftMouseUp, [2070, 1010])
            try await frame(2)
            let polygon = model.scene.items.first { $0.element == 0 }!
            try await waitFor { model.handles?.original.points.contains([2000, 1000]) == true }
            precondition(model.selection?.element == 0 && polygon.points.contains([2000, 1000]))
            precondition(!polygon.points.contains([0, 0]) && model.viewport == camera)
            let firstDrag = model.metadata?.revision
            // Continue from the committed vertex without reopening the editor.
            mouse(.leftMouseDown, [2000, 1000])
            mouse(.leftMouseDragged, [1100, 500])
            mouse(.leftMouseUp, [1100, 500])
            try await frame(2)
            try await waitFor { model.handles?.original.points.contains([1100, 500]) == true }
            precondition(model.selection?.element == 0 && model.metadata?.revision != firstDrag)
            model.undo()
            try await frame(2)
            precondition(model.handles == nil && model.metadata?.revision == firstDrag)
            precondition(model.scene.items.first { $0.element == 0 }?.points == polygon.points)
            model.undo()
            try await frame(2)
            precondition(model.metadata?.revision == previous)
            precondition(model.scene.items.first { $0.element == 0 }?.points.contains([0, 0]) == true)
        }

        func testPathHandles() async throws {
            let previous = model.metadata?.revision
            click(3000, -1000)
            model.requestVertices(onCanvas: true)
            try await waitFor { model.handles?.element == 3 }
            let spine = [[-2000, -1000], [4000, -1000]]
            precondition(model.handles?.original.points == spine)
            mouse(.mouseMoved, [1000, -1000])
            precondition(model.hoveredHandle?.midpoint == true)
            mouse(.leftMouseDown, [1000, -1000])
            mouse(.leftMouseDragged, [1000, -1600])
            mouse(.leftMouseUp, [1000, -1600])
            try await frame(4)
            try await waitFor { model.handles?.original.points == [spine[0], [1000, -1600], spine[1]] }
            precondition(model.selection?.element == 3 && model.handles?.original.width == 400)
            click(1000, -1600)
            key(51)
            try await frame(4)
            try await waitFor { model.handles?.original.points == spine }
            precondition(model.selection?.element == 3 && model.handles?.original.width == 400)
            mouse(.mouseMoved, [4000, -1000])
            mouse(.leftMouseDown, [4000, -1000])
            mouse(.leftMouseDragged, [2070, 12])
            precondition(model.snapTarget?.point == [2000, 0] && model.snapTarget?.midpoint == true)
            mouse(.leftMouseUp, [2070, 12])
            try await frame(4)
            try await waitFor { model.handles?.original.points == [[-2000, -1000], [2000, 0]] }
            precondition(model.selection?.element == 3 && model.handles?.original.width == 400)
            key(53)
            precondition(model.handles == nil)
            click(0, -500)
            model.requestVertices()
            try await waitFor { model.vertexTarget != nil }
            precondition(model.vertexTarget?.original.points == [[-2000, -1000], [2000, 0]])
            precondition(model.vertexTarget?.original.width == 400)
            model.vertexTarget = nil
            for _ in 0..<3 {
                model.undo()
                try await frame(4)
            }
            precondition(model.metadata?.revision == previous)
        }

        model.open()
        try await frame(0)
        model.snapStep = 100
        model.tool = .rectangle
        for (index, pair) in [([12, 30], [3992, 2999]), ([2001, 1020], [6000, 4000])].enumerated() {
            model.activeLayer = [index + 1, 0]
            mouse(.leftMouseDown, pair.0)
            mouse(.leftMouseDragged, pair.1)
            mouse(.leftMouseUp, pair.1)
            try await frame(index + 1)
        }
        precondition(model.cells[model.cell]?.bounds == [0, 0, 6000, 4000])
        try await testSmartSnap()
        model.tool = .inspect
        try await testPolygonHandles()
        click(1000, 1500)
        click(3000, 2000, shift: true)
        precondition(model.canCombine && model.editableElements == [0, 1])
        // Both selected shapes must move by one signed grid delta. A
        // cancelled preview must neither pan the document nor consume undo.
        let originalView = model.viewport, originalRevision = model.metadata?.revision
        mouse(.leftMouseDown, [1000, 1500])
        mouse(.leftMouseDragged, [1672, 1072])
        key(53)
        mouse(.leftMouseUp, [1672, 1072])
        precondition(model.viewport == originalView && model.metadata?.revision == originalRevision && model.ready)
        click(1000, 1500)
        click(3000, 2000, shift: true)
        mouse(.leftMouseDown, [1000, 1500])
        mouse(.leftMouseDragged, [1672, 1072])
        mouse(.leftMouseUp, [1672, 1072])
        try await frame(2)
        precondition(model.viewport == originalView && model.cells[model.cell]?.bounds == [700, -400, 6700, 3600])
        model.undo()
        try await frame(2)
        precondition(model.cells[model.cell]?.bounds == [0, 0, 6000, 4000])
        // The intersection is entirely under two other shapes. Repeated
        // Shift-clicks should reach it before toggling any selected operand.
        model.layerBoolean(left: [1, 0], right: [2, 0], operation: .intersection, layer: [3, 0])
        try await frame(3)
        click(3000, 2000)
        click(3000, 2000, shift: true)
        precondition(model.editableElements == [0, 1] && model.canCombine)
        click(3000, 2000, shift: true)
        precondition(model.editableElements == [0, 1, 2] && !model.canCombine)
        click(3000, 2000, shift: true)
        precondition(model.editableElements == [0, 1] && model.canCombine)
        model.undo()
        try await frame(2)
        precondition(model.metadata?.revision == originalRevision)
        click(1000, 1500)
        click(3000, 2000, shift: true)
        precondition(model.canCombine && model.editableElements == [0, 1])
        model.activeLayer = [3, 0]
        model.combine(.difference, keepOriginals: true)
        try await frame(3)
        precondition(model.scene.items.contains { $0.layer == [3, 0] && $0.points.contains([2000, 1000]) })
        model.undo()
        try await frame(2)
        model.redo()
        try await frame(3)

        model.tool = .polygon
        click(-2000, 0)
        click(-1000, 0)
        key(51)
        precondition(model.draft == [[-2000, 0]])
        key(53)
        precondition(model.draft.isEmpty)
        click(-2000, 0)
        click(-1000, 0)
        click(-1500, 1000)
        key(36)
        try await frame(4)
        // Pick the first operand through the overlap, then toggle a third.
        model.tool = .inspect
        click(5000, 3500)
        click(3000, 2000, shift: true)
        precondition(model.canCombine && model.editableElements == [1, 0])
        click(-1500, 300, shift: true)
        precondition(!model.canCombine && model.editableElements == [1, 0, 3])
        click(-1500, 300, shift: true)
        precondition(model.canCombine && model.editableElements == [1, 0])
        let allLayers = model.visible
        model.setLayers([[1, 0], [2, 0]], isolating: true)
        precondition(model.editableElements.isEmpty && model.selection == nil && model.secondary == nil)
        try await frame(2)
        let beforeSelection = model.metadata?.revision
        model.tool = .marquee
        let low = [-2400, -300], high = [6400, 4400]
        marquee(high, low)
        precondition(model.editableElements == [0, 1] && model.canCombine)
        marquee(low, [4300, 3200])
        precondition(model.editableElements == [0])
        model.restoreLayers()
        try await frame(4)
        precondition(model.visible == allLayers && model.editableElements.isEmpty)
        marquee(high, [-300, -300])
        precondition(model.editableElements == [0, 1, 2] && !model.canCombine)
        marquee(low, [-800, 1300], shift: true)
        precondition(model.editableElements == [0, 1, 2, 3])
        precondition(model.viewport == originalView && model.metadata?.revision == beforeSelection)
        key(51)
        try await frame(0)
        precondition(model.cells[model.cell]?.bounds == nil)
        model.undo()
        try await frame(4)
        precondition(model.metadata?.revision == beforeSelection)

        // Flag a real frame as incomplete to exercise the client safety guard.
        let complete = model.scene
        model.scene = Frame(items: complete.items, truncated: true)
        marquee(low, high)
        precondition(model.editableElements.isEmpty && model.error != nil)
        model.error = nil
        model.scene = complete
        // The engine permits 4096 array positions, but selection of those
        // copies together with the three other shapes must fail atomically.
        marquee(low, [-800, 1300])
        precondition(model.editableElements == [3] && model.available(.duplicate))
        model.duplicate(columns: 4096, rows: 1, dx: 1, dy: 0)
        try await frame(4099)
        precondition(!model.scene.truncated && model.scene.snapTruncated == true)
        marquee(low, high)
        precondition(model.editableElements.isEmpty && model.error != nil)
        model.error = nil
        model.undo()
        try await frame(4)
        precondition(model.metadata?.revision == beforeSelection)

        model.tool = .inspect
        click(-1500, 300)
        precondition(model.editableElements == [3])
        key(51)
        try await frame(3)

        model.tool = .path
        model.pathWidth = 200
        click(-2000, -1000)
        click(2000, -1000)
        click(2010, -1003, count: 2)
        try await frame(4)
        model.tool = .inspect
        click(0, -1000)
        model.requestVertices()
        try await waitFor { model.vertexTarget != nil }
        precondition(model.vertexTarget?.original.points == [[-2000, -1000], [2000, -1000]])
        precondition(model.vertexTarget?.original.width == 200)
        model.reshape(points: [[-2000, -1000], [4000, -1000]], width: 400)
        try await frame(4)
        click(3000, -1000)
        model.requestVertices()
        try await waitFor { model.vertexTarget != nil }
        precondition(model.vertexTarget?.original.points == [[-2000, -1000], [4000, -1000]])
        precondition(model.vertexTarget?.original.width == 400)
        model.vertexTarget = nil
        try await testPathHandles()

        // A marker on a hidden layer must reveal the geometry and focus it
        // without changing document history or retaining an edit selection.
        model.setLayers([[2, 0]])
        try await frame(1)
        let checkedRevision = model.metadata?.revision
        model.inspectRules(layer: [1, 0], grid: 0, minWidth: 3500, minSpace: 0)
        try await waitFor { model.ready && model.report != nil }
        guard case .rules(let layer, let report) = model.report, let issue = report.issues.first else {
            fatalError("Expected one minimum width marker")
        }
        precondition(layer == [1, 0] && issue.rule == "width" && issue.actual == 3000)
        model.focus(issue, on: layer)
        try await frame(2)
        precondition(model.visible.contains(layer) && model.highlight == [0, 0, 4000, 3000])
        precondition(model.metadata?.revision == checkedRevision && model.editableElements.isEmpty)
        // The navigator renders the full visible layer mask, even when the
        // working view is zoomed in. Its focus box excludes render overscan.
        let projection = OverviewProjection(model.cells[model.cell]!.bounds!)
        let overview = try await model.overviewFrame()
        precondition(overview?.items.count == 2)
        let focusPoint = [3000, 2500]
        precondition(projection.coordinates(at: projection.screen(focusPoint)) == focusPoint)
        model.zoom(6)
        model.center(on: focusPoint)
        let zoomed = projection.window(model.viewport)
        let center = projection.screen(focusPoint)
        precondition(abs(zoomed.midX - center.x) < 0.0001 && abs(zoomed.midY - center.y) < 0.0001)
        precondition(!zoomed.contains(projection.extent))
        precondition(model.metadata?.revision == checkedRevision)
        // Do not round the absolute origin to Double, even near i64 limits.
        let far = OverviewProjection([Int.min, Int.max - 600, Int.min + 400, Int.max])
        let farPoint = [Int.min + 117, Int.max - 41]
        precondition(far.coordinates(at: far.screen(farPoint)) == farPoint)
        precondition(far.coordinates(at: .zero) == [Int.min, Int.max])
        let offscreen = CGRect(x: -200, y: 240, width: 10, height: 10)
        precondition(far.indicator(offscreen) == CGRect(x: 0, y: 95, width: 5, height: 5))

        // A fresh definition becomes the drawing context immediately.
        // Undoing its creation must not leave the viewport on a missing cell.
        model.discardDocument()
        model.open()
        try await frame(0)
        model.addCell(name: "WAVEGUIDE")
        try await frame(0)
        precondition(model.cell == "WAVEGUIDE" && model.cells.count == 2 && model.canUndo)
        model.undo()
        try await frame(0)
        precondition(model.cell == "TOP" && model.cells["WAVEGUIDE"] == nil && model.canRedo)
        precondition(!model.hasUnsavedChanges && !model.canPlace)
        model.redo()
        try await frame(0)
        precondition(model.cells["WAVEGUIDE"] != nil && model.canPlace)
        model.activate("WAVEGUIDE")
        model.tool = .rectangle
        mouse(.leftMouseDown, [0, 0])
        mouse(.leftMouseDragged, [3000, 500])
        mouse(.leftMouseUp, [3000, 500])
        try await frame(1)
        precondition(model.cells["WAVEGUIDE"]?.bounds == [0, 0, 3000, 500])
        precondition(model.cells["TOP"]?.bounds == nil)
        model.activate("TOP")
        model.place(target: "WAVEGUIDE", origin: [1000, -500], angle: 90, mirror: false)
        try await frame(1)
        let waveguide = model.scene.items[0]
        precondition(waveguide.cell == "WAVEGUIDE" && waveguide.instanceElement == 0)
        precondition(waveguide.localBounds == [0, 0, 3000, 500] && model.cells["TOP"]?.bounds == [500, -500, 1000, 2500])

        // PCell markers are in the parent coordinate system. A descendant
        // record index must never select a similarly numbered parent shape.
        model.discardDocument()
        model.open()
        try await frame(0)
        let parameters = RingParameters(layer: [7, 1], radius: 5000, width: 500, gap: 200, length: 16000)
        model.ringPCell(center: [1000, -500], parameters: parameters)
        try await frame(5)
        click(1000, -6200)
        precondition(model.selection?.instanceElement == 0 && model.editableElements.isEmpty)
        try await waitFor { model.instanceInfo != nil }
        let original = model.instanceInfo!
        precondition(original.pcell == parameters && original.origin == [1000, -500])
        let parentCamera = model.viewport
        model.enterInstance()
        try await frame(5)
        precondition(model.cell == original.target && model.scene.items.allSatisfy { $0.instanceElement == nil })
        model.backToParent()
        try await frame(5)
        precondition(model.cell == "TOP" && model.viewport == parentCamera)

        model.place(target: original.target, origin: [24000, 1000], angle: 0, mirror: false)
        try await frame(10)
        click(24000, -4700)
        try await waitFor { model.instanceInfo != nil }
        precondition(model.selection?.instanceElement == 1 && model.instanceInfo?.pcell == parameters)
        let revised = RingParameters(layer: [7, 1], radius: 5200, width: 600, gap: 300, length: 18000)
        model.ringPCell(center: [23000, -200], parameters: revised, element: 1)
        try await frame(10)
        click(23000, -6300)
        try await waitFor { model.instanceInfo != nil }
        precondition(model.instanceInfo?.pcell == revised && model.instanceInfo?.target != original.target)
        model.removeInstance(element: 1)
        try await frame(5)
        click(1000, -6200)
        try await waitFor { model.instanceInfo != nil }
        precondition(model.instanceInfo == original)
        let ringRevision = model.metadata?.revision
        model.drc(layer: [7, 1], grid: 0, minWidth: 0, minSpace: 0, minArea: 8_100_000)
        try await waitFor { model.ready && model.report != nil }
        guard case .drc(let mask, let drc) = model.report,
              let bus = drc.issues.first(where: { $0.rule == "area" && $0.actual == 8_000_000 }) else {
            fatalError("Expected a placed bus area marker")
        }
        precondition(bus.sources?.isEmpty == false && mask == [7, 1])
        model.focus(bus, on: mask)
        precondition(model.highlight == [-7000, -6450, 9000, -5950] && model.cell == "TOP")
        precondition(model.selection == nil && model.metadata?.revision == ringRevision)
        // A spacing marker can include a much smaller focus box than the
        // complete extent of two long waveguides. Use the worker's tight box
        // to test both camera placement and the live marker highlight.
        for bottom in [0, 560] {
            model.apply("Draw waveguide") { engine in
                try await engine.draw(cell: "TOP", layer: [9, 0], kind: "rectangle",
                                      points: [[0, bottom], [16000, bottom + 500]])
            }
            try await waitFor { model.ready }
        }
        model.drc(layer: [9, 0], grid: 0, minWidth: 0, minSpace: 100, minArea: 0)
        try await waitFor { model.ready && model.report != nil }
        guard case .drc(let strip, let spacing) = model.report, let marker = spacing.issues.first else {
            fatalError("Expected one waveguide gap")
        }
        let gap = [7970, 500, 8030, 560]
        precondition(marker.bounds == [0, 0, 16000, 1060] && marker.focus == gap)
        let fullScale = model.viewport.dbuPerPoint
        model.focus(marker, on: strip)
        precondition(model.highlight == gap && model.viewport.dbuPerPoint < fullScale)
        precondition(model.viewport.world(CGPoint(x: size.width / 2, y: size.height / 2)) == [8000, 530])
        window.close()
        print("AppKit drawing, drag, marquee, multi-selection, difference, history, smart snap, handles, cell creation, PCell markers and navigator passed")
    }
}
