//! Direct references in one definition. The editor validates the complete
//! candidate hierarchy (cycles and placed bounds included) before committing.
use crate::{Failure, MAX_HISTORY_BYTES, Result, pcell, shapes::payload_bytes};
use layouttk::{Cell, Element, Layout, Point, Transform};
use serde::Serialize;

#[derive(Serialize)]
pub struct Info {
    target: String,
    origin: [i64; 2],
    angle: f64,
    mirror: bool,
    magnification: f64,
    array: bool,
    pcell: Option<pcell::Parameters>,
}

fn invalid(reason: impl ToString) -> Failure {
    Failure::new("invalid_edit", reason)
}

fn definition(layout: &Layout, parent: usize) -> Result<&Cell> {
    layout
        .cells
        .get(parent)
        .ok_or_else(|| invalid("Unknown parent cell"))
}

fn record(cell: &Cell, index: usize) -> Result<&Element> {
    cell.elements
        .get(index)
        .ok_or_else(|| invalid("Unknown instance record"))
}

fn single(record: &Element) -> Result<(&str, Point, Transform)> {
    match record.unadorned() {
        Element::Reference {
            cell,
            origin,
            transform,
            array: None,
        } => Ok((cell, *origin, *transform)),
        Element::Reference { .. } => Err(invalid(
            "Cannot edit or remove a member of an instance array",
        )),
        _ => Err(invalid("Select a direct cell reference")),
    }
}

pub fn inspect(layout: &Layout, parent: usize, element: usize) -> Result<Info> {
    let record = record(definition(layout, parent)?, element)?;
    let Element::Reference {
        cell,
        origin,
        transform,
        array,
    } = record.unadorned()
    else {
        return Err(invalid("Select a direct cell reference"));
    };
    Ok(Info {
        target: cell.clone(),
        origin: [origin.x, origin.y],
        angle: transform.angle_deg,
        mirror: transform.reflect_x,
        magnification: transform.magnification,
        array: array.is_some(),
        pcell: if array.is_none() {
            pcell::parameters(layout, record)
        } else {
            None
        },
    })
}

pub struct Patch {
    index: usize,
    change: Change,
}

enum Change {
    Insert(Element),
    Remove(Element),
    // Never duplicate property buffers for a transform-only edit.
    Transform {
        before: (Point, Transform),
        after: (Point, Transform),
    },
}

pub fn prepare(
    layout: &Layout,
    parent: usize,
    element: Option<usize>,
    target: &str,
    [x, y]: [i64; 2],
    angle: f64,
    mirror: bool,
) -> Result<Option<Patch>> {
    if !angle.is_finite() {
        return Err(invalid("Instance angle must be finite"));
    }
    let cell = definition(layout, parent)?;
    let origin = Point { x, y };
    let mut transform = Transform {
        angle_deg: angle,
        reflect_x: mirror,
        ..Transform::default()
    };
    if let Some(index) = element {
        let (name, point, original) = single(record(cell, index)?)?;
        if name != target {
            return Err(invalid("Editing a placement cannot change its target cell"));
        }
        transform.magnification = original.magnification;
        let before = (point, original);
        let after = (origin, transform);
        return Ok((before != after).then_some(Patch {
            index,
            change: Change::Transform { before, after },
        }));
    }
    if cell.name == target {
        return Err(invalid("A cell cannot reference itself"));
    }
    if !layout.cells.iter().any(|c| c.name == target) {
        return Err(invalid(format!("Unknown target cell {target:?}")));
    }
    Ok(Some(Patch {
        index: cell.elements.len(),
        change: Change::Insert(Element::Reference {
            cell: target.into(),
            origin,
            transform,
            array: None,
        }),
    }))
}

pub fn remove(layout: &Layout, parent: usize, element: usize) -> Result<Patch> {
    let source = record(definition(layout, parent)?, element)?;
    single(source)?;
    if size_of::<Patch>() + payload_bytes(source, true) > MAX_HISTORY_BYTES {
        return Err(Failure::new(
            "history_limit",
            "Instance exceeds the 8 MiB undo budget",
        ));
    }
    Ok(Patch {
        index: element,
        change: Change::Remove(source.clone()),
    })
}

impl Patch {
    pub fn bytes(&self) -> usize {
        size_of::<Self>()
            + match &self.change {
                Change::Insert(e) | Change::Remove(e) => payload_bytes(e, true),
                Change::Transform { .. } => 0,
            }
    }

    pub fn apply(&self, layout: &mut Layout, parent: usize, undo: bool) -> Result<()> {
        let cell = layout
            .cells
            .get_mut(parent)
            .ok_or_else(|| invalid("Unknown parent cell"))?;
        let index = self.index;
        match (&self.change, undo) {
            (Change::Insert(e), false) | (Change::Remove(e), true) => {
                if index > cell.elements.len() || (!undo && index != cell.elements.len()) {
                    return Err(invalid("Missing instance insertion point"));
                }
                cell.elements.insert(index, e.clone());
            }
            (Change::Insert(e), true) | (Change::Remove(e), false) => {
                if record(cell, index)? != e {
                    return Err(invalid("Instance no longer matches removal history"));
                }
                cell.elements.remove(index);
            }
            (Change::Transform { before, after }, _) => {
                let Some(Element::Reference {
                    origin,
                    transform,
                    array: None,
                    ..
                }) = cell.elements.get_mut(index).map(Element::unadorned_mut)
                else {
                    return Err(invalid("Missing direct instance"));
                };
                let (from, to) = if undo {
                    (after, before)
                } else {
                    (before, after)
                };
                if (*origin, *transform) != *from {
                    return Err(invalid("Instance no longer matches transform history"));
                }
                (*origin, *transform) = *to;
            }
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use layouttk::{Layer, Property, Repetition, geometry, hierarchy::scene::SceneIndex};

    fn example() -> Layout {
        let mut layout = Layout::new("LIB", 1e-9).unwrap();
        layout.add_cell("TOP").unwrap();
        layout.add_cell("CHILD").unwrap();
        let shape = Element::Polygon {
            layer: Layer {
                number: 1,
                datatype: 0,
            },
            points: geometry::rectangle(Point::default(), Point { x: 50, y: 20 }).unwrap(),
        };
        layout.add_element("CHILD", shape.clone()).unwrap();
        let instance = Element::Reference {
            cell: "CHILD".into(),
            origin: Point { x: -12, y: 7 },
            transform: Transform {
                magnification: 1.75,
                ..Transform::default()
            },
            array: None,
        }
        .with_properties(vec![Property::gds(43, b"PORT")]);
        layout.add_element("TOP", instance).unwrap();
        layout.add_element("TOP", shape).unwrap();
        layout
    }

    #[test]
    fn transform_changes_only_the_placement_and_preserves_properties() {
        let mut layout = example();
        let original = layout.clone();
        let patch = prepare(&layout, 0, Some(0), "CHILD", [100, 250], -13.5, true)
            .unwrap()
            .unwrap();
        patch.apply(&mut layout, 0, false).unwrap();
        let metadata = serde_json::to_value(inspect(&layout, 0, 0).unwrap()).unwrap();
        assert_eq!(
            metadata,
            serde_json::json!({
                "target":"CHILD", "origin":[100, 250], "angle":-13.5, "mirror":true,
                "magnification":1.75, "array":false, "pcell":null,
            })
        );
        let reference = &layout.cells[0].elements[0];
        assert_eq!(
            reference.properties(),
            original.cells[0].elements[0].properties()
        );
        assert_eq!(layout.cells[1], original.cells[1]);
        assert!(
            prepare(&layout, 0, Some(0), "CHILD", [100, 250], -13.5, true)
                .unwrap()
                .is_none()
        );
        patch.apply(&mut layout, 0, true).unwrap();
        assert_eq!(layout, original);
    }

    #[test]
    fn removal_keeps_last_definition_and_undo_restores_the_record_position() {
        let mut layout = example();
        let original = layout.clone();
        let removal = remove(&layout, 0, 0).unwrap();
        assert!(removal.bytes() > size_of::<Patch>() + "CHILD".len());
        removal.apply(&mut layout, 0, false).unwrap();
        assert_eq!(layout.cells[1], original.cells[1]);
        assert_eq!(layout.cells[0].elements, original.cells[0].elements[1..]);
        removal.apply(&mut layout, 0, true).unwrap();
        assert_eq!(layout, original);

        let placement = prepare(&layout, 0, None, "CHILD", [3, 9], 45., true)
            .unwrap()
            .unwrap();
        placement.apply(&mut layout, 0, false).unwrap();
        assert_eq!(inspect(&layout, 0, 2).unwrap().magnification, 1.);
        placement.apply(&mut layout, 0, true).unwrap();
        assert_eq!(layout, original);
    }

    #[test]
    fn placing_a_shared_microring_retains_parameters_and_isolates_later_edits() {
        let mut layout = Layout::new("LIB", 1e-9).unwrap();
        layout.add_cell("TOP").unwrap();
        let params = pcell::Parameters {
            layer: [1, 0],
            radius: 5000,
            width: 500,
            gap: 200,
            length: 16000,
        };
        let insert = pcell::prepare(&layout, 0, None, [0, 0], params)
            .unwrap()
            .unwrap();
        insert.apply(&mut layout, 0, false).unwrap();
        let child = inspect(&layout, 0, 0).unwrap().target;
        let origin = [20000, 0];
        let placement = prepare(&layout, 0, None, &child, origin, 27.5, true)
            .unwrap()
            .unwrap();
        placement.apply(&mut layout, 0, false).unwrap();
        for format in [layouttk::Format::Gdsii, layouttk::Format::Oasis] {
            let mut bytes = vec![];
            layouttk::write_to(&layout, &mut bytes, format).unwrap();
            let mut reopened = layouttk::read_from(bytes.as_slice(), None).unwrap();
            assert_eq!(inspect(&reopened, 0, 1).unwrap().pcell, Some(params));
            let previous = reopened.clone();
            let new_params = pcell::Parameters { gap: 300, ..params };
            let change = pcell::prepare(&reopened, 0, Some(1), origin, new_params)
                .unwrap()
                .unwrap();
            change.apply(&mut reopened, 0, false).unwrap();
            let edited = inspect(&reopened, 0, 1).unwrap();
            assert_ne!(edited.target, child);
            assert_eq!(edited.pcell, Some(new_params));
            assert_eq!(edited.angle, 27.5);
            assert!(edited.mirror);
            assert_eq!(inspect(&reopened, 0, 0).unwrap().pcell, Some(params));
            assert_eq!(reopened.cells[1], previous.cells[1]);
            change.apply(&mut reopened, 0, true).unwrap();
            assert_eq!(reopened, previous);
        }
    }

    #[test]
    fn arrays_are_inspectable_but_do_not_support_single_instance_edits() {
        let mut layout = example();
        let Element::Reference { array, .. } = layout.cells[0].elements[0].unadorned_mut() else {
            unreachable!()
        };
        *array = Some(Repetition::Offsets(vec![Point { x: 8, y: 9 }]));
        let info = inspect(&layout, 0, 0).unwrap();
        assert!(info.array);
        assert!(info.pcell.is_none());
        for index in [0, 1, 2] {
            assert!(remove(&layout, 0, index).is_err());
            assert!(prepare(&layout, 0, Some(index), "CHILD", [1, 2], 90., false).is_err());
        }
    }

    #[test]
    fn invalid_edits_and_indirect_cycles_cannot_create_a_live_scene() {
        let mut layout = example();
        for (index, target, angle) in [
            (None, "TOP", 0.),
            (None, "UNKNOWN", 0.),
            (Some(0), "TOP", 0.),
            (Some(0), "CHILD", f64::NAN),
            (None, "CHILD", f64::INFINITY),
        ] {
            assert!(prepare(&layout, 0, index, target, [0, 0], angle, false).is_err());
        }
        let mut candidate = layout.clone();
        let overflow = prepare(&candidate, 0, Some(0), "CHILD", [i64::MAX, 0], 0., false)
            .unwrap()
            .unwrap();
        overflow.apply(&mut candidate, 0, false).unwrap();
        assert!(
            SceneIndex::new(candidate)
                .and_then(|scene| scene.bounds("TOP"))
                .is_err()
        );

        let cycle = prepare(&layout, 1, None, "TOP", [0, 0], 0., false)
            .unwrap()
            .unwrap();
        cycle.apply(&mut layout, 1, false).unwrap();
        assert!(SceneIndex::new(layout).is_err());
    }

    #[test]
    fn large_properties_are_charged_only_when_removal_needs_an_undo_copy() {
        let mut layout = example();
        layout.cells[0].elements[0]
            .set_properties(vec![Property::gds(5, vec![1; MAX_HISTORY_BYTES])]);
        assert!(matches!(
            remove(&layout, 0, 0),
            Err(Failure {
                code: "history_limit",
                ..
            })
        ));
        let patch = prepare(&layout, 0, Some(0), "CHILD", [0, 0], 20., false)
            .unwrap()
            .unwrap();
        assert_eq!(patch.bytes(), size_of::<Patch>());
    }
}
