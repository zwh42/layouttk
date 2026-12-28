//! Materialize unsupported repetitions in their defining cells. This is not
//! hierarchy flattening. Count before copying, including property payloads.
use super::{Position, as_point, repeat_offset};
use crate::{Element, Error, Layout, Point, Property, PropertyValue, Repetition, Result};
use serde::Serialize;

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize)]
pub struct GdsExpansion {
    pub shape_groups: u64,
    pub text_groups: u64,
    pub reference_groups: u64,
    pub preserved_arrays: u64,
    /// All replacements, including position zero. Unchanged records are excluded.
    pub emitted_records: u64,
}

fn to_expand(record: &Element) -> Option<&Repetition> {
    match record.unadorned() {
        Element::Repeated { array, .. } => Some(array),
        Element::Reference {
            origin,
            array: Some(rep),
            ..
        } => {
            if let Repetition::Regular(a) = rep
                && crate::gds::check_array(*origin, a).is_ok()
            {
                return None;
            }
            Some(rep)
        }
        _ => None,
    }
}

fn value_bytes(value: &PropertyValue) -> usize {
    match value {
        PropertyValue::Ascii(s) | PropertyValue::Name(s) => s.len(),
        PropertyValue::Binary(b) => b.len(),
        PropertyValue::ReferencedString { value, .. } => {
            size_of::<PropertyValue>() + value_bytes(value)
        }
        _ => 0,
    }
}

pub(super) fn property_bytes(props: &[Property]) -> usize {
    props
        .iter()
        .map(|p| {
            size_of::<Property>()
                + p.name.len()
                + p.values.len() * size_of::<PropertyValue>()
                + p.values.iter().map(value_bytes).sum::<usize>()
        })
        .sum()
}

pub(super) fn copy_bytes(record: &Element) -> usize {
    let shape = match record.unadorned() {
        Element::Repeated { element, .. } => element.as_ref(),
        e => e,
    };
    let payload = match shape {
        Element::Polygon { points, .. }
        | Element::Path { points, .. }
        | Element::ExtendedPath { points, .. } => points.len() * size_of::<Point>(),
        Element::Reference { cell, .. } => cell.len(),
        Element::Text { text, .. } => text.len(),
        _ => 0,
    };
    let props = record.properties();
    size_of::<Element>()
        + payload
        + if props.is_empty() {
            0
        } else {
            size_of::<Element>() + property_bytes(props)
        }
}

pub(super) fn translate(record: &mut Element, rep: &Repetition, i: u64) -> Result<()> {
    let Position::Grid(x, y) = repeat_offset(Some(rep), i) else {
        unreachable!()
    };
    let move_point = |p: &mut Point| -> Result<()> {
        *p = as_point(i128::from(p.x) + x, i128::from(p.y) + y)?;
        Ok(())
    };
    match record.unadorned_mut() {
        Element::Polygon { points, .. }
        | Element::Path { points, .. }
        | Element::ExtendedPath { points, .. } => points.iter_mut().try_for_each(move_point),
        Element::Text { origin, .. } | Element::Reference { origin, .. } => move_point(origin),
        Element::Circle { center, .. } => move_point(center),
        _ => unreachable!("validated record without repetition"),
    }
}

impl Layout {
    /// Return an independent layout with shape/text repetitions and unencodable
    /// placement arrays expanded, preserving hierarchy, transforms and properties.
    /// The positive limit counts emitted replacements across all definitions.
    /// Their estimated payload is also capped at 128 MiB. Call
    /// [Layout::conversion_diagnostics] to check remaining GDSII constraints.
    pub fn expand_for_gds(&self, limit: u64) -> Result<(Self, GdsExpansion)> {
        if limit == 0 {
            return Err(Error::invalid("GDSII expansion limit must be positive"));
        }
        self.validate()?;
        let mut stats = GdsExpansion::default();
        let mut remaining = 128_u64 * 1024 * 1024;
        for cell in &self.cells {
            for (index, record) in cell.elements.iter().enumerate() {
                let Some(rep) = to_expand(record) else {
                    if matches!(
                        record.unadorned(),
                        Element::Reference { array: Some(_), .. }
                    ) {
                        stats.preserved_arrays += 1;
                    }
                    continue;
                };
                let at = |error: Error| error.at_element(&cell.name, index, record);
                let count = rep.count();
                if count > limit - stats.emitted_records {
                    return Err(at(Error::invalid(format!(
                        "GDSII expansion limit of {limit} records exceeded"
                    ))));
                }
                let bytes = copy_bytes(record) as u64;
                if count > remaining / bytes {
                    return Err(at(Error::invalid(
                        "GDSII expansion exceeds 128 MiB copy budget",
                    )));
                }
                remaining -= count * bytes;
                stats.emitted_records += count;
                match record.unadorned() {
                    Element::Reference { .. } => stats.reference_groups += 1,
                    Element::Repeated { element, .. }
                        if matches!(**element, Element::Text { .. }) =>
                    {
                        stats.text_groups += 1
                    }
                    _ => stats.shape_groups += 1,
                }
            }
        }
        let mut result = self.clone();
        if stats.emitted_records > 0 {
            for (cell, source) in result.cells.iter_mut().zip(&self.cells) {
                if !source.elements.iter().any(|e| to_expand(e).is_some()) {
                    continue;
                }
                let records = std::mem::take(&mut cell.elements);
                for (index, mut base) in records.into_iter().enumerate() {
                    let original = &source.elements[index];
                    if let Some(rep) = to_expand(original) {
                        base.set_repetition(None)?;
                        for i in 0..rep.count() {
                            let mut copy = base.clone();
                            translate(&mut copy, rep, i)
                                .map_err(|e| e.at_element(&cell.name, index, original))?;
                            cell.elements.push(copy);
                        }
                    } else {
                        cell.elements.push(base);
                    }
                }
            }
        }
        Ok((result, stats))
    }
}
