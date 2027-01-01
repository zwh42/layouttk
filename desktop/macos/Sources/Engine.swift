import Foundation

struct Layer: Codable, Hashable, Identifiable, Sendable {
    static let palette = [
        0x55D9F6, 0xB199FF, 0xFFCB70, 0x59E2AC, 0xFF8789, 0x81A6FF,
        0x82A0BE, 0xE2F29D, 0xDE97E9, 0x72D0C0, 0xFEA07A, 0x95C1FF
    ]

    let number: Int
    let datatype: Int
    var name: String?
    var color: String?
    var visible: Bool?
    var id: [Int] { [number, datatype] }
    var label: String { "\(number)/\(datatype)" }

    /// The sidebar searches displayed pairs, never the canvas or file itself.
    static func search(_ query: String, in layers: [Layer]) -> [Layer] {
        if query.isEmpty { return layers }
        let matches = matcher(query)
        return layers.filter { matches($0.number, $0.datatype, $0.name) }
    }

    static func matcher(_ query: String) -> (Int, Int, String?) -> Bool {
        let words = query.split { $0.isWhitespace || $0 == "," || $0 == "，" }
        if words.isEmpty { return { _, _, _ in true } }
        var numeric = Set<String>(), names = [String]()
        for word in words {
            if word.utf8.allSatisfy({ (48...57).contains($0) || $0 == 47 }) {
                numeric.insert(String(word))
            } else {
                names.append(word.lowercased())
            }
        }
        return { number, datatype, name in
            let n = String(number)
            if numeric.contains(n) || numeric.contains(n + "/") || numeric.contains("\(n)/\(datatype)") { return true }
            guard let name = name?.lowercased() else { return false }
            return names.contains { name.contains($0) }
        }
    }
}

struct Cell: Codable, Identifiable, Sendable {
    let name: String
    let bounds: [Int]?
    let dependencies: [String]
    var id: String { name }
}

struct Inventory: Decodable, Sendable {
    let dbuNm: Double
    let dbuPm: Int?
    let topCells: [String]
    let cells: [Cell]
    var layers: [Layer]
    var readOnly: Bool?
}

struct LayerCount: Decodable, Identifiable, Sendable {
    let number, datatype, shapes, texts: Int
    var id: [Int] { [number, datatype] }
    var label: String { "\(number)/\(datatype)" }
}

struct LayerScan: Decodable, Sendable {
    let format, stamp: String
    let dbuNm: Double
    let cells: Int
    let layers: [LayerCount]
}

struct LayerViewReport: Decodable, Sendable {
    let layers: [Layer]
    let matched, unused: Int
}

struct MarkerReport: Decodable, Sendable {
    let located, unlocated, unmatchedCells, unsupportedValues: Int
    let nextOffset: Int?
    let locations: [Comparison.Location]
}

struct OccurrenceStep: Decodable, Hashable, Sendable {
    let cell: String
    let element: Int
    let member: UInt64

    init(from decoder: Decoder) throws {
        var row = try decoder.unkeyedContainer()
        cell = try row.decode(String.self)
        element = try row.decode(Int.self)
        member = try row.decode(UInt64.self)
    }
    var triple: [Any] { [cell, element, member] }
}

struct DrawItem: Decodable, Sendable {
    let kind: String
    let layer: [Int]
    let points: [[Int]]
    let text: String?
    let cell: String
    let element: Int
    let path: String
    let localBounds: [Int]?
    var occurrence: [OccurrenceStep]?

    struct Key: Hashable {
        let cell: String
        let index: Int
        let path: String
        let kind: String
        var occurrence: [OccurrenceStep]?
    }
    var key: Key { Key(cell: cell, index: element, path: path, kind: kind, occurrence: occurrence) }
}

struct SVGReport: Decodable, Sendable {
    let paths, labels, hiddenLabels, vertices, sizeBytes: Int
    let window: [Int]
    let layers: [[Int]]
}

struct View3DReport: Decodable, Sendable {
    let cell: String
    let shapes, vertices, triangles, sizeBytes: Int
    let window: [Int]
    let layers: [[Int]]
}

struct MeshLayer: Decodable, Sendable {
    let pair: [Int]
    let name: String?
    let color: String
    let shapes, boxes, caps, edges: Int
    let bottomNm, thicknessNm, opacity: Double
    var byteCount: Int { 16 * (boxes + edges) + 24 * caps }
}

struct Mesh3D: Decodable, Sendable {
    let encoding, cell: String
    let window: [Int]
    let dbuNm: Double
    let explicitHeights: Bool
    let shapes, vertices, triangles, byteLength: Int
    let layers: [MeshLayer]
    var bytes: Data?

    var valid: Bool {
        encoding == "xy-f32le-v1" && (1...32 * 1024 * 1024).contains(byteLength)
            && window.count == 4 && dbuNm > 0 && (1...4096).contains(layers.count)
            && layers.allSatisfy { layer in
                layer.pair.count == 2 && layer.thicknessNm > 0
                    && [layer.boxes, layer.caps, layer.edges].allSatisfy { (0...2_097_152).contains($0) }
            }
            && layers.reduce(0, { $0 + $1.byteCount }) == byteLength
    }
}

struct Frame: Decodable, Sendable {
    let items: [DrawItem]
    let truncated: Bool
}

struct PolygonInfo: Decodable, Identifiable, Sendable {
    let cell: String
    let layer: [Int]
    let element, properties: Int
    let points: [[Int]]
    let referenced, repeated: Bool
    var occurrence: [OccurrenceStep]?
    var id: Int { element }
    var shared: Bool { referenced || repeated }
}

struct PolygonChange: Sendable {
    let cell: String
    let layer: [Int]
    let original: PolygonInfo?
    let points: [[Int]]?
    var occurrence: [OccurrenceStep]?

    var fields: [String: Any] {
        var data: [String: Any] = ["cell": cell, "layer": layer,
            "action": original == nil ? "add" : points == nil ? "delete" : "replace"]
        if let original {
            data["element"] = original.element
            data["expected"] = original.points
        }
        if let points { data["points"] = points }
        return data
    }
}

struct EditReport: Decodable, Sendable {
    let revision: Int
    let canUndo, canRedo, modified: Bool
    let focusCell: String
    let focusElement: Int?
    let focusOccurrence: [OccurrenceStep]?
    let cells: [Cell]
    let layers: [Layer]
}

struct MaintenanceReport: Decodable, Sendable {
    struct Example: Decodable, Sendable {
        let cell, code: String
        let element: Int?
    }
    let recordsBefore, recordsAfter, removedDuplicates, removedVertices, compactedRuns: Int
    let findings: [String: Int]
    let examples: [Example]
}

struct CopyOptions: Sendable, Equatable {
    struct Edit: Sendable, Equatable {
        let cell: String
        let element: Int
        let expected, text: String
    }
    var expand = false
    var anchors = false
    var edit: Edit?

    var arguments: [String: Any] {
        var args: [String: Any] = [:]
        if expand { args["expand_repetitions"] = 100_000 }
        if anchors { args["oas_text_anchors"] = true }
        if let edit {
            args["label_edit"] = ["cell": edit.cell, "element": edit.element,
                                  "expected": edit.expected, "text": edit.text] as [String: Any]
        }
        return args
    }
}

struct Preflight: Decodable, Sendable {
    struct Expansion: Decodable, Sendable { let emittedRecords, preservedArrays: Int }
    let expansion: Expansion?
    struct TextChanges: Decodable, Sendable { let changedLabels: Int }
    let textChanges: TextChanges?
    struct Diagnostic: Decodable, Sendable {
        let severity: String
        let cell: String?
        let field: String
        let reason: String
    }
    let canWrite: Bool
    let diagnostics: [Diagnostic]
}

struct Comparison: Decodable, Sendable {
    struct CellDifference: Decodable, Sendable {
        let cell: String
        let missing, texts, placements, shapes, properties: Bool
        var details: String {
            [(missing, localText("Missing cell")), (texts, localText("Labels")),
             (placements, localText("Instances")), (shapes, localText("Shapes")),
             (properties, localText("Properties"))]
                .filter { $0.0 }.map { $0.1 }.joined(separator: " · ")
        }
    }
    struct LayerDifference: Decodable, Sendable {
        let layer: Layer
        let differingContours: Int
    }
    struct Location: Decodable, Sendable {
        let cell: String
        let bounds: [Int]
        let description: String
        var title: String {
            if description.hasPrefix("XOR on ") { return localText("XOR on \(String(description.dropFirst(7)))") }
            if description.hasPrefix("Text on ") { return localText("Text on \(String(description.dropFirst(8)))") }
            return description
        }
    }
    let geometryEqual, storedEqual, libraryPropertiesDiffer: Bool
    let layerDifferences: [LayerDifference]
    let cellDifferences: [CellDifference]
    let locations: [Location]?
}

struct EngineError: LocalizedError {
    let message: String
    var errorDescription: String? { localMessage(message) }
}

private struct Reply<T: Decodable>: Decodable {
    let id: Int
    let ok: Bool
    let report: T?
    let error: String?
}

// One private process per open file. Only this serial actor touches the pipes.
// Keep the active document and its index until a replacement has opened successfully.
actor Engine {
    private let process = Process()
    private let stdin = Pipe(), stdout = Pipe()
    private var nextID = 0

    init(binary: URL) throws {
        process.executableURL = binary
        process.standardInput = stdin
        process.standardOutput = stdout
        try process.run()
    }

    deinit {
        if process.isRunning { process.terminate() }
    }

    private func request<T: Decodable>(_ op: String, _ payload: [String: Any],
                                       binary: ((inout T, Data, FileHandle) throws -> Void)? = nil) throws -> T {
        guard process.isRunning else { throw EngineError(message: "Engine stopped. Reopen the document.") }
        nextID += 1
        var params = payload
        params["op"] = op
        params["id"] = nextID
        var data = try JSONSerialization.data(withJSONObject: params)
        data.append(10)
        try stdin.fileHandleForWriting.write(contentsOf: data)
        let input = stdout.fileHandleForReading
        var line = Data(), tail = Data()
        // A mesh reply can share a pipe read with binary coordinates, including
        // arbitrary LF bytes. No second request runs until this frame is consumed.
        while true {
            let chunk = input.availableData
            guard !chunk.isEmpty else { throw EngineError(message: "The layout engine closed unexpectedly.") }
            guard line.count + chunk.count <= 128 * 1024 * 1024 else {
                self.process.terminate()
                throw EngineError(message: "Response exceeded 128 MiB. Reopen a smaller layout.")
            }
            if let end = chunk.firstIndex(of: 10) {
                line.append(chunk[..<end])
                tail = Data(chunk[(end + 1)...])
                break
            }
            line.append(chunk)
        }
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        let reply = try decoder.decode(Reply<T>.self, from: line)
        guard reply.id == nextID, reply.ok, var result = reply.report else {
            throw EngineError(message: reply.error ?? "Invalid reply from the layout engine.")
        }
        try binary?(&result, tail, input)
        return result
    }

    func open(_ file: URL) throws -> Inventory {
        try request("open", ["path": file.path])
    }

    func scanLayers(_ file: URL) throws -> LayerScan {
        try request("scan_layers", ["path": file.path])
    }

    func openLayers(_ file: URL, layers: [[Int]], stamp: String) throws -> Inventory {
        try request("open_layers", ["path": file.path, "layers": layers, "stamp": stamp])
    }

    func polygon(cell: String, element: Int) throws -> PolygonInfo {
        try request("polygon_info", ["cell": cell, "element": element])
    }

    func markers(_ url: URL, offset: Int = 0) throws -> MarkerReport {
        try request("markers", ["path": url.path, "offset": offset])
    }

    func change(_ change: PolygonChange, revision: Int, confirmed: Bool) throws -> EditReport {
        var body: [String: Any] = ["revision": revision, "change": change.fields, "confirm_shared": confirmed]
        if let path = change.occurrence { body["occurrence"] = path.map(\.triple) }
        return try request("edit_polygon", body)
    }

    func history(redo: Bool, revision: Int) throws -> EditReport {
        try request(redo ? "redo" : "undo", ["revision": revision])
    }

    func frame(cell: String, window: [Int], layers: [[Int]]? = nil, scale: Double) throws -> Frame {
        var args: [String: Any] = ["cell": cell, "window": window, "dbu_per_pixel": scale]
        if let layers { args["layers"] = layers }
        return try request("frame", args)
    }

    func layerView(_ url: URL?) throws -> LayerViewReport {
        try request("layer_view", url.map { ["path": $0.path] } ?? [:])
    }

    func exportLayers(to url: URL, layers: [[Int]]) throws -> LayerViewReport {
        try request("export_layers", ["path": url.path, "layers": layers])
    }

    func mesh3D(cell: String, window: [Int], layers: [[Int]]) throws -> Mesh3D {
        try request("mesh_3d", ["cell": cell, "window": window, "layers": layers]) { mesh, initial, input in
            var tail = initial
            guard mesh.valid, tail.count <= mesh.byteLength else {
                self.process.terminate()
                throw EngineError(message: "Invalid reply from the layout engine.")
            }
            tail.reserveCapacity(mesh.byteLength)
            while tail.count < mesh.byteLength {
                guard let chunk = try input.read(upToCount: mesh.byteLength - tail.count), !chunk.isEmpty else {
                    throw EngineError(message: "The layout engine closed unexpectedly.")
                }
                tail.append(chunk)
            }
            mesh.bytes = tail
        }
    }

    func export3D(to url: URL, cell: String, window: [Int], layers: [[Int]]) throws -> View3DReport {
        try request("export_3d", ["path": url.path, "cell": cell, "window": window, "layers": layers])
    }

    func exportSVG(to url: URL, cell: String, window: [Int], layers: [[Int]],
                   labels: Bool, transparent: Bool) throws -> SVGReport {
        try request("export_svg", ["path": url.path, "cell": cell, "window": window,
                                    "layers": layers, "labels": labels, "transparent": transparent])
    }

    func maintenance(_ operation: String) throws -> MaintenanceReport {
        try request(operation, [:])
    }

    func check(_ format: String, options: CopyOptions = .init()) throws -> Preflight {
        var args = options.arguments
        args["to"] = format
        return try request("check", args)
    }

    func exportCopy(to url: URL, options: CopyOptions) throws -> Preflight {
        var args = options.arguments
        args["path"] = url.path
        return try request("export_copy", args)
    }

    func compare(_ file: URL, cell: String) throws -> Comparison {
        try request("compare", ["path": file.path, "cell": cell])
    }
}
