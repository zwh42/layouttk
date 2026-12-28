//! History stores record changes and any isolated cell copies. Prepare a
//! bounded response before committing the staged index to the session.
use crate::{
    Failure, Result, Session,
    document::{OpenReport, open_report},
    success,
};
use layouttk::{
    Element,
    hierarchy::scene::{PendingPolygon, PolygonDelta},
    layer_view::LayerView,
    polygon_edit::{InstanceEdit, PolygonEdit, PolygonPath},
};
use serde::Serialize;
use std::{collections::VecDeque, io};

const HISTORY_LEN: usize = 64;
const HISTORY_BYTES: usize = 16 * 1024 * 1024;

struct Measure(usize);

impl io::Write for Measure {
    fn write(&mut self, bytes: &[u8]) -> io::Result<usize> {
        self.0 += bytes.len();
        if self.0 > HISTORY_BYTES {
            return Err(io::Error::other(
                "polygon edit exceeds 16 MiB history budget",
            ));
        }
        Ok(bytes.len())
    }
    fn flush(&mut self) -> io::Result<()> {
        Ok(())
    }
}

struct Delta {
    polygon: PolygonDelta,
    previous: u64,
    next: u64,
    bytes: usize,
}

#[derive(Default)]
pub(super) struct History {
    undo: VecDeque<Delta>,
    redo: Vec<Delta>,
    revision: u64,
    current: u64,
    saved: u64,
}

impl History {
    pub fn modified(&self) -> bool {
        self.current != self.saved
    }
    pub fn mark_saved(&mut self) {
        self.saved = self.current;
    }
    fn check(&self, revision: u64) -> Result<()> {
        if revision != self.revision {
            return Err(Failure::new(
                "stale_revision",
                "The document changed. Select the polygon again.",
            ));
        }
        Ok(())
    }
}

#[derive(Serialize)]
struct Edited<'a> {
    #[serde(flatten)]
    document: OpenReport<'a>,
    revision: u64,
    can_undo: bool,
    can_redo: bool,
    modified: bool,
    focus_cell: &'a str,
    focus_element: Option<usize>,
    #[serde(skip_serializing_if = "Option::is_none")]
    focus_occurrence: Option<&'a PolygonPath>,
    #[serde(skip_serializing_if = "Option::is_none")]
    instance: Option<&'a InstanceEdit>,
}

enum Direction {
    New,
    Undo(u64),
    Redo(u64),
}

impl History {
    fn prepare(
        &self,
        id: i64,
        pending: &PendingPolygon<'_>,
        view: &mut Option<LayerView>,
        profile: Option<&LayerView>,
        direction: Direction,
    ) -> Result<Vec<u8>> {
        let scene = pending.scene();
        let delta = pending.delta();
        // A coordinate change preserves every numeric layer and text/shape
        // membership. Rebind styles only for an insertion or a deletion.
        let replacement = if delta.before().is_none() || delta.after().is_none() {
            Some(match profile {
                Some(profile) => profile.rebind(scene.layout())?,
                None => LayerView::new(scene.layout())?,
            })
        } else {
            None
        };
        let layers = replacement
            .as_ref()
            .or(view.as_ref())
            .expect("open document")
            .layers();
        let undoing = matches!(direction, Direction::Undo(_));
        let (can_undo, can_redo, state, focus) = match direction {
            Direction::New => (true, false, self.revision + 1, delta.after()),
            Direction::Undo(previous) => (self.undo.len() > 1, true, previous, delta.before()),
            Direction::Redo(next) => (true, self.redo.len() > 1, next, delta.after()),
        };
        let reply = success(
            id,
            Edited {
                document: open_report(scene, layers)?,
                revision: self.revision + 1,
                can_undo,
                can_redo,
                modified: state != self.saved,
                focus_cell: match delta.instance() {
                    Some(instance) if !undoing => &instance.cell,
                    _ => delta.cell(),
                },
                focus_element: focus.is_some().then_some(delta.index()),
                focus_occurrence: if undoing {
                    delta.original_path()
                } else {
                    delta.instance().and_then(|edit| edit.path.as_ref())
                },
                instance: delta.instance(),
            },
        )?;
        if replacement.is_some() {
            *view = replacement;
        }
        Ok(reply)
    }
}

impl Session {
    pub fn change_polygon(
        &mut self,
        id: i64,
        revision: u64,
        change: PolygonEdit,
        occurrence: Option<PolygonPath>,
        confirm_shared: bool,
    ) -> Result<Vec<u8>> {
        self.history.check(revision)?;
        let scene = self
            .scene
            .as_mut()
            .ok_or_else(|| Failure::new("no_document", "Open a layout first"))?;
        let source = scene.layout();
        let name = change.cell();
        let cell_index = source
            .cells
            .iter()
            .position(|c| c.name == name)
            .ok_or_else(|| Failure::new("unknown_cell", "Choose an existing cell"))?;
        let old = change
            .element()
            .and_then(|i| source.cells[cell_index].elements.get(i));
        if confirm_shared && occurrence.is_some() {
            return Err(Failure::new(
                "invalid_scope",
                "Choose one occurrence or all placements",
            ));
        }
        if occurrence.is_none()
            && !confirm_shared
            && (scene.cell_is_referenced(name)
                || old.is_some_and(|e| matches!(e.unadorned(), Element::Repeated { .. })))
        {
            return Err(Failure::new(
                "shared_definition",
                "Confirm the edit to all instances and repetitions of this definition",
            ));
        }
        let mut size = Measure(name.len());
        let measure = |size: &mut Measure, e: Option<&Element>| {
            serde_json::to_writer(size, &e).map_err(|e| Failure::new("history_limit", e))
        };
        measure(&mut size, old)?;
        let pending = match &occurrence {
            Some(path) => scene.stage_polygon_at(&change, path)?,
            None => scene.stage_polygon(&change)?,
        };
        let polygon = pending.delta();
        size.0 += polygon.variant_bytes();
        measure(&mut size, polygon.after())?;
        if polygon.before() == polygon.after() {
            return Err(Failure::new("unchanged", "Polygon vertices are unchanged"));
        }
        let reply = self.history.prepare(
            id,
            &pending,
            &mut self.view,
            self.profile.as_ref(),
            Direction::New,
        )?;
        let delta = Delta {
            polygon: pending.commit(),
            previous: self.history.current,
            next: revision + 1,
            bytes: size.0,
        };
        let history = &mut self.history;
        history.redo.clear();
        history.current = delta.next;
        history.revision += 1;
        history.undo.push_back(delta);
        let mut bytes: usize = history.undo.iter().map(|d| d.bytes).sum();
        while history.undo.len() > HISTORY_LEN || bytes > HISTORY_BYTES {
            bytes -= history.undo.pop_front().expect("nonempty history").bytes;
        }
        Ok(reply)
    }

    pub fn play_edit(&mut self, id: i64, revision: u64, redo: bool) -> Result<Vec<u8>> {
        self.history.check(revision)?;
        let delta = (if redo {
            self.history.redo.last()
        } else {
            self.history.undo.back()
        })
        .ok_or_else(|| Failure::new("history_empty", "No polygon edit available"))?;
        let direction = if redo {
            Direction::Redo(delta.next)
        } else {
            Direction::Undo(delta.previous)
        };
        let scene = self
            .scene
            .as_mut()
            .ok_or_else(|| Failure::new("no_document", "Open a layout first"))?;
        let pending = scene.stage_replay(&delta.polygon, !redo)?;
        let reply = self.history.prepare(
            id,
            &pending,
            &mut self.view,
            self.profile.as_ref(),
            direction,
        )?;
        pending.commit();
        let history = &mut self.history;
        if redo {
            let d = history.redo.pop().expect("checked redo");
            history.current = d.next;
            history.undo.push_back(d);
        } else {
            let d = history.undo.pop_back().expect("checked undo");
            history.current = d.previous;
            history.redo.push(d);
        }
        history.revision += 1;
        Ok(reply)
    }
}
