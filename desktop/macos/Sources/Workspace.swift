import AppKit
import Observation
import UniformTypeIdentifiers

enum Report {
    case rules([Int], RuleReport)
    case drc([Int], RuleReport)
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
    var selectedItems = [DrawItem]()
    var selection: DrawItem? {
        get { selectedItems.first }
        set { selectedItems = newValue.map { [$0] } ?? [] }
    }
    var secondary: DrawItem? { selectedItems.count > 1 ? selectedItems[1] : nil }
    var marquee: [[Int]] = []
    private(set) var previousMask: Set<[Int]>?
    var workbenchCommand: WorkbenchCommand?
    var instanceCommand: InstanceCommand?
    var instanceInfo: InstanceInfo?
    var instanceReadError: String?
    var parents = [ParentView]()
    var smartSnap = true {
        didSet { if !smartSnap { snapTarget = nil } }
    }
    var snapTarget: SnapTarget?
    var handles: VertexTarget?
    var hoveredHandle: HandleKey?
    var focusedHandle: HandleKey?
    var draggingHandle = false
    var handlePreview: [Int]?
    var activeLayer = [1, 0]
    var snapStep = 1
    var pathWidth = 100
    var draft = [[Int]]()
    var draftCursor: [Int]?
    var highlight: [Int]?
    var measurement: Measurement?
    var marking = false
    var inspector = true
    var grid = true
    var labels = true
    var tool = Tool.inspect {
        didSet {
            if tool.selects && oldValue.selects { marquee = []; endHandles() }
            else { clearSelection() }
        }
    }
    var loading: String?
    var error: String?
    var frameError: String?
    var report: Report?
    var editTarget: EditTarget?
    var vertexTarget: VertexTarget?
    var vertexError: String?
    var editingShape: Bool { editTarget != nil || vertexTarget != nil || workbenchCommand != nil || instanceCommand != nil }
    var searchFocused = false
    private(set) var writing = false
    private var savedCopy: (revision: UInt64, url: URL)?
    var copyURL: URL? {
        guard let savedCopy, metadata?.revision == savedCopy.revision else { return nil }
        return savedCopy.url
    }
    var hasUnsavedChanges: Bool { metadata?.dirty == true && copyURL == nil }
    var title: String { file?.lastPathComponent ?? (metadata == nil ? "layouttk" : String(localized: "Untitled")) }
    private var idle: Bool { metadata != nil && loading == nil && editTarget == nil && workbenchCommand == nil && instanceCommand == nil }
    var ready: Bool { idle && vertexTarget == nil }
    var canUndo: Bool { ready && metadata?.canUndo == true }
    var canRedo: Bool { ready && metadata?.canRedo == true }
    var moveTarget: EditTarget? {
        guard ready, instanceInfo?.array != true, let item = selection, item.kind != "proxy", let element = item.instanceElement else { return nil }
        return .instance(parent: cell, element: element)
    }
    var labelTarget: EditTarget? {
        guard ready, let item = selection, item.kind == "text", let text = item.text else { return nil }
        return .label(definition: item.cell, element: item.element, original: text)
    }
    var dbuNm: Double { metadata?.dbuNm ?? 1 }
    var example: URL? { Bundle.main.url(forResource: "openebl-mzi", withExtension: "oas") }
    let binary: URL

    init(binary: URL? = nil) {
        self.binary = binary ?? Bundle.main.bundleURL.appendingPathComponent("Contents/Helpers/layouttk-engine")
    }

    var layerOrder: [[Int]: Int] = [:]
    private(set) var engine: Engine?
    private var epoch = 0
    var documentID: Int { epoch }
    private var frameRunning = false
    private var requestedFrame = 0
    private var autoFit = true

    func chooseFile(compare: Bool = false) {
        guard !writing, !editingShape else { return }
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

    func open(_ url: URL? = nil) {
        guard allowDiscard() else { return }
        epoch &+= 1
        let token = epoch, executable = binary
        error = nil
        loading = url.map { String(localized: "Opening \($0.lastPathComponent)…") } ?? String(localized: "Creating layout…")
        Task {
            defer { if token == epoch { loading = nil } }
            do {
                let next = try await Task.detached { try Engine(binary: executable) }.value
                let info: Inventory
                if let url { info = try await next.open(url) } else { info = try await next.newLayout() }
                guard token == epoch else { return }
                guard let root = info.topCells.first ?? info.cells.first?.name else {
                    throw EngineError(message: "This layout has no cells.")
                }
                engine = next
                file = url
                savedCopy = nil
                metadata = info
                layerOrder = Dictionary(uniqueKeysWithValues: info.layers.enumerated().map { ($1.id, $0) })
                cells = Dictionary(uniqueKeysWithValues: info.cells.map { ($0.name, $0) })
                expanded = [[root]]
                previousMask = nil
                visible = Set(info.layers.map(\.id))
                activeLayer = info.layers.first?.id ?? [1, 0]
                tool = .inspect
                activate(root)
                if let url, url != example { NSDocumentController.shared.noteNewRecentDocumentURL(url) }
            } catch {
                if token == epoch { self.error = error.localizedDescription }
            }
        }
    }

    // Also called for dropped files, Finder open events and application termination.
    func allowDiscard() -> Bool {
        guard !writing, !editingShape else {
            NSSound.beep()
            return false
        }
        guard hasUnsavedChanges else { return true }
        let alert = NSAlert()
        alert.messageText = String(localized: "Discard unsaved changes?")
        alert.informativeText = file == nil ? String(localized: "Use Save As to keep this layout.")
            : String(localized: "The original file is unchanged. Use Save As to keep a copy of your edits.")
        alert.addButton(withTitle: String(localized: "Cancel")).keyEquivalent = "\r"
        alert.addButton(withTitle: String(localized: "Discard Changes")).hasDestructiveAction = true
        return alert.runModal() == .alertSecondButtonReturn
    }

    func move(parent: String, element: Int, dx: Int, dy: Int) {
        apply(String(localized: "Moving instance…")) { engine in
            try await engine.move(cell: parent, element: element, dx: dx, dy: dy)
        }
    }

    func setText(definition: String, element: Int, text: String) {
        apply(String(localized: "Editing label…")) { engine in
            try await engine.setText(cell: definition, element: element, text: text)
        }
    }

    func undo() {
        guard canUndo else { return }
        apply(String(localized: "Undoing…")) { try await $0.undo() }
    }

    func redo() {
        guard canRedo else { return }
        apply(String(localized: "Redoing…")) { try await $0.redo() }
    }

    var editingField: Bool { searchFocused || editingShape }

    func historyCommand(redo: Bool) {
        // Keep native text editing undo separate from document history.
        if let field = NSApp.keyWindow?.firstResponder as? NSTextView {
            if redo { field.undoManager?.redo() } else { field.undoManager?.undo() }
        } else if redo { self.redo() } else { undo() }
    }

    func discardDocument() {
        epoch &+= 1
        requestedFrame &+= 1
        engine = nil
        file = nil
        savedCopy = nil
        metadata = nil
        loading = nil
        cells = [:]
        layerOrder = [:]
        visible = []
        previousMask = nil
        parents = []
        expanded = []
        cell = ""
        report = nil
        clearSelection()
        replaceScene(Frame(items: [], truncated: false))
    }

    func chooseDestination() {
        guard ready else { return }
        let panel = NSSavePanel()
        panel.title = String(localized: "Save As…")
        panel.message = file == nil ? String(localized: "Choose a new .gds or .oas file.")
            : String(localized: "Choose a new .gds or .oas file. The original stays open.")
        panel.canCreateDirectories = true
        panel.isExtensionHidden = false
        if let file {
            panel.nameFieldStringValue = file.deletingPathExtension().lastPathComponent
                + "-edited." + file.pathExtension
            if file != example { panel.directoryURL = file.deletingLastPathComponent() }
        } else {
            panel.nameFieldStringValue = title + ".oas"
        }
        let validator = NewLayoutDestination()
        panel.delegate = validator
        withExtendedLifetime(validator) {
            if panel.runModal() == .OK, let url = panel.url {
                saveAs(url)
            }
        }
    }

    func saveAs(_ destination: URL) {
        apply(String(localized: "Saving a copy…"), copyTo: destination) { engine in
            try await engine.saveAs(destination)
        }
    }

    // Load definition coordinates from the engine. Preview points may be
    // simplified outlines or expanded path strokes and must never be edited.
    func requestVertices(onCanvas: Bool = false) {
        guard editableElements.count == 1, let element = editableElements.first, let engine else { return }
        let token = epoch, root = cell
        loading = String(localized: "Reading vertices…")
        Task {
            defer { if token == epoch { loading = nil } }
            do {
                let geometry = try await engine.geometry(cell: root, element: element)
                guard token == epoch, cell == root, selection?.element == element,
                      selection?.editable == true, selectedItems.count == 1 else { return }
                vertexError = nil
                let target = VertexTarget(cell: root, element: element, original: geometry)
                if onCanvas {
                    tool = .inspect
                    handles = target
                    inspector = true
                } else {
                    endHandles()
                    vertexTarget = target
                }
            } catch {
                if token == epoch { self.error = error.localizedDescription }
            }
        }
    }

    func reshape(points: [[Int]], width: Int?) {
        guard let target = vertexTarget else { return }
        vertexError = nil
        apply(String(localized: "Updating vertices…"), reshaping: true) { engine in
            try await engine.reshape(cell: target.cell, element: target.element, points: points, width: width)
        }
    }

    func apply(_ message: String, copyTo: URL? = nil, reveal: [Int]? = nil, reshaping: Bool = false, fitAfter: Bool = false,
               focusNewCell: String? = nil, continueHandles: Bool = false,
               run: @escaping (Engine) async throws -> Inventory) {
        guard idle, (vertexTarget != nil) == reshaping, let engine else { return }
        writing = true
        loading = message
        error = nil
        // Invalidate the in-flight frame before asking the worker to mutate its snapshot.
        requestedFrame &+= 1
        Task {
            defer {
                writing = false
                loading = nil
                requestFrame()
            }
            do {
                let info = try await run(engine)
                if reshaping { vertexTarget = nil }
                metadata = info
                if let copyTo {
                    savedCopy = (info.revision, copyTo)
                    NSDocumentController.shared.noteNewRecentDocumentURL(copyTo)
                } else {
                    // A change can create or remove layers. Keep filters for surviving layers.
                    let next = Dictionary(uniqueKeysWithValues: info.layers.enumerated().map { ($1.id, $0) })
                    visible.formIntersection(next.keys)
                    visible.formUnion(Set(next.keys).subtracting(layerOrder.keys))
                    if let reveal, next[reveal] != nil { visible.insert(reveal) }
                    if var previousMask {
                        previousMask.formIntersection(next.keys)
                        previousMask.formUnion(Set(next.keys).subtracting(layerOrder.keys))
                        self.previousMask = previousMask
                    }
                    layerOrder = next
                    autoFit = false
                    cells = Dictionary(uniqueKeysWithValues: info.cells.map { ($0.name, $0) })
                    let disappearing = cells[cell] == nil
                    if let focusNewCell, cells[focusNewCell] != nil {
                        parents.append(ParentView(cell: cell, viewport: viewport))
                        cell = focusNewCell
                    } else if disappearing {
                        cell = parents.last(where: { cells[$0.cell] != nil })?.cell
                            ?? info.topCells.first ?? info.cells.first?.name ?? ""
                        parents = []
                    }
                    report = nil
                    if continueHandles, let target = handles {
                        // Keep handle mode across independent undoable drags. Always
                        // reload centerlines or vertices from the committed record.
                        do {
                            let fresh = try await engine.geometry(cell: target.cell, element: target.element)
                            if handles?.element == target.element, cell == target.cell {
                                hoveredHandle = nil
                                focusedHandle = nil
                                handles = VertexTarget(cell: target.cell, element: target.element, original: fresh)
                            } else { clearSelection() }
                        } catch {
                            clearSelection()
                            self.error = error.localizedDescription
                        }
                    } else { clearSelection() }
                    replaceScene(Frame(items: [], truncated: false))
                    if fitAfter || disappearing || focusNewCell != nil { fit() }
                }
            } catch {
                if reshaping { vertexError = error.localizedDescription }
                else { self.error = error.localizedDescription }
            }
        }
    }

    func activate(_ name: String, retainParents: Bool = false) {
        guard cells[name] != nil else { return }
        if !retainParents { parents = [] }
        cell = name
        report = nil
        cursor = nil
        clearSelection()
        replaceScene(Frame(items: [], truncated: false))
        fit()
    }

    func fit(_ bounds: [Int]? = nil) {
        autoFit = bounds == nil
        viewport.fit(bounds ?? cells[cell]?.bounds ?? [-3000, -2300, 7000, 5300], padding: autoFit ? 0.09 : 0.45)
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

    func overviewFrame() async throws -> Frame? {
        guard let engine, let bounds = cells[cell]?.bounds else { return nil }
        var overview = Viewport(size: CGSize(width: 160, height: 100))
        overview.fit(bounds)
        let layers = visible.count == layerOrder.count ? nil : Array(visible)
        return try await engine.frame(cell: cell, window: overview.window, layers: layers,
                                      scale: overview.dbuPerPoint)
    }

    func center(on point: [Int]) {
        guard point.count == 2 else { return }
        autoFit = false
        viewport.center = CGPoint(x: Viewport.offset(point[0], viewport.anchor[0]),
                                  y: Viewport.offset(point[1], viewport.anchor[1]))
        requestFrame()
    }

    func pan(_ dx: Double, _ dy: Double) {
        autoFit = false
        viewport.pan(dx: dx, dy: dy)
        requestFrame()
    }

    func setLayers(_ layers: Set<[Int]>, isolating: Bool = false) {
        if isolating {
            if previousMask == nil { previousMask = visible }
        } else { previousMask = nil }
        guard layers != visible else { return }
        visible = layers
        endHandles()
        instanceInfo = nil
        selectedItems = []
        marquee = []
        highlight = nil
        requestFrame()
    }

    func restoreLayers() {
        if let previousMask { setLayers(previousMask) }
    }

    func clearSelection() {
        endHandles()
        instanceInfo = nil
        instanceReadError = nil
        highlight = nil
        selectedItems = []
        marquee = []
        draft = []
        draftCursor = nil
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
        snapTarget = nil
        if let handles, let item = next.items.first(where: {
            $0.editable == true && $0.cell == handles.cell && $0.element == handles.element
        }) {
            selection = item
        }
        scene = next
        frameVersion &+= 1
    }

    // Keep at most one frame in flight and coalesce scroll and resize events.
    // Responses from an older cell, mask, viewport or file are discarded.
    private func requestFrame() {
        requestedFrame &+= 1
        frameError = nil
        guard !writing, !frameRunning, engine != nil, viewport.size != .zero else { return }
        frameRunning = true
        Task {
            defer { frameRunning = false }
            while !writing, let engine {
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

    func check(_ format: String) {
        inspectFile(String(localized: "Checking conversion…")) { engine in
            .check(format, try await engine.check(format))
        }
    }

    func inspectFile(_ message: String, run: @escaping (Engine) async throws -> Report) {
        guard let engine, ready else { return }
        let token = epoch, root = cell
        loading = message
        Task {
            defer { if token == epoch { loading = nil } }
            do {
                let result = try await run(engine)
                guard token == epoch, cell == root else { return }
                clearSelection()
                report = result
                inspector = true
            } catch {
                if token == epoch { self.error = error.localizedDescription }
            }
        }
    }
}
