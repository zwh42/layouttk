import SwiftUI

enum EditTarget: Hashable, Identifiable {
    case geometry(cell: String, elements: [Int])
    case instance(parent: String, element: Int)
    case label(definition: String, element: Int, original: String)

    var id: Self { self }

    static func displacement(_ input: String) -> Int? {
        Int(input.trimmingCharacters(in: .whitespacesAndNewlines))
    }

    static func validLabel(_ input: String) -> Bool {
        !input.isEmpty && input.utf8.allSatisfy { $0 != 0 && $0 < 128 }
    }
}

// Validate the panel for immediate feedback. The Rust worker repeats this
// check atomically when it publishes the copy, including for link aliases.
@MainActor
final class NewLayoutDestination: NSObject, NSOpenSavePanelDelegate {
    func panel(_ sender: Any, validate url: URL) throws {
        guard ["gds", "gdsii", "gds2", "oas", "oasis"].contains(url.pathExtension.lowercased()) else {
            throw EngineError(message: "Choose a GDSII (.gds) or OASIS (.oas) filename.")
        }
        if FileManager.default.fileExists(atPath: url.path) {
            throw EngineError(message: "A file already exists here. Choose a new filename.")
        }
    }
}

struct EditSheet: View {
    let model: Workspace
    let target: EditTarget
    @State private var x = "0"
    @State private var y = "0"
    @State private var text: String
    private enum Field { case x, y, text }
    @FocusState private var focus: Field?

    init(model: Workspace, target: EditTarget) {
        self.model = model
        self.target = target
        if case .label(_, _, let original) = target {
            _text = State(initialValue: original)
        } else {
            _text = State(initialValue: "")
        }
    }

    private var canApply: Bool {
        switch target {
        case .instance, .geometry:
            guard let dx = EditTarget.displacement(x), let dy = EditTarget.displacement(y) else { return false }
            return dx != 0 || dy != 0
        case .label(_, _, let original):
            return EditTarget.validLabel(text) && text != original
        }
    }

    private func commit() {
        guard canApply else { return }
        model.editTarget = nil
        switch target {
        case .geometry(let cell, let elements):
            guard let dx = EditTarget.displacement(x), let dy = EditTarget.displacement(y) else { return }
            model.translate(cell: cell, elements: elements, dx: dx, dy: dy)
        case .instance(let parent, let element):
            guard let dx = EditTarget.displacement(x), let dy = EditTarget.displacement(y) else { return }
            model.move(parent: parent, element: element, dx: dx, dy: dy)
        case .label(let cell, let element, _):
            model.setText(definition: cell, element: element, text: text)
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            switch target {
            case .instance(let parent, let element):
                Label("Move Instance", systemImage: "arrow.up.and.down.and.arrow.left.and.right")
                    .font(.title3.bold())
                Text("Reference \(element) in \(parent)").font(.body.monospaced()).textSelection(.enabled)
                Text("Moves the whole direct instance, including its descendants. All uses of the parent cell reflect this change.")
                    .fixedSize(horizontal: false, vertical: true)
                displacement
            case .geometry(let cell, let elements):
                Label("Move Selection", systemImage: "arrow.up.and.down.and.arrow.left.and.right")
                    .font(.title3.bold())
                Text("\(cell) · \(elements.map(String.init).joined(separator: ", "))")
                    .font(.body.monospaced()).textSelection(.enabled)
                Text("Moves the selected geometry in every placement of this cell.")
                    .fixedSize(horizontal: false, vertical: true)
                displacement
            case .label(let cell, let element, _):
                Label("Edit Label", systemImage: "character.cursor.ibeam").font(.title3.bold())
                Text("Text record \(element) in \(cell)").font(.body.monospaced()).textSelection(.enabled)
                Text("Edits the cell definition. Every placement of this label will change.")
                    .fixedSize(horizontal: false, vertical: true)
                TextField("Label text", text: $text).focused($focus, equals: .text)
                    .textFieldStyle(.roundedBorder).font(.body.monospaced())
                if !EditTarget.validLabel(text) {
                    Label("Enter a nonempty ASCII label without NUL.", systemImage: "exclamationmark.triangle")
                        .foregroundStyle(.secondary).font(.callout)
                }
            }
            HStack(spacing: 10) {
                Spacer()
                Button("Cancel", role: .cancel) { model.editTarget = nil }.keyboardShortcut(.cancelAction)
                Button("Apply") { commit() }.keyboardShortcut(.defaultAction).disabled(!canApply)
            }
        }
        .padding(24)
        .frame(width: 430)
        .onAppear {
            if case .label = target { focus = .text } else { focus = .x }
        }
    }

    @ViewBuilder private var displacement: some View {
        Grid(alignment: .leading, horizontalSpacing: 12, verticalSpacing: 10) {
            deltaRow("ΔX", value: $x, field: .x)
            deltaRow("ΔY", value: $y, field: .y)
        }
        Text("Enter signed whole DBU. Positive X goes right and positive Y goes up.")
            .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
    }

    private func deltaRow(_ axis: String, value: Binding<String>, field: Field) -> some View {
        GridRow {
            Text(axis).fontWeight(.medium)
            TextField(axis, text: value).labelsHidden().textFieldStyle(.roundedBorder)
                .font(.body.monospacedDigit()).focused($focus, equals: field)
            Text("DBU").foregroundStyle(.secondary)
            if let delta = EditTarget.displacement(value.wrappedValue) {
                Text(distanceString(Double(delta) * model.dbuNm)).monospacedDigit()
            } else {
                Label("Invalid DBU", systemImage: "exclamationmark.triangle")
            }
        }
    }
}
