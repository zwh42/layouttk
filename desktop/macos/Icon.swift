// Build-time art for the classic .icns bundle. Coordinates use a 1024-unit canvas.
import AppKit

func color(_ rgb: Int) -> NSColor {
    NSColor(srgbRed: CGFloat(rgb >> 16) / 255, green: CGFloat(rgb >> 8 & 255) / 255,
            blue: CGFloat(rgb & 255) / 255, alpha: 1)
}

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
    // A light ceramic tile with a fine rim at the system's optical margins.
    ctx.saveGState()
    ctx.setShadow(offset: CGSize(width: 0, height: -10), blur: 22,
                  color: color(0x291E46).withAlphaComponent(0.14).cgColor)
    NSColor.white.setFill()
    face.fill()
    ctx.restoreGState()
    color(0xE8E4F3).setStroke()
    face.lineWidth = pixels <= 32 ? 13 : 5
    face.stroke()

    // The launcher, GTK and WPF share the same top-down 100-unit mark.
    let factor: CGFloat = 824 * (pixels <= 32 ? 0.76 : 0.72) / 100
    ctx.scaleBy(x: factor, y: -factor)
    ctx.translateBy(x: -50, y: -50)
    ctx.setStrokeColor(color(0x6D3DE1).cgColor)
    ctx.setLineWidth(16)
    ctx.setLineCap(.butt)
    for radius: CGFloat in [38, 11] {
        ctx.move(to: CGPoint(x: 52 - radius, y: 6))
        ctx.addLine(to: CGPoint(x: 52 - radius, y: 48))
        ctx.addArc(center: CGPoint(x: 52, y: 48), radius: radius, startAngle: .pi,
                   endAngle: .pi / 2, clockwise: true)
        ctx.addLine(to: CGPoint(x: 94, y: 48 + radius))
        ctx.strokePath()
    }
    let dot: CGFloat = pixels <= 32 ? 16 : 15
    ctx.setFillColor(color(0x6D3DE1).cgColor)
    ctx.fillEllipse(in: CGRect(x: 78 - dot, y: 22 - dot, width: 2 * dot, height: 2 * dot))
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
