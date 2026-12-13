import SwiftUI

struct Sidebar: View {
    @Bindable var model: Workspace
    let palette: CanvasPalette
    @Environment(\.colorScheme) private var scheme
    @State private var filter = ""
    @State private var layerQuery = ""
    @FocusState private var focus: Search?
    private enum Search { case cell, layer }
    private var chrome: CanvasPalette { CanvasAppearance.system.palette(for: scheme) }
    private var layers: [Layer] {
        let all = model.metadata?.layers ?? []
        let query = layerQuery.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !query.isEmpty else { return all }
        return all.filter { $0.label.contains(query) || $0.name?.localizedCaseInsensitiveContains(query) == true }
    }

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
                    Label("Cells", systemImage: "list.bullet.indent").font(.headline)
                    Spacer()
                    Text("\(model.cells.count)").foregroundStyle(.secondary).monospacedDigit()
                    Button("New Cell…", systemImage: "plus") { model.instanceCommand = .newCell }
                        .buttonStyle(.plain).labelStyle(.iconOnly).help("New Cell (⇧⌘N)")
                        .disabled(!model.canInsert)
                }.padding(.horizontal, 16).padding(.top, 14).padding(.bottom, 4)
                search("Find a cell", query: $filter, target: .cell)
                if let parent = model.parents.last {
                    Button { model.backToParent() } label: {
                        Label(parent.cell, systemImage: "chevron.backward")
                            .lineLimit(1).truncationMode(.middle)
                            .frame(maxWidth: .infinity, alignment: .leading)
                    }.buttonStyle(.link).help("Back to Parent").padding(.horizontal, 16)
                        .disabled(!model.ready)
                }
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
            VStack(spacing: 7) {
                HStack {
                    Label("Layers", systemImage: "square.3.layers.3d").font(.headline)
                    Spacer()
                    Text("\(model.visible.count)/\(model.layerOrder.count)").foregroundStyle(.secondary)
                        .monospacedDigit().help("Visible layers")
                    Menu {
                        Button("Show All Layers") { model.setLayers(Set(model.layerOrder.keys)) }
                        Button("Hide All Layers") { model.setLayers([]) }
                        if model.previousMask != nil {
                            Button("Restore Visibility") { model.restoreLayers() }
                        }
                    } label: { Image(systemName: "eye") }
                        .menuStyle(.borderlessButton).fixedSize().help("Layer visibility")
                }.padding(.horizontal, 16).padding(.top, 12).padding(.bottom, 3)
                search("Find layer or datatype", query: $layerQuery, target: .layer)
                if model.previousMask != nil {
                    Button("Restore Visibility", systemImage: "arrow.uturn.backward") { model.restoreLayers() }
                        .buttonStyle(.link).font(.callout)
                }
                if model.metadata != nil && layers.isEmpty {
                    (model.layerOrder.isEmpty ? Text("Draw a shape to add a layer.") : Text("No matching layers"))
                        .font(.callout).foregroundStyle(.secondary).padding(.horizontal, 16).padding(.top, 8)
                }
                ScrollView {
                    LazyVStack(spacing: 1) {
                        ForEach(layers) { layer in layerRow(layer) }
                    }.padding(.horizontal, 10).padding(.bottom, 8)
                }
            }.frame(minHeight: 155, idealHeight: 330)
        }
        .background(Color(nsColor: chrome.panel))
        .onChange(of: focus) { _, value in model.searchFocused = value != nil }
        .onChange(of: model.documentID) { _, _ in filter = ""; layerQuery = "" }
        .onChange(of: model.cell) { _, cell in
            if !cell.localizedCaseInsensitiveContains(filter) { filter = "" }
        }
    }

    private func search(_ title: LocalizedStringKey, query: Binding<String>, target: Search) -> some View {
        HStack(spacing: 6) {
            Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
            TextField(title, text: query).textFieldStyle(.plain).focused($focus, equals: target)
            if !query.wrappedValue.isEmpty {
                Button("Clear", systemImage: "xmark.circle.fill") { query.wrappedValue = "" }
                    .buttonStyle(.plain).labelStyle(.iconOnly)
            }
        }.padding(.horizontal, 9).frame(height: 29)
            .background(Color(nsColor: chrome.background), in: RoundedRectangle(cornerRadius: 7))
            .overlay(RoundedRectangle(cornerRadius: 7)
                .stroke(Color(nsColor: focus == target ? chrome.accent : chrome.grid)))
            .padding(.horizontal, 12)
    }

    private func layerRow(_ layer: Layer) -> some View {
        let on = model.visible.contains(layer.id)
        let active = layer.id == model.activeLayer
        let isolated = model.previousMask != nil && model.visible == [layer.id]
        let tone = Color(nsColor: palette.layer(model.layerOrder[layer.id] ?? 0))
        return HStack(spacing: 5) {
            Button { model.activeLayer = layer.id } label: {
                HStack(spacing: 8) {
                    RoundedRectangle(cornerRadius: 4).fill(tone)
                        .overlay(RoundedRectangle(cornerRadius: 4).stroke(.primary.opacity(0.16)))
                        .frame(width: 14, height: 14)
                    Text(layer.label).monospacedDigit().lineLimit(1)
                    if let name = layer.name { Text(name).lineLimit(1).foregroundStyle(.secondary) }
                    Spacer(minLength: 0)
                    if active { Image(systemName: "pencil").foregroundStyle(.tint).help("Active layer") }
                }.contentShape(Rectangle()).opacity(on ? 1 : 0.6)
            }.help("Set Active Layer").disabled(!model.draft.isEmpty)
                .accessibilityLabel("Layer \(layer.label)").accessibilityAddTraits(active ? .isSelected : [])
            Button {
                if isolated { model.restoreLayers() } else { model.setLayers([layer.id], isolating: true) }
            } label: {
                Image(systemName: isolated ? "scope" : "viewfinder").frame(width: 21, height: 24)
                    .foregroundStyle(isolated ? Color(nsColor: chrome.accent) : .secondary)
            }.help(isolated ? Text("Restore Visibility") : Text("Show Only \(layer.label)"))
                .accessibilityLabel(isolated ? Text("Restore Visibility") : Text("Show Only \(layer.label)"))
            Button {
                var next = model.visible
                if on { next.remove(layer.id) } else { next.insert(layer.id) }
                model.setLayers(next)
            } label: {
                Image(systemName: on ? "eye" : "eye.slash").frame(width: 21, height: 24)
                    .foregroundStyle(.secondary)
            }.accessibilityLabel("Layer \(layer.label)").accessibilityValue(on ? Text("Visible") : Text("Hidden"))
                .help(on ? Text("Hide layer") : Text("Show layer"))
        }
        .buttonStyle(.plain).padding(.horizontal, 8).frame(height: 31)
        .background(active ? Color(nsColor: chrome.accent).opacity(0.08) : .clear, in: RoundedRectangle(cornerRadius: 7))
        .contextMenu {
            Button("Set Active Layer") { model.activeLayer = layer.id }.disabled(!model.draft.isEmpty)
            Button("Show Only \(layer.label)") { model.setLayers([layer.id], isolating: true) }
            if model.previousMask != nil { Button("Restore Visibility") { model.restoreLayers() } }
            Button("Show All Layers") { model.setLayers(Set(model.layerOrder.keys)) }
        }
    }
}

struct InspectorSection<Content: View>: View {
    let title: String
    let icon: String
    @ViewBuilder let content: Content

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 7) {
                Image(systemName: icon).foregroundStyle(.tint).frame(width: 17)
                Text(title).font(.headline).accessibilityAddTraits(.isHeader)
            }.padding(.bottom, 2)
            content
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.horizontal, 16).padding(.vertical, 14)
        Divider()
    }
}

struct InspectorAction: View {
    let title: String
    let icon: String
    let shortcut: String
    let enabled: Bool
    let action: () -> Void
    @State private var hover = false

    init(_ title: LocalizedStringResource, _ icon: String, shortcut: String = "", action: @escaping () -> Void) {
        self.title = String(localized: title)
        self.icon = icon
        self.shortcut = shortcut
        self.enabled = true
        self.action = action
    }

    init(model: Workspace, command: WorkbenchCommand) {
        title = command.title
        icon = command.symbol
        shortcut = command.shortcut
        enabled = model.available(command)
        action = { model.workbenchCommand = command }
    }

    var body: some View {
        Button(action: action) {
            HStack(spacing: 9) {
                if icon == WorkbenchCommand.ring.symbol {
                    RingGlyph().frame(width: 17, height: 18)
                } else {
                    Image(systemName: icon).frame(width: 17)
                }
                Text(title).lineLimit(1)
                Spacer()
                if !shortcut.isEmpty { Text(shortcut).font(.callout).foregroundStyle(.secondary) }
            }.frame(height: 30).contentShape(Rectangle())
                .background(RoundedRectangle(cornerRadius: 6).fill(.primary.opacity(hover && enabled ? 0.06 : 0))
                    .padding(.horizontal, -6))
        }.buttonStyle(.plain).onHover { hover = $0 }.disabled(!enabled)
    }
}

private struct PropertyStyle: LabeledContentStyle {
    func makeBody(configuration: Configuration) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 10) {
            configuration.label.foregroundStyle(.secondary)
            Spacer(minLength: 0)
            configuration.content.multilineTextAlignment(.trailing)
        }
    }
}

struct Inspector: View {
    @Bindable var model: Workspace
    @Environment(\.colorScheme) private var scheme

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                if let handles = model.handles {
                    HandleInspector(model: model, target: handles)
                } else if let item = model.selection, item.editable == true {
                    GeometryInspector(model: model, first: item)
                } else if let element = model.selection?.instanceElement {
                    InstanceInspector(model: model, element: element)
                }
                if let report = model.report {
                    InspectorSection(title: String(localized: "Report"), icon: "list.bullet.clipboard") {
                        switch report {
                        case let .rules(layer, result):
                            RulesView(model: model, layer: layer, report: result, placed: false)
                        case let .drc(layer, result):
                            RulesView(model: model, layer: layer, report: result, placed: true)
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
                if let item = model.selection, model.selectedItems.count == 1 {
                    InspectorSection(title: String(localized: "Properties"), icon: "slider.horizontal.3") {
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
                    InspectorSection(title: String(localized: "Measurement"), icon: "ruler") {
                        LabeledContent("Distance", value: distanceString(line.length * model.dbuNm))
                        LabeledContent("ΔX", value: distanceString(line.dx * model.dbuNm))
                        LabeledContent("ΔY", value: distanceString(line.dy * model.dbuNm))
                        Button("Clear Ruler") { model.clearSelection() }
                    }
                }
                if model.selection == nil && model.report == nil {
                    InspectorSection(title: String(localized: "Layout Tools"), icon: "wrench.and.screwdriver") {
                        VStack(spacing: 0) {
                            InspectorAction("Place Instance…", "plus.square.on.square", shortcut: "⇧⌘P") {
                                model.instanceCommand = .place
                            }.disabled(!model.canPlace)
                            InspectorAction("Insert Ring PCell…", "circle.dotted", shortcut: "⇧⌘I") {
                                model.instanceCommand = .insertPCell
                            }.disabled(!model.canInsert)
                            InspectorAction(model: model, command: .ring)
                            InspectorAction(model: model, command: .layerBoolean)
                            InspectorAction(model: model, command: .drc)
                            InspectorAction(model: model, command: .rules)
                            InspectorAction("Compare…", "rectangle.on.rectangle", shortcut: "⇧⌘D") {
                                model.chooseFile(compare: true)
                            }.disabled(!model.ready)
                        }
                    }
                }
                InspectorSection(title: String(localized: "Layout"), icon: "square.stack.3d.up") {
                    Text(model.metadata == nil ? String(localized: "No file") : model.title).fontWeight(.medium)
                    LabeledContent("Grid", value: distanceString(model.dbuNm) + " / DBU")
                    LabeledContent("Cells", value: String(model.cells.count))
                    LabeledContent("Top cells", value: String(model.metadata?.topCells.count ?? 0))
                    LabeledContent("Cell", value: model.cell)
                    if let box = model.cells[model.cell]?.bounds {
                        boxLabel("Cell bounds · DBU", box)
                        LabeledContent("Width", value: distanceString(Viewport.offset(box[2], box[0]) * model.dbuNm))
                        LabeledContent("Height", value: distanceString(Viewport.offset(box[3], box[1]) * model.dbuNm))
                    }
                }
            }
            .textSelection(.enabled)
            .labeledContentStyle(PropertyStyle())
            .font(.body.monospacedDigit())
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .background(Color(nsColor: CanvasAppearance.system.palette(for: scheme).panel))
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

private struct RulesView: View {
    let model: Workspace
    let layer: [Int]
    let report: RuleReport
    let placed: Bool

    var body: some View {
        (placed ? Text("Hierarchy DRC") : Text("Local rule check")).fontWeight(.medium)
        LabeledContent("Cell", value: model.cell)
        LabeledContent("Layer", value: layer.map(String.init).joined(separator: "/"))
        LabeledContent("Checked", value: String(report.checked))
        LabeledContent("Skipped in part or in full", value: String(report.skipped))
        if report.truncated {
            Label("Report truncated", systemImage: "exclamationmark.triangle").foregroundStyle(.secondary)
        }
        if report.skipped > 0 || report.checked == 0 || report.truncated {
            Label("Incomplete coverage", systemImage: "exclamationmark.triangle").foregroundStyle(.secondary)
        }
        (placed ? Text("Checks placed geometry in this cell and its descendants. Advisory only.")
                : Text("Advisory checks for this cell only. A shape can be checked by one rule and skipped by another."))
            .font(.callout).foregroundStyle(.secondary)
        if let notes = report.notes, !notes.isEmpty {
            DisclosureGroup("Coverage Details") {
                VStack(alignment: .leading, spacing: 6) {
                    ForEach(notes, id: \.self) { note in
                        Text(NSLocalizedString(note, comment: "Rule coverage"))
                            .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                    }
                }.padding(.top, 6)
            }
        }
        if placed && !report.issues.isEmpty {
            Text("Source cell #record @occurrence").font(.caption).foregroundStyle(.secondary)
        }
        if report.issues.isEmpty {
            Text("No issues reported for the checks performed.").fontWeight(.medium)
        }
        ForEach(Array(report.issues.enumerated()), id: \.offset) { _, issue in
            Button { model.focus(issue, on: layer) } label: {
                HStack {
                    VStack(alignment: .leading, spacing: 3) {
                        Text(issue.title).fontWeight(.medium)
                        if placed, let sources = issue.sources {
                            Text(sources.joined(separator: "\n")).font(.caption.monospaced())
                                .fixedSize(horizontal: false, vertical: true)
                        } else if !placed {
                            Text("Records \(issue.elements.map(String.init).joined(separator: ", "))")
                        }
                        if issue.rule == "off_grid" {
                            Text("Offset \(String(issue.actual)) · Grid \(String(issue.required)) DBU")
                        } else if issue.rule == "area" {
                            Text("\(String(issue.actual)) < \(String(issue.required)) DBU²")
                        } else {
                            Text("\(String(issue.actual)) < \(String(issue.required)) DBU")
                        }
                    }.font(.callout)
                    Spacer()
                    Image(systemName: "scope").foregroundStyle(.tint)
                }.contentShape(Rectangle())
            }.buttonStyle(.plain).help("Zoom to issue")
        }
    }
}
