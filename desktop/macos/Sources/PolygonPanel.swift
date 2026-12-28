import SwiftUI

/// Keep the main canvas clear unless there is an active drawing or selection.
struct PolygonBar: View {
    @Bindable var model: Workspace

    private func chooseLayer() {
        let box = NSAlert()
        box.messageText = localText("Drawing layer")
        box.informativeText = localText("Enter a layer/datatype pair, for example 7/0.")
        let field = NSTextField(string: model.edits.layerLabel)
        field.frame.size = .init(width: 240, height: 24)
        box.accessoryView = field
        box.addButton(withTitle: localText("Apply"))
        box.addButton(withTitle: localText("Cancel"))
        box.window.initialFirstResponder = field
        guard box.runModal() == .alertFirstButtonReturn else { return }
        let parts = field.stringValue.split(separator: "/", omittingEmptySubsequences: false)
        guard parts.count == 2, let a = UInt32(parts[0].trimmingCharacters(in: .whitespaces)),
              let b = UInt32(parts[1].trimmingCharacters(in: .whitespaces)) else {
            model.error = localText("Enter a layer/datatype pair, for example 7/0.")
            return
        }
        model.edits.layer = [Int(a), Int(b)]
    }

    var body: some View {
        HStack(spacing: 9) {
            if model.tool == .polygon {
                Menu {
                    Button("Other Layer…", action: chooseLayer)
                    Divider()
                    ForEach((model.metadata?.layers ?? []).filter { model.visible.contains($0.id) }.prefix(200)) { layer in
                        Button(layer.label) { model.edits.layer = layer.id }
                    }
                } label: {
                    Label(model.edits.layerLabel, systemImage: "square.3.layers.3d")
                }.fixedSize().help("Drawing layer")
                Text("\(model.edits.points.count) vertices").monospacedDigit().foregroundStyle(.secondary)
                Spacer()
                Button("Remove Last Vertex", systemImage: "delete.left") { _ = model.edits.points.popLast() }
                    .disabled(model.edits.points.isEmpty).labelStyle(.iconOnly).help("Remove Last Vertex")
                Button("Cancel") { model.tool = .inspect }
                Button("Finish Polygon") { model.finishPolygon() }
                    .disabled(model.edits.points.count < 3).buttonStyle(.borderedProminent)
            } else {
                if let item = model.selection, item.kind == "polygon" {
                    Button("Edit vertices (Q)", systemImage: "point.3.connected.trianglepath.dotted") {
                        model.polygonProperties()
                    }
                    Button("Delete Polygon", systemImage: "trash", role: .destructive) {
                        model.polygonProperties(delete: true)
                    }.labelStyle(.iconOnly).help("Delete Polygon")
                    Text(verbatim: "\(item.layer[0])/\(item.layer[1]) · #\(item.element)")
                        .font(.callout.monospacedDigit()).foregroundStyle(.secondary).lineLimit(1)
                }
                Spacer()
                if model.edits.canUndo || model.edits.canRedo {
                    Button("Undo", systemImage: "arrow.uturn.backward") { model.commit() }
                        .disabled(!model.edits.canUndo).labelStyle(.iconOnly).help("Undo")
                    Button("Redo", systemImage: "arrow.uturn.forward") { model.commit(redo: true) }
                        .disabled(!model.edits.canRedo).labelStyle(.iconOnly).help("Redo")
                }
                if model.edits.modified {
                    Button("Save Layout Copy…") { model.beginCopy() }.buttonStyle(.borderedProminent)
                }
            }
        }.padding(.horizontal, 10).padding(.vertical, 6).controlSize(.small)
        .disabled(model.loading != nil)
    }
}

struct PolygonPanel: View {
    @Bindable var model: Workspace
    let info: PolygonInfo
    @State private var changed: [[Int]]?
    @State private var highlight: Int?
    @State private var jump: VertexEditor.Jump?
    @State private var confirmed = false

    var body: some View {
        HStack(spacing: 0) {
            VStack(alignment: .leading, spacing: 12) {
                Text(info.cell).font(.headline).lineLimit(2).truncationMode(.middle)
                Text(verbatim: "\(info.layer[0])/\(info.layer[1]) · #\(info.element)")
                    .foregroundStyle(.secondary).monospacedDigit()
                PolygonPreview(points: changed ?? info.points, selected: highlight,
                               color: model.colors[info.layer] ?? Ink.layer(0)) { jump = .init(index: $0) }
                    .frame(height: 186).clipShape(RoundedRectangle(cornerRadius: 7))
                    .help("Click a vertex to edit its coordinates.")
                Text("Coordinates are local to the source cell. The final edge closes automatically.")
                    .font(.callout).foregroundStyle(.secondary)
                if info.occurrence != nil {
                    Picker("Apply to", selection: $confirmed) {
                        Text("Only Here").tag(false)
                        Text("All Placements").tag(true)
                    }.pickerStyle(.segmented).labelsHidden()
                    Text(confirmed ? "Changes every placement, including hidden ones." :
                         "Separates this placement. Shared cells may be copied.")
                        .font(.callout).foregroundStyle(confirmed ? Color.orange : .secondary)
                } else if info.shared {
                    Toggle("Apply to all instances and repetitions", isOn: $confirmed)
                        .toggleStyle(.checkbox)
                }
                if let issue = model.edits.issue {
                    Text(issue).font(.callout).foregroundStyle(.orange).textSelection(.enabled)
                }
                Spacer()
            }.padding(18).frame(width: 263).background(Color(nsColor: .controlBackgroundColor))
            Divider()
            VertexEditor(shape: DesignShape(layer: info.layer, points: info.points),
                         grid: DesignGrid(nm: model.dbuNm), sourceDBU: true, pm: model.metadata?.dbuPm,
                         enabled: !info.shared || info.occurrence != nil || confirmed, jump: jump,
                         highlight: { highlight = $0 },
                         update: { changed = $0?.points; model.edits.issue = nil }) { shape in
                guard let shape else { model.edits.properties = nil; return }
                model.commit(.init(cell: info.cell, layer: info.layer, original: info, points: shape.points,
                                   occurrence: confirmed ? nil : info.occurrence),
                             confirmed: confirmed)
            }
        }.frame(width: 680, height: 455).background(Color(nsColor: .windowBackgroundColor))
            .disabled(model.edits.applying).interactiveDismissDisabled()
    }
}

struct PolygonPreview: View {
    let points: [[Int]]
    let selected: Int?
    let color: NSColor
    let pick: (Int) -> Void

    private func projected(_ size: CGSize) -> [CGPoint] {
        let shape = DesignShape(layer: [0, 0], points: points)
        var view = Viewport(size: size)
        view.fit(shape.bounds, padding: 0.24)
        return points.map(view.screen).map { CGPoint(x: $0.x, y: size.height - $0.y) }
    }

    var body: some View {
        Canvas { context, size in
            let xy = projected(size)
            var path = Path()
            path.addLines(xy)
            path.closeSubpath()
            context.fill(path, with: .color(Color(nsColor: color).opacity(0.32)))
            context.stroke(path, with: .color(Color(nsColor: color)), lineWidth: 1.5)
            for (i, p) in xy.enumerated() where xy.count <= 80 || i == selected {
                let focused = selected == i
                let r: CGFloat = focused ? 5 : 2.5
                let marker = Path(ellipseIn: .init(x: p.x-r, y: p.y-r, width: 2*r, height: 2*r))
                context.fill(marker, with: .color(focused ? .yellow : .white))
                if xy.count <= 18 || focused {
                    let label = Text("\(i+1)").font(.system(size: 10, weight: .semibold))
                        .foregroundColor(focused ? .yellow : .white)
                    context.draw(label, at: CGPoint(x: p.x, y: p.y-12))
                }
            }
        }.background(Color(nsColor: Ink.background))
            .overlay {
                GeometryReader { geo in
                    Color.clear.contentShape(Rectangle()).onTapGesture { p in
                        let xy = projected(geo.size)
                        func distance(_ i: Int) -> CGFloat { hypot(xy[i].x - p.x, xy[i].y - p.y) }
                        if let i = xy.indices.min(by: { distance($0) < distance($1) }) { pick(i) }
                    }
                }
            }
    }
}
