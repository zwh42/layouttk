//! Combine direct mask layers without relying on view filters, LOD, or label layers.
use crate::{Failure, Result, document, drawing};
use layouttk::geometry::Ring;
use layouttk::{Cell, Element, Layer, Point};

const MAX_POLYGONS: usize = 4096;
const MAX_POINTS: usize = 65_536;
const MAX_PAIRS: usize = 8_388_608;

fn invalid(message: impl ToString) -> Failure {
    Failure::new("invalid_edit", message)
}

struct Bounds {
    lo: Point,
    hi: Point,
    vertices: usize,
}

impl Bounds {
    fn intersects(&self, other: &Self) -> bool {
        self.lo.x <= other.hi.x
            && other.lo.x <= self.hi.x
            && self.lo.y <= other.hi.y
            && other.lo.y <= self.hi.y
    }
}

// GDS and OASIS records describe independent filled polygons. Mixed winding
// must not cancel material in an overlap. Validate before taking differences
// so the span is bounded even for a mask far from the database origin.
fn filled(points: &Ring) -> Result<(Ring, Bounds)> {
    drawing::check_edges(points, true)?;
    let origin = points[0];
    let mut bounds = Bounds {
        lo: origin,
        hi: origin,
        vertices: points.len(),
    };
    let mut double_area = 0i128;
    let mut prev = origin;
    for &p in points {
        bounds.lo.x = bounds.lo.x.min(p.x);
        bounds.lo.y = bounds.lo.y.min(p.y);
        bounds.hi.x = bounds.hi.x.max(p.x);
        bounds.hi.y = bounds.hi.y.max(p.y);
        double_area += i128::from(prev.x - origin.x) * i128::from(p.y - origin.y)
            - i128::from(p.x - origin.x) * i128::from(prev.y - origin.y);
        prev = p;
    }
    if double_area == 0 {
        return Err(invalid("zero-area polygon"));
    }
    let mut ring = points.clone();
    if double_area < 0 {
        ring.reverse();
    }
    Ok((ring, bounds))
}

pub fn boolean(
    cell: &Cell,
    left: [u32; 2],
    right: [u32; 2],
    operation: &str,
    output: [u32; 2],
) -> Result<Vec<Element>> {
    let op = drawing::boolean_op(operation)?;
    if left == right || output == left || output == right {
        return Err(invalid(
            "Choose two different input layers and a separate result layer",
        ));
    }
    let mut inputs = [Vec::<Ring>::new(), Vec::new()];
    let mut boxes = Vec::<Bounds>::new();
    let mut vertices = 0;
    let mut pairs = 0;
    for (index, record) in cell.elements.iter().enumerate() {
        let Some(Layer { number, datatype }) = record.layer() else {
            continue;
        };
        let id = [number, datatype];
        if (id != left && id != right) || matches!(document::base(record), Element::Text { .. }) {
            continue;
        }
        let location = || {
            format!(
                "{} · layer {number}/{datatype} · element {index}",
                cell.name
            )
        };
        let Element::Polygon { points, .. } = record.unadorned() else {
            return Err(invalid(format!(
                "{}: layer operations require direct, nonrepeated polygons",
                location()
            )));
        };
        if points.len() > drawing::MAX_VERTICES {
            return Err(invalid(format!("{}: more than 4096 vertices", location())));
        }
        vertices += points.len();
        if boxes.len() >= MAX_POLYGONS || vertices > MAX_POINTS {
            return Err(invalid(
                "Layer operation exceeds 4096 polygons or 65536 input vertices",
            ));
        }
        let (points, bounds) =
            filled(points).map_err(|e| invalid(format!("{}: {}", location(), e.error)))?;
        // Include overlaps within one input. Two sets of fine parallel strips
        // can generate quadratically many intersections despite a tiny input.
        for prev in &boxes {
            if bounds.intersects(prev) {
                pairs += bounds.vertices * prev.vertices;
                if pairs > MAX_PAIRS {
                    return Err(invalid(
                        "Layer operation exceeds 8388608 potential edge pairs",
                    ));
                }
            }
        }
        boxes.push(bounds);
        inputs[usize::from(id == right)].push(points);
    }
    for ([number, datatype], rings) in [left, right].into_iter().zip(&inputs) {
        if rings.is_empty() {
            return Err(invalid(format!(
                "{}: no direct polygons on layer {number}/{datatype}",
                cell.name
            )));
        }
    }
    // The nonzero winding kernel fills each operand independently in one
    // pass, so intersections are rounded only at the final DBU grid.
    drawing::combine(&inputs[0], &inputs[1], op, output)
}

#[cfg(test)]
mod tests {
    use super::*;
    use layouttk::Property;

    fn rect(number: u32, a: [i64; 2], b: [i64; 2]) -> Element {
        drawing::draw("rectangle", [number, 0], vec![a, b], None).unwrap()
    }

    fn cell(elements: Vec<Element>) -> Cell {
        Cell {
            name: "TOP".into(),
            elements,
            properties: vec![],
            name_properties: vec![],
        }
    }

    #[test]
    fn opposite_winding_is_material_and_orientation_is_local_to_the_record() {
        let x = i64::MAX - 100;
        let y = i64::MIN + 100;
        let a = rect(1, [x, y], [x + 8, y + 8]);
        let mut reversed = rect(1, [x + 4, y], [x + 12, y + 8]);
        let Element::Polygon { points, .. } = &mut reversed else {
            unreachable!()
        };
        points.reverse();
        let b = rect(2, [x + 5, y + 1], [x + 7, y + 7])
            .with_properties(vec![Property::gds(7, b"probe")]);
        let input = cell(vec![a, reversed, b]);
        let out = boolean(&input, [1, 0], [2, 0], "intersection", [3, 0]).unwrap();
        assert_eq!(out.len(), 1);
        let Element::Polygon { points, layer } = &out[0] else {
            panic!()
        };
        assert_eq!(layer.number, 3);
        for (dx, dy) in [(5, 1), (7, 1), (7, 7), (5, 7)] {
            assert!(points.contains(&Point {
                x: x + dx,
                y: y + dy
            }));
        }
        assert!(!input.elements[2].properties().is_empty());
    }

    #[test]
    fn refuse_missing_ambiguous_or_incomplete_inputs() {
        let a = rect(1, [0, 0], [10, 10]);
        let b = rect(2, [30, 30], [40, 40]);
        let mut input = cell(vec![a, b]);
        let run = |input: &Cell, left, right, output| {
            boolean(input, [left, 0], [right, 0], "intersection", [output, 0])
        };
        assert!(run(&input, 1, 2, 3).unwrap().is_empty());
        for (left, right, out) in [(1, 2, 2), (1, 2, 1), (1, 1, 3), (3, 2, 4)] {
            assert!(run(&input, left, right, out).is_err());
        }
        input
            .elements
            .push(drawing::draw("path", [1, 0], vec![[5, 0], [5, 5]], Some(2)).unwrap());
        let err = run(&input, 1, 2, 3).unwrap_err();
        assert!(err.error.contains("layer 1/0") && err.error.contains("element 2"));
    }

    #[test]
    fn bound_intersections_within_one_source_before_clipping() {
        let mut records = vec![rect(1, [0, 0], [8, 8]); 1025];
        records.push(rect(2, [30, 30], [40, 40]));
        let error = boolean(&cell(records), [1, 0], [2, 0], "union", [3, 0]).unwrap_err();
        assert!(error.error.contains("edge pairs"));
    }
}
