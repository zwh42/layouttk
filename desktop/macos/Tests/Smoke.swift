import AppKit
import Foundation

@main
struct Smoke {
    static func main() async throws {
        testCanvasAppearance()
        let root = URL(fileURLWithPath: FileManager.default.currentDirectoryPath)
        let app = root.appendingPathComponent("target/desktop/layouttk.app/Contents")
        let engine = try Engine(binary: app.appendingPathComponent("Helpers/layouttk-engine"))
        let example = app.appendingPathComponent("Resources/openebl-mzi.oas")
        let info = try await engine.open(example)
        let top = "EBeam_LukasChrostowski_MZI"
        precondition(info.topCells == [top] && abs(info.dbuNm - 1) < 1e-10)
        let box = info.cells.first(where: { $0.name == top })!.bounds!
        var view = Viewport(size: CGSize(width: 900, height: 620))
        view.fit(box)
        let all = try await engine.frame(cell: top, window: view.window, scale: view.dbuPerPoint)
        precondition(!all.truncated && all.items.count == 709)
        let none = try await engine.frame(cell: top, window: view.window, layers: [], scale: view.dbuPerPoint)
        precondition(!none.truncated && none.items.isEmpty)
        let frame = try await engine.frame(cell: top, window: view.window, layers: [[1, 0]], scale: view.dbuPerPoint)
        precondition(!frame.truncated && frame.items.count == 108)
        precondition(frame.items.allSatisfy { $0.layer == [1, 0] && !$0.points.isEmpty })
        let pins = try await engine.frame(cell: top, window: view.window, layers: [[1, 10]], scale: view.dbuPerPoint)
        precondition(pins.items.contains { $0.text == "opt1" })
        let check = try await engine.check("gds")
        precondition(!check.canWrite && check.diagnostics.count == 29)
        try await testEditing(engine: engine, info: info, top: top, example: example, pins: pins, view: view)
        let cursor = CGPoint(x: 258, y: 226)
        let target = view.world(cursor)
        view.zoom(by: 4, at: cursor)
        precondition(view.world(cursor) == target)
        view.pan(dx: 15, dy: 25)
        precondition(view.world(CGPoint(x: 273, y: 251)) == target)
        let large = 9_100_000_000_000_000
        view.fit([large, -large, large + 100, -large + 70])
        let nearby = [large + 1, -large + 13]
        precondition(view.world(view.screen(nearby)) == nearby)
        precondition(Measurement(start: [10_000, 20_000], end: [12_350, 20_000]).length == 2350)
        let gds = root.appendingPathComponent("tests/fixtures/public_layouts/sky130-inv.gds")
        let sky = try await engine.open(gds)
        precondition(sky.topCells == ["sky130_fd_sc_hd__inv_1"])
        do {
            _ = try await engine.open(root.appendingPathComponent("Cargo.toml"))
            fatalError("Malformed file unexpectedly accepted")
        } catch is EngineError { }
        let same = try await engine.compare(gds, cell: sky.topCells[0])
        precondition(same.geometryEqual && same.storedEqual)
        try await testDrawing(engine: engine)
        try await testTransforms(engine: engine)
        try await testLayerBooleans(engine: engine)
        try await testRingAndRules(engine: engine)
        try await testSnapPoints(engine: engine)
        try await testPlacement(engine: engine)
        print("macOS smoke passed: canvas palettes, bundled worker, OASIS, GDSII, visibility, camera, ruler, preflight, comparison, drawing, vertex edits, transforms, arrays, layers, booleans, snapping, placements, ring PCells, hierarchy checks, undo/redo and Save As.")
    }

    static func testCanvasAppearance() {
        precondition(CanvasAppearance.system.preferredScheme == nil)
        precondition(CanvasAppearance.light.preferredScheme == .light)
        precondition(CanvasAppearance.dark.preferredScheme == .dark)
        precondition(CanvasAppearance.system.palette(for: .light).scheme == .light)
        precondition(CanvasAppearance.system.palette(for: .dark).scheme == .dark)
        precondition(CanvasAppearance.dark.palette(for: .light).scheme == .dark)
        precondition(CanvasAppearance.light.palette(for: .dark).scheme == .light)
        precondition(CanvasPalette.light.layers.count == CanvasPalette.dark.layers.count)
        func luminance(_ color: NSColor) -> Double {
            func linear(_ value: Double) -> Double {
                value <= 0.04045 ? value / 12.92 : pow((value + 0.055) / 1.055, 2.4)
            }
            let c = color.usingColorSpace(.sRGB)!
            return 0.2126 * linear(c.redComponent) + 0.7152 * linear(c.greenComponent)
                + 0.0722 * linear(c.blueComponent)
        }
        for palette in [CanvasPalette.light, .dark] {
            let bg = luminance(palette.background)
            func contrast(_ color: NSColor) -> Double {
                let fg = luminance(color)
                return (max(bg, fg) + 0.05) / (min(bg, fg) + 0.05)
            }
            for ink in palette.layers + [palette.foreground, palette.measurement, palette.difference] {
                precondition(contrast(ink) >= 4.5)
            }
            precondition((1.15...2.0).contains(contrast(palette.grid)))
            precondition(palette.layer(palette.layers.count) == palette.layer(0))
        }
    }

    @MainActor
    static func testEditing(engine: Engine, info: Inventory, top: String, example: URL,
                            pins: Frame, view: Viewport) async throws {
        precondition(!info.dirty && !info.canUndo && !info.canRedo && info.revision == 0)
        precondition(EditTarget.displacement(" -25 ") == -25 && EditTarget.displacement("+5") == 5)
        precondition(EditTarget.displacement("1.2") == nil && EditTarget.displacement("99999999999999999999") == nil)
        precondition(EditTarget.validLabel("A_PIN") && !EditTarget.validLabel("A\0B") && !EditTarget.validLabel("端口"))
        let pin = pins.items.first { $0.text == "opt1" && $0.instanceElement != nil }!
        precondition(pin.editable != true && pin.booleanEligible != true)
        let instance = pin.instanceElement!
        let workspace = Workspace()
        workspace.file = example
        workspace.metadata = info
        workspace.cell = top
        workspace.selection = pin
        precondition(workspace.moveTarget == .instance(parent: top, element: instance))
        precondition(workspace.labelTarget == .label(definition: pin.cell, element: pin.element, original: "opt1"))
        precondition(!workspace.hasUnsavedChanges && !workspace.canUndo && !workspace.canRedo)
        workspace.editTarget = workspace.moveTarget
        precondition(workspace.moveTarget == nil && workspace.labelTarget == nil && !workspace.ready)
        workspace.editTarget = nil
        let moved = try await engine.move(cell: top, element: instance, dx: -7, dy: 11)
        precondition(moved.dirty && moved.canUndo && !moved.canRedo)
        workspace.metadata = moved
        precondition(workspace.hasUnsavedChanges && workspace.canUndo && !workspace.canRedo)
        let edited = try await engine.setText(cell: pin.cell, element: pin.element, text: "A_PIN")
        precondition(edited.dirty && edited.revision != moved.revision)
        let stepBack = try await engine.undo()
        precondition(stepBack.canUndo && stepBack.canRedo && stepBack.revision == moved.revision)
        let restored = try await engine.undo()
        precondition(!restored.dirty && restored.canRedo && !restored.canUndo)
        workspace.metadata = restored
        precondition(!workspace.hasUnsavedChanges && !workspace.canUndo && workspace.canRedo)
        let same = try await engine.compare(example, cell: top)
        precondition(same.geometryEqual && same.storedEqual)
        _ = try await engine.redo()
        let redone = try await engine.redo()
        precondition(redone.revision == edited.revision && redone.canUndo && !redone.canRedo)

        let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: false)
        defer { try? FileManager.default.removeItem(at: directory) }
        let copy = directory.appendingPathComponent("edited copy.oas")
        let saved = try await engine.saveAs(copy)
        precondition(saved.dirty && saved.revision == edited.revision)
        let validator = NewLayoutDestination()
        try validator.panel(validator, validate: directory.appendingPathComponent("new.gds"))
        let data = try Data(contentsOf: copy)
        do {
            try validator.panel(validator, validate: copy)
            fatalError("The destination validator accepted an existing file")
        } catch is EngineError {}
        do {
            _ = try await engine.saveAs(copy)
            fatalError("The worker accepted an existing file")
        } catch is EngineError {}
        let preserved = try Data(contentsOf: copy)
        precondition(preserved == data)
        let loaded = try await engine.open(copy)
        precondition(!loaded.dirty && !loaded.canUndo && !loaded.canRedo)
        let after = try await engine.frame(cell: top, window: view.window, layers: [[1, 10]], scale: view.dbuPerPoint)
        let expected = [pin.points[0][0] - 7, pin.points[0][1] + 11]
        precondition(after.items.contains { $0.text == "A_PIN" && $0.points.first == expected })
    }

    @MainActor
    static func testDrawing(engine: Engine) async throws {
        precondition(DrawingGrid.snap(25, to: 10) == 30 && DrawingGrid.snap(-25, to: 10) == -30)
        precondition(DrawingGrid.snap(-24, to: 10) == -20 && DrawingGrid.snap(24, to: 10) == 20)
        precondition(DrawingGrid.snap(9_100_000_000_000_001, to: 1) == 9_100_000_000_000_001)

        func shapes() async throws -> [DrawItem] {
            let frame = try await engine.frame(cell: "TOP", window: [-5000, -5000, 5000, 5000], scale: 1)
            precondition(!frame.truncated)
            return frame.items
        }
        let blank = try await engine.newLayout()
        precondition(blank.topCells == ["TOP"] && abs(blank.dbuNm - 1) < 1e-10)
        precondition(blank.cells.count == 1 && blank.cells[0].bounds == nil && blank.layers.isEmpty)
        precondition(blank.revision == 0 && !blank.dirty && !blank.canUndo && !blank.canRedo)
        let empty = try await shapes()
        precondition(empty.isEmpty)

        let first = try await engine.draw(cell: "TOP", layer: [1, 0], kind: "rectangle",
                                          points: [[0, 0], [300, 200]])
        precondition(first.dirty && first.canUndo && !first.canRedo)
        _ = try await engine.draw(cell: "TOP", layer: [2, 3], kind: "polygon",
                                  points: [[100, 0], [400, 0], [400, 200], [100, 200]])
        let drawn = try await engine.draw(cell: "TOP", layer: [3, 0], kind: "path",
                                          points: [[0, 800], [500, 800]], width: 100)
        let items = try await shapes()
        precondition(items.count == 3 && items.allSatisfy { $0.editable == true })
        let a = items.first { $0.layer == [1, 0] }!
        let b = items.first { $0.layer == [2, 3] }!
        let path = items.first { $0.layer == [3, 0] }!
        precondition(a.booleanEligible == true && b.booleanEligible == true)
        precondition(path.kind == "path" && path.booleanEligible != true)
        precondition(path.localBounds![3] - path.localBounds![1] == 100)

        try await testReshape(engine: engine, polygon: b, path: path, revision: drawn.revision)

        // A path has a filled preview outline but is not a stored polygon.
        do {
            _ = try await engine.boolean(cell: "TOP", elements: [a.element, path.element],
                                         operation: "union", layer: [4, 2], keepOriginals: false)
            fatalError("Path accepted as a Boolean input")
        } catch is EngineError {}
        let pair = [a.element, b.element]
        let results = [
            ("union", [[0, 0, 400, 200]]),
            ("intersection", [[100, 0, 300, 200]]),
            ("difference", [[0, 0, 100, 200]]),
            ("xor", [[0, 0, 100, 200], [300, 0, 400, 200]])
        ]
        for (operation, expected) in results {
            let applied = try await engine.boolean(cell: "TOP", elements: pair, operation: operation,
                                                   layer: [4, 2], keepOriginals: false)
            precondition(applied.dirty && !applied.canRedo)
            let after = try await shapes()
            let bounds = after.filter { $0.layer == [4, 2] }.compactMap(\.localBounds)
            precondition(bounds.sorted { $0[0] < $1[0] } == expected, operation)
            precondition(after.count == expected.count + 1 && after.contains { $0.kind == "path" })
            let back = try await engine.undo()
            precondition(back.revision == drawn.revision && back.canRedo)
        }
        // Reverse the selection order to check B − A and preserve both inputs.
        _ = try await engine.boolean(cell: "TOP", elements: [b.element, a.element],
                                     operation: "difference", layer: [4, 2], keepOriginals: true)
        let kept = try await shapes()
        precondition(kept.count == 4 && kept.contains { $0.layer == [4, 2] && $0.localBounds == [300, 0, 400, 200] })
        _ = try await engine.undo()

        let selection = [a.element, path.element]
        let moved = try await engine.translate(cell: "TOP", elements: selection, dx: -25, dy: 35)
        let translated = try await shapes()
        precondition(translated.contains { $0.layer == a.layer && $0.localBounds == [-25, 35, 275, 235] })
        precondition(translated.contains { $0.layer == b.layer && $0.localBounds == b.localBounds })
        precondition(translated.contains { $0.kind == "path" && $0.localBounds?[1] == 785 })
        let deleted = try await engine.delete(cell: "TOP", elements: selection)
        let remaining = try await shapes()
        precondition(remaining.count == 1 && remaining[0].layer == b.layer)
        let undone = try await engine.undo()
        precondition(undone.revision == moved.revision && undone.canRedo)
        let redone = try await engine.redo()
        precondition(redone.revision == deleted.revision && !redone.canRedo)
        _ = try await engine.undo()

        let copy = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString + ".gds")
        defer { try? FileManager.default.removeItem(at: copy) }
        let saved = try await engine.saveAs(copy)
        precondition(saved.dirty && saved.canRedo && saved.revision == moved.revision)
        let reopened = try await engine.open(copy)
        precondition(!reopened.dirty && !reopened.canUndo && !reopened.canRedo)
        let loaded = try await shapes()
        precondition(loaded.count == translated.count)
        for item in translated {
            precondition(loaded.contains { $0.layer == item.layer && $0.localBounds == item.localBounds })
        }
    }

    @MainActor
    static func testReshape(engine: Engine, polygon: DrawItem, path: DrawItem, revision: UInt64) async throws {
        let original = try await engine.geometry(cell: "TOP", element: polygon.element)
        precondition(original.kind == "polygon" && original.layer == [2, 3] && original.width == nil)
        precondition(original.points.count == 4 && original.points.contains([400, 200]))
        var vertices = original.points
        vertices[vertices.firstIndex(of: [400, 200])!] = [425, 215]
        let resized = try await engine.reshape(cell: "TOP", element: polygon.element, points: vertices)
        let changed = try await engine.geometry(cell: "TOP", element: polygon.element)
        precondition(changed.points == vertices && changed.layer == original.layer)

        // Edit the stored path centerline, independent of the display contour.
        let spine = try await engine.geometry(cell: "TOP", element: path.element)
        precondition(spine.kind == "path" && spine.layer == [3, 0] && spine.width == 100)
        precondition(spine.points == [[0, 800], [500, 800]] && spine.points != path.points)
        let bent = [[0, 800], [550, 800], [550, 1050]]
        let routed = try await engine.reshape(cell: "TOP", element: path.element, points: bent, width: 120)
        precondition(routed.revision != resized.revision && !routed.canRedo)
        let back = try await engine.undo()
        precondition(back.revision == resized.revision && back.canRedo)
        let restored = try await engine.geometry(cell: "TOP", element: path.element)
        precondition(restored.points == spine.points && restored.width == spine.width)

        do {
            _ = try await engine.reshape(cell: "TOP", element: path.element, points: bent, width: 0)
            fatalError("Accepted an invalid path width")
        } catch is EngineError {}
        do {
            _ = try await engine.reshape(cell: "TOP", element: polygon.element,
                                         points: [[0, 0], [50, 50], [0, 50], [50, 0]])
            fatalError("Accepted a self-intersecting polygon")
        } catch is EngineError {}
        // A no-op exposes the current revision without consuming the pending redo.
        let unchanged = try await engine.reshape(cell: "TOP", element: path.element, points: spine.points)
        precondition(unchanged.revision == resized.revision && unchanged.canRedo)
        let forward = try await engine.redo()
        precondition(forward.revision == routed.revision && !forward.canRedo)
        let revised = try await engine.geometry(cell: "TOP", element: path.element)
        precondition(revised.points == bent && revised.width == 120 && revised.layer == spine.layer)
        _ = try await engine.undo()
        let initial = try await engine.undo()
        let reverted = try await engine.geometry(cell: "TOP", element: polygon.element)
        precondition(initial.revision == revision && reverted.points == original.points)
    }

    static func testTransforms(engine: Engine) async throws {
        _ = try await engine.newLayout()
        _ = try await engine.draw(cell: "TOP", layer: [1, 0], kind: "rectangle",
                                  points: [[-102, -52], [-22, 28]])
        let original = try await engine.draw(cell: "TOP", layer: [2, 1], kind: "path",
                                             points: [[21, 31], [81, 31]], width: 20)
        // Rotation preserves the half-grid midpoint (-10.5, -10.5)
        // of the stored vertices, including the path centerline.
        let cases: [(String, [Int]?, [[Int]])] = [
            ("rotate_ccw", nil, [[-52, 21], [-52, 81]]),
            ("rotate_cw", [10, -10], [[51, -21], [51, -81]]),
            ("flip_x", [10, -10], [[-1, 31], [-61, 31]]),
            ("flip_y", [10, -10], [[21, -51], [81, -51]])
        ]
        for (operation, pivot, expected) in cases {
            let changed = try await engine.transform(cell: "TOP", elements: [0, 1], operation: operation, pivot: pivot)
            precondition(changed.revision != original.revision && !changed.canRedo)
            let path = try await engine.geometry(cell: "TOP", element: 1)
            precondition(path.points == expected && path.width == 20 && path.layer == [2, 1], operation)
            let back = try await engine.undo()
            precondition(back.revision == original.revision && back.canRedo)
        }

        // Record order within each copy must be independent of selection order.
        let array = try await engine.duplicate(cell: "TOP", elements: [1, 0], columns: 2, rows: 2, dx: -200, dy: 100)
        let window = [-500, -500, 500, 500]
        let frame = try await engine.frame(cell: "TOP", window: window, scale: 1)
        precondition(!frame.truncated && frame.items.count == 8)
        for (id, origin) in [(1, [21, 31]), (3, [-179, 31]), (5, [21, 131]), (7, [-179, 131])] {
            let path = try await engine.geometry(cell: "TOP", element: id)
            precondition(path.points.first == origin && path.width == 20 && path.layer == [2, 1])
        }
        let moved = try await engine.relayer(cell: "TOP", elements: [0, 3, 7], layer: [9, 2])
        let target = try await engine.frame(cell: "TOP", window: window, layers: [[9, 2]], scale: 1)
        precondition(target.items.map(\.element).sorted() == [0, 3, 7])
        let path = try await engine.geometry(cell: "TOP", element: 7)
        precondition(path.width == 20 && path.points == [[-179, 131], [-119, 131]])
        let restored = try await engine.undo()
        precondition(restored.revision == array.revision && !restored.layers.contains { $0.id == [9, 2] })
        let before = try await engine.undo()
        precondition(before.revision == original.revision)
        do {
            _ = try await engine.duplicate(cell: "TOP", elements: [0], columns: 2, rows: 1, dx: 0, dy: 0)
            fatalError("Accepted a zero pitch on the repeated axis")
        } catch is EngineError {}
        _ = try await engine.redo()
        let redone = try await engine.redo()
        precondition(redone.revision == moved.revision && !redone.canRedo)

        // A mixed center (51.5, 30) rotates about (52, 30). After the
        // quarter turn the half-grid axis changes, but the pivot stays put.
        let mixed = [[21, 30], [82, 30]]
        _ = try await engine.reshape(cell: "TOP", element: 1, points: mixed)
        _ = try await engine.transform(cell: "TOP", elements: [1], operation: "rotate_ccw")
        let quarter = try await engine.geometry(cell: "TOP", element: 1)
        precondition(quarter.points == [[52, -1], [52, 60]])
        _ = try await engine.transform(cell: "TOP", elements: [1], operation: "rotate_cw")
        let roundTrip = try await engine.geometry(cell: "TOP", element: 1)
        precondition(roundTrip.points == mixed)
    }

    static func testLayerBooleans(engine: Engine) async throws {
        _ = try await engine.newLayout()
        let a = [1, 0], b = [2, 0], out = [3, 5]
        for x in [0, 100] {
            _ = try await engine.draw(cell: "TOP", layer: a, kind: "rectangle", points: [[x, 0], [x + 100, 200]])
        }
        _ = try await engine.draw(cell: "TOP", layer: b, kind: "rectangle", points: [[150, 0], [300, 200]])
        let original = try await engine.draw(cell: "TOP", layer: out, kind: "rectangle",
                                             points: [[-200, 0], [-100, 200]])
        let cases = [
            ("union", [[0, 0, 300, 200]]),
            ("intersection", [[150, 0, 200, 200]]),
            ("difference", [[0, 0, 150, 200]]),
            ("xor", [[0, 0, 150, 200], [200, 0, 300, 200]])
        ]
        for (operation, expected) in cases {
            let applied = try await engine.layerBoolean(cell: "TOP", left: a, right: b,
                                                        operation: operation, layer: out)
            precondition(applied.revision != original.revision && !applied.canRedo)
            let frame = try await engine.frame(cell: "TOP", window: [-500, -500, 500, 500], scale: 1)
            precondition(!frame.truncated && frame.items.count == 4 + expected.count)
            let bounds = frame.items.filter { $0.layer == out }.compactMap(\.localBounds).sorted { $0[0] < $1[0] }
            precondition(bounds == [[-200, 0, -100, 200]] + expected, operation)
            let back = try await engine.undo()
            precondition(back.revision == original.revision && back.canRedo)
        }
        do {
            _ = try await engine.layerBoolean(cell: "TOP", left: a, right: b, operation: "union", layer: a)
            fatalError("Accepted a source layer as the Boolean destination")
        } catch is EngineError {}
        let empty = try await engine.layerBoolean(cell: "TOP", left: a, right: out, operation: "intersection", layer: b)
        precondition(empty.revision == original.revision && empty.canRedo)
    }

    static func testRingAndRules(engine: Engine) async throws {
        _ = try await engine.newLayout()
        let ring = try await engine.ring(cell: "TOP", layer: [1, 0], center: [100, -200],
                                         radius: 5000, width: 500, gap: 200, length: 16000)
        let frame = try await engine.frame(cell: "TOP", window: [-10000, -10000, 10000, 10000], scale: 1)
        precondition(!frame.truncated && frame.items.count == 5)
        precondition(frame.items.allSatisfy { $0.kind == "polygon" && $0.layer == [1, 0] })
        precondition(frame.items.contains { $0.localBounds == [-7900, -6150, 8100, -5650] })
        precondition(frame.items.contains { $0.points.contains([100, -5450]) && $0.points.contains([100, -4950]) })
        let blank = try await engine.undo()
        precondition(!blank.dirty && !blank.canUndo && blank.layers.isEmpty)
        let restored = try await engine.redo()
        precondition(restored.revision == ring.revision)

        let partial = try await engine.inspectRules(cell: "TOP", layer: [1, 0], grid: 0, minWidth: 500, minSpace: 0)
        precondition(partial.checked == 1 && partial.skipped == 4 && !partial.truncated && partial.issues.isEmpty)

        let layer = [4, 2]
        _ = try await engine.draw(cell: "TOP", layer: layer, kind: "rectangle", points: [[0, 0], [40, 200]])
        let drawn = try await engine.draw(cell: "TOP", layer: layer, kind: "rectangle",
                                          points: [[65, 0], [185, 200]])
        let report = try await engine.inspectRules(cell: "TOP", layer: layer, grid: 10, minWidth: 50, minSpace: 30)
        precondition(!report.truncated && report.checked == 2 && report.skipped == 0 && report.issues.count == 3)
        let grid = report.issues.first { $0.rule == "off_grid" }!
        precondition(grid.elements == [6] && grid.actual == 5 && grid.required == 10)
        let width = report.issues.first { $0.rule == "width" }!
        precondition(width.elements == [5] && width.actual == 40 && width.required == 50)
        precondition(width.bounds == [0, 0, 40, 200])
        let space = report.issues.first { $0.rule == "space" }!
        precondition(space.elements.sorted() == [5, 6] && space.actual == 25 && space.required == 30)
        precondition(space.bounds == [0, 0, 185, 200])
        let clean = try await engine.inspectRules(cell: "TOP", layer: layer, grid: 0, minWidth: 40, minSpace: 25)
        precondition(!clean.truncated && clean.issues.isEmpty)
        let back = try await engine.undo()
        precondition(back.canRedo && back.revision != drawn.revision)
        let redone = try await engine.redo()
        precondition(redone.revision == drawn.revision)

        _ = try await engine.duplicate(cell: "TOP", elements: [5], columns: 257, rows: 1, dx: -100, dy: 0)
        let limited = try await engine.inspectRules(cell: "TOP", layer: layer, grid: 0, minWidth: 50, minSpace: 0)
        precondition(limited.truncated && limited.issues.count == 256)
        let undone = try await engine.undo()
        precondition(undone.revision == drawn.revision)
    }

    static func testSnapPoints(engine: Engine) async throws {
        _ = try await engine.newLayout()
        // A Double cannot preserve the low bit of this odd origin.
        let x = 9_100_000_000_000_001, y = -x
        _ = try await engine.draw(cell: "TOP", layer: [1, 0], kind: "path",
                                  points: [[x, y], [x + 300, y], [x + 300, y + 151]], width: 20)
        let window = [x - 100, y - 100, x + 500, y + 500]
        let frame = try await engine.frame(cell: "TOP", window: window, scale: 1)
        precondition(frame.snapTruncated == false && frame.items.count == 1)
        // Only the horizontal segment has an integral midpoint. The stroked
        // outline carries no editable vertices and provides no snap targets.
        let targets = [[x, y, 0, 0], [x + 300, y, 0, 0], [x + 300, y + 151, 0, 0], [x + 150, y, 0, 1]]
        precondition(Set(frame.snapPoints ?? []) == Set(targets))
        let hidden = try await engine.frame(cell: "TOP", window: window, layers: [], scale: 1)
        precondition(hidden.items.isEmpty && (hidden.snapPoints ?? []).isEmpty)
    }

    static func testPlacement(engine: Engine) async throws {
        _ = try await engine.newLayout()
        let parameters = RingParameters(layer: [7, 1], radius: 5000, width: 500, gap: 200, length: 16000)
        let inserted = try await engine.ringPCell(cell: "TOP", center: [1000, -500], parameters: parameters)
        let first = try await engine.instance(cell: "TOP", element: 0)
        precondition(first.origin == [1000, -500] && first.angle == 0 && !first.mirror && !first.array)
        precondition(first.magnification == 1 && first.pcell?.layer == [7, 1] && first.pcell?.gap == 200)
        precondition(inserted.cells.count == 2 && inserted.topCells == ["TOP"])
        let window = [-10000, -10000, 34000, 10000]
        let placed = try await engine.frame(cell: "TOP", window: window, scale: 1)
        precondition(placed.items.count == 5 && (placed.snapPoints ?? []).isEmpty)
        precondition(placed.items.allSatisfy { $0.instanceElement == 0 && $0.editable != true })
        let child = try await engine.frame(cell: first.target, window: window, scale: 1)
        precondition(child.snapPoints?.contains([-8000, -5950, 4, 0]) == true)

        let report = try await engine.drc(cell: "TOP", layer: [7, 1], grid: 0, minWidth: 0,
                                          minSpace: 0, minArea: 8_100_000)
        precondition(report.checked == 5 && report.skipped == 0 && !report.truncated)
        let bus = report.issues.first { $0.rule == "area" && $0.actual == 8_000_000 }!
        precondition(bus.required == 8_100_000 && bus.bounds == [-7000, -6450, 9000, -5950])
        precondition(bus.sources?.contains(where: { $0.contains(first.target) }) == true)

        _ = try await engine.place(cell: "TOP", target: first.target, origin: [24000, 1000], angle: 90, mirror: true)
        let second = try await engine.instance(cell: "TOP", element: 1)
        precondition(second.origin == [24000, 1000] && second.angle == 90 && second.mirror)
        precondition(second.target == first.target && !second.array && second.magnification == 1)
        let rotated = try await engine.frame(cell: "TOP", window: window, scale: 1)
        // Mirror about X before rotating left sends (x,y) to (y,x).
        precondition(rotated.items.contains {
            $0.instanceElement == 1 && $0.points.contains([18050, -7000]) && $0.points.contains([18550, 9000])
        })
        let moved = try await engine.place(cell: "TOP", target: first.target, origin: [25000, 0],
                                           angle: 0, mirror: false, element: 1)
        let movedInfo = try await engine.instance(cell: "TOP", element: 1)
        precondition(movedInfo.origin == [25000, 0] && movedInfo.angle == 0 && !movedInfo.mirror)
        do {
            _ = try await engine.place(cell: first.target, target: "TOP", origin: [0, 0], angle: 0, mirror: false)
            fatalError("Accepted a cycle in the placement hierarchy")
        } catch is EngineError {}

        // Editing one reference to a shared generator must not change its sibling.
        let changed = RingParameters(layer: [7, 1], radius: 5200, width: 600, gap: 300, length: 18000)
        let updated = try await engine.ringPCell(cell: "TOP", center: [-500, 250], parameters: changed, element: 0)
        let edited = try await engine.instance(cell: "TOP", element: 0)
        let sibling = try await engine.instance(cell: "TOP", element: 1)
        precondition(edited.target != first.target && edited.origin == [-500, 250])
        precondition(edited.pcell?.gap == 300 && sibling.target == first.target && sibling.origin == [25000, 0])
        let before = try await engine.undo()
        precondition(before.revision == moved.revision)
        let original = try await engine.instance(cell: "TOP", element: 0)
        precondition(original.target == first.target && original.pcell?.radius == 5000)
        let redone = try await engine.redo()
        precondition(redone.revision == updated.revision)
        let removed = try await engine.removeInstance(cell: "TOP", element: 1)
        precondition(removed.cells.contains { $0.name == first.target })
        let single = try await engine.frame(cell: "TOP", window: window, scale: 1)
        precondition(single.items.count == 5 && single.items.allSatisfy { $0.instanceElement == 0 })
        let restored = try await engine.undo()
        precondition(restored.revision == updated.revision)

        let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: false)
        defer { try? FileManager.default.removeItem(at: directory) }
        let copies = ["oas", "gds"].map { directory.appendingPathComponent("rings." + $0) }
        for copy in copies { _ = try await engine.saveAs(copy) }
        for copy in copies {
            _ = try await engine.open(copy)
            // Readers can reorder references. Resolve the edited record from
            // the reopened hierarchy before checking its saved parameters.
            let frame = try await engine.frame(cell: "TOP", window: window, scale: 1)
            let element = frame.items.first { $0.cell == edited.target }!.instanceElement!
            let loaded = try await engine.instance(cell: "TOP", element: element)
            precondition(loaded.origin == edited.origin && loaded.pcell?.layer == changed.layer)
            precondition(loaded.pcell?.radius == changed.radius && loaded.pcell?.width == changed.width)
            precondition(loaded.pcell?.gap == changed.gap && loaded.pcell?.length == changed.length)
        }
    }
}
