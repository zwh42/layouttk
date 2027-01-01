import SwiftUI
import UniformTypeIdentifiers

// The 3D snapshot owns its buffer and survives further edits or a new open.
// It never retains the document, its undo stack or its worker.
@MainActor
final class View3D: NSObject, NSWindowDelegate {
    private static var windows: [ObjectIdentifier: View3D] = [:]
    let window: NSWindow
    let state: StackSession

    init(_ mesh: Mesh3D, gpu: StackGPU) throws {
        state = try StackSession(mesh, gpu: gpu)
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1160, height: 736),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable],
                          backing: .buffered, defer: true)
        super.init()
        window.isReleasedWhenClosed = false
        window.title = mesh.cell + " — " + localText("3D View")
        window.contentMinSize = NSSize(width: 830, height: 560)
        window.contentView = NSHostingView(rootView: StackPanel(state: state)
            .environment(\.locale, InterfaceLanguage.current.locale))
        window.delegate = self
        window.center()
    }

    static func open(_ mesh: Mesh3D) throws {
        let viewer = try View3D(mesh, gpu: StackGPU.shared())
        windows[ObjectIdentifier(viewer)] = viewer
        viewer.window.makeKeyAndOrderFront(nil)
        viewer.window.makeFirstResponder(viewer.state.canvas)
    }

    func windowWillClose(_ notification: Notification) {
        Self.windows.removeValue(forKey: ObjectIdentifier(self))
    }

    static func close() { for viewer in Array(windows.values) { viewer.window.close() } }

    static func destination() throws -> URL? {
        let panel = NSSavePanel()
        panel.title = localText("Export 3D HTML…")
        panel.nameFieldStringValue = "layouttk-3d.html"
        panel.allowedContentTypes = [.html]
        guard panel.runModal() == .OK, let url = panel.url else { return nil }
        guard !FileManager.default.fileExists(atPath: url.path) else {
            throw EngineError(message: "This file already exists. Choose a new filename to keep the original.")
        }
        return url
    }
}

@MainActor @Observable
final class StackSession {
    let canvas: MetalStack
    let original: StackOptions
    let shapes, triangles: Int
    let footprint: String
    var options: StackOptions { didSet { canvas.options = options } }
    var selected: Int?
    var query = ""
    var edited = false
    var issue: String?

    init(_ mesh: Mesh3D, gpu: StackGPU) throws {
        canvas = try MetalStack(mesh: mesh, gpu: gpu)
        original = canvas.options
        options = canvas.options
        shapes = mesh.shapes
        triangles = mesh.triangles
        let w = mesh.window
        footprint = distanceString(Double(w[2]-w[0])*mesh.dbuNm) + " × " + distanceString(Double(w[3]-w[1])*mesh.dbuNm)
        selected = options.layers.indices.last
        canvas.onToggle = { [weak self] key in
            guard let self else { return }
            switch key {
            case "x": self.sectionAxis = self.sectionAxis == 0 ? 1 : 0
            case "g": self.options.grid.toggle()
            case "t": self.options.translucent.toggle()
            default: break
            }
        }
        canvas.onPick = { [weak self] i in
            self?.query = ""
            self?.selected = i
        }
    }

    // Apply the same camera-relative cut for the picker and the X shortcut.
    var sectionAxis: Int {
        get { options.axis }
        set {
            var next = options
            next.axis = newValue
            next.slice = 0.5
            // Remove the side facing the observer, then hold it fixed while orbiting.
            next.flip = newValue == 1 ? sin(canvas.camera.yaw) < 0 : cos(canvas.camera.yaw) > 0
            options = next
        }
    }

    var rows: [Int] {
        let matches = Layer.matcher(query)
        return options.layers.indices.reversed().filter { i in
            let source = options.layers[i].source
            return matches(source.pair[0], source.pair[1], source.name)
        }
    }

    func show(only index: Int?) {
        var layers = options.layers
        for i in layers.indices { layers[i].visible = index == nil || i == index }
        options.layers = layers
    }

    func reset() {
        edited = false
        issue = nil
        query = ""
        options = original
        selected = options.layers.indices.last
        canvas.camera.preset(.orbit, size: options.size)
    }

    func changeHeight(_ index: Int, bottom: String, thickness: String) {
        let layer = options.layers[index]
        func value(_ input: String, _ original: Double) -> Double? {
            input == String(format: "%.7g", original) ? original : Double(input)
        }
        guard let z = value(bottom, layer.bottom), let h = value(thickness, layer.thickness),
              options.valid(index: index, bottom: z, thickness: h) else {
            issue = localText("Enter a finite bottom and a positive thickness in nm.")
            return
        }
        var changed = layer
        changed.bottom = z
        changed.thickness = h
        options.layers[index] = changed
        edited = true
        issue = nil
    }
}

private struct StackCanvas: NSViewRepresentable {
    let canvas: MetalStack
    func makeNSView(context: Context) -> MetalStack { canvas }
    func updateNSView(_ nsView: MetalStack, context: Context) {}
}

private struct StackPanel: View {
    @Bindable var state: StackSession
    @State private var coordinate = ""

    var body: some View {
        HStack(spacing: 0) {
            VStack(spacing: 0) {
                HStack(spacing: 9) {
                    ControlGroup {
                        Button("Orbit") { preset(.orbit) }.help("Orbit view (1)")
                        Button("Top") { preset(.top) }.help("Top view (2)")
                        Button("Front") { preset(.front) }.help("Front view (3)")
                    }
                    Button { state.canvas.camera.fit() } label: {
                        Image(systemName: "arrow.up.left.and.arrow.down.right")
                    }.help("Fit view (F)").accessibilityLabel("Fit view")
                    Spacer()
                    Text(verbatim: state.footprint).font(.callout).foregroundStyle(.secondary)
                        .monospacedDigit().lineLimit(1).minimumScaleFactor(0.8).help("XY window size")
                    Spacer()
                    Toggle(isOn: $state.options.grid) { Label("Show Grid", systemImage: "grid") }
                        .toggleStyle(.button).labelStyle(.iconOnly).help("Show Grid")
                    Toggle(isOn: $state.options.translucent) { Label("Translucent", systemImage: "cube.transparent") }
                        .toggleStyle(.button).labelStyle(.iconOnly).help("Translucent")
                    Button("Reset") { state.reset() }
                }.padding(.horizontal, 14).frame(height: 48)
                Divider()
                StackCanvas(canvas: state.canvas)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .overlay(alignment: .bottomLeading) {
                        Text("Drag to rotate · ⇧ drag to pan · Scroll to zoom")
                            .font(.caption).foregroundStyle(.white.opacity(0.77))
                            .padding(.horizontal, 10).padding(.vertical, 5)
                            .background(.black.opacity(0.3), in: RoundedRectangle(cornerRadius: 5))
                            .padding(12).allowsHitTesting(false)
                    }
                Divider()
                HStack(spacing: 12) {
                    Picker("Section", selection: $state.sectionAxis) {
                        Text("Off").tag(0)
                        Text(verbatim: "X").tag(1)
                        Text(verbatim: "Y").tag(2)
                    }.pickerStyle(.segmented).fixedSize()
                    if state.options.axis != 0 {
                        Slider(value: $state.options.slice).accessibilityLabel("Section position")
                        TextField("DBU", text: $coordinate).frame(width: 100)
                            .multilineTextAlignment(.trailing).monospacedDigit()
                            .onSubmit { setCoordinate() }
                            .onAppear { coordinate = String(state.options.coordinate) }
                            .onChange(of: state.options.coordinate) { _, v in coordinate = String(v) }
                        Text(verbatim: "DBU").foregroundStyle(.secondary)
                        Toggle("Flip", isOn: $state.options.flip).toggleStyle(.button)
                    } else {
                        Spacer()
                        Text("\(state.shapes) shapes · \(state.triangles) triangles")
                            .font(.callout).monospacedDigit().foregroundStyle(.secondary)
                    }
                }.padding(.horizontal, 14).frame(height: 43)
            }
            Divider()
            inspector.frame(width: 258)
        }
        .background(Color(nsColor: .windowBackgroundColor))
        .alert("3D View", isPresented: Binding(get: { state.issue != nil }, set: { if !$0 { state.issue = nil } })) {
            Button("OK", role: .cancel) {}
        } message: { Text(verbatim: state.issue ?? "") }
    }

    private func preset(_ angle: StackAngle) {
        state.canvas.camera.preset(angle, size: state.options.size)
        state.canvas.window?.makeFirstResponder(state.canvas)
    }

    private func setCoordinate() {
        let i = state.options.axis == 2 ? 1 : 0
        let a = state.options.window[i], b = state.options.window[i+2]
        guard let v = Int(coordinate), (a...b).contains(v) else {
            coordinate = String(state.options.coordinate)
            state.issue = localText("Enter a coordinate inside the DBU window.")
            return
        }
        state.options.slice = Double(v-a)/Double(b-a)
    }

    private var inspector: some View {
        VStack(alignment: .leading, spacing: 0) {
            VStack(alignment: .leading, spacing: 10) {
                HStack {
                    Text("Layers").font(.headline)
                    Text(verbatim: "\(state.options.layers.filter(\.visible).count)/\(state.options.layers.count)")
                        .monospacedDigit().foregroundStyle(.secondary)
                    Spacer()
                    Button("All") { state.show(only: nil) }
                    Button("Isolate") { state.show(only: state.selected) }.disabled(state.selected == nil)
                }.controlSize(.small)
                TextField("Find layer", text: $state.query).textFieldStyle(.roundedBorder)
            }.padding(14)
            Divider()
            ScrollViewReader { scroll in
                List(selection: $state.selected) {
                    ForEach(state.rows, id: \.self) { i in
                        let layer = state.options.layers[i]
                        HStack(spacing: 9) {
                            Toggle(isOn: $state.options.layers[i].visible) { Text(verbatim: layer.pair) }
                                .toggleStyle(.checkbox).labelsHidden()
                            RoundedRectangle(cornerRadius: 3).fill(layerTint(layer)).frame(width: 14, height: 14)
                            Text(verbatim: layer.pair).monospacedDigit().foregroundStyle(.primary)
                            if let name = layer.source.name { Text(verbatim: name).lineLimit(1).foregroundStyle(.secondary) }
                            Spacer()
                            Text(verbatim: layer.source.shapes.formatted()).monospacedDigit().foregroundStyle(.secondary)
                        }.frame(height: 24).contentShape(Rectangle()).tag(i)
                    }
                }
                .listStyle(.sidebar)
                .onChange(of: state.selected) { _, value in if let value { scroll.scrollTo(value) } }
            }
            Divider()
            if let index = state.selected {
                LayerDimensions(state: state, index: index)
                    .id(index).padding(14)
                Divider()
            }
            VStack(alignment: .leading, spacing: 10) {
                HStack {
                    Text("Stack").font(.headline)
                    Spacer()
                    if state.edited { Text("Custom heights").foregroundStyle(.secondary) }
                    else { Text("Illustrative heights").foregroundStyle(.secondary) }
                }
                Grid(alignment: .leading, horizontalSpacing: 8, verticalSpacing: 6) {
                    GridRow {
                        Text("Spacing")
                        Slider(value: $state.options.spread, in: 0...1).disabled(state.options.layers.count == 1)
                            .accessibilityLabel("Spacing")
                        Text(state.options.spread, format: .percent.precision(.fractionLength(0)))
                            .frame(width: 46, alignment: .trailing)
                    }
                    GridRow {
                        Text("Z scale")
                        Slider(value: $state.options.exponent, in: -3...7).accessibilityLabel("Z scale")
                        Text(verbatim: String(format: "%.3g×", exp2(state.options.exponent)))
                            .frame(width: 46, alignment: .trailing)
                    }
                }.monospacedDigit()
            }.padding(14)
        }.background(.background.secondary)
    }
}

private func layerTint(_ layer: StackLayer) -> Color {
    Color(.sRGB, red: Double(layer.rgb.x), green: Double(layer.rgb.y), blue: Double(layer.rgb.z))
}

private struct LayerDimensions: View {
    @Bindable var state: StackSession
    let index: Int
    @State private var bottom = ""
    @State private var thickness = ""
    private var layer: StackLayer { state.options.layers[index] }

    var body: some View {
        VStack(alignment: .leading, spacing: 9) {
            HStack {
                ColorPicker("Color", selection: Binding(get: { layerTint(layer) }, set: { newColor in
                    if let c = NSColor(newColor).usingColorSpace(.sRGB) {
                        state.options.layers[index].rgb = SIMD3(Float(c.redComponent), Float(c.greenComponent), Float(c.blueComponent))
                    }
                }), supportsOpacity: false).labelsHidden()
                Text(verbatim: layer.pair).font(.headline)
                Spacer()
                Button("Apply") { submit() }.controlSize(.small)
            }
            HStack {
                VStack(alignment: .leading, spacing: 4) {
                    Text("Bottom (nm)")
                    TextField("Bottom (nm)", text: $bottom).onSubmit { submit() }
                }
                VStack(alignment: .leading, spacing: 4) {
                    Text("Thickness (nm)")
                    TextField("Thickness (nm)", text: $thickness).onSubmit { submit() }
                }
            }.textFieldStyle(.roundedBorder).monospacedDigit()
            HStack {
                Text("Opacity")
                Slider(value: $state.options.layers[index].opacity).accessibilityLabel("Opacity")
                Text(layer.opacity, format: .percent.precision(.fractionLength(0)))
                    .monospacedDigit().frame(width: 46, alignment: .trailing)
            }
        }.onAppear { refresh() }
        .onChange(of: layer.bottom) { refresh() }
        .onChange(of: layer.thickness) { refresh() }
    }

    private func submit() { state.changeHeight(index, bottom: bottom, thickness: thickness) }
    private func refresh() {
        bottom = String(format: "%.7g", layer.bottom)
        thickness = String(format: "%.7g", layer.thickness)
    }
}
