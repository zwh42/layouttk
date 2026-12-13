import Foundation

struct ParentView {
    let cell: String
    let viewport: Viewport
}

enum InstanceCommand: Identifiable {
    case newCell
    case place
    case edit(Int, InstanceInfo)
    case remove(Int, InstanceInfo)
    case insertPCell
    case editPCell(Int, InstanceInfo)

    var id: String { title }
    var title: String {
        switch self {
        case .newCell: String(localized: "New Cell…")
        case .place: String(localized: "Place Instance…")
        case .edit: String(localized: "Edit Instance…")
        case .remove: String(localized: "Remove Instance…")
        case .insertPCell: String(localized: "Insert Ring PCell…")
        case .editPCell: String(localized: "Edit Ring PCell…")
        }
    }
}

struct SnapTarget: Equatable {
    let point: [Int]
    let midpoint: Bool
    var title: String { midpoint ? String(localized: "Midpoint") : String(localized: "Vertex") }
}

struct HandleKey: Equatable {
    let index: Int
    let midpoint: Bool
}

extension Workspace {
    var canInsert: Bool { ready && draft.isEmpty && handles == nil }
    var canPlace: Bool { canInsert && cells.count > 1 }

    func readInstance() {
        instanceInfo = nil
        instanceReadError = nil
        guard let element = selection?.instanceElement, let engine else { return }
        let document = documentID, root = cell, revision = metadata?.revision
        Task {
            let result: Result<InstanceInfo, Error>
            do { result = .success(try await engine.instance(cell: root, element: element)) }
            catch { result = .failure(error) }
            guard documentID == document, root == cell, metadata?.revision == revision,
                  selection?.instanceElement == element, !writing else { return }
            switch result {
            case .success(let details): instanceInfo = details
            case .failure(let error): instanceReadError = error.localizedDescription
            }
        }
    }

    func enterInstance() {
        guard ready, let target = instanceInfo?.target, target != cell, cells[target] != nil else { return }
        parents.append(ParentView(cell: cell, viewport: viewport))
        activate(target, retainParents: true)
    }

    func backToParent() {
        guard ready, let parent = parents.popLast(), cells[parent.cell] != nil else { return }
        let size = viewport.size
        activate(parent.cell, retainParents: true)
        viewport = parent.viewport
        viewport.size = size
        pan(0, 0)
    }

    func addCell(name: String) {
        apply(String(localized: "Creating cell…"), focusNewCell: name) { engine in
            try await engine.addCell(name: name)
        }
    }

    func place(target: String, origin: [Int], angle: Double, mirror: Bool, element: Int? = nil) {
        let root = cell
        apply(String(localized: "Placing instance…"), fitAfter: true) { engine in
            try await engine.place(cell: root, target: target, origin: origin, angle: angle, mirror: mirror, element: element)
        }
    }

    func removeInstance(element: Int) {
        let root = cell
        apply(String(localized: "Removing instance…")) { engine in
            try await engine.removeInstance(cell: root, element: element)
        }
    }

    func ringPCell(center: [Int], parameters: RingParameters, element: Int? = nil) {
        let root = cell
        apply(String(localized: "Updating ring PCell…"), reveal: parameters.layer, fitAfter: true) { engine in
            try await engine.ringPCell(cell: root, center: center, parameters: parameters, element: element)
        }
    }

    func drc(layer: [Int], grid: Int, minWidth: Int, minSpace: Int, minArea: Int) {
        let root = cell
        inspectFile(String(localized: "Checking placed geometry…")) { engine in
            .drc(layer, try await engine.drc(cell: root, layer: layer, grid: grid, minWidth: minWidth,
                                            minSpace: minSpace, minArea: minArea))
        }
    }

    func endHandles() {
        if let target = handles {
            selection = scene.items.first {
                $0.editable == true && $0.cell == target.cell && $0.element == target.element
            }
        }
        handles = nil
        hoveredHandle = nil
        focusedHandle = nil
        draggingHandle = false
        handlePreview = nil
        snapTarget = nil
    }

    func cancelInteraction() {
        if handles != nil { endHandles() }
        else { clearSelection() }
    }

    func finishHandleEdit(deleting: Bool = false) {
        defer { draggingHandle = false; handlePreview = nil; snapTarget = nil }
        guard ready, let handles, let handle = focusedHandle, handles.cell == cell,
              selection?.element == handles.element, visible.contains(handles.original.layer) else { return }
        var points = handles.original.points
        guard points.indices.contains(handle.index) else { return }
        if deleting {
            guard !handle.midpoint, !draggingHandle else { return }
            guard points.count > (handles.original.kind == "path" ? 2 : 3) else {
                error = String(localized: "A polygon needs at least three vertices and a path needs two.")
                return
            }
            points.remove(at: handle.index)
        } else if let point = handlePreview {
            if handle.midpoint { points.insert(point, at: handle.index + 1) }
            else { points[handle.index] = point }
        }
        guard points != handles.original.points else { return }
        apply(String(localized: "Updating vertices…"), continueHandles: true) { engine in
            try await engine.reshape(cell: handles.cell, element: handles.element, points: points,
                                     width: handles.original.width)
        }
    }
}
