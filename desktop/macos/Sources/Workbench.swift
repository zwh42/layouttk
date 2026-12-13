import Foundation

enum WorkbenchCommand: String, Identifiable, CaseIterable {
    case transform, duplicate, relayer, layerBoolean, ring, rules, drc
    var id: Self { self }
    var title: String {
        switch self {
        case .transform: String(localized: "Transform…")
        case .duplicate: String(localized: "Duplicate…")
        case .relayer: String(localized: "Change Layer…")
        case .layerBoolean: String(localized: "Layer Boolean…")
        case .ring: String(localized: "Insert Ring…")
        case .drc: String(localized: "Run DRC…")
        case .rules: String(localized: "Check Rules…")
        }
    }
    var symbol: String {
        switch self {
        case .transform: "rotate.3d"
        case .duplicate: "square.grid.2x2"
        case .relayer: "square.3.layers.3d.down.right"
        case .layerBoolean: "square.on.square.intersection.dashed"
        case .ring: "circle.bottomhalf.filled"
        case .drc: "checkmark.shield"
        case .rules: "checklist"
        }
    }
    var shortcut: String {
        switch self {
        case .transform: "⇧⌘T"
        case .duplicate: "⌘D"
        case .relayer: "⇧⌘R"
        case .layerBoolean: "⌥⌘B"
        case .ring: "⌥⌘R"
        case .drc: "⇧⌘K"
        case .rules: "⌥⌘K"
        }
    }
    var needsSelection: Bool { self == .transform || self == .duplicate || self == .relayer }
}

enum ShapeTransform: String, CaseIterable {
    case left = "rotate_ccw", right = "rotate_cw", horizontal = "flip_x", vertical = "flip_y"
    var title: String {
        switch self {
        case .left: String(localized: "Rotate 90° left")
        case .right: String(localized: "Rotate 90° right")
        case .horizontal: String(localized: "Flip horizontally")
        case .vertical: String(localized: "Flip vertically")
        }
    }
    var symbol: String {
        switch self {
        case .left: "rotate.left"
        case .right: "rotate.right"
        case .horizontal: "arrow.left.and.right.righttriangle.left.righttriangle.right"
        case .vertical: "arrow.up.and.down.righttriangle.up.righttriangle.down"
        }
    }
}

extension Workspace {
    func available(_ command: WorkbenchCommand) -> Bool {
        guard canInsert else { return false }
        if command.needsSelection { return !editableElements.isEmpty }
        if command == .layerBoolean { return layerOrder.count > 1 }
        if command == .rules || command == .drc { return !layerOrder.isEmpty }
        return true
    }

    func transform(_ operation: ShapeTransform, pivot: [Int]? = nil) {
        let elements = editableElements, root = cell
        guard !elements.isEmpty else { return }
        apply(String(localized: "Transforming selection…")) { engine in
            try await engine.transform(cell: root, elements: elements, operation: operation.rawValue, pivot: pivot)
        }
    }

    func duplicate(columns: Int, rows: Int, dx: Int, dy: Int) {
        let elements = editableElements, root = cell
        guard !elements.isEmpty else { return }
        apply(String(localized: "Duplicating selection…")) { engine in
            try await engine.duplicate(cell: root, elements: elements, columns: columns, rows: rows, dx: dx, dy: dy)
        }
    }

    func relayer(_ layer: [Int]) {
        let elements = editableElements, root = cell
        guard !elements.isEmpty else { return }
        apply(String(localized: "Changing layer…"), reveal: layer) { engine in
            try await engine.relayer(cell: root, elements: elements, layer: layer)
        }
    }

    func layerBoolean(left: [Int], right: [Int], operation: BooleanOperation, layer: [Int]) {
        let root = cell
        apply(String(localized: "Combining layers…"), reveal: layer) { engine in
            try await engine.layerBoolean(cell: root, left: left, right: right,
                                          operation: operation.rawValue, layer: layer)
        }
    }

    func ring(layer: [Int], center: [Int], radius: Int, width: Int, gap: Int, length: Int) {
        let root = cell
        apply(String(localized: "Inserting ring…"), reveal: layer, fitAfter: true) { engine in
            try await engine.ring(cell: root, layer: layer, center: center, radius: radius, width: width,
                                  gap: gap, length: length)
        }
    }

    func inspectRules(layer: [Int], grid: Int, minWidth: Int, minSpace: Int) {
        let root = cell
        inspectFile(String(localized: "Checking local geometry…")) { engine in
            .rules(layer, try await engine.inspectRules(cell: root, layer: layer, grid: grid,
                                                       minWidth: minWidth, minSpace: minSpace))
        }
    }

    func focus(_ issue: RuleReport.Issue, on layer: [Int]) {
        let bounds = issue.focus ?? issue.bounds
        guard bounds.count == 4 else { return }
        if !visible.contains(layer) { setLayers(visible.union([layer])) }
        clearSelection()
        highlight = bounds
        fit(bounds)
    }
}
