//! A localized edit changes one stored record in the unique part of a path.
//! The shared suffix is copied into new cell definitions, not flattened.
//! Store the splice and new definitions so undo restores exact source records.
use super::{
    as_point,
    gds_expansion::{copy_bytes, property_bytes, translate},
};
use crate::{
    Array, Cell, Element, Error, Layout, Point, Repetition, Result, TableEntry,
    polygon_edit::{InstanceEdit, PolygonEdit, PolygonPath},
};

pub(super) struct VariantPlan {
    pub parent: usize,
    index: usize,
    original: Element,
    replacement: Vec<Element>,
    copies: Vec<Cell>,
    pub original_path: PolygonPath,
    pub result: InstanceEdit,
    pub bytes: usize,
}

impl VariantPlan {
    // The scene's history token checks ownership and order before replay.
    pub(super) fn apply(&self, layout: &mut Layout, reverse: bool) {
        let records = &mut layout.cells[self.parent].elements;
        let i = self.index;
        if reverse {
            records.splice(i..i + self.replacement.len(), [self.original.clone()]);
            layout
                .cells
                .truncate(layout.cells.len() - self.copies.len());
        } else {
            records.splice(i..=i, self.replacement.iter().cloned());
            layout.cells.extend(self.copies.iter().cloned());
        }
    }
}

fn repetition(record: &Element) -> Option<&Repetition> {
    match record.unadorned() {
        Element::Reference { array, .. } => array.as_ref(),
        Element::Repeated { array, .. } => Some(array),
        _ => None,
    }
}

fn stored_bytes(record: &Element) -> usize {
    let offsets = match repetition(record) {
        Some(Repetition::Offsets(points)) => points.len() * size_of::<Point>(),
        _ => 0,
    };
    copy_bytes(record)
        + offsets
        + if matches!(record.unadorned(), Element::Repeated { .. }) {
            size_of::<Element>()
        } else {
            0
        }
}

const MAX_VARIANT_BYTES: usize = 16 * 1024 * 1024;

fn charge(bytes: &mut usize, amount: usize) -> Result<()> {
    *bytes = bytes.saturating_add(amount);
    if *bytes > MAX_VARIANT_BYTES {
        return Err(Error::invalid(
            "isolated polygon edit exceeds the 16 MiB copy budget",
        ));
    }
    Ok(())
}

fn unique_name(used: impl Fn(&str) -> bool, source: &str, serial: &mut u64) -> String {
    // Stay within the conventional 32 ASCII bytes for a GDSII structure.
    let mut stem: String = source
        .chars()
        .filter(|c| c.is_ascii_alphanumeric() || *c == '_')
        .take(18)
        .collect();
    if stem.is_empty() {
        stem.push_str("CELL");
    }
    loop {
        *serial += 1;
        let candidate = format!("{stem}_U{serial}");
        if !used(&candidate) {
            return candidate;
        }
    }
}

// The singleton occupies the old slot. The remaining records follow it.
// Step vectors and offsets are expressed in the parent before any outer
// transform, even if the selected reference itself is mirrored or rotated.
fn split(record: &Element, member: u64, mut selected: Option<Element>) -> Result<Vec<Element>> {
    let Some(rep) = repetition(record) else {
        return Ok(selected.into_iter().collect());
    };
    let mut pieces = Vec::new();
    if let Some(target) = &mut selected {
        target.set_repetition(None)?;
        translate(target, rep, member)?;
    }
    pieces.extend(selected);
    let mut base = record.clone();
    base.set_repetition(None)?;
    let mut keep = |first, remaining: Repetition| -> Result<()> {
        let mut item = base.clone();
        translate(&mut item, rep, first)?;
        if remaining.count() > 1 {
            item.set_repetition(Some(remaining))?;
        }
        pieces.push(item);
        Ok(())
    };
    match rep {
        Repetition::Regular(a) => {
            let cols = u64::from(a.columns);
            let c = (member % cols) as u32;
            let r = (member / cols) as u32;
            // At most four rectangles, even for billion-member arrays.
            for (x, y, columns, rows) in [
                (0, 0, a.columns, r),
                (0, r, c, 1),
                (c + 1, r, a.columns - c - 1, 1),
                (0, r + 1, a.columns, a.rows - r - 1),
            ] {
                if columns > 0 && rows > 0 {
                    keep(
                        u64::from(x) + u64::from(y) * cols,
                        Repetition::Regular(Array {
                            columns,
                            rows,
                            ..a.clone()
                        }),
                    )?;
                }
            }
        }
        Repetition::Offsets(offsets) => {
            if member == 0 {
                // Rebase onto the first survivor. Never round a displacement.
                let p = offsets[0];
                let rest = offsets[1..]
                    .iter()
                    .map(|q| {
                        as_point(
                            i128::from(q.x) - i128::from(p.x),
                            i128::from(q.y) - i128::from(p.y),
                        )
                    })
                    .collect::<Result<Vec<_>>>()?;
                keep(1, Repetition::Offsets(rest))?;
            } else {
                let mut rest = offsets.clone();
                rest.remove(member as usize - 1);
                keep(0, Repetition::Offsets(rest))?;
            }
        }
    }
    Ok(pieces)
}
impl Layout {
    /// Replace or delete just one placed polygon selected with [Layout::select].
    /// Use its complete triple path from a top cell and the original, unshifted
    /// vertices returned by [Layout::polygon_info]. Numbering is row-major.
    /// Copies only shared definitions on this branch and partitions compact
    /// repetitions. Up to 64 path records and 16 MiB estimated copy payload.
    /// No mutation on a stale path, off-range coordinate or failed guard.
    pub fn edit_polygon_at(
        &mut self,
        change: &PolygonEdit,
        path: &[(String, usize, u64)],
    ) -> Result<InstanceEdit> {
        self.validate()?;
        let ids = self.index()?;
        let mut incoming = vec![0u8; self.cells.len()];
        for cell in &self.cells {
            for record in &cell.elements {
                if let Element::Reference {
                    cell: child, array, ..
                } = record.unadorned()
                {
                    let count = &mut incoming[ids[child.as_str()]];
                    *count = if array.is_some() || *count != 0 { 2 } else { 1 };
                }
            }
        }
        let plan = self.variant_plan(change, path, |name| ids.get(name).copied(), &incoming)?;
        plan.apply(self, false);
        Ok(plan.result)
    }

    pub(super) fn variant_plan(
        &self,
        change: &PolygonEdit,
        path: &[(String, usize, u64)],
        resolve: impl Fn(&str) -> Option<usize>,
        incoming: &[u8],
    ) -> Result<VariantPlan> {
        if !(1..=64).contains(&path.len()) {
            return Err(Error::invalid(
                "a polygon occurrence needs 1..64 path records",
            ));
        }
        let last = path.len() - 1;
        if change.cell() != path[last].0 || change.element() != Some(path[last].1) {
            return Err(Error::invalid(
                "polygon occurrence must end at the edited cell and record",
            ));
        }
        let points = self.replacement(change)?;
        if let PolygonEdit::Replace {
            points, expected, ..
        } = change
            && points == expected
        {
            return Err(Error::invalid("polygon vertices are unchanged"));
        }

        // Until the first shared child, each definition occurs exactly once.
        // Copying an earlier definition would leave an unwanted new top cell.
        let mut first = last;
        let mut chain = Vec::with_capacity(path.len());
        let mut bytes = 0;
        for (i, (name, index, member)) in path.iter().enumerate() {
            charge(&mut bytes, name.len().saturating_add(128))?;
            let ci = resolve(name).ok_or_else(|| Error::invalid("unknown occurrence cell"))?;
            if i == 0 {
                if incoming[ci] > 0 {
                    return Err(Error::invalid(
                        "an occurrence path must start at an unreferenced top cell",
                    ));
                }
            } else if incoming[ci] > 1 {
                first = first.min(i - 1);
            }
            let record = self.cells[ci].elements.get(*index).ok_or_else(|| {
                Error::invalid(format!("missing occurrence record at step {}", i + 1))
            })?;
            if *member >= repetition(record).map_or(1, Repetition::count) {
                return Err(Error::invalid(format!(
                    "repetition ordinal out of range at step {}",
                    i + 1
                )));
            }
            if i < last
                && !matches!(record.unadorned(), Element::Reference {cell,..} if *cell == path[i+1].0)
            {
                return Err(Error::invalid(format!(
                    "occurrence reference mismatch at step {}",
                    i + 1
                )));
            }
            chain.push(ci);
        }

        // An orphan CELLNAME can still carry properties. A fresh cell cannot
        // use that name. Index once even when many candidate suffixes collide.
        let mut orphan_names = std::collections::HashSet::new();
        if first < last {
            for table in &self.table_properties {
                if let TableEntry::CellName(name) = &table.entry {
                    orphan_names.insert(name.as_str());
                }
            }
        }
        let reserved = |name: &str| resolve(name).is_some() || orphan_names.contains(name);
        let mut rewritten = path.to_vec();
        let mut split_groups = 0;
        let mut created_cells = Vec::new();
        let mut serial = 0;
        for i in first..=last {
            let cell = &self.cells[chain[i]];
            let record = &cell.elements[path[i].1];
            let pieces = match repetition(record) {
                Some(Repetition::Regular(_)) => 5,
                Some(Repetition::Offsets(_)) => 2,
                None => 1,
            };
            if pieces > 1 {
                split_groups += 1;
            }
            // Include the original record and all possible surviving pieces.
            charge(&mut bytes, stored_bytes(record).saturating_mul(pieces + 1))?;
            if i > first {
                charge(
                    &mut bytes,
                    size_of::<Cell>()
                        + property_bytes(&cell.properties)
                        + property_bytes(&cell.name_properties),
                )?;
                for (j, element) in cell.elements.iter().enumerate() {
                    if j != path[i].1 {
                        charge(&mut bytes, stored_bytes(element))?;
                    }
                }
                let name = unique_name(reserved, &cell.name, &mut serial);
                rewritten[i].0 = name.clone();
                created_cells.push(name);
            }
            rewritten[i].2 = 0;
        }
        if let Some(points) = &points {
            charge(&mut bytes, points.len() * size_of::<Point>())?;
        }
        let make = |i: usize| -> Result<Vec<Element>> {
            let (_, index, member) = path[i];
            let record = &self.cells[chain[i]].elements[index];
            let mut target = record.clone();
            let selected = if i < last {
                let Element::Reference { cell, .. } = target.unadorned_mut() else {
                    unreachable!()
                };
                cell.clone_from(&rewritten[i + 1].0);
                Some(target)
            } else if let Some(points) = &points {
                target.set_repetition(None)?;
                let Element::Polygon { points: dest, .. } = target.unadorned_mut() else {
                    unreachable!()
                };
                dest.clone_from(points);
                Some(target)
            } else {
                None
            };
            split(record, member, selected)
        };
        let mut copies = Vec::with_capacity(created_cells.len());
        for i in first + 1..=last {
            let mut cell = self.cells[chain[i]].clone();
            cell.name.clone_from(&rewritten[i].0);
            let index = path[i].1;
            cell.elements.splice(index..=index, make(i)?);
            copies.push(cell);
        }
        let parent = chain[first];
        let index = path[first].1;
        Ok(VariantPlan {
            parent,
            index,
            original: self.cells[parent].elements[index].clone(),
            replacement: make(first)?,
            copies,
            original_path: path.to_vec(),
            result: InstanceEdit {
                cell: rewritten[last].0.clone(),
                element: rewritten[last].1,
                created_cells,
                split_groups,
                path: points.is_some().then_some(rewritten),
            },
            bytes,
        })
    }
}
