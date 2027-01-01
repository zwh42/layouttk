import SwiftUI
import UniformTypeIdentifiers

struct DesignShape: Codable, Identifiable, Hashable {
    var id = UUID()
    var layer: [Int]
    // Ordinary shapes use two opposite corners or an open polygon vertex list.
    enum Detail: Codable, Hashable {
        case path(Int)
        case text(String)
        case instance(String)
    }
    var detail: Detail? = nil
    var owner: String? = nil
    var isBox: Bool { detail == nil && points.count == 2 }
    var target: String? {
        if case .instance(let name) = detail { return name }
        return nil
    }
    var points: [[Int]]

    var bounds: [Int] {
        let x = points.map { $0[0] }, y = points.map { $0[1] }
        return [x.min()!, y.min()!, x.max()!, y.max()!]
    }

    var valid: Bool {
        guard !points.isEmpty, points.allSatisfy({ $0.count == 2 && $0.allSatisfy { Int32(exactly: $0) != nil } })
        else { return false }
        switch detail {
        case .path(let width):
            return width > 0 && width <= Int32.max && width.isMultiple(of: 2)
                && points.count >= 2 && !zip(points, points.dropFirst()).contains(where: ==)
        case .text(let text): return !text.isEmpty && points.count == 1
        case .instance(let name): return owner == nil && !name.isEmpty && points.count == 1
        case nil: break
        }
        let b = bounds
        guard b[0] < b[2], b[1] < b[3] else { return false }
        if points.count == 2 { return true }
        guard Set(points).count == points.count else { return false }
        let a = points[0], c = points[1]
        return points.dropFirst(2).contains {
            Decimal(c[0] - a[0]) * Decimal($0[1] - a[1]) != Decimal(c[1] - a[1]) * Decimal($0[0] - a[0])
        }
    }

    func moved(dx: Int, dy: Int) -> Self {
        var copy = self
        copy.points = points.map { [$0[0] + dx, $0[1] + dy] }
        return copy
    }
}

struct Design: FileDocument, Codable, Equatable {
    static let readableContentTypes = [UTType(exportedAs: "org.nanoopc.layouttk.design", conformingTo: .json)]
    var version = 1
    // Missing in the first project format, whose coordinates were always 1 nm.
    private var dbuNm: Double?
    var grid: DesignGrid { DesignGrid(nm: dbuNm ?? 1) }

    init(grid: DesignGrid, top: String = "TOP", layers: [[Int]] = [[1, 0]]) {
        dbuNm = grid.nm
        self.top = top
        self.layers = layers
    }

    static func initialLayers(_ input: String) -> [[Int]]? {
        var result = [[Int]]()
        for token in input.split(whereSeparator: { $0.isWhitespace || $0 == "," }) {
            let pair = token.split(separator: "/", omittingEmptySubsequences: false)
            guard pair.count == 2, let number = UInt16(pair[0]), let type = UInt16(pair[1]) else { return nil }
            result.append([Int(number), Int(type)])
        }
        return !result.isEmpty && result.count == Set(result).count ? result : nil
    }

    mutating func deleteLayer(_ pair: [Int]) {
        guard layers.contains(pair) else { return }
        layers.removeAll { $0 == pair }
        if layers.isEmpty { layers = [pair == [1, 0] ? [2, 0] : [1, 0]] }
        // References have no physical layer. Their UI fallback must remain valid.
        shapes.removeAll { $0.target == nil && $0.layer == pair }
        for i in shapes.indices where shapes[i].layer == pair { shapes[i].layer = layers[0] }
    }

    var top = "TOP"
    var layers = [[1, 0]]
    var shapes: [DesignShape] = []
    var children: [String] = []

    func contents(of cell: String?) -> [DesignShape] { shapes.filter { $0.owner == cell } }

    func placed(_ shape: DesignShape) -> [DesignShape] {
        guard let name = shape.target else { return [shape] }
        let origin = shape.points[0]
        return contents(of: name).map { $0.moved(dx: origin[0], dy: origin[1]) }
    }

    mutating func makeCell(from shape: DesignShape, name: String) {
        guard shape.owner == nil, shape.target == nil, let index = shapes.firstIndex(of: shape),
              !name.isEmpty, name != top, !children.contains(name) else { return }
        let b = shape.bounds
        var local = shape.moved(dx: -b[0], dy: -b[1])
        guard local.valid else { return }
        local.owner = name
        local.id = UUID()
        children.append(name)
        shapes.append(local)
        shapes[index].points = [[b[0], b[1]]]
        shapes[index].detail = .instance(name)
    }

    init() {}

    init(configuration: ReadConfiguration) throws {
        try self.init(data: configuration.file.regularFileContents ?? Data())
    }

    init(data: Data) throws {
        self = try JSONDecoder().decode(Self.self, from: data)
        guard version == 1, grid.valid, !layers.isEmpty, Set(layers).count == layers.count,
              layers.allSatisfy({ $0.count == 2 && $0.allSatisfy { (0...65535).contains($0) } }),
              Set(shapes.map(\.id)).count == shapes.count,
              Set(children).count == children.count, !children.contains(""),
              shapes.allSatisfy({ $0.valid && layers.contains($0.layer)
                  && ($0.owner.map(children.contains) ?? true)
                  && ($0.target.map(children.contains) ?? true) })
        else { throw CocoaError(.fileReadCorruptFile) }
    }

    func fileWrapper(configuration: WriteConfiguration) throws -> FileWrapper {
        FileWrapper(regularFileWithContents: try JSONEncoder().encode(self))
    }

    func specification() throws -> Data {
        func element(_ shape: DesignShape) -> [String: Any] {
            switch shape.detail {
            case .path(let width):
                return ["kind": "path", "layer": shape.layer, "points": shape.points, "width": width]
            case .text(let value):
                return ["kind": "text", "layer": shape.layer, "origin": shape.points[0], "text": value]
            case .instance(let name):
                return ["kind": "reference", "target": name, "origin": shape.points[0]]
            case nil: break
            }
            if shape.points.count == 2 {
                return ["kind": "rectangle", "layer": shape.layer,
                        "corner1": shape.points[0], "corner2": shape.points[1]]
            }
            return ["kind": "polygon", "layer": shape.layer, "points": shape.points]
        }
        var cells: [[String: Any]] = [["name": top, "elements": contents(of: nil).map(element)]]
        for name in children {
            cells.append(["name": name, "elements": contents(of: name).map(element)])
        }
        return try JSONSerialization.data(withJSONObject: [
            "version": 1, "name": "MASK", "dbu_nm": grid.nm, "cells": cells
        ])
    }

    func export(to url: URL, binary: URL) throws {
        let scratch = try Self.workingDirectory()
        defer { try? FileManager.default.removeItem(at: scratch) }
        let input = scratch.appendingPathComponent("design.json")
        try specification().write(to: input, options: .atomic)
        let process = Process(), errors = Pipe()
        process.executableURL = binary
        process.arguments = ["create", input.path, url.path]
        process.standardError = errors
        try process.run()
        let diagnostics = errors.fileHandleForReading.readDataToEndOfFile()
        process.waitUntilExit()
        if process.terminationStatus != 0 {
            throw NSError(domain: "layouttk.create", code: Int(process.terminationStatus),
                          userInfo: [NSLocalizedDescriptionKey: String(decoding: diagnostics, as: UTF8.self)])
        }
    }

    private static func workingDirectory() throws -> URL {
        let files = FileManager.default
        let dir = files.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try files.createDirectory(at: dir, withIntermediateDirectories: false,
                                  attributes: [.posixPermissions: 0o700])
        return dir
    }

    /// Preserve the original grid, child placements and project palette. Empty
    /// layer slots have no corresponding stored record in the stream snapshot.
    func clipLayers(in child: String?, hidden: Set<[Int]>) -> [[Int]] {
        let references = Set(contents(of: child).compactMap(\.target))
        let used = Set(shapes.lazy.filter {
            $0.target == nil && ($0.owner == child || $0.owner.map(references.contains) == true)
        }.map(\.layer))
        return layers.filter { !hidden.contains($0) && used.contains($0) }
    }

    private func reviewEngine(layers selected: [[Int]], helpers: URL) async throws -> Engine {
        guard !selected.isEmpty else { throw EngineError(message: "Select at least one layer before exporting.") }
        let scratch = try Self.workingDirectory()
        defer { try? FileManager.default.removeItem(at: scratch) }
        let snapshot = scratch.appendingPathComponent("design.oas")
        let profile = scratch.appendingPathComponent("colors.lyp")
        // A transient stream keeps the editor and the file viewer on the same
        // indexed, full-resolution clipping path, including paths and instances.
        try export(to: snapshot, binary: helpers.appendingPathComponent("layouttk-create"))
        let engine = try Engine(binary: helpers.appendingPathComponent("layouttk-engine"))
        let layout = try await engine.open(snapshot)
        let used = Set(selected)
        let colors = layers.enumerated().compactMap { index, pair -> String? in
            guard used.contains(pair) else { return nil }
            let color = String(format: "#%06X", Layer.palette[index % Layer.palette.count])
            return "<properties><fill-color>\(color)</fill-color><visible>true</visible>"
                + "<source>\(pair[0])/\(pair[1])@1</source></properties>"
        }
        if layout.layers.map(\.id) != layers {
            let xml = "<layer-properties>\(colors.joined())</layer-properties>"
            try xml.write(to: profile, atomically: true, encoding: .utf8)
            _ = try await engine.layerView(profile)
        }
        return engine
    }

    func mesh3D(child: String?, layers selected: [[Int]], window: [Int], helpers: URL) async throws -> Mesh3D {
        let engine = try await reviewEngine(layers: selected, helpers: helpers)
        return try await engine.mesh3D(cell: child ?? top, window: window, layers: selected)
    }

    func export3D(to url: URL, child: String?, layers selected: [[Int]], window: [Int],
                  helpers: URL) async throws -> View3DReport {
        let engine = try await reviewEngine(layers: selected, helpers: helpers)
        return try await engine.export3D(to: url, cell: child ?? top, window: window, layers: selected)
    }

    func exportSVG(to url: URL, child: String?, layers selected: [[Int]], window: [Int],
                   labels: Bool, transparent: Bool, helpers: URL) async throws -> SVGReport {
        let engine = try await reviewEngine(layers: selected, helpers: helpers)
        return try await engine.exportSVG(to: url, cell: child ?? top, window: window,
                                          layers: selected, labels: labels, transparent: transparent)
    }
}
