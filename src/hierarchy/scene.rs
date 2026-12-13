//! Read-only, bounded viewport queries on a loaded hierarchical layout.
//!
//! The index owns the model so edits cannot invalidate cached extents. A frame
//! contains complete placed contours for display.
//! Clip to the viewport in the renderer. Low-detail array proxies are explicitly
//! marked and must never be used for measurements or file generation.

use super::windows::{Aabb, ArrayBlock, shape_bounds_and_abs_pad, split_block};
use super::{
    Placement, Position, compose, element_outline, invalid_overflow, repeat_offset,
    transform_element,
};
use crate::{Element, Error, Layer, Layout, Point, Repetition, Result};
use serde::Serialize;
use std::collections::{BTreeSet, HashMap};
use std::rc::Rc;

const MAX_POINTS: usize = 500_000;
const MAX_STRING_BYTES: usize = 2 * 1024 * 1024;
const MAX_VISITS: usize = 1_000_000;
const MAX_CANDIDATE_POINTS: usize = 4 * MAX_POINTS;
const MAX_PATH_BYTES: usize = 8192;

/// One frame in root coordinates. A truncated frame omits some candidates.
#[derive(Debug, Default, Serialize)]
pub struct Scene {
    pub items: Vec<SceneItem>,
    pub truncated: bool,
}

/// A placed element or array proxy with its source record and instance path.
#[derive(Debug, Serialize)]
pub struct SceneItem {
    pub kind: &'static str,
    pub layer: [u32; 2],
    /// Open contour (implicit closing edge), or one anchor point for text.
    pub points: Vec<[i64; 2]>,
    pub text: Option<String>,
    pub cell: String,
    /// Zero-based index in the source cell, including unselected records.
    pub element: usize,
    /// First reference record in the selected root, or None for direct shapes and proxies.
    pub instance_element: Option<usize>,
    /// Reference record numbers and zero-based `[column,row]` or `[offset]` indices.
    pub path: String,
    /// Before ancestor transforms and repetition, in cell-local DBU.
    pub local_bounds: Option<[i64; 4]>,
}

fn checked(bb: Aabb) -> Result<[i64; 4]> {
    let coord = |v| i64::try_from(v).map_err(|_| invalid_overflow());
    Ok([
        coord(bb.min_x)?,
        coord(bb.min_y)?,
        coord(bb.max_x)?,
        coord(bb.max_y)?,
    ])
}

fn placed(bb: Aabb, at: Placement, abs_pad: i128) -> Result<Aabb> {
    let bb = bb.transform(at)?;
    if at.transform.magnification < 1.0 && abs_pad > 0 {
        Ok(bb.pad(abs_pad))
    } else {
        Ok(bb)
    }
}

fn element_and_repeat(record: &Element) -> (&Element, Option<&Repetition>) {
    match record.unadorned() {
        Element::Reference { array, .. } => (record.unadorned(), array.as_ref()),
        Element::Repeated { element, array } => (element, Some(array)),
        base => (base, None),
    }
}

// A valid source segment can quantize to a single point when placed. Keep
// these display adjustments separate from the stored path and export APIs.
fn display_outline(shape: &mut Element, tolerance: f64) -> Result<Vec<Point>> {
    if let Element::Path { points, .. } | Element::ExtendedPath { points, .. } = shape {
        points.dedup();
        if points.len() < 2 {
            return Ok(Vec::new());
        }
    }
    match element_outline(shape, tolerance) {
        Err(Error::Invalid(reason)) if reason == "stroke collapses on the database grid" => {
            Ok(Vec::new())
        }
        result => result,
    }
}

// Split by the longest axis to avoid scanning an entire flat cell on every pan.
// Only bounding boxes, element indices and one tree per definition are cached.
struct Node {
    bounds: Aabb,
    children: Children,
}

// Keep single-occurrence extents in the leaf too. Looking up a small slot in
// a repeated polygon should not rescan all vertices at every subdivision.
#[derive(Clone, Copy)]
struct Entry {
    id: usize,
    local: [i64; 4],
}

impl Entry {
    fn bounds(self) -> Aabb {
        let [x0, y0, x1, y1] = self.local;
        Aabb {
            min_x: x0.into(),
            min_y: y0.into(),
            max_x: x1.into(),
            max_y: y1.into(),
        }
    }
}

enum Children {
    Branch(Box<[Node; 2]>),
    Leaf(Box<[Entry]>),
}

impl Node {
    fn build(entries: &mut [(Entry, Aabb)]) -> Self {
        let bounds = entries
            .iter()
            .map(|&(_, bb)| bb)
            .reduce(Aabb::union)
            .unwrap();
        let children = if entries.len() <= 12 {
            Children::Leaf(entries.iter().map(|&(entry, _)| entry).collect())
        } else {
            let mid = entries.len() / 2;
            let x_axis = bounds.max_x - bounds.min_x >= bounds.max_y - bounds.min_y;
            entries.select_nth_unstable_by_key(mid, |&(entry, b)| {
                (
                    if x_axis {
                        b.min_x + b.max_x
                    } else {
                        b.min_y + b.max_y
                    },
                    entry.id,
                )
            });
            let (left, right) = entries.split_at_mut(mid);
            Children::Branch(Box::new([Self::build(left), Self::build(right)]))
        };
        Self { bounds, children }
    }
}

#[derive(Default)]
struct CellIndex {
    root: Option<Node>,
    abs_pad: i128,
    layers: BTreeSet<Layer>,
}

/// Cached view of one validated layout. The index can be shared between threads.
pub struct SceneIndex {
    layout: Layout,
    by_name: HashMap<String, usize>,
    cells: Vec<CellIndex>,
}

impl SceneIndex {
    /// Build a spatial index bottom-up without expanding references or repetitions.
    pub fn new(layout: Layout) -> Result<Self> {
        layout.validate()?;
        let n = layout.cells.len();
        let mut index = Self {
            by_name: layout
                .cells
                .iter()
                .enumerate()
                .map(|(i, c)| (c.name.clone(), i))
                .collect(),
            cells: (0..n).map(|_| CellIndex::default()).collect(),
            layout,
        };
        let mut built = vec![false; n];
        // Bound aggregate layer memberships for pathological deep chains.
        let mut layer_budget = 4_000_000usize;
        for start in 0..n {
            let mut stack = vec![(start, false)];
            while let Some((ci, ready)) = stack.pop() {
                if built[ci] {
                    continue;
                }
                let elements = &index.layout.cells[ci].elements;
                // A definition may have thousands of references to one
                // child. Visit its dependencies and merge its layers once.
                let mut children = BTreeSet::new();
                if !ready {
                    stack.push((ci, true));
                    for record in elements {
                        if let Element::Reference { cell, .. } = record.unadorned() {
                            let child = index.by_name[cell];
                            if !built[child] && children.insert(child) {
                                stack.push((child, false));
                            }
                        }
                    }
                    continue;
                }
                let mut cell = CellIndex::default();
                let mut entries = Vec::new();
                for (i, record) in elements.iter().enumerate() {
                    let (base, rep) = element_and_repeat(record);
                    let (bb, pad) = index.single_bounds(base)?;
                    let Some(bb) = bb else { continue };
                    let entry = Entry {
                        id: i,
                        local: checked(bb)?,
                    };
                    let bb = rep.map_or(bb, |r| bb.expand_local_repetition(r));
                    checked(bb)?;
                    entries.push((entry, bb));
                    cell.abs_pad = cell.abs_pad.max(pad);
                    if let Element::Reference { cell: name, .. } = base {
                        let child = index.by_name[name];
                        if children.insert(child) {
                            cell.layers.extend(&index.cells[child].layers);
                        }
                    } else if let Some(layer) = base.layer() {
                        cell.layers.insert(layer);
                    }
                }
                layer_budget = layer_budget
                    .checked_sub(cell.layers.len())
                    .ok_or_else(|| Error::invalid("scene layer index exceeds its budget"))?;
                if !entries.is_empty() {
                    cell.root = Some(Node::build(&mut entries));
                }
                index.cells[ci] = cell;
                built[ci] = true;
            }
        }
        Ok(index)
    }

    fn single_bounds(&self, base: &Element) -> Result<(Option<Aabb>, i128)> {
        match base {
            Element::Text { origin, .. } => {
                Ok((Some(Aabb::point(origin.x.into(), origin.y.into())), 0))
            }
            Element::Reference {
                cell,
                origin,
                transform,
                ..
            } => {
                let child = &self.cells[self.by_name[cell]];
                let at = Placement {
                    origin: Position::point(*origin),
                    transform: *transform,
                };
                let bb = child
                    .root
                    .as_ref()
                    .map(|node| placed(node.bounds, at, child.abs_pad))
                    .transpose()?;
                Ok((bb, child.abs_pad))
            }
            _ => Ok(shape_bounds_and_abs_pad(base)),
        }
    }

    /// Original, immutable model used by this view.
    pub fn layout(&self) -> &Layout {
        &self.layout
    }

    fn cell_id(&self, name: &str) -> Result<usize> {
        self.by_name
            .get(name)
            .copied()
            .ok_or_else(|| Error::invalid(format!("unknown cell {name:?}")))
    }

    /// Resolve the stored definition by name without scanning the layout.
    /// The returned elements share the indices reported by [`SceneItem`].
    pub fn cell(&self, name: &str) -> Result<&crate::Cell> {
        Ok(&self.layout.cells[self.cell_id(name)?])
    }

    /// Conservative extents including text anchors. Empty definitions have no bounds.
    pub fn bounds(&self, cell: &str) -> Result<Option<[i64; 4]>> {
        self.cells[self.cell_id(cell)?]
            .root
            .as_ref()
            .map(|n| checked(n.bounds))
            .transpose()
    }

    /// Query the viewport `[x0, y0, x1, y1]` in the chosen cell's integer DBU.
    /// `layers` is an allowlist, or `None` for all layers. The scale determines
    /// curve sampling and when dense arrays are shown as proxy rectangles.
    /// In addition to the item limit (1..=100,000), each frame has budgets
    /// of 500,000 output vertices, 2 MiB of string data, two million candidate
    /// source and contour points and one million traversal steps. If a path
    /// collapses on the placed DBU grid, skip it and mark the frame truncated.
    pub fn render(
        &self,
        cell: &str,
        window: [i64; 4],
        layers: Option<&BTreeSet<Layer>>,
        dbu_per_pixel: f64,
        limit: usize,
    ) -> Result<Scene> {
        if !(1..=100_000).contains(&limit) {
            return Err(Error::invalid("scene limit must be in 1..=100000"));
        }
        if !dbu_per_pixel.is_finite() || dbu_per_pixel <= 0. {
            return Err(Error::invalid("scene scale must be positive and finite"));
        }
        let [x0, y0, x1, y1] = window;
        if x0 >= x1 || y0 >= y1 {
            return Err(Error::invalid("window needs x0 < x1 and y0 < y1"));
        }
        let root = self.cell_id(cell)?;
        let mut frame = Frame {
            index: self,
            layers,
            visible_layers: HashMap::new(),
            path_bounds: HashMap::new(),
            omitted: false,
            scale: dbu_per_pixel,
            lower: Point { x: x0, y: y0 },
            upper: Point { x: x1, y: y1 },
            limit,
            points: MAX_POINTS,
            candidates: MAX_CANDIDATE_POINTS,
            strings: MAX_STRING_BYTES,
            scene: Scene::default(),
            pending: Vec::new(),
        };
        frame.enter(root, Placement::identity(), cell.to_owned(), None)?;
        frame.run()
    }
}

struct Instance {
    cell: usize,
    instance_element: Option<usize>,
    at: Placement,
    path: String,
}

enum Task<'a> {
    Visit(&'a Node),
    Element(&'a Entry, Span),
}

enum Span {
    Whole,
    Array(ArrayBlock),
    Offset(usize),
}

struct Frame<'a> {
    index: &'a SceneIndex,
    layers: Option<&'a BTreeSet<Layer>>,
    visible_layers: HashMap<usize, Option<Layer>>,
    path_bounds: HashMap<(usize, usize), Option<[i64; 4]>>,
    omitted: bool,
    scale: f64,
    lower: Point,
    upper: Point,
    limit: usize,
    points: usize,
    candidates: usize,
    strings: usize,
    scene: Scene,
    pending: Vec<(Rc<Instance>, Task<'a>)>,
}

impl<'a> Frame<'a> {
    fn visible(&self, layer: Layer) -> bool {
        self.layers.is_none_or(|allowed| allowed.contains(&layer))
    }

    fn first_visible(&mut self, cell: usize) -> Option<Layer> {
        let layers = &self.index.cells[cell].layers;
        *self
            .visible_layers
            .entry(cell)
            .or_insert_with(|| match self.layers {
                Some(allowed) => layers.intersection(allowed).next().copied(),
                None => layers.first().copied(),
            })
    }

    fn enter(
        &mut self,
        cell: usize,
        at: Placement,
        path: String,
        instance_element: Option<usize>,
    ) -> Result<()> {
        if path.len() > MAX_PATH_BYTES {
            return Err(Error::invalid("scene instance path exceeds 8192 bytes"));
        }
        if let Some(root) = &self.index.cells[cell].root
            && self.first_visible(cell).is_some()
        {
            self.pending.push((
                Rc::new(Instance {
                    cell,
                    at,
                    path,
                    instance_element,
                }),
                Task::Visit(root),
            ));
        }
        Ok(())
    }

    fn intersects(&self, bb: Aabb) -> bool {
        // Closed edges at this stage retain text anchors and degenerate bounds.
        bb.min_x <= self.upper.x.into()
            && bb.max_x >= self.lower.x.into()
            && bb.min_y <= self.upper.y.into()
            && bb.max_y >= self.lower.y.into()
    }

    fn run(mut self) -> Result<Scene> {
        let mut remaining = MAX_VISITS;
        while let Some((instance, task)) = self.pending.pop() {
            if self.scene.truncated || remaining == 0 {
                self.scene.truncated = true;
                break;
            }
            remaining -= 1;
            match task {
                Task::Visit(node) => {
                    let pad = self.index.cells[instance.cell].abs_pad;
                    if !self.intersects(placed(node.bounds, instance.at, pad)?) {
                        continue;
                    }
                    match &node.children {
                        Children::Branch(nodes) => {
                            for n in nodes.iter().rev() {
                                self.pending.push((instance.clone(), Task::Visit(n)));
                            }
                        }
                        Children::Leaf(entries) => {
                            for entry in entries.iter().rev() {
                                self.pending
                                    .push((instance.clone(), Task::Element(entry, Span::Whole)));
                            }
                        }
                    }
                }
                Task::Element(entry, span) => self.visit(&instance, entry, span)?,
            }
        }
        self.scene.truncated |= self.omitted;
        Ok(self.scene)
    }

    fn visit(&mut self, parent: &Rc<Instance>, entry: &'a Entry, span: Span) -> Result<()> {
        let id = entry.id;
        let source = &self.index.layout.cells[parent.cell];
        let (base, rep) = element_and_repeat(&source.elements[id]);
        let layer = match base {
            Element::Reference { cell, .. } => self.first_visible(self.index.by_name[cell]),
            _ => base.layer().filter(|&l| self.visible(l)),
        };
        let Some(layer) = layer else { return Ok(()) };
        let local = entry.bounds();
        let pad = self.index.cells[parent.cell].abs_pad;
        let mut suffix = String::new();
        let mut offset = Position::zero();
        match rep {
            Some(Repetition::Regular(a)) => {
                let block = match span {
                    Span::Array(b) => b,
                    _ => (0, a.columns - 1, 0, a.rows - 1),
                };
                let (c0, c1, r0, r1) = block;
                offset = repeat_offset(rep, u64::from(r0) * u64::from(a.columns) + u64::from(c0));
                if c0 != c1 || r0 != r1 {
                    let at = parent.at.shifted(offset)?;
                    let sub = Repetition::Regular(crate::Array {
                        columns: c1 - c0 + 1,
                        rows: r1 - r0 + 1,
                        ..a.clone()
                    });
                    let hull = placed(local.expand_local_repetition(&sub), at, pad)?;
                    if !self.intersects(hull) {
                        return Ok(());
                    }
                    // If the physical pitch is below a pixel, further splitting
                    // cannot resolve neighboring instances on this axis.
                    let pitch =
                        |p: Point| (p.x as f64).hypot(p.y as f64) * at.transform.magnification;
                    let small_cols = c0 == c1 || pitch(a.column_step) < self.scale;
                    let small_rows = r0 == r1 || pitch(a.row_step) < self.scale;
                    if small_cols && small_rows && (c1 - c0).max(r1 - r0) >= 16 {
                        let [x0, y0, x1, y1] = checked(hull)?;
                        self.emit(SceneItem {
                            kind: "proxy",
                            layer: [layer.number, layer.datatype],
                            cell: source.name.clone(),
                            element: id,
                            instance_element: None,
                            path: format!("{}/#{}[{}..{},{}..{}]", parent.path, id, c0, c1, r0, r1),
                            points: vec![[x0, y0], [x1, y0], [x1, y1], [x0, y1]],
                            text: None,
                            local_bounds: None,
                        });
                        return Ok(());
                    }
                    for sub in split_block(a, block) {
                        self.pending
                            .push((parent.clone(), Task::Element(entry, Span::Array(sub))));
                    }
                    return Ok(());
                }
                suffix = format!("[{c0},{r0}]");
            }
            Some(Repetition::Offsets(offsets)) => {
                let i = match span {
                    Span::Offset(i) => i,
                    _ => 0,
                };
                if i < offsets.len() {
                    self.pending
                        .push((parent.clone(), Task::Element(entry, Span::Offset(i + 1))));
                }
                offset = repeat_offset(rep, i as u64);
                suffix = format!("[{i}]");
            }
            None => {}
        }
        let at = parent.at.shifted(offset)?;
        if !self.intersects(placed(local, at, pad)?) {
            return Ok(());
        }
        if let Element::Reference {
            cell,
            origin,
            transform,
            ..
        } = base
        {
            let target = self.index.by_name[cell];
            let place = Placement {
                origin: parent.at.map(offset.add(Position::point(*origin))?)?,
                transform: compose(at.transform, *transform)?,
            };
            return self.enter(
                target,
                place,
                format!("{}/{}#{}{}", parent.path, cell, id, suffix),
                parent.instance_element.or(Some(id)),
            );
        }
        self.draw(parent, entry, base, at, layer, suffix)
    }

    fn charge_points(&mut self, count: usize) -> bool {
        if count > self.candidates {
            self.scene.truncated = true;
            return false;
        }
        self.candidates -= count;
        true
    }

    fn draw(
        &mut self,
        parent: &Instance,
        entry: &Entry,
        base: &Element,
        at: Placement,
        layer: Layer,
        suffix: String,
    ) -> Result<()> {
        let (kind, raw_points) = match base {
            Element::Polygon { points, .. } => ("polygon", points.len()),
            Element::Path { points, .. } | Element::ExtendedPath { points, .. } => {
                ("path", points.len())
            }
            Element::Circle { .. } => ("circle", 1),
            Element::Text { .. } => ("text", 1),
            _ => unreachable!("unwrapped shape or text"),
        };
        // Charge before cloning or transforming. A large source spine may
        // collapse to only a few points, or miss the viewport entirely.
        if raw_points > MAX_POINTS || !self.charge_points(raw_points) {
            self.scene.truncated = true;
            return Ok(());
        }
        if let Element::Text { text, .. } = base
            && text.len() > self.strings
        {
            self.scene.truncated = true;
            return Ok(());
        }
        let mut placed = base.clone();
        transform_element(&mut placed, at)?;
        let (points, text) = match placed {
            Element::Text { origin, text, .. } => {
                if !self.intersects(Aabb::point(origin.x.into(), origin.y.into())) {
                    return Ok(());
                }
                (vec![[origin.x, origin.y]], Some(text))
            }
            mut shape => {
                let ring = if let Element::Polygon { points, .. } = shape {
                    points
                } else {
                    let ring = display_outline(&mut shape, (self.scale * 0.2).max(0.25))?;
                    if ring.is_empty() {
                        self.omitted = true;
                        return Ok(());
                    }
                    if !self.charge_points(ring.len()) {
                        return Ok(());
                    }
                    ring
                };
                if !crate::geometry::hits_open_box(&ring, self.lower, self.upper) {
                    return Ok(());
                }
                (ring.into_iter().map(|p| [p.x, p.y]).collect(), None)
            }
        };
        // The index pads paths conservatively for joins and absolute widths.
        // The inspector needs the actual local contour bounds. Even for
        // very large round caps, sample it only once per source per frame.
        let local_bounds = if kind == "path" {
            let key = (parent.cell, entry.id);
            if let Some(bounds) = self.path_bounds.get(&key) {
                *bounds
            } else {
                if !self.charge_points(raw_points) {
                    return Ok(());
                }
                let ring = display_outline(&mut base.clone(), 0.25)?;
                if !self.charge_points(ring.len()) {
                    return Ok(());
                }
                let bounds = ring
                    .iter()
                    .map(|p| Aabb::point(p.x.into(), p.y.into()))
                    .reduce(Aabb::union)
                    .map(checked)
                    .transpose()?;
                self.path_bounds.insert(key, bounds);
                bounds
            }
        } else {
            Some(entry.local)
        };
        self.emit(SceneItem {
            kind,
            layer: [layer.number, layer.datatype],
            cell: self.index.layout.cells[parent.cell].name.clone(),
            element: entry.id,
            instance_element: parent.instance_element,
            path: format!("{}{}", parent.path, suffix),
            points,
            text,
            local_bounds,
        });
        Ok(())
    }

    fn emit(&mut self, item: SceneItem) {
        let bytes = item.path.len() + item.cell.len() + item.text.as_ref().map_or(0, String::len);
        if self.scene.items.len() >= self.limit
            || item.points.len() > self.points
            || bytes > self.strings
        {
            self.scene.truncated = true;
        } else {
            self.points -= item.points.len();
            self.strings -= bytes;
            self.scene.items.push(item);
        }
    }
}
