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
                if let problem = model.error ?? model.frameError ?? model.vertexError {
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
        model.tool = .inspect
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
        precondition(!model.scene.truncated)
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
        window.close()
        print("AppKit drawing, drag, marquee, multi-selection, difference, history, path editing, rule markers and navigator passed")
    }
}
