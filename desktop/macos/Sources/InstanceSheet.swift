import SwiftUI

struct InstanceSheet: View {
    @Environment(\.colorScheme) private var sheetScheme
    private var accent: Color { Color(nsColor: CanvasAppearance.system.palette(for: sheetScheme).accent) }
    let model: Workspace
    let command: InstanceCommand
    private let candidates: [String]
    @State private var target: String?
    @State private var query = ""
    @State private var cellName = ""
    @FocusState private var nameFocused: Bool
    @State private var x: String
    @State private var y: String
    @State private var angle: String
    @State private var mirror: Bool
    @State private var ring: RingFields

    init(model: Workspace, command: InstanceCommand) {
        self.model = model
        self.command = command
        let placement: InstanceInfo?
        switch command {
        case .place:
            candidates = Self.eligibleCells(in: model)
            placement = nil
        case .newCell, .insertPCell:
            candidates = []
            placement = nil
        case let .edit(_, info), let .remove(_, info), let .editPCell(_, info):
            candidates = []
            placement = info
        }
        _target = State(initialValue: placement?.target ?? candidates.first)
        _x = State(initialValue: String(placement?.origin.first ?? 0))
        _y = State(initialValue: String(placement?.origin.last ?? 0))
        _angle = State(initialValue: placement.map { String($0.angle) } ?? "0")
        _mirror = State(initialValue: placement?.mirror ?? false)
        _ring = State(initialValue: RingFields(command: command, layer: model.activeLayer))
    }

    // A new reference cannot point back to the displayed cell through any
    // ancestor. Compute the reverse closure once, before presenting the list.
    private static func eligibleCells(in model: Workspace) -> [String] {
        let cells = model.metadata?.cells ?? []
        var parents = [String: [String]]()
        for cell in cells {
            for dependency in cell.dependencies { parents[dependency, default: []].append(cell.name) }
        }
        var excluded: Set<String> = [model.cell]
        var pending = [model.cell]
        while let cell = pending.popLast() {
            for parent in parents[cell] ?? [] where excluded.insert(parent).inserted { pending.append(parent) }
        }
        return cells.compactMap { excluded.contains($0.name) ? nil : $0.name }
    }

    private var filtered: [String] {
        query.isEmpty ? candidates : candidates.filter { $0.localizedCaseInsensitiveContains(query) }
    }

    private var isRing: Bool {
        switch command {
        case .insertPCell, .editPCell: true
        default: false
        }
    }

    private var guardMessage: String? {
        switch command {
        case .place:
            guard !candidates.isEmpty else {
                return String(localized: "No eligible target cells. The parent and its ancestors cannot be placed here.")
            }
        case let .edit(_, info), let .remove(_, info), let .editPCell(_, info):
            if info.array { return String(localized: "Individual array placements cannot be edited or removed.") }
            if isRing && info.pcell == nil {
                return String(localized: "No saved ring parameters are available for this instance.")
            }
        case .newCell, .insertPCell: break
        }
        return nil
    }

    private var warning: String? {
        if case .newCell = command {
            guard cellName.utf8.allSatisfy({ (33...126).contains($0) }) else {
                return String(localized: "Use printable ASCII characters without spaces.")
            }
            return model.cells[cellName] != nil ? String(localized: "This cell name is already in use.") : nil
        }
        if case .remove = command { return nil }
        guard Int(x) != nil, Int(y) != nil else {
            return String(localized: "Enter a whole DBU for each coordinate.")
        }
        if isRing { return ring.warning }
        guard Double(angle)?.isFinite == true else {
            return String(localized: "Enter a finite angle in degrees.")
        }
        return nil
    }

    private var changed: Bool {
        switch command {
        case .newCell: !cellName.isEmpty
        case .place: target != nil
        case .edit(_, let info):
            Int(x) != info.origin.first || Int(y) != info.origin.last
                || Double(angle) != info.angle || mirror != info.mirror
        case .editPCell(_, let info):
            Int(x) != info.origin.first || Int(y) != info.origin.last || ring.parameters != info.pcell
        default: true
        }
    }

    private func submit() {
        guard guardMessage == nil, warning == nil, changed else { return }
        if case .newCell = command {
            model.instanceCommand = nil
            model.addCell(name: cellName)
            return
        }
        if case .remove(let index, _) = command {
            model.instanceCommand = nil
            model.removeInstance(element: index)
            return
        }
        guard let x = Int(x), let y = Int(y) else { return }
        if isRing {
            guard let parameters = ring.parameters else { return }
            var element: Int?
            if case .editPCell(let index, _) = command { element = index }
            model.instanceCommand = nil
            model.ringPCell(center: [x, y], parameters: parameters, element: element)
        } else {
            guard let target, let degrees = Double(angle), degrees.isFinite else { return }
            var element: Int?
            if case .edit(let index, _) = command { element = index }
            model.instanceCommand = nil
            model.place(target: target, origin: [x, y], angle: degrees, mirror: mirror, element: element)
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(spacing: 9) {
                if isRing { RingGlyph().frame(width: 18, height: 18).foregroundStyle(accent) }
                else { Image(systemName: "square.stack.3d.up").font(.title2).foregroundStyle(accent) }
                Text(command.title.hasSuffix("…") ? String(command.title.dropLast()) : command.title)
                    .font(.title3.bold())
                Spacer()
                if case .newCell = command {
                    Text(model.title).lineLimit(1).truncationMode(.middle).foregroundStyle(.secondary)
                } else {
                    Text(model.cell).lineLimit(1).truncationMode(.middle).font(.callout.monospaced())
                        .foregroundStyle(.secondary).help(model.cell)
                }
            }
            if let guardMessage {
                note(guardMessage)
            } else {
                inputs
                if let warning {
                    Label(warning, systemImage: "exclamationmark.triangle")
                        .font(.callout).fixedSize(horizontal: false, vertical: true)
                }
            }
            HStack(spacing: 10) {
                Spacer()
                Button("Cancel", role: .cancel) { model.instanceCommand = nil }.keyboardShortcut(.cancelAction)
                if guardMessage == nil {
                    if case .remove = command {
                        Button("Remove", role: .destructive) { submit() }
                    } else if case .newCell = command {
                        Button("Create") { submit() }.keyboardShortcut(.defaultAction)
                            .disabled(warning != nil || !changed)
                    } else {
                        Button("Apply") { submit() }.keyboardShortcut(.defaultAction)
                            .disabled(warning != nil || !changed)
                    }
                }
            }
        }
        .padding(24).frame(width: 440)
    }

    @ViewBuilder private var inputs: some View {
        switch command {
        case .newCell:
            VStack(alignment: .leading, spacing: 7) {
                Text("Cell name").fontWeight(.medium)
                TextField("Cell name", text: $cellName).labelsHidden().textFieldStyle(.roundedBorder)
                    .font(.body.monospaced()).focused($nameFocused).onAppear { nameFocused = true }
                if warning == nil {
                    note(String(localized: "Use printable ASCII characters without spaces."))
                }
            }
        case .place:
            targetList
            transform
            note(String(localized: "Adds a reference to the selected cell in every placement of the parent."))
        case .edit(let index, let info):
            reference(index, info)
            transform
            note(String(localized: "Changes this reference in every placement of the parent. The target cell and magnification stay unchanged."))
        case .remove(let index, let info):
            reference(index, info)
            note(String(localized: "Removes this reference from every placement of the parent. The target definition and its other references are retained."))
        case .insertPCell:
            ringForm
            note(String(localized: "Creates a child cell with saved ring parameters and a reference in this parent. The radius follows the centerline. The gap is edge to edge."))
        case .editPCell(let index, let info):
            reference(index, info)
            ringForm
            note(String(localized: "Updates this reference in every placement of the parent. Other references keep their own ring parameters."))
        }
    }

    private var targetList: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text("Target cell").fontWeight(.medium)
            TextField("Find a cell", text: $query).textFieldStyle(.roundedBorder)
                .onChange(of: query) { _, _ in target = filtered.first }
            List(filtered, id: \.self, selection: $target) { name in
                Label(name, systemImage: "square.stack.3d.up")
                    .lineLimit(1).truncationMode(.middle).help(name).tag(name)
            }.listStyle(.inset).frame(height: 105)
                .overlay { if filtered.isEmpty { Text("No matching cells").foregroundStyle(.secondary) } }
                .clipShape(RoundedRectangle(cornerRadius: 7))
                .overlay(RoundedRectangle(cornerRadius: 7).stroke(.quaternary))
                .accessibilityLabel("Target cell")
        }
    }

    private func reference(_ index: Int, _ info: InstanceInfo) -> some View {
        VStack(alignment: .leading, spacing: 5) {
            Text("Reference \(index) in \(model.cell)").font(.callout).foregroundStyle(.secondary)
            HStack(spacing: 8) {
                Text(info.target).font(.body.monospaced()).lineLimit(1).truncationMode(.middle)
                    .help(info.target).textSelection(.enabled)
                Spacer()
                Text(String(info.magnification) + "×").monospacedDigit().foregroundStyle(.secondary)
                    .accessibilityLabel("Magnification").accessibilityValue(String(info.magnification))
            }
        }
    }

    private var transform: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(spacing: 16) {
                field("Origin X", $x)
                field("Origin Y", $y)
            }
            HStack(spacing: 16) {
                field("Rotation", $angle, unit: "°")
                Toggle("Mirror across X", isOn: $mirror).frame(maxWidth: .infinity, alignment: .leading)
            }
            note(String(localized: "Reflection across the X axis precedes counterclockwise rotation."))
        }
    }

    private var ringForm: some View {
        VStack(spacing: 10) {
            RingDiagram(radius: Int(ring.radius), width: Int(ring.width), gap: Int(ring.gap), length: Int(ring.length))
                .frame(height: 76).accessibilityHidden(true)
            HStack(spacing: 16) {
                field("Layer", $ring.layer, unit: "")
                field("Datatype", $ring.datatype, unit: "")
            }
            HStack(spacing: 16) {
                field("Center X", $x)
                field("Center Y", $y)
            }
            HStack(spacing: 16) {
                field("Radius", $ring.radius)
                field("Width", $ring.width)
            }
            HStack(spacing: 16) {
                field("Gap", $ring.gap)
                field("Bus length", $ring.length)
            }
        }
    }

    private func field(_ title: LocalizedStringKey, _ value: Binding<String>, unit: String = "DBU") -> some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack {
                Text(title)
                Spacer()
                Text(unit).font(.caption).foregroundStyle(.secondary)
            }
            TextField(title, text: value).labelsHidden().textFieldStyle(.roundedBorder).monospacedDigit()
        }
    }

    private func note(_ text: String) -> some View {
        Text(text).font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
    }
}

// An editable existing PCell is populated exclusively from the engine response.
private struct RingFields {
    var layer, datatype, radius, width, gap, length: String

    init(command: InstanceCommand, layer: [Int]) {
        let source: RingParameters?
        switch command {
        case .insertPCell:
            source = RingParameters(layer: layer, radius: 5000, width: 500, gap: 200, length: 16000)
        case .editPCell(_, let info): source = info.pcell
        default: source = nil
        }
        self.layer = source?.layer.first.map(String.init) ?? ""
        datatype = source?.layer.last.map(String.init) ?? ""
        radius = source.map { String($0.radius) } ?? ""
        width = source.map { String($0.width) } ?? ""
        gap = source.map { String($0.gap) } ?? ""
        length = source.map { String($0.length) } ?? ""
    }

    var parameters: RingParameters? {
        guard let l = UInt32(layer), let d = UInt32(datatype),
              let r = Int(radius), let w = Int(width), let g = Int(gap), let b = Int(length),
              g > 0, w > 0, w.isMultiple(of: 2), r > w / 2,
              b > 0, b.isMultiple(of: 2), r <= (b - w) / 2 else { return nil }
        return RingParameters(layer: [Int(l), Int(d)], radius: r, width: w, gap: g, length: b)
    }

    var warning: String? {
        guard UInt32(layer) != nil, UInt32(datatype) != nil else {
            return String(localized: "Enter a nonnegative layer and datatype.")
        }
        guard parameters != nil else {
            return String(localized: "Use integer DBU, a positive gap, even positive width and length, radius > width / 2 and length ≥ 2 × radius + width.")
        }
        return nil
    }
}
