import MetalKit
import simd

struct StackLayer {
    let source: MeshLayer
    let offset: Int
    var rgb: SIMD3<Float>
    var bottom, thickness, opacity: Double
    var visible = true

    var pair: String { "\(source.pair[0])/\(source.pair[1])" }

    init(_ layer: MeshLayer, offset: Int) {
        source = layer
        self.offset = offset
        let color = Int(layer.color.dropFirst(), radix: 16) ?? Layer.palette[0]
        rgb = SIMD3(Float(color >> 16), Float(color >> 8 & 255), Float(color & 255)) / 255
        bottom = layer.bottomNm
        thickness = layer.thicknessNm
        opacity = layer.opacity
    }
}

struct StackOptions {
    let window: [Int]
    let span: Double
    let spanNm: Double
    let size: SIMD2<Double>
    var layers: [StackLayer]
    var spread: Double
    var exponent = 0.0
    var grid = true
    var translucent = false
    var axis = 0
    var slice = 0.5
    var flip = false

    init(_ mesh: Mesh3D) {
        window = mesh.window
        let width = Double(window[2] - window[0]), height = Double(window[3] - window[1])
        span = max(width, height)
        spanNm = span * mesh.dbuNm
        size = SIMD2(width, height) / span
        var offset = 0
        layers = mesh.layers.map { layer in
            defer { offset += layer.byteCount }
            return StackLayer(layer, offset: offset)
        }
        spread = layers.count > 1 && !mesh.explicitHeights ? 0.24 : 0
    }

    var coordinate: Int {
        let i = axis == 2 ? 1 : 0
        return window[i] + Int((slice * Double(window[i+2] - window[i])).rounded())
    }

    func valid(index: Int, bottom: Double, thickness: Double) -> Bool {
        guard bottom.isFinite, bottom + thickness > bottom,
              Float(thickness / spanNm / 8) > 0 else { return false }
        var low = bottom, high = bottom + thickness
        for i in layers.indices where i != index {
            low = min(low, layers[i].bottom)
            high = max(high, layers[i].bottom + layers[i].thickness)
        }
        return Float((high - low) / spanNm * 128).isFinite
    }
}

// Recompute placements on controls changes only. The camera path never
// traverses contours and never reallocates geometry.
struct StackPlacement {
    struct Batch {
        let index: Int
        let z, height: Float
        let ink: SIMD4<Float>
    }
    var opaque: [Batch] = [], transparent: [Batch] = []
    var depth = 0.0

    init(_ options: StackOptions) {
        let order = options.layers.indices.sorted {
            let a = options.layers[$0].bottom, b = options.layers[$1].bottom
            return a == b ? $0 < $1 : a < b
        }
        let low = options.layers[order[0]].bottom
        let scale = exp2(options.exponent)
        for (i, index) in order.enumerated() {
            let layer = options.layers[index]
            let z = (layer.bottom - low) / options.spanNm * scale
                + options.spread * Double(i) / Double(max(1, order.count - 1))
            let h = layer.thickness / options.spanNm * scale
            depth = max(depth, z + h)
            guard layer.visible, layer.opacity > 0 else { continue }
            let alpha = layer.opacity * (options.translucent ? 0.46 : 1)
            let batch = Batch(index: index, z: Float(z), height: Float(h), ink: SIMD4(layer.rgb, Float(alpha)))
            if alpha < 1 { transparent.append(batch) } else { opaque.append(batch) }
        }
    }
}

enum StackAngle { case orbit, top, front }

struct StackCamera {
    var yaw = 0.0, tilt = 0.0
    var zoom = 1.0
    var pan = SIMD2<Double>.zero

    mutating func preset(_ angle: StackAngle, size: SIMD2<Double>) {
        yaw = angle == .orbit ? (size.x < size.y ? 62 : 28) * .pi / 180 : 0
        tilt = switch angle {
        case .orbit: .pi * 0.205
        case .top: .pi / 2
        case .front: 0
        }
        fit()
    }

    mutating func fit() { zoom = 1; pan = .zero }

    mutating func zoom(by factor: Double, around point: SIMD2<Double>) {
        let next = min(4096, max(0.08, zoom * factor))
        pan = point - (point - pan) * (next / zoom)
        zoom = next
    }

    mutating func orbit(dx: Double, dy: Double) {
        yaw = (yaw + dx * 0.008).truncatingRemainder(dividingBy: 2 * .pi)
        tilt = max(-.pi / 2, min(.pi / 2, tilt + dy * 0.008))
    }
}

// Layout must match Camera in Layout3D.metal.
struct StackProjection {
    var right, up, eye, center, bounds, cut: SIMD4<Float>

    init(_ options: StackOptions, depth: Double, camera: StackCamera, size: CGSize) {
        let w = max(1, size.width), h = max(1, size.height)
        let (x, y) = (options.size.x, options.size.y)
        let a = sin(camera.yaw), b = cos(camera.yaw)
        let s = sin(camera.tilt), c = cos(camera.tilt)
        let wide = abs(b)*x + abs(a)*y, tall = abs(a*s)*x + abs(b*s)*y + c*depth
        let scale = camera.zoom * min(w*0.86/max(0.001, wide), h*0.82/max(0.001, tall))
        let sx = 2*scale/w, sy = 2*scale/h, sz = 0.57/max(1, depth)
        right = SIMD4<Float>(SIMD4<Double>(b*sx, a*sx, 0, 2*camera.pan.x/w))
        up = SIMD4<Float>(SIMD4<Double>(-a*s*sy, b*s*sy, c*sy, 2*camera.pan.y/h))
        eye = SIMD4<Float>(SIMD4<Double>(a*c*sz, -b*c*sz, s*sz, 0))
        center = SIMD4(Float(x/2), Float(y/2), Float(depth/2), 0)
        let interval = max(1, 45*options.span/scale)
        let base = pow(10, floor(log10(interval)))
        let step = base * (interval/base < 2 ? 1 : interval/base < 5 ? 2 : 5)
        bounds = SIMD4(Float(x), Float(y), Float(step/options.span), 0)
        let sign: Float = options.flip ? -1 : 1
        let i = options.axis == 2 ? 1 : 0
        let at = Float(Double(options.coordinate - options.window[i])/options.span)
        cut = options.axis == 0 ? SIMD4(0, 0, 1, 0)
            : SIMD4(i == 0 ? sign : 0, i == 1 ? sign : 0, at*sign, 1)
    }

    // Reproject just the requested screen pixel into a one-pixel ID target.
    mutating func pick(_ point: CGPoint, size: CGSize) {
        right *= Float(size.width)
        up *= Float(size.height)
        right.w += Float(size.width - 2*point.x)
        up.w += Float(size.height - 2*point.y)
    }
}

@MainActor
final class StackGPU {
    let device: MTLDevice
    let queue: MTLCommandQueue
    let samples: Int
    let pipeline, singleSample: MTLRenderPipelineState
    let depthState: MTLDepthStencilState
    static let unavailable = EngineError(message: "Metal is unavailable. Use Export 3D HTML to open this view elsewhere.")
    private static var cached: StackGPU?

    static func shared() throws -> StackGPU {
        if let cached { return cached }
        let gpu = try StackGPU(resources: Bundle.main.resourceURL!)
        cached = gpu
        return gpu
    }

    init(resources: URL) throws {
        guard let gpu = MTLCreateSystemDefaultDevice(), let commandQueue = gpu.makeCommandQueue() else {
            throw Self.unavailable
        }
        device = gpu
        queue = commandQueue
        let binary = resources.appendingPathComponent("Layout3D.metallib")
        let library: MTLLibrary
        if FileManager.default.fileExists(atPath: binary.path) {
            library = try gpu.makeLibrary(URL: binary)
        } else {
            let source = try String(contentsOf: resources.appendingPathComponent("Layout3D.metal"), encoding: .utf8)
            library = try gpu.makeLibrary(source: source, options: nil)
        }
        let descriptor = MTLRenderPipelineDescriptor()
        descriptor.vertexFunction = library.makeFunction(name: "stackVertex")
        descriptor.fragmentFunction = library.makeFunction(name: "stackFragment")
        let color = descriptor.colorAttachments[0]!
        color.pixelFormat = .bgra8Unorm
        color.isBlendingEnabled = true
        color.sourceRGBBlendFactor = .sourceAlpha
        color.destinationRGBBlendFactor = .oneMinusSourceAlpha
        color.sourceAlphaBlendFactor = .one
        color.destinationAlphaBlendFactor = .oneMinusSourceAlpha
        descriptor.depthAttachmentPixelFormat = .depth32Float
        singleSample = try gpu.makeRenderPipelineState(descriptor: descriptor)
        samples = gpu.supportsTextureSampleCount(4) ? 4 : 1
        descriptor.rasterSampleCount = samples
        pipeline = samples == 1 ? singleSample : try gpu.makeRenderPipelineState(descriptor: descriptor)
        let ds = MTLDepthStencilDescriptor()
        ds.depthCompareFunction = .lessEqual
        ds.isDepthWriteEnabled = true
        guard let state = gpu.makeDepthStencilState(descriptor: ds) else { throw Self.unavailable }
        depthState = state
    }
}

// Keep the small orientation indicator independent of SwiftUI's layer list.
// It repaints only after a rotation, even during continuous pan and zoom.
@MainActor
private final class StackCompass: NSView {
    var yaw = 0.0, tilt = 0.0

    override func hitTest(_ point: NSPoint) -> NSView? { nil }
    override func draw(_ dirtyRect: NSRect) {
        let a = sin(yaw), b = cos(yaw), s = sin(tilt), c = cos(tilt)
        let center = NSPoint(x: bounds.midX, y: bounds.midY)
        func axis(_ name: String, _ x: Double, _ y: Double, _ color: NSColor) {
            guard hypot(x, y) > 0.08 else { return }
            let end = NSPoint(x: center.x + x*26, y: center.y + y*26)
            let line = NSBezierPath()
            line.move(to: center)
            line.line(to: end)
            line.lineWidth = 1.6
            line.lineCapStyle = .round
            color.setStroke()
            line.stroke()
            let label = NSPoint(x: center.x + x*36 - 3.5, y: center.y + y*36 - 6)
            name.draw(at: label, withAttributes: [.font: NSFont.monospacedSystemFont(ofSize: 10, weight: .semibold),
                                                   .foregroundColor: color])
        }
        axis("X", b, -a*s, NSColor(srgbRed: 1, green: 0.60, blue: 0.48, alpha: 1))
        axis("Y", a, b*s, NSColor(srgbRed: 0.44, green: 0.88, blue: 0.74, alpha: 1))
        axis("Z", 0, c, NSColor(srgbRed: 0.60, green: 0.77, blue: 1, alpha: 1))
        NSColor.white.setFill()
        NSBezierPath(ovalIn: NSRect(x: center.x-2.5, y: center.y-2.5, width: 5, height: 5)).fill()
    }
}

@MainActor
final class MetalStack: MTKView {
    let gpu: StackGPU
    let geometry: MTLBuffer
    var options: StackOptions {
        didSet { placement = StackPlacement(options); needsDisplay = true }
    }
    private(set) var placement: StackPlacement
    private let compass = StackCompass()
    var camera = StackCamera() {
        didSet {
            needsDisplay = true
            if camera.yaw != oldValue.yaw || camera.tilt != oldValue.tilt {
                compass.yaw = camera.yaw
                compass.tilt = camera.tilt
                compass.needsDisplay = true
            }
        }
    }
    var onPick: ((Int?) -> Void)?
    var onToggle: ((String) -> Void)?
    private var dragging = false
    private var start = NSPoint.zero

    init(mesh: Mesh3D, gpu: StackGPU) throws {
        guard let data = mesh.bytes, let buffer = data.withUnsafeBytes({ raw in
            gpu.device.makeBuffer(bytes: raw.baseAddress!, length: raw.count, options: .storageModeShared)
        }) else { throw StackGPU.unavailable }
        self.gpu = gpu
        geometry = buffer
        options = StackOptions(mesh)
        placement = StackPlacement(options)
        super.init(frame: .zero, device: gpu.device)
        isPaused = true
        enableSetNeedsDisplay = true
        framebufferOnly = true
        colorPixelFormat = .bgra8Unorm
        depthStencilPixelFormat = .depth32Float
        sampleCount = gpu.samples
        clearColor = MTLClearColorMake(0.043, 0.073, 0.112, 1)
        compass.translatesAutoresizingMaskIntoConstraints = false
        addSubview(compass)
        NSLayoutConstraint.activate([
            compass.topAnchor.constraint(equalTo: topAnchor, constant: 5),
            compass.trailingAnchor.constraint(equalTo: trailingAnchor, constant: -5),
            compass.widthAnchor.constraint(equalToConstant: 92),
            compass.heightAnchor.constraint(equalToConstant: 92)
        ])
        camera.preset(.orbit, size: options.size)
        compass.yaw = camera.yaw
        compass.tilt = camera.tilt
        setAccessibilityLabel(localText("3D View"))
        setAccessibilityHelp(localText("Drag to rotate. Shift-drag to pan. Scroll to zoom. Click a layer to inspect it."))
    }

    required init(coder: NSCoder) { fatalError("Use init(mesh:gpu:)") }

    override func draw(_ dirtyRect: NSRect) {
        guard let pass = currentRenderPassDescriptor, let drawable = currentDrawable,
              let command = encode(pass: pass, size: bounds.size) else { return }
        command.present(drawable)
        command.commit()
    }

    // Screen, offscreen tests and point picking share exactly the same draw path.
    func encode(pass: MTLRenderPassDescriptor, size: CGSize, pick: CGPoint? = nil) -> MTLCommandBuffer? {
        guard let command = gpu.queue.makeCommandBuffer(),
              let encoder = command.makeRenderCommandEncoder(descriptor: pass) else { return nil }
        let msaa = pass.colorAttachments[0].texture?.sampleCount ?? 1
        encoder.setRenderPipelineState(msaa == 1 ? gpu.singleSample : gpu.pipeline)
        var lens = StackProjection(options, depth: placement.depth, camera: camera, size: size)
        if let pick { lens.pick(pick, size: size) }
        encoder.setVertexBytes(&lens, length: MemoryLayout<StackProjection>.stride, index: 1)
        encoder.setFragmentBytes(&lens, length: MemoryLayout<StackProjection>.stride, index: 1)
        encoder.setVertexBuffer(geometry, offset: 0, index: 0)
        struct Material {
            var ink: SIMD4<Float>
            var params: SIMD4<Float> = .zero
        }
        func draw(_ kind: Float, _ offset: Int, _ vertices: Int, _ instances: Int, _ value: Material) {
            var m = value
            m.params.z = kind
            encoder.setVertexBytes(&m, length: MemoryLayout<Material>.stride, index: 2)
            encoder.setFragmentBytes(&m, length: MemoryLayout<Material>.stride, index: 2)
            encoder.setVertexBufferOffset(offset, index: 0)
            encoder.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: vertices, instanceCount: instances)
        }
        if options.grid && pick == nil {
            draw(4, 0, 6, 1, Material(ink: .zero, params: SIMD4(-0.015, 0, 0, 0)))
        }
        encoder.setDepthStencilState(gpu.depthState)
        func batch(_ item: StackPlacement.Batch) {
            let layer = options.layers[item.index]
            let mesh = layer.source
            let id = pick == nil ? 0 : Float(item.index + 1)
            let m = Material(ink: item.ink, params: SIMD4(item.z, item.height, 0, id))
            if mesh.boxes > 0 {
                draw(0, layer.offset, 18, mesh.boxes, m)
            } else {
                draw(1, layer.offset, 3, mesh.caps, m)
                draw(2, layer.offset + mesh.caps*24, 6, mesh.edges, m)
                if lens.cut.w != 0 && lens.cut.x*lens.eye.x + lens.cut.y*lens.eye.y > 0 {
                    draw(3, layer.offset, 6, mesh.caps, m)
                }
            }
        }
        if camera.tilt >= 0 {
            placement.opaque.reversed().forEach(batch)
            placement.transparent.forEach(batch)
        } else {
            placement.opaque.forEach(batch)
            placement.transparent.reversed().forEach(batch)
        }
        encoder.endEncoding()
        return command
    }

    private var pickTarget: MTLTexture?
    private var pickSerial = 0

    func identify(at point: CGPoint) {
        let desc = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .bgra8Unorm, width: 1, height: 1, mipmapped: false)
        desc.usage = .renderTarget
        desc.storageMode = .shared
        guard let pixel = gpu.device.makeTexture(descriptor: desc) else { return }
        desc.pixelFormat = .depth32Float
        desc.storageMode = .private
        guard let depth = gpu.device.makeTexture(descriptor: desc) else { return }
        let pass = MTLRenderPassDescriptor()
        pass.colorAttachments[0].texture = pixel
        pass.colorAttachments[0].loadAction = .clear
        pass.colorAttachments[0].storeAction = .store
        pass.depthAttachment.texture = depth
        pass.depthAttachment.loadAction = .clear
        guard let command = encode(pass: pass, size: bounds.size, pick: point) else { return }
        pickTarget = pixel
        pickSerial += 1
        let serial = pickSerial
        command.addCompletedHandler { [weak self] _ in
            Task { @MainActor in
                guard let self, serial == self.pickSerial, let texture = self.pickTarget else { return }
                self.pickTarget = nil
                var value: UInt32 = 0
                texture.getBytes(&value, bytesPerRow: 4, from: MTLRegionMake2D(0, 0, 1, 1), mipmapLevel: 0)
                let index = Int((value >> 16 & 255) | (value & 0xff00)) - 1
                self.onPick?(self.options.layers.indices.contains(index) ? index : nil)
            }
        }
        command.commit()
    }

    override var acceptsFirstResponder: Bool { true }
    override func mouseDown(with event: NSEvent) {
        window?.makeFirstResponder(self)
        start = event.locationInWindow
        dragging = false
    }
    override func mouseDragged(with event: NSEvent) {
        let p = event.locationInWindow
        if !dragging && hypot(p.x - start.x, p.y - start.y) < 2 { return }
        dragging = true
        if event.modifierFlags.contains(.shift) { rightMouseDragged(with: event) }
        else { camera.orbit(dx: event.deltaX, dy: event.deltaY) }
    }
    override func mouseUp(with event: NSEvent) {
        if !dragging { identify(at: convert(event.locationInWindow, from: nil)) }
    }
    override func rightMouseDragged(with event: NSEvent) {
        camera.pan += SIMD2(event.deltaX, -event.deltaY)
    }
    override func otherMouseDragged(with event: NSEvent) { rightMouseDragged(with: event) }

    private func zoom(_ event: NSEvent, factor: Double) {
        let p = convert(event.locationInWindow, from: nil)
        camera.zoom(by: factor, around: SIMD2(p.x-bounds.midX, p.y-bounds.midY))
    }
    override func magnify(with event: NSEvent) { zoom(event, factor: max(0.05, 1+event.magnification)) }
    override func scrollWheel(with event: NSEvent) {
        zoom(event, factor: exp(event.scrollingDeltaY * (event.hasPreciseScrollingDeltas ? 0.009 : 0.13)))
    }
    override func keyDown(with event: NSEvent) {
        let key = event.charactersIgnoringModifiers?.lowercased() ?? ""
        switch key {
        case "f", "0": camera.fit()
        case "1": camera.preset(.orbit, size: options.size)
        case "2": camera.preset(.top, size: options.size)
        case "3": camera.preset(.front, size: options.size)
        case "=", "+": camera.zoom(by: 1.3, around: .zero)
        case "-": camera.zoom(by: 1/1.3, around: .zero)
        case "x", "g", "t": onToggle?(key)
        default: super.keyDown(with: event)
        }
    }
}
