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
        window.close()
        print("AppKit drawing, drag, selection, difference, history, deletion and path editing passed")
    }
}
