import AppKit
import SwiftUI

struct LayoutCanvas: NSViewRepresentable {
    let workspace: Workspace
    let palette: CanvasPalette
    func makeNSView(context: Context) -> DrawingView { DrawingView(workspace) }
    func updateNSView(_ view: DrawingView, context: Context) {
        // Observe the whole ordered set, including additions after the second pick.
        _ = workspace.selectedItems
        _ = workspace.marquee
        _ = workspace.handles
        _ = workspace.snapTarget
        // Only invalidate the drawing when its inputs change, never on passive hover.
        view.refresh(palette: palette, version: workspace.frameVersion, viewport: workspace.viewport,
                     visible: workspace.visible, labels: workspace.labels, grid: workspace.grid,
                     tool: workspace.tool, measurement: workspace.measurement,
                     selection: workspace.selection, secondary: workspace.secondary,
                     draft: workspace.draft, cursor: workspace.draftCursor,
                     width: workspace.pathWidth, step: workspace.snapStep,
                     highlight: workspace.highlight, cell: workspace.cell)
    }
}

@MainActor
final class DrawingView: NSView {
    let model: Workspace
    private(set) var palette = CanvasPalette.light
    var snapIndex = SnapIndex()
    private var handleGesture = false
    private var tracking: NSTrackingArea?
    private var down: CGPoint?

    // Hold a gesture against the original definition and camera. No edit is
    // dispatched until mouse-up, and a changed selection invalidates it.
    private struct MoveGesture {
        let cell: String
        let elements: [Int]
        let view: Viewport
        let start: [Int]
        var delta: [Int]?
    }
    private var moveGesture: MoveGesture?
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
        clipsToBounds = true
        setAccessibilityElement(true)
        setAccessibilityRole(.image)
        setAccessibilityHelp(String(localized: "Drag to pan. Scroll or pinch to zoom. Choose Measure to mark two points."))
        registerForDraggedTypes([.fileURL])
    }

    required init?(coder: NSCoder) { nil }
    override var acceptsFirstResponder: Bool { true }
    override var isOpaque: Bool { true }

    func refresh(palette: CanvasPalette, version: Int, viewport: Viewport, visible: Set<[Int]>, labels: Bool,
                 grid: Bool, tool: Tool, measurement: Measurement?, selection: DrawItem?,
                 secondary: DrawItem?, draft: [[Int]], cursor: [Int]?, width: Int, step: Int,
                 highlight: [Int]?, cell: String) {
        self.palette = palette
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
        let cursor: NSCursor = switch model.tool {
        case .inspect: model.handles != nil ? .crosshair : .arrow
        case .pan: .openHand
        default: .crosshair
        }
        addCursorRect(bounds, cursor: cursor)
    }

    private func point(_ event: NSEvent) -> CGPoint { convert(event.locationInWindow, from: nil) }
    override func mouseExited(with event: NSEvent) {
        model.cursor = nil
        model.hoveredHandle = nil
        model.snapTarget = nil
        needsDisplay = true
    }

    override func flagsChanged(with event: NSEvent) {
        if model.tool.draws || model.draggingHandle { mouseMoved(with: event) }
        else { super.flagsChanged(with: event) }
    }

    override func mouseMoved(with event: NSEvent) {
        let p = point(event)
        let coordinate = model.viewport.world(p)
        if model.draggingHandle {
            let target = drawingPoint(p, flags: event.modifierFlags)
            model.handlePreview = target
            model.cursor = target
            needsDisplay = true
            return
        }
        if model.handles != nil {
            let hit = handle(at: p)
            if model.hoveredHandle != hit { model.hoveredHandle = hit; needsDisplay = true }
        }
        model.cursor = model.tool.draws ? drawingPoint(p, flags: event.modifierFlags) : coordinate
        if !model.draft.isEmpty { model.draftCursor = model.cursor }
        if model.marking { model.mark(coordinate, lockAxis: event.modifierFlags.contains(.shift)) }
    }

    override func mouseDown(with event: NSEvent) {
        window?.makeFirstResponder(self)
        guard model.ready else { return }
        let p = point(event)
        previous = p
        down = p
        moved = false
        moveGesture = nil
        handleGesture = model.handles != nil
        if handleGesture {
            let hit = handle(at: p)
            model.focusedHandle = hit
            model.hoveredHandle = hit
            model.draggingHandle = hit != nil
            model.handlePreview = nil
            needsDisplay = true
            return
        }
        if model.tool == .inspect, !event.modifierFlags.contains(.shift), !model.editableElements.isEmpty,
           let hit = hitTestItem(p, pairing: false), hit.editable == true,
           hit.cell == model.cell, model.editableElements.contains(hit.element) {
            moveGesture = MoveGesture(cell: model.cell, elements: model.editableElements,
                                      view: model.viewport, start: model.viewport.world(p))
        }
        continuingMeasure = model.marking
        if model.tool == .marquee {
            model.marquee = [model.viewport.world(p), model.viewport.world(p)]
            needsDisplay = true
        }
        if model.tool == .measure && !continuingMeasure { model.mark(model.viewport.world(p)) }
        if model.tool.draws {
            let vertex = drawingPoint(p, flags: event.modifierFlags)
            model.cursor = vertex
            model.draftCursor = vertex
            if model.tool == .rectangle {
                model.draft = [vertex]
            } else if event.clickCount > 1 {
                // The first click has already added the final vertex. Ignore
                // small pointer drift during the second click.
                model.finishDrawing()
            } else if model.draft.last != vertex {
                model.draft.append(vertex)
            }
        }
    }

    private func updateMove(_ event: NSEvent) {
        guard let move = moveGesture else { return }
        needsDisplay = true
        guard move.cell == model.cell, move.elements == model.editableElements,
              move.view == model.viewport, !event.modifierFlags.contains(.shift) else {
            cancelMove()
            return
        }
        previous = point(event)
        let end = move.view.world(previous)
        let (dx, overflowX) = end[0].subtractingReportingOverflow(move.start[0])
        let (dy, overflowY) = end[1].subtractingReportingOverflow(move.start[1])
        moveGesture?.delta = overflowX || overflowY ? nil : model.snapped([dx, dy])
        model.cursor = end
    }

    private func cancelMove() {
        moveGesture = nil
        down = nil
        needsDisplay = true
        NSCursor.arrow.set()
    }

    override func mouseDragged(with event: NSEvent) {
        guard let down else { return }
        let p = point(event)
        moved = moved || hypot(p.x - down.x, p.y - down.y) > 2
        if handleGesture {
            if moved && model.draggingHandle { mouseMoved(with: event) }
            return
        }
        if model.tool == .marquee {
            if !model.marquee.isEmpty {
                model.marquee[1] = model.viewport.world(p)
                model.cursor = model.marquee[1]
                needsDisplay = true
            }
        } else if moved, moveGesture != nil {
            NSCursor.closedHand.set()
            updateMove(event)
        } else if model.tool == .measure || model.tool.draws {
            mouseMoved(with: event)
        } else if moved {
            NSCursor.closedHand.set()
            model.pan(p.x - previous.x, p.y - previous.y)
            previous = p
        }
    }

    override func mouseUp(with event: NSEvent) {
        guard down != nil else { return }
        defer { down = nil; moveGesture = nil; handleGesture = false }
        let p = point(event)
        if handleGesture {
            guard model.draggingHandle else { return }
            if moved {
                mouseMoved(with: event)
                model.finishHandleEdit()
            } else {
                model.draggingHandle = false
                model.handlePreview = nil
            }
            needsDisplay = true
            return
        }
        if model.tool == .marquee {
            if !model.marquee.isEmpty {
                model.marquee[1] = model.viewport.world(p)
                model.selectBox(extending: event.modifierFlags.contains(.shift))
                needsDisplay = true
            }
        } else if moved, moveGesture != nil {
            updateMove(event)
            NSCursor.arrow.set()
            guard let move = moveGesture, let d = move.delta, d != [0, 0] else { return }
            model.translate(cell: move.cell, elements: move.elements, dx: d[0], dy: d[1])
        } else if model.tool == .measure {
            if moved || continuingMeasure {
                model.mark(model.viewport.world(p), lockAxis: event.modifierFlags.contains(.shift), finish: true)
            }
        } else if model.tool.draws {
            if model.tool == .rectangle, !model.draft.isEmpty {
                mouseMoved(with: event)
                model.finishDrawing()
            }
        } else if !moved && model.tool == .inspect {
            if event.clickCount == 2 && !event.modifierFlags.contains(.shift) { model.zoom(2, at: p) }
            else { pick(p, extending: event.modifierFlags.contains(.shift)) }
        } else { (model.tool == .pan ? NSCursor.openHand : .arrow).set() }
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
            if model.handles != nil { return }
            let center = CGPoint(x: bounds.midX, y: bounds.midY)
            switch model.tool {
            case .inspect: pick(center, extending: event.modifierFlags.contains(.shift))
            case .measure: model.mark(model.viewport.world(center), lockAxis: event.modifierFlags.contains(.shift), finish: true)
            case .polygon, .path: model.finishDrawing()
            default: break
            }
        case 51, 117:
            if model.handles != nil { model.finishHandleEdit(deleting: true) }
            else if !model.draft.isEmpty { model.draft.removeLast() }
            else { model.deleteSelection() }
        case 53:
            if moveGesture != nil { cancelMove() }
            else { model.cancelInteraction(); needsDisplay = true }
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

    private func pick(_ p: CGPoint, extending: Bool) {
        let pairing = extending && model.selection?.editable == true
        model.select(hitTestItem(p, pairing: pairing), extending: extending)
    }

    private func hitTestItem(_ p: CGPoint, pairing: Bool) -> DrawItem? {
        guard lastVersion == model.frameVersion else { return nil }
        let target = p.applying(worldToScreen.inverted())
        let radius = model.viewport.dbuPerPoint * 3
        let label = pairing || !model.labels ? nil : labels.last {
            $0.0.contains(p) && model.visible.contains($0.1.layer)
        }?.1
        if let label { return label }
        // Shift-click reaches the first unselected shape beneath the cursor.
        // When every hit is selected, toggle the last-added one first.
        let ranks = pairing ? Dictionary(uniqueKeysWithValues: model.selectedItems.enumerated().map {
            ($1.element, $0)
        }) : [:]
        var toggle: DrawItem?
        var lastRank = -1
        for (path, item) in outlines.reversed() {
            guard !pairing || item.editable == true, model.visible.contains(item.layer),
                  path.boundingBox.insetBy(dx: -radius, dy: -radius).contains(target) else { continue }
            guard path.contains(target, using: .evenOdd)
                || path.copy(strokingWithWidth: radius * 2, lineCap: .round, lineJoin: .round, miterLimit: 1).contains(target)
            else { continue }
            guard let rank = ranks[item.element] else { return item }
            if rank > lastRank { toggle = item; lastRank = rank }
        }
        return toggle
    }

    override func draw(_ dirtyRect: NSRect) {
        guard let context = NSGraphicsContext.current?.cgContext else { return }
        context.saveGState()
        defer { context.restoreGState() }
        context.clip(to: bounds)
        context.setFillColor(palette.background.cgColor)
        context.fill(bounds)
        if model.grid { drawGrid(context) }
        let v = model.viewport, visible = model.visible, order = model.layerOrder
        let selection = model.selection
        let selectedIDs = Set(model.selectedItems.map(\.element))
        // Keep large die/floorplan fills stable when opening an inspector or zooming.
        let die = model.cells[model.cell]?.bounds
        let largeWidth = die.map { Viewport.offset($0[2], $0[0]) * 0.65 } ?? .infinity
        let largeHeight = die.map { Viewport.offset($0[3], $0[1]) * 0.65 } ?? .infinity
        context.saveGState()
        context.concatenate(worldToScreen)
        context.setLineJoin(.round)
        var selectedOutlines: [(CGPath, String)] = []
        for (outline, item) in outlines where visible.contains(item.layer) {
            let primary = selection?.element == item.element && selection?.path == item.path && selection?.cell == item.cell
            let partner = item.editable == true && item.cell == model.cell && selectedIDs.contains(item.element)
                && selection?.editable == true
            if primary || partner { selectedOutlines.append((outline, primary ? "A" : "B")) }
            let color = palette.layer(order[item.layer] ?? 0)
            let box = outline.boundingBox
            let spansCell = box.width > largeWidth && box.height > largeHeight
            let proxy = item.kind == "proxy"
            context.setLineWidth(v.dbuPerPoint * 0.95)
            context.setStrokeColor(color.withAlphaComponent(0.94).cgColor)
            let alpha: CGFloat = proxy || (spansCell && outlines.count > 20) ? 0.06 : palette.fillOpacity
            context.setFillColor(color.withAlphaComponent(alpha).cgColor)
            if proxy { context.setLineDash(phase: 0, lengths: [5 * v.dbuPerPoint, 4 * v.dbuPerPoint]) }
            context.addPath(outline)
            context.drawPath(using: .eoFillStroke)
            if proxy { context.setLineDash(phase: 0, lengths: []) }
        }
        // Draw selections after every fill so overlapping masks cannot hide them.
        for (path, _) in selectedOutlines {
            context.setStrokeColor(palette.background.cgColor)
            context.setLineWidth(4.5 * v.dbuPerPoint)
            context.addPath(path)
            context.strokePath()
            context.setStrokeColor(palette.accent.cgColor)
            context.setLineWidth(2.2 * v.dbuPerPoint)
            context.addPath(path)
            context.strokePath()
        }
        let delta = moveGesture?.delta
        if let d = delta, d != [0, 0] {
            context.translateBy(x: CGFloat(d[0]), y: CGFloat(d[1]))
            context.setFillColor(palette.accent.withAlphaComponent(0.24).cgColor)
            context.setStrokeColor(palette.accent.cgColor)
            context.setLineWidth(1.8 * v.dbuPerPoint)
            context.setLineDash(phase: 0, lengths: [6 * v.dbuPerPoint, 3 * v.dbuPerPoint])
            for (path, _) in selectedOutlines {
                context.addPath(path)
                context.drawPath(using: .eoFillStroke)
            }
        }
        context.restoreGState()
        drawLabels()
        if let delta, !selectedOutlines.isEmpty { drawDelta(context, delta) }
        if model.selectedItems.count == 2 {
            for (path, tag) in selectedOutlines {
                let box = path.boundingBox.applying(worldToScreen)
                let point = CGPoint(x: tag == "A" ? box.minX : box.maxX, y: box.maxY)
                drawBadge(context, tag, at: point)
            }
        }
        if !model.draft.isEmpty { drawDraft(context) }
        if model.handles != nil { drawHandles(context) }
        if let target = model.snapTarget { drawSnap(context, target: target) }
        if model.marquee.count == 2 {
            let a = v.screen(model.marquee[0]), b = v.screen(model.marquee[1])
            let rect = CGRect(x: min(a.x, b.x), y: min(a.y, b.y), width: abs(b.x - a.x), height: abs(b.y - a.y))
            context.saveGState()
            context.setFillColor(palette.accent.withAlphaComponent(0.09).cgColor)
            context.fill(rect)
            context.setStrokeColor(palette.accent.cgColor)
            context.setLineWidth(1.25)
            context.setLineDash(phase: 0, lengths: [5, 3])
            context.stroke(rect)
            context.restoreGState()
        }
        if let box = model.highlight {
            let a = v.screen([box[0], box[1]]), b = v.screen([box[2], box[3]])
            let rect = CGRect(x: a.x, y: a.y, width: b.x - a.x, height: b.y - a.y)
                .insetBy(dx: -4, dy: -4)
            context.saveGState()
            context.setStrokeColor(palette.background.cgColor)
            context.setLineWidth(4)
            context.stroke(rect)
            context.setStrokeColor(palette.difference.cgColor)
            context.setLineWidth(2)
            context.setLineDash(phase: 0, lengths: [5, 3])
            context.stroke(rect)
            context.restoreGState()
        }
        if let line = model.measurement { drawMeasurement(context, line) }
        drawScale(context)
    }

    private func drawDelta(_ ctx: CGContext, _ delta: [Int]) {
        let text = "ΔX \(delta[0])   ΔY \(delta[1]) DBU"
        let attributes: [NSAttributedString.Key: Any] = [
            .font: NSFont.monospacedDigitSystemFont(ofSize: 12, weight: .medium),
            .foregroundColor: palette.background
        ]
        let size = text.size(withAttributes: attributes)
        let point = CGPoint(x: max(12, min(previous.x + 16, bounds.width - size.width - 12)),
                            y: max(10, min(previous.y + 18, bounds.height - size.height - 10)))
        let box = CGRect(origin: point, size: size).insetBy(dx: -8, dy: -5)
        ctx.setFillColor(palette.accent.cgColor)
        ctx.addPath(CGPath(roundedRect: box, cornerWidth: 6, cornerHeight: 6, transform: nil))
        ctx.fillPath()
        text.draw(at: point, withAttributes: attributes)
    }

    private func drawBadge(_ ctx: CGContext, _ tag: String, at p: CGPoint) {
        let rect = CGRect(x: p.x - 10, y: p.y - 10, width: 20, height: 20)
        ctx.setFillColor(palette.accent.cgColor)
        ctx.fillEllipse(in: rect)
        let attributes: [NSAttributedString.Key: Any] = [
            .font: NSFont.systemFont(ofSize: 12, weight: .bold), .foregroundColor: palette.background
        ]
        let size = tag.size(withAttributes: attributes)
        tag.draw(at: CGPoint(x: p.x - size.width / 2, y: p.y - size.height / 2), withAttributes: attributes)
    }

    private func drawDraft(_ ctx: CGContext) {
        guard let cursor = model.draftCursor else { return }
        let v = model.viewport
        var points = model.draft.map(v.screen)
        let end = v.screen(cursor)
        if model.tool == .rectangle {
            let start = points[0]
            points = [start, CGPoint(x: end.x, y: start.y), end, CGPoint(x: start.x, y: end.y)]
        } else if points.last != end { points.append(end) }

        ctx.saveGState()
        let path = CGMutablePath()
        path.addLines(between: points)
        if model.tool == .path {
            ctx.setLineWidth(max(1, Double(model.pathWidth) / v.dbuPerPoint))
            ctx.setStrokeColor(palette.accent.withAlphaComponent(0.25).cgColor)
            ctx.addPath(path)
            ctx.strokePath()
        } else {
            path.closeSubpath()
            ctx.setFillColor(palette.accent.withAlphaComponent(0.14).cgColor)
            ctx.addPath(path)
            ctx.fillPath(using: .evenOdd)
        }
        ctx.setStrokeColor(palette.accent.cgColor)
        ctx.setLineWidth(1.6)
        ctx.addPath(path)
        ctx.strokePath()
        ctx.setFillColor(palette.background.cgColor)
        for point in points {
            let rect = CGRect(x: point.x - 3, y: point.y - 3, width: 6, height: 6)
            ctx.fillEllipse(in: rect)
            ctx.strokeEllipse(in: rect)
        }
        ctx.restoreGState()
    }

    private func drawGrid(_ ctx: CGContext) {
        let v = model.viewport
        let snap = Double(model.snapStep)
        let strideDBU = Viewport.step(for: v.dbuPerPoint * 92 / snap) * snap
        let step = strideDBU / v.dbuPerPoint
        let origin = v.screen(Int(exactly: strideDBU).map { step in
            v.anchor.map { DrawingGrid.snap($0, to: step) }
        } ?? [0, 0])
        ctx.setLineWidth(0.85)
        ctx.setStrokeColor(palette.grid.cgColor)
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
            let selected = model.selection?.element == item.element && model.selection?.cell == item.cell
                && model.selection?.path == item.path
            let attrs: [NSAttributedString.Key: Any] = [
                .font: NSFont.monospacedSystemFont(ofSize: 11, weight: .medium),
                .foregroundColor: selected ? palette.background : palette.layer(model.layerOrder[item.layer] ?? 0),
                .backgroundColor: selected ? palette.foreground : palette.background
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
        let color = palette.measurement
        ctx.setStrokeColor(palette.background.cgColor)
        ctx.setLineWidth(3.8); ctx.move(to: a); ctx.addLine(to: b); ctx.strokePath()
        ctx.setStrokeColor(color.cgColor); ctx.setFillColor(color.cgColor)
        ctx.setLineWidth(1.6); ctx.move(to: a); ctx.addLine(to: b); ctx.strokePath()
        for p in [a, b] { ctx.fillEllipse(in: CGRect(x: p.x - 3, y: p.y - 3, width: 6, height: 6)) }
        let label = distanceString(line.length * model.dbuNm)
        let attrs: [NSAttributedString.Key: Any] = [.foregroundColor: palette.background,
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
        ctx.setStrokeColor(palette.foreground.cgColor)
        ctx.setLineWidth(1.3)
        ctx.addLines(between: [CGPoint(x: 22, y: 24), CGPoint(x: 22, y: 18),
                               CGPoint(x: right, y: 18), CGPoint(x: right, y: 24)])
        ctx.strokePath()
        distanceString(dbu * model.dbuNm).draw(at: CGPoint(x: 22, y: 27), withAttributes: [
            .foregroundColor: palette.foreground, .font: NSFont.monospacedDigitSystemFont(ofSize: 11, weight: .medium),
            .backgroundColor: palette.background])
    }
}
