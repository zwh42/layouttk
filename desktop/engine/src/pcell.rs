//! Persistent microring definitions. The marker lives on one generated polygon,
//! so an ordinary new placement of the same child can also be reconfigured.
use crate::{Failure, MAX_HISTORY_BYTES, Result, ring, shapes::payload_bytes};
use layouttk::{Cell, Element, Layout, Point, Property, PropertyValue, TableEntry, Transform};
use serde::{Deserialize, Serialize};
use std::collections::HashSet;

const ATTRIBUTE: u16 = 126;
const PREFIX: &str = "layouttk:ring:1:";

fn invalid(reason: impl ToString) -> Failure {
    Failure::new("invalid_edit", reason)
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Parameters {
    pub layer: [u32; 2],
    pub radius: i64,
    pub width: i64,
    pub gap: i64,
    pub length: i64,
}

impl Parameters {
    fn marker(self) -> Vec<u8> {
        let Self {
            layer: [layer, datatype],
            radius,
            width,
            gap,
            length,
        } = self;
        format!("{PREFIX}{layer}:{datatype}:{radius}:{width}:{gap}:{length}").into_bytes()
    }

    fn parse(property: &Property) -> Option<Self> {
        let [PropertyValue::Unsigned(id), value] = property.values.as_slice() else {
            return None;
        };
        if *id != u64::from(ATTRIBUTE)
            || !property.standard
            || property.name != "S_GDS_PROPERTY"
            || property.name_reference.is_some()
        {
            return None;
        }
        // KLayout can encode printable GDS attribute payloads as OASIS names
        // or ASCII strings. Never reinterpret an explicit table association.
        let bytes = match value {
            PropertyValue::Binary(bytes) => bytes.as_slice(),
            PropertyValue::Name(s) | PropertyValue::Ascii(s) => s.as_bytes(),
            _ => return None,
        };
        if bytes.len() > 128 {
            return None;
        }
        let mut fields = std::str::from_utf8(bytes)
            .ok()?
            .strip_prefix(PREFIX)?
            .split(':');
        let params = Self {
            layer: [fields.next()?.parse().ok()?, fields.next()?.parse().ok()?],
            radius: fields.next()?.parse().ok()?,
            width: fields.next()?.parse().ok()?,
            gap: fields.next()?.parse().ok()?,
            length: fields.next()?.parse().ok()?,
        };
        // Match the exact versioned syntax, excluding extra fields and aliases.
        (bytes == params.marker()).then_some(params)
    }

    fn build(self) -> Result<Vec<Element>> {
        let mut shapes = ring::ring(
            self.layer,
            [0, 0],
            self.radius,
            self.width,
            self.gap,
            self.length,
        )?;
        shapes[0].set_properties(vec![Property::gds(ATTRIBUTE, self.marker())]);
        Ok(shapes)
    }
}

// A writer can reverse winding, rotate a polygon's initial vertex or reorder
// records. Keep the comparison exact for every point and property owner.
fn same_shape(actual: &Element, expected: &Element) -> bool {
    let (
        Element::Polygon {
            points: a,
            layer: l,
        },
        Element::Polygon {
            points: b,
            layer: r,
        },
    ) = (actual.unadorned(), expected.unadorned())
    else {
        return false;
    };
    // identify has checked there is exactly one marker and no other property.
    if l != r || a.len() != b.len() || actual.properties().len() != expected.properties().len() {
        return false;
    }
    let Some(start) = a.iter().position(|p| p == &b[0]) else {
        return false;
    };
    b.iter()
        .enumerate()
        .all(|(i, p)| *p == a[(start + i) % a.len()])
        || b.iter()
            .enumerate()
            .all(|(i, p)| *p == a[(start + a.len() - i) % a.len()])
}

fn clean_tables(layout: &Layout, params: Parameters) -> bool {
    let bytes = params.marker();
    !layout.table_properties.iter().any(|table| {
        table.reference.is_none()
            && match &table.entry {
                TableEntry::PropertyName(s) => s == "S_GDS_PROPERTY",
                TableEntry::PropertyString(value) => *value == bytes,
                _ => false,
            }
    })
}

fn identify(layout: &Layout, record: &Element) -> Option<(usize, Parameters)> {
    let Element::Reference {
        cell, array: None, ..
    } = record.unadorned()
    else {
        return None;
    };
    let index = layout.cells.iter().position(|c| c.name == *cell)?;
    let child = &layout.cells[index];
    if !child.properties.is_empty()
        || !child.name_properties.is_empty()
        || child.elements.len() != 5
    {
        return None;
    }
    let mut properties = child.elements.iter().flat_map(Element::properties);
    let params = Parameters::parse(properties.next()?)?;
    if properties.next().is_some() || !clean_tables(layout, params) {
        return None;
    }
    // All five generated pieces are distinct and singly owned. Comparing their
    // exact records also excludes hidden references, repetitions and extra data.
    let expected = params.build().ok()?;
    expected
        .iter()
        .all(|shape| child.elements.iter().any(|s| same_shape(s, shape)))
        .then_some((index, params))
}

pub fn parameters(layout: &Layout, record: &Element) -> Option<Parameters> {
    identify(layout, record).map(|(_, params)| params)
}

fn fresh_name(layout: &Layout) -> String {
    // Never introduce a use of an orphan CELLNAME with existing annotations.
    let names: HashSet<_> = layout
        .cells
        .iter()
        .map(|c| c.name.as_str())
        .chain(
            layout
                .table_properties
                .iter()
                .filter_map(|t| match &t.entry {
                    TableEntry::CellName(name) => Some(name.as_str()),
                    _ => None,
                }),
        )
        .filter_map(|name| name.strip_prefix("LTK_RING_")?.parse::<usize>().ok())
        .collect();
    let suffix = (1usize..)
        .find(|i| !names.contains(i))
        .expect("finite name table");
    format!("LTK_RING_{suffix}")
}

struct Binding {
    target: String,
    origin: Point,
}

enum Definition {
    Keep,
    Append {
        index: usize,
        elements: Vec<Element>,
    },
    Replace {
        index: usize,
        before: Vec<Element>,
        after: Vec<Element>,
    },
}

pub struct Patch {
    slot: usize,
    before: Option<Binding>,
    after: Binding,
    definition: Definition,
}

pub fn prepare(
    layout: &Layout,
    parent: usize,
    element: Option<usize>,
    [x, y]: [i64; 2],
    params: Parameters,
) -> Result<Option<Patch>> {
    let cell = layout
        .cells
        .get(parent)
        .ok_or_else(|| invalid("Unknown parent definition"))?;
    if !clean_tables(layout, params) {
        return Err(invalid(
            "The microring marker would capture existing OASIS table annotations",
        ));
    }
    let center = Point { x, y };
    let Some(slot) = element else {
        let elements = params.build()?;
        return Ok(Some(Patch {
            slot: cell.elements.len(),
            before: None,
            after: Binding {
                target: fresh_name(layout),
                origin: center,
            },
            definition: Definition::Append {
                index: layout.cells.len(),
                elements,
            },
        }));
    };
    let record = cell
        .elements
        .get(slot)
        .ok_or_else(|| invalid("Unknown placement"))?;
    let (child, previous) = identify(layout, record).ok_or_else(|| {
        invalid(
            "Select a direct microring placement with intact parameters, geometry and properties",
        )
    })?;
    let Element::Reference {
        cell: target,
        origin,
        ..
    } = record.unadorned()
    else {
        unreachable!()
    };
    if child == parent {
        return Err(invalid("A microring cannot reference its own parent"));
    }
    if *origin == center && previous == params {
        return Ok(None);
    }
    if target.len() > MAX_HISTORY_BYTES / 2 {
        return Err(Failure::new(
            "history_limit",
            "Cell name exceeds the undo budget",
        ));
    }
    let mut after = Binding {
        target: target.clone(),
        origin: center,
    };
    let definition = if previous == params {
        Definition::Keep
    } else {
        let elements = params.build()?;
        // Count other uses throughout the library, including arrays and
        // attributed references. The new child is always a reference-free leaf.
        let shared = layout
            .cells
            .iter()
            .flat_map(|c| &c.elements)
            .filter(|e| matches!(e.unadorned(), Element::Reference { cell, .. } if cell == target))
            .nth(1)
            .is_some();
        if shared {
            after.target = fresh_name(layout);
            Definition::Append {
                index: layout.cells.len(),
                elements,
            }
        } else {
            Definition::Replace {
                index: child,
                before: layout.cells[child].elements.clone(),
                after: elements,
            }
        }
    };
    Ok(Some(Patch {
        slot,
        before: Some(Binding {
            target: target.clone(),
            origin: *origin,
        }),
        after,
        definition,
    }))
}

fn geometry_bytes(shapes: &[Element]) -> usize {
    std::mem::size_of_val(shapes)
        + shapes
            .iter()
            .map(|e| payload_bytes(e, false))
            .sum::<usize>()
}

impl Patch {
    pub fn bytes(&self) -> usize {
        self.before.as_ref().map_or(0, |b| b.target.len())
            + self.after.target.len()
            + match &self.definition {
                Definition::Keep => 0,
                Definition::Append { elements, .. } => geometry_bytes(elements),
                Definition::Replace { before, after, .. } => {
                    geometry_bytes(before) + geometry_bytes(after)
                }
            }
    }

    pub fn apply(&self, layout: &mut Layout, parent: usize, undo: bool) -> Result<()> {
        let stale = || invalid("Microring history no longer matches the current definition");
        match &self.definition {
            Definition::Keep => {}
            Definition::Append { index, elements } if undo => {
                if layout.cells.len() != index + 1
                    || layout.cells[*index].name != self.after.target
                    || layout.cells[*index].elements != *elements
                {
                    return Err(stale());
                }
                layout.cells.pop();
            }
            Definition::Append { index, elements } => {
                if layout.cells.len() != *index {
                    return Err(stale());
                }
                layout.cells.push(Cell {
                    name: self.after.target.clone(),
                    elements: elements.clone(),
                    properties: vec![],
                    name_properties: vec![],
                });
            }
            Definition::Replace {
                index,
                before,
                after,
            } => {
                let child = layout.cells.get_mut(*index).ok_or_else(stale)?;
                let (from, to) = if undo {
                    (after, before)
                } else {
                    (before, after)
                };
                if child.name != self.after.target || child.elements != *from {
                    return Err(stale());
                }
                child.elements.clone_from(to);
            }
        }
        let records = &mut layout.cells.get_mut(parent).ok_or_else(stale)?.elements;
        match &self.before {
            Some(old) => {
                let record = records.get_mut(self.slot).ok_or_else(stale)?;
                let Element::Reference {
                    cell,
                    origin,
                    array: None,
                    ..
                } = record.unadorned_mut()
                else {
                    return Err(stale());
                };
                let (from, to) = if undo {
                    (&self.after, old)
                } else {
                    (old, &self.after)
                };
                if *cell != from.target || *origin != from.origin {
                    return Err(stale());
                }
                cell.clone_from(&to.target);
                *origin = to.origin;
            }
            None if undo && self.slot + 1 == records.len() => {
                records.pop();
            }
            None if !undo && self.slot == records.len() => records.push(Element::Reference {
                cell: self.after.target.clone(),
                origin: self.after.origin,
                transform: Transform::default(),
                array: None,
            }),
            None => return Err(stale()),
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use layouttk::{Format, Repetition, TableProperties};

    const ORIGINAL: Parameters = Parameters {
        layer: [4, 3],
        radius: 5000,
        width: 500,
        gap: 200,
        length: 16000,
    };
    const EDITED: Parameters = Parameters {
        layer: [7, 1],
        radius: 6000,
        ..ORIGINAL
    };

    fn blank() -> Layout {
        let mut layout = Layout::new("MASK", 1e-9).unwrap();
        layout.add_cell("TOP").unwrap();
        layout
    }

    fn insert(layout: &mut Layout) -> Patch {
        let patch = prepare(layout, 0, None, [10, -20], ORIGINAL)
            .unwrap()
            .unwrap();
        patch.apply(layout, 0, false).unwrap();
        layout.validate().unwrap();
        patch
    }

    fn reencode(layout: &Layout, format: Format) -> Layout {
        let mut bytes = vec![];
        layouttk::write_to(layout, &mut bytes, format).unwrap();
        layouttk::read_from(bytes.as_slice(), None).unwrap()
    }

    fn inspect(layout: &Layout, index: usize) -> Option<Parameters> {
        parameters(layout, &layout.cells[0].elements[index])
    }

    #[test]
    fn editions_survive_gds_oasis_and_cross_conversion() {
        let mut design = blank();
        insert(&mut design);
        for (first, second) in [
            (Format::Gdsii, Format::Oasis),
            (Format::Oasis, Format::Gdsii),
        ] {
            let mut reopened = reencode(&design, first);
            assert_eq!(inspect(&reopened, 0), Some(ORIGINAL));
            let original = reopened.clone();
            let revision = prepare(&reopened, 0, Some(0), [90, 40], EDITED)
                .unwrap()
                .unwrap();
            assert!(revision.bytes() < MAX_HISTORY_BYTES);
            revision.apply(&mut reopened, 0, false).unwrap();
            assert_eq!(reopened.cells.len(), 2);
            assert_eq!(inspect(&reopened, 0), Some(EDITED));
            assert_eq!(inspect(&reencode(&reopened, second), 0), Some(EDITED));
            revision.apply(&mut reopened, 0, true).unwrap();
            assert_eq!(reopened, original);
        }
    }

    #[test]
    fn fresh_names_skip_declarations_and_orphan_metadata_and_restore_exact_history() {
        let mut design = blank();
        design.add_cell("LTK_RING_1").unwrap();
        design.table_properties.push(TableProperties {
            entry: TableEntry::CellName("LTK_RING_2".to_owned()),
            reference: None,
            properties: vec![Property::gds(1, b"KEEP")],
        });
        let before = design.clone();
        let patch = insert(&mut design);
        assert_eq!(design.cells[2].name, "LTK_RING_3");
        assert_eq!(design.table_properties, before.table_properties);
        let after = design.clone();
        patch.apply(&mut design, 0, true).unwrap();
        assert_eq!(design, before);
        patch.apply(&mut design, 0, false).unwrap();
        assert_eq!(design, after);
        assert!(
            prepare(&design, 0, Some(0), [10, -20], ORIGINAL)
                .unwrap()
                .is_none()
        );
    }

    #[test]
    fn only_changed_parameters_fork_shared_cells_and_preserve_reference_metadata() {
        let mut design = blank();
        insert(&mut design);
        let transform = Transform {
            angle_deg: 90.,
            reflect_x: true,
            magnification: 2.,
        };
        let placement = Element::Reference {
            cell: design.cells[1].name.clone(),
            origin: Point::default(),
            transform,
            array: None,
        }
        .with_properties(vec![Property::gds(9, b"KEEP")]);
        design.cells[0].elements.push(placement);
        let shift = prepare(&design, 0, Some(1), [7, 8], ORIGINAL)
            .unwrap()
            .unwrap();
        shift.apply(&mut design, 0, false).unwrap();
        assert_eq!(design.cells.len(), 2);
        let before = design.clone();
        let revision = prepare(&design, 0, Some(1), [91, 80], EDITED)
            .unwrap()
            .unwrap();
        revision.apply(&mut design, 0, false).unwrap();
        assert_eq!(design.cells.len(), 3);
        assert_eq!(design.cells[1], before.cells[1]);
        let record = &design.cells[0].elements[1];
        assert_eq!(
            record.properties(),
            before.cells[0].elements[1].properties()
        );
        assert!(
            matches!(record.unadorned(),Element::Reference{origin:Point{x:91,y:80},transform:t,..} if *t==transform)
        );
        for format in [Format::Gdsii, Format::Oasis] {
            let reopened = reencode(&design, format);
            assert_eq!(inspect(&reopened, 0), Some(ORIGINAL));
            assert_eq!(inspect(&reopened, 1), Some(EDITED));
        }
        let after = design.clone();
        revision.apply(&mut design, 0, true).unwrap();
        assert_eq!(design, before);
        revision.apply(&mut design, 0, false).unwrap();
        assert_eq!(design, after);
    }

    #[test]
    fn annotations_arrays_unknown_versions_and_stale_geometry_are_never_overwritten() {
        let mut original = blank();
        insert(&mut original);
        for case in 0..8 {
            let mut design = original.clone();
            let child = &mut design.cells[1];
            match case {
                0 => child.elements[0].set_properties(vec![]),
                1 => child.elements[1].set_properties(vec![Property::gds(8, b"KEEP")]),
                2 => child.properties.push(Property::gds(5, b"CELL")),
                3 => child.name_properties.push(Property::gds(5, b"NAME")),
                4 => child.elements[0].set_properties(vec![Property::gds(
                    ATTRIBUTE,
                    b"layouttk:ring:2:4:3:5000:500:200:16000",
                )]),
                5 => {
                    if let Element::Polygon { points, .. } = &mut child.elements[4] {
                        points[0].x += 1;
                    }
                }
                6 => design.cells[0].elements[0]
                    .set_repetition(Some(Repetition::Offsets(vec![Point { x: 20000, y: 0 }])))
                    .unwrap(),
                7 => design.table_properties.push(TableProperties {
                    entry: TableEntry::PropertyString(ORIGINAL.marker()),
                    reference: None,
                    properties: vec![Property::gds(8, b"KEEP")],
                }),
                _ => unreachable!(),
            }
            assert_eq!(inspect(&design, 0), None, "case {case}");
            assert!(
                prepare(&design, 0, Some(0), [0, 0], EDITED).is_err(),
                "case {case}"
            );
        }
    }

    #[test]
    fn oasis_printable_marker_is_read_but_only_regenerated_geometry_gets_a_new_carrier() {
        let name = String::from_utf8(ORIGINAL.marker()).unwrap();
        for value in [
            PropertyValue::Name(name.clone()),
            PropertyValue::Ascii(name),
        ] {
            let mut design = blank();
            insert(&mut design);
            let mut marker = Property::gds(ATTRIBUTE, ORIGINAL.marker());
            marker.values[1] = value;
            design.cells[1].elements[0].set_properties(vec![marker]);
            let mut design = reencode(&design, Format::Oasis);
            let before = design.clone();
            assert_eq!(inspect(&design, 0), Some(ORIGINAL));
            let patch = prepare(&design, 0, Some(0), [0, 0], EDITED)
                .unwrap()
                .unwrap();
            patch.apply(&mut design, 0, false).unwrap();
            assert_eq!(inspect(&reencode(&design, Format::Gdsii), 0), Some(EDITED));
            patch.apply(&mut design, 0, true).unwrap();
            assert_eq!(design, before);
        }
    }

    #[test]
    fn reordered_records_and_shifted_vertex_start_preserve_a_verified_identity() {
        let mut design = blank();
        insert(&mut design);
        design.cells[1].elements.reverse();
        for element in &mut design.cells[1].elements {
            let Element::Polygon { points, .. } = element.unadorned_mut() else {
                unreachable!()
            };
            points.reverse();
            points.rotate_left(1);
        }
        assert_eq!(inspect(&design, 0), Some(ORIGINAL));
        let before = design.clone();
        let patch = prepare(&design, 0, Some(0), [0, 0], EDITED)
            .unwrap()
            .unwrap();
        patch.apply(&mut design, 0, false).unwrap();
        patch.apply(&mut design, 0, true).unwrap();
        assert_eq!(design, before);
    }
}
