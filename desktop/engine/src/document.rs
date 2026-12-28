//! Adapt the shared file and hierarchy operations to the desktop wire format.

use crate::{Failure, Result};
use layouttk::file_workflows::{Verification, VerificationOptions, verify_layouts};
use layouttk::hierarchy::scene::SceneIndex;
use layouttk::layer_view::LayerEntry;
use layouttk::{Cell, Element, Layer, Layout, Point, ReadOptions};
use serde::Serialize;
use std::collections::BTreeSet;
use std::fs::{self, File};
use std::io::Read;
use std::path::Path;

const FILE_LIMIT: u64 = 512 * 1024 * 1024;
const COMPARE: VerificationOptions = VerificationOptions {
    limit: 250_000,
    tolerance: 0.25,
    vertex_limit: Some(1_000_000),
};
const LOCATION_LIMIT: usize = 128;

fn regular_file(path: &Path) -> Result<File> {
    if !path.is_absolute() {
        return Err(Failure::new("invalid_request", "Expected an absolute path"));
    }
    // Check before opening to avoid blocking on e.g. a named pipe.
    if !fs::metadata(path)?.is_file() {
        return Err(Failure::new("not_file", "Expected a regular layout file"));
    }
    Ok(File::open(path)?)
}

pub fn read_layout(path: &Path) -> Result<Layout> {
    let file = regular_file(path)?;
    if file.metadata()?.len() > FILE_LIMIT {
        return Err(Failure::new(
            "file_limit",
            "File exceeds the 512 MiB full-document limit. Use Open Selected Layers for read-only review.",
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

// The scan and open are separate reads. Detect routine changes between or
// during the reads. This token is not a content digest or delivery evidence.
fn stamp(metadata: &fs::Metadata) -> Result<String> {
    Ok(format!("{}:{:?}", metadata.len(), metadata.modified()?))
}

fn with_review<T>(
    path: &Path,
    expected: Option<&str>,
    run: impl FnOnce(std::io::Take<&File>) -> Result<T>,
) -> Result<(T, String)> {
    let file = regular_file(path)?;
    let meta = file.metadata()?;
    let initial = stamp(&meta)?;
    let stale = || Failure::new("stale_scan", "The layout changed. Scan the layers again.");
    if expected.is_some_and(|s| s != initial) {
        return Err(stale());
    }
    let result = run((&file).take(meta.len()))?;
    if stamp(&file.metadata()?)? != initial || stamp(&fs::metadata(path)?)? != initial {
        return Err(stale());
    }
    Ok((result, initial))
}

#[derive(Serialize)]
pub struct ScanReport {
    #[serde(flatten)]
    scan: layouttk::layer_scan::LayerScan,
    stamp: String,
}

pub fn scan_layers(path: &Path) -> Result<ScanReport> {
    let (scan, stamp) = with_review(path, None, |file| {
        Ok(layouttk::layer_scan::LayerScan::read_from(
            file,
            layouttk::DEFAULT_OAS_BUDGET,
        )?)
    })?;
    Ok(ScanReport { scan, stamp })
}

pub fn open_layers(path: &Path, layers: Vec<[u32; 2]>, stamp: &str) -> Result<SceneIndex> {
    if !(1..=4096).contains(&layers.len()) {
        return Err(Failure::new(
            "invalid_request",
            "Select 1..4096 layer pairs",
        ));
    }
    let tags = layers
        .into_iter()
        .map(|[number, datatype]| Layer { number, datatype })
        .collect();
    let (scene, _) = with_review(path, Some(stamp), |file| {
        Ok(SceneIndex::read_layers(
            file,
            &tags,
            layouttk::DEFAULT_OAS_BUDGET,
        )?)
    })?;
    Ok(scene)
}

#[derive(Serialize)]
pub struct OpenReport<'a> {
    #[serde(skip_serializing_if = "std::ops::Not::not")]
    read_only: bool,
    dbu_nm: f64,
    // Enable exact decimal micrometre editing only when the stored grid
    // round-trips through a whole number of picometres.
    dbu_pm: Option<u32>,
    top_cells: Vec<String>,
    cells: Vec<CellInfo<'a>>,
    layers: &'a [LayerEntry],
}

#[derive(Serialize)]
struct CellInfo<'a> {
    name: &'a str,
    bounds: Option<[i64; 4]>,
    dependencies: BTreeSet<&'a str>,
}

pub fn base(record: &Element) -> &Element {
    match record.unadorned() {
        Element::Repeated { element, .. } => element.unadorned(),
        other => other,
    }
}

pub fn open_report<'a>(index: &'a SceneIndex, layers: &'a [LayerEntry]) -> Result<OpenReport<'a>> {
    let layout = index.layout();
    let mut cells = Vec::with_capacity(layout.cells.len());
    let mut roots: BTreeSet<_> = layout.cells.iter().map(|c| c.name.as_str()).collect();
    for cell in &layout.cells {
        let dependencies = index.dependencies(&cell.name)?.collect();
        if index.cell_is_referenced(&cell.name) {
            roots.remove(cell.name.as_str());
        }
        cells.push(CellInfo {
            name: &cell.name,
            bounds: index.bounds(&cell.name)?,
            dependencies,
        });
    }
    Ok(OpenReport {
        read_only: index.layer_scan().is_some(),
        dbu_nm: layout.dbu_meters * 1e9,
        dbu_pm: layout.dbu_picometres(),
        top_cells: roots.into_iter().map(str::to_owned).collect(),
        cells,
        layers,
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
