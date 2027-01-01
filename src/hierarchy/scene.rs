//! Bounded viewport queries and transactional polygon edits on a loaded layout.
//!
//! The index owns the model so edits cannot invalidate cached extents. A frame
//! contains complete placed contours for display.
//! Clip to the viewport in the renderer. Low-detail array proxies are explicitly
//! marked and must never be used for measurements or file generation.

mod edits;
pub use edits::{PendingPolygon, PolygonDelta};
mod svg;
pub use svg::{SvgClip, SvgOptions, SvgReport};
#[cfg(feature = "viewer")]
mod viewer_3d;
#[cfg(feature = "viewer")]
pub use viewer_3d::{
    LayerHeight, SolidLayer3d, SolidStack3d, Viewer3d, Viewer3dOptions, Viewer3dReport,
};

use super::windows::{Aabb, ArrayBlock, shape_bounds_and_abs_pad, split_block};
use super::{
    Placement, Position, compose, element_outline, invalid_overflow, repeat_offset,
    transform_element,
};
use crate::{Element, Error, Layer, Layout, Point, Repetition, Result};
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::rc::Rc;
use std::sync::Arc;

const MAX_LAYER_MEMBERSHIPS: usize = 4_000_000;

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
    /// Reference record numbers and zero-based `[column,row]` or `[offset]` indices.
    pub path: String,
    /// Machine-readable path for isolating a shared polygon. Present only
    /// below a true top or on a repeated polygon at the top, up to 64 steps.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub occurrence: Option<crate::polygon_edit::PolygonPath>,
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
#[derive(Clone)]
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

#[derive(Clone)]
enum Children {
    Branch(Arc<[Node; 2]>),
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
            Children::Branch(Arc::new([Self::build(left), Self::build(right)]))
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

// One entry per unique child. Multiplicity saturates at two: this is enough
// to distinguish a sole placement from a shared cell or array member.
type Dependencies = Arc<[(usize, u8)]>;

/// Cached view of one validated layout. The index can be shared between threads.
pub struct SceneIndex {
    all_layers: BTreeSet<Layer>,
    source: Option<crate::layer_scan::LayerScan>,
    layout: Layout,
    by_name: HashMap<String, usize>,
    cells: Vec<CellIndex>,
    // Definition edits reuse this graph. Isolating an instance changes it.
    order: Vec<usize>,
    children: Vec<Dependencies>,
    incoming: Vec<u8>,
    state: Arc<()>,
}

impl SceneIndex {
    /// Stream selected pairs into a read-only index without materializing
    /// unrelated geometry. Retains all cells and references. Record indices
    /// are local to this filtered scene and cannot identify original records.
    pub fn read_layers(
        reader: impl std::io::Read,
        layers: &BTreeSet<Layer>,
        budget: usize,
    ) -> Result<Self> {
        if layers.is_empty() {
            return Err(Error::invalid("select at least one layer to read"));
        }
        let (layout, summary) = crate::layer_scan::LayerScan::decode(reader, layers, budget)?;
        let mut scene = Self::new(layout)?;
        scene.source = Some(summary);
        Ok(scene)
    }

    /// Counts for the entire stream when opened with read_layers.
    pub fn layer_scan(&self) -> Option<&crate::layer_scan::LayerScan> {
        self.source.as_ref()
    }

    /// Build a spatial index bottom-up without expanding references or repetitions.
    pub fn new(layout: Layout) -> Result<Self> {
        let n = layout.cells.len();
        let mut index = Self {
            all_layers: BTreeSet::new(),
            source: None,
            order: Vec::new(),
            children: Vec::new(),
            incoming: Vec::new(),
            state: Arc::new(()),
            by_name: HashMap::new(),
            cells: (0..n).map(|_| CellIndex::default()).collect(),
            layout,
        };
        index.index_graph(None)?;
        let mut budget = MAX_LAYER_MEMBERSHIPS;
        for &ci in &index.order {
            let cell = index.build_cell(ci)?;
            budget = budget
                .checked_sub(cell.layers.len())
                .ok_or_else(|| Error::invalid("scene layer index exceeds its budget"))?;
            index.all_layers.extend(&cell.layers);
            index.cells[ci] = cell;
        }
        Ok(index)
    }

    fn index_graph(&mut self, prior: Option<(&edits::Graph, usize)>) -> Result<()> {
        let n = self.layout.cells.len();
        self.order = Vec::with_capacity(n);
        if let Some((graph, parent)) = prior {
            // A variant may only change the parent's selected reference and
            // append copies of its descendants, in path order. Insert those
            // copies leaf-first just before the parent. Their unchanged children
            // already precede it. Undo drops the appended suffix.
            for &ci in &graph.order {
                if ci == parent {
                    self.order.extend((graph.order.len()..n).rev());
                }
                if ci < n {
                    self.order.push(ci);
                }
            }
        } else {
            self.layout
                .validate_ordered(false, |ci| self.order.push(ci))?;
            self.order.reverse();
        }
        self.by_name = self
            .layout
            .cells
            .iter()
            .enumerate()
            .map(|(i, c)| (c.name.clone(), i))
            .collect();
        self.children = Vec::with_capacity(n);
        self.incoming = vec![0; n];
        for (ci, cell) in self.layout.cells.iter().enumerate() {
            let edges: Dependencies = if let Some((graph, parent)) = prior
                && ci != parent
                && ci < graph.children.len()
            {
                graph.children[ci].clone()
            } else {
                let mut children = BTreeMap::new();
                for record in &cell.elements {
                    if prior.is_some() {
                        record.validate()?;
                    }
                    if let Element::Reference { cell, array, .. } = record.unadorned() {
                        let child = self.cell_id(cell)?;
                        children
                            .entry(child)
                            .and_modify(|n| *n = 2)
                            .or_insert(if array.is_some() { 2 } else { 1 });
                    }
                }
                children.into_iter().collect()
            };
            for &(child, count) in edges.iter() {
                self.incoming[child] = (self.incoming[child] + count).min(2);
            }
            self.children.push(edges);
        }
        Ok(())
    }

    fn build_cell(&self, ci: usize) -> Result<CellIndex> {
        let mut cell = CellIndex::default();
        let mut entries = Vec::new();
        for &(child, _) in self.children[ci].iter() {
            cell.layers.extend(&self.cells[child].layers);
        }
        for (i, record) in self.layout.cells[ci].elements.iter().enumerate() {
            let (base, rep) = element_and_repeat(record);
            let (bb, pad) = self.single_bounds(base)?;
            let Some(bb) = bb else { continue };
            let entry = Entry {
                id: i,
                local: checked(bb)?,
            };
            let bb = rep.map_or(bb, |r| bb.expand_local_repetition(r));
            checked(bb)?;
            entries.push((entry, bb));
            cell.abs_pad = cell.abs_pad.max(pad);
            if let Some(layer) = base.layer() {
                cell.layers.insert(layer);
            }
        }
        if !entries.is_empty() {
            cell.root = Some(Node::build(&mut entries));
        }
        Ok(cell)
    }

    /// Direct dependencies, one entry per referenced definition (including empty cells).
    pub fn dependencies(&self, cell: &str) -> Result<impl Iterator<Item = &str>> {
        let ci = self.cell_id(cell)?;
        Ok(self.children[ci]
            .iter()
            .map(|&(i, _)| self.layout.cells[i].name.as_str()))
    }

    /// Whether any other cell places this definition.
    pub fn cell_is_referenced(&self, cell: &str) -> bool {
        self.by_name
            .get(cell)
            .is_some_and(|&ci| self.incoming[ci] > 0)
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

    /// Current model, kept consistent with all cached bounds.
    pub fn layout(&self) -> &Layout {
        &self.layout
    }

    fn cell_id(&self, name: &str) -> Result<usize> {
        self.by_name
            .get(name)
            .copied()
            .ok_or_else(|| Error::invalid(format!("unknown cell {name:?}")))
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
        self.collect(cell, window, layers, Query::Display(dbu_per_pixel), limit)
    }

    fn collect(
        &self,
        cell: &str,
        window: [i64; 4],
        layers: Option<&BTreeSet<Layer>>,
        query: Query,
        limit: usize,
    ) -> Result<Scene> {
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
            query,
            lower: Point { x: x0, y: y0 },
            upper: Point { x: x1, y: y1 },
            limit,
            points: MAX_POINTS,
            candidates: MAX_CANDIDATE_POINTS,
            strings: MAX_STRING_BYTES,
            scene: Scene::default(),
            pending: Vec::new(),
        };
        let trail = (matches!(query, Query::Display(_)) && self.incoming[root] == 0).then(Vec::new);
        frame.enter(root, Placement::identity(), cell.to_owned(), trail)?;
        frame.run()
    }
}

#[derive(Clone, Copy)]
enum Query {
    Display(f64),
    Export { tolerance: f64, labels: bool },
}

struct Instance {
    cell: usize,
    at: Placement,
    path: String,
    trail: Option<Vec<(usize, usize, u64)>>,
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
    query: Query,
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
        trail: Option<Vec<(usize, usize, u64)>>,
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
                    trail,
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
        if matches!(self.query, Query::Export { labels: false, .. })
            && matches!(base, Element::Text { .. })
        {
            return Ok(());
        }
        let layer = match base {
            Element::Reference { cell, .. } => self.first_visible(self.index.by_name[cell]),
            _ => base.layer().filter(|&l| self.visible(l)),
        };
        let Some(layer) = layer else { return Ok(()) };
        let local = entry.bounds();
        let pad = self.index.cells[parent.cell].abs_pad;
        let mut suffix = String::new();
        let mut member = 0;
        let mut offset = Position::zero();
        match rep {
            Some(Repetition::Regular(a)) => {
                let block = match span {
                    Span::Array(b) => b,
                    _ => (0, a.columns - 1, 0, a.rows - 1),
                };
                let (c0, c1, r0, r1) = block;
                member = u64::from(r0) * u64::from(a.columns) + u64::from(c0);
                offset = repeat_offset(rep, member);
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
                    if let Query::Display(scale) = self.query
                        && (c0 == c1 || pitch(a.column_step) < scale)
                        && (r0 == r1 || pitch(a.row_step) < scale)
                        && (c1 - c0).max(r1 - r0) >= 16
                    {
                        let [x0, y0, x1, y1] = checked(hull)?;
                        self.emit(SceneItem {
                            kind: "proxy",
                            layer: [layer.number, layer.datatype],
                            cell: source.name.clone(),
                            element: id,
                            path: format!("{}/#{}[{}..{},{}..{}]", parent.path, id, c0, c1, r0, r1),
                            occurrence: None,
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
                member = i as u64;
                offset = repeat_offset(rep, member);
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
                match self.query {
                    Query::Display(_) => format!("{}/{}#{}{}", parent.path, cell, id, suffix),
                    Query::Export { .. } => String::new(),
                },
                parent
                    .trail
                    .as_ref()
                    .filter(|trail| trail.len() < 63)
                    .map(|trail| {
                        let mut next = Vec::with_capacity(trail.len() + 1);
                        next.extend_from_slice(trail);
                        next.push((parent.cell, id, member));
                        next
                    }),
            );
        }
        self.draw(parent, entry, base, at, layer, (suffix, member))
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
        (suffix, member): (String, u64),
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
                    let ring = match self.query {
                        Query::Display(scale) => {
                            display_outline(&mut shape, (scale * 0.2).max(0.25))?
                        }
                        Query::Export { tolerance, .. } => element_outline(&shape, tolerance)?,
                    };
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
        if matches!(self.query, Query::Export { .. }) {
            self.emit(SceneItem {
                kind,
                layer: [layer.number, layer.datatype],
                points,
                text,
                cell: String::new(),
                element: entry.id,
                path: String::new(),
                occurrence: None,
                local_bounds: None,
            });
            return Ok(());
        }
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
            occurrence: parent
                .trail
                .as_ref()
                .filter(|trail| kind == "polygon" && (!trail.is_empty() || !suffix.is_empty()))
                .map(|trail| {
                    trail
                        .iter()
                        .copied()
                        .chain([(parent.cell, entry.id, member)])
                        .map(|(ci, i, n)| (self.index.layout.cells[ci].name.clone(), i, n))
                        .collect()
                }),
            path: format!("{}{}", parent.path, suffix),
            points,
            text,
            local_bounds,
        });
        Ok(())
    }

    fn emit(&mut self, item: SceneItem) {
        let bytes = item.path.len()
            + item.cell.len()
            + item.text.as_ref().map_or(0, String::len)
            + item
                .occurrence
                .iter()
                .flatten()
                .map(|(name, _, _)| name.len() + 24)
                .sum::<usize>();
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
