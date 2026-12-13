//! In-memory edits to stored records, independent of viewport approximations.
//! Record indices remain stable since neither operation inserts or removes records.

use crate::document::{FILE_LIMIT, OpenReport, base, open_report, read_layout};
use crate::{Failure, Result, success};
use layouttk::hierarchy::scene::SceneIndex;
use layouttk::{Element, Format, Layout, Point, TableEntry};
use serde::Serialize;
use std::collections::VecDeque;
use std::fs;
use std::io::{self, Write};
use std::path::{Path, PathBuf};
use std::rc::Rc;
use tempfile::NamedTempFile;

const MAX_EDITS: usize = 100;
const MAX_TEXT_BYTES: usize = 8 * 1024 * 1024;

// Stop at the output budget even if a compact input would expand on export.
struct LimitedOutput<W> {
    inner: W,
    remaining: u64,
}

impl<W: Write> Write for LimitedOutput<W> {
    fn write(&mut self, data: &[u8]) -> io::Result<usize> {
        if data.len() as u64 > self.remaining {
            return Err(io::Error::new(
                io::ErrorKind::FileTooLarge,
                "Output exceeds the desktop limit of 512 MiB",
            ));
        }
        let count = self.inner.write(data)?;
        self.remaining -= count as u64;
        Ok(count)
    }

    fn flush(&mut self) -> io::Result<()> {
        self.inner.flush()
    }
}

pub enum Edit {
    Move { dx: i64, dy: i64 },
    Text(String),
}

enum Change {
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
    element: usize,
    change: Change,
    revision: u64,
}

impl Patch {
    fn bytes(&self) -> usize {
        match &self.change {
            Change::Origin { .. } => 0,
            Change::Label { before, after, .. } => before.len() + after.len(),
        }
    }

    fn apply(&self, layout: &mut Layout, undo: bool) {
        let record = layout.cells[self.cell].elements[self.element].unadorned_mut();
        let base = match record {
            Element::Repeated { element, .. } => element.as_mut(),
            other => other,
        };
        match (&self.change, base) {
            (Change::Origin { before, after }, Element::Reference { origin, .. }) => {
                *origin = if undo { *before } else { *after };
            }
            (
                Change::Label {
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

    fn push(&mut self, cell: usize, element: usize, change: Change) -> Result<()> {
        self.edits.truncate(self.cursor);
        self.issued = self
            .issued
            .checked_add(1)
            .ok_or_else(|| Failure::new("history_limit", "Revision counter exhausted"))?;
        let patch = Patch {
            cell,
            element,
            change,
            revision: self.issued,
        };
        if patch.bytes() > MAX_TEXT_BYTES {
            return Err(Failure::new(
                "history_limit",
                "Label exceeds the 8 MiB undo budget",
            ));
        }
        self.edits.push_back(Rc::new(patch));
        let mut bytes = self.edits.iter().map(|p| p.bytes()).sum::<usize>();
        while self.edits.len() > MAX_EDITS || bytes > MAX_TEXT_BYTES {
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
    source: PathBuf,
    resolved_source: PathBuf,
    history: History,
}

impl Editor {
    pub fn open(path: &Path) -> Result<Self> {
        let scene = SceneIndex::new(read_layout(path)?)?;
        Ok(Self {
            scene,
            source: path.to_owned(),
            resolved_source: path.canonicalize()?,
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
        let cell = layout
            .cells
            .iter()
            .position(|c| c.name == name)
            .ok_or_else(|| invalid("unknown definition"))?;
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
                Change::Origin {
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
                Change::Label {
                    before: text.clone(),
                    reference: *text_reference,
                    after,
                }
            }
            (Edit::Text(_), _) => return Err(invalid("select a TEXT record to rename")),
        };
        let mut history = self.history.clone();
        history.push(cell, element, change)?;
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
        history.edits[slot].apply(&mut layout, undo);
        let scene = SceneIndex::new(layout)?;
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
        let format = Format::from_path(path)?;
        let dir = parent.canonicalize()?;
        let destination = dir.join(name);
        let exists = || {
            Failure::new(
                "target_exists",
                "Choose a new file. The original and existing files cannot be overwritten.",
            )
        };
        if path == self.source || destination == self.resolved_source {
            return Err(exists());
        }
        // lstat also rejects dangling symlinks. persist_noclobber protects the
        // final publication if a different writer creates the name meanwhile.
        match fs::symlink_metadata(&destination) {
            Ok(_) => return Err(exists()),
            Err(e) if e.kind() == io::ErrorKind::NotFound => {}
            Err(e) => return Err(e.into()),
        }
        let response = self.inventory(id)?;
        let mut tmp = NamedTempFile::new_in(dir)?;
        let output = LimitedOutput {
            inner: tmp.as_file_mut(),
            remaining: FILE_LIMIT,
        };
        layouttk::write_to(self.scene.layout(), output, format)?;
        tmp.as_file().sync_all()?;
        tmp.persist_noclobber(destination).map_err(|e| {
            if e.error.kind() == io::ErrorKind::AlreadyExists {
                exists()
            } else {
                e.error.into()
            }
        })?;
        Ok(response)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn output_limit_stops_writes_before_crossing_the_budget() {
        let mut output = LimitedOutput {
            inner: Vec::new(),
            remaining: 4,
        };
        output.write_all(&[1, 2, 3]).unwrap();
        let error = output.write_all(&[4, 5]).unwrap_err();
        assert_eq!(
            Failure::from(layouttk::Error::from(error)).code,
            "file_limit"
        );
        assert_eq!(output.inner, [1, 2, 3]);
        output.write_all(&[4]).unwrap();
        assert_eq!(output.remaining, 0);
    }
}
