import SwiftUI

/// Keep incomplete field edits out of the file and the document undo stack.
struct VertexEditor: View {
    private struct Row: Identifiable, Equatable {
        let id = UUID()
        var x: String
        var y: String
    }

    let original: DesignShape
    let grid: DesignGrid
    let update: (DesignShape?) -> Void
    let finish: (DesignShape?) -> Void
    @State private var rows: [Row]
    @State private var inDBU = false
    private var display: DesignGrid { inDBU ? DesignGrid(nm: 1) : grid }
    @State private var asPolygon = false

    init(shape: DesignShape, grid: DesignGrid, update: @escaping (DesignShape?) -> Void,
         finish: @escaping (DesignShape?) -> Void) {
        original = shape
        self.grid = grid
        self.update = update
        self.finish = finish
        _rows = State(initialValue: shape.points.map { Row(x: grid.format($0[0]), y: grid.format($0[1])) })
    }

    private var polygon: Bool { original.detail == nil && (!original.isBox || asPolygon) }
    private var canInsert: Bool {
        if case .path = original.detail { return true }
        return polygon
    }

    private var candidate: DesignShape? {
        var result = original
        result.points = []
        for row in rows {
            guard let x = display.units(row.x), let y = display.units(row.y) else { return nil }
            result.points.append([x, y])
        }
        return result
    }

    var body: some View {
        let draft = candidate
        VStack(alignment: .leading, spacing: 12) {
            Label("Edit vertices", systemImage: "point.3.connected.trianglepath.dotted").font(.headline)
            Text(verbatim: "DBU  \(grid.format(1)) nm").foregroundStyle(.secondary)
            Toggle("Coordinates in DBU", isOn: Binding(get: { inDBU }, set: { value in
                guard let draft else { return }
                let scale = value ? DesignGrid(nm: 1) : grid
                rows = draft.points.map { Row(x: scale.format($0[0]), y: scale.format($0[1])) }
                inDBU = value
            })).disabled(draft == nil)
            if original.isBox && !asPolygon {
                Button("Convert to Polygon") {
                    let a = rows[0], b = rows[1]
                    rows = [a, Row(x: b.x, y: a.y), b, Row(x: a.x, y: b.y)]
                    asPolygon = true
                }
            }
            HStack {
                Text("#").frame(width: 26)
                Text(verbatim: inDBU ? "X (DBU)" : "X (nm)").frame(maxWidth: .infinity)
                Text(verbatim: inDBU ? "Y (DBU)" : "Y (nm)").frame(maxWidth: .infinity)
                if canInsert { Spacer().frame(width: 48) }
            }.font(.caption).foregroundStyle(.secondary)
            ScrollView {
                LazyVStack(spacing: 6) {
                    ForEach(Array(rows.enumerated()), id: \.element.id) { index, row in
                        HStack(spacing: 5) {
                            Text(String(index+1)).frame(width: 26).foregroundStyle(.secondary)
                            field(row, \.x, "X")
                            field(row, \.y, "Y")
                            if canInsert {
                                Button("Insert Vertex", systemImage: "plus.circle") { insert(after: index) }
                                    .disabled(draft == nil).help("Insert Vertex")
                                Button("Remove Vertex", systemImage: "minus.circle") { rows.remove(at: index) }
                                    .disabled(rows.count <= (polygon ? 3 : 2)).help("Remove Vertex")
                            }
                        }.labelStyle(.iconOnly).buttonStyle(.borderless).monospacedDigit()
                    }
                }
            }
            if draft == nil {
                Text("Coordinates must be multiples of the DBU.").foregroundStyle(.orange)
            } else if draft?.valid != true {
                Text("Check dimensions, vertices and coordinate range.").foregroundStyle(.orange)
            }
            HStack {
                Button("Cancel") { finish(nil) }.keyboardShortcut(.cancelAction)
                Spacer()
                Button("Apply") { finish(draft) }.buttonStyle(.borderedProminent)
                    .disabled(draft?.valid != true)
            }
        }.padding(15)
        .onChange(of: rows) { update(candidate) }
    }

    private func field(_ row: Row, _ key: WritableKeyPath<Row, String>, _ title: String) -> some View {
        TextField(title, text: Binding(get: {
            (rows.first { $0.id == row.id } ?? row)[keyPath: key]
        }, set: { value in
            if let i = rows.firstIndex(where: { $0.id == row.id }) { rows[i][keyPath: key] = value }
        })).textFieldStyle(.roundedBorder)
            .foregroundStyle(display.units(row[keyPath: key]) == nil ? Color.orange : .primary)
    }

    private func insert(after i: Int) {
        guard let points = candidate?.points else { return }
        let a = points[i]
        let b = points[(i+1) % points.count]
        var p = [(a[0]+b[0])/2, (a[1]+b[1])/2]
        if !polygon && i == points.count-1 {
            let previous = points[i-1]
            p = [2*a[0]-previous[0], 2*a[1]-previous[1]]
        }
        rows.insert(Row(x: display.format(p[0]), y: display.format(p[1])), at: i+1)
    }
}
