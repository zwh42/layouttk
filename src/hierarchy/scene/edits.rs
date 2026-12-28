//! Refit only the changed branch for a vertex replacement. Keep the old
//! indices alive until the caller has successfully prepared the response.
use super::*;
use crate::hierarchy::variants::VariantPlan;
use crate::polygon_edit::{InstanceEdit, PolygonEdit, PolygonInfo, PolygonPath};

impl Entry {
    fn expanded(self, record: &Element) -> Result<Aabb> {
        let bb = self.bounds();
        let (_, rep) = element_and_repeat(record);
        let bb = rep.map_or(bb, |r| bb.expand_local_repetition(r));
        checked(bb)?;
        Ok(bb)
    }
}

impl Node {
    // Search by the old expanded bounds and record id. Sibling subtrees are
    // immutable and shared. A change may shrink, enlarge or move the bounds.
    fn refit(&self, old: Aabb, next: Entry, records: &[Element]) -> Result<Option<Self>> {
        if self.bounds.union(old) != self.bounds {
            return Ok(None);
        }
        match &self.children {
            Children::Leaf(entries) => {
                let Some(i) = entries.iter().position(|e| e.id == next.id) else {
                    return Ok(None);
                };
                let mut entries = entries.clone();
                entries[i] = next;
                let mut bounds = next.expanded(&records[next.id])?;
                for entry in &entries {
                    bounds = bounds.union(entry.expanded(&records[entry.id])?);
                }
                Ok(Some(Self {
                    bounds,
                    children: Children::Leaf(entries),
                }))
            }
            Children::Branch(pair) => {
                for i in 0..2 {
                    if let Some(node) = pair[i].refit(old, next, records)? {
                        let mut children = pair.as_ref().clone();
                        children[i] = node;
                        return Ok(Some(Self {
                            bounds: children[0].bounds.union(children[1].bounds),
                            children: Children::Branch(Arc::new(children)),
                        }));
                    }
                }
                Ok(None)
            }
        }
    }
}

struct Change {
    ci: usize,
    cell: String,
    index: usize,
    before: Option<Element>,
    after: Option<Element>,
    previous: Arc<()>,
    next: Arc<()>,
    variant: Option<Box<VariantPlan>>,
}

/// One reversible change to a source polygon, bound to this index and its
/// exact history branch. Definition edits store at most two records. Local
/// variants also own a bounded splice and the new cell definitions.
#[derive(Clone)]
pub struct PolygonDelta(Arc<Change>);

impl PolygonDelta {
    /// Affected definition.
    pub fn cell(&self) -> &str {
        &self.0.cell
    }
    /// Record number before deletion or after insertion.
    pub fn index(&self) -> usize {
        self.0.index
    }
    /// The original record, absent for an insertion.
    pub fn before(&self) -> Option<&Element> {
        self.0.before.as_ref()
    }
    /// The edited record, absent for a deletion.
    pub fn after(&self) -> Option<&Element> {
        self.0.after.as_ref()
    }

    /// Only present when editing one occurrence.
    pub fn instance(&self) -> Option<&InstanceEdit> {
        self.0.variant.as_ref().map(|v| &v.result)
    }

    /// Original placement path, before isolation.
    pub fn original_path(&self) -> Option<&PolygonPath> {
        self.0.variant.as_ref().map(|v| &v.original_path)
    }

    /// Conservative copy payload charged in addition to the two polygon records.
    pub fn variant_bytes(&self) -> usize {
        self.0.variant.as_ref().map_or(0, |v| v.bytes)
    }

    fn apply(&self, scene: &mut SceneIndex, reverse: bool) {
        let delta = &self.0;
        let (from, to, state) = if reverse {
            (self.after(), self.before(), &delta.previous)
        } else {
            (self.before(), self.after(), &delta.next)
        };
        scene.state = state.clone();
        if let Some(v) = &delta.variant {
            v.apply(&mut scene.layout, reverse);
            return;
        }
        let records = &mut scene.layout.cells[delta.ci].elements;
        match (from, to) {
            (Some(_), Some(record)) => records[delta.index] = record.clone(),
            (None, Some(record)) => records.insert(delta.index, record.clone()),
            (Some(_), None) => {
                records.remove(delta.index);
            }
            (None, None) => unreachable!("polygon delta contains a record"),
        }
    }
}

// Keep the old name map and dependencies until the command response fits.
// Unchanged cells keep their existing trees, including across undo and redo.
pub(super) struct Graph {
    pub(super) order: Vec<usize>,
    by_name: HashMap<String, usize>,
    pub(super) children: Vec<Dependencies>,
    incoming: Vec<u8>,
    tail: Vec<CellIndex>,
}

/// A consistent edited view. Dropping this guard without calling
/// [`commit`](Self::commit) restores the exact model and spatial index.
#[must_use = "uncommitted polygon changes are rolled back"]
pub struct PendingPolygon<'a> {
    scene: &'a mut SceneIndex,
    delta: PolygonDelta,
    reverse: bool,
    saved: Vec<(usize, CellIndex)>,
    layers: Option<BTreeSet<Layer>>,
    graph: Option<Graph>,
    committed: bool,
}

impl Drop for PendingPolygon<'_> {
    fn drop(&mut self) {
        if !self.committed {
            self.delta.apply(self.scene, !self.reverse);
            for (ci, previous) in self.saved.drain(..) {
                self.scene.cells[ci] = previous;
            }
            if let Some(layers) = self.layers.take() {
                self.scene.all_layers = layers;
            }
            if let Some(old) = self.graph.take() {
                self.scene.cells.extend(old.tail);
                self.scene.cells.truncate(old.order.len());
                self.scene.order = old.order;
                self.scene.by_name = old.by_name;
                self.scene.children = old.children;
                self.scene.incoming = old.incoming;
            }
        }
    }
}

impl PendingPolygon<'_> {
    /// Inspect the proposed view before committing the edit.
    pub fn scene(&self) -> &SceneIndex {
        self.scene
    }
    /// Inspect both records, in the original forward direction.
    pub fn delta(&self) -> &PolygonDelta {
        &self.delta
    }
    /// Keep the proposed state and return the record for bounded undo history.
    pub fn commit(mut self) -> PolygonDelta {
        self.committed = true;
        self.delta.clone()
    }

    fn refresh(&mut self) -> Result<()> {
        let change = &self.delta.0;
        let scene = &mut self.scene;
        if let Some(plan) = &change.variant
            && !plan.result.created_cells.is_empty()
        {
            let previous_len = scene.cells.len();
            let len = scene.layout.cells.len();
            self.graph = Some(Graph {
                order: std::mem::take(&mut scene.order),
                by_name: std::mem::take(&mut scene.by_name),
                children: std::mem::take(&mut scene.children),
                incoming: std::mem::take(&mut scene.incoming),
                tail: scene.cells.split_off(len.min(previous_len)),
            });
            self.layers = Some(std::mem::take(&mut scene.all_layers));
            scene.cells.resize_with(len, CellIndex::default);
            scene.index_graph(self.graph.as_ref().map(|g| (g, plan.parent)))?;
            let mut budget = MAX_LAYER_MEMBERSHIPS;
            let mut dirty = vec![false; len];
            for &ci in &scene.order {
                if ci == plan.parent
                    || ci >= previous_len
                    || scene.children[ci].iter().any(|&(c, _)| dirty[c])
                {
                    let next = scene.build_cell(ci)?;
                    self.saved
                        .push((ci, std::mem::replace(&mut scene.cells[ci], next)));
                    dirty[ci] = true;
                }
                let layers = &scene.cells[ci].layers;
                budget = budget
                    .checked_sub(layers.len())
                    .ok_or_else(|| Error::invalid("scene layer index exceeds its budget"))?;
                scene.all_layers.extend(layers);
            }
            return Ok(());
        }
        let mut dirty = vec![false; scene.cells.len()];
        let mut total: usize = scene.cells.iter().map(|c| c.layers.len()).sum();
        for &ci in &scene.order {
            if ci != change.ci && !scene.children[ci].iter().any(|&(child, _)| dirty[child]) {
                continue;
            }
            let old = &scene.cells[ci];
            let before = if self.reverse {
                self.delta.after()
            } else {
                self.delta.before()
            };
            let split_shape = change
                .variant
                .as_ref()
                .is_some_and(|v| v.result.split_groups != 0);
            let next = if ci == change.ci
                && !split_shape
                && change.before.is_some()
                && change.after.is_some()
            {
                let entry = |record: &Element| -> Result<Entry> {
                    let (base, _) = element_and_repeat(record);
                    let (bounds, _) = scene.single_bounds(base)?;
                    let bb = bounds.ok_or_else(|| Error::invalid("missing polygon bounds"))?;
                    Ok(Entry {
                        id: change.index,
                        local: checked(bb)?,
                    })
                };
                let prev = before.expect("replacement");
                let records = &scene.layout.cells[ci].elements;
                let next = entry(&records[change.index])?;
                let prior = entry(prev)?.expanded(prev)?;
                let root = old
                    .root
                    .as_ref()
                    .ok_or_else(|| Error::invalid("missing polygon index"))?
                    .refit(prior, next, records)?
                    .ok_or_else(|| Error::invalid("missing indexed polygon"))?;
                CellIndex {
                    root: Some(root),
                    abs_pad: old.abs_pad,
                    layers: old.layers.clone(),
                }
            } else {
                // Inserting or deleting can shift record numbers. A parent
                // can have many distinct placements of the changed child.
                scene.build_cell(ci)?
            };
            total = total - old.layers.len() + next.layers.len();
            if total > MAX_LAYER_MEMBERSHIPS {
                return Err(Error::invalid("scene layer index exceeds its budget"));
            }
            dirty[ci] = old.abs_pad != next.abs_pad
                || old.layers != next.layers
                || old.root.as_ref().map(|r| r.bounds) != next.root.as_ref().map(|r| r.bounds);
            self.saved
                .push((ci, std::mem::replace(&mut scene.cells[ci], next)));
        }
        if change.before.is_none() || change.after.is_none() {
            let layers = scene
                .cells
                .iter()
                .flat_map(|c| c.layers.iter().copied())
                .collect();
            self.layers = Some(std::mem::replace(&mut scene.all_layers, layers));
        }
        Ok(())
    }
}

impl SceneIndex {
    fn require_complete(&self) -> Result<()> {
        if self.source.is_some() {
            return Err(Error::invalid("a filtered layer review is read-only"));
        }
        Ok(())
    }

    /// Get exact local vertices and placement scope without scanning unrelated records.
    pub fn polygon_info(&self, cell: &str, element: usize) -> Result<PolygonInfo> {
        self.layout
            .stored_polygon(cell, element, self.cell_is_referenced(cell))
    }

    /// Validate one edit, refresh dependent indices and stage the new view.
    /// Errors leave the layout and all query caches unchanged.
    pub fn stage_polygon(&mut self, change: &PolygonEdit) -> Result<PendingPolygon<'_>> {
        self.require_complete()?;
        let ci = self.cell_id(change.cell())?;
        let before = change
            .element()
            .and_then(|i| self.layout.cells[ci].elements.get(i))
            .cloned();
        let index = self.layout.edit_polygon(change)?;
        let after = (!matches!(change, PolygonEdit::Delete { .. }))
            .then(|| self.layout.cells[ci].elements[index].clone());
        let previous = std::mem::replace(&mut self.state, Arc::new(()));
        let delta = PolygonDelta(Arc::new(Change {
            ci,
            cell: change.cell().into(),
            index,
            before,
            after,
            previous,
            next: self.state.clone(),
            variant: None,
        }));
        self.pending(delta, false)
    }

    /// Isolate and edit one selected polygon. Dropping the pending edit restores
    /// the original cells, all compact repetitions and the prior query graph.
    pub fn stage_polygon_at(
        &mut self,
        change: &PolygonEdit,
        path: &[(String, usize, u64)],
    ) -> Result<PendingPolygon<'_>> {
        self.require_complete()?;
        let plan = self.layout.variant_plan(
            change,
            path,
            |name| self.by_name.get(name).copied(),
            &self.incoming,
        )?;
        let ci = self.cell_id(change.cell())?;
        let index = plan.result.element;
        let before = Some(self.layout.cells[ci].elements[index].clone());
        plan.apply(&mut self.layout, false);
        let after = plan.result.path.as_ref().map(|_| {
            // Copies are appended in path order. The last one owns the selected polygon.
            let owner = if plan.result.created_cells.is_empty() {
                ci
            } else {
                self.layout.cells.len() - 1
            };
            self.layout.cells[owner].elements[index].clone()
        });
        let previous = std::mem::replace(&mut self.state, Arc::new(()));
        let delta = PolygonDelta(Arc::new(Change {
            ci,
            cell: change.cell().into(),
            index,
            before,
            after,
            previous,
            next: self.state.clone(),
            variant: Some(Box::new(plan)),
        }));
        self.pending(delta, false)
    }

    /// Undo (reverse = true) or redo a committed edit. A delta cannot be
    /// applied out of order, across history branches or to a different file.
    pub fn stage_replay(
        &mut self,
        delta: &PolygonDelta,
        reverse: bool,
    ) -> Result<PendingPolygon<'_>> {
        self.require_complete()?;
        let expected = if reverse {
            &delta.0.next
        } else {
            &delta.0.previous
        };
        if !Arc::ptr_eq(&self.state, expected) {
            return Err(Error::invalid(
                "polygon history does not match the current scene",
            ));
        }
        delta.apply(self, reverse);
        self.pending(delta.clone(), reverse)
    }

    fn pending(&mut self, delta: PolygonDelta, reverse: bool) -> Result<PendingPolygon<'_>> {
        let mut pending = PendingPolygon {
            scene: self,
            delta,
            reverse,
            saved: Vec::new(),
            layers: None,
            graph: None,
            committed: false,
        };
        pending.refresh()?;
        Ok(pending)
    }
}
