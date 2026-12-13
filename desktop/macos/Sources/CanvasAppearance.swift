import SwiftUI

enum CanvasAppearance: String {
    case system, light, dark

    var preferredScheme: ColorScheme? {
        switch self {
        case .system: nil
        case .light: .light
        case .dark: .dark
        }
    }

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
    let panel, secondary: NSColor
    var accent: NSColor { layers[0] }
    let layers: [NSColor]
    var fillOpacity: CGFloat { scheme == .dark ? 0.42 : 0.29 }

    func layer(_ index: Int) -> NSColor { layers[index % layers.count] }

    private static func rgb(_ code: Int) -> NSColor {
        NSColor(srgbRed: Double(code >> 16) / 255, green: Double(code >> 8 & 255) / 255,
                blue: Double(code & 255) / 255, alpha: 1)
    }

    static let dark = CanvasPalette(
        scheme: .dark, background: rgb(0x17141F), foreground: rgb(0xF6F4FC), grid: rgb(0x302B3C),
        measurement: rgb(0xFFB77F), difference: rgb(0xFF778C),
        panel: rgb(0x201D29), secondary: rgb(0xBFB8D1),
        layers: [
            0xB498FF, 0x76D5C6, 0xFFC37F, 0x88A8FF, 0xFD93AB, 0xA3CA88,
            0x82A0BE, 0xE2F29D, 0xDE97E9, 0x72D0C0, 0xFEA07A, 0x95C1FF
        ].map(rgb)
    )

    static let light = CanvasPalette(
        scheme: .light, background: rgb(0xFFFFFF), foreground: rgb(0x211D2B), grid: rgb(0xECEAF2),
        measurement: rgb(0x9C4713), difference: rgb(0xC11E47),
        panel: rgb(0xFAF9FC), secondary: rgb(0x655F73),
        layers: [
            0x6D3DE1, 0x00766C, 0x945214, 0x365ECC, 0xAC3562, 0x426B32,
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
