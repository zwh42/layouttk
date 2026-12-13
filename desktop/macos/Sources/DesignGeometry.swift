import Foundation

struct DesignGrid: Equatable {
    let nm: Double
    var valid: Bool { nm > 0 && nm.isFinite && nm * 1e-9 > 0 && (nm * 1e10).isFinite }

    static func number(_ text: String) -> Double? {
        Double(text.trimmingCharacters(in: .whitespacesAndNewlines).replacingOccurrences(of: ",", with: "."))
    }

    func format(_ units: Int) -> String {
        if let scale = Decimal(string: String(nm)), scale > 0 {
            let value = Decimal(units) * scale
            if !value.isNaN { return NSDecimalNumber(decimal: value).stringValue }
        }
        return String(Double(units) * nm)
    }

    // Accept floating point representation noise, never silently move a vertex.
    func units(_ text: String) -> Int? {
        guard let value = Self.number(text) else { return nil }
        let raw = value / nm
        guard let integer = Int32(exactly: raw.rounded()),
              abs(raw - raw.rounded()) <= 4 * raw.ulp else { return nil }
        return Int(integer)
    }
}

enum RulerDirection: String, CaseIterable {
    case free, hv, hvd

    func constrain(_ end: [Int], from start: [Int]) -> [Int] {
        if self == .free { return end }
        let x = end[0] - start[0], y = end[1] - start[1]
        let ax = abs(x), ay = abs(y)
        if self == .hvd && Double(min(ax, ay)) > Double(max(ax, ay)) * (sqrt(2.0) - 1) {
            let d = (ax + ay + 1) / 2
            return [start[0] + x.signum() * d, start[1] + y.signum() * d]
        }
        return ax >= ay ? [end[0], start[1]] : [start[0], end[1]]
    }
}

enum DesignGeometry {
    static func square(from start: [Int], to end: [Int]) -> [Int] {
        let x = end[0] - start[0], y = end[1] - start[1]
        let side = max(abs(x), abs(y))
        return [start[0] + (x < 0 ? -side : side), start[1] + (y < 0 ? -side : side)]
    }

    // Work in screen coordinates so the snap radius stays constant while zooming.
    static func nearest(_ p: CGPoint, contours: [[CGPoint]], radius: Double = 9) -> CGPoint? {
        var vertex: CGPoint?, edge: CGPoint?
        var vertexDistance = radius, edgeDistance = radius
        for contour in contours {
            for q in contour {
                let d = hypot(p.x-q.x, p.y-q.y)
                if d <= vertexDistance { vertex = q; vertexDistance = d }
            }
            for (a, b) in zip(contour, contour.dropFirst()) {
                let dx = b.x-a.x, dy = b.y-a.y
                let length2 = dx*dx + dy*dy
                guard length2 > 0 else { continue }
                let t = ((p.x-a.x)*dx + (p.y-a.y)*dy) / length2
                guard (0...1).contains(t) else { continue }
                let q = CGPoint(x: a.x+t*dx, y: a.y+t*dy)
                let d = hypot(p.x-q.x, p.y-q.y)
                if d <= edgeDistance { edge = q; edgeDistance = d }
            }
        }
        return vertex ?? edge
    }
}
