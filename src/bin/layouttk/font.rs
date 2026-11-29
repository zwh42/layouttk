use std::collections::BTreeMap;

use layouttk::Point;
use layouttk::geometry::{Region, Ring};

use super::CliResult;

// The same gdspy mask glyphs are used by the Python API. See NOTICE.
const GLYPHS: &str = include_str!("../../../python/layouttk/_font.json");

pub(super) fn polygon_text(
    text: &str,
    size: f64,
    origin: Point,
    horizontal: bool,
    angle_deg: f64,
) -> CliResult<Region> {
    if !size.is_finite() || size <= 0.0 || !angle_deg.is_finite() {
        return Err("size must be positive and finite, and angle_deg finite".into());
    }
    let glyphs: BTreeMap<char, Vec<Vec<[i64; 2]>>> = serde_json::from_str(GLYPHS)?;
    let angle = angle_deg.rem_euclid(360.0);
    let (mut s, mut c) = angle.to_radians().sin_cos();
    if angle % 90.0 == 0.0 {
        s = s.round();
        c = c.round();
    }
    let scale = size / 9.0;
    let (mut pen_x, mut pen_y) = (0_i64, 0_i64);
    let mut output = Vec::new();
    let mut remaining = 1_000_000_usize;
    let snap = |delta: f64, base: i64| {
        let value = delta.round_ties_even();
        let limit = 2_f64.powi(64);
        if !value.is_finite() || value.abs() >= limit {
            return Err("polygon text exceeds the signed 64-bit DBU range");
        }
        i64::try_from(value as i128 + i128::from(base))
            .map_err(|_| "polygon text exceeds the signed 64-bit DBU range")
    };
    for ch in text.chars() {
        match ch {
            '\n' => {
                if horizontal {
                    (pen_x, pen_y) = (0, pen_y - 11);
                } else {
                    (pen_x, pen_y) = (pen_x + 8, 0);
                }
            }
            '\t' => {
                if horizontal {
                    pen_x += 32 - (pen_x + 8).rem_euclid(32);
                } else {
                    pen_y -= 11 + (pen_y - 22).rem_euclid(44);
                }
            }
            other => {
                if let Some(rings) = glyphs.get(&other) {
                    for points in rings {
                        remaining = remaining
                            .checked_sub(points.len())
                            .ok_or("polygon text vertex budget exceeded")?;
                        let mut ring = Ring::with_capacity(points.len());
                        for &[x, y] in points {
                            let x = (x + pen_x) as f64 * scale;
                            let y = (y + pen_y) as f64 * scale;
                            let p = Point {
                                x: snap(c * x - s * y, origin.x)?,
                                y: snap(s * x + c * y, origin.y)?,
                            };
                            if ring.last() != Some(&p) {
                                ring.push(p);
                            }
                        }
                        if ring.len() > 1 && ring.first() == ring.last() {
                            ring.pop();
                        }
                        if ring.len() < 3 || area_is_zero(&ring) {
                            return Err("glyph collapses on the integer grid; increase size".into());
                        }
                        output.push(ring);
                    }
                }
                if horizontal {
                    pen_x += 8;
                } else {
                    pen_y -= 11;
                }
            }
        }
    }
    Ok(output)
}

fn area_is_zero(ring: &[Point]) -> bool {
    use num_bigint::BigInt;
    use num_traits::Zero;
    ring.iter()
        .zip(ring.iter().cycle().skip(1))
        .map(|(a, b)| BigInt::from(a.x) * b.y - BigInt::from(a.y) * b.x)
        .sum::<BigInt>()
        .is_zero()
}
