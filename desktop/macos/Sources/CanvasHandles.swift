import AppKit

// Screen-space bins bound hover work to nearby targets. Stored coordinates are
// always the engine's integers, even when the view anchor exceeds 2^53 DBU.
struct SnapIndex {
    private struct Bin: Hashable { let x, y: Int }
    private struct Candidate {
        let screen: CGPoint
        let element: Int
        let target: SnapTarget
    }
    private var bins = [Bin: [Candidate]]()
    private var version = -1
    private var camera = Viewport()
    private var visible = Set<[Int]>()

    @MainActor
    mutating func nearest(to pointer: CGPoint, in model: Workspace, excluding: Int?) -> SnapTarget? {
        if version != model.frameVersion || camera != model.viewport || visible != model.visible {
            bins.removeAll(keepingCapacity: true)
            version = model.frameVersion
            camera = model.viewport
            visible = model.visible
            let allowed = Set(model.scene.items.lazy.filter {
                $0.editable == true && model.visible.contains($0.layer) && $0.cell == model.cell
            }.map(\.element))
            let bounds = CGRect(origin: .zero, size: camera.size)
            for entry in model.scene.snapPoints ?? [] where entry.count == 4 && allowed.contains(entry[2]) {
                let p = camera.screen(entry)
                guard bounds.contains(p) else { continue }
                let bin = Bin(x: Int(p.x / 18), y: Int(p.y / 18))
                bins[bin, default: []].append(Candidate(screen: p, element: entry[2],
                    target: SnapTarget(point: [entry[0], entry[1]], midpoint: entry[3] == 1)))
            }
        }
        var best: SnapTarget?
        var squared = 81.0
        let x = Int(pointer.x / 18), y = Int(pointer.y / 18)
        for i in (x - 1)...(x + 1) {
            for j in (y - 1)...(y + 1) {
                for hit in bins[Bin(x: i, y: j)] ?? [] where hit.element != excluding {
                    let dx = pointer.x - hit.screen.x, dy = pointer.y - hit.screen.y
                    let distance = dx * dx + dy * dy
                    if distance < squared || (distance == squared && (best == nil || (best?.midpoint == true && !hit.target.midpoint))) {
                        best = hit.target
                        squared = distance
                    }
                }
            }
        }
        return best
    }
}

extension DrawingView {
    func drawingPoint(_ p: CGPoint, flags: NSEvent.ModifierFlags) -> [Int] {
        let target = model.smartSnap && !flags.contains(.option)
            ? snapIndex.nearest(to: p, in: model, excluding: model.handles?.element) : nil
        if model.snapTarget != target { model.snapTarget = target; needsDisplay = true }
        return target?.point ?? model.snapped(model.viewport.world(p))
    }

    private func handles(_ target: VertexTarget, body: (HandleKey, CGPoint) -> Void) {
        let points = target.original.points
        let view = model.viewport
        for i in points.indices {
            let a = view.screen(points[i])
            body(HandleKey(index: i, midpoint: false), a)
            guard points.count < 4096, i + 1 < points.count || target.original.kind == "polygon" else { continue }
            let b = view.screen(points[(i + 1) % points.count])
            // Short edges have no room for an insertion affordance. Zoom to reveal it.
            guard hypot(a.x - b.x, a.y - b.y) >= 28 else { continue }
            body(HandleKey(index: i, midpoint: true), CGPoint(x: (a.x + b.x) / 2, y: (a.y + b.y) / 2))
        }
    }

    func handle(at point: CGPoint) -> HandleKey? {
        guard let target = model.handles else { return nil }
        var best: HandleKey?
        var nearest: CGFloat = 8
        handles(target) { handle, p in
            let distance = hypot(p.x - point.x, p.y - point.y)
            if distance < nearest || (distance == nearest && !handle.midpoint) {
                best = handle
                nearest = distance
            }
        }
        return best
    }

    func drawHandles(_ ctx: CGContext) {
        guard let target = model.handles else { return }
        let view = model.viewport
        ctx.saveGState()
        defer { ctx.restoreGState() }
        var coordinates = target.original.points
        if let point = model.handlePreview, let key = model.focusedHandle {
            if key.midpoint { coordinates.insert(point, at: key.index + 1) }
            else { coordinates[key.index] = point }
        }
        let path = CGMutablePath()
        path.addLines(between: coordinates.map(view.screen))
        if let width = target.original.width {
            ctx.setLineWidth(max(1, Double(width) / view.dbuPerPoint))
            ctx.setStrokeColor(palette.accent.withAlphaComponent(0.22).cgColor)
            ctx.addPath(path)
            ctx.strokePath()
        } else {
            path.closeSubpath()
            ctx.setFillColor(palette.accent.withAlphaComponent(0.12).cgColor)
            ctx.addPath(path)
            ctx.fillPath(using: .evenOdd)
        }
        ctx.setLineWidth(1.7)
        ctx.setLineJoin(.round)
        ctx.setStrokeColor(palette.accent.cgColor)
        ctx.addPath(path)
        ctx.strokePath()
        let active = model.hoveredHandle ?? model.focusedHandle
        var highlighted: CGPoint?
        handles(target) { key, point in
            if key == active { highlighted = model.handlePreview.map(view.screen) ?? point; return }
            if model.draggingHandle && key.midpoint { return }
            guard bounds.insetBy(dx: -6, dy: -6).contains(point) else { return }
            drawHandle(ctx, at: point, diamond: key.midpoint, active: false)
        }
        if let highlighted { drawHandle(ctx, at: highlighted, diamond: false, active: true) }
    }

    private func drawHandle(_ ctx: CGContext, at point: CGPoint, diamond: Bool, active: Bool) {
        ctx.saveGState()
        ctx.translateBy(x: point.x, y: point.y)
        let radius: CGFloat = active ? 5.5 : (diamond ? 2.7 : 3.5)
        let box = CGRect(x: -radius, y: -radius, width: 2 * radius, height: 2 * radius)
        if active {
            ctx.setFillColor(palette.accent.withAlphaComponent(0.23).cgColor)
            ctx.fillEllipse(in: box.insetBy(dx: -5, dy: -5))
        }
        if diamond { ctx.rotate(by: .pi / 4); ctx.addRect(box) }
        else { ctx.addEllipse(in: box) }
        ctx.setLineWidth(active ? 2 : 1.5)
        ctx.setFillColor((active ? palette.accent : palette.background).cgColor)
        ctx.setStrokeColor((active ? palette.background : palette.accent).cgColor)
        ctx.drawPath(using: .fillStroke)
        ctx.restoreGState()
    }

    func drawSnap(_ context: CGContext, target: SnapTarget) {
        let p = model.viewport.screen(target.point)
        context.saveGState()
        defer { context.restoreGState() }
        context.translateBy(x: p.x, y: p.y)
        if target.midpoint { context.rotate(by: .pi / 4) }
        let box = CGRect(x: -7, y: -7, width: 14, height: 14)
        context.setLineWidth(4)
        context.setStrokeColor(palette.background.cgColor)
        context.stroke(box)
        context.setLineWidth(2)
        context.setStrokeColor(palette.layer(1).cgColor)
        context.stroke(box)
    }
}
