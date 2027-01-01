import CoreGraphics
import Foundation

@main
struct Smoke {
    static func main() async throws {
        let sample = [53000, 121000, 108000, 151000]
        for raw in ["--window=53000,121000,108000,151000", "53000 121000 108000 151000",
                    "53000， 121000，108000，151000"] {
            precondition(Viewport.parseArea(raw) == sample)
        }
        precondition(Viewport.parseArea("-9223372036854775808,-2,9223372036854775807,+3") == [Int.min, -2, Int.max, 3])
        for bad in ["0,0,0,1", "1 2 3", "1.5,1,3,4", "1,,2,3,4", "0 1 2 9223372036854775808"] {
            precondition(Viewport.parseArea(bad) == nil)
        }
        let root = URL(fileURLWithPath: FileManager.default.currentDirectoryPath)
        let bundle = ProcessInfo.processInfo.environment["LAYOUTTK_TEST_APP"] ?? "target/desktop/layouttk.app"
        let app = URL(fileURLWithPath: bundle, relativeTo: root).appendingPathComponent("Contents")
        precondition(InterfaceLanguage.system.resolved(preferred: ["zh-CN"]) == .chinese)
        precondition(InterfaceLanguage.system.resolved(preferred: ["en-US"]) == .english)
        precondition(InterfaceLanguage.chinese.resolved(preferred: ["en-US"]) == .chinese)
        let resources = app.appendingPathComponent("Resources")
        for name in ["lockup-light", "lockup-dark", "photonic", "inverter"] {
            let data = try Data(contentsOf: resources.appendingPathComponent(name + ".png"))
            precondition(data.starts(with: [137, 80, 78, 71, 13, 10, 26, 10]))
        }
        for (tag, title) in [("en", "Select"), ("zh-Hans", "选择")] {
            let bundle = Bundle(url: resources.appendingPathComponent(tag + ".lproj"))!
            precondition(bundle.localizedString(forKey: "Inspect", value: nil, table: nil) == title)
            precondition(bundle.localizedString(forKey: "TOP", value: "TOP", table: nil) == "TOP")
        }
        print("Verified UI languages, system fallback and launcher artwork")
        let engine = try Engine(binary: app.appendingPathComponent("Helpers/layouttk-engine"))
        let rows = [Layer(number: 1, datatype: 0, name: "Core"),
                    Layer(number: 1, datatype: 10, name: "Port"),
                    Layer(number: 10, datatype: 0, name: "Core pad")]
        precondition(Layer.search("1", in: rows) == Array(rows.prefix(2)))
        precondition(Layer.search("1/0， 1/10 1/0", in: rows) == Array(rows.prefix(2)))
        precondition(Layer.search("1/0 10/0", in: rows) == [rows[0], rows[2]])
        precondition(Layer.search("CORE", in: rows) == [rows[0], rows[2]])
        precondition(Layer.search("12/0", in: rows).isEmpty)
        precondition(Layer.search("  ", in: rows) == rows)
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
        try await checkProjectClips(hierarchy, helpers: app.appendingPathComponent("Helpers"), scratch: scratch)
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
        let profile = scratch.appendingPathComponent(UUID().uuidString + ".lyp")
        defer { try? FileManager.default.removeItem(at: profile) }
        let visible = [[1, 0], [1, 10]]
        let html = scratch.appendingPathComponent(UUID().uuidString + ".html")
        defer { try? FileManager.default.removeItem(at: html) }
        let scene = try await engine.export3D(to: html, cell: top, window: box, layers: visible)
        let mesh = try await engine.mesh3D(cell: top, window: box, layers: visible)
        precondition(mesh.valid && mesh.layers.map(\.pair) == visible && mesh.window == box)
        precondition(mesh.bytes?.count == mesh.byteLength && mesh.triangles == scene.triangles)
        precondition(mesh.vertices == scene.vertices && mesh.shapes == scene.shapes)
        let htmlData = try Data(contentsOf: html)
        precondition(scene.layers == visible && scene.triangles > 0 && scene.window == box)
        precondition(htmlData.count == scene.sizeBytes && String(decoding: htmlData, as: UTF8.self).contains("id=\"scene\""))
        let snapshot = try await engine.exportLayers(to: profile, layers: visible)
        precondition(snapshot.layers.filter { $0.visible == true }.map(\.id) == visible)
        let loaded = try await engine.layerView(profile)
        precondition(loaded.matched == info.layers.count && loaded.unused == 0)
        precondition(loaded.layers.first?.color == "#55D9F6")
        let reset = try await engine.layerView(nil)
        precondition(reset.layers.allSatisfy { $0.visible == true })
        let clip = scratch.appendingPathComponent(UUID().uuidString + ".svg")
        defer { try? FileManager.default.removeItem(at: clip) }
        let export = try await engine.exportSVG(to: clip, cell: top, window: box,
                                                layers: [[1, 0], [1, 10]], labels: true, transparent: true)
        let raw = try Data(contentsOf: clip)
        let drawing = String(decoding: raw, as: UTF8.self)
        precondition(export.window == box && export.sizeBytes == raw.count)
        precondition(export.layers == [[1, 0], [1, 10]] && export.labels > 0 && export.paths > 0)
        precondition(drawing.contains(">opt1</text>") && !drawing.contains("layer-998-0"))
        precondition(!drawing.contains("id=\"background\""))
        do {
            _ = try await engine.exportSVG(to: clip, cell: top, window: box,
                                           layers: [[1, 0]], labels: false, transparent: false)
            fatalError("Overwrote an existing SVG")
        } catch is EngineError { }
        let after = try Data(contentsOf: clip)
        precondition(raw == after)
        for op in ["doctor", "repair", "optimize"] {
            let preview = try await engine.maintenance(op)
            precondition(preview.recordsBefore > 0 && preview.recordsAfter <= preview.recordsBefore)
        }
        let check = try await engine.check("gds")
        precondition(!check.canWrite && check.diagnostics.count == 29)
        let options = CopyOptions(expand: true)
        let expanded = try await engine.check("gds", options: options)
        precondition(expanded.canWrite && expanded.expansion?.emittedRecords == 88)
        let copy = scratch.appendingPathComponent(UUID().uuidString + ".gds.gz")
        defer { try? FileManager.default.removeItem(at: copy) }
        let delivery = try await engine.exportCopy(to: copy, options: options)
        precondition(delivery.expansion?.emittedRecords == 88)
        let verified = try await engine.compare(copy, cell: top)
        precondition(verified.geometryEqual && !verified.storedEqual)
        let pin = pins.items.first { $0.text == "opt1" }!
        let edit = CopyOptions(edit: .init(cell: pin.cell, element: pin.element, expected: "opt1", text: "OUTPUT"))
        let editedFile = scratch.appendingPathComponent(UUID().uuidString + ".oas")
        defer { try? FileManager.default.removeItem(at: editedFile) }
        _ = try await engine.exportCopy(to: editedFile, options: edit)
        let changed = try await engine.compare(editedFile, cell: top)
        precondition(changed.geometryEqual && changed.cellDifferences.contains { $0.texts })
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
        let fineView = Viewport(anchor: [large, -large], dbuPerPoint: 0.125, size: CGSize(width: 800, height: 600))
        let a = CGPoint(x: 391, y: 283), b = CGPoint(x: 417, y: 309)
        precondition(fineView.clipWindow(from: a, to: b) == [large - 2, -large - 3, large + 3, -large + 2])
        precondition(fineView.clipWindow(from: b, to: a) == fineView.clipWindow(from: a, to: b))
        precondition(fineView.clipWindow(from: .zero, to: CGPoint(x: 2, y: 40)) == nil)
        precondition(fineView.clipWindow(from: CGPoint(x: -10, y: 0), to: b)?.first == large - 50)
        precondition(Measurement(start: [10_000, 20_000], end: [12_350, 20_000]).length == 2350)
        let gds = root.appendingPathComponent("tests/fixtures/public_layouts/sky130-inv.gds")
        let sky = try await engine.open(gds)
        precondition(sky.topCells == ["sky130_fd_sc_hd__inv_1"])
        let marker = root.appendingPathComponent("docs/downloads/vertex/change.lyrdb")
        let review = try await engine.markers(marker)
        precondition(review.located == 1 && review.unlocated == 0 && review.nextOffset == nil)
        precondition(review.locations.first?.cell == sky.topCells[0])
        precondition(review.locations.first?.bounds == [1010, 1485, 1020, 2485])
        let strict = try await engine.check("oas")
        precondition(!strict.canWrite && strict.diagnostics.contains { $0.severity == "error" })
        let anchors = CopyOptions(anchors: true)
        let projected = try await engine.check("oas", options: anchors)
        precondition(projected.canWrite && projected.textChanges?.changedLabels == 8)
        let anchorFile = scratch.appendingPathComponent(UUID().uuidString + ".oas")
        defer { try? FileManager.default.removeItem(at: anchorFile) }
        _ = try await engine.exportCopy(to: anchorFile, options: anchors)
        let anchorDiff = try await engine.compare(anchorFile, cell: sky.topCells[0])
        precondition(anchorDiff.geometryEqual && !anchorDiff.storedEqual)
        do {
            _ = try await engine.open(root.appendingPathComponent("Cargo.toml"))
            fatalError("Malformed file unexpectedly accepted")
        } catch is EngineError { }
        let same = try await engine.compare(gds, cell: sky.topCells[0])
        precondition(same.geometryEqual && same.storedEqual)
        print("macOS smoke passed: editor, OASIS, GDSII, layers, SVG clip, camera, ruler, preflight and comparison.")
    }

    static func checkProjectClips(_ source: Design, helpers: URL, scratch: URL) async throws {
        let view = Viewport(dbuPerPoint: 2.5, size: .init(width: 240, height: 180))
        let box = CGRect(x: 50.25, y: 5.25, width: 150.5, height: 61.75)
        let flipped = CGRect(x: box.maxX, y: box.maxY, width: -box.width, height: -box.height)
        precondition(view.designClipWindow(box) == [-175, 57, 202, 212])
        precondition(view.designClipWindow(flipped) == view.designClipWindow(box))
        // Round-off at the exact 57 and 202 DBU edges must not enlarge a clip.
        let edges = CGRect(x: 50.2, y: 5.4, width: 150.6, height: 61.8)
        precondition(view.designClipWindow(edges) == [-175, 57, 202, 212])
        let wider = CGRect(x: 50.2, y: 5.4, width: 150.6000001, height: 61.8000001)
        precondition(view.designClipWindow(wider) == [-175, 56, 203, 212])
        precondition(view.designClipWindow(CGRect(x: 10, y: 30, width: 2, height: 55)) == nil)
        var project = source
        project.layers = [[8, 0], [12, 0], [7, 2], [1, 0]]
        let layers = project.clipLayers(in: nil, hidden: [[7, 2]])
        precondition(layers == [[8, 0], [1, 0]])
        precondition(project.clipLayers(in: "PAD", hidden: []) == [[1, 0]])
        let clip = scratch.appendingPathComponent(UUID().uuidString + ".svg")
        defer { try? FileManager.default.removeItem(at: clip) }
        let result = try await project.exportSVG(to: clip, child: nil, layers: layers,
            window: [-1400, -400, 2500, 3300], labels: true, transparent: true, helpers: helpers)
        precondition(result.paths == 2 && result.labels == 1 && Set(result.layers) == Set(layers))
        let xml = try String(contentsOf: clip, encoding: .utf8)
        precondition(xml.contains("#59E2AC") && xml.contains("#55D9F6") && !xml.contains("background"))
        precondition(!xml.contains("layer-7-2") && !xml.contains("layer-12-0"))
        let html = scratch.appendingPathComponent(UUID().uuidString + ".html")
        defer { try? FileManager.default.removeItem(at: html) }
        let scene = try await project.export3D(to: html, child: nil, layers: layers,
            window: [-1400, -400, 2500, 3300], helpers: helpers)
        // Only the boxes have physical area. Hidden paths and text add no solids.
        precondition(scene.cell == project.top && scene.layers == [[1, 0]] && scene.shapes == 2)
        let mesh = try await project.mesh3D(child: nil, layers: layers, window: scene.window, helpers: helpers)
        precondition(mesh.valid && mesh.cell == project.top && mesh.layers.map(\.pair) == scene.layers)
        precondition(mesh.layers.first?.color == "#59E2AC" && mesh.triangles == scene.triangles)
        let page = try String(contentsOf: html, encoding: .utf8)
        precondition(page.contains("#59E2AC"))
        do {
            _ = try await project.exportSVG(to: clip, child: "PAD", layers: [[1, 0]],
                window: [120, 15, 650, 325], labels: false, transparent: false, helpers: helpers)
            fatalError("Replaced an existing project clip")
        } catch {
            let after = try String(contentsOf: clip, encoding: .utf8)
            precondition(after == xml)
        }
        try FileManager.default.removeItem(at: clip)
        let local = try await project.exportSVG(to: clip, child: "PAD", layers: [[1, 0]],
            window: [120, 15, 650, 325], labels: false, transparent: false, helpers: helpers)
        precondition(local.paths == 1 && local.labels == 0 && local.window == [120, 15, 650, 325])
        let childSVG = try String(contentsOf: clip, encoding: .utf8)
        precondition(childSVG.contains("viewBox=\"0 0 530 310\"") && childSVG.contains("<title>PAD</title>"))
        print("Verified project SVG in both drag directions, placed and local coordinates, palette and hidden layers")
    }
}
