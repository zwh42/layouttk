import SwiftUI

/// One micrometre contains exactly 1,000,000 pm. Keep the whole product
/// in integers, including the signed 64-bit endpoints in an OASIS file.
struct Microns {
    let pm: Int

    func format(_ dbu: Int) -> String {
        let value = Int128(dbu) * Int128(pm)
        let magnitude = value.magnitude
        let whole = (value < 0 ? "-" : "") + String(magnitude / 1_000_000)
        let fract = Int(magnitude % 1_000_000)
        if fract == 0 { return whole }
        var digits = String(format: "%06d", fract)
        while digits.last == "0" { digits.removeLast() }
        return whole + "." + digits
    }

    func parse(_ text: String) -> Int? {
        var number = text.trimmingCharacters(in: .whitespaces)
        guard number.utf8.count <= 36, pm > 0 else { return nil }
        let negative = number.first == "-"
        if negative || number.first == "+" { number.removeFirst() }
        let parts = number.split(separator: ".", omittingEmptySubsequences: false)
        guard (1...2).contains(parts.count) else { return nil }
        let fraction = parts.count == 2 ? String(parts[1]) : ""
        let digits = String(parts[0]) + fraction
        guard !digits.isEmpty, fraction.count <= 6,
              digits.utf8.allSatisfy({ (48...57).contains($0) }),
              let magnitude = Int128(digits + String(repeating: "0", count: 6 - fraction.count)),
              magnitude % Int128(pm) == 0 else { return nil }
        return Int(exactly: (negative ? -magnitude : magnitude) / Int128(pm))
    }
}

/// Keep incomplete field edits out of the file and the document undo stack.
struct VertexEditor: View {
    struct Jump: Equatable {
        let index: Int
        let id = UUID()
    }
    private struct Row: Identifiable, Equatable {
        let id = UUID()
        var x: String
        var y: String
    }

    let original: DesignShape
    let grid: DesignGrid
    let update: (DesignShape?) -> Void
    let finish: (DesignShape?) -> Void
    let sourceDBU: Bool
    let microns: Microns?
    let enabled: Bool
    let jump: Jump?
    let highlight: (Int?) -> Void
    @FocusState private var focused: String?
    @State private var rows: [Row]
    @State private var inDBU = false
    private var display: DesignGrid { inDBU ? DesignGrid(nm: 1) : grid }
    @State private var asPolygon = false

    init(shape: DesignShape, grid: DesignGrid, sourceDBU: Bool = false, pm: Int? = nil, enabled: Bool = true,
         jump: Jump? = nil, highlight: @escaping (Int?) -> Void = { _ in },
         update: @escaping (DesignShape?) -> Void,
         finish: @escaping (DesignShape?) -> Void) {
        original = shape
        self.grid = grid
        self.update = update
        self.finish = finish
        self.sourceDBU = sourceDBU
        microns = pm.map { Microns(pm: $0) }
        self.enabled = enabled
        self.jump = jump
        self.highlight = highlight
        _inDBU = State(initialValue: sourceDBU)
        _rows = State(initialValue: shape.points.map {
            sourceDBU ? Row(x: String($0[0]), y: String($0[1])) : Row(x: grid.format($0[0]), y: grid.format($0[1]))
        })
    }

    private func coordinate(_ value: String) -> Int? {
        if !sourceDBU { return display.units(value) }
        return inDBU ? Int(value.trimmingCharacters(in: .whitespaces)) : microns?.parse(value)
    }

    private func format(_ value: Int) -> String {
        if !sourceDBU { return display.format(value) }
        if !inDBU, let microns { return microns.format(value) }
        return String(value)
    }

    private var unit: String { inDBU ? "DBU" : (sourceDBU ? "µm" : "nm") }

    private var polygon: Bool { original.detail == nil && (!original.isBox || asPolygon) }
    private var canInsert: Bool {
        if case .path = original.detail { return true }
        return polygon
    }

    private var candidate: DesignShape? {
        var result = original
        result.points = []
        for row in rows {
            guard let x = coordinate(row.x), let y = coordinate(row.y) else { return nil }
            result.points.append([x, y])
        }
        return result
    }

    var body: some View {
        let draft = candidate
        let valid = sourceDBU ? (draft != nil && (3...8190).contains(rows.count)) : draft?.valid == true
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Text("Edit vertices").font(.headline)
                Spacer()
                Text("\(rows.count) vertices").font(.callout).foregroundStyle(.secondary).monospacedDigit()
            }
            HStack {
                Text(verbatim: "1 DBU = \(String(format: "%.12g", grid.nm)) nm").foregroundStyle(.secondary)
                Spacer()
                if sourceDBU, let microns {
                    Picker("Units", selection: Binding(get: { inDBU }, set: { value in
                        guard let draft, inDBU != value else { return }
                        var updated = rows
                        for (i, point) in draft.points.enumerated() {
                            updated[i].x = value ? String(point[0]) : microns.format(point[0])
                            updated[i].y = value ? String(point[1]) : microns.format(point[1])
                        }
                        rows = updated
                        inDBU = value
                    })) {
                        Text(verbatim: "DBU").tag(true)
                        Text(verbatim: "µm").tag(false)
                    }.labelsHidden().pickerStyle(.segmented).frame(width: 112)
                        .disabled(draft == nil).accessibilityIdentifier("vertex-units")
                }
            }
            if !sourceDBU {
                Toggle("Coordinates in DBU", isOn: Binding(get: { inDBU }, set: { value in
                    guard let draft else { return }
                    let scale = value ? DesignGrid(nm: 1) : grid
                    rows = draft.points.map { Row(x: scale.format($0[0]), y: scale.format($0[1])) }
                    inDBU = value
                })).disabled(draft == nil)
            }
            if original.isBox && !asPolygon {
                Button("Convert to Polygon") {
                    let a = rows[0], b = rows[1]
                    rows = [a, Row(x: b.x, y: a.y), b, Row(x: a.x, y: b.y)]
                    asPolygon = true
                }
            }
            HStack {
                Text("#").frame(width: 26)
                Text(verbatim: "X (\(unit))").frame(maxWidth: .infinity)
                Text(verbatim: "Y (\(unit))").frame(maxWidth: .infinity)
                if canInsert { Spacer().frame(width: 58) }
            }.font(.callout.weight(.medium)).foregroundStyle(.secondary).padding(.horizontal, 3)
            Divider()
            ScrollViewReader { proxy in
              ScrollView {
                LazyVStack(spacing: 1) {
                    ForEach(Array(rows.enumerated()), id: \.element.id) { index, row in
                        let active = focused?.hasPrefix(row.id.uuidString) == true
                        HStack(spacing: 5) {
                            Text(String(index+1)).frame(width: 26)
                                .fontWeight(active ? .semibold : .regular)
                                .foregroundStyle(active ? Color.accentColor : .secondary)
                            field(row, \.x, "X", index)
                            field(row, \.y, "Y", index)
                            if canInsert {
                                Button { insert(after: index) } label: {
                                    Label("Insert Vertex", systemImage: "plus.circle").frame(width: 24, height: 24)
                                }
                                    .disabled(draft == nil || (sourceDBU && rows.count >= 8190)).help("Insert Vertex")
                                Button { rows.remove(at: index) } label: {
                                    Label("Remove Vertex", systemImage: "minus.circle").frame(width: 24, height: 24)
                                }
                                    .disabled(rows.count <= (polygon ? 3 : 2)).help("Remove Vertex")
                            }
                        }.labelStyle(.iconOnly).buttonStyle(.borderless).monospacedDigit()
                            .padding(.vertical, 5).padding(.horizontal, 3)
                            .background(active ? Color.accentColor.opacity(0.12) :
                                Color.primary.opacity(index.isMultiple(of: 2) ? 0.035 : 0),
                                in: RoundedRectangle(cornerRadius: 4))
                            .id(row.id)
                    }
                }
              }
              .onChange(of: jump) {
                  guard let i = jump?.index, rows.indices.contains(i) else { return }
                  let id = rows[i].id
                  proxy.scrollTo(id, anchor: .center)
                  highlight(i)
                  DispatchQueue.main.async { focused = id.uuidString + "X" }
              }
            }
            if draft == nil {
                Text("Coordinates must be multiples of the DBU.").foregroundStyle(.orange)
            } else if !valid {
                Text("Check dimensions, vertices and coordinate range.").foregroundStyle(.orange)
            }
            Divider()
            HStack {
                Spacer()
                Button("Cancel") { finish(nil) }.keyboardShortcut(.cancelAction)
                Button("Apply") { finish(draft) }.buttonStyle(.borderedProminent)
                    .keyboardShortcut(.defaultAction)
                    .disabled(!valid || !enabled || (sourceDBU && draft?.points == original.points))
            }
        }.padding(15)
        .onChange(of: rows) { update(candidate) }
        .onChange(of: focused) {
            highlight(rows.firstIndex { focused?.hasPrefix($0.id.uuidString) == true })
        }
    }

    private func field(_ row: Row, _ key: WritableKeyPath<Row, String>, _ title: String, _ index: Int) -> some View {
        TextField(title, text: Binding(get: {
            (rows.first { $0.id == row.id } ?? row)[keyPath: key]
        }, set: { value in
            if let i = rows.firstIndex(where: { $0.id == row.id }) { rows[i][keyPath: key] = value }
        })).textFieldStyle(.roundedBorder).monospacedDigit()
            .focused($focused, equals: row.id.uuidString + title)
            .accessibilityLabel("\(title) · \(index+1)")
            .accessibilityIdentifier("vertex-\(index+1)-\(title)")
            .foregroundStyle(coordinate(row[keyPath: key]) == nil ? Color.orange : .primary)
    }

    private func insert(after i: Int) {
        guard let points = candidate?.points else { return }
        let a = points[i]
        let b = points[(i+1) % points.count]
        var p = [Int((Int128(a[0])+Int128(b[0]))/2), Int((Int128(a[1])+Int128(b[1]))/2)]
        if !polygon && i == points.count-1 {
            let previous = points[i-1]
            p = [2*a[0]-previous[0], 2*a[1]-previous[1]]
        }
        let row = Row(x: format(p[0]), y: format(p[1]))
        rows.insert(row, at: i+1)
        focused = row.id.uuidString + "X"
    }
}
