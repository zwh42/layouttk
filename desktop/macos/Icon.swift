// Build-time art for the classic .icns bundle. Coordinates use a 1024-unit canvas.
import AppKit

let artwork = NSImage(contentsOfFile: "brand/app.jpg")!

func render(_ pixels: Int) -> Data {
    let image = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: pixels, pixelsHigh: pixels,
                                 bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                                 colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 32)!
    NSGraphicsContext.saveGraphicsState()
    defer { NSGraphicsContext.restoreGraphicsState() }
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: image)
    let ctx = NSGraphicsContext.current!.cgContext
    let scale = CGFloat(pixels) / 1024
    ctx.scaleBy(x: scale, y: scale)
    ctx.translateBy(x: 512, y: 512)

    // Four continuous corners, leaving the system icon grid's optical margins.
    let face = NSBezierPath()
    face.move(to: CGPoint(x: -128, y: 412))
    for _ in 0..<4 {
        face.line(to: CGPoint(x: 128, y: 412))
        face.curve(to: CGPoint(x: 354, y: 354), controlPoint1: CGPoint(x: 258, y: 412),
                   controlPoint2: CGPoint(x: 299, y: 409))
        face.curve(to: CGPoint(x: 412, y: 128), controlPoint1: CGPoint(x: 409, y: 299),
                   controlPoint2: CGPoint(x: 412, y: 258))
        face.transform(using: AffineTransform(rotationByDegrees: 90))
    }
    face.close()
    face.addClip()
    NSGraphicsContext.current!.imageInterpolation = .high
    artwork.draw(in: face.bounds)
    return image.representation(using: .png, properties: [:])!
}

let folder = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
for side in [16, 32, 128, 256, 512] {
    for scale in [1, 2] {
        let name = "icon_\(side)x\(side)" + (scale == 2 ? "@2x" : "") + ".png"
        try render(side * scale).write(to: folder.appendingPathComponent(name))
    }
}
