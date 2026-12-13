import Foundation

enum Tool: String, CaseIterable {
    case inspect, marquee, pan, rectangle, polygon, path, measure

    var selects: Bool { self == .inspect || self == .marquee }
    var draws: Bool { self == .rectangle || self == .polygon || self == .path }
    var icon: String {
        switch self {
        case .inspect: "cursorarrow"
        case .marquee: "rectangle.dashed"
        case .pan: "hand.raised"
        case .rectangle: "rectangle"
        case .polygon: "pentagon"
        case .path: "point.topleft.down.to.point.bottomright.curvepath"
        case .measure: "ruler"
        }
    }
    var title: String {
        switch self {
        case .inspect: String(localized: "Inspect")
        case .marquee: String(localized: "Marquee")
        case .pan: String(localized: "Pan")
        case .rectangle: String(localized: "Rectangle")
        case .polygon: String(localized: "Polygon")
        case .path: String(localized: "Path")
        case .measure: String(localized: "Measure")
        }
    }
    var shortcut: String {
        switch self {
        case .inspect: "1"
        case .measure: "2"
        case .marquee: "7"
        case .pan: "3"
        case .rectangle: "4"
        case .polygon: "5"
        case .path: "6"
        }
    }
}

struct VertexTarget: Identifiable {
    let cell: String
    let element: Int
    let original: ShapeGeometry
    var id: Int { element }
}

enum BooleanOperation: String, CaseIterable {
    case union, intersection, difference, xor

    var title: String {
        switch self {
        case .union: String(localized: "Union")
        case .intersection: String(localized: "Intersection")
        case .difference: String(localized: "Difference (A − B)")
        case .xor: String(localized: "Exclusive OR")
        }
    }
}

enum DrawingGrid {
    // Use integer arithmetic throughout, including for coordinates beyond
    // Double precision. At the DBU limits, take the nearest in-range grid line.
    static func snap(_ coordinate: Int, to step: Int) -> Int {
        guard step > 1 else { return coordinate }
        let remainder = coordinate % step
        let lowerMagnitude = coordinate - remainder
        guard abs(remainder) >= step - abs(remainder) else { return lowerMagnitude }
        let (rounded, overflow) = lowerMagnitude.addingReportingOverflow(coordinate < 0 ? -step : step)
        return overflow ? lowerMagnitude : rounded
    }
}

extension Workspace {
    var activeLayerLabel: String { activeLayer.map(String.init).joined(separator: "/") }

    func snapped(_ point: [Int]) -> [Int] { point.map { DrawingGrid.snap($0, to: snapStep) } }

    func finishDrawing() {
        guard ready, tool.draws, !draft.isEmpty else { return }
        var points = draft
        if tool == .rectangle {
            guard let end = draftCursor, end[0] != points[0][0], end[1] != points[0][1] else {
                clearSelection()
                return
            }
            points.append(end)
        } else {
            if tool == .polygon, points.count > 1, points.first == points.last { points.removeLast() }
            guard points.count >= (tool == .polygon ? 3 : 2) else {
                error = tool == .polygon ? String(localized: "Select at least three vertices for a polygon.")
                    : String(localized: "Select at least two points for a path.")
                return
            }
        }
        let layer = activeLayer, root = cell, kind = tool.rawValue, width = tool == .path ? pathWidth : nil
        clearSelection()
        apply(String(localized: "Drawing…"), reveal: layer) { engine in
            try await engine.draw(cell: root, layer: layer, kind: kind, points: points, width: width)
        }
    }

    private var selectionLimit: Int { 4096 }

    func select(_ item: DrawItem?, extending: Bool) {
        guard ready else { return }
        highlight = nil
        if extending, selection?.editable == true {
            guard let item, item.editable == true, item.cell == cell, visible.contains(item.layer) else { return }
            if let index = selectedItems.firstIndex(where: { $0.element == item.element }) {
                selectedItems.remove(at: index)
            } else {
                guard selectedItems.count < selectionLimit else { selectionWarning(); return }
                selectedItems.append(item)
            }
        } else { selection = item }
        if selection != nil { inspector = true }
        readInstance()
    }

    func selectBox(extending: Bool) {
        defer { marquee = [] }
        guard ready, marquee.count == 2 else { return }
        guard !scene.truncated else {
            error = String(localized: "This view is incomplete. Zoom in or hide layers before using Marquee.")
            return
        }
        let a = marquee[0], b = marquee[1]
        let x = min(a[0], b[0])...max(a[0], b[0]), y = min(a[1], b[1])...max(a[1], b[1])
        let prior = extending && selection?.editable == true ? selectedItems : []
        var seen = Set(prior.map(\.element))
        var found = [DrawItem]()
        for item in scene.items {
            guard item.editable == true, item.cell == cell, visible.contains(item.layer),
                  let box = item.localBounds, box.count == 4, x.contains(box[0]), x.contains(box[2]),
                  y.contains(box[1]), y.contains(box[3]), seen.insert(item.element).inserted else { continue }
            guard seen.count <= selectionLimit else { selectionWarning(); return }
            found.append(item)
        }
        highlight = nil
        instanceInfo = nil
        selectedItems = prior + found.sorted { $0.element < $1.element }
        if selection != nil { inspector = true }
    }

    private func selectionWarning() {
        error = String(localized: "Select at most 4,096 shapes. Use a smaller box or hide layers.")
    }

    var editableElements: [Int] {
        guard ready, handles == nil, !selectedItems.isEmpty,
              selectedItems.allSatisfy({ $0.editable == true && $0.cell == cell && visible.contains($0.layer) })
        else { return [] }
        return selectedItems.map(\.element)
    }

    var selectionBounds: [Int]? {
        guard let initial = selection?.localBounds, initial.count == 4 else { return nil }
        return selectedItems.dropFirst().reduce(initial) { b, item in
            guard let p = item.localBounds, p.count == 4 else { return b }
            return [min(b[0], p[0]), min(b[1], p[1]), max(b[2], p[2]), max(b[3], p[3])]
        }
    }

    var canCombine: Bool {
        selection?.booleanEligible == true && secondary?.booleanEligible == true && editableElements.count == 2
    }

    var translateTarget: EditTarget? {
        editableElements.isEmpty ? nil : .geometry(cell: cell, elements: editableElements)
    }

    func translate(cell: String, elements: [Int], dx: Int, dy: Int) {
        apply(String(localized: "Moving shapes…")) { engine in
            try await engine.translate(cell: cell, elements: elements, dx: dx, dy: dy)
        }
    }

    func deleteSelection() {
        let root = cell, elements = editableElements
        guard !elements.isEmpty else { return }
        apply(String(localized: "Deleting shapes…")) { engine in
            try await engine.delete(cell: root, elements: elements)
        }
    }

    func combine(_ operation: BooleanOperation, keepOriginals: Bool) {
        guard canCombine else { return }
        let root = cell, elements = editableElements, layer = activeLayer
        apply(String(localized: "Combining shapes…"), reveal: layer) { engine in
            try await engine.boolean(cell: root, elements: elements, operation: operation.rawValue,
                                     layer: layer, keepOriginals: keepOriginals)
        }
    }
}
