//! Reversible edits to a single cell definition. Selection order matters to A − B.
//! Only the splice log is sorted, so undo restores every original record index.
mod transforms;

use crate::document::{boolean_eligible, is_editable};
use crate::{Failure, MAX_HISTORY_BYTES, Result, drawing};
use layouttk::{Element, Layer, Point, PropertyValue};
use serde::Serialize;
use std::mem::size_of_val;
use transforms::Motion;

const MAX_SELECTION: usize = 4096;

pub enum Action {
    Append(Element),
    AppendMany(Vec<Element>),
    Transform {
        elements: Vec<usize>,
        operation: String,
        pivot: Option<[i64; 2]>,
    },
    Duplicate {
        elements: Vec<usize>,
        columns: u32,
        rows: u32,
        dx: i64,
        dy: i64,
    },
    Relayer {
        elements: Vec<usize>,
        layer: [u32; 2],
    },
    Reshape {
        element: usize,
        points: Vec<[i64; 2]>,
        width: Option<i64>,
    },
    Translate {
        elements: Vec<usize>,
        dx: i64,
        dy: i64,
    },
    Delete(Vec<usize>),
    Boolean {
        elements: Vec<usize>,
        operation: String,
        layer: [u32; 2],
        keep_originals: bool,
    },
}

pub enum Delta {
    Reshape {
        element: usize,
        before: Contour,
        after: Contour,
    },
    Transform {
        elements: Vec<usize>,
        motion: Motion,
    },
    Relayer {
        changes: Vec<(usize, Layer)>,
        target: Layer,
    },
    Splice {
        removed: Vec<(usize, Element)>,
        appended: Vec<Element>,
        bytes: usize,
    },
}

fn invalid(reason: impl ToString) -> Failure {
    Failure::new("invalid_edit", reason)
}

// Geometry stores no property, cap, extension or layer data in history. These
// stay on the same record even if an edited path changes its vertex count.
#[derive(PartialEq)]
pub struct Contour {
    points: Vec<Point>,
    width: Option<i64>,
}

impl Contour {
    fn read(records: &[Element], element: usize) -> Result<(Self, [u32; 2])> {
        let source = records
            .get(element)
            .ok_or_else(|| invalid("Unknown shape record"))?;
        let (points, width, layer) = match source.unadorned() {
            Element::Polygon { points, layer } => (points, None, layer),
            Element::Path {
                points,
                layer,
                width,
            }
            | Element::ExtendedPath {
                points,
                layer,
                width,
                ..
            } if *width > 0 => (points, Some(*width), layer),
            _ => {
                return Err(invalid(
                    "Select one direct, nonrepeated polygon or positive-width path",
                ));
            }
        };
        if points.len() > drawing::MAX_VERTICES {
            return Err(invalid(
                "Vertex editing is limited to 4096 points per record",
            ));
        }
        Ok((
            Self {
                points: points.clone(),
                width,
            },
            [layer.number, layer.datatype],
        ))
    }

    fn apply(&self, record: &mut Element) {
        match record.unadorned_mut() {
            Element::Polygon { points, .. } => points.clone_from(&self.points),
            Element::Path { points, width, .. } | Element::ExtendedPath { points, width, .. } => {
                points.clone_from(&self.points);
                *width = self.width.expect("validated path width");
            }
            _ => unreachable!("only direct polygons and paths support vertex edits"),
        }
    }
}

pub fn geometry(records: &[Element], element: usize) -> Result<impl Serialize + use<>> {
    #[derive(Serialize)]
    struct Geometry {
        kind: &'static str,
        points: Vec<[i64; 2]>,
        layer: [u32; 2],
        width: Option<i64>,
    }
    let (contour, layer) = Contour::read(records, element)?;
    Ok(Geometry {
        kind: if contour.width.is_some() {
            "path"
        } else {
            "polygon"
        },
        points: contour.points.into_iter().map(|p| [p.x, p.y]).collect(),
        layer,
        width: contour.width,
    })
}

// Account for the owned buffers copied into undo history, including OASIS
// property strings. No source geometry needs to be copied for a translation.
fn value_bytes(value: &PropertyValue) -> usize {
    match value {
        PropertyValue::Binary(b) => b.len(),
        PropertyValue::Ascii(s) | PropertyValue::Name(s) => s.len(),
        PropertyValue::ReferencedString { value, .. } => {
            size_of::<PropertyValue>() + value_bytes(value)
        }
        _ => 0,
    }
}

pub(crate) fn payload_bytes(record: &Element, cloned: bool) -> usize {
    let mut bytes = 0;
    if let Element::Attributed { properties, .. } = record {
        bytes += size_of::<Element>() + size_of_val(properties.as_slice());
        for property in properties {
            bytes += property.name.len()
                + size_of_val(property.values.as_slice())
                + property.values.iter().map(value_bytes).sum::<usize>();
        }
    }
    match record.unadorned() {
        Element::Polygon { points, .. }
        | Element::Path { points, .. }
        | Element::ExtendedPath { points, .. } => {
            let count = if cloned {
                points.len()
            } else {
                points.capacity()
            };
            bytes + count * size_of::<Point>()
        }
        Element::Reference {
            cell, array: None, ..
        } => bytes + cell.len(),
        _ => unreachable!("only editable shapes and single references are logged"),
    }
}

fn selection(records: &[Element], mut elements: Vec<usize>) -> Result<Vec<usize>> {
    if !(1..=MAX_SELECTION).contains(&elements.len()) {
        return Err(invalid("Select 1 to 4096 local shapes"));
    }
    elements.sort_unstable();
    if elements.windows(2).any(|pair| pair[0] == pair[1]) {
        return Err(invalid("Selection contains duplicate records"));
    }
    for &index in &elements {
        if !records.get(index).is_some_and(is_editable) {
            return Err(invalid(format!(
                "Element {index} must be a local, nonrepeated polygon or path"
            )));
        }
    }
    Ok(elements)
}

impl Action {
    pub fn prepare(self, records: &[Element]) -> Result<Option<Delta>> {
        let (indices, appended) = match self {
            Self::Append(shape) => (vec![], vec![shape]),
            Self::AppendMany(shapes) => {
                if shapes.iter().any(|e| !is_editable(e)) {
                    return Err(invalid("Expected local polygons or paths"));
                }
                (vec![], shapes)
            }
            Self::Transform {
                elements,
                operation,
                pivot,
            } => {
                return transforms::transform(
                    records,
                    selection(records, elements)?,
                    &operation,
                    pivot,
                );
            }
            Self::Duplicate {
                elements,
                columns,
                rows,
                dx,
                dy,
            } => {
                let elements = selection(records, elements)?;
                (
                    vec![],
                    transforms::duplicate(records, &elements, columns, rows, dx, dy)?,
                )
            }
            Self::Relayer { elements, layer } => {
                return Ok(transforms::relayer(
                    records,
                    selection(records, elements)?,
                    layer,
                ));
            }
            Self::Reshape {
                element,
                points,
                width,
            } => {
                let (before, _) = Contour::read(records, element)?;
                if points.len() > drawing::MAX_VERTICES {
                    return Err(invalid(
                        "Vertex editing is limited to 4096 points per record",
                    ));
                }
                if width.is_some_and(|w| w <= 0 || before.width.is_none()) {
                    return Err(invalid("Only a path takes a positive width in DBU"));
                }
                let after = Contour {
                    points: points.into_iter().map(|[x, y]| Point { x, y }).collect(),
                    width: width.or(before.width),
                };
                drawing::check_edges(&after.points, after.width.is_none())?;
                return Ok((before != after).then_some(Delta::Reshape {
                    element,
                    before,
                    after,
                }));
            }
            Self::Translate { elements, dx, dy } => {
                let elements = selection(records, elements)?;
                let motion = Motion::Translate(dx.into(), dy.into());
                return Ok(((dx, dy) != (0, 0)).then_some(Delta::Transform { elements, motion }));
            }
            Self::Delete(elements) => (selection(records, elements)?, vec![]),
            Self::Boolean {
                elements,
                operation,
                layer,
                keep_originals,
            } => {
                let &[a, b] = elements.as_slice() else {
                    return Err(invalid("A Boolean operation needs two polygons"));
                };
                let mut indices = selection(records, elements)?;
                if !boolean_eligible(&records[a]) || !boolean_eligible(&records[b]) {
                    return Err(invalid(
                        "Use two local, nonrepeated polygons without attached properties",
                    ));
                }
                let result = drawing::boolean(&records[a], &records[b], &operation, layer)?;
                if keep_originals {
                    indices.clear();
                }
                (indices, result)
            }
        };
        if indices.is_empty() && appended.is_empty() {
            return Ok(None);
        }
        let bytes = indices.len() * size_of::<(usize, Element)>()
            + appended.capacity() * size_of::<Element>()
            + indices
                .iter()
                .map(|&i| payload_bytes(&records[i], true))
                .sum::<usize>()
            + appended
                .iter()
                .map(|e| payload_bytes(e, false))
                .sum::<usize>();
        if bytes > MAX_HISTORY_BYTES {
            return Err(Failure::new(
                "history_limit",
                "Shape edit exceeds the 8 MiB undo budget",
            ));
        }
        let removed = indices
            .into_iter()
            .map(|i| (i, records[i].clone()))
            .collect();
        Ok(Some(Delta::Splice {
            removed,
            appended,
            bytes,
        }))
    }
}

impl Delta {
    pub fn bytes(&self) -> usize {
        match self {
            Self::Splice { bytes, .. } => *bytes,
            Self::Reshape { before, after, .. } => {
                (before.points.capacity() + after.points.capacity()) * size_of::<Point>()
            }
            Self::Transform { elements, .. } => elements.capacity() * size_of::<usize>(),
            Self::Relayer { changes, .. } => changes.capacity() * size_of::<(usize, Layer)>(),
        }
    }

    pub fn apply(&self, records: &mut Vec<Element>, undo: bool) -> Result<()> {
        match self {
            Self::Reshape {
                element,
                before,
                after,
            } => {
                let contour = if undo { before } else { after };
                contour.apply(&mut records[*element]);
            }
            Self::Transform { elements, motion } => {
                let motion = if undo { motion.inverse() } else { *motion };
                for &i in elements {
                    motion.apply(&mut records[i])?;
                }
            }
            Self::Relayer { changes, target } => {
                for &(index, old) in changes {
                    let layer = match records[index].unadorned_mut() {
                        Element::Polygon { layer, .. }
                        | Element::Path { layer, .. }
                        | Element::ExtendedPath { layer, .. } => layer,
                        _ => unreachable!("selection checked before logging"),
                    };
                    *layer = if undo { old } else { *target };
                }
            }
            Self::Splice {
                removed, appended, ..
            } if undo => {
                records.truncate(records.len() - appended.len());
                if !removed.is_empty() {
                    // Merge sorted removals back in one pass, even for sparse selections.
                    let mut restored = Vec::with_capacity(records.len() + removed.len());
                    let mut kept = records.drain(..);
                    for (index, record) in removed {
                        let count = index - restored.len();
                        restored.extend(kept.by_ref().take(count));
                        restored.push(record.clone());
                    }
                    restored.extend(kept);
                    *records = restored;
                }
            }
            Self::Splice {
                removed, appended, ..
            } => {
                if !removed.is_empty() {
                    let mut removals = removed.iter().peekable();
                    let mut index = 0;
                    records.retain(|_| {
                        let keep = removals.next_if(|(i, _)| *i == index).is_none();
                        index += 1;
                        keep
                    });
                }
                records.extend(appended.iter().cloned());
            }
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use layouttk::Property;

    #[test]
    fn undo_budget_includes_removed_metadata_but_translation_needs_only_indices() {
        let mut polygon = drawing::draw("rectangle", [1, 0], vec![[0, 0], [10, 10]], None).unwrap();
        polygon.set_properties(vec![Property::gds(17, vec![0; MAX_HISTORY_BYTES])]);
        let mut records = vec![polygon];
        let Err(error) = Action::Delete(vec![0]).prepare(&records) else {
            panic!("deletion would retain an oversized property in history")
        };
        assert_eq!(error.code, "history_limit");

        let movement = Action::Translate {
            elements: vec![0],
            dx: i64::MIN,
            dy: 0,
        }
        .prepare(&records)
        .unwrap()
        .unwrap();
        assert_eq!(movement.bytes(), size_of::<usize>());
        movement.apply(&mut records, false).unwrap();
        assert_eq!(Contour::read(&records, 0).unwrap().0.points[0].x, i64::MIN);
        // An inverse displacement of -i64::MIN cannot fit a signed DBU.
        movement.apply(&mut records, true).unwrap();
        assert_eq!(
            Contour::read(&records, 0).unwrap().0.points[0],
            Point { x: 0, y: 0 }
        );
        assert_eq!(records[0].properties().len(), 1);
    }

    #[test]
    fn polygon_drawing_preserves_collinear_vertices_and_winding_for_editing() {
        let points = vec![[3, 0], [0, 0], [0, 10], [10, 10], [10, 0]];
        let polygon = drawing::draw("polygon", [1, 3], points.clone(), None).unwrap();
        let report = serde_json::to_value(geometry(&[polygon], 0).unwrap()).unwrap();
        assert_eq!(report["points"], serde_json::json!(points));
    }
}
