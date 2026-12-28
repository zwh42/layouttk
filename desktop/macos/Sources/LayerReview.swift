import SwiftUI

/// The two passes share one engine. Cancelling this panel leaves the current
/// workspace and its undo history alone. The engine checks the stamp on open.
@MainActor @Observable final class LayerChoice {
    let scan: LayerScan
    let file: String
    private(set) var matches: [LayerCount]
    var selected = Set<[Int]>()
    var query = "" {
        didSet {
            let terms = Set(query.split { $0.isWhitespace || $0 == "," || $0 == "，" }.map(String.init))
            matches = terms.isEmpty ? scan.layers : scan.layers.filter {
                terms.contains(String($0.number)) || terms.contains($0.label) || terms.contains("\($0.number)/")
            }
        }
    }

    init(scan: LayerScan, file: String) {
        self.scan = scan
        self.file = file
        matches = scan.layers
    }

    var canOpen: Bool { (1...4096).contains(selected.count) }
    var canSelectAll: Bool { (1...4096).contains(matches.count) }
    var layers: [[Int]] { scan.layers.compactMap { selected.contains($0.id) ? $0.id : nil } }

    func addMatches() {
        if canSelectAll { selected.formUnion(matches.map(\.id)) }
    }

    func present() -> [[Int]]? {
        let dialog = NSPanel(contentRect: .zero, styleMask: [.titled], backing: .buffered, defer: false)
        dialog.title = localText("Open Selected Layers")
        dialog.contentViewController = NSHostingController(rootView: LayerReview(choice: self).environment(\.locale, InterfaceLanguage.current.locale))
        dialog.center()
        defer { dialog.orderOut(nil) }
        return NSApp.runModal(for: dialog) == .OK && canOpen ? layers : nil
    }
}

struct LayerReview: View {
    @Bindable var choice: LayerChoice
    @FocusState private var finding: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Text(choice.file).font(.headline).lineLimit(1).truncationMode(.middle)
                Spacer()
                Text("\(choice.scan.cells) cells · \(distanceString(choice.scan.dbuNm))/DBU")
                    .foregroundStyle(.secondary)
            }
            Text("Load only the checked layers for inspection and SVG export. Counts are stored records before array expansion.")
                .fixedSize(horizontal: false, vertical: true).foregroundStyle(.secondary)
            HStack {
                TextField("Filter by layer or pair, e.g. 1/0 1/10 1/99", text: $choice.query)
                    .focused($finding).onSubmit { choice.addMatches(); finding = false }
                    .accessibilityLabel("Filter layers")
                Button("Select Matches") { choice.addMatches() }.disabled(!choice.canSelectAll)
                Button("Clear") { choice.selected.removeAll() }.disabled(choice.selected.isEmpty)
            }
            VStack(spacing: 4) {
                HStack {
                    Text("Layer / Type")
                    Spacer()
                    Text("Shapes").frame(width: 120, alignment: .trailing)
                    Text("Texts").frame(width: 120, alignment: .trailing)
                }.padding(.horizontal, 12).font(.callout).foregroundStyle(.secondary)
                List(choice.matches) { row in
                    Toggle(isOn: Binding(
                        get: { choice.selected.contains(row.id) },
                        set: { on in
                            if on { choice.selected.insert(row.id) } else { choice.selected.remove(row.id) }
                        }
                    )) {
                        HStack {
                            Text(row.label).monospaced()
                            Spacer()
                            Text(row.shapes, format: .number).frame(width: 120, alignment: .trailing)
                            Text(row.texts, format: .number).frame(width: 120, alignment: .trailing)
                        }.monospacedDigit().contentShape(Rectangle())
                    }.toggleStyle(.checkbox).padding(.vertical, 3)
                }.listStyle(.bordered(alternatesRowBackgrounds: true))
                    .overlay { if choice.matches.isEmpty { Text("No matching layers").foregroundStyle(.secondary) } }
            }
            HStack {
                if choice.selected.count > 4096 {
                    Text("Select up to 4,096 layers").foregroundStyle(.red)
                } else {
                    Text("\(choice.selected.count) of \(choice.scan.layers.count) selected").monospacedDigit()
                }
                Spacer()
                Button("Cancel") { NSApp.stopModal(withCode: .cancel) }.keyboardShortcut(.cancelAction)
                Button("Open Read-Only") { NSApp.stopModal(withCode: .OK) }
                    .keyboardShortcut(.defaultAction).disabled(!choice.canOpen)
            }
        }
        .padding(20).frame(width: 550, height: 460).onAppear { finding = true }
    }
}
