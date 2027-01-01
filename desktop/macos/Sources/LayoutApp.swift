import SwiftUI

private extension Tool {
    var title: LocalizedStringKey {
        switch self {
        case .polygon: "Polygon"
        case .svg: "SVG Clip"
        case .inspect: "Inspect"
        case .measure: "Measure"
        }
    }
}

@MainActor
final class LayoutDelegate: NSObject, NSApplicationDelegate {
    weak var workspace: Workspace?
    func applicationWillTerminate(_ notification: Notification) { View3D.close() }
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        workspace?.mayDiscardEdits() == false ? .terminateCancel : .terminateNow
    }
}

@main
struct LayoutApp: App {
    @NSApplicationDelegateAdaptor(LayoutDelegate.self) private var appDelegate
    @Environment(\.newDocument) private var newDocument
    @Environment(\.openWindow) private var openWindow
    @Environment(\.openDocument) private var openDocument
    @FocusedValue(\.designAction) private var designAction
    @AppStorage(InterfaceLanguage.preference) private var language: InterfaceLanguage = .system
    @State private var model = Workspace()
    var body: some Scene {
        Window("layouttk", id: "main") {
            WorkspaceView(model: model)
                .environment(\.locale, language.locale)
                .frame(minWidth: 780, minHeight: 510)
                .onAppear { appDelegate.workspace = model }
                .onOpenURL { if $0.pathExtension.lowercased() != "ltkdesign" { model.open($0) } }
                .task {
                    guard model.file == nil, model.loading == nil else { return }
                    if let arg = CommandLine.arguments.dropFirst().first, !arg.hasPrefix("-"), !arg.hasSuffix(".ltkdesign") {
                        model.open(URL(fileURLWithPath: arg))
                    }
                }
        }.defaultSize(width: 1280, height: 820).commands {
            CommandGroup(replacing: .appSettings) {
                Menu(language.text("Language")) { LanguageOptions() }
            }
            CommandGroup(replacing: .newItem) {
                Button(language.text("New Layout")) { createDesign(newDocument) }.keyboardShortcut("n")
                Button(language.text("Open…")) {
                    let panel = NSOpenPanel()
                    if panel.runModal() == .OK, let url = panel.url {
                        if url.pathExtension.lowercased() == "ltkdesign" {
                            Task {
                                do { try await openDocument(at: url) }
                                catch { NSAlert(error: error).runModal() }
                            }
                        } else {
                            openWindow(id: "main")
                            model.open(url)
                        }
                    }
                }.keyboardShortcut("o")
                Button(language.text("Open Selected Layers…")) { openWindow(id: "main"); model.chooseFile(selectedLayers: true) }
                    .keyboardShortcut("l", modifiers: [.command, .shift])
                Button(language.text("Open Photonics Example")) { if let url = model.example { openWindow(id: "main"); model.open(url) } }
                Button(language.text("Edit Inverter Example")) {
                    if let url = model.inverter { openWindow(id: "main"); model.open(url, selectElement: 13) }
                }
                Divider()
                Button(language.text("Compare with…")) { model.chooseFile(compare: true) }
                    .keyboardShortcut("d", modifiers: [.command, .shift]).disabled(!model.complete)
                MaintenanceMenu(model: model).environment(\.locale, language.locale).disabled(!model.complete)
                Button(language.text("Save Layout Copy…")) { model.beginCopy() }
                    .keyboardShortcut("e", modifiers: [.command, .shift])
                    .disabled(!model.complete || designAction != nil)
                Menu(language.text("Layer view (.lyp)")) { LayerViewActions(model: model).environment(\.locale, language.locale) }
                    .disabled(model.file == nil || model.loading != nil)
                Menu(language.text("Conversion Preflight")) {
                    Button(language.text("GDSII")) { model.check("gds") }
                    Button(language.text("OASIS")) { model.check("oas") }
                }.disabled(!model.complete)
            }
            CommandGroup(after: .toolbar) {
                Button(language.text("Fit Cell")) { if let designAction { designAction(.fit) } else { model.fit() } }.keyboardShortcut("0")
                Button(language.text("Zoom In")) { if let designAction { designAction(.zoomIn) } else { model.zoom(1.5) } }.keyboardShortcut("=")
                Button(language.text("Zoom Out")) { if let designAction { designAction(.zoomOut) } else { model.zoom(1 / 1.5) } }.keyboardShortcut("-")
                Toggle(language.text("Show Grid"), isOn: $model.grid).keyboardShortcut("g")
                Toggle(language.text("Show Labels"), isOn: $model.labels).keyboardShortcut("l")
                Toggle(language.text("Show Inspector"), isOn: $model.inspector).keyboardShortcut("i", modifiers: [.command, .option])
            }
            CommandMenu(language.text("Tools")) {
                Button(language.text("Inspect")) {
                    if let designAction { designAction(.select) } else { model.switchTool(.inspect) }
                }.keyboardShortcut("1")
                Button(language.text("Measure")) {
                    if let designAction { designAction(.ruler) } else { model.switchTool(.measure) }
                }.keyboardShortcut("2")
                Button(language.text("Export SVG Clip")) {
                    if let designAction { designAction(.clip) } else { model.switchTool(.svg) }
                }.keyboardShortcut("3").disabled(designAction == nil && (model.file == nil || model.loading != nil))
                Button(language.text("3D View")) {
                    if let designAction { designAction(.view3D) } else { model.view3D() }
                }.keyboardShortcut("4").disabled(designAction == nil && !model.canView3D)
                Button(language.text("Export 3D HTML…")) {
                    if let designAction { designAction(.export3D) } else { model.view3D(export: true) }
                }.disabled(designAction == nil && !model.canView3D)
                Button(language.text("Go to Area or Export SVG…")) {
                    if let designAction { designAction(.area) } else { model.enterArea() }
                }.keyboardShortcut("j").disabled(designAction == nil && (model.file == nil || model.loading != nil))
                Button(language.text("Polygon (P)")) {
                    if let designAction { designAction(.polygon) }
                    else { model.switchTool(.polygon) }
                }.disabled(designAction == nil && !model.complete)
                Button(language.text("Edit vertices (Q)")) {
                    if let designAction { designAction(.vertices) } else { model.polygonProperties() }
                }.disabled(designAction == nil && (model.selection?.kind != "polygon" || !model.complete))
                Button(language.text("Delete Polygon")) {
                    if let designAction { designAction(.deletePolygon) } else { model.polygonProperties(delete: true) }
                }.disabled(designAction == nil && (model.selection?.kind != "polygon" || !model.complete))

                Button(language.text("Clear Selection")) { if let designAction { designAction(.cancel) } else { if model.tool == .svg || model.tool == .polygon { model.tool = .inspect }; model.clearSelection() } }.keyboardShortcut(.escape, modifiers: [])
            }
        }
        DocumentGroup(newDocument: Design()) { file in
            DesignEditor(document: file.$document)
                .environment(\.locale, language.locale)
        }.defaultSize(width: 1180, height: 760)
    }
}

struct WorkspaceView: View {
    @Environment(\.newDocument) private var newDocument
    @Environment(\.openDocument) private var openDocument
    @Bindable var model: Workspace
    var body: some View {
        Group {
            if model.file == nil {
                StartView(model: model, create: { createDesign(newDocument) }) { file in
                    Task {
                        do { try await openDocument(at: file) }
                        catch { model.error = error.localizedDescription }
                    }
                }
                .disabled(model.loading != nil)
                .overlay(alignment: .top) { if model.loading != nil { messages } }
            } else { viewer }
        }
        .sheet(item: $model.edits.properties) { info in PolygonPanel(model: model, info: info) }
        .sheet(item: $model.delivery) { source in
            SaveLayoutCopy(source: source) { url in
                if model.delivery?.id == source.id {
                    model.savedArtifact = url
                    if source.item == nil { model.edits.modified = false }
                }
            }
        }
        .alert("Layout Error", isPresented: Binding(get: { model.error != nil },
                set: { if !$0 { model.error = nil } })) {
            Button("OK") { model.error = nil }
        } message: { Text(model.error ?? "") }
    }

    private var viewer: some View {
        NavigationSplitView {
            Sidebar(model: model).navigationSplitViewColumnWidth(min: 218, ideal: 252, max: 440)
        } detail: {
            VStack(spacing: 0) {
                if !model.readOnly && (model.tool == .polygon || (model.tool == .inspect && (model.selection?.kind == "polygon"
                    || model.edits.canUndo || model.edits.canRedo))) {
                    PolygonBar(model: model)
                    Divider()
                }
                LayoutCanvas(workspace: model)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .clipped()
                    .overlay(alignment: .top) { messages }
                Divider()
                StatusBar(model: model)
            }
            .navigationTitle(model.file?.lastPathComponent ?? "layouttk")
            .toolbar { tools }
            .inspector(isPresented: $model.inspector) {
                Inspector(model: model).inspectorColumnWidth(min: 230, ideal: 270, max: 460)
            }
        }
    }

    @ViewBuilder private var messages: some View {
        VStack {
            if let message = model.loading {
                HStack { ProgressView().controlSize(.small); Text(message) }
            } else if let error = model.frameError {
                Label(error, systemImage: "exclamationmark.triangle")
            } else if model.scene.truncated {
                Label("Partial view · Zoom in or hide layers", systemImage: "exclamationmark.triangle")
            } else if model.metadata != nil && model.visible.isEmpty {
                Button("Show All Layers") { model.setLayers(Set(model.layerOrder.keys)) }
            } else if model.scene.items.contains(where: { $0.kind == "proxy" }) {
                Label("Array overview · Zoom in for detail", systemImage: "square.grid.3x3")
            }
        }.font(.callout)
            .padding(.horizontal, 12).padding(.vertical, 8)
            .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 6))
            .fixedSize(horizontal: false, vertical: true)
            .padding(10)
            .opacity(showMessage ? 1 : 0)
            .allowsHitTesting(showMessage)
    }

    private var showMessage: Bool {
        model.loading != nil || model.frameError != nil || model.scene.truncated ||
        model.visible.isEmpty || model.scene.items.contains(where: { $0.kind == "proxy" })
    }

    @ToolbarContentBuilder private var tools: some ToolbarContent {
        ToolbarItemGroup(placement: .navigation) {
            Button("New Layout", systemImage: "plus.square") { createDesign(newDocument) }.help("New Layout")
            Button("Open…", systemImage: "folder") { model.chooseFile() }.help("Open Layout")
        }
        ToolbarItem(placement: .principal) {
            Picker("Tool", selection: $model.toolbarTool) {
                ForEach(Tool.allCases.filter { !model.readOnly || $0 != .polygon }, id: \.self) { tool in
                    if model.viewport.size.width >= 640 {
                        Label(tool.title, systemImage: tool.icon).labelStyle(.titleAndIcon).tag(tool).help(tool.title)
                    } else {
                        Image(systemName: tool.icon).accessibilityLabel(tool.title).tag(tool).help(tool.title)
                    }
                }
            }.pickerStyle(.segmented).labelsHidden().help("Inspect (⌘1), measure (⌘2), SVG clip (⌘3) or draw a polygon (P)")
                .disabled(model.file == nil || model.loading != nil)
        }
        ToolbarItemGroup {
            Button("3D View", systemImage: "cube") { model.view3D() }
                .help("Open visible layers in a local 3D view (⌘4)")
                .disabled(!model.canView3D)
            Button("Zoom Out", systemImage: "minus.magnifyingglass") { model.zoom(1 / 1.5) }.help("Zoom Out (⌘−)")
            Button("Zoom In", systemImage: "plus.magnifyingglass") { model.zoom(1.5) }.help("Zoom In (⌘=)")
            Button("Fit Cell", systemImage: "arrow.up.left.and.arrow.down.right") { model.fit() }.help("Fit Cell (⌘0)")
        }
        ToolbarItemGroup {
            Button("Compare…", systemImage: "rectangle.on.rectangle") {
                model.chooseFile(compare: true)
            }.help("Compare with Layout (⇧⌘D)").disabled(!model.complete)
            Menu("Options", systemImage: "ellipsis.circle") {
                Button("Open Selected Layers…") { model.chooseFile(selectedLayers: true) }
                Button("Go to Area or Export SVG…") { model.enterArea() }
                    .disabled(model.file == nil || model.loading != nil)
                Button("Load Markers…") { model.chooseMarkers() }
                    .disabled(model.file == nil || model.loading != nil)
                MaintenanceMenu(model: model).disabled(!model.complete)
                Button("Save Layout Copy…") { model.beginCopy() }.disabled(!model.complete)
                Button("Preflight GDSII") { model.check("gds") }.disabled(!model.complete)
                Button("Preflight OASIS") { model.check("oas") }.disabled(!model.complete)
                Divider()
                Toggle("Grid", isOn: $model.grid)
                Toggle("Labels", isOn: $model.labels)
                Menu("Language") { LanguageOptions() }
                Divider()
                Button("Open Photonics Example") { if let url = model.example { model.open(url) } }
                Button("Edit Inverter Example") { if let url = model.inverter { model.open(url, selectElement: 13) } }
            }.help("Conversion and View Options")
            Button("Inspector", systemImage: "sidebar.right") { model.inspector.toggle() }.help("Toggle Inspector (⌥⌘I)")
        }
    }
}

struct StatusBar: View {
    let model: Workspace
    var body: some View {
        HStack(spacing: 12) {
            if model.readOnly {
                Label("Selected layers · Read-only", systemImage: "lock").fontWeight(.medium).layoutPriority(1)
            }
            Image(systemName: model.tool.icon)
            if model.tool == .svg {
                Text("Drag a rectangle to export visible layers · Esc to cancel")
            } else if model.tool == .polygon {
                Text("Click vertices · Shift for H/V · Return to finish · Esc to cancel")
                    .lineLimit(1).minimumScaleFactor(0.8)
            } else if !model.readOnly && model.selection?.kind == "polygon" {
                if model.overlapCount > 1 {
                    Text("Q · Vertices   Space · Next overlap   Delete · Remove").lineLimit(1)
                } else {
                    Text("Q · Vertices   Delete · Remove").lineLimit(1)
                }
            } else if model.overlapCount > 1 {
                Text("Space · Next overlap")
            } else if model.tool == .measure {
                if let line = model.measurement {
                    Text(distanceString(line.length * model.dbuNm)).fontWeight(.semibold)
                    Text("ΔX \(distanceString(line.dx * model.dbuNm))   ΔY \(distanceString(line.dy * model.dbuNm))")
                } else { Text("Select two points · Hold Shift to constrain") }
            } else {
                Text(model.cell).lineLimit(1).truncationMode(.middle)
            }
            Spacer()
            if let saved = model.savedArtifact, model.tool == .inspect {
                Button { NSWorkspace.shared.activateFileViewerSelecting([saved]) } label: {
                    Label(saved.lastPathComponent, systemImage: "checkmark.circle").lineLimit(1)
                }.buttonStyle(.link).help("Show saved file in Finder")
            }
            if model.viewport.size.width >= 650, let info = model.metadata {
                Label("\(model.visible.count)/\(info.layers.count)", systemImage: "square.3.layers.3d")
                    .help("Visible layers / total layers")
            }
            if let cursor = model.cursor, model.viewport.size.width > 418 {
                Text(verbatim: "X \(cursor[0])   Y \(cursor[1]) DBU").monospacedDigit().layoutPriority(1)
            }
            Divider().frame(height: 13)
            Text(verbatim: "\(distanceString(model.dbuNm))/DBU").fixedSize()
        }.foregroundStyle(.secondary).font(.callout).monospacedDigit()
            .padding(.horizontal, 12).frame(height: 32).lineLimit(1)
    }
}

@MainActor private func createDesign(_ create: NewDocumentAction) {
    let dialog = NSAlert()
    dialog.messageText = localText("New Layout")
    let name = NSTextField(string: "TOP")
    let unit = NSTextField(string: "1")
    let layers = NSTextField(string: "1/0")
    layers.placeholderString = "1/0 2/0 7/2"
    let form = NSGridView(views: [
        [NSTextField(labelWithString: localText("Top cell")), name],
        [NSTextField(labelWithString: "DBU (nm)"), unit],
        [NSTextField(labelWithString: localText("Initial layers")), layers]
    ])
    form.rowSpacing = 9
    form.columnSpacing = 12
    form.column(at: 1).width = 200
    form.frame.size = form.fittingSize
    dialog.accessoryView = form
    dialog.window.initialFirstResponder = unit
    dialog.addButton(withTitle: localText("Create"))
    dialog.addButton(withTitle: localText("Cancel"))
    dialog.informativeText = localText("Separate layer pairs with spaces, e.g. 1/0 7/2.")
    while dialog.runModal() == .alertFirstButtonReturn {
        let top = name.stringValue.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let nm = DesignGrid.number(unit.stringValue), DesignGrid(nm: nm).valid else {
            dialog.informativeText = localText("Enter a positive DBU in nm, for example 0.5.")
            continue
        }
        guard !top.isEmpty, let pairs = Design.initialLayers(layers.stringValue) else {
            dialog.informativeText = localText("Enter a top cell and unique layers, e.g. 1/0 7/2.")
            continue
        }
        let project = Design(grid: DesignGrid(nm: nm), top: top, layers: pairs)
        create(project)
        return
    }
}

private struct MaintenanceMenu: View {
    let model: Workspace

    var body: some View {
        Menu("Layout Diagnostics") {
            Button("Doctor") { model.maintenance("doctor", title: "Doctor") }
            Button("Preview Repair") { model.maintenance("repair", title: "Preview Repair") }
            Button("Preview Optimization") { model.maintenance("optimize", title: "Preview Optimization") }
        }
    }
}

struct LayerViewActions: View {
    let model: Workspace
    var body: some View {
        if let profile = model.layerProfile {
            Text(profile)
            Divider()
        }
        Button("Load Layer View…") { model.layerView() }
        Button("Save Layer View…") { model.layerView(save: true) }
        Button("Reset Layer View") { model.layerView(reset: true) }
    }
}
