import SwiftUI
import UniformTypeIdentifiers

struct CopySource: Identifiable {
    let id = UUID()
    let file: URL
    let engine: Engine
    let item: DrawItem?
}

/// Preflight the exact options used by the worker. Keep the open document unchanged.
struct SaveLayoutCopy: View {
    @Environment(\.dismiss) private var dismiss
    let source: CopySource
    let saved: (URL) -> Void

    private struct Plan: Equatable {
        let format: String
        let options: CopyOptions
    }
    @State private var format: String
    @State private var gzip: Bool
    @State private var expand = false
    @State private var anchors = false
    @State private var replacement: String
    @State private var result: Preflight?
    @State private var checked: Plan?
    @State private var error: String?
    @State private var saving = false

    init(source: CopySource, saved: @escaping (URL) -> Void) {
        self.source = source
        self.saved = saved
        let compressed = source.file.pathExtension.lowercased() == "gz"
        let bare = compressed ? source.file.deletingPathExtension() : source.file
        _format = State(initialValue: bare.pathExtension.lowercased().hasPrefix("gds") ? "gds" : "oas")
        _gzip = State(initialValue: compressed)
        _replacement = State(initialValue: source.item?.text ?? "")
    }

    private var plan: Plan {
        var options = CopyOptions(expand: format == "gds" && expand, anchors: format == "oas" && anchors)
        if let item = source.item, let old = item.text {
            options.edit = .init(cell: item.cell, element: item.element, expected: old, text: replacement)
        }
        return Plan(format: format, options: options)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Label("Save Layout Copy", systemImage: "doc.on.doc").font(.title2.bold())
            Text(source.file.lastPathComponent).lineLimit(1).truncationMode(.middle)
            Text("All cells and layers, including hidden layers. The open layout stays unchanged.")
                .foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            Divider()
            if let item = source.item, let old = item.text {
                Text("\(item.cell) · #\(item.element) · \(old)").font(.body.monospaced()).lineLimit(2)
                TextField("New label", text: $replacement)
                Label("Changes all instances and repetitions of this label.", systemImage: "exclamationmark.triangle")
                    .foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
            }
            Picker("Format", selection: $format) {
                Text("GDSII").tag("gds")
                Text("OASIS").tag("oas")
            }.pickerStyle(.segmented)
            Toggle("Gzip (.gz)", isOn: $gzip)
            if format == "gds" {
                Toggle("Expand unsupported repetitions (max 100,000 records)", isOn: $expand)
            } else {
                Toggle("Keep label text and anchors only. Discard GDSII text styles and transforms.", isOn: $anchors)
                    .fixedSize(horizontal: false, vertical: true)
            }
            Divider()
            Group {
                if let error {
                    Text(error).foregroundStyle(.red).textSelection(.enabled)
                } else if let result, checked == plan {
                    Label(result.canWrite ? String(localized: "Encodable") : String(localized: "Cannot encode"),
                          systemImage: result.canWrite ? "checkmark.circle" : "exclamationmark.triangle")
                    if let summary = result.expansion {
                        Text("\(summary.emittedRecords) replacement records · \(summary.preservedArrays) arrays kept")
                    }
                    if let n = result.textChanges?.changedLabels, n > 0 {
                        Text("Text styling will be removed from \(n) labels.").foregroundStyle(.orange)
                    }
                    if let issue = result.diagnostics.first(where: { $0.severity == "error" }) ?? result.diagnostics.first {
                        Text([issue.cell, issue.field, issue.reason].compactMap { $0 }.joined(separator: " · "))
                            .foregroundStyle(.secondary).textSelection(.enabled)
                    }
                } else {
                    ProgressView("Checking conversion…").controlSize(.small)
                }
            }.lineLimit(5).fixedSize(horizontal: false, vertical: true)
            HStack {
                if saving { ProgressView().controlSize(.small) }
                Spacer()
                Button("Cancel") { dismiss() }.keyboardShortcut(.cancelAction)
                Button("Save New Copy…", action: save).keyboardShortcut(.defaultAction)
                    .disabled(checked != plan || result?.canWrite != true || replacement == source.item?.text)
            }
        }
        .padding(24).frame(width: 490).disabled(saving).interactiveDismissDisabled(saving)
        .task(id: plan) {
            let current = plan
            error = nil
            checked = nil
            result = nil
            do {
                if current.options.edit != nil { try await Task.sleep(for: .milliseconds(250)) }
                let response = try await source.engine.check(current.format, options: current.options)
                try Task.checkCancellation()
                checked = current
                result = response
            } catch {
                if !Task.isCancelled { self.error = error.localizedDescription }
            }
        }
    }

    private func save() {
        let options = plan.options
        let panel = NSSavePanel()
        let suffix = "." + format + (gzip ? ".gz" : "")
        let bare = source.file.pathExtension.lowercased() == "gz" ? source.file.deletingPathExtension() : source.file
        panel.nameFieldStringValue = bare.deletingPathExtension().lastPathComponent + "-copy" + suffix
        panel.isExtensionHidden = false
        panel.title = String(localized: "Save Layout Copy")
        guard panel.runModal() == .OK, let url = panel.url else { return }
        guard url.lastPathComponent.lowercased().hasSuffix(suffix) else {
            error = String(localized: "Choose a filename ending in \(suffix).")
            return
        }
        saving = true
        Task {
            defer { saving = false }
            do {
                _ = try await source.engine.exportCopy(to: url, options: options)
                saved(url)
                dismiss()
            } catch {
                self.error = error.localizedDescription
            }
        }
    }
}
