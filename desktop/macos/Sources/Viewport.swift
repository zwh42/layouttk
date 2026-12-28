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

    // Snap outward so a reversed drag or a sub-DBU view retains the selected area.
    func clipWindow(from a: CGPoint, to b: CGPoint) -> [Int]? {
        let x0 = max(0, min(a.x, b.x)), x1 = min(size.width, max(a.x, b.x))
        let y0 = max(0, min(a.y, b.y)), y1 = min(size.height, max(a.y, b.y))
        guard x1 - x0 >= 3, y1 - y0 >= 3 else { return nil }
        func corner(_ x: Double, _ y: Double, _ rounding: FloatingPointRoundingRule) -> [Int] {
            func edge(_ p: Double, _ dimension: Double, _ origin: Double, _ base: Int) -> Int {
                let value = origin + (p - dimension / 2) * dbuPerPoint
                // Cancel only screen conversion noise near a grid line. Keep
                // the i64 anchor out of this bound even far from the origin.
                let magnitude = max(1, abs(origin), dimension * dbuPerPoint)
                let limit = min(1e-7, 4 * Double.ulpOfOne * magnitude)
                let integer = value.rounded()
                return Self.add(abs(value - integer) <= limit ? integer : value.rounded(rounding), base)
            }
            return [edge(x, size.width, center.x, anchor[0]), edge(y, size.height, center.y, anchor[1])]
        }
        let lower = corner(x0, y0, .down)
        let upper = corner(x1, y1, .up)
        guard lower[0] < upper[0], lower[1] < upper[1] else { return nil }
        return lower + upper
    }

    /// SwiftUI Canvas has its origin at the top, the AppKit view at the bottom.
    func designClipWindow(_ rect: CGRect) -> [Int]? {
        clipWindow(from: CGPoint(x: rect.minX, y: size.height - rect.maxY),
                   to: CGPoint(x: rect.maxX, y: size.height - rect.minY))
    }

    /// Accept a CLI window or the four integer DBU copied from an SVG.
    static func parseArea(_ text: String) -> [Int]? {
        guard text.utf8.count <= 512 else { return nil }
        var body = text.trimmingCharacters(in: .whitespacesAndNewlines)
            .replacingOccurrences(of: "，", with: ",")
        if body.hasPrefix("--window=") { body.removeFirst(9) }
        let fields = body.contains(",")
            ? body.split(separator: ",", omittingEmptySubsequences: false)
            : body.split(whereSeparator: { $0.isWhitespace })
        guard fields.count == 4 else { return nil }
        let box = fields.compactMap { Int($0.trimmingCharacters(in: .whitespacesAndNewlines)) }
        guard box.count == 4, box[0] < box[2], box[1] < box[3] else { return nil }
        return box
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
