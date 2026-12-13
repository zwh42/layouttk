import AppKit
import Observation
import UniformTypeIdentifiers

enum Tool: String, CaseIterable {
    case inspect = "Inspect"
    case measure = "Measure"
    var icon: String { self == .inspect ? "cursorarrow" : "ruler" }
    var title: String { self == .inspect ? String(localized: "Inspect") : String(localized: "Measure") }
}

enum Report {
    case maintenance(String, MaintenanceReport)
    case check(String, Preflight)
    case comparison(String, Comparison)
}

@MainActor @Observable
final class Workspace {
    var file: URL?
    var metadata: Inventory?
    var cell = ""
    var cells: [String: Cell] = [:]
    var expanded: Set<[String]> = []
    var visible: Set<[Int]> = []
    var viewport = Viewport()
    var scene = Frame(items: [], truncated: false)
    var frameVersion = 0
    var cursor: [Int]?
    var selection: DrawItem?
    var highlight: [Int]?
    var measurement: Measurement?
    var marking = false
    var inspector = false
    var grid = true
    var labels = true
    var tool = Tool.inspect {
        didSet { clearSelection() }
    }
    var loading: String?
    var error: String?
    var frameError: String?
    var report: Report?
    var dbuNm: Double { metadata?.dbuNm ?? 1 }
    var example: URL? { Bundle.main.url(forResource: "openebl-mzi", withExtension: "oas") }
    var binary: URL {
        Bundle.main.bundleURL.appendingPathComponent("Contents/Helpers/layouttk-engine")
    }
    var layerOrder: [[Int]: Int] = [:]
    private var engine: Engine?
    private var epoch = 0
    private var frameRunning = false
    private var requestedFrame = 0
    private var autoFit = true

    func chooseFile(compare: Bool = false) {
        let panel = NSOpenPanel()
        panel.title = compare ? String(localized: "Compare with Layout") : String(localized: "Open Layout")
        panel.allowedContentTypes = ["gds", "gdsii", "gds2", "oas", "oasis"].compactMap {
            UTType(filenameExtension: $0)
        }
        panel.allowsOtherFileTypes = true
        if panel.runModal() == .OK, let url = panel.url {
            if compare { compareFile(url) } else { open(url) }
        }
    }

    func open(_ url: URL) {
        epoch &+= 1
        let token = epoch, executable = binary
        error = nil
        loading = String(localized: "Opening \(url.lastPathComponent)…")
        Task {
            defer { if token == epoch { loading = nil } }
            do {
                let next = try await Task.detached { try Engine(binary: executable) }.value
                let info = try await next.open(url)
                guard token == epoch else { return }
                guard let root = info.topCells.first ?? info.cells.first?.name else {
                    throw EngineError(message: "This layout has no cells.")
                }
                engine = next
                file = url
                metadata = info
                layerOrder = Dictionary(uniqueKeysWithValues: info.layers.enumerated().map { ($1.id, $0) })
                cells = Dictionary(uniqueKeysWithValues: info.cells.map { ($0.name, $0) })
                expanded = [[root]]
                visible = Set(info.layers.map(\.id))
                activate(root)
                if url != example { NSDocumentController.shared.noteNewRecentDocumentURL(url) }
            } catch {
                if token == epoch { self.error = error.localizedDescription }
            }
        }
    }

    func activate(_ name: String) {
        guard cells[name] != nil else { return }
        cell = name
        report = nil
        cursor = nil
        clearSelection()
        replaceScene(Frame(items: [], truncated: false))
        fit()
    }

    func fit(_ bounds: [Int]? = nil) {
        autoFit = bounds == nil
        viewport.fit(bounds ?? cells[cell]?.bounds, padding: autoFit ? 0.09 : 0.45)
        requestFrame()
    }

    func resize(_ size: CGSize) {
        guard size.width > 0 && size.height > 0 && viewport.size != size else { return }
        viewport.size = size
        if autoFit { fit() } else { requestFrame() }
    }

    func zoom(_ factor: Double, at position: CGPoint? = nil) {
        autoFit = false
        viewport.zoom(by: factor, at: position)
        requestFrame()
    }

    func pan(_ dx: Double, _ dy: Double) {
        autoFit = false
        viewport.pan(dx: dx, dy: dy)
        requestFrame()
    }

    func setLayers(_ layers: Set<[Int]>) {
        visible = layers
        if let selection, !layers.contains(selection.layer) { self.selection = nil }
        requestFrame()
    }

    func clearSelection() {
        highlight = nil
        selection = nil
        measurement = nil
        marking = false
    }

    func focus(_ mark: Comparison.Location) {
        guard cells[mark.cell] != nil, mark.bounds.count == 4 else { return }
        let comparison = report
        activate(mark.cell)
        report = comparison
        let b = mark.bounds
        highlight = b
        // Give even a one-DBU label bookmark enough visual context to locate its neighbors.
        let margin = max(0, (1000 / dbuNm - max(Viewport.offset(b[2], b[0]),
                                                Viewport.offset(b[3], b[1]))) / 2).rounded(.up)
        fit([Viewport.add(-margin, b[0]), Viewport.add(-margin, b[1]),
             Viewport.add(margin, b[2]), Viewport.add(margin, b[3])])
    }

    func mark(_ point: [Int], lockAxis: Bool = false, finish: Bool = false) {
        guard marking, var line = measurement else {
            measurement = Measurement(start: point, end: point)
            marking = true
            return
        }
        line.end = point
        if lockAxis {
            let index = abs(line.dx) > abs(line.dy) ? 1 : 0
            line.end[index] = line.start[index]
        }
        measurement = line
        if finish { marking = false }
    }

    private func replaceScene(_ next: Frame) {
        scene = next
        frameVersion &+= 1
    }

    // Keep at most one frame in flight and coalesce scroll and resize events.
    // Responses from an older cell, mask, viewport or file are discarded.
    private func requestFrame() {
        requestedFrame &+= 1
        frameError = nil
        guard !frameRunning, engine != nil, viewport.size != .zero else { return }
        frameRunning = true
        Task {
            defer { frameRunning = false }
            while let engine {
                let version = requestedFrame
                // Omit the allowlist on the common all-layers path, even for very large layer tables.
                let layers = visible.count == layerOrder.count ? nil : Array(visible)
                do {
                    let result = try await engine.frame(cell: cell, window: viewport.window,
                                                        layers: layers, scale: viewport.dbuPerPoint)
                    if version == requestedFrame { replaceScene(result) }
                } catch {
                    if version == requestedFrame {
                        frameError = error.localizedDescription
                        replaceScene(Frame(items: [], truncated: false))
                    }
                }
                if version == requestedFrame { break }
            }
        }
    }

    func compareFile(_ url: URL) {
        let root = cell
        inspectFile(String(localized: "Comparing files…")) { engine in
            .comparison(url.lastPathComponent, try await engine.compare(url, cell: root))
        }
    }

    func maintenance(_ operation: String, title: String) {
        inspectFile(title) { engine in
            .maintenance(title, try await engine.maintenance(operation))
        }
    }

    func check(_ format: String) {
        inspectFile(String(localized: "Checking conversion…")) { engine in
            .check(format, try await engine.check(format))
        }
    }

    private func inspectFile(_ message: String, run: @escaping (Engine) async throws -> Report) {
        guard let engine, loading == nil else { return }
        let token = epoch, root = cell
        loading = message
        Task {
            defer { if token == epoch { loading = nil } }
            do {
                let result = try await run(engine)
                guard token == epoch, cell == root else { return }
                highlight = nil
                report = result
                inspector = true
            } catch {
                if token == epoch { self.error = error.localizedDescription }
            }
        }
    }
}
