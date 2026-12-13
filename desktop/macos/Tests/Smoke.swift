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
        print("macOS smoke passed: canvas palettes, bundled worker, OASIS, GDSII, visibility, camera, ruler, preflight, comparison, editing, undo/redo and Save As.")
    }

    static func testCanvasAppearance() {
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
}
