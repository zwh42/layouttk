import MetalKit

/// Invoked by desktop/bench_3d.py. Time the production pipeline, excluding
/// presentation, windowing, shader compilation, initial upload and warmup.
@main struct StackBenchmark {
    @MainActor static func main() async throws {
        _ = NSApplication.shared
        let args = CommandLine.arguments.map { URL(fileURLWithPath: $0) }
        let engine = try Engine(binary: args[1])
        let gpu = try StackGPU(resources: args[2])
        for file in args.dropFirst(3) {
            let info = try await engine.open(file)
            let name = info.topCells[0]
            let window = info.cells.first(where: { $0.name == name })!.bounds!
            let mesh = try await engine.mesh3D(cell: name, window: window, layers: info.layers.map(\.id))
            try measure(mesh, gpu: gpu)
        }
    }

    @MainActor static func measure(_ mesh: Mesh3D, gpu: StackGPU) throws {
        let width = 1600, height = 1000
        let size = CGSize(width: width, height: height)
        let renderer = try MetalStack(mesh: mesh, gpu: gpu)
        func target(_ format: MTLPixelFormat, samples: Int) throws -> MTLTexture {
            let desc = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: format, width: width,
                                                                 height: height, mipmapped: false)
            desc.storageMode = .private
            desc.usage = .renderTarget
            desc.textureType = samples > 1 ? .type2DMultisample : .type2D
            desc.sampleCount = samples
            guard let texture = gpu.device.makeTexture(descriptor: desc) else { throw StackGPU.unavailable }
            return texture
        }
        let pass = MTLRenderPassDescriptor()
        let color = pass.colorAttachments[0]!
        color.texture = try target(.bgra8Unorm, samples: gpu.samples)
        if gpu.samples > 1 { color.resolveTexture = try target(.bgra8Unorm, samples: 1) }
        color.loadAction = .clear
        color.clearColor = renderer.clearColor
        color.storeAction = gpu.samples == 1 ? .store : .multisampleResolve
        pass.depthAttachment.texture = try target(.depth32Float, samples: gpu.samples)
        pass.depthAttachment.loadAction = .clear
        var times: [Double] = []
        for frame in 0..<68 {
            guard let buffer = renderer.encode(pass: pass, size: size) else { throw StackGPU.unavailable }
            buffer.commit()
            buffer.waitUntilCompleted()
            if let error = buffer.error { throw error }
            if frame >= 8 { times.append((buffer.gpuEndTime-buffer.gpuStartTime)*1000) }
            renderer.camera.orbit(dx: 7, dy: 0)
        }
        times.sort()
        let result: [String: Any] = ["gpu": gpu.device.name, "cell": mesh.cell, "shapes": mesh.shapes,
                                     "width": width, "height": height, "msaa": gpu.samples,
                                     "frames": times.count, "gpu_median_ms": (times[29]+times[30])/2,
                                     "gpu_p95_ms": times[56]]
        let json = try JSONSerialization.data(withJSONObject: result, options: [.sortedKeys])
        print(String(decoding: json, as: UTF8.self))
    }
}
