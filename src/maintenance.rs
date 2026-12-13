//! Conservative cleanup and placement compression of stored definitions.
use crate::{Array, Element, Error, Layout, Point, Repetition, Result};
use num_bigint::BigInt;
use serde::Serialize;
use std::collections::{BTreeMap, HashMap};

#[derive(Default, Serialize)]
pub struct Report {
    pub records_before: usize,
    pub records_after: usize,
    pub removed_duplicates: usize,
    pub removed_vertices: usize,
    pub compacted_runs: usize,
    pub findings: BTreeMap<&'static str, usize>,
    pub examples: Vec<Finding>,
}

#[derive(Serialize)]
pub struct Finding {
    pub cell: String,
    pub element: Option<usize>,
    pub code: &'static str,
}

impl Report {
    fn found(&mut self, name: &str, element: Option<usize>, code: &'static str) {
        *self.findings.entry(code).or_default() += 1;
        if self.examples.len() < 100 {
            self.examples.push(Finding {
                cell: name.into(),
                element,
                code,
            });
        }
    }
}

fn between(a: Point, b: Point, c: Point) -> bool {
    if !(a.x.min(c.x)..=a.x.max(c.x)).contains(&b.x)
        || !(a.y.min(c.y)..=a.y.max(c.y)).contains(&b.y)
    {
        return false;
    }
    let dx = |x: i64, y: i64| BigInt::from(i128::from(x) - i128::from(y));
    dx(b.x, a.x) * dx(c.y, a.y) == dx(b.y, a.y) * dx(c.x, a.x)
}

fn simplified(points: &[Point]) -> Vec<Point> {
    let mut result = Vec::with_capacity(points.len());
    for &p in points {
        while result.len() >= 2 && between(result[result.len() - 2], result[result.len() - 1], p) {
            result.pop();
        }
        result.push(p);
    }
    while result.len() >= 3
        && between(
            result[result.len() - 2],
            result[result.len() - 1],
            result[0],
        )
    {
        result.pop();
    }
    let mut start = 0;
    while result.len() - start >= 3
        && between(result[result.len() - 1], result[start], result[start + 1])
    {
        start += 1;
    }
    result.drain(..start);
    result
}

// Proper crossings only. Shared endpoints, including keyhole bridges, are not crossings.
fn crossing(points: &[Point], budget: &mut usize) -> Option<bool> {
    fn sign(a: Point, b: Point, c: Point) -> std::cmp::Ordering {
        let diff = |x: i64, y: i64| i128::from(x) - i128::from(y);
        let (x, y, u, v) = (
            diff(b.x, a.x),
            diff(b.y, a.y),
            diff(c.x, a.x),
            diff(c.y, a.y),
        );
        match (x.checked_mul(v), y.checked_mul(u)) {
            (Some(p), Some(q)) => p.cmp(&q),
            _ => (BigInt::from(x) * v).cmp(&(BigInt::from(y) * u)),
        }
    }
    let mut edges: Vec<_> = points
        .iter()
        .copied()
        .zip(points.iter().copied().cycle().skip(1))
        .map(|(a, b)| if a.x <= b.x { (a, b) } else { (b, a) })
        .collect();
    edges.sort_unstable_by_key(|e| e.0.x);
    for (i, &(a, b)) in edges.iter().enumerate() {
        for &(c, d) in &edges[i + 1..] {
            if c.x > b.x {
                break;
            }
            *budget = budget.checked_sub(1)?;
            if c.y.min(d.y) > a.y.max(b.y) || c.y.max(d.y) < a.y.min(b.y) {
                continue;
            }
            let opposite = |a, b, c, d| {
                let side = sign(a, b, c);
                !side.is_eq() && side.reverse() == sign(a, b, d)
            };
            if opposite(a, b, c, d) && opposite(c, d, a, b) {
                return Some(true);
            }
        }
    }
    Some(false)
}

fn delta(a: Point, b: Point) -> Option<Point> {
    Some(Point {
        x: b.x.checked_sub(a.x)?,
        y: b.y.checked_sub(a.y)?,
    })
}

// Only adjacent unadorned instances with identical semantics may share a repetition.
fn step(a: &Element, b: &Element) -> Option<Point> {
    match (a, b) {
        (
            Element::Reference {
                cell: c,
                transform: t,
                origin: p,
                array: None,
            },
            Element::Reference {
                cell: d,
                transform: u,
                origin: q,
                array: None,
            },
        ) if c == d && t == u => delta(*p, *q),
        (
            Element::Circle {
                layer: l,
                center: p,
                radius: r,
            },
            Element::Circle {
                layer: m,
                center: q,
                radius: s,
            },
        ) if l == m && r == s => delta(*p, *q),
        (
            Element::Polygon {
                layer: l,
                points: p,
            },
            Element::Polygon {
                layer: m,
                points: q,
            },
        ) if l == m && p.len() == q.len() => {
            let shift = delta(p[0], q[0])?;
            p.iter()
                .zip(q)
                .all(|(&x, &y)| delta(x, y) == Some(shift))
                .then_some(shift)
        }
        _ => None,
    }
}

fn compact(elements: &mut Vec<Element>, report: &mut Report) -> Result<()> {
    let mut input = std::mem::take(elements).into_iter();
    while let Some(mut first) = input.next() {
        let tail = input.as_slice();
        if let Some(shift) = tail
            .first()
            .and_then(|e| step(&first, e))
            .filter(|p| *p != Point::default())
        {
            let mut columns = 2;
            while columns <= tail.len()
                && columns < u32::MAX as usize
                && step(&tail[columns - 2], &tail[columns - 1]) == Some(shift)
            {
                columns += 1;
            }
            let mut rows = 1;
            let mut row_step = Point::default();
            if let Some(d) = tail
                .get(columns - 1)
                .and_then(|e| step(&first, e))
                .filter(|p| *p != Point::default())
            {
                let at = |i: usize| if i == 0 { &first } else { &tail[i - 1] };
                while rows < u32::MAX as usize
                    && rows < (tail.len() + 1) / columns
                    && (0..columns).all(|i| {
                        step(at((rows - 1) * columns + i), at(rows * columns + i)) == Some(d)
                    })
                {
                    rows += 1;
                    row_step = d;
                }
            }
            if columns * rows >= 3 {
                input.nth(columns * rows - 2);
                first.set_repetition(Some(Repetition::Regular(Array {
                    columns: columns as u32,
                    rows: rows as u32,
                    column_step: shift,
                    row_step,
                })))?;
                report.compacted_runs += 1;
            }
        }
        elements.push(first);
    }
    Ok(())
}

impl Layout {
    /// Scan stored records. Editing flags are explicit, and the caller owns the returned copy.
    pub fn maintenance(
        &self,
        deduplicate: bool,
        simplify: bool,
        optimize: bool,
    ) -> Result<(Layout, Report)> {
        self.validate()?;
        let mut output = self.clone();
        let mut report = Report::default();
        let mut crossing_budget = 10_000_000usize;
        for cell in &mut output.cells {
            let name = &cell.name;
            report.records_before += cell.elements.len();
            if cell.elements.is_empty() {
                report.found(name, None, "empty_cell");
            }
            let mut seen = HashMap::new();
            for (index, mut e) in std::mem::take(&mut cell.elements).into_iter().enumerate() {
                let protected = !e.properties().is_empty();
                let mut shape = e.unadorned_mut();
                if let Element::Repeated { element, .. } = shape {
                    shape = element;
                }
                if let Element::Polygon { points, .. } = shape {
                    if points.len() > 3 {
                        match crossing(points, &mut crossing_budget) {
                            Some(true) => report.found(name, Some(index), "self_crossing"),
                            None => report.found(name, Some(index), "crossing_check_incomplete"),
                            _ => {}
                        }
                    }
                    let clean = simplified(points);
                    if clean.len() < 3 {
                        report.found(name, Some(index), "degenerate_polygon");
                    } else if clean.len() < points.len() {
                        report.found(name, Some(index), "redundant_vertices");
                        if simplify && !protected {
                            report.removed_vertices += points.len() - clean.len();
                            *points = clean;
                        }
                    }
                }
                if let Element::Path { points, width, .. }
                | Element::ExtendedPath { points, width, .. } = shape
                {
                    if *width == 0 {
                        report.found(name, Some(index), "zero_width");
                    }
                    if points.windows(2).any(|w| w[0] == w[1]) {
                        report.found(name, Some(index), "zero_length_edge");
                    }
                }
                let key = serde_json::to_vec(&e).map_err(|e| Error::invalid(e.to_string()))?;
                if let Some(&j) = seen.get(&key) {
                    if cell.elements[j] == e {
                        report.found(name, Some(index), "duplicate_record");
                        if deduplicate && !protected {
                            report.removed_duplicates += 1;
                            continue;
                        }
                    }
                } else {
                    seen.insert(key, cell.elements.len());
                }
                cell.elements.push(e);
            }
            if optimize {
                compact(&mut cell.elements, &mut report)?;
            }
            report.records_after += cell.elements.len();
        }
        output.validate()?;
        Ok((output, report))
    }
}

impl Layout {
    /// Fold identical unannotated non-root definitions, preserving all roots and record order.
    /// Callers explicitly opt into losing the removed definition names.
    pub fn fold_cells(&self) -> Result<(Self, BTreeMap<String, String>)> {
        let mut order = Vec::new();
        self.validate_ordered(false, |i| order.push(i))?;
        let mut output = self.clone();
        let mut aliases = BTreeMap::<String, String>::new();
        let mut known = HashMap::<Vec<u8>, String>::new();
        let mut protected: std::collections::BTreeSet<String> =
            self.summary().top_cells.into_iter().collect();
        for table in &self.table_properties {
            if let crate::TableEntry::CellName(name) = &table.entry {
                protected.insert(name.clone());
            }
        }
        for i in order.into_iter().rev() {
            let definition = &mut output.cells[i];
            for record in &mut definition.elements {
                if let Element::Reference { cell, .. } = record.unadorned_mut()
                    && let Some(name) = aliases.get(cell)
                {
                    cell.clone_from(name);
                }
            }
            if protected.contains(&definition.name)
                || definition.elements.is_empty()
                || !definition.properties.is_empty()
                || !definition.name_properties.is_empty()
                || definition
                    .elements
                    .iter()
                    .any(|e| !e.properties().is_empty())
            {
                continue;
            }
            let key = serde_json::to_vec(&definition.elements)
                .map_err(|e| Error::invalid(e.to_string()))?;
            if let Some(name) = known.get(&key) {
                aliases.insert(definition.name.clone(), name.clone());
            } else {
                known.insert(key, definition.name.clone());
            }
        }
        output.cells.retain(|c| !aliases.contains_key(&c.name));
        output.validate()?;
        Ok((output, aliases))
    }
}

impl Layout {
    /// Snap stored coordinates and repetition vectors, preserving physical units, widths and radii.
    /// Reject a newly collapsed edge or axis. Nested non-cardinal transforms still need a placed audit.
    pub fn snap_coordinates(&self, grid_dbu: u32) -> Result<Self> {
        if grid_dbu == 0 {
            return Err(Error::invalid("grid pitch must be positive"));
        }
        let pitch = i128::from(grid_dbu);
        let output = self.map_grid_dimensions(
            self.dbu_meters,
            false,
            |value, field| {
                if !matches!(field, "x" | "y") {
                    return Ok(value);
                }
                let n = i128::from(value);
                let rounded = n.signum() * ((n.abs() + pitch / 2) / pitch) * pitch;
                i64::try_from(rounded).map_err(|_| Error::invalid("snapped coordinate exceeds i64"))
            },
            |v, _| Ok(v),
        )?;
        for cell in &output.cells {
            for (idx, e) in cell.elements.iter().enumerate() {
                let (shape, rep) = match e.unadorned() {
                    Element::Repeated { element, array } => (element.as_ref(), Some(array)),
                    r @ Element::Reference { array, .. } => (r, array.as_ref()),
                    other => (other, None),
                };
                let zero_edge = match shape {
                    Element::Polygon { points, .. }
                    | Element::Path { points, .. }
                    | Element::ExtendedPath { points, .. } => {
                        points.windows(2).any(|p| p[0] == p[1])
                    }
                    _ => false,
                };
                let zero_step = match rep {
                    Some(Repetition::Regular(a)) => {
                        (a.columns > 1 && a.column_step == Point::default())
                            || (a.rows > 1 && a.row_step == Point::default())
                    }
                    Some(Repetition::Offsets(v)) => v.contains(&Point::default()),
                    None => false,
                };
                if zero_edge || zero_step {
                    return Err(Error::invalid(format!(
                        "cell {:?} element {idx}: zero-length edge or repetition step after snap",
                        cell.name
                    )));
                }
            }
        }
        Ok(output)
    }
}
