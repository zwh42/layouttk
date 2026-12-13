import Foundation

struct Layer: Codable, Hashable, Identifiable, Sendable {
    let number: Int
    let datatype: Int
    var name: String?
    var id: [Int] { [number, datatype] }
    var label: String { "\(number)/\(datatype)" }
}

struct Cell: Codable, Identifiable, Sendable {
    let name: String
    let bounds: [Int]?
    let dependencies: [String]
    var id: String { name }
}

struct Inventory: Decodable, Sendable {
    let dbuNm: Double
    let topCells: [String]
    let cells: [Cell]
    let layers: [Layer]
    let revision: UInt64
    let dirty, canUndo, canRedo: Bool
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
    let instanceElement: Int?
    let editable, booleanEligible: Bool?
}

struct ShapeGeometry: Decodable, Sendable, Equatable {
    let kind: String
    let points: [[Int]]
    let layer: [Int]
    let width: Int?
}

struct Frame: Decodable, Sendable {
    let items: [DrawItem]
    let truncated: Bool
    var snapPoints: [[Int]]?
    var snapTruncated: Bool?
}

struct RingParameters: Decodable, Sendable, Equatable {
    let layer: [Int]
    let radius, width, gap, length: Int
}

struct InstanceInfo: Decodable, Sendable, Equatable {
    let target: String
    let origin: [Int]
    let angle: Double
    let mirror: Bool
    let magnification: Double
    let array: Bool
    let pcell: RingParameters?
}

struct Preflight: Decodable, Sendable {
    struct Diagnostic: Decodable, Sendable {
        let cell: String?
        let field: String
        let reason: String
    }
    let canWrite: Bool
    let diagnostics: [Diagnostic]
}

struct RuleReport: Decodable, Sendable {
    struct Issue: Decodable, Sendable {
        let rule: String
        let elements, bounds: [Int]
        let actual, required: Int
        let sources: [String]?
        var focus: [Int]?
        var title: String {
            switch rule {
            case "off_grid": String(localized: "Off grid")
            case "width": String(localized: "Minimum width")
            case "space": String(localized: "Minimum spacing")
            case "area": String(localized: "Minimum area")
            default: rule
            }
        }
    }
    let checked, skipped: Int
    let truncated: Bool
    let issues: [Issue]
    let notes: [String]?
}

struct Comparison: Decodable, Sendable {
    struct CellDifference: Decodable, Sendable {
        let cell: String
        let missing, texts, placements, shapes, properties: Bool
        var details: String {
            [(missing, String(localized: "Missing cell")), (texts, String(localized: "Labels")),
             (placements, String(localized: "Instances")), (shapes, String(localized: "Shapes")),
             (properties, String(localized: "Properties"))]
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
            if description.hasPrefix("XOR on ") { return String(localized: "XOR on \(String(description.dropFirst(7)))") }
            if description.hasPrefix("Text on ") { return String(localized: "Text on \(String(description.dropFirst(8)))") }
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
    var errorDescription: String? { NSLocalizedString(message, comment: "Layout engine error") }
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

    private func request<T: Decodable>(_ op: String, _ payload: [String: Any]) throws -> T {
        guard process.isRunning else { throw EngineError(message: "Engine stopped. Reopen the document.") }
        nextID += 1
        var params = payload
        params["op"] = op
        params["id"] = nextID
        var data = try JSONSerialization.data(withJSONObject: params)
        data.append(10)
        try stdin.fileHandleForWriting.write(contentsOf: data)
        var line = Data()
        // The engine sends exactly one LF-terminated object per request. There
        // cannot be bytes from a second response until we issue another request.
        while line.last != 10 {
            let chunk = stdout.fileHandleForReading.availableData
            guard !chunk.isEmpty else { throw EngineError(message: "The layout engine closed unexpectedly.") }
            guard line.count + chunk.count <= 128 * 1024 * 1024 else {
                process.terminate()
                throw EngineError(message: "Response exceeded 128 MiB. Reopen a smaller layout.")
            }
            line.append(chunk)
        }
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        let reply = try decoder.decode(Reply<T>.self, from: line)
        guard reply.id == nextID, reply.ok, let result = reply.report else {
            throw EngineError(message: reply.error ?? "Invalid reply from the layout engine.")
        }
        return result
    }

    func open(_ file: URL) throws -> Inventory {
        try request("open", ["path": file.path])
    }

    func newLayout() throws -> Inventory {
        try request("new", ["cell": "TOP", "dbu_nm": 1.0])
    }

    func draw(cell: String, layer: [Int], kind: String, points: [[Int]], width: Int? = nil) throws -> Inventory {
        var args: [String: Any] = ["cell": cell, "layer": layer, "kind": kind, "points": points]
        if let width { args["width"] = width }
        return try request("draw", args)
    }

    func geometry(cell: String, element: Int) throws -> ShapeGeometry {
        try request("geometry", ["cell": cell, "element": element])
    }

    func reshape(cell: String, element: Int, points: [[Int]], width: Int? = nil) throws -> Inventory {
        var args: [String: Any] = ["cell": cell, "element": element, "points": points]
        if let width { args["width"] = width }
        return try request("reshape", args)
    }

    func translate(cell: String, elements: [Int], dx: Int, dy: Int) throws -> Inventory {
        try request("translate", ["cell": cell, "elements": elements, "dx": dx, "dy": dy])
    }

    func delete(cell: String, elements: [Int]) throws -> Inventory {
        try request("delete", ["cell": cell, "elements": elements])
    }

    func boolean(cell: String, elements: [Int], operation: String, layer: [Int], keepOriginals: Bool) throws -> Inventory {
        try request("boolean", ["cell": cell, "elements": elements, "operation": operation,
                                "layer": layer, "keep_originals": keepOriginals])
    }

    func frame(cell: String, window: [Int], layers: [[Int]]? = nil, scale: Double) throws -> Frame {
        var args: [String: Any] = ["cell": cell, "window": window, "dbu_per_pixel": scale]
        if let layers { args["layers"] = layers }
        return try request("frame", args)
    }

    func move(cell: String, element: Int, dx: Int, dy: Int) throws -> Inventory {
        try request("move", ["cell": cell, "element": element, "dx": dx, "dy": dy])
    }

    func setText(cell: String, element: Int, text: String) throws -> Inventory {
        try request("set_text", ["cell": cell, "element": element, "text": text])
    }

    func transform(cell: String, elements: [Int], operation: String, pivot: [Int]? = nil) throws -> Inventory {
        var args: [String: Any] = ["cell": cell, "elements": elements, "operation": operation]
        if let pivot { args["pivot"] = pivot }
        return try request("transform", args)
    }

    func duplicate(cell: String, elements: [Int], columns: Int, rows: Int, dx: Int, dy: Int) throws -> Inventory {
        try request("duplicate", ["cell": cell, "elements": elements, "columns": columns,
                                  "rows": rows, "dx": dx, "dy": dy])
    }

    func relayer(cell: String, elements: [Int], layer: [Int]) throws -> Inventory {
        try request("relayer", ["cell": cell, "elements": elements, "layer": layer])
    }

    func layerBoolean(cell: String, left: [Int], right: [Int], operation: String, layer: [Int]) throws -> Inventory {
        try request("layer_boolean", ["cell": cell, "left": left, "right": right, "operation": operation,
                                      "layer": layer])
    }

    func ring(cell: String, layer: [Int], center: [Int], radius: Int, width: Int, gap: Int, length: Int) throws -> Inventory {
        try request("ring", ["cell": cell, "layer": layer, "center": center, "radius": radius,
                             "width": width, "gap": gap, "length": length])
    }

    func inspectRules(cell: String, layer: [Int], grid: Int, minWidth: Int, minSpace: Int) throws -> RuleReport {
        try request("inspect_rules", ["cell": cell, "layer": layer, "grid": grid,
                                      "min_width": minWidth, "min_space": minSpace])
    }

    func addCell(name: String) throws -> Inventory {
        try request("add_cell", ["name": name])
    }

    func instance(cell: String, element: Int) throws -> InstanceInfo {
        try request("instance", ["cell": cell, "element": element])
    }

    func place(cell: String, target: String, origin: [Int], angle: Double, mirror: Bool,
               element: Int? = nil) throws -> Inventory {
        var args: [String: Any] = ["cell": cell, "target": target, "origin": origin, "angle": angle, "mirror": mirror]
        if let element { args["element"] = element }
        return try request("place", args)
    }

    func removeInstance(cell: String, element: Int) throws -> Inventory {
        try request("remove_instance", ["cell": cell, "element": element])
    }

    func ringPCell(cell: String, center: [Int], parameters: RingParameters, element: Int? = nil) throws -> Inventory {
        let values: [String: Any] = ["layer": parameters.layer, "radius": parameters.radius, "width": parameters.width,
                                     "gap": parameters.gap, "length": parameters.length]
        var args: [String: Any] = ["cell": cell, "center": center, "parameters": values]
        if let element { args["element"] = element }
        return try request("ring_pcell", args)
    }

    func drc(cell: String, layer: [Int], grid: Int, minWidth: Int, minSpace: Int, minArea: Int) throws -> RuleReport {
        try request("drc", ["cell": cell, "layer": layer, "grid": grid, "min_width": minWidth,
                            "min_space": minSpace, "min_area": minArea])
    }

    func undo() throws -> Inventory { try request("undo", [:]) }
    func redo() throws -> Inventory { try request("redo", [:]) }
    func saveAs(_ file: URL) throws -> Inventory { try request("save_as", ["path": file.path]) }

    func check(_ format: String) throws -> Preflight {
        try request("check", ["to": format])
    }

    func compare(_ file: URL, cell: String) throws -> Comparison {
        try request("compare", ["path": file.path, "cell": cell])
    }
}
