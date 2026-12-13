//! A side-coupled microring on one core layer. No PDK or port assumptions.
use crate::{Failure, Result, drawing::MAX_VERTICES};
use layouttk::{Element, Layer, Point, geometry};

fn invalid(reason: impl ToString) -> Failure {
    Failure::new("invalid_edit", reason)
}

pub fn ring(
    [number, datatype]: [u32; 2],
    [x, y]: [i64; 2],
    radius: i64,
    width: i64,
    gap: i64,
    length: i64,
) -> Result<Vec<Element>> {
    if width <= 0 || width % 2 != 0 || length <= 0 || length % 2 != 0 {
        return Err(invalid("Width and bus length must be positive even DBU"));
    }
    if radius <= width / 2 || gap <= 0 {
        return Err(invalid(
            "Radius must exceed half the width and gap must be positive",
        ));
    }
    let outer = radius
        .checked_add(width / 2)
        .filter(|&r| r <= length / 2)
        .ok_or_else(|| invalid("Bus length must span the outer ring diameter"))?;
    let inner = radius - width / 2;
    let height = 2 * i128::from(outer) + i128::from(gap) + i128::from(width);
    if length > 1 << 41 || height > 1 << 41 {
        return Err(invalid("Ring and bus span exceeds 2^41 DBU"));
    }
    let layer = Layer { number, datatype };
    let coordinate =
        |v: i128| i64::try_from(v).map_err(|_| invalid("Bus coordinate exceeds i64 DBU"));
    let bus_top = i128::from(y) - i128::from(outer) - i128::from(gap);
    let bus = geometry::rectangle(
        Point {
            x: coordinate(i128::from(x) - i128::from(length / 2))?,
            y: coordinate(bus_top - i128::from(width))?,
        },
        Point {
            x: coordinate(i128::from(x) + i128::from(length / 2))?,
            y: coordinate(bus_top)?,
        },
    )
    .map_err(invalid)?;

    // Same sampler as Python's ring_bus. Quarter-circle endpoints are exact,
    // including the bottom of the ring that defines the coupling gap.
    let too_many = || invalid("Ring exceeds 4096 vertices per quadrant at 0.25 DBU tolerance");
    // A chord with sagitta <= 0.25 has length <= sqrt(2r). The endpoints
    // of a quarter are sqrt(2)*r apart, so it requires at least sqrt(r) chords.
    if outer > (MAX_VERTICES as i64).pow(2) {
        return Err(too_many());
    }
    let circle = |r: i64| -> Result<geometry::Ring> {
        let mut points =
            geometry::ellipse(Point { x, y }, r as f64, r as f64, 0.25).map_err(invalid)?;
        points.push(points[0]);
        Ok(points)
    };
    let outer = circle(outer)?;
    let inner = circle(inner)?;
    let a = (outer.len() - 1) / 4;
    let b = (inner.len() - 1) / 4;
    if a + b + 2 > MAX_VERTICES {
        return Err(too_many());
    }

    // Share both endpoints at each seam. The reversed inner arc keeps the
    // middle empty without using a hole contour as an independent polygon.
    let mut shapes = Vec::with_capacity(5);
    for i in 0..4 {
        let mut points = Vec::with_capacity(a + b + 2);
        points.extend_from_slice(&outer[i * a..=(i + 1) * a]);
        points.extend(inner[i * b..=(i + 1) * b].iter().rev().copied());
        shapes.push(Element::Polygon { layer, points });
    }
    shapes.push(Element::Polygon { layer, points: bus });
    Ok(shapes)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::drawing::check_edges;

    fn polygon(shape: &Element) -> &geometry::Ring {
        let Element::Polygon { points, .. } = shape else {
            panic!("ring components must be filled polygons");
        };
        points
    }

    #[test]
    fn translated_ring_has_an_open_center_and_exact_gap_to_the_bus() {
        let [x, y] = [-123, 456];
        let pieces = ring([8, 3], [x, y], 5000, 500, 200, 16000).unwrap();
        assert_eq!(pieces.len(), 5);
        for shape in &pieces {
            assert_eq!(
                shape.layer(),
                Some(Layer {
                    number: 8,
                    datatype: 3
                })
            );
            check_edges(polygon(shape), true).unwrap();
        }
        let bus = polygon(&pieces[4]);
        assert_eq!(
            geometry::axis_aligned_rect(bus),
            Some((
                Point {
                    x: x - 8000,
                    y: y - 5950
                },
                Point {
                    x: x + 8000,
                    y: y - 5450
                },
            ))
        );
        let core: Vec<_> = pieces[..4].iter().map(polygon).cloned().collect();
        let bottom = core.iter().flatten().map(|point| point.y).min().unwrap();
        assert_eq!(bottom - bus[2].y, 200);
        let center = Point { x, y };
        let outer = geometry::ellipse(center, 5250., 5250., 0.25).unwrap();
        let mut inner = geometry::ellipse(center, 4750., 4750., 0.25).unwrap();
        inner.reverse();
        let delta = geometry::boolean(&core, &[outer, inner], geometry::BooleanOp::Xor).unwrap();
        assert!(delta.is_empty());
    }

    #[test]
    fn narrow_rings_and_one_dbu_inner_radius_share_cardinal_seams() {
        for radius in [2, 3, 10, 5000] {
            for width in [2, 2 * (radius - 1)] {
                let diameter = 2 * radius + width;
                let pieces = ring([1, 0], [0, 0], radius, width, 1, diameter).unwrap();
                for i in 0..4 {
                    let quadrant = polygon(&pieces[i]);
                    check_edges(quadrant, true).unwrap();
                    let next = polygon(&pieces[(i + 1) % 4]);
                    assert!(quadrant.contains(&next[0]));
                    assert!(quadrant.contains(next.last().unwrap()));
                }
            }
        }
    }

    #[test]
    fn bad_dimensions_excessive_sampling_and_overflow_fail_before_insertion() {
        for (radius, width, gap, length) in [
            (2, 0, 1, 6),
            (2, 3, 1, 8),
            (2, 4, 1, 8),
            (2, 2, 0, 6),
            (2, 2, 1, 4),
            (2, 2, 1, 7),
            (2, 2, i64::MAX, 6),
            (2, 2, 1, (1 << 41) + 2),
            (i64::MAX, 2, 1, i64::MAX - 1),
            (4_000_000, 2, 1, 8_000_002),
        ] {
            assert!(ring([1, 0], [0, 0], radius, width, gap, length).is_err());
        }
        for origin in [[i64::MIN, 0], [i64::MAX, 0], [0, i64::MIN], [0, i64::MAX]] {
            assert!(ring([1, 0], origin, 2, 2, 1, 6).is_err());
        }
        ring([1, 0], [i64::MAX - 3, i64::MIN + 6], 2, 2, 1, 6).unwrap();
    }
}
