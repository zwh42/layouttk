import SwiftUI

@MainActor
final class LayoutDelegate: NSObject, NSApplicationDelegate {
    weak var workspace: Workspace?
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
    @State private var model = Workspace()
    var body: some Scene {
        Window("layouttk", id: "main") {
            WorkspaceView(model: model)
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
            CommandGroup(replacing: .newItem) {
                Button("New Layout") { createDesign(newDocument) }.keyboardShortcut("n")
                Button("Open…") {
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
                Button("Open Selected Layers…") { openWindow(id: "main"); model.chooseFile(selectedLayers: true) }
                    .keyboardShortcut("l", modifiers: [.command, .shift])
                Button("Open Photonics Example") { if let url = model.example { openWindow(id: "main"); model.open(url) } }
                Button("Edit Inverter Example") {
                    if let url = model.inverter { openWindow(id: "main"); model.open(url, selectElement: 13) }
                }
                Divider()
                Button("Compare with…") { model.chooseFile(compare: true) }
                    .keyboardShortcut("d", modifiers: [.command, .shift]).disabled(!model.complete)
                MaintenanceMenu(model: model).disabled(!model.complete)
                Button("Save Layout Copy…") { model.beginCopy() }
                    .keyboardShortcut("e", modifiers: [.command, .shift])
                    .disabled(!model.complete || designAction != nil)
                Menu("Layer view (.lyp)") { LayerViewActions(model: model) }
                    .disabled(model.file == nil || model.loading != nil)
                Menu("Conversion Preflight") {
                    Button("GDSII") { model.check("gds") }
                    Button("OASIS") { model.check("oas") }
                }.disabled(!model.complete)
            }
            CommandGroup(after: .toolbar) {
                Button("Fit Cell") { if let designAction { designAction(.fit) } else { model.fit() } }.keyboardShortcut("0")
                Button("Zoom In") { if let designAction { designAction(.zoomIn) } else { model.zoom(1.5) } }.keyboardShortcut("=")
                Button("Zoom Out") { if let designAction { designAction(.zoomOut) } else { model.zoom(1 / 1.5) } }.keyboardShortcut("-")
                Toggle("Show Grid", isOn: $model.grid).keyboardShortcut("g")
                Toggle("Show Labels", isOn: $model.labels).keyboardShortcut("l")
                Toggle("Show Inspector", isOn: $model.inspector).keyboardShortcut("i", modifiers: [.command, .option])
            }
            CommandMenu("Tools") {
                Button("Inspect") {
                    if let designAction { designAction(.select) } else { model.switchTool(.inspect) }
                }.keyboardShortcut("1")
                Button("Measure") {
                    if let designAction { designAction(.ruler) } else { model.switchTool(.measure) }
                }.keyboardShortcut("2")
                Button("Export SVG Clip") {
                    if let designAction { designAction(.clip) } else { model.switchTool(.svg) }
                }.keyboardShortcut("3").disabled(designAction == nil && (model.file == nil || model.loading != nil))
                Button("Go to Area or Export SVG…") {
                    if let designAction { designAction(.area) } else { model.enterArea() }
                }.keyboardShortcut("j").disabled(designAction == nil && (model.file == nil || model.loading != nil))
                Button("Polygon (P)") {
                    if let designAction { designAction(.polygon) }
                    else { model.switchTool(.polygon) }
                }.disabled(designAction == nil && !model.complete)
                Button("Edit vertices (Q)") {
                    if let designAction { designAction(.vertices) } else { model.polygonProperties() }
                }.disabled(designAction == nil && (model.selection?.kind != "polygon" || !model.complete))
                Button("Delete Polygon") {
                    if let designAction { designAction(.deletePolygon) } else { model.polygonProperties(delete: true) }
                }.disabled(designAction == nil && (model.selection?.kind != "polygon" || !model.complete))

                Button("Clear Selection") { if let designAction { designAction(.cancel) } else { if model.tool == .svg || model.tool == .polygon { model.tool = .inspect }; model.clearSelection() } }.keyboardShortcut(.escape, modifiers: [])
            }
        }
        DocumentGroup(newDocument: Design()) { file in
            DesignEditor(document: file.$document)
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
                LayoutCanvas(workspace: model)
                    .overlay { if model.loading == nil { emptyView } }
                    .overlay(alignment: .top) { messages }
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
            Sidebar(model: model).navigationSplitViewColumnWidth(min: 196, ideal: 248, max: 440)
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

    private var emptyView: some View {
        VStack(spacing: 18) {
            Image(systemName: "square.3.layers.3d").font(.system(size: 46))
                .foregroundStyle(Color(nsColor: Ink.layer(0)))
            Text("layouttk").font(.system(size: 32, weight: .semibold, design: .rounded))
            Button { createDesign(newDocument) } label: {
                Label("New Layout", systemImage: "plus").frame(width: 190)
            }.buttonStyle(.borderedProminent).controlSize(.large)
            HStack {
                Button("Open Design…") {
                    let panel = NSOpenPanel()
                    panel.allowedContentTypes = Design.readableContentTypes
                    if panel.runModal() == .OK, let url = panel.url {
                        Task {
                            do { try await openDocument(at: url) }
                            catch { model.error = error.localizedDescription }
                        }
                    }
                }
                Button("Open Layout") { model.chooseFile() }
                Button("Open Selected Layers…") { model.chooseFile(selectedLayers: true) }
            }.controlSize(.large)
            HStack(spacing: 16) {
                Button("Open Photonics Example") { if let url = model.example { model.open(url) } }
                Button("Edit Inverter Example") { if let url = model.inverter { model.open(url, selectElement: 13) } }
            }.buttonStyle(.link)
            Text("Drop a GDSII or OASIS file here.").foregroundStyle(.secondary)
        }.padding(36).background(.regularMaterial, in: RoundedRectangle(cornerRadius: 22))
            .environment(\.colorScheme, .dark)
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
        }.padding(.horizontal, 14).padding(.vertical, 8)
            .background(.regularMaterial, in: Capsule())
            .fixedSize(horizontal: false, vertical: true)
            .padding(.top, 10)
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
            Picker("Tool", selection: Binding(get: { model.tool }, set: model.switchTool)) {
                ForEach(Tool.allCases.filter { !model.readOnly || $0 != .polygon }, id: \.self) { tool in
                    if model.viewport.size.width >= 630 {
                        Text(tool.title).tag(tool).help(tool.title)
                    } else {
                        Label(tool.title, systemImage: tool.icon).tag(tool).help(tool.title)
                    }
                }
            }.pickerStyle(.segmented).labelsHidden().help("Inspect (⌘1), measure (⌘2), SVG clip (⌘3) or draw a polygon (P)")
                .disabled(model.file == nil || model.loading != nil)
        }
        ToolbarItemGroup {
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
            if let cursor = model.cursor {
                Text("X \(String(cursor[0]))   Y \(String(cursor[1])) DBU").lineLimit(1)
            }
            Divider().frame(height: 13)
            Text("\(distanceString(model.dbuNm))/DBU")
        }.foregroundStyle(.secondary).font(.callout).monospacedDigit()
            .padding(.horizontal, 16).frame(height: 32)
    }
}

@MainActor private func createDesign(_ create: NewDocumentAction) {
    let dialog = NSAlert()
    dialog.messageText = String(localized: "New Layout")
    let name = NSTextField(string: "TOP")
    let unit = NSTextField(string: "1")
    let layers = NSTextField(string: "1/0")
    layers.placeholderString = "1/0 2/0 7/2"
    let form = NSGridView(views: [
        [NSTextField(labelWithString: String(localized: "Top cell")), name],
        [NSTextField(labelWithString: "DBU (nm)"), unit],
        [NSTextField(labelWithString: String(localized: "Initial layers")), layers]
    ])
    form.rowSpacing = 9
    form.columnSpacing = 12
    form.column(at: 1).width = 200
    form.frame.size = form.fittingSize
    dialog.accessoryView = form
    dialog.window.initialFirstResponder = unit
    dialog.addButton(withTitle: String(localized: "Create"))
    dialog.addButton(withTitle: String(localized: "Cancel"))
    dialog.informativeText = String(localized: "Separate layer pairs with spaces, e.g. 1/0 7/2.")
    while dialog.runModal() == .alertFirstButtonReturn {
        let top = name.stringValue.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let nm = DesignGrid.number(unit.stringValue), DesignGrid(nm: nm).valid else {
            dialog.informativeText = String(localized: "Enter a positive DBU in nm, for example 0.5.")
            continue
        }
        guard !top.isEmpty, let pairs = Design.initialLayers(layers.stringValue) else {
            dialog.informativeText = String(localized: "Enter a top cell and unique layers, e.g. 1/0 7/2.")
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
            Button("Doctor") { model.maintenance("doctor", title: String(localized: "Doctor")) }
            Button("Preview Repair") { model.maintenance("repair", title: String(localized: "Preview Repair")) }
            Button("Preview Optimization") { model.maintenance("optimize", title: String(localized: "Preview Optimization")) }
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
