import SwiftUI

struct ToolStrip: View {
    @Bindable var model: Workspace
    let palette: CanvasPalette
    @State private var settings = false
    @Environment(\.colorScheme) private var scheme
    private var accent: Color { Color(nsColor: CanvasAppearance.system.palette(for: scheme).accent) }

    @State private var hovered: Tool?

    var body: some View {
        ViewThatFits(in: .horizontal) {
            strip(compact: false, expanded: true)
            strip(compact: false, expanded: false)
            strip(compact: true, expanded: false)
            ScrollView(.horizontal) { strip(compact: true, expanded: false) }.scrollIndicators(.hidden)
        }
        .padding(.horizontal, 12).frame(height: 48)
        .background(Color(nsColor: CanvasAppearance.system.palette(for: scheme).background))
        .disabled(model.metadata == nil)
    }

    private var separator: some View { Divider().frame(height: 17).padding(.horizontal, 4) }

    private func strip(compact: Bool, expanded: Bool) -> some View {
        HStack(spacing: compact ? 1 : 3) {
            ForEach(Tool.allCases, id: \.self) { tool in
                if tool == .rectangle || tool == .measure { separator }
                let chosen = tool == model.tool
                Button { model.tool = tool } label: {
                    Image(systemName: tool.icon)
                        .font(.system(size: 15, weight: .medium))
                        .frame(width: compact ? 26 : 33, height: 30)
                        .foregroundStyle(chosen ? accent : .primary)
                        .background(chosen ? accent.opacity(0.14) : .primary.opacity(hovered == tool ? 0.06 : 0),
                                    in: RoundedRectangle(cornerRadius: 8))
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .onHover { hovered = $0 ? tool : nil }
                .accessibilityLabel(tool.title)
                .accessibilityAddTraits(chosen ? [.isSelected] : [])
                .help("\(tool.title)  ⌘\(tool.shortcut)")
            }
            separator
            if compact {
                Menu("Layout Tools", systemImage: "ellipsis.circle") {
                    ForEach([WorkbenchCommand.ring, .layerBoolean, .rules], id: \.self) { command in
                        CommandButton(model: model, command: command)
                    }
                }.menuStyle(.borderlessButton).labelStyle(.iconOnly).fixedSize()
            } else {
                ForEach([WorkbenchCommand.ring, .layerBoolean, .rules], id: \.self) { command in
                    Button { model.workbenchCommand = command } label: {
                        HStack(spacing: 6) {
                            if command == .ring {
                                RingGlyph().frame(width: 17, height: 18)
                            } else { Image(systemName: command.symbol).font(.system(size: 15, weight: .medium)) }
                            if expanded { Text(command.shortTitle).font(.callout.weight(.medium)) }
                        }.padding(.horizontal, expanded ? 7 : 4).frame(minWidth: 29, minHeight: 30)
                            .contentShape(Rectangle())
                    }.buttonStyle(.plain)
                        .help(command.title + "  " + command.shortcut)
                        .accessibilityLabel(command.title)
                        .disabled(!model.available(command))
                }
            }
            Spacer(minLength: 5)
            Button { model.smartSnap.toggle() } label: {
                Image(systemName: "scope")
                    .font(.system(size: 15, weight: .medium))
                    .frame(width: 30, height: 30)
                    .foregroundStyle(model.smartSnap ? accent : .secondary)
                    .background(model.smartSnap ? accent.opacity(0.12) : .clear, in: RoundedRectangle(cornerRadius: 8))
            }.buttonStyle(.plain)
                .accessibilityLabel("Smart Snap")
                .accessibilityValue(model.smartSnap ? Text("On") : Text("Off"))
                .help("Smart Snap (⇧⌘G) · Hold Option to use the grid only")
            Button { settings = true } label: {
                HStack(spacing: 7) {
                    if !compact {
                        RoundedRectangle(cornerRadius: 3)
                            .fill(Color(nsColor: palette.layer(model.layerOrder[model.activeLayer] ?? 0)))
                            .frame(width: 12, height: 12)
                        Text(model.activeLayerLabel)
                        Divider().frame(height: 14)
                        Image(systemName: "grid")
                        Text("\(String(model.snapStep)) DBU")
                        if model.tool == .path {
                            Divider().frame(height: 14)
                            Text("Width \(String(model.pathWidth))")
                        }
                    }
                    Image(systemName: "slider.horizontal.3")
                }
                .font(.callout.monospacedDigit()).fixedSize()
                .padding(.horizontal, 8).frame(height: 30)
                .background(.quaternary.opacity(0.55), in: RoundedRectangle(cornerRadius: 7))
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain).accessibilityLabel("Drawing Settings")
            .help("Active layer, grid snap and path width")
            .popover(isPresented: $settings) { DrawingSettings(model: model) }
            .disabled(!model.draft.isEmpty)
        }
    }
}

private struct DrawingSettings: View {
    let model: Workspace
    let layerOnly: Bool
    @State private var layer: String
    @State private var datatype: String
    @State private var grid: String
    @State private var width: String
    @Environment(\.dismiss) private var dismiss

    init(model: Workspace, layerOnly: Bool = false) {
        self.model = model
        self.layerOnly = layerOnly
        _layer = State(initialValue: String(model.activeLayer[0]))
        _datatype = State(initialValue: String(model.activeLayer[1]))
        _grid = State(initialValue: String(model.snapStep))
        _width = State(initialValue: String(model.pathWidth))
    }

    private var valid: Bool {
        UInt32(layer) != nil && UInt32(datatype) != nil && (Int(grid) ?? 0) > 0 && (Int(width) ?? 0) > 0
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            (layerOnly ? Text("Result Layer") : Text("Drawing Settings")).font(.headline)
            Grid(alignment: .leading, horizontalSpacing: 12, verticalSpacing: 8) {
                field("Layer", $layer)
                field("Datatype", $datatype)
                if !layerOnly {
                    field("Grid snap", $grid, unit: "DBU")
                    field("Path width", $width, unit: "DBU")
                }
            }
            if !valid {
                Text("Use nonnegative layer numbers and positive whole DBU.")
                    .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            } else if layerOnly {
                Text("This also sets the active drawing layer.")
                    .font(.callout).foregroundStyle(.secondary)
            }
            HStack {
                Spacer()
                Button("Cancel", role: .cancel) { dismiss() }.keyboardShortcut(.cancelAction)
                Button("Apply") {
                    guard valid, let l = Int(layer), let d = Int(datatype),
                          let g = Int(grid), let w = Int(width) else { return }
                    model.activeLayer = [l, d]
                    model.snapStep = g
                    model.pathWidth = w
                    dismiss()
                }.keyboardShortcut(.defaultAction).disabled(!valid)
            }
        }
        .frame(width: 275)
        .padding(18)
    }

    private func field(_ name: LocalizedStringKey, _ binding: Binding<String>, unit: String = "") -> some View {
        GridRow {
            Text(name)
            TextField(name, text: binding).labelsHidden().textFieldStyle(.roundedBorder)
                .monospacedDigit().frame(minWidth: 95)
            Text(unit).foregroundStyle(.secondary).font(.callout)
        }
    }
}

struct RingGlyph: View {
    var body: some View {
        VStack(spacing: 2) {
            Circle().strokeBorder(lineWidth: 1.6).frame(width: 13, height: 13)
            Capsule().frame(height: 1.6)
        }
    }
}

extension WorkbenchCommand {
    var shortTitle: String {
        switch self {
        case .ring: String(localized: "Ring")
        case .layerBoolean: String(localized: "Layers")
        case .rules: String(localized: "Check")
        default: title
        }
    }
}

struct CommandButton: View {
    let model: Workspace
    let command: WorkbenchCommand
    var body: some View {
        Button(command.title, systemImage: command.symbol) { model.workbenchCommand = command }
            .disabled(!model.available(command))
            .help(command.title + "  " + command.shortcut)
    }
}

struct GeometryInspector: View {
    let model: Workspace
    let first: DrawItem
    @State private var operation = BooleanOperation.union
    @State private var keepOriginals = false
    @State private var settings = false

    var body: some View {
        let count = model.selectedItems.count
        InspectorSection(title: String(localized: "\(count) selected"), icon: "cursorarrow") {
            if count <= 2 {
                shape(first, tag: "A")
                if let second = model.secondary { shape(second, tag: "B") }
            } else {
                LabeledContent("Layers", value: String(Set(model.selectedItems.map(\.layer)).count))
            }
            if let box = model.selectionBounds {
                Button {
                    model.fit(box)
                } label: {
                    HStack {
                        Text(distanceString(Viewport.offset(box[2], box[0]) * model.dbuNm)
                            + " × " + distanceString(Viewport.offset(box[3], box[1]) * model.dbuNm))
                            .monospacedDigit().lineLimit(1).minimumScaleFactor(0.8)
                        Spacer()
                        Image(systemName: "scope")
                    }.contentShape(Rectangle())
                }.buttonStyle(.plain).foregroundStyle(.secondary).help("Zoom to Selection")
            }
            if count == 1 {
                Text("Shift-click another shape to select B.")
                    .font(.callout).foregroundStyle(.secondary)
            }
            if model.metadata?.topCells.contains(model.cell) == false {
                Text("Edits affect all placements of this cell.").font(.callout).foregroundStyle(.secondary)
            }
        }

        InspectorSection(title: String(localized: "Transform"), icon: "move.3d") {
            HStack(spacing: 5) {
                ForEach(ShapeTransform.allCases, id: \.self) { transform in
                    Button { model.transform(transform) } label: {
                        Image(systemName: transform.symbol).frame(maxWidth: .infinity, minHeight: 20)
                    }.help(transform.title).accessibilityLabel(transform.title)
                }
                Button { model.workbenchCommand = .transform } label: {
                    Image(systemName: "ellipsis").frame(maxWidth: .infinity, minHeight: 20)
                }.help("Transform with a custom pivot").accessibilityLabel("Transform…")
            }.buttonStyle(.bordered).controlSize(.small)
            VStack(spacing: 0) {
                InspectorAction("Move…", "arrow.up.and.down.and.arrow.left.and.right") {
                    model.editTarget = model.translateTarget
                }
                if count == 1 {
                    InspectorAction("Edit on Canvas", "point.3.connected.trianglepath.dotted", shortcut: "⇧⌘E") {
                        model.requestVertices(onCanvas: true)
                    }
                    InspectorAction("Edit Vertices…", "tablecells") { model.requestVertices() }
                }
                InspectorAction(model: model, command: .duplicate)
                InspectorAction(model: model, command: .relayer)
                InspectorAction("Delete", "trash", shortcut: "⌫") { model.deleteSelection() }
            }
        }.disabled(model.editableElements.isEmpty)

        if model.canCombine {
            InspectorSection(title: String(localized: "Boolean"), icon: "square.on.square.intersection.dashed") {
                Picker("Operation", selection: $operation) {
                    ForEach(BooleanOperation.allCases, id: \.self) { op in
                        Text(op.title).tag(op)
                    }
                }.labelsHidden().frame(maxWidth: .infinity)
                LabeledContent("Result layer") {
                    Button(model.activeLayerLabel) { settings = true }.monospacedDigit()
                        .popover(isPresented: $settings) { DrawingSettings(model: model, layerOnly: true) }
                }
                Toggle("Keep originals", isOn: $keepOriginals).toggleStyle(.checkbox)
                if !keepOriginals {
                    Text("Replaces A and B even if the result is empty.")
                        .font(.callout).foregroundStyle(.secondary)
                }
                Button("Apply") { model.combine(operation, keepOriginals: keepOriginals) }
                    .buttonStyle(.borderedProminent)
            }
        } else if count == 2 {
            Text("Boolean operations require two independent rectangles or polygons without properties.")
                .font(.callout).foregroundStyle(.secondary).padding(.horizontal, 16)
        }
    }

    private func shape(_ item: DrawItem, tag: String) -> some View {
        HStack {
            Text(tag).font(.callout.bold()).foregroundStyle(.tint)
                .frame(width: 20, height: 20).background(.tint.opacity(0.12), in: Circle())
            Text(NSLocalizedString(item.kind.capitalized, comment: "Object type"))
            Spacer()
            Text(item.layer.map(String.init).joined(separator: "/")).foregroundStyle(.secondary).monospacedDigit()
        }.help("Record \(item.element)")
    }
}
