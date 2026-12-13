import SwiftUI

// Keep command parameters outside the document until Apply. A rejected or
// cancelled form never changes the active layer, the selection or its history.
struct WorkbenchSheet: View {
    @Environment(\.colorScheme) private var sheetScheme
    private var accent: Color { Color(nsColor: CanvasAppearance.system.palette(for: sheetScheme).accent) }
    let model: Workspace
    let command: WorkbenchCommand
    @State private var transform = ShapeTransform.left
    @State private var customPivot = false
    @State private var columns = "2"
    @State private var rows = "1"
    @State private var dx = "5000"
    @State private var dy = "4000"
    @State private var x = "0"
    @State private var y = "0"
    @State private var radius = "5000"
    @State private var width = "500"
    @State private var gap = "200"
    @State private var length = "16000"
    @State private var grid = "10"
    @State private var minWidth = "100"
    @State private var minSpace = "100"
    @State private var minArea = "500"
    @State private var operation = BooleanOperation.union
    @State private var left: [Int]
    @State private var right: [Int]
    @State private var layer: String
    @State private var datatype: String

    init(model: Workspace, command: WorkbenchCommand) {
        self.model = model
        self.command = command
        let layers = model.metadata?.layers ?? []
        let a = model.layerOrder[model.activeLayer] != nil ? model.activeLayer : layers.first?.id ?? [1, 0]
        let b = layers.first { $0.id != a }?.id ?? [2, 0]
        _left = State(initialValue: a)
        _right = State(initialValue: b)
        var target = model.activeLayer
        if command == .layerBoolean || command == .relayer {
            var n = 1
            while model.layerOrder[[n, 0]] != nil { n += 1 }
            if command == .layerBoolean || model.selectedItems.allSatisfy({ $0.layer == target }) {
                target = [n, 0]
            }
        }
        _layer = State(initialValue: String(target[0]))
        _datatype = State(initialValue: String(target[1]))
    }

    private var destination: [Int]? {
        guard let l = UInt32(layer), let d = UInt32(datatype) else { return nil }
        return [Int(l), Int(d)]
    }

    private var warning: String? {
        let invalidLayer = String(localized: "Enter a nonnegative layer and datatype.")
        switch command {
        case .transform:
            if customPivot && (Int(x) == nil || Int(y) == nil) { return String(localized: "Enter a whole DBU for each coordinate.") }
        case .duplicate:
            guard let c = Int(columns), let r = Int(rows), (1...4096).contains(c), (1...4096).contains(r),
                  c * r > 1, c * r <= 4096, (c * r - 1) * model.selectedItems.count <= 4096 else {
                return String(localized: "Use 2–4,096 positions, with at most 4,096 new shapes.")
            }
            guard let dx = Int(dx), let dy = Int(dy), (c == 1 || dx != 0), (r == 1 || dy != 0) else {
                return String(localized: "Use a nonzero signed DBU pitch on each repeated axis.")
            }
        case .relayer:
            guard let destination else { return invalidLayer }
            if model.selectedItems.allSatisfy({ $0.layer == destination }) {
                return String(localized: "All selected shapes are already on this layer.")
            }
        case .layerBoolean:
            guard let destination else { return invalidLayer }
            if left == right || destination == left || destination == right {
                return String(localized: "Choose three different layer and datatype pairs.")
            }
        case .ring:
            guard destination != nil else { return invalidLayer }
            guard Int(x) != nil, Int(y) != nil, let r = Int(radius), let w = Int(width),
                  let g = Int(gap), let l = Int(length), g > 0, w > 0, w.isMultiple(of: 2),
                  r > w / 2, l > 0, l.isMultiple(of: 2), r <= (l - w) / 2 else {
                return String(localized: "Use integer DBU, a positive gap, even positive width and length, radius > width / 2 and length ≥ 2 × radius + width.")
            }
        case .rules, .drc:
            guard let g = Int(grid), let w = Int(minWidth), let s = Int(minSpace),
                  let area = Int(command == .drc ? minArea : "0"),
                  min(g, w, s, area) >= 0, max(g, w, s, area) > 0 else {
                return String(localized: "Enter nonnegative integer DBU and enable at least one rule.")
            }
        }
        return nil
    }

    private func submit() {
        guard warning == nil else { return }
        model.workbenchCommand = nil
        switch command {
        case .transform:
            let pivot = customPivot ? [x, y].compactMap(Int.init) : nil
            model.transform(transform, pivot: pivot)
        case .duplicate:
            guard let c = Int(columns), let r = Int(rows), let dx = Int(dx), let dy = Int(dy) else { return }
            model.duplicate(columns: c, rows: r, dx: dx, dy: dy)
        case .relayer:
            if let destination { model.relayer(destination) }
        case .layerBoolean:
            if let destination { model.layerBoolean(left: left, right: right, operation: operation, layer: destination) }
        case .ring:
            guard let destination, let cx = Int(x), let cy = Int(y), let r = Int(radius),
                  let w = Int(width), let g = Int(gap), let l = Int(length) else { return }
            model.ring(layer: destination, center: [cx, cy], radius: r, width: w, gap: g, length: l)
        case .rules, .drc:
            guard let g = Int(grid), let w = Int(minWidth), let s = Int(minSpace) else { return }
            if command == .drc, let area = Int(minArea) {
                model.drc(layer: left, grid: g, minWidth: w, minSpace: s, minArea: area)
            } else { model.inspectRules(layer: left, grid: g, minWidth: w, minSpace: s) }
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack(spacing: 10) {
                if command == .ring {
                    RingGlyph().frame(width: 18, height: 18).foregroundStyle(accent)
                } else {
                    Image(systemName: command.symbol).font(.title2).foregroundStyle(accent)
                }
                Text(String(command.title.dropLast())).font(.title3.bold())
                Spacer()
                Text(model.cell).font(.callout.monospaced()).lineLimit(1).truncationMode(.middle)
                    .foregroundStyle(.secondary)
            }
            if command.needsSelection {
                Text("\(model.selectedItems.count) selected · All placements of this cell will change.")
                    .font(.callout).foregroundStyle(.secondary)
            }
            inputs
            if let warning {
                Label(warning, systemImage: "exclamationmark.triangle").font(.callout)
                    .fixedSize(horizontal: false, vertical: true)
            }
            HStack(spacing: 10) {
                Spacer()
                Button("Cancel", role: .cancel) { model.workbenchCommand = nil }.keyboardShortcut(.cancelAction)
                Button(command == .rules || command == .drc ? String(localized: "Check") : String(localized: "Apply")) { submit() }
                    .disabled(warning != nil).keyboardShortcut(.defaultAction)
            }
        }
        .padding(24).frame(width: 440)
    }

    @ViewBuilder private var inputs: some View {
        switch command {
        case .transform:
            Picker("Operation", selection: $transform) {
                ForEach(ShapeTransform.allCases, id: \.self) { action in
                    Label(action.title, systemImage: action.symbol).tag(action)
                }
            }
            Toggle("Custom pivot", isOn: $customPivot)
            if customPivot { pair("Pivot X", $x, "Pivot Y", $y) }
            else { note("Uses the shared center of polygon vertices and path centerlines. Rotations adjust the pivot when needed to keep coordinates on whole DBU.") }
        case .duplicate:
            pair("Columns", $columns, "Rows", $rows, units: false)
            pair("X pitch", $dx, "Y pitch", $dy)
            note("Counts include the original. Each copy is independent. Use a negative pitch to extend left or down.")
        case .relayer:
            destinationFields
            note("Only the selected shapes move to the destination layer. Existing geometry remains in place.")
        case .layerBoolean:
            source("Layer A", $left)
            source("Layer B", $right)
            Picker("Operation", selection: $operation) {
                ForEach(BooleanOperation.allCases, id: \.self) { op in Text(op.title).tag(op) }
            }
            Divider()
            destinationFields
            note("Combines all direct polygons on A and B in this cell, including hidden layers. Appends to the result layer and keeps both sources. Text and instances are ignored.")
        case .ring:
            RingDiagram(radius: Int(radius), width: Int(width), gap: Int(gap), length: Int(length))
                .frame(height: 94).accessibilityHidden(true)
            destinationFields
            pair("Center X", $x, "Center Y", $y)
            pair("Radius", $radius, "Width", $width)
            pair("Gap", $gap, "Bus length", $length)
            note("Radius is measured to the centerline. The ring and straight bus share one width. Gap is edge to edge. The result is polygon geometry only.")
        case .rules, .drc:
            source("Layer", $left)
            VStack(spacing: 10) {
                rule("Grid", $grid)
                rule("Minimum width", $minWidth)
                rule("Minimum spacing", $minSpace)
                if command == .drc { rule("Minimum area", $minArea, unit: "DBU²") }
            }
            if command == .drc {
                note("Checks the displayed cell and its placed descendants. Zero disables a rule. This advisory report cannot replace foundry verification.")
            } else {
                note("Zero disables a rule. Checks local polygon vertices and path joints against the grid, widths of rectangles and paths, and spacing between axis-aligned rectangles. Advisory only.")
            }
        }
    }

    private var destinationFields: some View { pair("Layer", $layer, "Datatype", $datatype, units: false) }

    private func source(_ title: LocalizedStringKey, _ value: Binding<[Int]>) -> some View {
        Picker(title, selection: value) {
            ForEach(model.metadata?.layers ?? []) { layer in
                Text(layer.label + (layer.name.map { "  " + $0 } ?? "")).tag(layer.id)
            }
        }
    }

    private func pair(_ a: LocalizedStringKey, _ av: Binding<String>,
                      _ b: LocalizedStringKey, _ bv: Binding<String>, units: Bool = true) -> some View {
        HStack(spacing: 16) {
            field(a, av, units: units)
            field(b, bv, units: units)
        }
    }

    private func field(_ title: LocalizedStringKey, _ value: Binding<String>, units: Bool) -> some View {
        VStack(alignment: .leading, spacing: 5) {
            HStack {
                Text(title)
                Spacer()
                if units { Text("DBU").foregroundStyle(.secondary).font(.caption) }
            }
            TextField(title, text: value).labelsHidden().textFieldStyle(.roundedBorder).monospacedDigit()
        }
    }

    private func rule(_ title: LocalizedStringKey, _ value: Binding<String>, unit: String = "DBU") -> some View {
        HStack {
            Text(title)
            Spacer()
            TextField(title, text: value).labelsHidden().textFieldStyle(.roundedBorder).monospacedDigit()
                .frame(width: 150)
            Text(unit).foregroundStyle(.secondary).frame(width: 38, alignment: .leading)
        }
    }

    private func note(_ title: LocalizedStringKey) -> some View {
        Text(title).font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
    }
}

struct RingDiagram: View {
    let radius, width, gap, length: Int?
    @Environment(\.colorScheme) private var scheme
    var body: some View {
        let ink = Color(nsColor: CanvasAppearance.system.palette(for: scheme).accent)
        Canvas { ctx, size in
            guard let radius, let width, let gap, let length, min(radius, width, gap, length) > 0 else { return }
            let r = Double(radius), w = Double(width), g = Double(gap), l = Double(length)
            let h = 2 * r + 2 * w + g
            let scale = min((size.height - 8) / h, (size.width - 32) / max(l, 2 * r + w))
            let y = (size.height - h * scale) / 2
            let circle = CGRect(x: size.width / 2 - r * scale, y: y + w * scale / 2,
                                width: 2 * r * scale, height: 2 * r * scale)
            ctx.stroke(Path(ellipseIn: circle), with: .color(ink), lineWidth: max(1, w * scale))
            let busY = y + (h - w / 2) * scale
            var bus = Path()
            bus.move(to: CGPoint(x: (size.width - l * scale) / 2, y: busY))
            bus.addLine(to: CGPoint(x: (size.width + l * scale) / 2, y: busY))
            ctx.stroke(bus, with: .color(ink), lineWidth: max(1, w * scale))
        }
    }
}
