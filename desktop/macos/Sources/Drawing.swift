import Foundation

enum Tool: String, CaseIterable {
    case inspect, pan, rectangle, polygon, path, measure

    var draws: Bool { self == .rectangle || self == .polygon || self == .path }
    var icon: String {
        switch self {
        case .inspect: "cursorarrow"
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

    func select(_ item: DrawItem?, extending: Bool) {
        guard ready else { return }
        highlight = nil
        if extending, let selection, selection.editable == true {
            guard let item, item.editable == true, item.element != selection.element else { return }
            secondary = secondary?.element == item.element ? nil : item
        } else {
            selection = item
            secondary = nil
        }
        if selection != nil { inspector = true }
    }

    var editableElements: [Int] {
        guard ready, let selection, selection.editable == true, selection.cell == cell else { return [] }
        guard let secondary else { return [selection.element] }
        guard secondary.editable == true, secondary.cell == cell, secondary.element != selection.element else { return [] }
        return [selection.element, secondary.element]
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
