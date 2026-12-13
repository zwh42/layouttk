//! Bounded, exact snap anchors from the same visible records as the frame.
//! Keep the query independent of camera scale. Clients apply a screen-space
//! tolerance during pointer tracking, without a synchronous trip per event.
use layouttk::{Element, Point};
use serde::Serialize;

const MAX_TARGETS: usize = 8192;
const MAX_VISITS: usize = 65_536;

#[derive(Serialize)]
pub struct Targets {
    // [x, y, record index, vertex (0) or midpoint (1)]
    snap_points: Vec<[i64; 4]>,
    snap_truncated: bool,
    #[serde(skip)]
    window: [i64; 4],
    #[serde(skip)]
    remaining: usize,
}

impl Targets {
    pub fn new(window: [i64; 4], omitted: bool) -> Self {
        Self {
            snap_points: Vec::new(),
            snap_truncated: omitted,
            window,
            remaining: MAX_VISITS,
        }
    }

    fn push(&mut self, p: Point, index: usize, kind: i64) {
        let [x0, y0, x1, y1] = self.window;
        if (x0..=x1).contains(&p.x) && (y0..=y1).contains(&p.y) {
            if self.snap_points.len() == MAX_TARGETS {
                self.snap_truncated = true;
                self.remaining = 0;
                return;
            }
            self.snap_points.push([p.x, p.y, index as i64, kind]);
        }
    }

    pub fn collect(&mut self, index: usize, record: &Element) {
        // Path outlines are rendered polygons. Only points on their stored
        // centerline are design coordinates. Never close a path implicitly.
        let (points, mut previous) = match record.unadorned() {
            Element::Polygon { points, .. } => (points, points.last()),
            Element::Path { points, .. } | Element::ExtendedPath { points, .. } => (points, None),
            _ => return,
        };
        for point in points {
            if self.remaining == 0 {
                self.snap_truncated = true;
                break;
            }
            self.remaining -= 1;
            self.push(*point, index, 0);
            if let Some(a) = previous
                && (a.x ^ point.x) & 1 == 0
                && (a.y ^ point.y) & 1 == 0
            {
                let midpoint = Point {
                    x: a.x.midpoint(point.x),
                    y: a.y.midpoint(point.y),
                };
                self.push(midpoint, index, 1);
            }
            previous = Some(point);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use layouttk::{Layer, PathEnds};

    const ALL: [i64; 4] = [i64::MIN, i64::MIN, i64::MAX, i64::MAX];
    const LAYER: Layer = Layer {
        number: 8,
        datatype: 0,
    };

    #[test]
    fn midpoint_is_exact_at_extreme_origins_and_never_rounded() {
        let x = i64::MIN;
        let y = i64::MAX;
        let polygon = Element::Polygon {
            layer: LAYER,
            points: vec![
                Point { x, y },
                Point { x: x + 4, y },
                Point { x: x + 3, y: y - 5 },
                Point { x, y: y - 4 },
            ],
        };
        let mut t = Targets::new(ALL, false);
        t.collect(7, &polygon);
        assert_eq!(t.snap_points.len(), 6);
        assert!(t.snap_points.contains(&[x + 2, y, 7, 1]));
        assert!(t.snap_points.contains(&[x, y - 2, 7, 1]));
        assert!(!t.snap_truncated);
    }

    #[test]
    fn centerline_edge_can_cross_window_with_both_endpoints_outside() {
        let path = Element::ExtendedPath {
            layer: LAYER,
            points: vec![
                Point { x: -20, y: 0 },
                Point { x: 20, y: 0 },
                Point { x: 20, y: 40 },
            ],
            width: 10,
            absolute_width: false,
            ends: PathEnds::Flush,
        };
        let mut t = Targets::new([0, 0, 10, 25], true);
        t.collect(3, &path);
        assert_eq!(t.snap_points, [[0, 0, 3, 1]]);
        assert!(t.snap_truncated);
    }

    #[test]
    fn snap_budgets_do_not_change_the_visible_item_limit() {
        let polygon = Element::Polygon {
            layer: LAYER,
            points: vec![
                Point { x: 0, y: 0 },
                Point { x: 10, y: 0 },
                Point { x: 10, y: 10 },
                Point { x: 0, y: 10 },
            ],
        };
        let mut visible = Targets::new(ALL, false);
        let mut outside = Targets::new([1, 1, 2, 2], false);
        for index in 0..MAX_VISITS / 4 {
            visible.collect(index, &polygon);
            outside.collect(index, &polygon);
        }
        assert_eq!(visible.snap_points.len(), MAX_TARGETS);
        assert!(visible.snap_truncated);
        assert!(outside.snap_points.is_empty());
        assert!(!outside.snap_truncated);
        outside.collect(0, &polygon);
        assert!(outside.snap_truncated);
    }
}
