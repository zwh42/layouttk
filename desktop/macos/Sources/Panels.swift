import SwiftUI

struct Sidebar: View {
    @Bindable var model: Workspace
    @State private var filter = ""
    @State private var layerFilter = ""
    @FocusState private var findingLayers: Bool
    @State private var hoverLayer: [Int]?

    // Use path-based expansion: shared definitions can occur under many parents.
    private struct Row: Identifiable {
        let cell: Cell
        let path: [String]
        var id: [String] { path }
    }
    private var hierarchy: [Row] {
        guard let info = model.metadata else { return [] }
        if !filter.isEmpty {
            return info.cells.filter { $0.name.localizedCaseInsensitiveContains(filter) }
                .map { Row(cell: $0, path: [$0.name]) }
        }
        var rows = [Row]()
        var queue = info.topCells.reversed().map { [$0] }
        while let path = queue.popLast(), let name = path.last, let cell = model.cells[name] {
            rows.append(Row(cell: cell, path: path))
            if model.expanded.contains(path) {
                queue.append(contentsOf: cell.dependencies.reversed().map { path + [$0] })
            }
        }
        return rows
    }

    var body: some View {
        let flat = model.cells.count == 1
        VSplitView {
            VStack(spacing: 6) {
                HStack {
                    Text("Cells").font(.body.weight(.semibold))
                    Spacer()
                    Text("\(model.cells.count)").foregroundStyle(.secondary).monospacedDigit()
                }.padding(.horizontal, 16).padding(.top, 12)
                HStack(spacing: 5) {
                    Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
                    TextField("Find a cell", text: $filter).textFieldStyle(.plain)
                    if !filter.isEmpty {
                        Button("Clear", systemImage: "xmark.circle.fill") { filter = "" }
                            .buttonStyle(.plain).labelStyle(.iconOnly)
                    }
                }.padding(.horizontal, 9).frame(height: 28)
                    .background(.quaternary.opacity(0.6), in: RoundedRectangle(cornerRadius: 8))
                    .padding(.horizontal, 12)
                let rows = hierarchy
                List(rows, selection: Binding<String?>(
                    get: { model.cell }, set: { if let name = $0 { model.activate(name) } }
                )) { row in
                    HStack(spacing: 5) {
                        if !row.cell.dependencies.isEmpty && filter.isEmpty {
                            let expanded = model.expanded.contains(row.path)
                            Button {
                                if expanded { model.expanded.remove(row.path) }
                                else { model.expanded.insert(row.path) }
                            } label: {
                                Image(systemName: "chevron.right").font(.caption.bold())
                                    .rotationEffect(.degrees(expanded ? 90 : 0)).frame(width: 17, height: 24)
                                    .contentShape(Rectangle())
                            }.buttonStyle(.plain).accessibilityLabel(expanded ? Text("Collapse") : Text("Expand"))
                        } else { Color.clear.frame(width: 17, height: 24) }
                        Image(systemName: row.cell.dependencies.isEmpty ? "square" : "square.stack.3d.up")
                            .imageScale(.medium).foregroundStyle(.secondary).frame(width: 16)
                        Text(row.cell.name).lineLimit(1).truncationMode(.middle)
                    }.padding(.leading, CGFloat(min(row.path.count - 1, 6)) * 13)
                        .tag(row.cell.name).help(row.path.joined(separator: " / "))
                }.listStyle(.sidebar)
                    .overlay {
                        if rows.isEmpty && !filter.isEmpty {
                            Text("No matching cells").foregroundStyle(.secondary)
                        }
                    }
            }.frame(minHeight: flat ? 116 : 150, maxHeight: flat ? 134 : .infinity)
            VStack(spacing: 4) {
                let matches = Layer.search(layerFilter, in: model.metadata?.layers ?? [])
                let searching = layerFilter.contains { !$0.isWhitespace && $0 != "," && $0 != "，" }
                HStack(spacing: 7) {
                    Text("Layers").font(.body.weight(.semibold))
                    if !searching {
                        Text(verbatim: "\(model.visible.count)/\(model.layerOrder.count)")
                            .monospacedDigit().font(.callout).foregroundStyle(.secondary)
                            .lineLimit(1).help("Visible layers / total layers")
                    }
                    Spacer()
                    Menu {
                        LayerViewActions(model: model)
                    } label: {
                        Image(systemName: "slider.horizontal.3")
                    }.menuStyle(.borderlessButton).fixedSize().help("Layer view (.lyp)")
                        .accessibilityLabel("View layer settings")
                    if searching {
                        Button("Only") { isolate(matches) }.disabled(matches.isEmpty)
                        Button("Hide") { model.setLayers(model.visible.subtracting(matches.map(\.id))) }
                            .disabled(matches.isEmpty)
                    } else {
                        Button("All", systemImage: "eye") { model.setLayers(Set(model.layerOrder.keys)) }
                            .labelStyle(.iconOnly).frame(width: 24, height: 24).help("Show All Layers")
                        Button("None", systemImage: "eye.slash") { model.setLayers([]) }
                            .labelStyle(.iconOnly).frame(width: 24, height: 24).help("Hide All Layers")
                    }
                }.font(.callout).buttonStyle(.link).lineLimit(1)
                    .padding(.horizontal, 13).padding(.top, 10).padding(.bottom, 3)
                HStack(spacing: 5) {
                    Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
                    TextField("Layer or name", text: $layerFilter).textFieldStyle(.plain)
                        .help("Search by number or name. Press Return to show matches only.")
                        .focused($findingLayers).onSubmit { if searching { isolate(matches) } }
                        .onExitCommand { layerFilter = ""; findingLayers = false }
                    if !layerFilter.isEmpty {
                        Text("\(matches.count)").monospacedDigit().foregroundStyle(.secondary)
                        Button("Clear", systemImage: "xmark.circle.fill") { layerFilter = "" }
                            .buttonStyle(.plain).labelStyle(.iconOnly)
                    }
                }.padding(.horizontal, 9).frame(height: 28)
                    .background(.quaternary.opacity(0.6), in: RoundedRectangle(cornerRadius: 8))
                    .padding(.horizontal, 12)
                    .help("Enter layer numbers, pairs or names, e.g. 1/0 1/10 1/99. Press Return to show only matches.")
                if searching && matches.isEmpty {
                    Text("No matching layers").foregroundStyle(.secondary).padding(.top, 8)
                }
                ScrollView {
                    if matches.isEmpty && searching {
                        Text("No matching layers").foregroundStyle(.secondary).padding(.vertical, 10)
                    }
                    LazyVStack(spacing: 1) {
                        ForEach(matches) { layer in
                            layerRow(layer)
                        }
                    }.padding(.horizontal, 10).padding(.bottom, 8)
                }
            }.frame(minHeight: 135, idealHeight: 310)
        }.onChange(of: model.file) {
            filter = ""
            layerFilter = ""
        }
    }

    private func isolate(_ matches: [Layer]) {
        guard !matches.isEmpty else { return }
        model.setLayers(Set(matches.map(\.id)))
        findingLayers = false
    }

    private func layerRow(_ layer: Layer) -> some View {
        let on = model.visible.contains(layer.id)
        let tone = Color(nsColor: model.colors[layer.id] ?? Ink.layer(0))
        return Button {
            var next = model.visible
            if on { next.remove(layer.id) } else { next.insert(layer.id) }
            model.setLayers(next)
        } label: {
            HStack(spacing: 10) {
                RoundedRectangle(cornerRadius: 3).fill(on ? tone : .clear)
                    .overlay(RoundedRectangle(cornerRadius: 3).stroke(on ? Color.black.opacity(0.16) : tone, lineWidth: 1.5))
                    .frame(width: 15, height: 15)
                Text(layer.label).monospacedDigit().fontWeight(on ? .medium : .regular).lineLimit(1).layoutPriority(1)
                if let name = layer.name { Text(name).lineLimit(1).foregroundStyle(.secondary) }
                Spacer()
                Image(systemName: on ? "eye" : "eye.slash")
                    .imageScale(.medium).frame(width: 20).foregroundStyle(.secondary)
            }.padding(.horizontal, 8).frame(height: 30).contentShape(Rectangle())
                .background(.primary.opacity(hoverLayer == layer.id ? 0.065 : 0), in: RoundedRectangle(cornerRadius: 5))
        }.buttonStyle(.plain).foregroundStyle(on ? Color.primary : .secondary)
            .onHover { inside in
                if inside { hoverLayer = layer.id }
                else if hoverLayer == layer.id { hoverLayer = nil }
            }
            .accessibilityLabel("Layer \(layer.label)").accessibilityValue(on ? Text("Visible") : Text("Hidden"))
            .contextMenu {
                Button("Show Only \(layer.label)") { model.setLayers([layer.id]) }
                Button("Show All Layers") { model.setLayers(Set(model.layerOrder.keys)) }
            }
    }
}

struct Inspector: View {
    @Bindable var model: Workspace
    @AppStorage(InterfaceLanguage.preference) private var language: InterfaceLanguage = .system

    var body: some View {
        Form {
            if let report = model.report {
                Section {
                    switch report {
                    case let .markers(url, offset, result):
                        Text(url.lastPathComponent).font(.headline)
                        LabeledContent("Located", value: String(result.located))
                        LabeledContent("Not located", value: String(result.unlocated))
                        if result.unmatchedCells > 0 {
                            LabeledContent("Unmatched cells", value: String(result.unmatchedCells))
                        }
                        if result.unsupportedValues > 0 {
                            LabeledContent("Unsupported values", value: String(result.unsupportedValues))
                        }
                        Text("Check that the report matches this revision. Markers use local cell coordinates.")
                            .font(.callout).foregroundStyle(.secondary)
                        if offset > 0 || result.nextOffset != nil {
                            HStack {
                                Button("Previous") { model.markers(url, offset: max(0, offset - 128)) }
                                    .disabled(offset == 0)
                                Spacer()
                                Button("Next") {
                                    if let next = result.nextOffset { model.markers(url, offset: next) }
                                }.disabled(result.nextOffset == nil)
                            }
                        }
                        ForEach(Array(result.locations.enumerated()), id: \.offset) { _, location in
                            Button {
                                model.focus(location)
                            } label: {
                                Label(location.description, systemImage: "scope").lineLimit(2)
                            }.help(location.description)
                        }
                    case let .maintenance(title, result):
                        Text(language.message(title)).font(.headline)
                        Text("Read-only · All cells").foregroundStyle(.secondary)
                        LabeledContent("Records", value: "\(result.recordsBefore) → \(result.recordsAfter)")
                        LabeledContent("Duplicates removed", value: String(result.removedDuplicates))
                        LabeledContent("Vertices removed", value: String(result.removedVertices))
                        LabeledContent("Compacted runs", value: String(result.compactedRuns))
                        ForEach(result.findings.keys.sorted(), id: \.self) { code in
                            LabeledContent(code, value: String(result.findings[code] ?? 0))
                        }
                        ForEach(Array(result.examples.enumerated()), id: \.offset) { _, item in
                            Text(item.cell + (item.element.map { " #\($0)" } ?? "") + " · " + item.code)
                        }
                    case let .check(format, result):
                        (format == "gds" ? Text("GDSII Preflight") : Text("OASIS Preflight")).font(.headline)
                        Label(result.canWrite ? language.text("Encodable") : language.text("Cannot encode"),
                              systemImage: result.canWrite ? "checkmark.circle" : "exclamationmark.triangle")
                        ForEach(Array(result.diagnostics.prefix(100).enumerated()), id: \.offset) { _, d in
                            VStack(alignment: .leading, spacing: 4) {
                                Text([d.cell, d.field].compactMap { $0 }.joined(separator: " · ")).fontWeight(.medium)
                                Text(d.reason).foregroundStyle(.secondary)
                            }
                        }
                        if result.diagnostics.count > 100 { Text("Showing 100 of \(result.diagnostics.count) issues") }
                    case let .comparison(name, result):
                        Text(name).font(.headline)
                        LabeledContent("Geometry", value: equality(result.geometryEqual))
                        LabeledContent("Records", value: equality(result.storedEqual))
                        if result.libraryPropertiesDiffer { Text("Library properties differ") }
                        // Form flattens sibling groups. Use distinct row identities for layers,
                        // cells and integer bookmark offsets so their first rows never collide.
                        ForEach(result.layerDifferences.prefix(50), id: \.layer) { d in
                            LabeledContent(d.layer.label, value: localText("\(d.differingContours) contours"))
                        }
                        ForEach(result.cellDifferences.prefix(50), id: \.cell) { d in
                            LabeledContent(d.cell, value: d.details)
                        }
                        ForEach(Array((result.locations ?? []).enumerated()), id: \.offset) { i, mark in
                            Button {
                                model.focus(mark)
                            } label: {
                                Label("\(i + 1) · \(mark.title)", systemImage: "scope")
                            }
                        }
                    }
                    Button("Dismiss Report") { model.report = nil; model.highlight = nil }
                }
            }
            if let item = model.selection {
                Section("Selection") {
                    LabeledContent("Kind", value: language.message(item.kind.capitalized))
                    if let text = item.text {
                        Text(text).fontWeight(.medium)
                        if !model.readOnly { Button("Edit Label in Copy…") { model.beginCopy(edit: item) }.disabled(model.loading != nil) }
                    }
                    LabeledContent("Layer") {
                        HStack(spacing: 6) {
                            RoundedRectangle(cornerRadius: 2)
                                .fill(Color(nsColor: model.colors[item.layer] ?? Ink.layer(0))).frame(width: 12, height: 12)
                            Text(item.layer.map(String.init).joined(separator: "/")).monospacedDigit()
                        }
                    }
                    LabeledContent("Cell", value: item.cell)
                    if !model.readOnly {
                        LabeledContent("Record", value: String(item.element))
                        if !item.path.isEmpty && item.path != item.cell {
                            Text(item.path).font(.callout.monospaced())
                        }
                    }
                    if let box = item.localBounds { boxLabel("Local bounds · DBU", box) }
                    if let first = item.points.first {
                        let box = item.points.reduce([first[0], first[1], first[0], first[1]]) { r, p in
                            [min(r[0],p[0]), min(r[1],p[1]), max(r[2],p[0]), max(r[3],p[1])]
                        }
                        boxLabel("Placed bounds · DBU", box)
                        Button("Zoom to Selection", systemImage: "scope") { model.fit(box) }
                        if item.kind == "polygon" && model.complete {
                            Button("Edit vertices (Q)", systemImage: "point.3.connected.trianglepath.dotted") {
                                model.polygonProperties()
                            }
                        }
                    }
                }
            }
            if let line = model.measurement {
                Section("Measurement") {
                    LabeledContent("Distance", value: distanceString(line.length * model.dbuNm))
                    LabeledContent("ΔX", value: distanceString(line.dx * model.dbuNm))
                    LabeledContent("ΔY", value: distanceString(line.dy * model.dbuNm))
                    Button("Clear Ruler") { model.clearSelection() }
                }
            }
            Section("Layout") {
                Text(model.file?.lastPathComponent ?? localText("No file")).fontWeight(.medium)
                LabeledContent("Grid", value: distanceString(model.dbuNm) + " / DBU")
                LabeledContent("Cells", value: String(model.cells.count))
                LabeledContent("Top cells", value: String(model.metadata?.topCells.count ?? 0))
                LabeledContent("Current cell", value: model.cell)
                if let box = model.cells[model.cell]?.bounds {
                    boxLabel("Cell bounds · DBU", box)
                    LabeledContent("Width", value: distanceString(Viewport.offset(box[2], box[0]) * model.dbuNm))
                    LabeledContent("Height", value: distanceString(Viewport.offset(box[3], box[1]) * model.dbuNm))
                }
            }
        }.formStyle(.grouped).textSelection(.enabled).monospacedDigit()
    }

    private func equality(_ equal: Bool) -> String {
        equal ? language.text("Equal") : language.text("Different")
    }

    private func boxLabel(_ label: LocalizedStringKey, _ box: [Int]) -> some View {
        VStack(alignment: .leading) {
            Text(label).foregroundStyle(.secondary)
            Text(verbatim: "(\(box[0]), \(box[1])) → (\(box[2]), \(box[3]))").font(.callout.monospacedDigit())
        }
    }
}
