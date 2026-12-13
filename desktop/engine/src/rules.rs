//! Advisory checks on stored material in one definition, never on viewport
//! approximations. An unsupported rule is counted even if another one ran.
use crate::{Failure, Result};
use layouttk::{Cell, Element, Layer, Point};
use serde::Serialize;

const MAX_RECORDS: usize = 1_000_000;
const MAX_VERTICES: usize = 2_000_000;
const MAX_PAIRS: usize = 1_000_000;
const MAX_ISSUES: usize = 256;
pub(crate) type Bounds = [i64; 4];

#[derive(Serialize)]
pub(crate) struct Issue {
    pub(crate) rule: &'static str,
    pub(crate) elements: Vec<usize>,
    pub(crate) bounds: Bounds,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(crate) focus: Option<Bounds>,
    pub(crate) actual: i64,
    pub(crate) required: i64,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub(crate) sources: Vec<String>,
}

#[derive(Default, Serialize)]
pub(crate) struct Report {
    // A path checked for width but not spacing contributes to BOTH counters.
    pub(crate) checked: usize,
    pub(crate) skipped: usize,
    pub(crate) truncated: bool,
    pub(crate) issues: Vec<Issue>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub(crate) notes: Vec<&'static str>,
}

impl Report {
    pub(crate) fn push(&mut self, issue: Issue) -> bool {
        if self.issues.len() == MAX_ISSUES {
            self.truncated = true;
            return false;
        }
        self.issues.push(issue);
        true
    }
}

pub(crate) fn union(a: Bounds, b: Bounds) -> Bounds {
    [
        a[0].min(b[0]),
        a[1].min(b[1]),
        a[2].max(b[2]),
        a[3].max(b[3]),
    ]
}

pub(crate) fn measure(points: &[Point], grid: i64) -> (Bounds, i64) {
    let Point { x, y } = points[0];
    let mut bounds = [x, y, x, y];
    let mut off_grid = 0;
    for &Point { x, y } in points {
        bounds = union(bounds, [x, y, x, y]);
        if grid > 0 {
            for coordinate in [x, y] {
                let residue = coordinate.rem_euclid(grid);
                off_grid = off_grid.max(residue.min(grid - residue));
            }
        }
    }
    (bounds, off_grid)
}

// Each edge must follow the perimeter in one consistent direction and
// traverse it exactly once. Accept extra collinear vertices in either winding.
pub(crate) fn rectangular(points: &[Point], [l, b, r, t]: Bounds) -> bool {
    if points.len() == 4 {
        return layouttk::geometry::axis_aligned_rect(points).is_some();
    }
    if l == r || b == t {
        return false;
    }
    let mut perimeter = 0_u128;
    let mut winding = None;
    let mut previous = points[points.len() - 1];
    for &p in points {
        let ccw = if p.x == previous.x && (p.x == l || p.x == r) {
            perimeter += u128::from(p.y.abs_diff(previous.y));
            (p.y > previous.y) == (p.x == r)
        } else if p.y == previous.y && (p.y == b || p.y == t) {
            perimeter += u128::from(p.x.abs_diff(previous.x));
            (p.x > previous.x) == (p.y == b)
        } else {
            return false;
        };
        if previous != p && winding.replace(ccw).is_some_and(|old| old != ccw) {
            return false;
        }
        previous = p;
    }
    perimeter == 2 * (u128::from(r.abs_diff(l)) + u128::from(t.abs_diff(b)))
}

pub(crate) fn gap(a: Bounds, b: Bounds, axis: usize) -> i128 {
    let low = a[axis].max(b[axis]);
    let high = a[axis + 2].min(b[axis + 2]);
    (i128::from(low) - i128::from(high)).max(0)
}

// For rectangles the box distance is exact. Other shapes use it only as a
// lower bound before testing their contours. False means the scan stopped.
pub(crate) fn scan_pairs(
    rects: &mut [(usize, Bounds)],
    minimum: i64,
    mut visit: impl FnMut(usize, usize, Bounds, Bounds, i128) -> bool,
) -> bool {
    if rects.len() < 2 {
        return true;
    }
    // Sweep along the more dispersed axis so a row or a column of boxes
    // can be rejected cheaply. Bound work even for adversarial overlap.
    let [x, y, ..] = rects[0].1;
    let extent = rects.iter().fold([x, y, x, y], |bounds, &(_, [x, y, ..])| {
        union(bounds, [x, y, x, y])
    });
    let axis = usize::from(extent[3].abs_diff(extent[1]) > extent[2].abs_diff(extent[0]));
    rects.sort_unstable_by_key(|&(index, bounds)| (bounds[axis], index));
    let mut remaining = MAX_PAIRS;
    let limit = i128::from(minimum);
    for (pos, &(i, a)) in rects.iter().enumerate() {
        for &(j, b) in &rects[pos + 1..] {
            let first = gap(a, b, axis);
            if first >= limit {
                break;
            }
            if remaining == 0 {
                return false;
            }
            remaining -= 1;
            let second = gap(a, b, 1 - axis);
            if second >= limit {
                continue;
            }
            // Both components are strictly below i64::MAX, so even the sum
            // of squares fits i128. Round down only for the reported value.
            let squared = first * first + second * second;
            if squared < limit * limit && !visit(i.min(j), i.max(j), a, b, squared) {
                return false;
            }
        }
    }
    true
}

pub fn inspect_rules(
    cell: &Cell,
    [number, datatype]: [u32; 2],
    grid: i64,
    min_width: i64,
    min_space: i64,
) -> Result<impl Serialize + use<>> {
    if grid.min(min_width).min(min_space) < 0 || grid.max(min_width).max(min_space) == 0 {
        return Err(Failure::new(
            "invalid_request",
            "Rules require nonnegative DBU values and at least one positive value",
        ));
    }
    let target = Layer { number, datatype };
    let mut report = Report::default();
    let mut rects = Vec::new();
    let mut remaining = MAX_VERTICES;
    for (index, element) in cell.elements.iter().enumerate() {
        if index == MAX_RECORDS {
            report.truncated = true;
            break;
        }
        if element.layer() != Some(target)
            || matches!(crate::document::base(element), Element::Text { .. })
        {
            continue;
        }
        let (points, path_width) = match element.unadorned() {
            Element::Polygon { points, .. } => (points, None),
            Element::Path { points, width, .. } | Element::ExtendedPath { points, width, .. } => {
                (points, Some(*width))
            }
            _ => {
                report.skipped += 1;
                continue;
            }
        };
        if points.is_empty() {
            return Err(Failure::new("invalid_layout", "Empty polygon or path"));
        }
        if points.len() > remaining {
            report.truncated = true;
            break;
        }
        remaining -= points.len();
        let (bounds, offset) = measure(points, grid);
        let rectangle =
            path_width.is_none() && (min_width > 0 || min_space > 0) && rectangular(points, bounds);
        let width = if rectangle {
            let [l, b, r, t] = bounds;
            Some(r.abs_diff(l).min(t.abs_diff(b)))
        } else {
            path_width.map(i64::unsigned_abs)
        };
        if grid > 0 || (min_width > 0 && width.is_some()) || (min_space > 0 && rectangle) {
            report.checked += 1;
        }
        if (min_width > 0 && width.is_none()) || (min_space > 0 && !rectangle) {
            report.skipped += 1;
        }
        if offset > 0
            && !report.push(Issue {
                rule: "off_grid",
                elements: vec![index],
                sources: vec![],
                focus: None,
                bounds,
                actual: offset,
                required: grid,
            })
        {
            return Ok(report);
        }
        if let Some(w) = width
            && w < min_width as u64
            && !report.push(Issue {
                rule: "width",
                elements: vec![index],
                sources: vec![],
                focus: None,
                bounds,
                actual: w as i64,
                required: min_width,
            })
        {
            return Ok(report);
        }
        if min_space > 0 && rectangle {
            rects.push((index, bounds));
        }
    }
    if report.checked == 0 && report.skipped == 0 && !report.truncated {
        return Err(Failure::new(
            "invalid_request",
            "No local material on the selected layer",
        ));
    }
    if !scan_pairs(&mut rects, min_space, |i, j, a, b, squared| {
        let bounds = union(a, b);
        report.push(Issue {
            rule: "space",
            elements: vec![i, j],
            sources: vec![],
            focus: None,
            bounds,
            actual: squared.isqrt() as i64,
            required: min_space,
        })
    }) {
        report.truncated = true;
    }
    Ok(report)
}

#[cfg(test)]
mod tests {
    use super::*;
    use layouttk::{PathEnds, Property, Repetition};
    use serde_json::{Value, json};

    const LAYER: Layer = Layer {
        number: 7,
        datatype: 1,
    };
    const PAIR: [u32; 2] = [7, 1];

    fn cell(elements: Vec<Element>) -> Cell {
        Cell {
            name: "TOP".into(),
            elements,
            properties: vec![],
            name_properties: vec![],
        }
    }

    fn points(coords: &[(i64, i64)]) -> Vec<Point> {
        coords.iter().map(|&(x, y)| Point { x, y }).collect()
    }

    fn rect([l, b, r, t]: Bounds) -> Element {
        Element::Polygon {
            layer: LAYER,
            points: points(&[(l, b), (r, b), (r, t), (l, t)]),
        }
    }

    fn inspect(cell: &Cell, grid: i64, width: i64, space: i64) -> Value {
        serde_json::to_value(inspect_rules(cell, PAIR, grid, width, space).unwrap()).unwrap()
    }

    #[test]
    fn negative_grid_coordinates_and_collinear_rectangle_vertices() {
        let a = Element::Polygon {
            layer: LAYER,
            points: points(&[(-30, 0), (-30, 80), (-13, 80), (-13, 0), (-24, 0)]),
        }
        .with_properties(vec![Property::gds(7, b"note")]);
        let b = rect([30, 0, 80, 80]);
        let layer = Layer {
            number: 7,
            datatype: 0,
        };
        let c = Element::Path {
            layer,
            points: points(&[(0, 0), (1, 1)]),
            width: 1,
        };
        let input = cell(vec![b, c, a]);
        assert_eq!(
            inspect(&input, 10, 20, 50),
            json!({
                "checked":2, "skipped":0, "truncated":false,
                "issues":[
                    {"rule":"off_grid", "elements":[2],"bounds":[-30,0,-13,80],"actual":4, "required":10},
                    {"rule":"width", "elements":[2],"bounds":[-30,0,-13,80],"actual":17, "required":20},
                    {"rule":"space", "elements":[0,2],"bounds":[-30,0,80,80],"actual":43, "required":50},
                ]
            })
        );
    }

    #[test]
    fn spacing_uses_exact_euclidean_distance_including_touch_and_overlap() {
        for (x, y, expected) in [(3, 4, 5), (2, 2, 2), (0, 0, 0), (-5, -5, 0), (0, 7, 7)] {
            let input = cell(vec![rect([-10, -10, 0, 0]), rect([x, y, x + 10, y + 10])]);
            let result = inspect(&input, 0, 0, expected + 1);
            assert_eq!(result["issues"][0]["actual"], expected);
            if expected > 0 {
                assert_eq!(inspect(&input, 0, 0, expected)["issues"], json!([]));
            }
        }
    }

    #[test]
    fn full_coordinate_range_never_overflows_or_rounds_clearance_up() {
        let (lo, hi) = (i64::MIN, i64::MAX);
        let corners = cell(vec![
            rect([lo, lo, lo + 1, lo + 1]),
            rect([hi - 1, hi - 1, hi, hi]),
        ]);
        let report = inspect(&corners, hi, 1, hi);
        assert_eq!(report["issues"][0]["actual"], 1);
        assert_eq!(report["issues"].as_array().unwrap().len(), 2);
        let diagonal = cell(vec![rect([-1, -1, 0, 0]), rect([hi - 1, hi - 1, hi, hi])]);
        assert_eq!(inspect(&diagonal, 0, 0, hi)["issues"], json!([]));
        let near = cell(vec![rect([-1, -1, 0, 0]), rect([hi - 1, 1, hi, 2])]);
        assert_eq!(inspect(&near, 0, 0, hi)["issues"][0]["actual"], hi - 1);
        assert_eq!(
            inspect(&cell(vec![rect([lo, lo, hi, hi])]), 0, hi, 0)["issues"],
            json!([])
        );
    }

    #[test]
    fn partial_and_unsupported_records_are_visible_in_counts() {
        let polygon = Element::Polygon {
            layer: LAYER,
            points: points(&[(0, 0), (10, 0), (10, 10)]),
        };
        let path = Element::ExtendedPath {
            layer: LAYER,
            points: points(&[(0, 0), (5, 0)]),
            width: 3,
            absolute_width: true,
            ends: PathEnds::Explicit { begin: 3, end: 9 },
        };
        let circle = Element::Circle {
            layer: LAYER,
            center: Point::default(),
            radius: 5,
        };
        let repeated = Element::Repeated {
            element: Box::new(rect([0, 0, 1, 1])),
            array: Repetition::Offsets(vec![Point { x: 1, y: 0 }]),
        };
        let text = Element::Text {
            layer: LAYER,
            text: "A".into(),
            text_reference: None,
            style: None,
            origin: Point::default(),
        };
        let input = cell(vec![polygon, path, circle, repeated, text]);
        let mixed = inspect(&input, 10, 5, 10);
        assert_eq!(mixed["checked"], 2);
        assert_eq!(mixed["skipped"], 4);
        assert_eq!(mixed["issues"][0]["bounds"], json!([0, 0, 5, 0]));
        assert_eq!(mixed["issues"][0]["actual"], 5);
        assert_eq!(mixed["issues"][1]["actual"], 3);
        assert_eq!(
            inspect(&input, 0, 0, 1),
            json!({
                "checked":0, "skipped":4, "truncated":false, "issues":[],
            })
        );
        assert_eq!(inspect(&input, 1, 0, 0)["skipped"], 2);
    }

    #[test]
    fn invalid_or_unmatched_queries_are_not_clean_reports() {
        let input = cell(vec![rect([0, 0, 10, 10])]);
        for (layer, g, w, s) in [(PAIR, 0, 0, 0), (PAIR, 1, -1, 2), ([7, 0], 1, 2, 3)] {
            let error = inspect_rules(&input, layer, g, w, s).err().unwrap();
            assert_eq!(error.code, "invalid_request");
        }
    }

    #[test]
    fn output_and_pair_budgets_mark_incomplete_results() {
        let mut input = cell(vec![rect([0, 0, 1, 1]); MAX_ISSUES]);
        assert_eq!(inspect(&input, 0, 2, 0)["truncated"], false);
        input.elements.push(rect([5, 5, 6, 6]));
        let report = inspect(&input, 0, 2, 0);
        assert_eq!(report["truncated"], true);
        assert_eq!(report["issues"].as_array().unwrap().len(), MAX_ISSUES);
        // Sweep along the row starts for a dense bus of parallel stripes.
        let mut wide = cell(
            (0..1500)
                .map(|i| rect([0, 2 * i, 5000, 2 * i + 1]))
                .collect(),
        );
        assert_eq!(inspect(&wide, 0, 0, 1)["truncated"], false);
        // An outlier changes the sweep axis. More than a million candidates
        // overlap in that direction, but none violate spacing.
        wide.elements.push(rect([6000, 0, 6001, 1]));
        let incomplete = inspect(&wide, 0, 0, 1);
        assert_eq!(incomplete["truncated"], true);
        assert_eq!(incomplete["issues"], json!([]));
    }
}
