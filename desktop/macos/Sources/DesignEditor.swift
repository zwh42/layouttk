import SwiftUI
import UniformTypeIdentifiers

enum DesignAction { case fit, zoomIn, zoomOut, cancel, select, ruler, clip, view3D, export3D, area, polygon, vertices, deletePolygon }

extension FocusedValues {
    private struct ActionKey: FocusedValueKey { typealias Value = (DesignAction) -> Void }
    var designAction: ((DesignAction) -> Void)? {
        get { self[ActionKey.self] }
        set { self[ActionKey.self] = newValue }
    }
}

private enum Pencil: CaseIterable {
    case select, ruler, polygon, box, text, path, instance, partial, ellipse, pan, svg
    var key: String {
        switch self {
        case .select: "S"
        case .partial: "E"
        case .box: "B"
        case .polygon: "P"
        case .path: "⇧P"
        case .text: "T"
        case .instance: "I"
        case .ruler: "R"
        case .ellipse, .pan, .svg: ""
        }
    }
    var title: LocalizedStringKey {
        switch self {
        case .partial: "Partial"
        case .path: "Path"
        case .text: "Text"
        case .instance: "Instance"
        case .ellipse: "Ellipse"
        case .ruler: "Measure"
        case .select: "Select"
        case .box: "Rectangle"
        case .polygon: "Polygon"
        case .pan: "Pan"
        case .svg: "SVG Clip"
        }
    }
    var icon: String {
        switch self {
        case .partial: "point.topleft.down.to.point.bottomright.curvepath"
        case .path: "line.diagonal"
        case .text: "character.cursor.ibeam"
        case .instance: "square.stack.3d.up"
        case .ellipse: "circle"
        case .ruler: "ruler"
        case .select: "cursorarrow"
        case .box: "rectangle"
        case .polygon: "pentagon"
        case .pan: "hand.raised"
        case .svg: "crop"
        }
    }
    var hint: LocalizedStringKey {
        switch self {
        case .partial: "Drag a vertex or a box corner"
        case .path: "Click for each bend · Return to finish"
        case .text: "Enter a label and click to place"
        case .instance: "Choose a child cell and click to place"
        case .ellipse: "Drag an ellipse · Shift for a circle"
        case .ruler: "Click twice or drag to measure"
        case .select: "Drag empty space to select · Drag objects to move"
        case .box: "Drag a rectangle · Shift for a square"
        case .polygon: "Click to add vertices · Click the first point to close"
        case .pan: "Drag to pan"
        case .svg: "Drag a rectangle to export visible layers · Esc to cancel"
        }
    }
}

struct DesignEditor: View {
    @Binding var document: Design
    @Environment(\.undoManager) private var undo
    @State private var child: String?
    @State private var target = ""
    @State private var label = "LABEL"
    @State private var width = "200"
    @State private var vertex: Int?
    @State private var ruler: Measurement?
    @State private var rulerStart: [Int]?
    @State private var rulerBase: [Int]?
    @State private var propertyDrafts = [UUID: DesignShape]()
    @State private var options = false
    @State private var modifiers: EventModifiers = []
    @State private var firstCorner: [Int]?
    @State private var tool = Pencil.box
    @State private var view = Viewport(dbuPerPoint: 10)
    @State private var pinch = 1.0
    @State private var startView: Viewport?
    @State private var snap = 100
    @State private var active = [1, 0]
    @State private var hidden = Set<[Int]>()
    @State private var selectedIDs = Set<UUID>()
    @State private var marquee: CGRect?
    @State private var moving = [DesignShape]()
    @State private var deleting: [Int]?
    @State private var editingPoints: DesignShape?
    @State private var rulerDirection = RulerDirection.free
    @State private var objectSnap = true
    @State private var gridSnap = true
    @State private var snapped = false
    private var grid: DesignGrid { document.grid }
    private var group: [DesignShape] { shapes.filter { selectedIDs.contains($0.id) } }
    private var selected: UUID? {
        get { selectedIDs.count == 1 ? selectedIDs.first : nil }
        nonmutating set { selectedIDs = Set([newValue].compactMap { $0 }) }
    }
    @State private var vertices: [[Int]] = []
    @State private var preview: DesignShape?
    @State private var cursor: [Int]?
    @State private var addLayer = false
    @State private var pair = ["2", "0"]
    @State private var error: String?
    @State private var exporting = false
    @State private var lastArea: [Int]?
    @FocusState private var focused: Bool

    private var editing: String? { child.flatMap { document.children.contains($0) ? $0 : nil } }
    private var shapes: [DesignShape] { document.contents(of: editing) }
    private var reference: String { document.children.contains(target) ? target : document.children.first ?? "" }
    private var pitchOptions: [Int] { [1, 5, 10, 50, 100, 500, 1000] }
    private var layer: [Int] { document.layers.contains(active) ? active : document.layers[0] }
    private var selection: DesignShape? { shapes.first { $0.id == selected } }
    private func color(_ pair: [Int]) -> Color { Color(nsColor: Ink.layer(document.layers.firstIndex(of: pair) ?? 0)) }

    var body: some View {
        HStack(spacing: 0) {
            VStack(spacing: 0) {
                controls.disabled(editingPoints != nil)
                Divider()
                board.allowsHitTesting(editingPoints == nil)
                status
            }
            Divider()
            if let shape = editingPoints {
                vertexPanel(shape).frame(width: 300).background(.regularMaterial)
            } else { sidebar }
        }
        .frame(minWidth: 1080, minHeight: 570)
        .focusedSceneValue(\.designAction, { action in
            switch action {
            case .fit: fit()
            case .zoomIn: zoom(2)
            case .zoomOut: zoom(0.5)
            case .clip, .area: beginClip(enterBounds: action == .area)
            case .view3D: view3D()
            case .export3D: view3D(export: true)
            case .select, .ruler, .polygon:
                if editingPoints == nil {
                    tool = action == .select ? .select : (action == .ruler ? .ruler : .polygon)
                }
            case .vertices:
                if editingPoints == nil, let shape = group.first { editVertices(shape) }
            case .deletePolygon:
                if editingPoints == nil, let shape = selection, shape.detail == nil { remove() }
            case .cancel:
                if editingPoints != nil { closeVertices() }
                else { cancel(); selected = nil; tool = .select }
            }
        })
        .toolbar {
            ToolbarItem {
                Button("3D View", systemImage: "cube") { view3D() }
                    .help("Open visible layers in a local 3D view (⌘4)")
                    .disabled(exporting || !vertices.isEmpty || firstCorner != nil || editingPoints != nil)
            }
            ToolbarItem {
                Button("Tool Options", systemImage: "slider.horizontal.3") { options = true }.help("Tool Options").disabled(editingPoints != nil)
            }
            ToolbarItem {
                Menu {
                    Button("GDSII (.gds)") { export("gds") }
                    Button("OASIS (.oas)") { export("oas") }
                    Divider()
                    Button("Export SVG Clip") { beginClip(enterBounds: false) }
                    Button("Go to Area or Export SVG…") { beginClip(enterBounds: true) }
                } label: { Label("Export", systemImage: "square.and.arrow.up") }
                .menuStyle(.borderedButton).labelStyle(.titleAndIcon)
                .disabled(exporting || !vertices.isEmpty || firstCorner != nil || editingPoints != nil)
            }
        }
        .alert("Layout Error", isPresented: Binding(get: { error != nil }, set: { if !$0 { error = nil } })) {
            Button("OK") { error = nil }
        } message: { Text(error ?? "") }
        .onAppear { focused = true; width = grid.format(200) }
        .onChange(of: document.shapes) {
            selectedIDs.formIntersection(shapes.map(\.id))
            if let editingPoints, !shapes.contains(editingPoints) { closeVertices() }
        }
        .alert("Delete Layer", isPresented: Binding(get: { deleting != nil },
            set: { if !$0 { deleting = nil } }), presenting: deleting) { pair in
            Button("Delete", role: .destructive) {
                cancel()
                selected = nil
                document.deleteLayer(pair)
                active = layer
                hidden.remove(active)
            }
            Button("Cancel", role: .cancel) {}
        } message: { pair in
            let count = document.shapes.filter { $0.target == nil && $0.layer == pair }.count
            Text("Remove \(pair[0])/\(pair[1]) and \(count) objects across all cells? This can be undone.")
        }
        .onChange(of: tool) { cancel(); focused = true }
        .onChange(of: rulerDirection) { if let rulerStart, let cursor { updateRuler(from: rulerStart, to: screen(cursor)) } }
        .onChange(of: document.children) { if editing == nil { child = nil } }
        .onChange(of: editing) { cancel(); lastArea = nil; ruler = nil; selected = nil; tool = .select; fit() }
        .sheet(isPresented: $options) {
            VStack(alignment: .leading, spacing: 12) {
                Text("Tool Options").font(.title2)
                toolOptions
                if selection != nil { properties }
                Button("Done") { options = false }.keyboardShortcut(.defaultAction)
            }.padding(22).frame(width: 330)
        }
        .onChange(of: document.layers) { hidden.formIntersection(document.layers) }
    }

    private var sidebar: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                Label("Top cell", systemImage: "square.stack.3d.up").font(.headline)
                TextField("Top cell", text: $document.top).textFieldStyle(.roundedBorder)
                Text(verbatim: "DBU  \(grid.format(1)) nm").foregroundStyle(.secondary).font(.callout)
                if !document.children.isEmpty {
                    Picker("Edit cell", selection: $child) {
                        Text(document.top).tag(String?.none)
                        ForEach(document.children, id: \.self) { Text($0).tag(Optional($0)) }
                    }
                }
                layers
                Divider()
                properties
            }.padding(18)
        }.frame(width: 264).background(.regularMaterial)
    }

    private func vertexPanel(_ original: DesignShape) -> some View {
        let items = group
        let index = items.firstIndex(of: original) ?? 0
        return VStack(spacing: 0) {
            if items.count > 1 {
                HStack {
                    Button("Previous", systemImage: "chevron.left") { showVertexPage(items[index-1]) }
                        .disabled(index == 0 || preview?.valid != true)
                    Spacer()
                    Text(verbatim: "\(index+1) / \(items.count)").monospacedDigit()
                    Spacer()
                    Button("Next", systemImage: "chevron.right") { showVertexPage(items[index+1]) }
                        .disabled(index+1 >= items.count || preview?.valid != true)
                }.padding()
                Divider()
            }
            VertexEditor(shape: propertyDrafts[original.id] ?? original, grid: grid, update: { preview = $0 }) { changed in
                if let changed {
                    var changes = propertyDrafts
                    changes[changed.id] = changed
                    document.shapes = document.shapes.map { changes[$0.id] ?? $0 }
                }
                closeVertices()
            }.id(original.id)
        }
    }

    private func showVertexPage(_ shape: DesignShape) {
        if let preview { propertyDrafts[preview.id] = preview }
        editingPoints = shape
        preview = propertyDrafts[shape.id] ?? shape
    }

    private func closeVertices() {
        propertyDrafts = [:]
        editingPoints = nil
        preview = nil
        focused = true
    }

    private func editVertices(_ shape: DesignShape) {
        cancel()
        showVertexPage(shape)
        focused = false
    }

    private var controls: some View {
        HStack(spacing: 6) {
            ForEach(Pencil.allCases, id: \.self) { item in
                Button {
                    if item == .svg { beginClip(enterBounds: false) } else { tool = item }
                    focused = true
                } label: {
                    VStack(spacing: 4) {
                        Image(systemName: item.icon).font(.system(size: 15)).frame(height: 18)
                        Text(item.title).font(.caption)
                    }.frame(minWidth: 41).padding(.horizontal, 2).padding(.vertical, 5)
                        .foregroundStyle(tool == item ? Color.white : .primary)
                        .background(tool == item ? Color.accentColor : .clear, in: RoundedRectangle(cornerRadius: 7))
                        .contentShape(Rectangle())
                }.buttonStyle(.plain).help(Text(item.title) + Text("  " + item.key))
                    .accessibilityAddTraits(tool == item ? .isSelected : [])
            }
            Spacer()
            Picker("Snap", selection: $snap) {
                ForEach(pitchOptions, id: \.self) { n in
                    Text(distanceString(Double(n)*grid.nm)).tag(n)
                }
            }.fixedSize()
            Group {
                Button("Zoom Out", systemImage: "minus.magnifyingglass") { zoom(0.5) }
                Button("Zoom In", systemImage: "plus.magnifyingglass") { zoom(2) }
                Button("Fit Cell", systemImage: "arrow.up.left.and.arrow.down.right") { fit() }
            }.labelStyle(.iconOnly).buttonStyle(.borderless)
        }.padding(.horizontal, 16).frame(height: 62)
    }

    private var status: some View {
        HStack {
            Circle().fill(color(layer)).frame(width: 9)
            Text(verbatim: "\(layer[0])/\(layer[1])")
            if tool == .svg, let marquee, let bounds = view.designClipWindow(marquee) {
                let width = distanceString(Viewport.offset(bounds[2], bounds[0]) * grid.nm)
                let height = distanceString(Viewport.offset(bounds[3], bounds[1]) * grid.nm)
                Text(verbatim: "SVG   \(width) × \(height)")
            } else if tool == .ruler, let ruler {
                Text(distanceString(ruler.length * grid.nm))
                Text(verbatim: "ΔX \(grid.format(Int(ruler.dx)))   ΔY \(grid.format(Int(ruler.dy))) nm")
            } else if let preview {
                let b = preview.bounds
                Text(verbatim: "\(grid.format(b[2]-b[0])) × \(grid.format(b[3]-b[1])) nm")
            } else { Text(tool.hint).lineLimit(1) }
            Spacer()
            if let cursor { Text(verbatim: "X \(grid.format(cursor[0]))   Y \(grid.format(cursor[1])) nm") }
        }.font(.callout).monospacedDigit().padding(.horizontal, 16).frame(height: 34)
    }

    private var layers: some View {
        VStack(spacing: 5) {
            HStack {
                Text("Layers").font(.headline)
                Spacer()
                Button("Add Layer", systemImage: "plus") {
                    pair = [String((1...65535).first { !document.layers.contains([$0, 0]) } ?? 0), "0"]
                    addLayer = true
                }.labelStyle(.iconOnly).popover(isPresented: $addLayer) { layerForm }
            }
            ForEach(document.layers, id: \.self) { item in
                HStack {
                    Button {
                        cancel()
                        active = item
                        hidden.remove(item)
                        selected = nil
                    } label: {
                        HStack {
                            RoundedRectangle(cornerRadius: 4).fill(color(item)).frame(width: 16, height: 16)
                            Text(verbatim: "\(item[0])/\(item[1])").fontWeight(.medium)
                            Spacer()
                            Text(String(shapes.flatMap(document.placed).filter { $0.layer == item }.count)).foregroundStyle(.secondary)
                        }.contentShape(Rectangle())
                    }
                    Button {
                        if hidden.contains(item) { hidden.remove(item) }
                        else {
                            hidden.insert(item)
                            selected = nil
                            if item == layer { cancel() }
                        }
                    } label: { Image(systemName: hidden.contains(item) ? "eye.slash" : "eye") }
                    .help("Visibility affects SVG clips. GDSII and OASIS include all layers.")
                }.buttonStyle(.plain).padding(9)
                    .background(layer == item ? Color.accentColor.opacity(0.16) : .clear,
                                in: RoundedRectangle(cornerRadius: 7))
                    .contentShape(Rectangle())
                    .contextMenu {
                        Button("Delete Layer", systemImage: "trash", role: .destructive) { deleting = item }
                    }
            }
        }
    }

    private var layerForm: some View {
        let numbers = pair.compactMap { UInt16($0).map(Int.init) }
        return VStack(alignment: .leading) {
            Text("Add Layer").font(.headline)
            LabeledContent("Layer") { TextField("0–65535", text: $pair[0]) }
            LabeledContent("Datatype") { TextField("0–65535", text: $pair[1]) }
            if document.layers.contains(numbers) { Text("Layer already exists").foregroundStyle(.orange) }
            Button("Add Layer") {
                document.layers.append(numbers)
                active = numbers
                selected = nil
                cancel()
                addLayer = false
            }.keyboardShortcut(.defaultAction).disabled(numbers.count != 2 || document.layers.contains(numbers))
        }.textFieldStyle(.roundedBorder).padding().frame(width: 210)
    }

    @ViewBuilder private var toolOptions: some View {
        switch tool {
        case .ruler:
            Text("Measure").font(.headline)
            Toggle("Snap to edges and vertices", isOn: $objectSnap)
            Toggle("Snap to grid", isOn: $gridSnap)
            Picker("Direction", selection: $rulerDirection) {
                Text("Free").tag(RulerDirection.free)
                Text("HV").tag(RulerDirection.hv)
                Text("HVD").tag(RulerDirection.hvd)
            }.pickerStyle(.segmented).labelsHidden()
            Text("HV limits angles to 90°, HVD to 45°.").font(.caption).foregroundStyle(.secondary)
            if let ruler {
                Text(verbatim: "ΔX  \(grid.format(Int(ruler.dx))) nm   ΔY  \(grid.format(Int(ruler.dy))) nm")
                Button("Clear Ruler") { self.ruler = nil; rulerStart = nil }
            }
        case .path:
            LabeledContent("Path width · nm") {
                TextField("Path width · nm", text: $width).frame(width: 110)
            }.textFieldStyle(.roundedBorder)
            Text("Width must be an even number of DBU").font(.caption).foregroundStyle(.secondary)
        case .text:
            LabeledContent("Text") { TextField("Text", text: $label) }.textFieldStyle(.roundedBorder)
        case .instance:
            if editing != nil { Text("Return to the top cell to place instances.") }
            else if document.children.isEmpty { Text("Select a shape and make a cell first.") }
            else {
                Picker("Instance", selection: Binding(get: { reference }, set: { target = $0 })) {
                    ForEach(document.children, id: \.self) { Text($0).tag($0) }
                }
            }
        default:
            Picker("Snap", selection: $snap) {
                ForEach(pitchOptions, id: \.self) { Text(distanceString(Double($0)*grid.nm)).tag($0) }
            }
        }
    }

    @ViewBuilder private var properties: some View {
        if !options && (tool == .path || tool == .text || tool == .instance || tool == .ruler) { toolOptions }
        if group.count > 1 {
            Text("\(group.count) selected").font(.headline)
            HStack {
                Button("Duplicate") { duplicateGroup(group) }
                Button("Delete", role: .destructive) { remove() }
            }
            ForEach(Array(group.enumerated()), id: \.element.id) { i, shape in
                Button {
                    editVertices(shape)
                } label: {
                    Label("#\(i+1)  ·  \(shape.layer[0])/\(shape.layer[1])", systemImage: "pencil")
                }
            }
            Button("Clear Selection") { selected = nil }
        } else if (tool == .polygon || tool == .path) && !vertices.isEmpty {
            Button { finish() } label: {
                if tool == .path { Text("Finish Path") } else { Text("Finish Polygon") }
            }.buttonStyle(.borderedProminent).disabled(vertices.count < (tool == .path ? 2 : 3))
            Button("Remove Last Vertex") { vertices.removeLast() }
            Button("Cancel") { cancel() }
        } else {
            if let shape = selection {
                Text("Selection").font(.headline)
                if !options {
                    Button("Edit vertices (Q)") { editVertices(shape) }
                }
                if let name = shape.target {
                    Button { child = name } label: { Label(name, systemImage: "square.and.pencil") }
                } else {
                    if editing == nil {
                        Button("Make Cell") {
                            var n = 1
                            while document.children.contains("CELL_\(n)") || document.top == "CELL_\(n)" { n += 1 }
                            let name = "CELL_\(n)"
                            document.makeCell(from: shape, name: name)
                            target = name
                            tool = .instance
                        }
                    }
                    Picker("Layer", selection: Binding(get: { shape.layer }, set: { value in
                        var changed = shape
                        changed.layer = value
                        commit(changed)
                    })) {
                        ForEach(document.layers, id: \.self) { Text(verbatim: "\($0[0])/\($0[1])").tag($0) }
                    }
                }
                HStack {
                    Button("Duplicate") { duplicate(shape) }
                    Button("Delete", role: .destructive) { remove() }
                }
                Button("Clear Selection") { selected = nil }
            }
            if selection != nil || tool == .box {
                PositionForm(shape: selection, layer: selection?.layer ?? layer, grid: grid) { commit($0) }.id(selection)
            } else { Text(tool.hint).foregroundStyle(.secondary) }
        }
    }

    private func commit(_ input: DesignShape) {
        var shape = input
        shape.owner = editing
        guard shape.valid else {
            error = localText("Check dimensions, vertices and coordinate range.")
            return
        }
        if let index = document.shapes.firstIndex(where: { $0.id == shape.id }) {
            document.shapes[index] = shape
        } else { document.shapes.append(shape) }
        active = shape.layer
        hidden.remove(active)
        selected = shape.id
    }

    private func duplicate(_ shape: DesignShape) {
        var copy = shape.moved(dx: snap, dy: snap)
        copy.id = UUID()
        commit(copy)
    }

    private func duplicateGroup(_ originals: [DesignShape]) {
        let copies = originals.map { shape in
            var copy = shape.moved(dx: snap, dy: snap)
            copy.id = UUID()
            return copy
        }
        guard !copies.isEmpty, copies.allSatisfy(\.valid) else { return }
        document.shapes.append(contentsOf: copies)
        selectedIDs = Set(copies.map(\.id))
    }

    private func remove() {
        document.shapes.removeAll { selectedIDs.contains($0.id) }
        selected = nil
    }

    private func cancel() {
        if rulerStart != nil { ruler = nil }
        rulerStart = nil
        rulerBase = nil
        marquee = nil
        moving = []
        snapped = false
        firstCorner = nil
        vertex = nil
        preview = nil
        startView = nil
        vertices = []
    }

    private func finish() {
        guard vertices.count >= (tool == .path ? 2 : 3) else { return }
        let polygon = DesignShape(layer: layer, detail: tool == .path ? .path(grid.units(width) ?? 0) : nil, points: vertices)
        commit(polygon)
        if polygon.valid { cancel() }
    }

    private func beginClip(enterBounds: Bool) {
        guard !exporting, editingPoints == nil, startView == nil else { return }
        guard vertices.isEmpty, firstCorner == nil else {
            error = localText("Finish or cancel the current shape before clipping.")
            return
        }
        guard !document.children.contains(document.top), !document.top.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
            error = localText("Enter a top cell name.")
            return
        }
        let visible = document.clipLayers(in: editing, hidden: hidden)
        if enterBounds {
            guard let choice = ClipDialogs.area(cell: editing ?? document.top, dbuNm: grid.nm,
                viewport: view, lastArea: lastArea, canExport: !visible.isEmpty) else { return }
            lastArea = choice.window
            if choice.export { exportClip(choice.window) }
            else { tool = .select; view.fit(choice.window, padding: 0.09) }
        } else if visible.isEmpty {
            error = localText("Select at least one layer before exporting.")
        } else {
            selected = nil
            tool = .svg
            focused = true
        }
    }

    private func view3D(export: Bool = false) {
        guard !exporting, vertices.isEmpty, firstCorner == nil, editingPoints == nil, startView == nil else { return }
        let snapshot = document, cell = editing, window = view.window
        let visible = snapshot.clipLayers(in: cell, hidden: hidden)
        let helpers = Bundle.main.bundleURL.appendingPathComponent("Contents/Helpers")
        guard !visible.isEmpty else {
            error = localText("Select at least one layer before exporting.")
            return
        }
        let url: URL?
        do {
            url = export ? try View3D.destination() : nil
            if export && url == nil { return }
        } catch { self.error = error.localizedDescription; return }
        exporting = true
        Task {
            defer { exporting = false }
            do {
                if let url {
                    _ = try await snapshot.export3D(to: url, child: cell, layers: visible, window: window, helpers: helpers)
                    NSWorkspace.shared.activateFileViewerSelecting([url])
                } else {
                    let mesh = try await snapshot.mesh3D(child: cell, layers: visible, window: window, helpers: helpers)
                    try View3D.open(mesh)
                }
            } catch { self.error = error.localizedDescription }
        }
    }

    private func exportClip(_ window: [Int]) {
        guard !exporting else { return }
        lastArea = window
        let snapshot = document, cell = editing
        let visible = snapshot.clipLayers(in: cell, hidden: hidden)
        guard !visible.isEmpty else {
            error = localText("Select at least one layer before exporting.")
            return
        }
        let destination: ClipDialogs.Destination
        do {
            guard let result = try ClipDialogs.destination(name: "layouttk", root: cell ?? snapshot.top,
                dbuNm: grid.nm, window: window, layers: visible, labels: true) else { return }
            destination = result
        } catch { self.error = error.localizedDescription; return }
        let helpers = Bundle.main.bundleURL.appendingPathComponent("Contents/Helpers")
        exporting = true
        Task {
            defer { exporting = false }
            do {
                _ = try await snapshot.exportSVG(to: destination.url, child: cell, layers: visible, window: window,
                    labels: destination.labels, transparent: destination.transparent, helpers: helpers)
                NSWorkspace.shared.activateFileViewerSelecting([destination.url])
            } catch { self.error = error.localizedDescription }
        }
    }

    private func export(_ suffix: String) {
        guard !document.children.contains(document.top), !document.top.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
            error = localText("Enter a top cell name.")
            return
        }
        let panel = NSSavePanel()
        panel.allowedContentTypes = [UTType(filenameExtension: suffix)!]
        panel.nameFieldStringValue = document.top + "." + suffix
        guard panel.runModal() == .OK, let url = panel.url else { return }
        let snapshot = document
        let binary = Bundle.main.bundleURL.appendingPathComponent("Contents/Helpers/layouttk-create")
        exporting = true
        Task {
            defer { exporting = false }
            do {
                try await Task.detached { try snapshot.export(to: url, binary: binary) }.value
                NSWorkspace.shared.activateFileViewerSelecting([url])
            } catch { self.error = error.localizedDescription }
        }
    }

    private var board: some View {
        Canvas { context, size in
            drawGrid(&context, size)
            for shape in shapes where shape.id != preview?.id {
                let item = moving.first { $0.id == shape.id } ?? propertyDrafts[shape.id] ?? shape
                draw(item, in: &context, highlight: editingPoints == nil && selectedIDs.contains(shape.id))
            }
            if let preview { draw(preview, in: &context, highlight: true) }
            if let marquee {
                context.fill(Path(marquee), with: .color(.cyan.opacity(0.12)))
                context.stroke(Path(marquee), with: .color(.cyan), style: StrokeStyle(lineWidth: 1, dash: [5, 3]))
            }
            if let firstCorner, let cursor, preview == nil {
                if let draft = cornerShape(firstCorner, cursor, square: modifiers.contains(.shift)) {
                    draw(draft, in: &context, highlight: true)
                }
            }
            if let ruler {
                var line = Path()
                line.addLines([screen(ruler.start), screen(ruler.end)])
                context.stroke(line, with: .color(.yellow), lineWidth: 1.5)
                handle(ruler.start, in: &context, radius: 3)
                handle(ruler.end, in: &context, radius: 3)
                context.draw(Text(distanceString(ruler.length * grid.nm)).foregroundColor(.yellow),
                             at: screen(ruler.end), anchor: .bottomLeading)
            }
            if let first = vertices.first {
                var path = Path()
                path.addLines((vertices + [cursor ?? first]).map(screen))
                if tool == .path, let w = grid.units(width), w > 0 {
                    context.stroke(path, with: .color(color(layer).opacity(0.36)), lineWidth: Double(w) / view.dbuPerPoint)
                } else if vertices.count >= 2 {
                    context.fill(path, with: .color(color(layer).opacity(0.16)))
                }
                context.stroke(path, with: .color(color(layer)), lineWidth: 1.5)
                for point in vertices { handle(point, in: &context, radius: point == first ? 5 : 3) }
            }
            if tool == .ruler, let cursor {
                let p = screen(cursor)
                let mark = CGRect(x: p.x-5, y: p.y-5, width: 10, height: 10)
                context.stroke(Path(mark), with: .color(snapped ? .green : .yellow), lineWidth: 1.5)
            }
            if let cursor, tool == .box || tool == .polygon || tool == .path {
                let p = screen(cursor)
                var cross = Path()
                cross.move(to: CGPoint(x: p.x-9, y: p.y))
                cross.addLine(to: CGPoint(x: p.x+9, y: p.y))
                cross.move(to: CGPoint(x: p.x, y: p.y-9))
                cross.addLine(to: CGPoint(x: p.x, y: p.y+9))
                context.stroke(cross, with: .color(.white), lineWidth: 1)
            }
        }
        .background(Color(nsColor: Ink.background)).contentShape(Rectangle()).clipped()
        .onGeometryChange(for: CGSize.self) { $0.size } action: { size in
            let initial = view.size == .zero
            view.size = size
            if initial && !document.shapes.isEmpty { fit() }
        }
        .onContinuousHover { phase in
            if case .active(let p) = phase {
                if let rulerStart { updateRuler(from: rulerStart, to: p) }
                else if startView == nil { cursor = tool == .ruler ? rulerPoint(p) : location(p) }
            } else { cursor = nil }
        }
        .onModifierKeysChanged(mask: [.shift, .control]) { _, value in modifiers = value }
        .gesture(DragGesture(minimumDistance: 0).onChanged(drag).onEnded(endDrag))
        .simultaneousGesture(MagnifyGesture().onChanged { gesture in
            guard tool != .svg || startView == nil else { return }
            zoom(gesture.magnification / pinch)
            pinch = gesture.magnification
        }.onEnded { _ in pinch = 1 })
        .focusable().focused($focused).focusEffectDisabled()
        .onCopyCommand { copySelection(cut: false) }
        .onCutCommand { copySelection(cut: true) }
        .onPasteCommand(of: [UTType(exportedAs: Self.shapeType, conformingTo: .data)]) { providers in
            guard let first = providers.first, first.hasItemConformingToTypeIdentifier(Self.shapeType) else { return }
            first.loadDataRepresentation(forTypeIdentifier: Self.shapeType) { data, _ in
                guard let data, let shape = try? JSONDecoder().decode(DesignShape.self, from: data),
                      shape.valid, shape.layer.count == 2 else { return }
                Task { @MainActor in
                    guard shape.target == nil || (editing == nil && document.children.contains(shape.target!)) else { return }
                    var copy = shape
                    if !document.layers.contains(copy.layer) { copy.layer = layer }
                    duplicate(copy)
                }
            }
        }
        .onKeyPress(phases: .down, action: key)
    }

    private static let shapeType = "org.nanoopc.layouttk.shape"

    private func copySelection(cut: Bool) -> [NSItemProvider] {
        guard let selection, let data = try? JSONEncoder().encode(selection) else { return [] }
        let provider = NSItemProvider(item: data as NSData, typeIdentifier: Self.shapeType)
        if cut { remove() }
        return [provider]
    }

    private func key(_ event: KeyPress) -> KeyPress.Result {
        guard editingPoints == nil else { return .ignored }
        let modifiers = event.modifiers.intersection([.command, .control, .option, .shift])
        let name = event.characters.lowercased()
        if modifiers == .command || modifiers == .control {
            switch name {
            case "a":
                selectedIDs = Set(shapes.filter { shape in
                    document.placed(shape).contains { !hidden.contains($0.layer) }
                }.map(\.id))
            case "b": duplicateGroup(group)
            case "y": undo?.redo()
            case "z": undo?.undo()
            case "k": ruler = nil; rulerStart = nil
            case "=", "+": zoom(2)
            case "-": zoom(0.5)
            default: return .ignored
            }
            return .handled
        }
        guard modifiers.isEmpty || modifiers == .shift else { return .ignored }
        let shift = modifiers.contains(.shift)
        switch event.key {
        case .escape:
            cancel()
            selected = nil
            tool = .select
        case .delete, .deleteForward:
            if vertices.isEmpty { remove() } else { vertices.removeLast() }
        case .space:
            if let cursor {
                let hits = shapes.reversed().filter { shape in
                    document.placed(shape).contains { !hidden.contains($0.layer) && outline($0).contains(screen(cursor)) }
                }
                if !hits.isEmpty {
                    let index = hits.firstIndex { $0.id == selected } ?? -1
                    selected = hits[(index + 1) % hits.count].id
                }
            }
        case .return:
            if tool == .ruler { rulerStart = nil } else { finish() }
        case KeyEquivalent(Character(UnicodeScalar(NSF2FunctionKey)!)):
            if shift, !group.isEmpty { fit(group.flatMap(document.placed)) } else { fit() }
        case KeyEquivalent(Character(UnicodeScalar(NSF3FunctionKey)!)): options = true
        default:
            if name == "g" {
                let i = (pitchOptions.firstIndex(of: snap) ?? 0) + (shift ? 1 : -1)
                snap = pitchOptions[min(max(0, i), pitchOptions.count-1)]
            } else if name == "q" {
                if let shape = group.first { editVertices(shape) } else { options = true }
            }
            else if name == "m" { tool = .select }
            else if let item = Pencil.allCases.first(where: {
                !$0.key.isEmpty && $0.key == (shift ? "⇧" : "") + name.uppercased()
            }) { tool = item }
            else { return .ignored }
        }
        return .handled
    }

    private func endDrag(_ event: DragGesture.Value) {
        drag(event)
        if tool == .svg {
            let area = marquee.flatMap(view.designClipWindow)
            startView = nil
            marquee = nil
            if let area { tool = .select; exportClip(area) }
            return
        }
        let point = world(event.location)
        switch tool {
        case .ruler:
            if rulerStart == nil && hypot(event.translation.width, event.translation.height) < 3 {
                rulerStart = ruler?.start
            } else {
                rulerStart = nil
            }
            rulerBase = nil
        case .select:
            if let marquee {
                selectedIDs = Set(shapes.filter { shape in
                    let parts = document.placed(shape).filter { !hidden.contains($0.layer) }
                    return !parts.isEmpty && parts.allSatisfy { marquee.contains(outline($0).boundingRect) }
                }.map(\.id))
            } else if !moving.isEmpty && moving.allSatisfy(\.valid) {
                let replacements = Dictionary(uniqueKeysWithValues: moving.map { ($0.id, $0) })
                document.shapes = document.shapes.map { replacements[$0.id] ?? $0 }
            }
            moving = []
            marquee = nil
        case .polygon, .path:
            if let first = vertices.first, tool == .polygon, vertices.count >= 3,
               hypot(screen(first).x-event.location.x, screen(first).y-event.location.y) < 8 || point == first {
                finish()
            } else if vertices.last == point { finish() }
            else if tool == .path || !vertices.contains(point) { vertices.append(point) }
        case .text:
            commit(DesignShape(layer: layer, detail: .text(label), points: [point]))
        case .instance:
            if editing == nil && !reference.isEmpty {
                commit(DesignShape(layer: layer, detail: .instance(reference), points: [point]))
            }
        case .box, .ellipse:
            if let preview, preview.valid { commit(preview); firstCorner = nil }
            else { firstCorner = point }
        default:
            if let preview { commit(preview) }
        }
        preview = nil
        startView = nil
        vertex = nil
    }

    private func drag(_ event: DragGesture.Value) {
        let origin = event.startLocation
        if tool == .svg {
            if startView == nil { startView = view; focused = true }
            marquee = CGRect(origin: origin, size: event.translation).standardized
            cursor = location(event.location)
            return
        }
        if startView == nil {
            focused = true
            startView = view
            if tool == .select {
                let hit = shapes.last { shape in
                    let placed = document.placed(shape)
                    if placed.isEmpty {
                        let p = screen(shape.points[0])
                        return hypot(p.x-origin.x, p.y-origin.y) < 12
                    }
                    return placed.contains { !hidden.contains($0.layer) && outline($0).contains(origin) }
                }
                if let hit {
                    if !selectedIDs.contains(hit.id) { selected = hit.id }
                } else {
                    selected = nil
                    marquee = CGRect(origin: origin, size: .zero)
                }
                if let hit, hit.target == nil { active = hit.layer }
            } else if tool == .partial {
                for shape in shapes.reversed() where shape.target == nil && !hidden.contains(shape.layer) {
                    if let index = shape.points.firstIndex(where: {
                        let p = screen($0)
                        return hypot(p.x-origin.x, p.y-origin.y) < 10
                    }) {
                        selected = shape.id
                        vertex = index
                        break
                    }
                }
            } else if tool != .pan && tool != .ruler {
                if tool != .instance { hidden.remove(layer) }
                selected = nil
            }
        }
        let a = world(origin), b = world(event.location)
        cursor = b
        switch tool {
        case .box, .ellipse:
            preview = cornerShape(firstCorner ?? a, b, square: eventFlags.contains(.shift))
        case .select:
            if marquee != nil {
                marquee = CGRect(origin: origin, size: event.translation).standardized
            } else {
                moving = a == b ? [] : group.map { $0.moved(dx: b[0]-a[0], dy: b[1]-a[1]) }
            }
        case .partial:
            if a != b, let vertex, var shape = selection, shape.points.indices.contains(vertex) {
                shape.points[vertex] = b
                preview = shape
            } else { preview = nil }
        case .ruler:
            if rulerBase == nil { rulerBase = rulerStart ?? rulerPoint(origin) }
            if let start = rulerBase { updateRuler(from: start, to: event.location) }
        case .pan:
            if var original = startView {
                original.pan(dx: event.translation.width, dy: -event.translation.height)
                view = original
            }
        case .polygon, .path, .text, .instance, .svg: break
        }
    }

    private func updateRuler(from start: [Int], to location: CGPoint) {
        let flags = eventFlags.intersection([.control, .shift])
        let mode: RulerDirection = flags == [.control, .shift] ? .free :
            flags == .shift ? .hv : flags == .control ? .hvd : rulerDirection
        let point = rulerPoint(location)
        let end = mode.constrain(point, from: start)
        snapped = snapped && end == point
        cursor = end
        ruler = Measurement(start: start, end: end)
    }

    private var eventFlags: NSEvent.ModifierFlags {
        NSApp.currentEvent?.modifierFlags ?? NSEvent.modifierFlags
    }

    private func cornerShape(_ start: [Int], _ end: [Int], square: Bool) -> DesignShape? {
        let corner = square ? DesignGeometry.square(from: start, to: end) : end
        if tool == .box { return DesignShape(layer: layer, points: [start, corner]) }
        let dx = Double(corner[0]-start[0]) / 2
        let dy = Double(corner[1]-start[1]) / 2
        guard dx != 0 && dy != 0 else { return nil }
        var points = [[Int]]()
        for i in 0..<96 {
            let angle = Double(i) * .pi / 48
            let p = [start[0] + Int((dx * (1 + cos(angle))).rounded()),
                     start[1] + Int((dy * (1 + sin(angle))).rounded())]
            if !points.contains(p) { points.append(p) }
        }
        return points.count >= 3 ? DesignShape(layer: layer, points: points) : nil
    }

    private func rulerPoint(_ p: CGPoint) -> [Int] {
        snapped = false
        if objectSnap {
            var contours: [[CGPoint]] = []
            for shape in shapes.flatMap(document.placed) where !hidden.contains(shape.layer) {
                if case .text = shape.detail {
                    contours.append([screen(shape.points[0])])
                    continue
                }
                var line: [CGPoint] = []
                outline(shape).forEach { element in
                    switch element {
                    case .move(let point):
                        if !line.isEmpty { contours.append(line) }
                        line = [point]
                    case .line(let point): line.append(point)
                    case .closeSubpath:
                        if let first = line.first { line.append(first) }
                    default: break
                    }
                }
                if !line.isEmpty { contours.append(line) }
            }
            if let nearest = DesignGeometry.nearest(p, contours: contours) {
                snapped = true
                return view.world(CGPoint(x: nearest.x, y: view.size.height-nearest.y))
            }
        }
        if gridSnap { return world(p) }
        return view.world(CGPoint(x: p.x, y: view.size.height-p.y)).map { Int(Int32(clamping: $0)) }
    }

    private func zoom(_ factor: Double) {
        view.zoom(by: factor)
        view.dbuPerPoint = min(20_000_000, view.dbuPerPoint)
    }

    private func fit(_ subset: [DesignShape]? = nil) {
        let boxes = (subset ?? shapes.flatMap(document.placed)).filter { !hidden.contains($0.layer) }.map { shape in
            var b = shape.bounds
            if case .path(let width) = shape.detail {
                let r = width / 2
                b = [b[0]-r, b[1]-r, b[2]+r, b[3]+r]
            }
            return b
        }
        guard !boxes.isEmpty else { view = Viewport(dbuPerPoint: 10, size: view.size); return }
        view.fit([boxes.map { $0[0] }.min()!, boxes.map { $0[1] }.min()!,
                  boxes.map { $0[2] }.max()!, boxes.map { $0[3] }.max()!])
    }

    private func screen(_ point: [Int]) -> CGPoint {
        let p = view.screen(point)
        return CGPoint(x: p.x, y: view.size.height - p.y)
    }

    private func world(_ p: CGPoint) -> [Int] {
        view.world(CGPoint(x: p.x, y: view.size.height - p.y)).map {
            Int((Double(Int32(clamping: $0)) / Double(snap)).rounded()) * snap
        }
    }

    private func location(_ p: CGPoint) -> [Int] {
        if tool == .svg { return view.world(CGPoint(x: p.x, y: view.size.height - p.y)) }
        return world(p)
    }

    private func outline(_ shape: DesignShape) -> Path {
        let points = shape.points.map(screen)
        if case .path(let width) = shape.detail {
            var path = Path()
            path.addLines(points)
            return path.strokedPath(StrokeStyle(lineWidth: Double(width) / view.dbuPerPoint, lineCap: .butt))
        }
        if case .text(let value) = shape.detail {
            return Path(CGRect(origin: points[0], size: CGSize(width: max(12, value.count * 8), height: 18)))
        }
        if shape.isBox {
            return Path(CGRect(x: points[0].x, y: points[0].y, width: points[1].x-points[0].x,
                               height: points[1].y-points[0].y).standardized)
        }
        var path = Path()
        path.addLines(points)
        path.closeSubpath()
        return path
    }

    private func handle(_ point: [Int], in context: inout GraphicsContext, radius: CGFloat) {
        let p = screen(point)
        context.fill(Path(ellipseIn: CGRect(x: p.x-radius, y: p.y-radius, width: radius*2, height: radius*2)),
                     with: .color(.white))
    }

    private func draw(_ shape: DesignShape, in context: inout GraphicsContext, highlight: Bool) {
        if shape.target != nil {
            let children = document.placed(shape)
            if children.isEmpty {
                context.draw(Text(shape.target ?? "").foregroundColor(.orange),
                             at: screen(shape.points[0]), anchor: .topLeading)
            }
            for child in children { draw(child, in: &context, highlight: highlight) }
            return
        }
        guard !hidden.contains(shape.layer) else { return }
        let path = outline(shape), ink = color(shape.layer)
        if case .text(let value) = shape.detail {
            context.draw(Text(value).font(.body.monospaced()).foregroundColor(highlight ? .white : ink),
                         at: screen(shape.points[0]), anchor: .topLeading)
            return
        }
        context.fill(path, with: .color(ink.opacity(highlight ? 0.46 : 0.27)))
        if case .path(let width) = shape.detail {
            var line = Path()
            line.addLines(shape.points.map(screen))
            context.stroke(line, with: .color(highlight ? .white : ink),
                           lineWidth: min(1.5, Double(width) / view.dbuPerPoint))
        } else {
            context.stroke(path, with: .color(highlight ? .white : ink), lineWidth: highlight ? 1.6 : 1)
        }
        if highlight { for p in shape.points { handle(p, in: &context, radius: 3) } }
    }

    private func drawGrid(_ context: inout GraphicsContext, _ size: CGSize) {
        let origin = screen([0, 0])
        var pitch = Double(snap) / view.dbuPerPoint
        while pitch < 8 { pitch *= 5 }
        for (step, opacity) in [(pitch, 0.055), (pitch * 5, 0.09), (0, 0.32)] {
            var lines = Path()
            for vertical in [true, false] {
                let offset = vertical ? origin.x : origin.y
                var v = step == 0 ? offset : offset.truncatingRemainder(dividingBy: step)
                while v <= (vertical ? size.width : size.height) {
                    lines.move(to: vertical ? CGPoint(x: v, y: 0) : CGPoint(x: 0, y: v))
                    lines.addLine(to: vertical ? CGPoint(x: v, y: size.height) : CGPoint(x: size.width, y: v))
                    if step == 0 { break }
                    v += step
                }
            }
            context.stroke(lines, with: .color(.white.opacity(opacity)), lineWidth: 1)
        }
        context.draw(Text("0, 0").font(.caption.monospacedDigit()).foregroundColor(.gray),
                     at: CGPoint(x: origin.x+6, y: origin.y+6), anchor: .topLeading)
    }
}

private struct PositionForm: View {
    let shape: DesignShape?
    let layer: [Int]
    let grid: DesignGrid
    let submit: (DesignShape) -> Void
    @State private var values: [String]
    @State private var attribute: String

    init(shape: DesignShape?, layer: [Int], grid: DesignGrid, submit: @escaping (DesignShape) -> Void) {
        self.shape = shape
        self.layer = layer
        self.grid = grid
        self.submit = submit
        switch shape?.detail {
        case .path(let width): _attribute = State(initialValue: grid.format(width))
        case .text(let text): _attribute = State(initialValue: text)
        default: _attribute = State(initialValue: "")
        }
        let b = shape?.bounds ?? [0, 0, 1000, 500]
        _values = State(initialValue: [b[0], b[1], b[2]-b[0], b[3]-b[1]].map(grid.format))
    }

    var body: some View {
        let box = shape?.isBox ?? true
        let numbers = values.compactMap(grid.units)
        let labels: [LocalizedStringKey] = ["X", "Y", "Width", "Height"]
        VStack(alignment: .leading, spacing: 10) {
            Text(box ? LocalizedStringKey("Lower left · nm") : LocalizedStringKey("Anchor · nm")).font(.headline)
            ForEach(0..<(box ? 4 : 2), id: \.self) { index in
                LabeledContent { TextField(labels[index], text: $values[index]).frame(width: 126) }
                    label: { Text(labels[index]) }
            }
            if case .path = shape?.detail {
                LabeledContent("Path width · nm") { TextField("Path width · nm", text: $attribute).frame(width: 110) }
            } else if case .text = shape?.detail {
                LabeledContent("Text") { TextField("Text", text: $attribute) }
            }
            if numbers.count != 4 { Text("Coordinates must be multiples of the DBU.").foregroundStyle(.orange) }
            Button {
                let x = numbers[0], y = numbers[1]
                if let shape, !box {
                    var changed = shape.moved(dx: x-shape.bounds[0], dy: y-shape.bounds[1])
                    if case .path = shape.detail { changed.detail = .path(grid.units(attribute) ?? 0) }
                    if case .text = shape.detail { changed.detail = .text(attribute) }
                    submit(changed)
                } else {
                    submit(DesignShape(id: shape?.id ?? UUID(), layer: layer,
                                       points: [[x, y], [x+numbers[2], y+numbers[3]]]))
                }
            } label: {
                if shape == nil { Text("Add Rectangle") } else { Text("Apply") }
            }.buttonStyle(.borderedProminent)
                .disabled(numbers.count != 4 || (box && (numbers[2] <= 0 || numbers[3] <= 0)))
        }.textFieldStyle(.roundedBorder)
    }
}
