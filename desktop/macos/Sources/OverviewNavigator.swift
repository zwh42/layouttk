import SwiftUI

/// A small north-up projection of the definition. The overview and the main
/// canvas have opposite Y directions. Subtract integer origins before scaling.
struct OverviewProjection {
    static let size = CGSize(width: 160, height: 100)
    private let bounds: [Int]
    private let map: Viewport

    init(_ bounds: [Int]) {
        self.bounds = bounds
        var map = Viewport(size: Self.size)
        map.fit(bounds, padding: 0.065)
        self.map = map
    }

    func screen(_ point: [Int]) -> CGPoint {
        let p = map.screen(point)
        return CGPoint(x: p.x, y: Self.size.height - p.y)
    }

    func coordinates(at point: CGPoint) -> [Int] {
        let p = map.world(CGPoint(x: point.x, y: Self.size.height - point.y))
        return [max(bounds[0], min(bounds[2], p[0])), max(bounds[1], min(bounds[3], p[1]))]
    }

    var extent: CGRect {
        let low = screen(bounds), high = screen([bounds[2], bounds[3]])
        return CGRect(x: low.x, y: high.y, width: high.x - low.x, height: low.y - high.y)
    }

    // Use the visible area, excluding the overscan margin in the engine request.
    func window(_ camera: Viewport) -> CGRect {
        let x = Viewport.offset(camera.anchor[0], map.anchor[0]) + camera.center.x - map.center.x
        let y = Viewport.offset(camera.anchor[1], map.anchor[1]) + camera.center.y - map.center.y
        let scale = camera.dbuPerPoint / map.dbuPerPoint
        let width = camera.size.width * scale, height = camera.size.height * scale
        return CGRect(x: Self.size.width / 2 + x / map.dbuPerPoint - width / 2,
                      y: Self.size.height / 2 - y / map.dbuPerPoint - height / 2,
                      width: width, height: height)
    }

    func indicator(_ window: CGRect) -> CGRect {
        let canvas = CGRect(origin: .zero, size: Self.size)
        let clipped = window.intersection(canvas)
        // Keep a visible locator at extreme magnifications and off the die.
        let w = max(5, clipped.width), h = max(5, clipped.height)
        let center = clipped.isNull ? window : clipped
        return CGRect(x: min(canvas.width - w, max(0, center.midX - w / 2)),
                      y: min(canvas.height - h, max(0, center.midY - h / 2)), width: w, height: h)
    }
}

private struct OverviewKey: Equatable {
    let document: Int
    let revision: UInt64
    let cell: String
    let visible: Set<[Int]>
}

private struct OverviewPaths {
    let key: OverviewKey
    let partial: Bool
    let layers: [Int: Path]

    init(key: OverviewKey, frame: Frame?, projection: OverviewProjection, order: [[Int]: Int]) {
        self.key = key
        var paths = [Int: Path]()
        var remaining = 40_000
        var truncated = frame?.truncated ?? false
        for item in frame?.items ?? [] where item.kind != "text" && item.points.count > 1 {
            guard remaining >= item.points.count else { truncated = true; break }
            remaining -= item.points.count
            if item.kind == "proxy" { truncated = true }
            let index = order[item.layer] ?? 0
            paths[index, default: Path()].addLines(item.points.map(projection.screen))
            paths[index]?.closeSubpath()
        }
        self.layers = paths
        self.partial = truncated
    }
}

/// Only a document, layer or revision change requires another engine query.
/// During pan and zoom the locator moves over the cached vector preview.
struct OverviewNavigator: View {
    let model: Workspace
    let palette: CanvasPalette
    @State private var cache: OverviewPaths?

    var body: some View {
        let camera = model.viewport
        if let bounds = model.cells[model.cell]?.bounds, let revision = model.metadata?.revision,
           camera.size.width >= 430, camera.size.height >= 300,
           model.tool == .inspect || model.tool == .pan {
            let map = OverviewProjection(bounds)
            let window = map.window(camera)
            if !window.contains(map.extent) {
                let key = OverviewKey(document: model.documentID, revision: revision, cell: model.cell, visible: model.visible)
                let preview = cache?.key == key ? cache : nil
                navigator(map, window, preview)
                    .task(id: key) {
                        guard cache?.key != key else { return }
                        let frame = try? await model.overviewFrame()
                        guard !Task.isCancelled else { return }
                        cache = OverviewPaths(key: key, frame: frame, projection: map, order: model.layerOrder)
                    }
            }
        }
    }

    private func navigator(_ map: OverviewProjection, _ window: CGRect, _ preview: OverviewPaths?) -> some View {
        let accent = Color(nsColor: palette.accent)
        let ink = Color(nsColor: palette.foreground)
        let background = Color(nsColor: palette.background)
        let size = OverviewProjection.size
        return VStack(spacing: 0) {
            HStack(spacing: 4) {
                if preview?.partial == true { Text("Partial overview") }
                else if preview?.layers.isEmpty == true { Text("Cell bounds only") }
                else { Text("Overview") }
                Spacer(minLength: 0)
                Button { model.fit() } label: {
                    Image(systemName: "arrow.up.left.and.arrow.down.right").frame(width: 24, height: 24)
                }.buttonStyle(.plain).help("Fit Cell").accessibilityLabel("Fit Cell")
            }
            .font(.caption.weight(.medium)).foregroundStyle(ink.opacity(0.82))
            .padding(.leading, 6).padding(.trailing, 1)
            Canvas { context, _ in
                context.stroke(Path(map.extent), with: .color(ink.opacity(0.28)), lineWidth: 1)
                if let preview {
                    for index in preview.layers.keys.sorted(by: >) {
                        guard let path = preview.layers[index] else { continue }
                        let color = Color(nsColor: palette.layer(index))
                        context.fill(path, with: .color(color.opacity(0.15)))
                        context.stroke(path, with: .color(color.opacity(0.72)), lineWidth: 0.7)
                    }
                }
                let focus = Path(map.indicator(window))
                context.fill(focus, with: .color(accent.opacity(0.12)))
                context.stroke(focus, with: .color(background), lineWidth: 3)
                context.stroke(focus, with: .color(accent), lineWidth: 1.5)
            }
            .frame(width: size.width, height: size.height)
            .contentShape(Rectangle())
            .gesture(DragGesture(minimumDistance: 0).onChanged { gesture in
                guard model.ready else { return }
                model.center(on: map.coordinates(at: gesture.location))
            })
            .accessibilityElement().accessibilityLabel("Overview")
            .accessibilityHint("Drag to navigate the cell")
            .help("Drag to navigate the cell")
        }
        .frame(width: size.width).padding(5)
        .background(background.opacity(0.96), in: RoundedRectangle(cornerRadius: 11))
        .overlay { RoundedRectangle(cornerRadius: 11).strokeBorder(ink.opacity(0.14)) }
        .shadow(color: .black.opacity(0.07), radius: 5, y: 2)
        .padding(12)
    }
}
