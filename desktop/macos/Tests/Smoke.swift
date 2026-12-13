import CoreGraphics
import Foundation

@main
struct Smoke {
    static func main() async throws {
        let root = URL(fileURLWithPath: FileManager.default.currentDirectoryPath)
        let app = root.appendingPathComponent("target/desktop/layouttk.app/Contents")
        let engine = try Engine(binary: app.appendingPathComponent("Helpers/layouttk-engine"))
        var design = Design()
        design.layers += [[7, 2], [8, 0]]
        let boxShape = DesignShape(layer: [1, 0], points: [[1000, 500], [0, 0]])
        let polygon = DesignShape(layer: [7, 2], points: [[0, 0], [400, 0], [0, 200]])
        design.shapes = [boxShape.moved(dx: -1500, dy: 200), polygon]
        let reopened = try Design(data: JSONEncoder().encode(design))
        precondition(reopened == design && reopened.shapes[0].bounds == [-1500, 200, -500, 700])
        precondition(!DesignShape(layer: [1, 0], points: [[0, 0], [1, 1], [2, 2]]).valid)
        let writer = app.appendingPathComponent("Helpers/layouttk-create")
        let scratch = root.appendingPathComponent("target/desktop/editor-smoke")
        try FileManager.default.createDirectory(at: scratch, withIntermediateDirectories: true)
        for ext in ["oas", "gds"] {
            let url = scratch.appendingPathComponent("TOP." + ext)
            try reopened.export(to: url, binary: writer)
            let result = try await engine.open(url)
            precondition(result.topCells == ["TOP"] && result.layers.count == 2)
            precondition(result.cells.first?.bounds == [-1500, 0, 400, 700])
            let before = try Data(contentsOf: url)
            var bad = design
            bad.shapes[0].points[0] = [0]
            do {
                try bad.export(to: url, binary: writer)
                fatalError("Invalid design accepted")
            } catch {
                let after = try Data(contentsOf: url)
                precondition(after == before)
            }
        }
        design.makeCell(from: design.shapes[0], name: "PAD")
        design.shapes.append(DesignShape(layer: [1, 0], detail: .instance("PAD"), points: [[2000, 3000]]))
        design.shapes.append(DesignShape(layer: [7, 2], detail: .path(120),
                                         points: [[0, 0], [0, 500], [500, 500]]))
        design.shapes.append(DesignShape(layer: [8, 0], detail: .text("IN"), points: [[50, 70]]))
        let project = scratch.appendingPathComponent("hierarchy.ltkdesign")
        try JSONEncoder().encode(design).write(to: project, options: .atomic)
        let hierarchy = try Design(data: Data(contentsOf: project))
        precondition(hierarchy == design && hierarchy.placed(hierarchy.shapes[0])[0].bounds == [-1500, 200, -500, 700])
        for ext in ["oas", "gds"] {
            let url = scratch.appendingPathComponent("hierarchy." + ext)
            try hierarchy.export(to: url, binary: writer)
            let result = try await engine.open(url)
            precondition(result.topCells == ["TOP"] && result.layers.count == 3 && result.cells.count == 2)
        }
        let grid = DesignGrid(nm: 0.5)
        precondition(grid.units("-1.5") == -3 && grid.format(7) == "3.5" && grid.units("0.25") == nil)
        precondition(DesignGrid(nm: 0.1).units("0.3") == 3 && !DesignGrid(nm: 0).valid)
        precondition(Design.initialLayers("1/0, 7/2") == [[1, 0], [7, 2]])
        precondition(Design.initialLayers("1/0 1/0") == nil && Design.initialLayers("1/") == nil)
        precondition(DesignGeometry.square(from: [1, 5], to: [-1, 10]) == [-4, 10])
        precondition(RulerDirection.hvd.constrain([7, -5], from: [1, -1]) == [6, -6])
        precondition(RulerDirection.hv.constrain([7, -5], from: [1, -1]) == [7, -1])
        let edge = [[CGPoint.zero, CGPoint(x: 60, y: 0)]]
        precondition(DesignGeometry.nearest(CGPoint(x: 4, y: 3), contours: edge) == .zero)
        precondition(DesignGeometry.nearest(CGPoint(x: 20, y: 3), contours: edge) == CGPoint(x: 20, y: 0))
        precondition(DesignGeometry.nearest(CGPoint(x: 20, y: 20), contours: edge) == nil)
        var reduced = hierarchy
        reduced.deleteLayer([1, 0])
        precondition(reduced.shapes.filter { $0.target == "PAD" }.count == 2)
        precondition(!reduced.shapes.contains { $0.layer == [1, 0] })
        let restored = try Design(data: JSONEncoder().encode(reduced))
        precondition(restored == reduced)
        var fine = Design(grid: grid, top: "FINE", layers: [[1, 0], [7, 2]])
        fine.shapes = [boxShape, polygon]
        let fineProject = try Design(data: JSONEncoder().encode(fine))
        precondition(fineProject.grid == grid)
        for ext in ["oas", "gds"] {
            let url = scratch.appendingPathComponent("fine." + ext)
            try fineProject.export(to: url, binary: writer)
            let result = try await engine.open(url)
            precondition(abs(result.dbuNm - 0.5) < 1e-10 && result.topCells == ["FINE"])
        }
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
        for op in ["doctor", "repair", "optimize"] {
            let preview = try await engine.maintenance(op)
            precondition(preview.recordsBefore > 0 && preview.recordsAfter <= preview.recordsBefore)
        }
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
