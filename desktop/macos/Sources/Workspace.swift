import AppKit
import Observation
import UniformTypeIdentifiers

enum Tool: String, CaseIterable {
    case inspect = "Inspect"
    case measure = "Measure"
    case svg = "SVG Clip"
    case polygon = "Polygon"
    var icon: String {
        switch self { case .polygon: "pentagon"; case .svg: "crop"; case .inspect: "cursorarrow"; case .measure: "ruler" }
    }
}

enum Report {
    case maintenance(String, MaintenanceReport)
    case check(String, Preflight)
    case comparison(String, Comparison)
    case markers(URL, Int, MarkerReport)
}

@MainActor @Observable
final class Workspace {
    var file: URL?
    var metadata: Inventory?
    var readOnly: Bool { metadata?.readOnly == true }
    var complete: Bool { file != nil && !readOnly && loading == nil }
    var canView3D: Bool { file != nil && !visible.isEmpty && edits.points.isEmpty && loading == nil }
    var cell = ""
    var cells: [String: Cell] = [:]
    var expanded: Set<[String]> = []
    var visible: Set<[Int]> = []
    var viewport = Viewport()
    var scene = Frame(items: [], truncated: false)
    var frameVersion = 0
    var cursor: [Int]?
    var selection: DrawItem?
    private var overlaps: [DrawItem] = []
    var overlapCount: Int { overlaps.count }
    var highlight: [Int]?
    var measurement: Measurement?
    var marking = false
    var inspector = false
    var grid = true
    var labels = true
    var edits = PolygonSession()
    var tool = Tool.inspect {
        didSet {
            if tool == .polygon {
                if let layer = selection?.layer { edits.layer = layer }
                else if !visible.contains(edits.layer) {
                    edits.layer = metadata?.layers.first { visible.contains($0.id) }?.id
                        ?? metadata?.layers.first?.id ?? [1, 0]
                }
            }
            edits.points = []
            clearSelection()
        }
    }
    var loading: String?
    var savedArtifact: URL?
    private var lastArea: [Int]?
    var delivery: CopySource?

    func beginCopy(edit item: DrawItem? = nil) {
        guard complete, let engine, let file else { return }
        guard edits.points.isEmpty else {
            error = localText("Finish or cancel the polygon before saving.")
            return
        }
        delivery = CopySource(file: file, engine: engine, item: item)
    }

    private func mayLeaveDrawing() -> Bool {
        guard !edits.points.isEmpty else { return true }
        let prompt = NSAlert()
        prompt.messageText = localText("Discard the unfinished polygon?")
        prompt.addButton(withTitle: localText("Keep Editing"))
        prompt.addButton(withTitle: localText("Discard Changes"))
        return prompt.runModal() == .alertSecondButtonReturn
    }

    // Bind the picker through the same guards as keyboard commands. A method
    // reference passed to Binding.init crashes Swift 6.3.3 during IR generation.
    var toolbarTool: Tool {
        get { tool }
        set { switchTool(newValue) }
    }

    func switchTool(_ next: Tool) {
        guard next != tool, loading == nil, next != .polygon || !readOnly, mayLeaveDrawing() else { return }
        tool = next
    }
    var error: String?
    var frameError: String?
    var report: Report?
    var dbuNm: Double { metadata?.dbuNm ?? 1 }
    var example: URL? { Bundle.main.url(forResource: "openebl-mzi", withExtension: "oas") }
    var inverter: URL? { Bundle.main.url(forResource: "sky130-inv", withExtension: "gds") }
    var binary: URL {
        Bundle.main.bundleURL.appendingPathComponent("Contents/Helpers/layouttk-engine")
    }
    var layerOrder: [[Int]: Int] = [:]
    var colors: [[Int]: NSColor] = [:]
    var layerProfile: String?
    private var engine: Engine?
    private var epoch = 0
    private var frameRunning = false
    private var requestedFrame = 0
    private var autoFit = true

    func chooseFile(compare: Bool = false, selectedLayers: Bool = false) {
        let panel = NSOpenPanel()
        panel.title = selectedLayers ? localText("Open Selected Layers") : compare ? localText("Compare with Layout") : localText("Open Layout")
        panel.allowedContentTypes = ["gds", "gdsii", "gds2", "oas", "oasis", "gz"].compactMap {
            UTType(filenameExtension: $0)
        }
        panel.allowsOtherFileTypes = true
        if panel.runModal() == .OK, let url = panel.url {
            if compare { compareFile(url) } else { open(url, selectedLayers: selectedLayers) }
        }
    }

    func open(_ url: URL, using worker: URL? = nil, selectElement: Int? = nil, selectedLayers: Bool = false) {
        guard mayDiscardEdits() else { return }
        delivery = nil
        epoch &+= 1
        let token = epoch, executable = worker ?? binary
        error = nil
        loading = localText("Opening \(url.lastPathComponent)…")
        Task {
            defer { if token == epoch { loading = nil } }
            do {
                let next = try await Task.detached { try Engine(binary: executable) }.value
                let filtered = await Task.detached {
                    selectedLayers || ((try? url.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? 0) > 512 * 1024 * 1024
                }.value
                guard token == epoch else { return }
                let info: Inventory
                if filtered {
                    loading = localText("Scanning layers…")
                    let scan = try await next.scanLayers(url)
                    guard token == epoch else { return }
                    guard !scan.layers.isEmpty else { throw EngineError(message: localText("No layers to load.")) }
                    guard let layers = LayerChoice(scan: scan, file: url.lastPathComponent).present(),
                          token == epoch else { return }
                    loading = localText("Opening selected layers…")
                    info = try await next.openLayers(url, layers: layers, stamp: scan.stamp)
                } else {
                    info = try await next.open(url)
                }
                guard token == epoch else { return }
                guard let root = info.topCells.first ?? info.cells.first?.name else {
                    throw EngineError(message: "This layout has no cells.")
                }
                engine = next
                edits = PolygonSession()
                file = url
                lastArea = nil
                savedArtifact = nil
                tool = .inspect
                metadata = info
                layerOrder = Dictionary(uniqueKeysWithValues: info.layers.enumerated().map { ($1.id, $0) })
                cells = Dictionary(uniqueKeysWithValues: info.cells.map { ($0.name, $0) })
                expanded = [[root]]
                assignColors(info.layers)
                layerProfile = nil
                visible = Set(info.layers.map(\.id))
                activate(root)
                if let selectElement, !readOnly {
                    edits.focus = .init(cell: root, index: selectElement, path: "", kind: "polygon")
                }
                if url != example && url != inverter && worker == nil {
                    NSDocumentController.shared.noteNewRecentDocumentURL(url)
                }
            } catch {
                if token == epoch { self.error = error.localizedDescription }
            }
        }
    }

    @discardableResult func activate(_ name: String) -> Bool {
        guard cells[name] != nil, mayLeaveDrawing() else { return false }
        edits.points = []
        edits.focus = nil
        if name != cell { lastArea = nil }
        cell = name
        report = nil
        cursor = nil
        clearSelection()
        replaceScene(Frame(items: [], truncated: false))
        fit()
        return true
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
        overlaps = []
        if let selection, !layers.contains(selection.layer) { self.selection = nil }
        requestFrame()
    }

    func clearSelection() {
        highlight = nil
        overlaps = []
        selection = nil
        measurement = nil
        marking = false
    }

    func select(_ candidates: [DrawItem]) {
        overlaps = candidates
        selection = candidates.first
    }

    func nextOverlap() {
        guard let selection, overlaps.count > 1,
              let index = overlaps.firstIndex(where: { $0.key == selection.key }) else { return }
        self.selection = overlaps[(index + 1) % overlaps.count]
    }

    func focus(_ mark: Comparison.Location) {
        guard cells[mark.cell] != nil, mark.bounds.count == 4 else { return }
        let comparison = report
        guard activate(mark.cell) else { return }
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
        if let target = edits.focus {
            if let occurrence = target.occurrence {
                selection = next.items.first { $0.occurrence == occurrence }
            } else {
                selection = next.items.first { $0.key == target }
                    ?? next.items.first { $0.cell == target.cell && $0.element == target.index && $0.kind == "polygon" }
            }
            edits.focus = nil
        } else if let key = selection?.key {
            // Inserting a contextual toolbar can resize the view. Keep the
            // picked placement and the overlap order across that new frame.
            selection = next.items.first { $0.key == key }
            if selection == nil { overlaps = [] }
            else if overlaps.count > 1 {
                let wanted = Set(overlaps.map(\.key))
                var live = [DrawItem.Key: DrawItem]()
                for item in next.items where wanted.contains(item.key) { live[item.key] = item }
                overlaps = overlaps.compactMap { live[$0.key] }
            }
        }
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

    private func assignColors(_ layers: [Layer]) {
        colors = [:]
        for (i, layer) in layers.enumerated() {
            if let value = layer.color, let rgb = Int(value.dropFirst(), radix: 16) {
                colors[layer.id] = NSColor(srgbRed: Double(rgb >> 16) / 255,
                                           green: Double(rgb >> 8 & 255) / 255,
                                           blue: Double(rgb & 255) / 255, alpha: 1)
            } else { colors[layer.id] = Ink.layer(i) }
        }
    }

    func chooseMarkers() {
        guard file != nil, loading == nil else { return }
        let panel = NSOpenPanel()
        if let type = UTType(filenameExtension: "lyrdb") { panel.allowedContentTypes = [type] }
        panel.title = localText("Load Markers…")
        if panel.runModal() == .OK, let url = panel.url { markers(url) }
    }

    func markers(_ url: URL, offset: Int = 0) {
        inspectFile(localText("Reading KLayout markers…")) { engine in
            .markers(url, offset, try await engine.markers(url, offset: offset))
        }
    }

    func layerView(save: Bool = false, reset: Bool = false) {
        guard let engine, loading == nil, let file else { return }
        let token = epoch
        var url: URL?
        if !reset {
            let panel: NSSavePanel = save ? NSSavePanel() : NSOpenPanel()
            if let type = UTType(filenameExtension: "lyp") { panel.allowedContentTypes = [type] }
            if save { panel.nameFieldStringValue = file.deletingPathExtension().lastPathComponent + "-layers.lyp" }
            panel.title = save ? localText("Save Layer View…") : localText("Load Layer View…")
            guard panel.runModal() == .OK, let selected = panel.url, token == epoch else { return }
            url = selected
        }
        let selection = Array(visible)
        loading = localText("Updating layer view…")
        Task {
            defer { if epoch == token { loading = nil } }
            do {
                if save, let url {
                    _ = try await engine.exportLayers(to: url, layers: selection)
                    if epoch == token { savedArtifact = url }
                } else {
                    let view = try await engine.layerView(url)
                    guard epoch == token else { return }
                    metadata?.layers = view.layers
                    assignColors(view.layers)
                    layerProfile = url.map { $0.lastPathComponent + " · " + localText("\(view.matched)/\(view.layers.count) matched") }
                    setLayers(Set(view.layers.filter { $0.visible != false }.map(\.id)))
                }
            } catch {
                if token == epoch { self.error = error.localizedDescription }
            }
        }
    }

    func enterArea() {
        guard loading == nil, file != nil else { return }
        guard edits.points.isEmpty else {
            error = localText("Finish or cancel the polygon before changing the view.")
            return
        }
        guard let choice = ClipDialogs.area(cell: cell, dbuNm: dbuNm, viewport: viewport, lastArea: lastArea,
                                            canExport: !visible.isEmpty) else { return }
        if choice.export { exportSVG(window: choice.window) }
        else { zoomToArea(choice.window) }
    }

    func zoomToArea(_ area: [Int]) {
        lastArea = area
        tool = .inspect
        autoFit = false
        viewport.fit(area, padding: 0.09)
        requestFrame()
    }

    func view3D(export: Bool = false, using show: @escaping (Mesh3D) throws -> Void = { try View3D.open($0) }) {
        guard let engine, canView3D else { return }
        let token = epoch, root = cell, window = viewport.window, layers = Array(visible)
        let url: URL?
        do {
            url = export ? try View3D.destination() : nil
            guard (!export || url != nil), token == epoch else { return }
        } catch { self.error = error.localizedDescription; return }
        loading = localText("Building 3D view…")
        Task {
            defer { if token == epoch { loading = nil } }
            do {
                if let url {
                    _ = try await engine.export3D(to: url, cell: root, window: window, layers: layers)
                    if token == epoch { savedArtifact = url; tool = .inspect }
                } else {
                    let mesh = try await engine.mesh3D(cell: root, window: window, layers: layers)
                    if token == epoch { try show(mesh) }
                }
            } catch {
                if token == epoch { self.error = error.localizedDescription }
            }
        }
    }

    func exportSVG(window: [Int]) {
        guard let engine, loading == nil, let file else { return }
        lastArea = window
        guard !visible.isEmpty else {
            error = localText("Select at least one layer before exporting.")
            return
        }
        let token = epoch, root = cell, layers = Array(visible), showLabels = labels
        let destination: ClipDialogs.Destination
        do {
            guard let choice = try ClipDialogs.destination(name: file.deletingPathExtension().lastPathComponent,
                    root: root, dbuNm: dbuNm, window: window, layers: layers, labels: showLabels),
                    token == epoch else { return }
            destination = choice
        } catch { self.error = error.localizedDescription; return }
        let url = destination.url
        savedArtifact = nil
        loading = localText("Clipping visible layers…")
        Task {
            defer { if token == epoch { loading = nil } }
            do {
                _ = try await engine.exportSVG(to: url, cell: root, window: window, layers: layers,
                                               labels: destination.labels, transparent: destination.transparent)
                if token == epoch { savedArtifact = url; tool = .inspect }
            } catch {
                if token == epoch { self.error = error.localizedDescription }
            }
        }
    }

    func compareFile(_ url: URL) {
        guard complete else { return }
        let root = cell
        inspectFile(localText("Comparing files…")) { engine in
            .comparison(url.lastPathComponent, try await engine.compare(url, cell: root))
        }
    }

    func maintenance(_ operation: String, title: String) {
        guard complete else { return }
        inspectFile(localMessage(title)) { engine in
            .maintenance(title, try await engine.maintenance(operation))
        }
    }

    func check(_ format: String) {
        guard complete else { return }
        inspectFile(localText("Checking conversion…")) { engine in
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
struct PolygonSession {
    var revision = 0
    var canUndo = false, canRedo = false, modified = false
    var layer = [1, 0]
    var points: [[Int]] = []
    var properties: PolygonInfo?
    var issue: String?
    var focus: DrawItem.Key?
    var applying = false
    var layerLabel: String { layer.map(String.init).joined(separator: "/") }
}

extension Workspace {
    func mayDiscardEdits() -> Bool {
        if edits.applying { return false }
        guard edits.modified || !edits.points.isEmpty || edits.properties != nil else { return true }
        let alert = NSAlert()
        alert.messageText = localText("Discard unsaved polygon edits?")
        alert.informativeText = localText("Keep editing to save a layout copy. The source file is unchanged.")
        alert.addButton(withTitle: localText("Keep Editing"))
        alert.addButton(withTitle: localText("Discard Changes"))
        return alert.runModal() == .alertSecondButtonReturn
    }

    func polygonPoint(_ p: CGPoint, constrained: Bool) -> [Int] {
        var point = viewport.world(p)
        if constrained, let last = edits.points.last {
            let a = viewport.screen(last)
            let axis = abs(p.x-a.x) > abs(p.y-a.y) ? 1 : 0
            point[axis] = last[axis]
        }
        return point
    }

    func addVertex(_ position: CGPoint, constrained: Bool, finish: Bool) {
        guard complete, tool == .polygon else { return }
        if let first = edits.points.first, edits.points.count >= 3 {
            let p = viewport.screen(first)
            if hypot(position.x-p.x, position.y-p.y) <= 6 { finishPolygon(); return }
        }
        if finish { finishPolygon(); return }
        let point = polygonPoint(position, constrained: constrained)
        guard !edits.points.contains(point) else { return }
        if edits.points.count >= 8190 {
            error = localText("Polygon limit reached (8190 vertices).")
            return
        }
        edits.points.append(point)
    }

    func finishPolygon() {
        guard edits.points.count >= 3, complete, tool == .polygon else { return }
        let shared = cells.values.contains { $0.dependencies.contains(cell) }
        guard !shared || confirmDefinition(cell, deleting: false) else { return }
        commit(.init(cell: cell, layer: edits.layer, original: nil, points: edits.points), confirmed: shared)
    }

    func polygonProperties(delete: Bool = false) {
        guard complete, let item = selection, item.kind == "polygon", let engine else { return }
        let token = epoch
        loading = localText("Reading polygon…")
        Task {
            do {
                var info = try await engine.polygon(cell: item.cell, element: item.element)
                guard token == epoch else { return }
                loading = nil
                guard selection?.key == item.key else { return }
                info.occurrence = item.occurrence
                if delete {
                    var occurrence = item.occurrence
                    if occurrence != nil {
                        let dialog = NSAlert()
                        dialog.messageText = localText("Delete this polygon and its properties?")
                        dialog.informativeText = localText("This placement can be separated from other instances. Deleting from the definition changes every placement.")
                        dialog.addButton(withTitle: localText("Cancel"))
                        dialog.addButton(withTitle: localText("Delete Here Only"))
                        dialog.addButton(withTitle: localText("Delete Everywhere"))
                        switch dialog.runModal() {
                        case .alertSecondButtonReturn: break
                        case .alertThirdButtonReturn: occurrence = nil
                        default: return
                        }
                    } else if (info.shared || info.properties > 0) && !confirmDefinition(info.cell, deleting: true) { return }
                    commit(.init(cell: info.cell, layer: info.layer, original: info, points: nil,
                                 occurrence: occurrence), confirmed: info.shared && occurrence == nil)
                } else {
                    edits.issue = nil
                    edits.properties = info
                }
            } catch {
                if token == epoch { loading = nil; self.error = error.localizedDescription }
            }
        }
    }

    private func confirmDefinition(_ owner: String, deleting: Bool) -> Bool {
        let dialog = NSAlert()
        dialog.messageText = deleting ? localText("Delete this polygon and its properties?")
                                     : localText("Change a shared cell?")
        dialog.informativeText = localText("Every placement of \(owner) will change, including repetitions.")
        dialog.addButton(withTitle: localText("Cancel"))
        dialog.addButton(withTitle: deleting ? localText("Delete Polygon") : localText("Apply to All"))
        return dialog.runModal() == .alertSecondButtonReturn
    }

    func commit(_ change: PolygonChange? = nil, confirmed: Bool = false, redo: Bool = false) {
        guard complete, let engine else { return }
        let revision = edits.revision
        edits.issue = nil
        edits.applying = true
        loading = localText("Updating polygons…")
        Task {
            defer { loading = nil; edits.applying = false }
            do {
                let updated: EditReport
                if let change {
                    updated = try await engine.change(change, revision: revision, confirmed: confirmed)
                } else {
                    updated = try await engine.history(redo: redo, revision: revision)
                }
                edited(updated, added: change?.original == nil ? change?.layer : nil)
            } catch {
                if edits.properties == nil { self.error = error.localizedDescription }
                else { edits.issue = error.localizedDescription }
            }
        }
    }

    private func edited(_ result: EditReport, added: [Int]?) {
        let path = selection?.path ?? ""
        let sameRecord = selection?.cell == result.focusCell && selection?.element == result.focusElement
        let occurrence = result.focusOccurrence ?? (sameRecord ? selection?.occurrence : nil)
        let pairs = Set(result.layers.map(\.id))
        visible = visible.intersection(pairs).union(pairs.subtracting(layerOrder.keys))
        if let added { visible.insert(added) }
        layerOrder = Dictionary(uniqueKeysWithValues: result.layers.enumerated().map { ($1.id, $0) })
        assignColors(result.layers)
        if let info = metadata {
            metadata = Inventory(dbuNm: info.dbuNm, dbuPm: info.dbuPm, topCells: info.topCells,
                                 cells: result.cells, layers: result.layers)
        }
        cells = Dictionary(uniqueKeysWithValues: result.cells.map { ($0.name, $0) })
        if cells[cell] == nil, let root = metadata?.topCells.first {
            cell = result.focusOccurrence?.first?.cell ?? root
            lastArea = nil
        }
        tool = .inspect
        edits.properties = nil
        edits.revision = result.revision
        edits.canUndo = result.canUndo
        edits.canRedo = result.canRedo
        edits.modified = result.modified
        savedArtifact = nil
        report = nil
        autoFit = false
        replaceScene(.init(items: [], truncated: false))
        edits.focus = result.focusElement.map {
            .init(cell: result.focusCell, index: $0, path: path, kind: "polygon",
                  occurrence: occurrence)
        }
        requestFrame()
    }
}

/// Both desktop canvases use the same DBU window and file semantics.
@MainActor
enum ClipDialogs {
    static func area(cell: String, dbuNm: Double, viewport: Viewport, lastArea: [Int]?,
                     canExport: Bool) -> (window: [Int], export: Bool)? {
        let input = NSTextField(frame: NSRect(x: 0, y: 0, width: 390, height: 24))
        input.placeholderString = "x₀, y₀, x₁, y₁"
        input.font = .monospacedDigitSystemFont(ofSize: NSFont.systemFontSize, weight: .regular)
        input.setAccessibilityLabel(localText("Window coordinates in DBU"))
        let box = lastArea ?? viewport.clipWindow(from: .zero, to: CGPoint(x: viewport.size.width, y: viewport.size.height))
        input.stringValue = (box ?? []).map(String.init).joined(separator: ", ")
        let alert = NSAlert()
        alert.messageText = localText("Go to Area or Export SVG")
        let guide = localText("Lower-left and upper-right in DBU (x₀, y₀, x₁, y₁).")
        alert.informativeText = "\(cell) · 1 DBU = \(dbuNm) nm\n\(guide)"
        alert.addButton(withTitle: localText("Zoom to Area"))
        alert.addButton(withTitle: localText("Export SVG…")).isEnabled = canExport
        alert.addButton(withTitle: localText("Cancel")).keyEquivalent = "\u{1b}"
        alert.accessoryView = input
        alert.window.initialFirstResponder = input
        while true {
            input.selectText(nil)
            let response = alert.runModal()
            guard response == .alertFirstButtonReturn || response == .alertSecondButtonReturn else { return nil }
            guard let area = Viewport.parseArea(input.stringValue) else {
                alert.informativeText = localText("Enter four integers with x₀ < x₁ and y₀ < y₁.")
                continue
            }
            return (area, response == .alertSecondButtonReturn)
        }
    }

    struct Destination {
        let url: URL
        let labels: Bool
        let transparent: Bool
    }

    static func destination(name: String, root: String, dbuNm: Double, window: [Int],
                            layers: [[Int]], labels: Bool) throws -> Destination? {
        let panel = NSSavePanel()
        panel.allowedContentTypes = [.svg]
        panel.title = localText("Export SVG Clip")
        panel.nameFieldStringValue = name + "-clip.svg"
        let width = distanceString(Viewport.offset(window[2], window[0]) * dbuNm)
        let height = distanceString(Viewport.offset(window[3], window[1]) * dbuNm)
        panel.message = localText("\(root) · \(width) × \(height) · \(layers.count) layers. Choose a new filename.")
        let transparent = NSButton(checkboxWithTitle: localText("Transparent background"), target: nil, action: nil)
        let text = NSButton(checkboxWithTitle: localText("Include text labels"), target: nil, action: nil)
        text.state = labels ? .on : .off
        let settings = NSStackView(views: [text, transparent])
        settings.spacing = 16
        settings.frame.size = settings.fittingSize
        panel.accessoryView = settings
        guard panel.runModal() == .OK, let url = panel.url else { return nil }
        guard !FileManager.default.fileExists(atPath: url.path) else {
            throw EngineError(message: "This file already exists. Choose a new filename to keep the original.")
        }
        return Destination(url: url, labels: text.state == .on, transparent: transparent.state == .on)
    }
}
