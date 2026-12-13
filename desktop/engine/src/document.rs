//! Adapt the shared file and hierarchy operations to the desktop wire format.

use crate::{Failure, Result};
use layouttk::conversion::{Diagnostic, Severity};
use layouttk::file_workflows::{Verification, VerificationOptions, verify_layouts};
use layouttk::hierarchy::scene::{Scene, SceneIndex, SceneItem};
use layouttk::{Cell, Element, Format, Interval, Layer, Layout, Point, ReadOptions};
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};
use std::fs::{self, File};
use std::io::Read;
use std::path::Path;

pub const FILE_LIMIT: u64 = 512 * 1024 * 1024;
const COMPARE: VerificationOptions = VerificationOptions {
    limit: 250_000,
    tolerance: 0.25,
    vertex_limit: Some(1_000_000),
};
const LOCATION_LIMIT: usize = 128;

pub fn read_layout(path: &Path) -> Result<Layout> {
    if !path.is_absolute() {
        return Err(Failure::new("invalid_request", "Expected an absolute path"));
    }
    // Check before opening to avoid blocking on e.g. a named pipe.
    if !fs::metadata(path)?.is_file() {
        return Err(Failure::new("not_file", "Expected a regular layout file"));
    }
    let file = File::open(path)?;
    if file.metadata()?.len() > FILE_LIMIT {
        return Err(Failure::new(
            "file_limit",
            "File exceeds desktop limit of 512 MiB. Extract selected layers or clip a window with layouttk first.",
        ));
    }
    let layout = ReadOptions::default().read_from(file.take(FILE_LIMIT))?;
    if layout.cells.is_empty() {
        return Err(Failure::new("invalid_layout", "Layout contains no cells"));
    }
    if !(layout.dbu_meters * 1e9).is_finite() {
        return Err(Failure::new(
            "invalid_layout",
            "Database unit in nm exceeds numeric range",
        ));
    }
    Ok(layout)
}

#[derive(Serialize)]
pub struct OpenReport<'a> {
    dbu_nm: f64,
    top_cells: Vec<String>,
    cells: Vec<CellInfo<'a>>,
    layers: Vec<LayerInfo<'a>>,
}

#[derive(Serialize)]
struct CellInfo<'a> {
    name: &'a str,
    bounds: Option<[i64; 4]>,
    dependencies: BTreeSet<&'a str>,
}

#[derive(Serialize)]
struct LayerInfo<'a> {
    #[serde(flatten)]
    layer: Layer,
    name: Option<&'a str>,
}

fn contains(range: Interval, number: u32) -> bool {
    match range {
        Interval::All => true,
        Interval::Exactly(v) => number == v,
        Interval::AtMost(v) => number <= v,
        Interval::AtLeast(v) => number >= v,
        Interval::Range(start, end) => (start..=end).contains(&number),
    }
}

pub fn base(record: &Element) -> &Element {
    match record.unadorned() {
        Element::Repeated { element, .. } => element.unadorned(),
        other => other,
    }
}

// Local shape edits act on an entire stored record. Never treat a placed
// child, an instance of a repetition or an array overview as a local shape.
pub(crate) fn is_editable(element: &Element) -> bool {
    matches!(
        element.unadorned(),
        Element::Polygon { .. } | Element::Path { .. } | Element::ExtendedPath { .. }
    )
}

// Boolean output has no unique owner for either input's typed properties.
pub(crate) fn boolean_eligible(element: &Element) -> bool {
    matches!(element, Element::Polygon { .. })
}

#[derive(Serialize)]
pub struct FrameReport {
    items: Vec<FrameItem>,
    truncated: bool,
    #[serde(flatten)]
    snap: crate::snap::Targets,
}

#[derive(Serialize)]
struct FrameItem {
    #[serde(flatten)]
    item: SceneItem,
    editable: bool,
    boolean_eligible: bool,
}

pub fn frame_report(
    index: &SceneIndex,
    cell: &str,
    frame: Scene,
    window: [i64; 4],
) -> Result<FrameReport> {
    let definition = index.cell(cell)?;
    let mut snap = crate::snap::Targets::new(window, frame.truncated);
    let items = frame
        .items
        .into_iter()
        .map(|item| {
            let direct =
                item.instance_element.is_none() && item.cell == cell && item.kind != "proxy";
            let source = definition.elements.get(item.element).filter(|_| direct);
            if let Some(record) = source {
                snap.collect(item.element, record);
            }
            FrameItem {
                item,
                editable: source.is_some_and(is_editable),
                boolean_eligible: source.is_some_and(boolean_eligible),
            }
        })
        .collect();
    Ok(FrameReport {
        items,
        truncated: frame.truncated,
        snap,
    })
}

pub fn open_report(index: &SceneIndex) -> Result<OpenReport<'_>> {
    let layout = index.layout();
    let mut cells = Vec::with_capacity(layout.cells.len());
    let mut layers = BTreeMap::<Layer, (bool, bool)>::new();
    let mut roots: BTreeSet<_> = layout.cells.iter().map(|c| c.name.as_str()).collect();
    for cell in &layout.cells {
        let mut dependencies = BTreeSet::new();
        for record in &cell.elements {
            if let Element::Reference { cell: target, .. } = record.unadorned() {
                dependencies.insert(target.as_str());
                roots.remove(target.as_str());
            } else if let Some(layer) = record.layer() {
                let (shapes, texts) = layers.entry(layer).or_default();
                if matches!(base(record), Element::Text { .. }) {
                    *texts = true;
                } else {
                    *shapes = true;
                }
            }
        }
        cells.push(CellInfo {
            name: &cell.name,
            bounds: index.bounds(&cell.name)?,
            dependencies,
        });
    }
    let layers = layers
        .into_iter()
        .map(|(layer, (shapes, texts))| {
            let name = layout
                .layer_names
                .iter()
                .find(|rule| {
                    ((rule.text && texts) || (!rule.text && shapes))
                        && contains(rule.layers, layer.number)
                        && contains(rule.datatypes, layer.datatype)
                })
                .map(|rule| rule.name.as_str());
            LayerInfo { layer, name }
        })
        .collect();
    Ok(OpenReport {
        dbu_nm: layout.dbu_meters * 1e9,
        top_cells: roots.into_iter().map(str::to_owned).collect(),
        cells,
        layers,
    })
}

#[derive(Serialize)]
pub struct Preflight {
    can_write: bool,
    diagnostics: Vec<Diagnostic>,
}

pub fn preflight(layout: &Layout, to: &str) -> Result<Preflight> {
    let format = match to {
        "gds" => Format::Gdsii,
        "oas" => Format::Oasis,
        _ => return Err(Failure::new("invalid_request", "Expected gds or oas")),
    };
    let diagnostics = layout.conversion_diagnostics(format);
    Ok(Preflight {
        can_write: diagnostics
            .iter()
            .all(|row| row.severity != Severity::Error),
        diagnostics,
    })
}

#[derive(Serialize)]
pub struct Comparison {
    #[serde(flatten)]
    report: Verification,
    locations: Vec<Location>,
}

#[derive(Serialize)]
struct Location {
    cell: String,
    bounds: [i64; 4],
    description: String,
}

fn bounds(ring: &[Point]) -> Option<[i64; 4]> {
    let Point { x, y } = *ring.first()?;
    Some(ring.iter().fold([x, y, x, y], |[l, b, r, t], p| {
        [l.min(p.x), b.min(p.y), r.max(p.x), t.max(p.y)]
    }))
}

// Compare text records in stored order, just like the shared verification report.
// A definition may be placed many times, so text bookmarks use definition coordinates.
fn first_label_change(left: &Cell, right: &Cell) -> Option<(Point, Layer)> {
    fn labels(cell: &Cell) -> impl Iterator<Item = &Element> {
        cell.elements
            .iter()
            .map(Element::unadorned)
            .filter(|e| matches!(base(e), Element::Text { .. }))
    }
    let mut before = labels(left);
    let mut after = labels(right);
    loop {
        let record = match (before.next(), after.next()) {
            (None, None) => return None,
            (Some(a), Some(b)) if a == b => continue,
            (Some(label), _) | (None, Some(label)) => label,
        };
        if let Element::Text { origin, layer, .. } = base(record) {
            return Some((*origin, *layer));
        }
    }
}

pub fn compare(scene: &SceneIndex, right: &Layout, cell: &str) -> Result<Comparison> {
    let left = scene.layout();
    let right_top = if right.cells.iter().any(|c| c.name == cell) {
        cell.to_owned()
    } else {
        let roots = right.summary().top_cells;
        if roots.len() != 1 {
            return Err(Failure::new(
                "ambiguous_top",
                "Reference lacks this cell and has multiple roots",
            ));
        }
        roots.into_iter().next().expect("one root")
    };
    let mut locations = Vec::new();
    let report = verify_layouts(left, right, cell, &right_top, COMPARE, |layer, rings| {
        for ring in rings.iter().take(LOCATION_LIMIT - locations.len()) {
            if let Some(bounds) = bounds(ring) {
                locations.push(Location {
                    cell: cell.to_owned(),
                    bounds,
                    description: format!("XOR on {}/{}", layer.number, layer.datatype),
                });
            }
        }
    })?;
    for change in report.cell_differences.iter().filter(|row| row.texts) {
        if locations.len() == LOCATION_LIMIT {
            break;
        }
        let before = left.cells.iter().find(|c| c.name == change.cell);
        let after = right.cells.iter().find(|c| c.name == change.cell);
        if let (Some(before), Some(after)) = (before, after)
            && let Some((Point { x, y }, layer)) = first_label_change(before, after)
        {
            locations.push(Location {
                cell: change.cell.clone(),
                bounds: [
                    x.saturating_sub(1),
                    y.saturating_sub(1),
                    x.saturating_add(1),
                    y.saturating_add(1),
                ],
                description: format!("Text on {}/{}", layer.number, layer.datatype),
            });
        }
    }
    Ok(Comparison { report, locations })
}
