import CoreGraphics
import Foundation

@main
struct Smoke {
    static func main() async throws {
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
        print("macOS smoke passed: bundled worker, OASIS, GDSII, visibility, camera, ruler, preflight and comparison.")
    }
}
