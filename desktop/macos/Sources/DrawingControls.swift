import SwiftUI

struct ToolStrip: View {
    @Bindable var model: Workspace
    let palette: CanvasPalette
    @State private var settings = false
    @Environment(\.colorScheme) private var scheme
    private var accent: Color { Color(nsColor: CanvasAppearance.system.palette(for: scheme).accent) }

    var body: some View {
        ViewThatFits(in: .horizontal) {
            strip(compact: false)
            strip(compact: true)
            ScrollView(.horizontal) { strip(compact: true) }.scrollIndicators(.hidden)
        }
        .padding(.horizontal, 12).frame(height: 44)
        .background(.bar)
        .disabled(model.metadata == nil)
    }

    private func strip(compact: Bool) -> some View {
        HStack(spacing: compact ? 2 : 5) {
            ForEach(Tool.allCases, id: \.self) { tool in
                if tool == .rectangle || tool == .measure { Divider().frame(height: 17).padding(.horizontal, 3) }
                let chosen = tool == model.tool
                Button {
                    model.tool = tool
                } label: {
                    Image(systemName: tool.icon)
                        .font(.system(size: 15, weight: .medium))
                        .frame(width: compact ? 27 : 33, height: 28)
                        .foregroundStyle(chosen ? accent : .primary)
                        .background(chosen ? accent.opacity(0.15) : .clear,
                                    in: RoundedRectangle(cornerRadius: 7))
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel(tool.title)
                .accessibilityAddTraits(chosen ? [.isSelected] : [])
                .help("\(tool.title)  ⌘\(tool.shortcut)")
            }
            Spacer(minLength: 6)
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
                .font(.callout.monospacedDigit())
                .padding(.horizontal, 8).frame(height: 28)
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

struct GeometryInspector: View {
    let model: Workspace
    let first: DrawItem
    @State private var operation = BooleanOperation.union
    @State private var keepOriginals = false
    @State private var settings = false

    var body: some View {
        Section("Selection") {
            shape(first, tag: "A")
            if let second = model.secondary {
                shape(second, tag: "B")
            } else {
                Text("Shift-click another shape to select B.")
                    .font(.callout).foregroundStyle(.secondary)
            }
            if model.secondary == nil {
                Button("Edit Vertices…", systemImage: "point.3.connected.trianglepath.dotted") {
                    model.requestVertices()
                }.disabled(!model.ready)
            }
            HStack {
                Button("Move…", systemImage: "arrow.up.and.down.and.arrow.left.and.right") {
                    model.editTarget = model.translateTarget
                }
                Spacer()
                Button("Delete", systemImage: "trash", role: .destructive) { model.deleteSelection() }
            }.disabled(model.editableElements.isEmpty)
            if model.metadata?.topCells.contains(model.cell) == false {
                Text("Edits affect all placements of this cell.").font(.callout).foregroundStyle(.secondary)
            }
        }
        if model.canCombine {
            Section("Boolean") {
                Picker("Operation", selection: $operation) {
                    ForEach(BooleanOperation.allCases, id: \.self) { op in
                        Text(op.title).tag(op)
                    }
                }.labelsHidden().frame(maxWidth: .infinity)
                LabeledContent("Result layer") {
                    Button(model.activeLayerLabel) { settings = true }
                        .monospacedDigit()
                        .popover(isPresented: $settings) { DrawingSettings(model: model, layerOnly: true) }
                }
                Toggle("Keep originals", isOn: $keepOriginals)
                if !keepOriginals {
                    Text("Replaces A and B even if the result is empty.")
                        .font(.callout).foregroundStyle(.secondary)
                }
                Button("Apply") { model.combine(operation, keepOriginals: keepOriginals) }
                    .buttonStyle(.borderedProminent)
            }
        } else if model.secondary != nil {
            Text("Boolean operations require two independent rectangles or polygons without properties.")
                .font(.callout).foregroundStyle(.secondary)
        }
    }

    private func shape(_ item: DrawItem, tag: String) -> some View {
        HStack {
            Text(tag).font(.callout.bold()).foregroundStyle(.tint)
                .frame(width: 21, height: 21).background(.tint.opacity(0.12), in: Circle())
            Text(NSLocalizedString(item.kind.capitalized, comment: "Object type"))
            Spacer()
            Text(item.layer.map(String.init).joined(separator: "/")).foregroundStyle(.secondary).monospacedDigit()
        }.help("Record \(item.element)")
    }
}
