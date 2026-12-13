import SwiftUI

// Decimal strings retain incomplete input (e.g. a lone minus sign) without
// silently rounding a coordinate or submitting the last valid value.
private struct Vertex {
    var x: String
    var y: String
    init(_ point: [Int]) {
        x = String(point[0])
        y = String(point[1])
    }
    var point: [Int]? {
        guard let x = EditTarget.displacement(x), let y = EditTarget.displacement(y) else { return nil }
        return [x, y]
    }
}

struct VertexEditor: View {
    let model: Workspace
    let target: VertexTarget
    @State private var vertices: [Vertex]
    @State private var width: String
    @State private var active = 0
    @State private var dragView: Viewport?
    @Environment(\.colorScheme) private var scheme
    @FocusState private var field: Int?

    init(model: Workspace, target: VertexTarget) {
        self.model = model
        self.target = target
        _vertices = State(initialValue: target.original.points.map(Vertex.init))
        _width = State(initialValue: target.original.width.map(String.init) ?? "")
    }

    private var points: [[Int]] { vertices.compactMap(\.point) }
    private var isPath: Bool { target.original.kind == "path" }
    private var valid: Bool {
        points.count == vertices.count && (!isPath || (Int(width) ?? 0) > 0)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Label("Edit Vertices", systemImage: "pencil.and.outline").font(.title3.bold())
            Text("Enter signed DBU or drag a vertex to snap to the grid. All placements of this cell will change.")
                .foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            HStack(spacing: 16) {
                preview
                VStack(spacing: 6) {
                    HStack {
                        Text("#").frame(width: 36)
                        Text("X · DBU").frame(maxWidth: .infinity)
                        Text("Y · DBU").frame(maxWidth: .infinity)
                    }.font(.callout.weight(.medium)).foregroundStyle(.secondary)
                    ScrollViewReader { proxy in
                        ScrollView {
                            LazyVStack(spacing: 3) {
                                ForEach(vertices.indices, id: \.self) { i in
                                    vertexRow(i).id(i)
                                }
                            }
                        }.onChange(of: active) { _, i in proxy.scrollTo(i) }
                    }
                }.frame(width: 335)
            }.frame(height: 230)
            if isPath {
                HStack {
                    Text("Path width")
                    TextField("Path width", text: $width).labelsHidden().frame(width: 125)
                    Text("DBU").foregroundStyle(.secondary)
                }
            }
            if !valid {
                Text("Use integer coordinates and a positive path width.").foregroundStyle(.red)
            } else if let error = model.vertexError {
                Text(error).foregroundStyle(.red).fixedSize(horizontal: false, vertical: true)
            }
            HStack {
                Text("\(target.cell) · \(vertices.count) vertices")
                    .lineLimit(1).truncationMode(.middle).foregroundStyle(.secondary)
                Spacer()
                Button("Cancel", role: .cancel) { model.vertexTarget = nil }.keyboardShortcut(.cancelAction)
                Button("Apply") {
                    model.reshape(points: points, width: Int(width))
                }.keyboardShortcut(.defaultAction)
                    .disabled(!valid || (points == target.original.points && Int(width) == target.original.width))
            }
        }
        .padding(22).frame(width: 660)
        .onChange(of: field) { _, next in if let next { active = next / 2 } }
        .disabled(model.writing)
        .interactiveDismissDisabled(model.writing)
    }

    private func vertexRow(_ i: Int) -> some View {
        HStack {
            Text(String(i + 1)).frame(width: 36).foregroundStyle(.secondary)
            TextField("X", text: $vertices[i].x).focused($field, equals: 2 * i)
            TextField("Y", text: $vertices[i].y).focused($field, equals: 2 * i + 1)
        }
        .monospacedDigit().textFieldStyle(.roundedBorder)
        .padding(.vertical, 3).padding(.horizontal, 4)
        .background(i == active ? Color(nsColor: CanvasAppearance.system.palette(for: scheme).accent).opacity(0.12) : .clear, in: RoundedRectangle(cornerRadius: 6))
    }

    private var preview: some View {
        let palette = CanvasAppearance.system.palette(for: scheme)
        let ink = Color(nsColor: palette.accent)
        let paper = Color(nsColor: palette.background)
        let coordinates = vertices.indices.map { vertices[$0].point ?? target.original.points[$0] }
        return GeometryReader { proxy in
            let view = dragView ?? fitted(coordinates, in: proxy.size)
            let handles = coordinates.map { point -> CGPoint in
                let p = view.screen(point)
                return CGPoint(x: p.x, y: proxy.size.height - p.y)
            }
            Canvas { ctx, _ in
                var path = Path()
                path.addLines(handles)
                if isPath {
                    let line = min(500, Double(Int(width) ?? 1) / view.dbuPerPoint)
                    ctx.stroke(path, with: .color(ink.opacity(0.2)), lineWidth: max(1, line))
                } else {
                    path.closeSubpath()
                    ctx.fill(path, with: .color(ink.opacity(0.14)))
                }
                ctx.stroke(path, with: .color(ink), lineWidth: 1.25)
                for (i, point) in handles.enumerated() {
                    let r: CGFloat = i == active ? 5 : 3
                    let dot = Path(ellipseIn: CGRect(x: point.x - r, y: point.y - r, width: 2 * r, height: 2 * r))
                    ctx.fill(dot, with: .color(i == active ? ink : paper))
                    ctx.stroke(dot, with: .color(ink), lineWidth: 1.5)
                }
            }
            .background(paper).contentShape(Rectangle())
            .gesture(DragGesture(minimumDistance: 0).onChanged { value in
                if dragView == nil {
                    let start = value.startLocation
                    func distance(_ i: Int) -> CGFloat { hypot(start.x - handles[i].x, start.y - handles[i].y) }
                    guard let i = handles.indices.min(by: { distance($0) < distance($1) }), distance(i) < 10 else { return }
                    dragView = view
                    active = i
                    field = nil
                }
                guard value.translation != .zero else { return }
                let p = CGPoint(x: value.location.x, y: proxy.size.height - value.location.y)
                vertices[active] = Vertex(model.snapped(view.world(p)))
            }.onEnded { _ in dragView = nil })
        }
        .clipShape(RoundedRectangle(cornerRadius: 9))
        .overlay(RoundedRectangle(cornerRadius: 9).stroke(.quaternary))
    }

    private func fitted(_ points: [[Int]], in size: CGSize) -> Viewport {
        let box = points.reduce(points[0] + points[0]) { b, p in
            [min(b[0], p[0]), min(b[1], p[1]), max(b[2], p[0]), max(b[3], p[1])]
        }
        var view = Viewport(size: size)
        view.fit(box, padding: 0.16)
        return view
    }
}
