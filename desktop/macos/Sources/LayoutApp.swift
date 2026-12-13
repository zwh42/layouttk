import SwiftUI

@main
struct LayoutApp: App {
    @State private var model = Workspace()
    var body: some Scene {
        Window("layouttk", id: "main") {
            WorkspaceView(model: model)
                .frame(minWidth: 780, minHeight: 510)
                .onOpenURL { model.open($0) }
                .task {
                    guard model.file == nil, model.loading == nil else { return }
                    if let arg = CommandLine.arguments.dropFirst().first, !arg.hasPrefix("-") {
                        model.open(URL(fileURLWithPath: arg))
                    } else if let sample = model.example {
                        model.open(sample)
                    }
                }
        }.defaultSize(width: 1280, height: 820).commands {
            CommandGroup(replacing: .newItem) {
                Button("Open…") { model.chooseFile() }.keyboardShortcut("o")
                Button("Open Photonics Example") { if let url = model.example { model.open(url) } }
                Divider()
                Button("Compare with…") { model.chooseFile(compare: true) }
                    .keyboardShortcut("d", modifiers: [.command, .shift]).disabled(model.file == nil)
                Menu("Conversion Preflight") {
                    Button("GDSII") { model.check("gds") }
                    Button("OASIS") { model.check("oas") }
                }.disabled(model.file == nil)
            }
            CommandGroup(after: .toolbar) {
                Button("Fit Cell") { model.fit() }.keyboardShortcut("0")
                Button("Zoom In") { model.zoom(1.5) }.keyboardShortcut("=")
                Button("Zoom Out") { model.zoom(1 / 1.5) }.keyboardShortcut("-")
                Toggle("Show Grid", isOn: $model.grid).keyboardShortcut("g")
                Toggle("Show Labels", isOn: $model.labels).keyboardShortcut("l")
                Toggle("Show Inspector", isOn: $model.inspector).keyboardShortcut("i", modifiers: [.command, .option])
            }
            CommandMenu("Tools") {
                Button("Inspect") { model.tool = .inspect }.keyboardShortcut("1")
                Button("Measure") { model.tool = .measure }.keyboardShortcut("2")
                Button("Clear Selection") { model.clearSelection() }.keyboardShortcut(.escape, modifiers: [])
            }
        }
    }
}

struct WorkspaceView: View {
    @Bindable var model: Workspace
    var body: some View {
        NavigationSplitView {
            Sidebar(model: model).navigationSplitViewColumnWidth(min: 196, ideal: 248, max: 440)
        } detail: {
            VStack(spacing: 0) {
                LayoutCanvas(workspace: model)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .overlay(alignment: .top) { messages }
                    .overlay { if model.file == nil && model.loading == nil { emptyView } }
                Divider()
                StatusBar(model: model)
            }
            .navigationTitle(model.file?.lastPathComponent ?? "layouttk")
            .toolbar { tools }
            .inspector(isPresented: $model.inspector) {
                Inspector(model: model).inspectorColumnWidth(min: 230, ideal: 270, max: 460)
            }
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
            Button("Open…") { model.chooseFile() }.buttonStyle(.borderedProminent)
        }.environment(\.colorScheme, .dark)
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
        ToolbarItem(placement: .navigation) {
            Button("Open…", systemImage: "folder") { model.chooseFile() }.help("Open Layout (⌘O)")
        }
        ToolbarItem(placement: .principal) {
            Picker("Tool", selection: $model.tool) {
                ForEach(Tool.allCases, id: \.self) { tool in
                    Label(tool.title, systemImage: tool.icon).tag(tool).help(tool.title)
                }
            }.pickerStyle(.segmented).labelsHidden().help("Inspect (⌘1) or measure (⌘2)")
        }
        ToolbarItemGroup {
            Button("Zoom Out", systemImage: "minus.magnifyingglass") { model.zoom(1 / 1.5) }.help("Zoom Out (⌘−)")
            Button("Zoom In", systemImage: "plus.magnifyingglass") { model.zoom(1.5) }.help("Zoom In (⌘=)")
            Button("Fit Cell", systemImage: "arrow.up.left.and.arrow.down.right") { model.fit() }.help("Fit Cell (⌘0)")
        }
        ToolbarItemGroup {
            Button("Compare…", systemImage: "rectangle.on.rectangle") {
                model.chooseFile(compare: true)
            }.help("Compare with Layout (⇧⌘D)").disabled(model.file == nil || model.loading != nil)
            Menu("Options", systemImage: "ellipsis.circle") {
                Button("Preflight GDSII") { model.check("gds") }
                Button("Preflight OASIS") { model.check("oas") }
                Divider()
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
            } else {
                Text(model.cell).lineLimit(1).truncationMode(.middle)
            }
            Spacer()
            if let cursor = model.cursor {
                Text("X \(String(cursor[0]))   Y \(String(cursor[1])) DBU").lineLimit(1)
            }
            Divider().frame(height: 13)
            Text("\(distanceString(model.dbuNm))/DBU")
        }.foregroundStyle(.secondary).font(.callout).monospacedDigit()
            .padding(.horizontal, 16).frame(height: 32)
    }
}
