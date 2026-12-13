import SwiftUI

enum CanvasAppearance: String {
    case system, light, dark

    func palette(for system: ColorScheme) -> CanvasPalette {
        switch self {
        case .system: system == .dark ? .dark : .light
        case .light: .light
        case .dark: .dark
        }
    }
}

// Both palettes use the same layer ordering. Colors are resolved once per
// appearance, outside the draw loop, and shared by the canvas and sidebar.
struct CanvasPalette {
    let scheme: ColorScheme
    let background, foreground, grid, measurement, difference: NSColor
    let layers: [NSColor]
    var fillOpacity: CGFloat { scheme == .dark ? 0.42 : 0.29 }

    func layer(_ index: Int) -> NSColor { layers[index % layers.count] }

    private static func rgb(_ code: Int) -> NSColor {
        NSColor(srgbRed: Double(code >> 16) / 255, green: Double(code >> 8 & 255) / 255,
                blue: Double(code & 255) / 255, alpha: 1)
    }

    static let dark = CanvasPalette(
        scheme: .dark, background: rgb(0x0C1420), foreground: rgb(0xF4F8FF), grid: rgb(0x29374A),
        measurement: rgb(0xFFD457), difference: rgb(0xFF646F),
        layers: [
            0x59DDFD, 0xB199FF, 0xFFCB70, 0x59E2AC, 0xFF8789, 0x81A6FF,
            0x82A0BE, 0xE2F29D, 0xDE97E9, 0x72D0C0, 0xFEA07A, 0x95C1FF
        ].map(rgb)
    )

    static let light = CanvasPalette(
        scheme: .light, background: rgb(0xF7F9FC), foreground: rgb(0x101D36), grid: rgb(0xCED9E6),
        measurement: rgb(0xA34700), difference: rgb(0xBE173B),
        layers: [
            0x244EE5, 0x6339AA, 0x845006, 0x006858, 0xB12543, 0x225D86,
            0x405E77, 0x4B6406, 0x922880, 0x006775, 0xA04012, 0x374C91
        ].map(rgb)
    )
}

struct CanvasAppearanceMenu: View {
    @Binding var appearance: CanvasAppearance
    var body: some View {
        Menu("Canvas Appearance", systemImage: "circle.lefthalf.filled") {
            Picker("Canvas Appearance", selection: $appearance) {
                Label("Follow System", systemImage: "display").tag(CanvasAppearance.system)
                Label("Light", systemImage: "sun.max").tag(CanvasAppearance.light)
                Label("Dark", systemImage: "moon").tag(CanvasAppearance.dark)
            }.pickerStyle(.inline).labelsHidden()
        }
    }
}
