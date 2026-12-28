//! Guarded editing in a cell definition's integer DBU. Never use a viewport
//! outline (placed, clipped, rounded, or simplified) as the source of an edit.
use crate::{Element, Error, Layer, Layout, Point, Result};
use serde::{Deserialize, Serialize};
use std::{cmp::Ordering, collections::BTreeSet};

/// Fits one conventional GDSII XY record including its closing point.
pub const MAX_VERTICES: usize = 8190;

/// One concrete occurrence, in the same format as a spatial selection hit.
/// Triples run from a true top to the polygon, in order. Every triple holds
/// the containing cell, stored record index and zero-based repetition ordinal.
pub type PolygonPath = Vec<(String, usize, u64)>;

/// The result of isolating one occurrence. The path is absent on deletion.
/// An edit may renumber later records. Query again before a subsequent edit.
#[derive(Debug, Clone, Serialize, PartialEq, Eq)]
pub struct InstanceEdit {
    pub cell: String,
    pub element: usize,
    pub created_cells: Vec<String>,
    pub split_groups: usize,
    pub path: Option<PolygonPath>,
}

/// A replacement or deletion must match the original ordered local vertices
/// and numeric layer. An add appends a new simple polygon to the named cell.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
#[serde(tag = "action", rename_all = "snake_case", deny_unknown_fields)]
pub enum PolygonEdit {
    Add {
        cell: String,
        layer: [u32; 2],
        points: Vec<[i64; 2]>,
    },
    Replace {
        cell: String,
        element: usize,
        layer: [u32; 2],
        expected: Vec<[i64; 2]>,
        points: Vec<[i64; 2]>,
    },
    Delete {
        cell: String,
        element: usize,
        layer: [u32; 2],
        expected: Vec<[i64; 2]>,
    },
}

impl PolygonEdit {
    pub fn cell(&self) -> &str {
        match self {
            Self::Add { cell, .. } | Self::Replace { cell, .. } | Self::Delete { cell, .. } => cell,
        }
    }
    pub fn element(&self) -> Option<usize> {
        match self {
            Self::Add { .. } => None,
            Self::Replace { element, .. } | Self::Delete { element, .. } => Some(*element),
        }
    }
}

/// The raw source record. Changing a referenced cell or a repeated record
/// affects all its placements, including placements outside the visible area.
#[derive(Debug, Serialize, PartialEq, Eq)]
pub struct PolygonInfo {
    pub cell: String,
    pub element: usize,
    pub layer: [u32; 2],
    pub points: Vec<[i64; 2]>,
    pub referenced: bool,
    pub repeated: bool,
    pub properties: usize,
}

fn orient([x, y]: [i64; 2], b: [i64; 2], c: [i64; 2]) -> Ordering {
    let dx = |p: [i64; 2]| i128::from(p[0]) - i128::from(x);
    let dy = |p: [i64; 2]| i128::from(p[1]) - i128::from(y);
    // A signed difference needs 65 bits. Compare the two products without
    // subtracting them or narrowing coordinates near the i64 extremes.
    let (a, b, c, d) = (dx(b), dy(c), dy(b), dx(c));
    match (a.checked_mul(b), c.checked_mul(d)) {
        (Some(lhs), Some(rhs)) => lhs.cmp(&rhs),
        _ => (num_bigint::BigInt::from(a) * b).cmp(&(num_bigint::BigInt::from(c) * d)),
    }
}

fn validate(points: &[[i64; 2]]) -> Result<Vec<Point>> {
    let n = points.len();
    if !(3..=MAX_VERTICES).contains(&n) {
        return Err(Error::invalid("a simple polygon needs 3..8190 vertices"));
    }
    let mut seen = BTreeSet::new();
    let mut edges = Vec::with_capacity(n);
    for (i, &p) in points.iter().enumerate() {
        if !seen.insert(p) {
            return Err(Error::invalid(format!(
                "duplicate vertex {}. Do not repeat the closing point",
                i + 1
            )));
        }
        let a = points[(i + n - 1) % n];
        let b = points[(i + 1) % n];
        if orient(a, p, b) == Ordering::Equal && !(a.min(b) < p && p < a.max(b)) {
            return Err(Error::invalid(format!(
                "overlapping edges at vertex {}",
                i + 1
            )));
        }
        edges.push((
            p[0].min(b[0]),
            p[0].max(b[0]),
            p[1].min(b[1]),
            p[1].max(b[1]),
            i,
        ));
    }
    edges.sort_unstable();
    for (k, &(_, right, low, high, i)) in edges.iter().enumerate() {
        let (a, b) = (points[i], points[(i + 1) % n]);
        for &(left, _, lo, hi, j) in &edges[k + 1..] {
            if left > right {
                break;
            }
            if lo > high || hi < low || (i + 1) % n == j || (j + 1) % n == i {
                continue;
            }
            let (c, d) = (points[j], points[(j + 1) % n]);
            let straddles = |p, q, r, s| {
                let a = orient(p, q, r);
                let b = orient(p, q, s);
                a == Ordering::Equal || b == Ordering::Equal || a != b
            };
            if straddles(a, b, c, d) && straddles(c, d, a, b) {
                return Err(Error::invalid(format!(
                    "polygon edges {} and {} cross or touch",
                    i + 1,
                    j + 1
                )));
            }
        }
    }
    Ok(points.iter().map(|&[x, y]| Point { x, y }).collect())
}

impl Layout {
    pub(crate) fn replacement(&self, change: &PolygonEdit) -> Result<Option<Vec<Point>>> {
        let (cell, element, layer, expected) = match change {
            PolygonEdit::Replace {
                cell,
                element,
                layer,
                expected,
                ..
            }
            | PolygonEdit::Delete {
                cell,
                element,
                layer,
                expected,
            } => (cell, *element, *layer, expected),
            PolygonEdit::Add { .. } => {
                return Err(Error::invalid("an occurrence requires an existing polygon"));
            }
        };
        let info = self.stored_polygon(cell, element, false)?;
        if info.layer != layer || &info.points != expected {
            return Err(Error::invalid(format!(
                "stale polygon {cell:?} #{element}: layer or vertices differ"
            )));
        }
        if let PolygonEdit::Replace { points, .. } = change {
            Ok(Some(validate(points)?))
        } else {
            Ok(None)
        }
    }
    /// Whether any other definition refers to this cell. Even one placement
    /// can affect another root or a whole array.
    pub fn cell_is_referenced(&self, name: &str) -> bool {
        self.cells
            .iter()
            .flat_map(|c| &c.elements)
            .any(|e| matches!(e.unadorned(),Element::Reference{cell,..} if cell==name))
    }

    /// Obtain the exact source coordinates for polygon properties and guards.
    pub fn polygon_info(&self, cell: &str, element: usize) -> Result<PolygonInfo> {
        self.stored_polygon(cell, element, self.cell_is_referenced(cell))
    }

    pub(crate) fn stored_polygon(
        &self,
        cell: &str,
        element: usize,
        referenced: bool,
    ) -> Result<PolygonInfo> {
        let record = self
            .cells
            .iter()
            .find(|c| c.name == cell)
            .and_then(|c| c.elements.get(element))
            .ok_or_else(|| {
                Error::invalid(format!("unknown cell or element {cell:?} #{element}"))
            })?;
        let (shape, repeated) = match record.unadorned() {
            Element::Repeated { element, .. } => (element.as_ref(), true),
            other => (other, false),
        };
        let Element::Polygon { layer, points } = shape else {
            return Err(Error::invalid(format!(
                "{cell:?} #{element} is not a polygon"
            )));
        };
        if points.len() > MAX_VERTICES {
            return Err(Error::invalid(
                "polygon editor supports at most 8190 vertices",
            ));
        }
        Ok(PolygonInfo {
            cell: cell.to_owned(),
            element,
            layer: [layer.number, layer.datatype],
            points: points.iter().map(|p| [p.x, p.y]).collect(),
            repeated,
            referenced,
            properties: record.properties().len(),
        })
    }

    /// Apply one definition edit. Returns the affected zero-based index before
    /// any deletion. Replacing vertices preserves the record's properties and
    /// repetition. Failure leaves the layout unchanged.
    pub fn edit_polygon(&mut self, change: &PolygonEdit) -> Result<usize> {
        let name = change.cell();
        let index = self
            .cells
            .iter()
            .position(|cell| cell.name == name)
            .ok_or_else(|| Error::invalid(format!("unknown cell {name:?}")))?;
        match change {
            PolygonEdit::Add {
                layer: [number, datatype],
                points,
                ..
            } => {
                let layer = Layer {
                    number: *number,
                    datatype: *datatype,
                };
                let points = validate(points)?;
                let records = &mut self.cells[index].elements;
                let element = records.len();
                records.push(Element::Polygon { layer, points });
                Ok(element)
            }
            PolygonEdit::Replace { element, .. } | PolygonEdit::Delete { element, .. } => {
                let vertices = self.replacement(change)?;
                let records = &mut self.cells[index].elements;
                if let Some(vertices) = vertices {
                    let record = records[*element].unadorned_mut();
                    let shape = match record {
                        Element::Repeated { element, .. } => element.as_mut(),
                        other => other,
                    };
                    let Element::Polygon { points, .. } = shape else {
                        unreachable!("checked polygon")
                    };
                    *points = vertices;
                } else {
                    records.remove(*element);
                }
                Ok(*element)
            }
        }
    }
}
