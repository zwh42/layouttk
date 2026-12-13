//! In-memory edits to stored records, independent of viewport approximations.
//! Patches reverse in order, so each sees exactly the record indices it captured.

use crate::document::{FILE_LIMIT, OpenReport, base, open_report, read_layout};
use crate::shapes::{Action, Delta};
use crate::{Failure, MAX_HISTORY_BYTES, Result, instances, pcell, success};
use layouttk::hierarchy::scene::SceneIndex;
use layouttk::{Element, Format, Layout, Point, TableEntry};
use serde::Serialize;
use std::collections::VecDeque;
use std::io;
use std::path::{Path, PathBuf};
use std::rc::Rc;

const MAX_EDITS: usize = 100;

pub enum Edit {
    Move { dx: i64, dy: i64 },
    Text(String),
}

enum Change {
    AddCell(String),
    Record { element: usize, edit: RecordEdit },
    Shapes(Delta),
    Placement(instances::Patch),
    Pcell(pcell::Patch),
}

enum RecordEdit {
    Origin {
        before: Point,
        after: Point,
    },
    Label {
        before: String,
        reference: Option<u64>,
        after: String,
    },
}

struct Patch {
    cell: usize,
    change: Change,
    revision: u64,
}

impl Patch {
    fn bytes(&self) -> usize {
        match &self.change {
            Change::Record {
                edit: RecordEdit::Label { before, after, .. },
                ..
            } => before.len() + after.len(),
            Change::AddCell(name) => name.len(),
            Change::Record { .. } => 0,
            Change::Shapes(delta) => delta.bytes(),
            Change::Placement(patch) => patch.bytes(),
            Change::Pcell(patch) => patch.bytes(),
        }
    }

    fn apply(&self, layout: &mut Layout, undo: bool) -> Result<()> {
        let (record, edit) = match &self.change {
            Change::AddCell(name) => {
                if undo {
                    // Edits to, or references into, this new cell appear later
                    // in history. They must already have been reversed.
                    if layout.cells.len() != self.cell + 1
                        || layout.cells[self.cell].name != *name
                        || !layout.cells[self.cell].elements.is_empty()
                    {
                        return Err(Failure::new("invalid_edit", "Stale cell creation history"));
                    }
                    layout.cells.pop();
                } else {
                    layout.add_cell(name.as_str())?;
                }
                return Ok(());
            }
            Change::Placement(patch) => return patch.apply(layout, self.cell, undo),
            Change::Pcell(patch) => return patch.apply(layout, self.cell, undo),
            Change::Shapes(delta) => {
                return delta.apply(&mut layout.cells[self.cell].elements, undo);
            }
            Change::Record { element, edit } => (
                layout.cells[self.cell].elements[*element].unadorned_mut(),
                edit,
            ),
        };
        let base = match record {
            Element::Repeated { element, .. } => element.as_mut(),
            other => other,
        };
        match (edit, base) {
            (RecordEdit::Origin { before, after }, Element::Reference { origin, .. }) => {
                *origin = if undo { *before } else { *after };
            }
            (
                RecordEdit::Label {
                    before,
                    after,
                    reference,
                },
                Element::Text {
                    text,
                    text_reference,
                    ..
                },
            ) => {
                text.clone_from(if undo { before } else { after });
                // Leave any shared TEXTSTRING definition and its annotations untouched.
                *text_reference = if undo { *reference } else { None };
            }
            _ => unreachable!("edit history preserves all record types and indices"),
        }
        Ok(())
    }
}

/// Transactions clone just the timeline handles. Revisions remain distinct after
/// branching, even when the oldest still undoable state is no longer the original.
#[derive(Clone, Default)]
struct History {
    edits: VecDeque<Rc<Patch>>,
    cursor: usize,
    base: u64,
    issued: u64,
}

impl History {
    fn revision(&self) -> u64 {
        if self.cursor == 0 {
            self.base
        } else {
            self.edits[self.cursor - 1].revision
        }
    }

    fn push(&mut self, cell: usize, change: Change) -> Result<()> {
        self.edits.truncate(self.cursor);
        self.issued = self
            .issued
            .checked_add(1)
            .ok_or_else(|| Failure::new("history_limit", "Revision counter exhausted"))?;
        let patch = Patch {
            cell,
            change,
            revision: self.issued,
        };
        if patch.bytes() > MAX_HISTORY_BYTES {
            return Err(Failure::new(
                "history_limit",
                "Edit exceeds the 8 MiB undo budget",
            ));
        }
        self.edits.push_back(Rc::new(patch));
        let mut bytes = self.edits.iter().map(|p| p.bytes()).sum::<usize>();
        while self.edits.len() > MAX_EDITS || bytes > MAX_HISTORY_BYTES {
            let oldest = self.edits.pop_front().expect("history over budget");
            self.base = oldest.revision;
            bytes -= oldest.bytes();
        }
        self.cursor = self.edits.len();
        Ok(())
    }

    fn inventory(&self, id: i64, scene: &SceneIndex) -> Result<Vec<u8>> {
        #[derive(Serialize)]
        struct Report<'a> {
            #[serde(flatten)]
            inventory: OpenReport<'a>,
            revision: u64,
            dirty: bool,
            can_undo: bool,
            can_redo: bool,
        }
        let revision = self.revision();
        success(
            id,
            Report {
                inventory: open_report(scene)?,
                revision,
                dirty: revision != 0,
                can_undo: self.cursor > 0,
                can_redo: self.cursor < self.edits.len(),
            },
        )
    }
}

pub struct Editor {
    scene: SceneIndex,
    source: Option<(PathBuf, PathBuf)>,
    history: History,
}

impl Editor {
    fn validate_name(cell: &str) -> Result<()> {
        if cell.is_empty() || !cell.bytes().all(|c| c.is_ascii_graphic()) {
            return Err(Failure::new(
                "invalid_edit",
                "A cell name requires printable ASCII without spaces",
            ));
        }
        Ok(())
    }

    pub fn new(cell: String, dbu_nm: f64) -> Result<Self> {
        Self::validate_name(&cell)?;
        let mut layout =
            Layout::new("LAYOUTTK", dbu_nm * 1e-9).map_err(|e| Failure::new("invalid_edit", e))?;
        layout.add_cell(cell)?;
        Ok(Self {
            scene: SceneIndex::new(layout)?,
            source: None,
            history: History::default(),
        })
    }

    pub fn open(path: &Path) -> Result<Self> {
        let scene = SceneIndex::new(read_layout(path)?)?;
        Ok(Self {
            scene,
            source: Some((path.to_owned(), path.canonicalize()?)),
            history: History::default(),
        })
    }

    pub fn scene(&self) -> &SceneIndex {
        &self.scene
    }

    pub fn inventory(&self, id: i64) -> Result<Vec<u8>> {
        self.history.inventory(id, &self.scene)
    }

    pub fn edit(&mut self, id: i64, name: &str, element: usize, edit: Edit) -> Result<Vec<u8>> {
        let layout = self.scene.layout();
        let invalid = |reason: &str| {
            Failure::new(
                "invalid_edit",
                format!("Cell {name:?}, element {element}: {reason}"),
            )
        };
        let cell = self.definition(name)?;
        let record = layout.cells[cell]
            .elements
            .get(element)
            .ok_or_else(|| invalid("unknown record"))?;
        let change = match (edit, base(record)) {
            (
                Edit::Move { dx, dy },
                Element::Reference {
                    origin,
                    array: None,
                    ..
                },
            ) => {
                if (dx, dy) == (0, 0) {
                    return self.inventory(id);
                }
                let after = Point {
                    x: origin
                        .x
                        .checked_add(dx)
                        .ok_or_else(|| invalid("x exceeds signed DBU range"))?,
                    y: origin
                        .y
                        .checked_add(dy)
                        .ok_or_else(|| invalid("y exceeds signed DBU range"))?,
                };
                RecordEdit::Origin {
                    before: *origin,
                    after,
                }
            }
            (Edit::Move { .. }, Element::Reference { .. }) => {
                return Err(invalid("cannot move a single member of an array"));
            }
            (Edit::Move { .. }, _) => return Err(invalid("select a direct reference to move")),
            (
                Edit::Text(after),
                Element::Text {
                    text,
                    text_reference,
                    ..
                },
            ) => {
                if &after == text {
                    return self.inventory(id);
                }
                if !after.is_ascii() || after.as_bytes().contains(&0) {
                    return Err(invalid("label requires ASCII without NUL"));
                }
                // A by-value binding on the new string would silently attach
                // unrelated table annotations when the target is OASIS.
                if layout.table_properties.iter().any(|table| {
                    table.reference.is_none()
                        && matches!(&table.entry, TableEntry::Text(s) if s == &after)
                }) {
                    return Err(invalid(
                        "new label would acquire OASIS TEXTSTRING annotations",
                    ));
                }
                RecordEdit::Label {
                    before: text.clone(),
                    reference: *text_reference,
                    after,
                }
            }
            (Edit::Text(_), _) => return Err(invalid("select a TEXT record to rename")),
        };
        self.apply(
            id,
            cell,
            Change::Record {
                element,
                edit: change,
            },
        )
    }

    pub fn definition(&self, name: &str) -> Result<usize> {
        self.scene
            .layout()
            .cells
            .iter()
            .position(|c| c.name == name)
            .ok_or_else(|| Failure::new("invalid_edit", format!("Unknown definition {name:?}")))
    }

    pub fn geometry(&self, id: i64, name: &str, element: usize) -> Result<Vec<u8>> {
        let cell = self.definition(name)?;
        let records = &self.scene.layout().cells[cell].elements;
        success(id, crate::shapes::geometry(records, element)?)
    }

    pub fn shapes(&mut self, id: i64, name: &str, action: Action) -> Result<Vec<u8>> {
        let cell = self.definition(name)?;
        let Some(delta) = action.prepare(&self.scene.layout().cells[cell].elements)? else {
            return self.inventory(id);
        };
        self.apply(id, cell, Change::Shapes(delta))
    }

    pub fn add_cell(&mut self, id: i64, name: String) -> Result<Vec<u8>> {
        Self::validate_name(&name)?;
        let layout = self.scene.layout();
        // Layout::add_cell adopts matching orphan CELLNAME annotations. Avoid
        // transferring third-party data into a newly drawn definition.
        if layout.cells.iter().any(|c| c.name == name)
            || layout
                .table_properties
                .iter()
                .any(|t| matches!(&t.entry, TableEntry::CellName(n) if n == &name))
        {
            return Err(Failure::new("invalid_edit", "Choose an unused cell name"));
        }
        self.apply(id, layout.cells.len(), Change::AddCell(name))
    }

    pub fn placement(
        &mut self,
        id: i64,
        name: &str,
        prepare: impl FnOnce(&Layout, usize) -> Result<Option<instances::Patch>>,
    ) -> Result<Vec<u8>> {
        let parent = self.definition(name)?;
        let Some(patch) = prepare(self.scene.layout(), parent)? else {
            return self.inventory(id);
        };
        self.apply(id, parent, Change::Placement(patch))
    }

    pub fn ring_pcell(
        &mut self,
        id: i64,
        name: &str,
        element: Option<usize>,
        center: [i64; 2],
        parameters: pcell::Parameters,
    ) -> Result<Vec<u8>> {
        let parent = self.definition(name)?;
        let Some(patch) = pcell::prepare(self.scene.layout(), parent, element, center, parameters)?
        else {
            return self.inventory(id);
        };
        self.apply(id, parent, Change::Pcell(patch))
    }

    fn apply(&mut self, id: i64, cell: usize, change: Change) -> Result<Vec<u8>> {
        let mut history = self.history.clone();
        history.push(cell, change)?;
        self.commit(id, history, false)
    }

    pub fn undo(&mut self, id: i64) -> Result<Vec<u8>> {
        let mut history = self.history.clone();
        history.cursor = history
            .cursor
            .checked_sub(1)
            .ok_or_else(|| Failure::new("history_empty", "Nothing to undo"))?;
        self.commit(id, history, true)
    }

    pub fn redo(&mut self, id: i64) -> Result<Vec<u8>> {
        let mut history = self.history.clone();
        if history.cursor == history.edits.len() {
            return Err(Failure::new("history_empty", "Nothing to redo"));
        }
        history.cursor += 1;
        self.commit(id, history, false)
    }

    fn commit(&mut self, id: i64, history: History, undo: bool) -> Result<Vec<u8>> {
        // Validate and index the candidate before touching either the live
        // document or history. No full document is retained in the undo log.
        let mut layout = self.scene.layout().clone();
        let slot = if undo {
            history.cursor
        } else {
            history.cursor - 1
        };
        history.edits[slot].apply(&mut layout, undo)?;
        let scene = SceneIndex::new(layout).map_err(|e| Failure::new("invalid_edit", e))?;
        let response = history.inventory(id, &scene)?;
        self.scene = scene;
        self.history = history;
        Ok(response)
    }

    pub fn save_as(&self, id: i64, path: &Path) -> Result<Vec<u8>> {
        let Some((parent, name)) = path
            .parent()
            .zip(path.file_name())
            .filter(|_| path.is_absolute())
        else {
            return Err(Failure::new(
                "invalid_request",
                "Expected an absolute output file path",
            ));
        };
        Format::from_path(path)?;
        let dir = parent.canonicalize()?;
        let destination = dir.join(name);
        let exists = || {
            Failure::new(
                "target_exists",
                "Choose a new file. The original and existing files cannot be overwritten.",
            )
        };
        if self
            .source
            .as_ref()
            .is_some_and(|(source, resolved)| path == source || &destination == resolved)
        {
            return Err(exists());
        }
        let response = self.inventory(id)?;
        layouttk::write_new(self.scene.layout(), destination, FILE_LIMIT).map_err(|error| {
            match error {
                layouttk::Error::Io(e) if e.kind() == io::ErrorKind::AlreadyExists => exists(),
                other => Failure::from(other),
            }
        })?;
        Ok(response)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn oversized_save_maps_to_file_limit() {
        let directory = tempfile::tempdir().unwrap();
        let layout = Layout::new("LIMIT", 1e-9).unwrap();
        let target = directory.path().join("small.gds");
        let error = layouttk::write_new(&layout, &target, 1).unwrap_err();
        assert_eq!(Failure::from(error).code, "file_limit");
        assert!(!target.exists());
    }
}
