import SwiftUI

struct HandleInspector: View {
    let model: Workspace
    let target: VertexTarget

    var body: some View {
        InspectorSection(title: String(localized: "Edit on Canvas"), icon: "point.3.connected.trianglepath.dotted") {
            LabeledContent("Cell", value: target.cell)
            LabeledContent("Vertices", value: String(target.original.points.count))
            if let width = target.original.width {
                LabeledContent("Path width", value: "\(width) DBU")
            }
            Text("Drag a circle to move it or a diamond to add a vertex. Click a circle and press Delete to remove it.")
                .font(.callout).foregroundStyle(.secondary)
            if let key = model.hoveredHandle ?? model.focusedHandle {
                if key.midpoint {
                    Text("Insert after vertex \(key.index + 1)").fontWeight(.medium)
                } else {
                    let point = model.handlePreview ?? target.original.points[key.index]
                    Text("Vertex \(key.index + 1)").fontWeight(.medium)
                    Text("X \(String(point[0]))   Y \(String(point[1])) DBU").monospacedDigit()
                }
            }
            if model.smartSnap {
                Text("Hold Option to use the grid only.").font(.callout).foregroundStyle(.secondary)
            }
            HStack {
                Button("Exit Vertex Editing") { model.endHandles() }.disabled(model.writing)
                Spacer()
                Button("Zoom to Selection", systemImage: "scope") {
                    let points = target.original.points
                    guard let first = points.first else { return }
                    let bounds = points.reduce(first + first) { b, p in
                        [min(b[0], p[0]), min(b[1], p[1]), max(b[2], p[0]), max(b[3], p[1])]
                    }
                    model.fit(bounds)
                }.labelStyle(.iconOnly).help("Zoom to Selection")
            }
        }
    }
}

struct InstanceInspector: View {
    let model: Workspace
    let element: Int

    var body: some View {
        InspectorSection(title: String(localized: "Instance"), icon: "square.stack.3d.up") {
            if let info = model.instanceInfo {
                LabeledContent("Parent", value: model.cell)
                LabeledContent("Definition", value: info.target)
                LabeledContent("Record", value: String(element))
                Text("X \(String(info.origin[0]))   Y \(String(info.origin[1])) DBU").monospacedDigit()
                if info.array {
                    Text("Array placements are read-only.").font(.callout).foregroundStyle(.secondary)
                }
                VStack(spacing: 0) {
                    InspectorAction("Enter Cell", "arrow.turn.down.right", shortcut: "⌘]") {
                        model.enterInstance()
                    }
                    if !info.array {
                        if info.pcell != nil {
                            InspectorAction("Edit Ring PCell…", "circle.dotted") {
                                model.instanceCommand = .editPCell(element, info)
                            }
                        }
                        InspectorAction("Edit Instance…", "slider.horizontal.3") {
                            model.instanceCommand = .edit(element, info)
                        }
                        InspectorAction("Remove Instance…", "trash") {
                            model.instanceCommand = .remove(element, info)
                        }
                    }
                }.disabled(!model.ready)
                Text("Instance actions affect the direct reference in the parent. Entering the definition lets you edit all its uses.")
                    .font(.callout).foregroundStyle(.secondary)
            } else if let message = model.instanceReadError {
                Text(message).foregroundStyle(.secondary)
            } else { ProgressView().controlSize(.small) }
        }
    }
}
