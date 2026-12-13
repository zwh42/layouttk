import SwiftUI

@MainActor
final class LayoutDelegate: NSObject, NSApplicationDelegate {
    weak var workspace: Workspace?

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        workspace?.allowDiscard() == false ? .terminateCancel : .terminateNow
    }
}

@main
struct LayoutApp: App {
    @NSApplicationDelegateAdaptor(LayoutDelegate.self) private var delegate
    @State private var model = Workspace()
    @AppStorage("canvasAppearance") private var appearance: CanvasAppearance = .light
    var body: some Scene {
        Window("layouttk", id: "main") {
            WorkspaceView(model: model, appearance: $appearance)
                .frame(minWidth: 780, minHeight: 510)
                .onAppear { delegate.workspace = model }
                .windowDismissBehavior(model.writing ? .disabled : .automatic)
                .dismissalConfirmationDialog("Discard unsaved changes?", shouldPresent: model.hasUnsavedChanges) {
                    Button("Discard Changes", role: .destructive) { model.discardDocument() }
                    Button("Cancel", role: .cancel) {}
                } message: {
                    if model.file == nil { Text("Use Save As to keep this layout.") }
                    else { Text("The original file is unchanged. Use Save As to keep a copy of your edits.") }
                }
                .onOpenURL { model.open($0) }
                .task {
                    guard model.metadata == nil, model.loading == nil else { return }
                    if let arg = CommandLine.arguments.dropFirst().first, !arg.hasPrefix("-") {
                        model.open(URL(fileURLWithPath: arg))
                    } else if let sample = model.example {
                        model.open(sample)
                    }
                }
        }.defaultSize(width: 1280, height: 820).commands {
            CommandGroup(replacing: .newItem) {
                Button("New Layout") { model.open() }.keyboardShortcut("n").disabled(model.writing)
                Button("Open…") { model.chooseFile() }.keyboardShortcut("o")
                Button("Open Photonics Example") { if let url = model.example { model.open(url) } }
                Divider()
                Button("Compare with…") { model.chooseFile(compare: true) }
                    .keyboardShortcut("d", modifiers: [.command, .shift]).disabled(!model.ready)
                Menu("Conversion Preflight") {
                    Button("GDSII") { model.check("gds") }
                    Button("OASIS") { model.check("oas") }
                }.disabled(!model.ready)
            }
            CommandGroup(replacing: .saveItem) {
                Button("Save As…") { model.chooseDestination() }
                    .keyboardShortcut("s", modifiers: [.command, .shift]).disabled(!model.ready)
            }
            CommandGroup(replacing: .undoRedo) {
                Button("Undo") { model.historyCommand(redo: false) }
                    .keyboardShortcut("z").disabled(!model.canUndo && !model.editingField)
                Button("Redo") { model.historyCommand(redo: true) }
                    .keyboardShortcut("z", modifiers: [.command, .shift])
                    .disabled(!model.canRedo && !model.editingField)
            }
            CommandGroup(after: .toolbar) {
                Button("Fit Cell") { model.fit() }.keyboardShortcut("0")
                Button("Zoom In") { model.zoom(1.5) }.keyboardShortcut("=")
                Button("Zoom Out") { model.zoom(1 / 1.5) }.keyboardShortcut("-")
                CanvasAppearanceMenu(appearance: $appearance)
                Toggle("Show Grid", isOn: $model.grid).keyboardShortcut("g")
                Toggle("Show Labels", isOn: $model.labels).keyboardShortcut("l")
                Toggle("Show Inspector", isOn: $model.inspector).keyboardShortcut("i", modifiers: [.command, .option])
            }
            CommandMenu("Tools") {
                ForEach(Tool.allCases, id: \.self) { tool in
                    Button(tool.title) { model.tool = tool }.keyboardShortcut(KeyEquivalent(Character(tool.shortcut)))
                }
                Divider()
                Button("Move Selection…") { model.editTarget = model.translateTarget }
                    .disabled(model.translateTarget == nil)
                Button("Delete Selection") { model.deleteSelection() }.disabled(model.editableElements.isEmpty)
                Button("Clear Selection") { model.clearSelection() }.keyboardShortcut(.escape, modifiers: [])
                    .disabled(model.editingShape)
                Divider()
                Button("Move Instance…") { model.editTarget = model.moveTarget }
                    .keyboardShortcut("m", modifiers: [.command, .shift]).disabled(model.moveTarget == nil)
                Button("Edit Label…") { model.editTarget = model.labelTarget }
                    .keyboardShortcut("l", modifiers: [.command, .shift]).disabled(model.labelTarget == nil)
            }
        }
    }
}

struct WorkspaceView: View {
    @Bindable var model: Workspace
    @Binding var appearance: CanvasAppearance
    @Environment(\.colorScheme) private var systemScheme

    var body: some View {
        let palette = appearance.palette(for: systemScheme)
        NavigationSplitView {
            Sidebar(model: model, palette: palette).navigationSplitViewColumnWidth(min: 196, ideal: 248, max: 440)
        } detail: {
            VStack(spacing: 0) {
                ToolStrip(model: model, palette: palette)
                Divider()
                LayoutCanvas(workspace: model, palette: palette)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .overlay(alignment: .top) { messages }
                    .overlay { if model.metadata == nil && model.loading == nil { emptyView } }
                    .environment(\.colorScheme, palette.scheme)
                Divider()
                StatusBar(model: model)
            }
            .navigationTitle(model.title)
            .toolbar { tools }
            .inspector(isPresented: $model.inspector) {
                Inspector(model: model).inspectorColumnWidth(min: 230, ideal: 270, max: 460)
            }
        }
        .tint(Color(nsColor: CanvasAppearance.system.palette(for: systemScheme).accent))
        .sheet(item: $model.vertexTarget) { target in
            VertexEditor(model: model, target: target)
        }
        .sheet(item: $model.editTarget) { target in
            EditSheet(model: model, target: target)
        }
        .alert("Layout Error", isPresented: Binding(get: { model.error != nil },
                set: { if !$0 { model.error = nil } })) {
            Button("OK") { model.error = nil }
        } message: { Text(model.error ?? "") }
    }

    private var emptyView: some View {
        ContentUnavailableView {
            Label("Open a Layout", systemImage: "square.stack.3d.up")
        } description: {
            Text("Drop a GDSII or OASIS file here.")
        } actions: {
            Button("New Layout") { model.open() }
            Button("Open…") { model.chooseFile() }.buttonStyle(.borderedProminent)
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
            } else if !model.layerOrder.isEmpty && model.visible.isEmpty {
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
        (!model.layerOrder.isEmpty && model.visible.isEmpty) || model.scene.items.contains(where: { $0.kind == "proxy" })
    }

    @ToolbarContentBuilder private var tools: some ToolbarContent {
        ToolbarItemGroup(placement: .navigation) {
            Button("New Layout", systemImage: "doc.badge.plus") { model.open() }.help("New Layout (⌘N)")
                .disabled(model.writing)
            Button("Open…", systemImage: "folder") { model.chooseFile() }.help("Open Layout (⌘O)")
                .disabled(model.writing)
        }
        ToolbarItem(placement: .navigation) {
            Button("Save As…", systemImage: "square.and.arrow.down") { model.chooseDestination() }
                .keyboardShortcut("s").help("Save a new copy (⌘S)").disabled(!model.ready)
        }
        ToolbarItemGroup {
            Button("Undo", systemImage: "arrow.uturn.backward") { model.undo() }
                .disabled(!model.canUndo).help("Undo (⌘Z)")
            Button("Redo", systemImage: "arrow.uturn.forward") { model.redo() }
                .disabled(!model.canRedo).help("Redo (⇧⌘Z)")
        }
        ToolbarItemGroup {
            Button("Zoom Out", systemImage: "minus.magnifyingglass") { model.zoom(1 / 1.5) }.help("Zoom Out (⌘−)")
            Button("Zoom In", systemImage: "plus.magnifyingglass") { model.zoom(1.5) }.help("Zoom In (⌘=)")
            Button("Fit Cell", systemImage: "arrow.up.left.and.arrow.down.right") { model.fit() }.help("Fit Cell (⌘0)")
        }
        ToolbarItemGroup {
            Button("Compare…", systemImage: "rectangle.on.rectangle") {
                model.chooseFile(compare: true)
            }.help("Compare with Layout (⇧⌘D)").disabled(!model.ready)
            Menu("Options", systemImage: "ellipsis.circle") {
                Button("Preflight GDSII") { model.check("gds") }
                Button("Preflight OASIS") { model.check("oas") }
                Divider()
                CanvasAppearanceMenu(appearance: $appearance)
                Toggle("Grid", isOn: $model.grid)
                Toggle("Labels", isOn: $model.labels)
                Divider()
                Button("Open Photonics Example") { if let url = model.example { model.open(url) } }
            }.help("Conversion and View Options")
            Button("Inspector", systemImage: "sidebar.right") { model.inspector.toggle() }.help("Toggle Inspector (⌥⌘I)")
        }
    }
}

struct StatusBar: View {
    let model: Workspace
    var body: some View {
        HStack(spacing: 12) {
            Image(systemName: model.tool.icon)
            if model.tool == .measure {
                if let line = model.measurement {
                    Text(distanceString(line.length * model.dbuNm)).fontWeight(.semibold)
                    Text("ΔX \(distanceString(line.dx * model.dbuNm))   ΔY \(distanceString(line.dy * model.dbuNm))")
                } else { Text("Select two points · Hold Shift to constrain") }
            } else if model.tool == .rectangle {
                Text("Drag to draw a rectangle")
            } else if model.tool.draws {
                Text("Click vertices · Double-click or Return to finish · Esc to cancel")
            } else if model.tool == .pan {
                Text("Drag to pan")
            } else {
                Text(model.cell).lineLimit(1).truncationMode(.middle)
            }
            if model.hasUnsavedChanges {
                Label("Edited", systemImage: "pencil")
            } else if let url = model.copyURL {
                Label("Saved \(url.lastPathComponent)", systemImage: "checkmark.circle")
                    .lineLimit(1).truncationMode(.middle).help(url.path)
            }
            Spacer()
            if let cursor = model.cursor {
                Text("X \(String(cursor[0]))   Y \(String(cursor[1])) DBU").lineLimit(1)
            }
            Divider().frame(height: 13)
            Text("\(distanceString(model.dbuNm))/DBU")
        }.lineLimit(1).foregroundStyle(.secondary).font(.callout).monospacedDigit()
            .padding(.horizontal, 16).frame(height: 32)
    }
}
