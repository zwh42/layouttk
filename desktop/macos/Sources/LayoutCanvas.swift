import AppKit
import SwiftUI

enum Ink {
    static let background = NSColor(srgbRed: 0.046, green: 0.078, blue: 0.124, alpha: 1)
    static let palette: [NSColor] = [
        0x55D9F6, 0xB199FF, 0xFFCB70, 0x59E2AC, 0xFF8789, 0x81A6FF,
        0x82A0BE, 0xE2F29D, 0xDE97E9, 0x72D0C0, 0xFEA07A, 0x95C1FF
    ].map { (code: Int) in
        NSColor(srgbRed: Double(code >> 16) / 255, green: Double(code >> 8 & 255) / 255,
                blue: Double(code & 255) / 255, alpha: 1)
    }
    static func layer(_ index: Int) -> NSColor { palette[index % palette.count] }
}

struct LayoutCanvas: NSViewRepresentable {
    let workspace: Workspace
    func makeNSView(context: Context) -> DrawingView { DrawingView(workspace) }
    func updateNSView(_ view: DrawingView, context: Context) {
        // Only invalidate the drawing when its inputs change, never on passive hover.
        view.refresh(version: workspace.frameVersion, viewport: workspace.viewport,
                     visible: workspace.visible, labels: workspace.labels, grid: workspace.grid,
                     tool: workspace.tool, measurement: workspace.measurement,
                     selection: workspace.selection, highlight: workspace.highlight, cell: workspace.cell)
    }
}

@MainActor
final class DrawingView: NSView {
    private let model: Workspace
    private var tracking: NSTrackingArea?
    private var down: CGPoint?
    private var previous = CGPoint.zero
    private var moved = false
    private var continuingMeasure = false
    private var lastSize = CGSize.zero
    private var labels: [(CGRect, DrawItem)] = []
    private var outlines: [(CGPath, DrawItem)] = []
    private var lastVersion = -1
    private var anchor = [Int]()

    init(_ model: Workspace) {
        self.model = model
        super.init(frame: .zero)
        setAccessibilityElement(true)
        setAccessibilityRole(.image)
        setAccessibilityHelp(String(localized: "Drag to pan. Scroll or pinch to zoom. Choose Measure to mark two points."))
        registerForDraggedTypes([.fileURL])
    }

    required init?(coder: NSCoder) { nil }
    override var acceptsFirstResponder: Bool { true }
    override var isOpaque: Bool { true }

    func refresh(version: Int, viewport: Viewport, visible: Set<[Int]>, labels: Bool,
                 grid: Bool, tool: Tool, measurement: Measurement?, selection: DrawItem?,
                 highlight: [Int]?, cell: String) {
        if version != lastVersion || anchor != viewport.anchor {
            lastVersion = version
            anchor = viewport.anchor
            let order = model.layerOrder
            outlines = model.scene.items.compactMap { item -> (CGPath, DrawItem)? in
                guard item.kind != "text", item.points.count >= 2 else { return nil }
                let path = CGMutablePath()
                path.addLines(between: item.points.map {
                    CGPoint(x: Viewport.offset($0[0], anchor[0]), y: Viewport.offset($0[1], anchor[1]))
                })
                path.closeSubpath()
                return (path, item)
            }.sorted { (order[$0.1.layer] ?? 0) > (order[$1.1.layer] ?? 0) }
        }
        setAccessibilityLabel(String(localized: "\(cell) · \(visible.count) visible layers · \(model.scene.items.count) objects"))
        window?.invalidateCursorRects(for: self)
        needsDisplay = true
    }

    override func layout() {
        super.layout()
        guard bounds.size != lastSize else { return }
        lastSize = bounds.size
        DispatchQueue.main.async { [weak self] in
            guard let self else { return }
            self.model.resize(self.bounds.size)
        }
    }

    override func updateTrackingAreas() {
        super.updateTrackingAreas()
        if let tracking { removeTrackingArea(tracking) }
        let area = NSTrackingArea(rect: .zero, options: [.mouseMoved, .mouseEnteredAndExited,
            .activeInKeyWindow, .inVisibleRect], owner: self)
        addTrackingArea(area)
        tracking = area
    }

    override func resetCursorRects() {
        addCursorRect(bounds, cursor: model.tool == .measure ? .crosshair : .arrow)
    }

    private func point(_ event: NSEvent) -> CGPoint { convert(event.locationInWindow, from: nil) }
    override func mouseExited(with event: NSEvent) { model.cursor = nil }

    override func mouseMoved(with event: NSEvent) {
        let coordinate = model.viewport.world(point(event))
        model.cursor = coordinate
        if model.marking { model.mark(coordinate, lockAxis: event.modifierFlags.contains(.shift)) }
    }

    override func mouseDown(with event: NSEvent) {
        window?.makeFirstResponder(self)
        let p = point(event)
        previous = p
        down = p
        moved = false
        continuingMeasure = model.marking
        if model.tool == .measure && !continuingMeasure { model.mark(model.viewport.world(p)) }
    }

    override func mouseDragged(with event: NSEvent) {
        guard let down else { return }
        let p = point(event)
        moved = moved || hypot(p.x - down.x, p.y - down.y) > 2
        if model.tool == .measure {
            mouseMoved(with: event)
        } else if moved {
            NSCursor.closedHand.set()
            model.pan(p.x - previous.x, p.y - previous.y)
            previous = p
        }
    }

    override func mouseUp(with event: NSEvent) {
        defer { down = nil }
        let p = point(event)
        if model.tool == .measure {
            if moved || continuingMeasure {
                model.mark(model.viewport.world(p), lockAxis: event.modifierFlags.contains(.shift), finish: true)
            }
        } else if !moved {
            if event.clickCount == 2 { model.zoom(2, at: p) }
            else { pick(p) }
        } else { NSCursor.arrow.set() }
    }

    override func magnify(with event: NSEvent) { model.zoom(1 + event.magnification, at: point(event)) }
    override func scrollWheel(with event: NSEvent) {
        if event.hasPreciseScrollingDeltas && !event.modifierFlags.contains(.command) {
            model.pan(event.scrollingDeltaX, -event.scrollingDeltaY)
        } else {
            let delta = event.scrollingDeltaY * (event.hasPreciseScrollingDeltas ? 0.008 : 0.14)
            model.zoom(exp(min(1.5, max(-1.5, delta))), at: point(event))
        }
    }

    override func keyDown(with event: NSEvent) {
        switch event.keyCode {
        case 36, 76:
            let center = CGPoint(x: bounds.midX, y: bounds.midY)
            if model.tool == .inspect { pick(center) }
            else { model.mark(model.viewport.world(center), lockAxis: event.modifierFlags.contains(.shift), finish: true) }
        case 53: model.clearSelection()
        case 123: model.pan(48, 0)
        case 124: model.pan(-48, 0)
        case 125: model.pan(0, 48)
        case 126: model.pan(0, -48)
        default: super.keyDown(with: event)
        }
    }

    override func draggingEntered(_ sender: NSDraggingInfo) -> NSDragOperation { .copy }
    override func performDragOperation(_ sender: NSDraggingInfo) -> Bool {
        guard let url = NSURL(from: sender.draggingPasteboard) as URL?, url.isFileURL else { return false }
        model.open(url)
        return true
    }

    private var worldToScreen: CGAffineTransform {
        let v = model.viewport
        return CGAffineTransform(translationX: bounds.midX, y: bounds.midY)
            .scaledBy(x: 1 / v.dbuPerPoint, y: 1 / v.dbuPerPoint)
            .translatedBy(x: -v.center.x, y: -v.center.y)
    }

    private func pick(_ p: CGPoint) {
        model.highlight = nil
        let target = p.applying(worldToScreen.inverted())
        let radius = model.viewport.dbuPerPoint * 3
        model.selection = labels.last(where: { $0.0.contains(p) })?.1 ?? outlines.reversed().first { path, item in
            guard model.visible.contains(item.layer),
                  path.boundingBox.insetBy(dx: -radius, dy: -radius).contains(target) else { return false }
            return path.contains(target, using: .evenOdd)
                || path.copy(strokingWithWidth: radius * 2, lineCap: .round, lineJoin: .round, miterLimit: 1).contains(target)
        }?.1
        if model.selection != nil { model.inspector = true }
    }

    override func draw(_ dirtyRect: NSRect) {
        guard let context = NSGraphicsContext.current?.cgContext else { return }
        context.setFillColor(Ink.background.cgColor)
        context.fill(bounds)
        if model.grid { drawGrid(context) }
        let v = model.viewport, visible = model.visible, order = model.layerOrder
        let selection = model.selection
        // Keep large die/floorplan fills stable when opening an inspector or zooming.
        let die = model.cells[model.cell]?.bounds
        let largeWidth = die.map { Viewport.offset($0[2], $0[0]) * 0.65 } ?? .infinity
        let largeHeight = die.map { Viewport.offset($0[3], $0[1]) * 0.65 } ?? .infinity
        context.saveGState()
        context.concatenate(worldToScreen)
        context.setLineJoin(.round)
        for (outline, item) in outlines where visible.contains(item.layer) {
            let selected = selection?.element == item.element && selection?.path == item.path && selection?.cell == item.cell
            let color = selected ? NSColor.white : Ink.layer(order[item.layer] ?? 0)
            let box = outline.boundingBox
            let spansCell = box.width > largeWidth && box.height > largeHeight
            let proxy = item.kind == "proxy"
            context.setLineWidth(v.dbuPerPoint * (selected ? 2.1 : 0.85))
            context.setStrokeColor(color.withAlphaComponent(selected ? 1 : 0.87).cgColor)
            let alpha: CGFloat = selected ? 0.42 : proxy || spansCell ? 0.06 : 0.42
            context.setFillColor(color.withAlphaComponent(alpha).cgColor)
            if proxy { context.setLineDash(phase: 0, lengths: [5 * v.dbuPerPoint, 4 * v.dbuPerPoint]) }
            context.addPath(outline)
            context.drawPath(using: .eoFillStroke)
            if proxy { context.setLineDash(phase: 0, lengths: []) }
        }
        context.restoreGState()
        drawLabels()
        if let box = model.highlight {
            let a = v.screen([box[0], box[1]]), b = v.screen([box[2], box[3]])
            let rect = CGRect(x: a.x, y: a.y, width: b.x - a.x, height: b.y - a.y)
                .insetBy(dx: -4, dy: -4)
            context.saveGState()
            context.setStrokeColor(Ink.background.cgColor)
            context.setLineWidth(4)
            context.stroke(rect)
            context.setStrokeColor(NSColor(srgbRed: 1, green: 0.36, blue: 0.39, alpha: 1).cgColor)
            context.setLineWidth(2)
            context.setLineDash(phase: 0, lengths: [5, 3])
            context.stroke(rect)
            context.restoreGState()
        }
        if let line = model.measurement { drawMeasurement(context, line) }
        drawScale(context)
    }

    private func drawGrid(_ ctx: CGContext) {
        let v = model.viewport
        let step = Viewport.step(for: v.dbuPerPoint * 100) / v.dbuPerPoint
        let origin = v.screen([0, 0])
        ctx.setLineWidth(0.6)
        ctx.setStrokeColor(NSColor.white.withAlphaComponent(0.09).cgColor)
        for x in stride(from: origin.x.truncatingRemainder(dividingBy: step), through: bounds.width, by: step) {
            ctx.move(to: CGPoint(x: x, y: 0)); ctx.addLine(to: CGPoint(x: x, y: bounds.height))
        }
        for y in stride(from: origin.y.truncatingRemainder(dividingBy: step), through: bounds.height, by: step) {
            ctx.move(to: CGPoint(x: 0, y: y)); ctx.addLine(to: CGPoint(x: bounds.width, y: y))
        }
        ctx.strokePath()
    }

    private func drawLabels() {
        labels.removeAll(keepingCapacity: true)
        guard model.labels else { return }
        let limit = model.viewport.dbuPerPoint * model.dbuNm > 150 ? 14 : 36
        for item in model.scene.items where item.kind == "text" && model.visible.contains(item.layer) {
            guard let position = item.points.first, let text = item.text, !text.isEmpty else { continue }
            let point = model.viewport.screen(position)
            guard bounds.contains(point) else { continue }
            let displayed = text.count > limit ? String(text.prefix(limit - 1)) + "…" : text
            let attrs: [NSAttributedString.Key: Any] = [
                .font: NSFont.monospacedSystemFont(ofSize: 11, weight: .medium),
                .foregroundColor: Ink.layer(model.layerOrder[item.layer] ?? 0),
                .backgroundColor: Ink.background.withAlphaComponent(0.87)
            ]
            let frame = CGRect(origin: point, size: displayed.size(withAttributes: attrs))
            if labels.count >= 300 { break }
            guard !labels.contains(where: { $0.0.intersects(frame.insetBy(dx: -4, dy: -3)) }) else { continue }
            displayed.draw(at: point, withAttributes: attrs)
            labels.append((frame, item))
        }
    }

    private func drawMeasurement(_ ctx: CGContext, _ line: Measurement) {
        let a = model.viewport.screen(line.start), b = model.viewport.screen(line.end)
        let color = NSColor(srgbRed: 1, green: 0.83, blue: 0.34, alpha: 1)
        ctx.setStrokeColor(color.cgColor); ctx.setFillColor(color.cgColor)
        ctx.setLineWidth(1.6); ctx.move(to: a); ctx.addLine(to: b); ctx.strokePath()
        for p in [a, b] { ctx.fillEllipse(in: CGRect(x: p.x - 3, y: p.y - 3, width: 6, height: 6)) }
        let label = distanceString(line.length * model.dbuNm)
        let attrs: [NSAttributedString.Key: Any] = [.foregroundColor: Ink.background,
            .font: NSFont.monospacedDigitSystemFont(ofSize: 12, weight: .semibold)]
        let size = label.size(withAttributes: attrs)
        let point = CGPoint(x: (a.x + b.x - size.width) / 2, y: (a.y + b.y) / 2 + 12)
        let box = CGRect(origin: point, size: size).insetBy(dx: -8, dy: -4)
        ctx.addPath(CGPath(roundedRect: box, cornerWidth: 6, cornerHeight: 6, transform: nil))
        ctx.fillPath()
        label.draw(at: point, withAttributes: attrs)
    }

    private func drawScale(_ ctx: CGContext) {
        let dbu = Viewport.step(for: model.viewport.dbuPerPoint * 120)
        let right = 22 + dbu / model.viewport.dbuPerPoint
        ctx.setStrokeColor(NSColor.white.withAlphaComponent(0.86).cgColor)
        ctx.setLineWidth(1.3)
        ctx.addLines(between: [CGPoint(x: 22, y: 24), CGPoint(x: 22, y: 18),
                               CGPoint(x: right, y: 18), CGPoint(x: right, y: 24)])
        ctx.strokePath()
        distanceString(dbu * model.dbuNm).draw(at: CGPoint(x: 22, y: 27), withAttributes: [
            .foregroundColor: NSColor.white, .font: NSFont.monospacedDigitSystemFont(ofSize: 11, weight: .medium),
            .backgroundColor: Ink.background.withAlphaComponent(0.85)])
    }
}
