//! Bounded advisory checks on individual, fully placed material occurrences.
//! Never flatten a preview, expand text, merge touching shapes or infer nets.
use crate::rules::{Bounds, Issue, Report, gap, measure, rectangular, scan_pairs, union};
use crate::{Failure, Result, drawing};
use layouttk::hierarchy::PlacedShape;
use layouttk::{Element, Layer, Layout, Point};

const MAX_PLACED: usize = 100_000;
const MAX_VERTICES: usize = 1_000_000;
const MAX_RECORDS: usize = 2_000_000;
const MAX_EDGE_PAIRS: usize = 1 << 24;

fn note(report: &mut Report, message: &'static str) {
    if !report.notes.contains(&message) {
        report.notes.push(message);
    }
}

fn edges(p: &[Point]) -> impl Iterator<Item = (Point, Point)> + '_ {
    p.iter().copied().zip(p.iter().copied().cycle().skip(1))
}

// Called only on contours accepted by check_edges (span <= 2^41 and
// work-bounded vertex count), so translated products and sums fit i128.
// DBU² thresholds are integers. Flooring only affects the reported value.
fn area(p: &[Point]) -> u128 {
    let origin = p[0];
    let relative = |v: Point| (i128::from(v.x - origin.x), i128::from(v.y - origin.y));
    let twice: i128 = edges(p)
        .map(|(a, b)| {
            let (x, y) = relative(a);
            let (u, v) = relative(b);
            x * v - y * u
        })
        .sum();
    twice.unsigned_abs() / 2
}

// A horizontal ray crossing a vertical edge toggles membership. Boundary
// points may count either way since touching edges also have zero distance.
fn inside(p: Point, polygon: &[Point]) -> bool {
    edges(polygon).fold(false, |inside, (a, b)| {
        inside ^ ((a.y > p.y) != (b.y > p.y) && a.x > p.x)
    })
}

fn segment(a: Point, b: Point) -> Bounds {
    [a.x.min(b.x), a.y.min(b.y), a.x.max(b.x), a.y.max(b.y)]
}

// The full pair can span an entire die. Zoom into the actual gap instead.
// Use the middle of overlapping projections. Give a horizontal or vertical
// witness a small cross-section so the highlight remains a visible rectangle.
fn focus(a: Bounds, b: Bounds) -> Option<Bounds> {
    let interval = |axis: usize| {
        let lo = a[axis].max(b[axis]);
        let hi = a[axis + 2].min(b[axis + 2]);
        if lo > hi {
            (hi, lo)
        } else {
            (hi.midpoint(lo), hi.midpoint(lo))
        }
    };
    let (x0, x1) = interval(0);
    let (y0, y1) = interval(1);
    if (x0, y0) == (x1, y1) {
        return None;
    }
    let radius = (x1.abs_diff(x0).max(y1.abs_diff(y0)) / 2).max(1) as i64;
    let dx = if x0 == x1 { radius } else { 0 };
    let dy = if y0 == y1 { radius } else { 0 };
    Some([
        x0.saturating_sub(dx),
        y0.saturating_sub(dy),
        x1.saturating_add(dx),
        y1.saturating_add(dy),
    ])
}

// Every Manhattan edge is exactly a zero-width or zero-height box. Distances
// between those boxes are exact even at concave corners. Test containment
// separately because nested contours can be disjoint yet their fills overlap.
fn clearance(a: &[Point], b: &[Point], limit: i128) -> (i128, Option<Bounds>) {
    if inside(a[0], b) || inside(b[0], a) {
        return (0, None);
    }
    let mut best = limit * limit;
    let mut witness = None;
    for (start, end) in edges(a) {
        let u = segment(start, end);
        for (c, d) in edges(b) {
            let v = segment(c, d);
            let x = gap(u, v, 0);
            let y = gap(u, v, 1);
            if x < limit && y < limit {
                let squared = x * x + y * y;
                if squared < best {
                    best = squared;
                    witness = focus(u, v);
                }
                if best == 0 {
                    return (0, None);
                }
            }
        }
    }
    (best, witness)
}

fn inspect(
    placed: &[PlacedShape],
    grid: i64,
    min_width: i64,
    min_space: i64,
    min_area: i64,
) -> Report {
    let mut report = Report::default();
    let mut work = MAX_EDGE_PAIRS;
    let mut candidates = vec![];
    let mut rectangles = vec![false; placed.len()];
    let requested = [grid, min_width, min_space, min_area]
        .iter()
        .filter(|&&n| n > 0)
        .count();
    for (i, occurrence) in placed.iter().enumerate() {
        let (points, path_width) = match &occurrence.shape {
            Element::Polygon { points, .. } => (points, None),
            Element::Path { points, width, .. } | Element::ExtendedPath { points, width, .. } => {
                (points, Some(width.unsigned_abs()))
            }
            _ => {
                report.skipped += 1;
                note(&mut report, "Native circles have no supported checks.");
                continue;
            }
        };
        let (bounds, offset) = measure(points, grid);
        let [l, b, r, t] = bounds;
        let rect = path_width.is_none() && rectangular(points, bounds);
        let mut width = path_width;
        let mut surface = None;
        let mut spacing = false;
        if rect {
            rectangles[i] = true;
            let (dx, dy) = (r.abs_diff(l), t.abs_diff(b));
            width = Some(dx.min(dy));
            surface = Some(u128::from(dx) * u128::from(dy));
            spacing = true;
        } else if path_width.is_none() && (min_area > 0 || min_space > 0) {
            let manhattan = edges(points).all(|(a, b)| a.x == b.x || a.y == b.y);
            if min_area > 0 || manhattan {
                // Reserve work before checking simplicity. Do not silently
                // treat self-crossing contours as their signed shoelace area.
                let n = points.len();
                let cost = n.saturating_mul(n - 1) / 2;
                if cost > work {
                    report.truncated = true;
                    note(&mut report, "Polygon edge-pair budget exhausted.");
                    return report;
                }
                work -= cost;
                if drawing::check_edges(points, true).is_ok() {
                    surface = Some(area(points));
                    spacing = manhattan;
                } else {
                    note(
                        &mut report,
                        "Area and spacing require simple contours within the geometry span limit.",
                    );
                }
            }
        }
        let mut covered = usize::from(grid > 0);
        if min_width > 0 {
            if width.is_some() {
                covered += 1;
            } else {
                note(
                    &mut report,
                    "Width covers paths and axis-aligned rectangles only.",
                );
            }
        }
        if min_area > 0 {
            if surface.is_some() {
                covered += 1;
            } else {
                note(&mut report, "Area covers individual simple polygons only.");
            }
        }
        if min_space > 0 {
            if spacing {
                covered += 1;
                candidates.push((i, bounds));
            } else {
                note(
                    &mut report,
                    "Spacing covers pairs of simple Manhattan polygons only.",
                );
            }
        }
        report.checked += usize::from(covered > 0);
        report.skipped += usize::from(covered < requested);
        let mut mark = |rule, actual, required| {
            report.push(Issue {
                rule,
                elements: vec![i],
                sources: vec![],
                bounds,
                focus: None,
                actual,
                required,
            })
        };
        if offset != 0 && !mark("off_grid", offset, grid) {
            return report;
        }
        if let Some(w) = width
            && w < min_width as u64
            && !mark("width", w as i64, min_width)
        {
            return report;
        }
        if let Some(a) = surface
            && a < min_area as u128
            && !mark("area", a as i64, min_area)
        {
            return report;
        }
    }
    let limit = i128::from(min_space);
    let polygon = |i: usize| {
        let Element::Polygon { points, .. } = &placed[i].shape else {
            unreachable!()
        };
        points.as_slice()
    };
    let complete = scan_pairs(&mut candidates, min_space, |i, j, first, second, lower| {
        let (squared, focus) = if rectangles[i] && rectangles[j] {
            (lower, focus(first, second))
        } else {
            let (a, b) = (polygon(i), polygon(j));
            let cost = a.len().saturating_mul(b.len());
            if cost > work {
                note(&mut report, "Polygon edge-pair budget exhausted.");
                return false;
            }
            work -= cost;
            clearance(a, b, limit)
        };
        squared >= limit * limit
            || report.push(Issue {
                rule: "space",
                elements: vec![i, j],
                sources: vec![],
                bounds: union(first, second),
                focus,
                actual: squared.isqrt() as i64,
                required: min_space,
            })
    });
    report.truncated |= !complete;
    report
}

/// Check the selected cell tree after placement and snapping to its DBU grid.
/// The returned record indices belong to the named source definitions. They
/// must never be used as edit indices in a different displayed cell.
pub fn check(
    layout: &Layout,
    cell: &str,
    [number, datatype]: [u32; 2],
    grid: i64,
    min_width: i64,
    min_space: i64,
    min_area: i64,
) -> Result<Report> {
    let values = [grid, min_width, min_space, min_area];
    if values.iter().any(|&v| v < 0) || values.iter().all(|&v| v == 0) {
        return Err(Failure::new(
            "invalid_request",
            "DRC requires nonnegative thresholds with at least one enabled rule",
        ));
    }
    let placed = layout.placed_shapes_with_sources(
        cell,
        Layer { number, datatype },
        MAX_PLACED,
        MAX_VERTICES,
        MAX_RECORDS,
    )?;
    if placed.is_empty() {
        return Err(Failure::new(
            "invalid_request",
            "No placed material on the selected layer",
        ));
    }
    let mut report = inspect(&placed, grid, min_width, min_space, min_area);
    if report.truncated {
        note(
            &mut report,
            "Incomplete inspection. A work or marker limit was reached.",
        );
    }
    // Only copy a cell name for a reported marker. Reject excessively long
    // labels before making hundreds of copies in the JSON response.
    for issue in &mut report.issues {
        for index in &mut issue.elements {
            let source = &placed[*index];
            let name = &layout.cells[source.cell].name;
            if name.len() > 4096 {
                return Err(Failure::new(
                    "response_limit",
                    "DRC source name exceeds 4096 bytes",
                ));
            }
            issue
                .sources
                .push(format!("{name}#{} @{index}", source.element));
            *index = source.element;
        }
    }
    Ok(report)
}

#[cfg(test)]
mod tests {
    use super::*;
    use layouttk::{Array, PathEnds, Repetition, Transform};

    const L: Layer = Layer {
        number: 3,
        datatype: 4,
    };
    const PAIR: [u32; 2] = [3, 4];

    fn design(elements: Vec<Element>) -> Layout {
        let mut layout = Layout::new("DRC", 1e-9).unwrap();
        layout.add_cell("TOP").unwrap().elements = elements;
        layout
    }

    fn points(vertices: &[(i64, i64)]) -> Vec<Point> {
        vertices.iter().map(|&(x, y)| Point { x, y }).collect()
    }

    fn polygon(vertices: &[(i64, i64)]) -> Element {
        Element::Polygon {
            layer: L,
            points: points(vertices),
        }
    }

    fn rect(x: i64, y: i64, w: i64, h: i64) -> Element {
        polygon(&[(x, y), (x + w, y), (x + w, y + h), (x, y + h)])
    }

    #[test]
    fn spacing_navigation_centers_the_gap_and_preserves_source_bounds() {
        let layout = design(vec![
            rect(-8000, -5950, 16000, 500),
            rect(8060, -5900, 400, 400),
        ]);
        let report = check(&layout, "TOP", PAIR, 0, 0, 100, 0).unwrap();
        let issue = &report.issues[0];
        assert_eq!(issue.actual, 60);
        assert_eq!(issue.bounds, [-8000, -5950, 8460, -5450]);
        assert_eq!(issue.focus, Some([8000, -5730, 8060, -5670]));
        assert_eq!(focus([1, 1, 5, 7], [8, 11, 12, 15]), Some([5, 7, 8, 11]));
        assert_eq!(focus([0, 0, 100, 100], [10, 10, 50, 50]), None);
    }

    #[test]
    fn concave_orthogonal_boundaries_handle_notches_touch_and_containment() {
        let elbow = polygon(&[(0, 0), (60, 0), (60, 10), (10, 10), (10, 80), (0, 80)]);
        for (other, gap) in [
            (rect(30, 40, 10, 20), 20), // Completely inside the bounding box, outside the fill.
            (rect(63, 14, 10, 20), 5),  // True 3-4-5 diagonal to the right tip.
            (rect(10, 30, 5, 5), 0),
            (rect(2, 30, 5, 5), 0),
            (rect(-2, 30, 25, 5), 0),
        ] {
            let layout = design(vec![elbow.clone(), other]);
            let report = check(&layout, "TOP", PAIR, 0, 0, gap + 1, 0).unwrap();
            assert_eq!(
                (report.checked, report.skipped, report.issues.len()),
                (2, 0, 1)
            );
            let issue = &report.issues[0];
            assert_eq!(issue.actual, gap);
            assert_eq!(issue.focus.is_some(), gap > 0);
            assert_eq!(issue.sources, ["TOP#0 @0", "TOP#1 @1"]);
            if gap > 0 {
                assert!(
                    check(&layout, "TOP", PAIR, 0, 0, gap, 0)
                        .unwrap()
                        .issues
                        .is_empty()
                );
            }
        }
    }

    #[test]
    fn half_dbu_squared_area_and_unsupported_shapes_never_hide_coverage() {
        let x = i64::MAX;
        let triangle = polygon(&[(x, 0), (x - 3, 0), (x - 3, 1)]);
        let bowtie = polygon(&[(0, 0), (3, 3), (0, 3), (3, 0)]);
        let circle = Element::Circle {
            layer: L,
            center: Point::default(),
            radius: 1,
        };
        let layout = design(vec![triangle, bowtie, circle]);
        let report = check(&layout, "TOP", PAIR, 0, 0, 0, 2).unwrap();
        assert_eq!(
            (report.checked, report.skipped, report.issues.len()),
            (1, 2, 1)
        );
        assert!(!report.notes.is_empty());
        let issue = &report.issues[0];
        assert_eq!((issue.rule, issue.actual, issue.required), ("area", 1, 2));
        assert!(
            check(&layout, "TOP", PAIR, 0, 0, 0, 1)
                .unwrap()
                .issues
                .is_empty()
        );
        let spacing = check(&layout, "TOP", PAIR, 0, 0, 1, 0).unwrap();
        assert_eq!((spacing.checked, spacing.skipped), (0, 3));
        for threshold in [-1, 0] {
            assert!(
                matches!(check(&layout,"TOP",PAIR,0,0,0,threshold), Err(e) if e.code=="invalid_request")
            );
        }
    }

    #[test]
    fn transformed_absolute_paths_and_irregular_array_occurrences_have_source_ids() {
        let mut layout = design(vec![Element::Reference {
            cell: "WAVE".into(),
            origin: Point { x: 100, y: 300 },
            transform: Transform {
                angle_deg: 90.0,
                reflect_x: true,
                magnification: 2.0,
            },
            array: None,
        }]);
        let leaf = layout.add_cell("WAVE").unwrap();
        leaf.elements.push(Element::Text {
            layer: L,
            origin: Point::default(),
            text: "A".into(),
            style: None,
            text_reference: None,
        });
        leaf.elements.push(Element::Repeated {
            element: Box::new(rect(0, 0, 4, 6)),
            array: Repetition::Offsets(points(&[(8, 0)])),
        });
        for absolute_width in [true, false] {
            leaf.elements.push(Element::ExtendedPath {
                layer: L,
                points: points(&[(0, 0), (20, 5)]),
                width: 5,
                absolute_width,
                ends: PathEnds::HalfWidth,
            });
        }
        let report = check(&layout, "TOP", PAIR, 0, 7, 9, 97).unwrap();
        assert_eq!((report.checked, report.skipped), (4, 2));
        assert_eq!(report.issues.len(), 4);
        assert_eq!(report.issues[0].actual, 96);
        assert_eq!(report.issues[1].bounds, [100, 316, 112, 324]);
        let path = &report.issues[2];
        assert_eq!(
            (path.rule, path.actual, path.bounds),
            ("width", 5, [100, 300, 110, 340])
        );
        assert_eq!(path.sources, ["WAVE#2 @2"]);
        let space = &report.issues[3];
        assert_eq!((space.rule, space.actual), ("space", 8));
        assert_eq!(space.elements, [1, 1]);
        assert_eq!(space.sources, ["WAVE#1 @0", "WAVE#1 @1"]);
    }

    #[test]
    fn huge_arrays_fail_before_expansion_and_unselected_layers_are_pruned() {
        let mut layout = design(vec![Element::Reference {
            cell: "MANY".into(),
            origin: Point::default(),
            transform: Transform::default(),
            array: Some(Repetition::Regular(Array {
                columns: 100_000,
                rows: 100_000,
                column_step: Point { x: 4, y: 0 },
                row_step: Point { x: 0, y: 4 },
            })),
        }]);
        layout
            .add_cell("MANY")
            .unwrap()
            .elements
            .push(rect(0, 0, 1, 1));
        layout.cells[0].elements.push(Element::Path {
            layer: Layer {
                number: 1,
                datatype: 2,
            },
            points: points(&[(0, 0), (1, 2)]),
            width: 1,
        });
        assert!(matches!(check(&layout,"TOP",PAIR,1,0,0,0),Err(e) if e.error.contains("limit")));
        let small = check(&layout, "TOP", [1, 2], 0, 2, 0, 0).unwrap();
        assert_eq!(small.issues[0].sources, ["TOP#1 @0"]);
        assert!(matches!(check(&layout,"TOP",[1,3],1,0,0,0),Err(e) if e.code=="invalid_request"));
    }

    #[test]
    fn simplicity_work_budget_never_becomes_a_clean_report() {
        let points = (0..6000).map(|x| Point { x, y: x % 3 }).collect();
        let layout = design(vec![Element::Polygon { layer: L, points }]);
        let report = check(&layout, "TOP", PAIR, 0, 0, 0, 5).unwrap();
        assert!(report.truncated && !report.notes.is_empty());
    }
}
