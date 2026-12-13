//! Exact local edits on stored vertices and path centerlines.
//! Only the final stored coordinates must fit i64. Pitches multiplied by a
//! column index, the undo of i64::MIN and pivot-relative offsets can exceed it.
use super::{Delta, MAX_HISTORY_BYTES, MAX_SELECTION, invalid, payload_bytes};
use crate::{Failure, Result};
use layouttk::{Element, Layer, Point};

fn vertices(record: &Element) -> &[Point] {
    match record.unadorned() {
        Element::Polygon { points, .. }
        | Element::Path { points, .. }
        | Element::ExtendedPath { points, .. } => points,
        _ => unreachable!("selection checked before computing the pivot"),
    }
}

fn double_center(records: &[Element], elements: &[usize]) -> [i128; 2] {
    let mut low = Point {
        x: i64::MAX,
        y: i64::MAX,
    };
    let mut high = Point {
        x: i64::MIN,
        y: i64::MIN,
    };
    for p in elements.iter().flat_map(|&i| vertices(&records[i])) {
        low.x = low.x.min(p.x);
        low.y = low.y.min(p.y);
        high.x = high.x.max(p.x);
        high.y = high.y.max(p.y);
    }
    [
        i128::from(low.x) + i128::from(high.x),
        i128::from(low.y) + i128::from(high.y),
    ]
}

// A quarter turn maps grid points to grid points when both center coordinates
// are integers or both are half-integers. For a mixed center choose the
// neighboring integer with the same parity as the other coordinate. After a
// turn the half-grid offset changes axis or sign, and that same pivot wins.
fn rotation_center([x, y]: [i128; 2]) -> [i128; 2] {
    let align = |odd: i128, even: i128| {
        if (odd - 1 - even).rem_euclid(4) == 0 {
            odd - 1
        } else {
            odd + 1
        }
    };
    match (x.rem_euclid(2), y.rem_euclid(2)) {
        (0, 1) => [x, align(y, x)],
        (1, 0) => [align(x, y), y],
        _ => [x, y],
    }
}

#[derive(Clone, Copy)]
pub enum Motion {
    Translate(i128, i128),
    // Pivots are doubled DBU and can fall midway between grid lines.
    RotateCcw(i128, i128),
    RotateCw(i128, i128),
    FlipX(i128),
    FlipY(i128),
}

impl Motion {
    pub fn inverse(self) -> Self {
        match self {
            Self::Translate(dx, dy) => Self::Translate(-dx, -dy),
            Self::RotateCcw(x, y) => Self::RotateCw(x, y),
            Self::RotateCw(x, y) => Self::RotateCcw(x, y),
            reflection => reflection,
        }
    }

    fn project(self, p: Point) -> (i128, i128) {
        let (x, y) = (i128::from(p.x), i128::from(p.y));
        match self {
            Self::Translate(dx, dy) => (x + dx, y + dy),
            Self::RotateCcw(cx, cy) => ((cx + cy) / 2 - y, (cy - cx) / 2 + x),
            Self::RotateCw(cx, cy) => ((cx - cy) / 2 + y, (cx + cy) / 2 - x),
            Self::FlipX(cx) => (cx - x, y),
            Self::FlipY(cy) => (x, cy - y),
        }
    }

    pub fn apply(self, record: &mut Element) -> Result<()> {
        let points = match record.unadorned_mut() {
            Element::Polygon { points, .. }
            | Element::Path { points, .. }
            | Element::ExtendedPath { points, .. } => points,
            _ => unreachable!("selection checked before logging"),
        };
        let narrow = |v: i128| {
            i64::try_from(v).map_err(|_| invalid("Transformed coordinate exceeds signed DBU range"))
        };
        for point in points {
            let (x, y) = self.project(*point);
            *point = Point {
                x: narrow(x)?,
                y: narrow(y)?,
            };
        }
        Ok(())
    }
}

pub fn transform(
    records: &[Element],
    elements: Vec<usize>,
    operation: &str,
    pivot: Option<[i64; 2]>,
) -> Result<Option<Delta>> {
    let center = pivot
        .map(|p| p.map(|v| 2 * i128::from(v)))
        .unwrap_or_else(|| double_center(records, &elements));
    let [cx, cy] = rotation_center(center);
    let motion = match operation {
        "rotate_ccw" => Motion::RotateCcw(cx, cy),
        "rotate_cw" => Motion::RotateCw(cx, cy),
        "flip_x" => Motion::FlipX(center[0]),
        "flip_y" => Motion::FlipY(center[1]),
        _ => {
            return Err(invalid(
                "Operation must be rotate_ccw, rotate_cw, flip_x or flip_y",
            ));
        }
    };
    // A path on its own mirror axis stays unchanged, including vertex order.
    let changed = elements
        .iter()
        .flat_map(|&i| vertices(&records[i]))
        .any(|&p| motion.project(p) != (i128::from(p.x), i128::from(p.y)));
    Ok(changed.then_some(Delta::Transform { elements, motion }))
}

pub fn duplicate(
    records: &[Element],
    elements: &[usize],
    columns: u32,
    rows: u32,
    dx: i64,
    dy: i64,
) -> Result<Vec<Element>> {
    let positions = u64::from(columns) * u64::from(rows);
    if !(2..=MAX_SELECTION as u64).contains(&positions) {
        return Err(invalid(
            "Choose 2 to 4096 grid positions including the original",
        ));
    }
    if (columns > 1 && dx == 0) || (rows > 1 && dy == 0) {
        return Err(invalid("Every repeated axis requires a nonzero pitch"));
    }
    let copies = positions as usize - 1;
    let count = elements.len() * copies;
    if count > MAX_SELECTION {
        return Err(invalid("Duplicate would add more than 4096 records"));
    }
    // Check the full payload before expanding a selection with large properties.
    let bytes: usize = elements
        .iter()
        .map(|&i| size_of::<Element>() + payload_bytes(&records[i], true))
        .sum();
    if bytes > MAX_HISTORY_BYTES / copies {
        return Err(Failure::new(
            "history_limit",
            "Copies exceed the 8 MiB undo budget",
        ));
    }
    let mut appended = Vec::with_capacity(count);
    for row in 0..rows {
        for column in 0..columns {
            if row == 0 && column == 0 {
                continue;
            }
            let motion = Motion::Translate(
                i128::from(column) * i128::from(dx),
                i128::from(row) * i128::from(dy),
            );
            for &i in elements {
                let mut shape = records[i].clone();
                motion.apply(&mut shape)?;
                appended.push(shape);
            }
        }
    }
    Ok(appended)
}

pub fn relayer(
    records: &[Element],
    elements: Vec<usize>,
    [number, datatype]: [u32; 2],
) -> Option<Delta> {
    let target = Layer { number, datatype };
    let changes: Vec<_> = elements
        .into_iter()
        .filter_map(|i| {
            let layer = records[i].layer().expect("editable shapes have a layer");
            (layer != target).then_some((i, layer))
        })
        .collect();
    (!changes.is_empty()).then_some(Delta::Relayer { changes, target })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{drawing, shapes::Action};
    use layouttk::{Property, Transform, geometry};

    #[test]
    fn automatic_pivots_do_not_drift_when_recomputed_after_every_turn() {
        let sequences: &[&[&str]] = &[
            &["rotate_cw", "rotate_ccw"],
            &["rotate_ccw", "rotate_cw"],
            &["rotate_ccw"; 4],
            &["rotate_cw"; 4],
            &["flip_x"; 2],
            &["flip_y"; 2],
        ];
        for x in -4..=1 {
            for y in -4..=1 {
                for width in [2, 3] {
                    for height in [2, 3] {
                        let shape = drawing::draw(
                            "rectangle",
                            [1, 0],
                            vec![[x, y], [x + width, y + height]],
                            None,
                        )
                        .unwrap();
                        for &sequence in sequences {
                            let mut records = vec![shape.clone()];
                            for &op in sequence {
                                let edit = transform(&records, vec![0], op, None).unwrap().unwrap();
                                edit.apply(&mut records, false).unwrap();
                            }
                            assert_eq!(
                                records[0], shape,
                                "{sequence:?} on {x},{y} {width}x{height}"
                            );
                        }
                    }
                }
            }
        }
    }

    #[test]
    fn half_grid_pivots_preserve_exact_centers_when_possible() {
        assert_eq!(rotation_center([-3, 7]), [-3, 7]);
        assert_eq!(rotation_center([-3, 4]), [-4, 4]);
        assert_eq!(rotation_center([-3, 6]), [-2, 6]);
        assert_eq!(rotation_center([-4, 5]), [-4, 4]);
        assert_eq!(rotation_center([-2, 5]), [-2, 6]);
        let shape = drawing::draw("rectangle", [1, 0], vec![[-3, -4], [0, 1]], None).unwrap();
        for (op, expected) in [
            ("flip_x", Point { x: 0, y: -4 }),
            ("flip_y", Point { x: -3, y: 1 }),
            ("rotate_ccw", Point { x: 1, y: -3 }),
        ] {
            let mut records = vec![shape.clone()];
            let edit = transform(&records, vec![0], op, None).unwrap().unwrap();
            edit.apply(&mut records, false).unwrap();
            assert_eq!(vertices(&records[0])[0], expected);
        }
    }

    #[test]
    fn in_place_motion_matches_shared_transform_and_inverts_without_rounding() {
        let pivot = Point { x: -1, y: -1 };
        // An asymmetric range of 2^64 − 2 DBU centered at (-1, -1).
        let points = vec![
            Point { x: i64::MIN, y: -1 },
            Point {
                x: i64::MAX - 1,
                y: -1,
            },
        ];
        let records = vec![Element::Path {
            layer: Layer {
                number: 1,
                datatype: 0,
            },
            points: points.clone(),
            width: 10,
        }];
        for (operation, angle_deg, reflect_x) in [
            ("rotate_ccw", 90., false),
            ("rotate_cw", 270., false),
            ("flip_x", 180., true),
            ("flip_y", 0., true),
        ] {
            let transform = Transform {
                angle_deg,
                reflect_x,
                magnification: 1.0,
            };
            let expected =
                geometry::transform_points(&points, pivot, Point::default(), transform).unwrap();
            let action = Action::Transform {
                elements: vec![0],
                operation: operation.into(),
                pivot: None,
            };
            let delta = action.prepare(&records).unwrap();
            if expected == points {
                assert!(delta.is_none());
                continue;
            }
            let delta = delta.unwrap();
            let mut edited = records.clone();
            delta.apply(&mut edited, false).unwrap();
            assert_eq!(vertices(&edited[0]), expected, "{operation}");
            delta.apply(&mut edited, true).unwrap();
            assert_eq!(edited, records);
        }
    }

    #[test]
    fn large_grid_displacement_can_land_inside_the_dbu_range() {
        let path =
            drawing::draw("path", [1, 0], vec![[i64::MIN, 0], [i64::MIN, 1]], Some(2)).unwrap();
        let copies = duplicate(&[path], &[0], 3, 1, i64::MAX, 0).unwrap();
        assert_eq!(vertices(&copies[0])[0].x, -1);
        assert_eq!(vertices(&copies[1])[0].x, i64::MAX - 1);
    }

    #[test]
    fn grid_budget_checks_all_copied_properties_before_expansion() {
        let mut shape = drawing::draw("rectangle", [1, 0], vec![[0, 0], [10, 10]], None).unwrap();
        shape.set_properties(vec![Property::gds(1, vec![0; 4096])]);
        let err = duplicate(&[shape], &[0], 64, 64, 20, 20).unwrap_err();
        assert_eq!(err.code, "history_limit");
    }
}
