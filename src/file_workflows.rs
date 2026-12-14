//! File-level inventory and verification on the integer database grid.

use crate::geometry::{self, BooleanOp, Ring};
use crate::{Cell, Element, Format, Layer, LayerName, Layout, PathEnds, ReadOptions, Result};
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};
use std::fs::File;
use std::path::Path;

#[cfg(feature = "maintenance")]
pub use crate::hierarchy::windows::ClipIndex;
pub use crate::hierarchy::windows::{ClipOptions, Window, clip_file};

/// Direct records in one output window. References may each place an array.
#[derive(Serialize)]
pub struct ClipWindowReport<'a> {
    pub cell: &'a str,
    pub window: Window,
    pub polygons: usize,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub references: Option<usize>,
}

/// Describe the ordered WIN cells of a clip result, excluding retained definitions.
pub fn clip_window_reports<'a>(
    layout: &'a Layout,
    windows: &[Window],
    keep_hierarchy: bool,
) -> Vec<ClipWindowReport<'a>> {
    windows
        .iter()
        .zip(&layout.cells)
        .map(|(&window, cell)| {
            let references = keep_hierarchy.then(|| {
                cell.elements
                    .iter()
                    .filter(|e| matches!(e.unadorned(), Element::Reference { .. }))
                    .count()
            });
            ClipWindowReport {
                cell: &cell.name,
                window,
                polygons: cell.elements.len() - references.unwrap_or_default(),
                references,
            }
        })
        .collect()
}

#[derive(Default, Serialize)]
pub struct CellInventory {
    pub name: String,
    pub shape_layers: BTreeSet<Layer>,
    pub text_layers: BTreeSet<Layer>,
    pub dependencies: BTreeSet<String>,
    pub stored_shapes: u64,
    pub stored_texts: u64,
    pub stored_references: u64,
    pub local_shape_occurrences: u64,
    pub local_text_occurrences: u64,
    pub local_reference_placements: u64,
}

#[derive(Serialize)]
pub struct Inventory {
    pub format: &'static str,
    pub name: String,
    pub dbu_nm: f64,
    pub dbu_meters: f64,
    pub top_cells: Vec<String>,
    pub selected_top: Option<String>,
    /// Union of direct layers across the returned definitions.
    pub shape_layers: BTreeSet<Layer>,
    pub text_layers: BTreeSet<Layer>,
    /// Observed layer/type pairs with matching embedded names.
    pub layers: Vec<LayerInventory>,
    /// File-wide name declarations, including ranges and unused names.
    pub layer_names: Vec<LayerNameRule>,
    pub external_references: BTreeSet<String>,
    pub cells: Vec<CellInventory>,
}

#[derive(Serialize)]
pub struct LayerInventory {
    #[serde(flatten)]
    pub layer: Layer,
    pub has_shapes: bool,
    pub has_text: bool,
    pub shape_names: BTreeSet<String>,
    pub text_names: BTreeSet<String>,
}

#[derive(Serialize)]
pub struct LayerNameRule {
    pub name: String,
    pub text: bool,
    /// Inclusive lower and upper bounds. None indicates an open end.
    pub layers: (Option<u32>, Option<u32>),
    pub datatypes: (Option<u32>, Option<u32>),
}

#[derive(Serialize)]
pub struct InventorySummary<'a> {
    pub format: &'static str,
    pub name: &'a str,
    pub dbu_nm: f64,
    pub top_cells: &'a [String],
    pub selected_top: Option<&'a str>,
    pub layers: &'a [LayerInventory],
    pub layer_names: &'a [LayerNameRule],
}

impl Inventory {
    /// Return the file metadata without cell rows or occurrence counts.
    pub fn summary(&self) -> InventorySummary<'_> {
        InventorySummary {
            format: self.format,
            name: &self.name,
            dbu_nm: self.dbu_nm,
            top_cells: &self.top_cells,
            selected_top: self.selected_top.as_deref(),
            layers: &self.layers,
            layer_names: &self.layer_names,
        }
    }
}

fn describe_layers(
    shapes: &BTreeSet<Layer>,
    texts: &BTreeSet<Layer>,
    names: Vec<LayerName>,
) -> (Vec<LayerInventory>, Vec<LayerNameRule>) {
    let mut layers: Vec<_> = shapes
        .union(texts)
        .map(|&layer| LayerInventory {
            layer,
            has_shapes: shapes.contains(&layer),
            has_text: texts.contains(&layer),
            shape_names: BTreeSet::new(),
            text_names: BTreeSet::new(),
        })
        .collect();
    let rules = names
        .into_iter()
        .map(|name| {
            let rule = LayerNameRule {
                name: name.name,
                text: name.text,
                layers: name.layers.bounds(),
                datatypes: name.datatypes.bounds(),
            };
            let first_number = rule.layers.0.unwrap_or(0);
            let last_number = rule.layers.1.unwrap_or(u32::MAX);
            let first = layers.partition_point(|row| row.layer.number < first_number);
            let datatypes = rule.datatypes.0.unwrap_or(0)..=rule.datatypes.1.unwrap_or(u32::MAX);
            for row in layers[first..]
                .iter_mut()
                .take_while(|row| row.layer.number <= last_number)
                .filter(|row| datatypes.contains(&row.layer.datatype))
            {
                if rule.text && row.has_text {
                    row.text_names.insert(rule.name.clone());
                }
                if !rule.text && row.has_shapes {
                    row.shape_names.insert(rule.name.clone());
                }
            }
            rule
        })
        .collect();
    (layers, rules)
}

fn count(total: &mut u64, amount: u64) -> Result<()> {
    *total = total
        .checked_add(amount)
        .ok_or_else(|| crate::Error::invalid("inventory count exceeds u64"))?;
    Ok(())
}

/// Count stored records and direct repetition occurrences without retaining shape data.
/// With a root, report its entire dependency closure. An unselected layout may
/// be a fragment and report external targets; a selected root must be complete.
pub fn inventory(
    options: ReadOptions<'_>,
    path: impl AsRef<Path>,
    top: Option<&str>,
) -> Result<Inventory> {
    let mut rows = BTreeMap::<usize, CellInventory>::new();
    let (graph, format) = options.read_filtered(File::open(path)?, true, &mut |cell, record| {
        let row = rows.entry(cell).or_default();
        let (element, occurrences) = match record.unadorned() {
            Element::Reference { array, .. } => {
                count(&mut row.stored_references, 1)?;
                count(
                    &mut row.local_reference_placements,
                    array.as_ref().map_or(1, crate::Repetition::count),
                )?;
                return Ok(true);
            }
            Element::Repeated { element, array } => (element.unadorned(), array.count()),
            element => (element, 1),
        };
        if let Some(layer) = element.layer() {
            if matches!(element, Element::Text { .. }) {
                row.text_layers.insert(layer);
                count(&mut row.stored_texts, 1)?;
                count(&mut row.local_text_occurrences, occurrences)?;
            } else {
                row.shape_layers.insert(layer);
                count(&mut row.stored_shapes, 1)?;
                count(&mut row.local_shape_occurrences, occurrences)?;
            }
        }
        Ok(false)
    })?;
    let selected = top
        .map(|name| {
            let mut names: BTreeSet<_> = graph.dependencies(name, true)?.into_iter().collect();
            names.insert(name.to_owned());
            Ok::<_, crate::Error>(names)
        })
        .transpose()?;
    let mut cells = Vec::new();
    for (index, cell) in graph.cells.iter().enumerate() {
        if selected
            .as_ref()
            .is_some_and(|names| !names.contains(&cell.name))
        {
            continue;
        }
        let mut row = rows.remove(&index).unwrap_or_default();
        row.name.clone_from(&cell.name);
        row.dependencies.extend(cell.elements.iter().filter_map(
            |element| match element.unadorned() {
                Element::Reference { cell, .. } => Some(cell.clone()),
                _ => None,
            },
        ));
        cells.push(row);
    }
    let unresolved = graph.external_references();
    let external_references = cells
        .iter()
        .flat_map(|row| row.dependencies.iter())
        .filter(|name| unresolved.contains(name.as_str()))
        .cloned()
        .collect();
    let shape_layers = cells
        .iter()
        .flat_map(|row| row.shape_layers.iter().copied())
        .collect();
    let text_layers = cells
        .iter()
        .flat_map(|row| row.text_layers.iter().copied())
        .collect();
    let top_cells = graph.summary().top_cells;
    let (layers, layer_names) = describe_layers(&shape_layers, &text_layers, graph.layer_names);
    Ok(Inventory {
        format: match format {
            Format::Gdsii => "gds",
            Format::Oasis => "oas",
        },
        name: graph.name,
        dbu_nm: graph.dbu_meters * 1e9,
        dbu_meters: graph.dbu_meters,
        top_cells,
        selected_top: top.map(str::to_owned),
        shape_layers,
        text_layers,
        layers,
        layer_names,
        external_references,
        cells,
    })
}

#[derive(Serialize)]
pub struct LayerDifference {
    pub layer: Layer,
    pub differing_contours: usize,
}

#[derive(Serialize)]
pub struct CellDifference {
    pub cell: String,
    pub missing: bool,
    pub placements: bool,
    pub shapes: bool,
    pub texts: bool,
    pub properties: bool,
}

#[derive(Serialize)]
pub struct Verification {
    pub left_top: String,
    pub right_top: String,
    pub dbu_nm: f64,
    pub dbu_meters: f64,
    pub tolerance_dbu: f64,
    pub geometry_equal: bool,
    pub stored_equal: bool,
    pub library_properties_differ: bool,
    pub cell_differences: Vec<CellDifference>,
    pub layer_differences: Vec<LayerDifference>,
}

fn bare_kind(e: &Element) -> usize {
    match e.unadorned() {
        Element::Repeated { element, .. } => bare_kind(element),
        Element::Reference { .. } => 0,
        Element::Text { .. } => 2,
        _ => 1,
    }
}

fn compare_cell(name: &str, left: Option<&Cell>, right: Option<&Cell>) -> Option<CellDifference> {
    let mut difference = CellDifference {
        cell: name.into(),
        missing: left.is_none() || right.is_none(),
        placements: false,
        shapes: false,
        texts: false,
        properties: false,
    };
    if let (Some(a), Some(b)) = (left, right) {
        let same = |kind| {
            let supported = |e: &&Element| bare_kind(e) == kind;
            a.elements
                .iter()
                .filter(supported)
                .map(Element::unadorned)
                .eq(b.elements.iter().filter(supported).map(Element::unadorned))
        };
        difference.placements = !same(0);
        difference.shapes = !same(1);
        difference.texts = !same(2);
        fn attributed(c: &Cell) -> impl Iterator<Item = (usize, &[crate::Property])> {
            c.elements
                .iter()
                .enumerate()
                .filter_map(|(index, element)| {
                    let properties = element.properties();
                    (!properties.is_empty()).then_some((index, properties))
                })
        }
        difference.properties = a.properties != b.properties
            || a.name_properties != b.name_properties
            || !attributed(a).eq(attributed(b));
    }
    (difference.missing
        || difference.placements
        || difference.shapes
        || difference.texts
        || difference.properties)
        .then_some(difference)
}

fn selected_top(layout: &Layout, top: Option<&str>) -> Result<String> {
    if let Some(top) = top {
        return Ok(top.into());
    }
    let roots = layout.summary().top_cells;
    match roots.as_slice() {
        [root] => Ok(root.clone()),
        _ => Err(crate::Error::invalid(
            "select an explicit top for a file without exactly one root",
        )),
    }
}

/// Outline filled shapes in the root coordinates, preserving each shape's fill under reflection.
pub fn placed_rings(
    layout: &Layout,
    top: &str,
    limit: usize,
    tolerance: f64,
) -> Result<BTreeMap<Layer, Vec<Ring>>> {
    collect_rings(layout, top, limit, tolerance, None)
}

fn collect_rings(
    layout: &Layout,
    top: &str,
    limit: usize,
    tolerance: f64,
    vertex_limit: Option<u64>,
) -> Result<BTreeMap<Layer, Vec<Ring>>> {
    let mut result = BTreeMap::<_, Vec<_>>::new();
    let mut normalized_points = 0u64;
    for element in layout.placed_shapes(top, None, None, limit)? {
        let ring = crate::hierarchy::element_outline(&element, tolerance)?;
        // Each stored polygon is a filled object. Normalize it individually
        // so that negative winding from a mirrored placement cannot cancel a neighbor.
        if ring.len() >= 3 {
            let normalized = geometry::normalize_ring(ring)?;
            // Splitting a self-intersecting contour may add new vertices.
            if let Some(max) = vertex_limit {
                for part in &normalized {
                    normalized_points = normalized_points.saturating_add(part.len() as u64);
                    if normalized_points > max {
                        return Err(vertex_error(max));
                    }
                }
            }
            result
                .entry(element.layer().expect("shape layer"))
                .or_default()
                .extend(normalized);
        }
    }
    Ok(result)
}

/// Compare the selected dependency trees by stored records and placed mask XOR separately.
/// Stored comparison uses cell name and record order. Geometry uses exact grid XOR
/// after conversion of native paths and circles with the requested outline tolerance.
pub fn verify(
    options: ReadOptions<'_>,
    left: impl AsRef<Path>,
    right: impl AsRef<Path>,
    left_top: Option<&str>,
    right_top: Option<&str>,
    limit: usize,
    tolerance: f64,
) -> Result<Verification> {
    verify_with_options(
        options,
        left,
        right,
        left_top,
        right_top,
        VerificationOptions {
            limit,
            tolerance,
            vertex_limit: None,
        },
    )
}

pub(crate) fn verify_with_options(
    options: ReadOptions<'_>,
    left: impl AsRef<Path>,
    right: impl AsRef<Path>,
    left_top: Option<&str>,
    right_top: Option<&str>,
    verification: VerificationOptions,
) -> Result<Verification> {
    validate_verification(verification.limit, verification.tolerance)?;
    let mut left = options.read(left)?;
    let mut right = options.read(right)?;
    let left_top = selected_top(&left, left_top)?;
    let right_top = selected_top(&right, right_top)?;
    check_grid(&left, &right)?;
    // Free unrelated definitions before allocating the placed geometry.
    left.retain_tree(&left_top)?;
    right.retain_tree(&right_top)?;
    compare_trees(
        Tree::new(&left, left_top),
        Tree::new(&right, right_top),
        verification,
        |_, _| {},
    )
}

fn validate_verification(limit: usize, tolerance: f64) -> Result<()> {
    if limit == 0 {
        return Err(crate::Error::invalid(
            "verification expansion limit must be positive",
        ));
    }
    if !tolerance.is_finite() || tolerance <= 0.0 {
        return Err(crate::Error::invalid(
            "tolerance must be positive and finite",
        ));
    }
    Ok(())
}

fn check_grid(left: &Layout, right: &Layout) -> Result<()> {
    if !crate::compatible_dbu(left.dbu_meters, right.dbu_meters) {
        return Err(crate::Error::invalid(format!(
            "incompatible database units ({} nm and {} nm); regrid explicitly before verification",
            left.dbu_meters * 1e9,
            right.dbu_meters * 1e9
        )));
    }
    Ok(())
}

/// Reject excessive placed outline estimates before allocating flattened geometry.
pub fn check_outline_budget(layout: &Layout, root: &str, limit: u64, tolerance: f64) -> Result<()> {
    validate_verification(1, tolerance)?;
    Tree::select(layout, root)?.check_vertices(limit, tolerance)
}

struct Tree<'a> {
    layout: &'a Layout,
    top: String,
    cells: BTreeMap<&'a str, &'a Cell>,
}

impl<'a> Tree<'a> {
    fn new(layout: &'a Layout, top: String) -> Self {
        let cells = layout.cells.iter().map(|c| (c.name.as_str(), c)).collect();
        Self { layout, top, cells }
    }

    fn select(layout: &'a Layout, top: &str) -> Result<Self> {
        // Unlike a fresh file decode, a caller's in-memory model may be mid-edit.
        layout.validate()?;
        let dependencies: BTreeSet<_> = layout.dependencies(top, true)?.into_iter().collect();
        let cells = layout
            .cells
            .iter()
            .filter(|c| c.name == top || dependencies.contains(&c.name))
            .map(|c| (c.name.as_str(), c))
            .collect();
        Ok(Self {
            layout,
            top: top.to_owned(),
            cells,
        })
    }

    // Visit each selected definition once, after all its parents. The largest
    // magnification is conservative when paths to a shared child have mixed scales.
    fn check_vertices(&self, limit: u64, tolerance: f64) -> Result<()> {
        #[derive(Default, Clone, Copy)]
        struct Usage {
            incoming: usize,
            copies: u64,
            scale: f64,
        }
        let mut usage = BTreeMap::<&str, Usage>::new();
        for cell in self.cells.values() {
            for record in &cell.elements {
                if let Element::Reference { cell, .. } = record.unadorned() {
                    usage.entry(cell).or_default().incoming += 1;
                }
            }
        }
        let root = self.top.as_str();
        usage.insert(
            root,
            Usage {
                incoming: 0,
                copies: 1,
                scale: 1.0,
            },
        );
        let mut pending = vec![root];
        let mut remaining = limit;
        while let Some(name) = pending.pop() {
            let parent = usage[name];
            for record in &self.cells[name].elements {
                let (shape, copies) = match record.unadorned() {
                    Element::Reference {
                        cell,
                        transform,
                        array,
                        ..
                    } => {
                        let child = usage.get_mut(cell.as_str()).expect("validated reference");
                        let copies = parent
                            .copies
                            .saturating_mul(array.as_ref().map_or(1, crate::Repetition::count));
                        child.copies = child.copies.saturating_add(copies);
                        child.scale = child.scale.max(parent.scale * transform.magnification);
                        child.incoming -= 1;
                        if child.incoming == 0 {
                            pending.push(cell);
                        }
                        continue;
                    }
                    Element::Repeated { element, array } => (
                        element.as_ref(),
                        parent.copies.saturating_mul(array.count()),
                    ),
                    element => (element, parent.copies),
                };
                let vertices = outline_budget(shape, parent.scale, tolerance);
                remaining = remaining
                    .checked_sub(copies.saturating_mul(vertices))
                    .ok_or_else(|| vertex_error(limit))?;
            }
        }
        Ok(())
    }
}

fn vertex_error(limit: u64) -> crate::Error {
    crate::Error::invalid(format!(
        "verification exceeds vertex limit {limit} per layout; compare a smaller cell or clip a window first"
    ))
}

// Bound both the copied centerline and its outline. The curve samplers use
// 4*asin(sqrt(tolerance/(2*r))) per segment, capped at a quarter turn.
// Since asin(x) >= x, a full turn needs at most 3*sqrt(r/tolerance)
// samples plus four for quarter rounding. Allow another DBU for grid rounding.
fn outline_budget(shape: &Element, scale: f64, tolerance: f64) -> u64 {
    let circle = |radius: f64| (4.0 + 3.0 * ((radius + 1.0) / tolerance).sqrt()).ceil() as u64;
    match shape {
        Element::Polygon { points, .. } => points.len() as u64,
        Element::Circle { radius, .. } => circle(*radius as f64 * scale),
        Element::Path { points, .. } | Element::ExtendedPath { points, .. } => {
            // A natural join contributes at most two vertices per side.
            let sides = (points.len() as u64).saturating_mul(4);
            if let Element::ExtendedPath {
                ends: PathEnds::Round,
                width,
                absolute_width,
                ..
            } = shape
            {
                let width = *width as f64 * if *absolute_width { 1.0 } else { scale };
                // Budget each cap as a full turn, with width as a radius bound.
                sides.saturating_add(circle(width).saturating_mul(2))
            } else {
                sides
            }
        }
        Element::Text { .. } => 0,
        _ => unreachable!("validated, unwrapped shape"),
    }
}

/// Limits for comparing selected cells in memory.
#[derive(Clone, Copy)]
pub struct VerificationOptions {
    /// Maximum number of hierarchy expansions and shapes per layout.
    pub limit: usize,
    /// Maximum curve approximation error in DBU before snapping to the grid.
    pub tolerance: f64,
    /// Per-layout cap on estimated outline vertices and normalized XOR input.
    /// Applied before placement only when geometry needs to be materialized.
    pub vertex_limit: Option<u64>,
}

/// Compare selected cells in two already decoded layouts without cloning or mutating them.
/// The visitor sees each nonempty XOR in the left root's DBU. If comparison fails,
/// discard any partial results received by the visitor.
pub fn verify_layouts(
    left: &Layout,
    right: &Layout,
    left_top: &str,
    right_top: &str,
    options: VerificationOptions,
    on_xor: impl FnMut(Layer, &[Ring]),
) -> Result<Verification> {
    validate_verification(options.limit, options.tolerance)?;
    check_grid(left, right)?;
    compare_trees(
        Tree::select(left, left_top)?,
        Tree::select(right, right_top)?,
        options,
        on_xor,
    )
}

fn compare_trees(
    left: Tree<'_>,
    right: Tree<'_>,
    options: VerificationOptions,
    mut on_xor: impl FnMut(Layer, &[Ring]),
) -> Result<Verification> {
    let VerificationOptions {
        limit,
        tolerance,
        vertex_limit,
    } = options;
    let grid = left.layout.dbu_meters;
    let cell_names: BTreeSet<_> = left
        .cells
        .keys()
        .chain(right.cells.keys())
        .copied()
        .collect();
    let cell_differences: Vec<_> = cell_names
        .into_iter()
        .filter_map(|name| {
            compare_cell(
                name,
                left.cells.get(name).copied(),
                right.cells.get(name).copied(),
            )
        })
        .collect();
    let library_properties_differ = left.layout.properties != right.layout.properties
        || left.layout.layer_names != right.layout.layer_names
        || left.layout.table_properties != right.layout.table_properties;
    let mut layer_differences = Vec::new();
    if cell_differences
        .iter()
        .any(|row| row.missing || row.placements || row.shapes)
    {
        if let Some(max) = vertex_limit {
            left.check_vertices(max, tolerance)?;
            right.check_vertices(max, tolerance)?;
        }
        let a = collect_rings(left.layout, &left.top, limit, tolerance, vertex_limit)?;
        let b = collect_rings(right.layout, &right.top, limit, tolerance, vertex_limit)?;
        let tags: BTreeSet<_> = a.keys().chain(b.keys()).copied().collect();
        for layer in tags {
            let left_rings = a.get(&layer).map(Vec::as_slice).unwrap_or_default();
            let right_rings = b.get(&layer).map(Vec::as_slice).unwrap_or_default();
            if left_rings != right_rings {
                let xor = geometry::boolean(left_rings, right_rings, BooleanOp::Xor)?;
                if !xor.is_empty() {
                    on_xor(layer, &xor);
                    layer_differences.push(LayerDifference {
                        layer,
                        differing_contours: xor.len(),
                    });
                }
            }
        }
    }
    Ok(Verification {
        left_top: left.top,
        right_top: right.top,
        dbu_nm: grid * 1e9,
        dbu_meters: grid,
        tolerance_dbu: tolerance,
        geometry_equal: layer_differences.is_empty(),
        stored_equal: cell_differences.is_empty() && !library_properties_differ,
        library_properties_differ,
        cell_differences,
        layer_differences,
    })
}
