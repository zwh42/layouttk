// Hobby tension/curl equations adapted from gdspy/gdspy/hobby.py.
// Copyright 2009 Lucas Heitzmann Gabrielli. Boost Software License 1.0.
// Reference: J. D. Hobby, "Smooth, easy to compute interpolating splines"
// (1986), doi:10.1007/BF02187690.
use super::{Error, Result, Vec2};
use std::f64::consts::{PI, TAU};

pub struct HobbyOptions<'a> {
    pub angles: &'a [Option<f64>],
    pub tension_in: &'a [f64],
    pub tension_out: &'a [f64],
    pub initial_curl: f64,
    pub final_curl: f64,
    pub cycle: bool,
}

fn solve_tri(lower: &[f64], diag: &[f64], upper: &[f64], rhs: &[f64]) -> Result<Vec<f64>> {
    let mut d = diag.to_vec();
    let mut x = rhs.to_vec();
    for i in 1..d.len() {
        if d[i - 1] == 0. {
            return Err(Error::invalid("singular Hobby tangent system"));
        }
        let factor = lower[i] / d[i - 1];
        d[i] -= factor * upper[i - 1];
        x[i] -= factor * x[i - 1];
    }
    for i in (0..d.len()).rev() {
        if i + 1 < d.len() {
            x[i] -= upper[i] * x[i + 1];
        }
        x[i] /= d[i];
        if !x[i].is_finite() {
            return Err(Error::invalid("singular Hobby tangent system"));
        }
    }
    Ok(x)
}

/// Compute the pair of cubic Bézier control points for every interpolated span.
/// Eliminating each incoming tangent leaves a (cyclic) tridiagonal system.
pub fn hobby_controls(points: &[Vec2], opt: &HobbyOptions<'_>) -> Result<Vec<[Vec2; 2]>> {
    let n = points.len();
    let tin = opt.tension_in;
    let tout = opt.tension_out;
    if n < (if opt.cycle { 3 } else { 2 })
        || n > super::MAX_SAMPLES
        || opt.angles.len() != n
        || tin.len() != n
        || tout.len() != n
        || !points.iter().all(|p| p.finite())
        || !tin.iter().chain(tout).all(|v| v.is_finite() && *v > 0.)
        || !opt.angles.iter().flatten().all(|v| v.is_finite())
        || ![opt.initial_curl, opt.final_curl]
            .iter()
            .all(|v| v.is_finite() && *v >= 0.)
    {
        return Err(Error::invalid(
            "invalid Hobby knots, angles, curls or tensions",
        ));
    }
    // A prescribed tangent is a boundary for the mock-curvature equations.
    // Rotate a constrained cycle to that tangent, then solve independent spans.
    if opt.cycle
        && let Some(first) = opt.angles.iter().position(Option::is_some)
    {
        let indices: Vec<_> = (0..=n).map(|i| (i + first) % n).collect();
        let pts: Vec<_> = indices.iter().map(|&i| points[i]).collect();
        let angles: Vec<_> = indices.iter().map(|&i| opt.angles[i]).collect();
        let ti: Vec<_> = indices.iter().map(|&i| tin[i]).collect();
        let to: Vec<_> = indices.iter().map(|&i| tout[i]).collect();
        let mut result = hobby_controls(
            &pts,
            &HobbyOptions {
                angles: &angles,
                tension_in: &ti,
                tension_out: &to,
                cycle: false,
                ..*opt
            },
        )?;
        result.rotate_right(first);
        return Ok(result);
    }
    if !opt.cycle && opt.angles[1..n - 1].iter().any(Option::is_some) {
        let mut result = Vec::with_capacity(n - 1);
        let mut start = 0;
        for end in 1..n {
            if end == n - 1 || opt.angles[end].is_some() {
                let r = start..=end;
                result.extend(hobby_controls(
                    &points[r.clone()],
                    &HobbyOptions {
                        angles: &opt.angles[r.clone()],
                        tension_in: &tin[r.clone()],
                        tension_out: &tout[r],
                        ..*opt
                    },
                )?);
                start = end;
            }
        }
        return Ok(result);
    }
    let count = if opt.cycle { n } else { n - 1 };
    let mut delta = vec![0.; n];
    let mut dist = vec![0.; n];
    for i in 0..count {
        let v = points[(i + 1) % n] - points[i];
        delta[i] = v.angle();
        dist[i] = v.norm();
        if dist[i] == 0. || !dist[i].is_finite() {
            return Err(Error::invalid("coincident or nonfinite Hobby span"));
        }
    }
    if !opt.cycle {
        delta[n - 1] = delta[n - 2];
    }
    let wrap = |v: f64| (v + PI).rem_euclid(TAU) - PI;
    let turns: Vec<_> = (0..n)
        .map(|i| wrap(delta[i] - delta[(i + n - 1) % n]))
        .collect();
    let mut lower = vec![0.; n];
    let mut diag = vec![0.; n];
    let mut upper = vec![0.; n];
    let mut rhs = vec![0.; n];
    for i in 0..n {
        let prev = (i + n - 1) % n;
        let next = (i + 1) % n;
        if let Some(angle) = opt.angles[i] {
            diag[i] = 1.;
            rhs[i] = angle - delta[i];
        } else if n == 2 && opt.angles.iter().all(Option::is_none) {
            diag[i] = 1.;
        } else if !opt.cycle && i == 0 {
            let t = tout[0].powi(3);
            let c = opt.initial_curl * tin[1].powi(3);
            diag[i] = t * (1. - 3. * tin[1]) - c;
            let d = t - c * (1. - 3. * tout[0]);
            upper[i] = -d;
            rhs[i] = d * turns[1];
        } else if !opt.cycle && i == n - 1 {
            let t = tin[i].powi(3);
            let c = opt.final_curl * tout[prev].powi(3);
            lower[i] = t - c * (1. - 3. * tin[i]);
            diag[i] = c - t * (1. - 3. * tout[prev]);
        } else {
            let a = dist[i] * tin[next] * tin[i].powi(2);
            let d = -dist[prev] * tout[prev] * tout[i].powi(2);
            let b = d * (1. - 3. * tin[next]);
            let c = a * (1. - 3. * tout[prev]);
            lower[i] = a;
            diag[i] = b - c;
            upper[i] = -d;
            rhs[i] = c * turns[i] + d * turns[next];
        }
    }
    let theta = if opt.cycle {
        // Remove corner entries, solve twice and apply a rank-one correction.
        let alpha = upper[n - 1];
        let beta = lower[0];
        let gamma = -diag[0];
        diag[0] -= gamma;
        diag[n - 1] -= alpha * beta / gamma;
        let mut u = vec![0.; n];
        u[0] = gamma;
        u[n - 1] = alpha;
        let mut x = solve_tri(&lower, &diag, &upper, &rhs)?;
        let z = solve_tri(&lower, &diag, &upper, &u)?;
        let factor = (x[0] + beta * x[n - 1] / gamma) / (1. + z[0] + beta * z[n - 1] / gamma);
        for i in 0..n {
            x[i] -= factor * z[i];
        }
        x
    } else {
        solve_tri(&lower, &diag, &upper, &rhs)?
    };
    let c = (3. - 5_f64.sqrt()) / 2.;
    (0..count)
        .map(|i| {
            let j = (i + 1) % n;
            let t = theta[i];
            let p = -turns[j] - theta[j];
            let (st, ct) = t.sin_cos();
            let (sp, cp) = p.sin_cos();
            let alpha = 2_f64.sqrt() * (st - sp / 16.) * (sp - st / 16.) * (ct - cp);
            let a = (2. + alpha) / (1. + (1. - c) * ct + c * cp) / (3. * tout[i]);
            let b = (2. - alpha) / (1. + (1. - c) * cp + c * ct) / (3. * tin[j]);
            let pair = [
                points[i] + Vec2::polar(delta[i] + t) * (dist[i] * a),
                points[j] - Vec2::polar(delta[j] + theta[j]) * (dist[i] * b),
            ];
            if pair.iter().all(|p| p.finite()) {
                Ok(pair)
            } else {
                Err(Error::invalid("nonfinite Hobby controls"))
            }
        })
        .collect()
}
