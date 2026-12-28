import SwiftUI

struct LanguageOptions: View {
    @AppStorage(InterfaceLanguage.preference) private var language: InterfaceLanguage = .system

    var body: some View {
        Picker(language.text("Language"), selection: $language) {
            Text(language.text("System")).tag(InterfaceLanguage.system)
            Text(verbatim: "English").tag(InterfaceLanguage.english)
            Text(verbatim: "简体中文").tag(InterfaceLanguage.chinese)
        }.pickerStyle(.inline)
    }
}

/// A normal document launcher. Only the two sample thumbnails contain
/// presentation geometry. Clicking either one opens the original stream.
struct StartView: View {
    let model: Workspace
    let create: () -> Void
    let openProject: (URL) -> Void
    @Environment(\.colorScheme) private var scheme
    @AppStorage(InterfaceLanguage.preference) private var language: InterfaceLanguage = .system
    @State private var dropTarget = false

    // The native bundle contains PNG resources, not an asset catalog.
    private static let images: [String: NSImage] = {
        var result: [String: NSImage] = [:]
        for name in ["lockup-dark", "lockup-light", "photonic", "inverter"] {
            if let url = Bundle.main.url(forResource: name, withExtension: "png") {
                result[name] = NSImage(contentsOf: url)
            }
        }
        return result
    }()

    var body: some View {
        VStack(spacing: 0) {
            Spacer(minLength: 18)
            HStack(alignment: .center, spacing: 0) {
                VStack(alignment: .leading, spacing: 0) {
                    if let logo = Self.images[scheme == .dark ? "lockup-dark" : "lockup-light"] {
                        Image(nsImage: logo).resizable().scaledToFit().frame(width: 224, height: 51)
                            .accessibilityLabel(Text(verbatim: "layouttk")).padding(.leading, -4)
                    } else {
                        Text(verbatim: "layouttk").font(.system(size: 32, weight: .semibold))
                    }
                    Text("Drop a GDSII or OASIS file here.")
                        .foregroundStyle(.secondary).padding(.top, 12)
                    Button(action: openFile) {
                        HStack {
                            Label("Open…", systemImage: "folder")
                            Spacer()
                            Text(verbatim: "⌘O").font(.callout)
                        }.padding(.horizontal, 3).frame(height: 29)
                    }
                    .buttonStyle(.borderedProminent).controlSize(.large)
                    .padding(.top, 25).padding(.bottom, 7)
                    action("New Layout", icon: "plus.square", key: "⌘N", run: create)
                    action("Open Selected Layers…", icon: "square.3.layers.3d", key: "⇧⌘L") {
                        model.chooseFile(selectedLayers: true)
                    }
                    let recent = NSDocumentController.shared.recentDocumentURLs
                    if !recent.isEmpty {
                        Menu {
                            ForEach(recent, id: \.self) { file in
                                Button(file.lastPathComponent) { open(file) }.help(file.path)
                            }
                        } label: {
                            Label("Open Recent", systemImage: "clock")
                        }.menuStyle(.borderlessButton)
                            .padding(.horizontal, 9).frame(height: 34)
                    }
                }.frame(minWidth: 224, idealWidth: 254, maxWidth: 288)
                Divider().frame(height: 275).padding(.horizontal, 36)
                VStack(alignment: .leading, spacing: 12) {
                    Text("Examples").font(.headline).padding(.leading, 8)
                    if let file = model.example {
                        example("Mach–Zehnder interferometer", image: "photonic",
                                info: "SiEPIC   /   OASIS", hint: "⌘3  Clip an SVG") {
                            model.open(file)
                        }
                    }
                    if let file = model.inverter {
                        example("Inverter", image: "inverter",
                                info: "SKY130   /   GDSII", hint: "Q  Edit vertices") {
                            model.open(file, selectElement: 13)
                        }
                    }
                }.frame(minWidth: 315, maxWidth: 415, alignment: .leading)
            }.frame(maxWidth: 820).padding(.horizontal, 35)
            Spacer(minLength: 18)
            Divider()
            HStack {
                let version = Bundle.main.object(forInfoDictionaryKey: "LayouttkVersion") as? String ?? ""
                Text(verbatim: "layouttk  \(version)").monospacedDigit().foregroundStyle(.secondary)
                Spacer()
                Menu {
                    LanguageOptions()
                } label: {
                    Label(language.text("Language"), systemImage: "globe")
                }.menuStyle(.borderlessButton).fixedSize().accessibilityIdentifier("language-menu")
            }.font(.callout).padding(.horizontal, 22).frame(height: 44)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Color(nsColor: .windowBackgroundColor))
        .overlay {
            if dropTarget { RoundedRectangle(cornerRadius: 12).stroke(Color.accentColor, lineWidth: 3).padding(6) }
        }
        .contentShape(Rectangle())
        .dropDestination(for: URL.self) { urls, _ in
            guard urls.count == 1, let file = urls.first, file.isFileURL else { return false }
            open(file)
            return true
        } isTargeted: { dropTarget = $0 }
    }

    private func openFile() {
        let dialog = NSOpenPanel()
        if dialog.runModal() == .OK, let url = dialog.url { open(url) }
    }

    private func open(_ file: URL) {
        if file.pathExtension.lowercased() == "ltkdesign" { openProject(file) }
        else { model.open(file) }
    }

    private func action(_ title: LocalizedStringKey, icon: String, key: String,
                        run: @escaping () -> Void) -> some View {
        Button(action: run) {
            HStack(spacing: 9) {
                Image(systemName: icon).frame(width: 18)
                Text(title)
                Spacer()
                Text(verbatim: key).foregroundStyle(.secondary).font(.callout)
            }.padding(.horizontal, 9).frame(height: 36).contentShape(Rectangle())
        }.buttonStyle(LauncherButtonStyle())
    }

    private func example(_ title: LocalizedStringKey, image: String, info: String, hint: LocalizedStringKey,
                         run: @escaping () -> Void) -> some View {
        Button(action: run) {
            HStack(spacing: 15) {
                if let preview = Self.images[image] {
                    Image(nsImage: preview).resizable().aspectRatio(1.38, contentMode: .fit)
                        .frame(minWidth: 106, idealWidth: 138, maxWidth: 138)
                        .clipShape(RoundedRectangle(cornerRadius: 6))
                        .accessibilityHidden(true)
                }
                VStack(alignment: .leading, spacing: 6) {
                    Text(title).font(.body.weight(.semibold)).lineLimit(2).fixedSize(horizontal: false, vertical: true)
                    Text(verbatim: info).font(.callout).foregroundStyle(.secondary)
                    Text(hint).font(.callout).foregroundStyle(.secondary).padding(.top, 3)
                }.layoutPriority(1)
                Spacer(minLength: 2)
                Image(systemName: "chevron.right").font(.caption.weight(.medium)).foregroundStyle(.secondary)
            }.padding(8).contentShape(Rectangle())
        }.buttonStyle(LauncherButtonStyle())
    }
}

private struct LauncherButtonStyle: ButtonStyle {
    @State private var hover = false

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .background(.primary.opacity(configuration.isPressed ? 0.12 : hover ? 0.06 : 0),
                        in: RoundedRectangle(cornerRadius: 8))
            .onHover { hover = $0 }
    }
}
