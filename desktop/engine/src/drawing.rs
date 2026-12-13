//! Definition-local DBU geometry. Never consume preview contours here.
use crate::{Failure, Result};
use layouttk::geometry::{self, BooleanOp, Ring};
use layouttk::{Element, Layer, Point};

pub(crate) const MAX_VERTICES: usize = 4096;
const MAX_EDGE_PAIRS: usize = 1 << 20;
const MAX_OUTPUT_VERTICES: usize = 100_000;

fn invalid(reason: impl ToString) -> Failure {
    Failure::new("invalid_edit", reason)
}

fn layer([number, datatype]: [u32; 2]) -> Layer {
    Layer { number, datatype }
}

// Keep differences within the clipping kernel's span even at extreme origins.
// This also bounds every orientation determinant below 2^84.
fn check_span(points: &[Point]) -> Result<()> {
    let mut low = points[0];
    let mut high = low;
    for point in points {
        low.x = low.x.min(point.x);
        low.y = low.y.min(point.y);
        high.x = high.x.max(point.x);
        high.y = high.y.max(point.y);
    }
    if high.x.abs_diff(low.x).max(high.y.abs_diff(low.y)) > 1 << 41 {
        return Err(invalid("geometry span exceeds 2^41 DBU"));
    }
    Ok(())
}

fn turn(a: Point, b: Point, c: Point) -> i128 {
    i128::from(b.x - a.x) * i128::from(c.y - a.y) - i128::from(b.y - a.y) * i128::from(c.x - a.x)
}

fn intersect(a: Point, b: Point, c: Point, d: Point) -> bool {
    let overlap = |a: i64, b: i64, c: i64, d: i64| a.min(b) <= c.max(d) && c.min(d) <= a.max(b);
    overlap(a.x, b.x, c.x, d.x)
        && overlap(a.y, b.y, c.y, d.y)
        && turn(a, b, c).signum() * turn(a, b, d).signum() <= 0
        && turn(c, d, a).signum() * turn(c, d, b).signum() <= 0
}

pub(crate) fn check_edges(points: &[Point], closed: bool) -> Result<()> {
    let n = points.len();
    if closed && (n < 3 || points.first() == points.last()) {
        return Err(invalid(
            "a polygon needs at least three vertices and implicit closure",
        ));
    }
    if n < 2 || points.windows(2).any(|edge| edge[0] == edge[1]) {
        return Err(invalid(
            "a path or polygon needs distinct consecutive vertices",
        ));
    }
    check_span(points)?;
    let edges = if closed { n } else { n - 1 };
    for i in 0..edges {
        let a = points[i];
        let b = points[(i + 1) % n];
        if closed || i + 1 < edges {
            let c = points[(i + 2) % n];
            if turn(a, b, c) == 0
                && (!(a.x.min(c.x)..=a.x.max(c.x)).contains(&b.x)
                    || !(a.y.min(c.y)..=a.y.max(c.y)).contains(&b.y))
            {
                return Err(invalid("adjacent edges must not double back"));
            }
        }
        if closed {
            // Adjacent segments share a vertex, including the wraparound pair.
            for j in i + 2..n {
                if i == 0 && j == n - 1 {
                    continue;
                }
                if intersect(a, b, points[j], points[(j + 1) % n]) {
                    return Err(invalid("polygon edges must not cross or touch"));
                }
            }
        }
    }
    Ok(())
}

pub fn draw(
    kind: &str,
    target: [u32; 2],
    points: Vec<[i64; 2]>,
    width: Option<i64>,
) -> Result<Element> {
    if points.len() > MAX_VERTICES {
        return Err(invalid("drawing is limited to 4096 vertices per shape"));
    }
    if width.is_some() && kind != "path" {
        return Err(invalid("only a path takes a width"));
    }
    let layer = layer(target);
    let points: Ring = points.into_iter().map(|[x, y]| Point { x, y }).collect();
    match kind {
        "rectangle" => {
            let [a, b] = points.as_slice() else {
                return Err(invalid("a rectangle needs two opposite corners"));
            };
            check_span(&points)?;
            Ok(Element::Polygon {
                layer,
                points: geometry::rectangle(*a, *b).map_err(invalid)?,
            })
        }
        "polygon" => {
            check_edges(&points, true)?;
            // Preserve the submitted vertex order and collinear edit handles.
            Ok(Element::Polygon { layer, points })
        }
        "path" => {
            check_edges(&points, false)?;
            let width = width
                .filter(|&w| w > 0)
                .ok_or_else(|| invalid("a path needs a positive width in DBU"))?;
            Ok(Element::Path {
                layer,
                points,
                width,
            })
        }
        _ => Err(invalid("kind must be rectangle, polygon or path")),
    }
}

fn check_output(region: &[Ring]) -> Result<()> {
    if region.iter().map(Vec::len).sum::<usize>() > MAX_OUTPUT_VERTICES {
        return Err(invalid("Boolean result exceeds 100000 vertices"));
    }
    Ok(())
}

pub fn boolean(
    a: &Element,
    b: &Element,
    operation: &str,
    target: [u32; 2],
) -> Result<Vec<Element>> {
    let op = boolean_op(operation)?;
    let (Element::Polygon { points: a, .. }, Element::Polygon { points: b, .. }) = (a, b) else {
        return Err(invalid(
            "Boolean inputs must be two local polygons without properties or repetitions",
        ));
    };
    if a.len().max(b.len()) > MAX_VERTICES || a.len() * b.len() > MAX_EDGE_PAIRS {
        return Err(invalid(
            "Boolean inputs exceed 4096 vertices per shape or 1048576 edge pairs",
        ));
    }
    check_edges(a, true)?;
    check_edges(b, true)?;
    combine(std::slice::from_ref(a), std::slice::from_ref(b), op, target)
}

pub fn boolean_op(operation: &str) -> Result<BooleanOp> {
    Ok(match operation {
        "union" => BooleanOp::Union,
        "intersection" => BooleanOp::Intersection,
        "difference" => BooleanOp::Difference,
        "xor" => BooleanOp::Xor,
        _ => {
            return Err(invalid(
                "operation must be union, intersection, difference or xor",
            ));
        }
    })
}

pub fn combine(a: &[Ring], b: &[Ring], op: BooleanOp, target: [u32; 2]) -> Result<Vec<Element>> {
    let region = geometry::boolean(a, b, op).map_err(invalid)?;
    if region.is_empty() {
        return Ok(Vec::new());
    }
    check_output(&region)?;
    // A clockwise hole stored on its own would become a filled polygon.
    // Keep each resulting shape within the vertex editor's own limit.
    let pieces = geometry::fracture(&region, MAX_VERTICES).map_err(invalid)?;
    check_output(&pieces)?;
    let layer = layer(target);
    Ok(pieces
        .into_iter()
        .map(|points| Element::Polygon { layer, points })
        .collect())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn polygon_checks_include_closing_edge_and_contacts_at_nonadjacent_vertices() {
        for vertices in [
            vec![[2, 0], [0, 0], [2, 2], [0, 2]], // closing edge crosses
            vec![[0, 0], [8, 0], [8, 8], [4, 0], [0, 8]], // touches first edge
            vec![[0, 0], [8, 0], [8, 8], [0, 8], [0, 0]], // explicit closure
            vec![[0, 0], [8, 0], [4, 0], [0, 8]], // retraces
        ] {
            assert!(draw("polygon", [1, 0], vertices, None).is_err());
        }
        // A bend toward an earlier edge is legal as long as they do not meet.
        let concave = vec![[0, 0], [4, 0], [8, 0], [8, 8], [4, 1], [0, 8]];
        draw("polygon", [1, 0], concave, None).unwrap();
    }

    #[test]
    fn open_paths_can_cross_but_must_not_stall_or_double_back() {
        let crossing = vec![[0, 0], [8, 8], [8, 0], [0, 8]];
        let path = draw("path", [2, 3], crossing, Some(5)).unwrap();
        assert!(matches!(path, Element::Path { width: 5, .. }));
        for end in [[8, 8], [6, 6], [0, 0]] {
            assert!(draw("path", [2, 3], vec![[0, 0], [8, 8], end], Some(5)).is_err());
        }
    }

    #[test]
    fn orientation_and_clipping_use_relative_dbu_near_the_integer_limits() {
        let x = i64::MAX;
        let y = i64::MIN;
        let triangle = draw(
            "polygon",
            [1, 0],
            vec![[x, y], [x - 4, y], [x, y + 4]],
            None,
        )
        .unwrap();
        let far = draw("rectangle", [1, 0], vec![[y, y], [y + 4, y + 4]], None).unwrap();
        assert!(boolean(&triangle, &far, "union", [1, 0]).is_err());
        assert!(draw("polygon", [1, 0], vec![[x, y], [y, y], [x, y + 4]], None).is_err());
        assert!(
            boolean(&triangle, &triangle, "xor", [1, 0])
                .unwrap()
                .is_empty()
        );
    }
}
