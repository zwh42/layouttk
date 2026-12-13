import SwiftUI

struct Sidebar: View {
    @Bindable var model: Workspace
    let palette: CanvasPalette
    @Environment(\.colorScheme) private var scheme
    @State private var filter = ""
    @FocusState private var searchFocused: Bool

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
        VSplitView {
            VStack(spacing: 6) {
                HStack {
                    Text("Cells").font(.headline)
                    Spacer()
                    Text("\(model.cells.count)").foregroundStyle(.secondary).monospacedDigit()
                }.padding(.horizontal, 16).padding(.top, 12)
                HStack(spacing: 5) {
                    Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
                    TextField("Find a cell", text: $filter).textFieldStyle(.plain)
                        .focused($searchFocused)
                        .onChange(of: searchFocused) { _, focused in model.searchFocused = focused }
                    if !filter.isEmpty {
                        Button("Clear", systemImage: "xmark.circle.fill") { filter = "" }
                            .buttonStyle(.plain).labelStyle(.iconOnly)
                    }
                }.padding(.horizontal, 9).frame(height: 28)
                    .background(.quaternary.opacity(0.6), in: RoundedRectangle(cornerRadius: 8))
                    .padding(.horizontal, 12)
                List(hierarchy, selection: Binding<String?>(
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
                }.listStyle(.sidebar).scrollContentBackground(.hidden)
            }.frame(minHeight: 150)
            VStack(spacing: 4) {
                HStack {
                    Text("Layers").font(.headline)
                    Spacer()
                    Button("All") { model.setLayers(Set(model.layerOrder.keys)) }
                    Button("None") { model.setLayers([]) }
                }.buttonStyle(.link).padding(.horizontal, 16).padding(.top, 10)
                if model.metadata != nil && model.layerOrder.isEmpty {
                    Text("Draw a shape to add a layer.").font(.callout).foregroundStyle(.secondary)
                        .padding(.horizontal, 16).padding(.top, 8)
                }
                ScrollView {
                    LazyVStack(spacing: 1) {
                        ForEach(model.metadata?.layers ?? []) { layer in
                            layerRow(layer)
                        }
                    }.padding(.horizontal, 10).padding(.bottom, 8)
                }
            }.frame(minHeight: 135, idealHeight: 310)
        }.background(Color(nsColor: CanvasAppearance.system.palette(for: scheme).panel))
    }

    private func layerRow(_ layer: Layer) -> some View {
        let on = model.visible.contains(layer.id)
        let tone = Color(nsColor: palette.layer(model.layerOrder[layer.id] ?? 0))
        return Button {
            var next = model.visible
            if on { next.remove(layer.id) } else { next.insert(layer.id) }
            model.setLayers(next)
        } label: {
            HStack(spacing: 10) {
                RoundedRectangle(cornerRadius: 4).fill(tone)
                    .overlay(RoundedRectangle(cornerRadius: 4).stroke(.primary.opacity(0.25)))
                    .frame(width: 15, height: 15)
                Text(layer.label).monospacedDigit()
                if let name = layer.name { Text(name).lineLimit(1).foregroundStyle(.secondary) }
                Spacer()
                if layer.id == model.activeLayer {
                    Image(systemName: "pencil").foregroundStyle(.tint).help("Active layer")
                }
                Image(systemName: on ? "eye" : "eye.slash").foregroundStyle(.secondary)
            }.padding(.horizontal, 8).frame(height: 30).contentShape(Rectangle())
        }.buttonStyle(.plain).opacity(on ? 1 : 0.58)
            .accessibilityLabel("Layer \(layer.label)").accessibilityValue(on ? Text("Visible") : Text("Hidden"))
            .contextMenu {
                Button("Set Active Layer") { model.activeLayer = layer.id }.disabled(!model.draft.isEmpty)
                Button("Show Only \(layer.label)") { model.setLayers([layer.id]) }
                Button("Show All Layers") { model.setLayers(Set(model.layerOrder.keys)) }
            }
    }
}

struct Inspector: View {
    @Bindable var model: Workspace

    var body: some View {
        Form {
            if let item = model.selection, item.editable == true {
                GeometryInspector(model: model, first: item)
            }
            if let report = model.report {
                Section {
                    switch report {
                    case let .check(format, result):
                        (format == "gds" ? Text("GDSII Preflight") : Text("OASIS Preflight")).font(.headline)
                        Label(result.canWrite ? String(localized: "Encodable") : String(localized: "Cannot encode"),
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
                            LabeledContent(d.layer.label, value: String(localized: "\(d.differingContours) contours"))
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
                Section(item.editable == true ? String(localized: "Shape A") : String(localized: "Selection")) {
                    LabeledContent("Kind", value: NSLocalizedString(item.kind.capitalized, comment: "Object type"))
                    if let text = item.text { Text(text).fontWeight(.medium) }
                    if let target = model.moveTarget {
                        Button("Move Instance…", systemImage: "arrow.up.and.down.and.arrow.left.and.right") {
                            model.editTarget = target
                        }.help("Move Instance (⇧⌘M)")
                    }
                    if let target = model.labelTarget {
                        Button("Edit Label…", systemImage: "character.cursor.ibeam") {
                            model.editTarget = target
                        }.help("Edit Label (⇧⌘L)")
                    }
                    LabeledContent("Layer", value: item.layer.map(String.init).joined(separator: "/"))
                    LabeledContent("Cell", value: item.cell)
                    LabeledContent("Record", value: String(item.element))
                    if !item.path.isEmpty { Text(item.path).font(.callout.monospaced()) }
                    if let box = item.localBounds { boxLabel("Local bounds · DBU", box) }
                    if let first = item.points.first {
                        let box = item.points.reduce([first[0], first[1], first[0], first[1]]) { r, p in
                            [min(r[0],p[0]), min(r[1],p[1]), max(r[2],p[0]), max(r[3],p[1])]
                        }
                        boxLabel("Placed bounds · DBU", box)
                        Button("Zoom to Selection") { model.fit(box) }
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
                Text(model.metadata == nil ? String(localized: "No file") : model.title).fontWeight(.medium)
                LabeledContent("Grid", value: distanceString(model.dbuNm) + " / DBU")
                LabeledContent("Cells", value: String(model.cells.count))
                LabeledContent("Top cells", value: String(model.metadata?.topCells.count ?? 0))
                Text(model.cell)
                if let box = model.cells[model.cell]?.bounds {
                    boxLabel("Cell bounds · DBU", box)
                    LabeledContent("Width", value: distanceString(Viewport.offset(box[2], box[0]) * model.dbuNm))
                    LabeledContent("Height", value: distanceString(Viewport.offset(box[3], box[1]) * model.dbuNm))
                }
            }
        }.formStyle(.grouped).textSelection(.enabled)
    }

    private func equality(_ equal: Bool) -> String {
        equal ? String(localized: "Equal") : String(localized: "Different")
    }

    private func boxLabel(_ label: LocalizedStringKey, _ box: [Int]) -> some View {
        VStack(alignment: .leading) {
            Text(label).foregroundStyle(.secondary)
            Text("(\(String(box[0])), \(String(box[1]))) → (\(String(box[2])), \(String(box[3])))").monospacedDigit()
        }
    }
}
