import CoreGraphics
import Foundation

/// World coordinates in DBU, stored relative to an integer origin so that a
/// small design far away from (0,0) still has a useful subpixel transform.
struct Viewport: Equatable {
    var anchor = [0, 0]
    var center = CGPoint.zero
    var dbuPerPoint = 1.0
    var size = CGSize.zero

    mutating func fit(_ bounds: [Int]?, padding: CGFloat = 0.12) {
        let box = bounds ?? [-50, -50, 50, 50]
        anchor = [box[0], box[1]]
        let w = Self.offset(box[2], anchor[0]), h = Self.offset(box[3], anchor[1])
        center = CGPoint(x: w / 2, y: h / 2)
        dbuPerPoint = max(0.01, max(max(w, 10) / max(1, size.width),
                                    max(h, 10) / max(1, size.height)) * (1 + padding * 2))
    }

    static func offset(_ coordinate: Int, _ base: Int) -> Double {
        let (diff, overflow) = coordinate.subtractingReportingOverflow(base)
        return overflow ? Double(coordinate) - Double(base) : Double(diff)
    }

    // Saturation at the edges of i64 keeps scroll and pinch events representable.
    static func add(_ offset: Double, _ base: Int) -> Int {
        if let d = Int(exactly: offset) {
            let (value, overflow) = base.addingReportingOverflow(d)
            if !overflow { return value }
        }
        let candidate = Double(base) + offset
        return Int(exactly: candidate) ?? (candidate < 0 ? .min : .max)
    }

    func screen(_ point: [Int]) -> CGPoint {
        CGPoint(x: (Self.offset(point[0], anchor[0]) - center.x) / dbuPerPoint + size.width / 2,
                y: (Self.offset(point[1], anchor[1]) - center.y) / dbuPerPoint + size.height / 2)
    }

    func world(_ point: CGPoint, rounding: FloatingPointRoundingRule = .toNearestOrAwayFromZero) -> [Int] {
        let dx = center.x + (point.x - size.width / 2) * dbuPerPoint
        let dy = center.y + (point.y - size.height / 2) * dbuPerPoint
        return [Self.add(dx.rounded(rounding), anchor[0]), Self.add(dy.rounded(rounding), anchor[1])]
    }

    var window: [Int] {
        // A small overscan lets the cached frame cover short pans.
        let area = CGRect(origin: .zero, size: size).insetBy(dx: -size.width * 0.15, dy: -size.height * 0.15)
        return world(area.origin, rounding: .down)
            + world(CGPoint(x: area.maxX, y: area.maxY), rounding: .up)
    }

    mutating func zoom(by factor: Double, at cursor: CGPoint? = nil) {
        let old = dbuPerPoint
        dbuPerPoint = max(0.01, min(1e18, old / max(0.01, factor)))
        if let cursor {
            center.x += (cursor.x - size.width / 2) * (old - dbuPerPoint)
            center.y += (cursor.y - size.height / 2) * (old - dbuPerPoint)
        }
    }

    mutating func pan(dx: Double, dy: Double) {
        center.x -= dx * dbuPerPoint
        center.y -= dy * dbuPerPoint
    }

    static func step(for desired: Double) -> Double {
        let power = pow(10, floor(log10(max(1, desired))))
        return [1.0, 2.0, 5.0, 10.0].map { $0 * power }.last { $0 <= desired } ?? 1
    }
}

struct Measurement: Equatable {
    let start: [Int]
    var end: [Int]
    var dx: Double { Viewport.offset(end[0], start[0]) }
    var dy: Double { Viewport.offset(end[1], start[1]) }
    var length: Double { hypot(dx, dy) }
}

func distanceString(_ nm: Double) -> String {
    let (number, unit) = abs(nm) >= 1_000_000 ? (nm / 1_000_000, "mm")
        : abs(nm) >= 1000 ? (nm / 1000, "µm") : (nm, "nm")
    return number.formatted(.number.precision(.significantDigits(1...7))) + " " + unit
}
