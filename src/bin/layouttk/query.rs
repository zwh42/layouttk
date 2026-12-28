use clap::{Args, Subcommand, ValueEnum};
use layouttk::file_workflows::Window;
use layouttk::geometry;
use layouttk::hierarchy::{DEFAULT_EXPANSION_LIMIT, element_outline};
use layouttk::{Element, Layer, Layout, ReadOptions};
use serde_json::{Value, json};
use std::collections::BTreeSet;
use std::path::PathBuf;

use super::{CliResult, Output, geometry::polygons, parse_layer, parse_window, selection};

#[derive(Args)]
pub(super) struct Cell {
    /// GDSII or OASIS layout to read.
    input: PathBuf,
    /// Exact name of the cell to inspect.
    #[arg(long)]
    cell: String,
}

impl Cell {
    fn read(&self, options: ReadOptions<'_>) -> CliResult<Layout> {
        Ok(options.read(&self.input)?)
    }
}

#[derive(Args)]
pub(super) struct Placement {
    #[command(flatten)]
    cell: Cell,
    /// Stop descending at this many reference levels. See below for the command's default.
    #[arg(long)]
    depth: Option<usize>,
    /// Maximum placements and records to expand.
    #[arg(long, default_value_t = DEFAULT_EXPANSION_LIMIT)]
    limit: usize,
    /// Curve outline tolerance in DBU.
    #[arg(long, default_value_t = 0.25)]
    tolerance_dbu: f64,
}

impl Placement {
    fn read(&self, options: ReadOptions<'_>) -> CliResult<Layout> {
        if self.limit == 0 || !self.tolerance_dbu.is_finite() || self.tolerance_dbu <= 0.0 {
            return Err("use a positive tolerance and expansion limit".into());
        }
        self.cell.read(options)
    }
}

#[derive(Clone, Copy, ValueEnum)]
pub(super) enum RecordKind {
    Shape,
    Polygon,
    Path,
    Circle,
    Label,
    Reference,
}

impl RecordKind {
    pub(super) fn matches(self, element: &Element) -> bool {
        let element = element.unadorned();
        if let Element::Repeated { element, .. } = element {
            return self.matches(element);
        }
        match self {
            Self::Shape => matches!(
                element,
                Element::Polygon { .. }
                    | Element::Path { .. }
                    | Element::ExtendedPath { .. }
                    | Element::Circle { .. }
            ),
            Self::Polygon => matches!(element, Element::Polygon { .. }),
            Self::Path => matches!(element, Element::Path { .. } | Element::ExtendedPath { .. }),
            Self::Circle => matches!(element, Element::Circle { .. }),
            Self::Label => matches!(element, Element::Text { .. }),
            Self::Reference => matches!(element, Element::Reference { .. }),
        }
    }
}

#[derive(Subcommand)]
pub(super) enum Command {
    /// Filter placed objects by kind, layer, containing definition, window and area.
    #[command(
        after_help = "Example: layouttk query select chip.oas --cell TOP --layer 7/0 --kind polygon --min-area 100\nResult paths contain [definition, stored index, repetition ordinal] per level."
    )]
    Select {
        #[command(flatten)]
        cell: Cell,
        /// Layer/datatype pair. Repeat to select more layers.
        #[arg(long,value_parser=parse_layer)]
        layer: Vec<Layer>,
        /// One of polygon, circle, path or text.
        #[arg(long)]
        kind: Option<String>,
        /// Exact containing cell name.
        #[arg(long)]
        source: Option<String>,
        /// Substring of a text label.
        #[arg(long)]
        text: Option<String>,
        /// Root DBU rectangle x0,y0,x1,y1. Label anchors use half-open bounds.
        #[arg(long,value_parser=parse_window)]
        window: Option<Window>,
        /// Minimum full outline area in DBU squared, inclusive.
        #[arg(long, default_value_t = 0.)]
        min_area: f64,
        /// Maximum full outline area in DBU squared, inclusive.
        #[arg(long)]
        max_area: Option<f64>,
        /// Sample at most this many hits (0..1000).
        #[arg(long, default_value_t = 100)]
        max_results: usize,
        /// Cap expanded records and placements.
        #[arg(long, default_value_t = 100000)]
        limit: usize,
    },
    /// Count reachable placements, empty cells and layer contents. Optionally check coordinates.
    #[command(
        after_help = "Example: layouttk query audit chip.oas --cell TOP --require-layer 7/0 --grid-dbu 5 --format json\nRead report.result.passes, missing_layers and grid.off_grid_points. A completed query exits 0 even with findings. Checks placed vertices, path centerlines, circle centers and text origins, not mask edges."
    )]
    Audit {
        #[command(flatten)]
        cell: Cell,
        /// Require at least one placed shape on this pair. Repeat for more layers.
        #[arg(long, value_parser = parse_layer, value_name = "LAYER/DATATYPE")]
        require_layer: Vec<Layer>,
        /// Check placed integer coordinates against this positive grid pitch in DBU.
        #[arg(long)]
        grid_dbu: Option<i64>,
        /// Separate cap on each of expanded placements, records and checked points.
        #[arg(long, default_value_t = DEFAULT_EXPANSION_LIMIT)]
        limit: usize,
        /// Return up to this many off-grid points (0 to 1000).
        #[arg(long, default_value_t = 20)]
        max_examples: usize,
    },
    /// List the cells that a cell references.
    #[command(
        after_help = "Example: layouttk query dependencies chip.oas --cell TOP\nRead report.result for the list of unique dependency names. The default follows indirect references. Add --direct for just the cells referenced by TOP itself."
    )]
    Dependencies {
        #[command(flatten)]
        cell: Cell,
        /// Include only direct references.
        #[arg(long)]
        direct: bool,
    },
    /// List layer/type pairs at the selected hierarchy depth.
    #[command(
        after_help = "Example: layouttk query layers chip.oas --cell TOP --shapes\nRead report.result for layer pairs with number and datatype fields. Text layers use texttype in the datatype field. With neither flag, the list includes both shapes and labels."
    )]
    Layers {
        #[command(flatten)]
        cell: Cell,
        /// Number of reference levels to follow. Use 0 for the selected cell or omit for all levels.
        #[arg(long)]
        depth: Option<usize>,
        /// Report text layers only.
        #[arg(long, conflicts_with = "shapes")]
        labels: bool,
        /// Report shape layers only.
        #[arg(long)]
        shapes: bool,
    },
    /// Return bounding corners in integer DBU, or null for empty geometry.
    #[command(
        after_help = "Example: layouttk query bounds chip.oas --cell TOP\nreport.result is [[x_min,y_min],[x_max,y_max]] or null. Coordinates are integer DBU in the selected cell. Multiply by report.dbu_nm for nanometres. Text has no bounds here. Omit --depth for all levels."
    )]
    Bounds(Placement),
    /// Sum area per layer in square DBU, counting overlapping shapes separately.
    #[command(
        after_help = "Example: layouttk query area chip.oas --cell TOP\nEach report.result row has layer and area_dbu2. Multiply area by dbu_nm squared for square nanometres. Text contributes no area. Overlapping shapes each contribute their own area. Omit --depth for all levels."
    )]
    Area(Placement),
    /// Return stored elements, or expand placements into the selected cell's coordinates.
    #[command(
        after_help = "Example: layouttk query elements chip.oas --cell TOP --kind label --placed\nRead report.result.records for rows with index and element. Without --placed, indices are zero-based stored record positions and can be used with edit. With --placed, indices are positions in the expanded result before filtering and should not be used as stored indices."
    )]
    Elements {
        #[command(flatten)]
        cell: Cell,
        /// Resolve references and repetitions into the selected cell's coordinates.
        #[arg(long)]
        placed: bool,
        /// Stop at this reference depth with --placed. Omit for all levels.
        #[arg(long, requires = "placed")]
        depth: Option<usize>,
        /// Maximum expanded placements and records with --placed.
        #[arg(long, default_value_t = DEFAULT_EXPANSION_LIMIT)]
        limit: usize,
        /// Return only this record type. Shape includes polygons, paths and circles.
        #[arg(long, value_enum)]
        kind: Option<RecordKind>,
        /// Return records with this layer/type pair. Omit for all pairs.
        #[arg(long, value_parser = parse_layer, value_name = "LAYER/DATATYPE")]
        layer: Option<Layer>,
    },
    /// Locate KLayout .lyrdb markers in their source cells. Coordinates in DBU.
    #[command(
        after_help = "Example: layouttk query markers chip.oas --lyrdb drc.lyrdb --limit 128\nUse each location's cell and padded window with view svg. Check unlocated and unmatched_cells. Matching cell names do not establish the file revision."
    )]
    Markers {
        /// Layout corresponding to the marker database.
        input: PathBuf,
        /// A UTF-8 KLayout report database, up to 8 MiB.
        #[arg(long)]
        lyrdb: PathBuf,
        /// Number of locatable items to skip.
        #[arg(long, default_value_t = 0)]
        offset: usize,
        /// Locations to return, from 1 to 512.
        #[arg(long, default_value_t = 128)]
        limit: usize,
    },
    /// Read one stored polygon's exact local vertices, layer and sharing flags.
    #[command(
        after_help = "Example: layouttk query polygon chip.oas --cell DEVICE --element 0\nUse report.result.layer and report.result.points as the layer and expected fields of an edit_polygon change. Use a stored index from query elements without --placed. Editing a referenced or repeated definition affects all its placements."
    )]
    Polygon {
        #[command(flatten)]
        cell: Cell,
        /// Zero-based stored record position, including non-polygon elements.
        #[arg(long)]
        element: usize,
    },
    /// Return a packed polygon array for one layer.
    #[command(
        after_help = "Example: layouttk query polygons chip.oas --cell TOP --layer 7/0 --placed\nThe report contains vertices ([x,y] DBU pairs), indptr (ring offsets) and dbu_nm. Ring i uses vertices[indptr[i]:indptr[i+1]]. Without --placed, only polygons directly stored in the selected cell are returned. Pass vertices and indptr to edit add_packed_polygons to insert the result."
    )]
    Polygons {
        #[command(flatten)]
        cell: Cell,
        /// Select exactly one shape layer/datatype pair.
        #[arg(long, value_parser = parse_layer, value_name = "LAYER/DATATYPE")]
        layer: Layer,
        /// Union placed shapes and split holes into independently filled polygons.
        #[arg(long)]
        placed: bool,
        /// Maximum expanded placements and records with --placed.
        #[arg(long, requires = "placed", default_value_t = DEFAULT_EXPANSION_LIMIT)]
        limit: usize,
        /// Outline tolerance for paths and circles in DBU with --placed.
        #[arg(long, requires = "placed", default_value_t = 0.25)]
        tolerance_dbu: f64,
        /// Maximum vertices per polygon after splitting, with --placed.
        #[arg(long, requires = "placed", default_value_t = 199)]
        max_points: usize,
    },
    /// Return bounding polygons for remaining references at the chosen depth.
    #[command(
        after_help = "Example: layouttk query reference-boxes chip.oas --cell TOP --depth 0\nDepth 0 is the default and shows references stored directly in the selected cell. Each report.result row gives the referenced cell name and its placed bounding corners in integer DBU."
    )]
    ReferenceBoxes {
        #[command(flatten)]
        placement: Placement,
    },
    /// Return whole placed shape outlines with positive area inside a window.
    #[command(
        after_help = "Example: layouttk query window chip.oas --cell TOP --layer 7/0 --window=0,0,100,40\nOmit --depth because window queries resolve all placements. report.result contains whole outlines as arrays of [x,y] points in the selected cell. Use clip to trim them to the window and write a layout file."
    )]
    Window {
        #[command(flatten)]
        placement: Placement,
        /// Shape layer/datatype pair to return.
        #[arg(long, value_parser = parse_layer, value_name = "LAYER/DATATYPE")]
        layer: Layer,
        /// Lower-left and upper-right corners in integer DBU of the selected cell.
        #[arg(long, value_parser = parse_window, allow_hyphen_values = true, value_name = "X0,Y0,X1,Y1")]
        window: Window,
    },
}

fn with_grid(layout: &Layout, result: Value) -> Value {
    json!({"dbu_nm": layout.dbu_meters * 1e9, "result": result})
}

impl Command {
    pub(super) fn run(self, options: ReadOptions<'_>, out: &mut Output<'_>) -> CliResult<()> {
        let data = match self {
            Self::Select {
                cell,
                layer,
                kind,
                source,
                text,
                window,
                min_area,
                max_area,
                max_results,
                limit,
            } => {
                let layout = cell.read(options)?;
                let filter = layouttk::hierarchy::select::Filter {
                    layers: (!layer.is_empty())
                        .then(|| layer.iter().map(|l| (l.number, l.datatype)).collect()),
                    window: window.map(|w| {
                        let (a, b) = w.corners();
                        [[a.x, a.y], [b.x, b.y]]
                    }),
                    kind,
                    source,
                    text,
                    min_area,
                    max_area,
                };
                with_grid(
                    &layout,
                    json!(layout.select(&cell.cell, &filter, limit, max_results)?),
                )
            }
            Self::Audit {
                cell,
                require_layer,
                grid_dbu,
                limit,
                max_examples,
            } => {
                let layout = cell.read(options)?;
                let audit =
                    layout.audit(&cell.cell, &require_layer, grid_dbu, limit, max_examples)?;
                with_grid(&layout, json!(audit))
            }
            Self::Dependencies { cell, direct } => {
                let layout = cell.read(options)?;
                json!({"result": layout.dependencies(&cell.cell, !direct)?})
            }
            Self::Layers {
                cell,
                depth,
                labels,
                shapes,
            } => {
                let layout = cell.read(options)?;
                let text = if labels {
                    Some(true)
                } else if shapes {
                    Some(false)
                } else {
                    None
                };
                json!({"result": layout.tags_at_depth(&cell.cell, depth, text)?})
            }
            Self::Bounds(placement) => {
                let layout = placement.read(options)?;
                let bounds = layout.bounds_in(
                    &placement.cell.cell,
                    placement.depth,
                    placement.limit,
                    placement.tolerance_dbu,
                )?;
                with_grid(
                    &layout,
                    json!(bounds.map(|(a, b)| [[a.x, a.y], [b.x, b.y]])),
                )
            }
            Self::Area(placement) => {
                let layout = placement.read(options)?;
                let areas = layout.area_by_layer(
                    &placement.cell.cell,
                    placement.depth,
                    placement.limit,
                    placement.tolerance_dbu,
                )?;
                with_grid(
                    &layout,
                    json!(
                        areas
                            .into_iter()
                            .map(|(layer, area)| json!({"layer": layer, "area_dbu2": area}))
                            .collect::<Vec<_>>()
                    ),
                )
            }
            Self::Elements {
                cell,
                placed,
                depth,
                limit,
                kind,
                layer,
            } => {
                if limit == 0 {
                    return Err("use a positive expansion limit".into());
                }
                // Keep original stored indices. A decode-time layer filter would renumber them.
                let layout = cell.read(options)?;
                let materialized;
                let elements = if placed {
                    materialized = layout.placed_elements(&cell.cell, depth, limit, false)?;
                    &materialized
                } else {
                    &layout
                        .cells
                        .iter()
                        .find(|c| c.name == cell.cell)
                        .ok_or_else(|| format!("unknown cell {:?}", cell.cell))?
                        .elements
                };
                let result: Vec<_> = elements
                    .iter()
                    .enumerate()
                    .filter(|(_, element)| kind.is_none_or(|k| k.matches(element)))
                    .filter(|(_, element)| layer.is_none_or(|l| element.layer() == Some(l)))
                    .map(|(index, element)| json!({"index": index, "element": element}))
                    .collect();
                with_grid(&layout, json!({"placed": placed, "records": result}))
            }
            Self::Markers {
                input,
                lyrdb,
                offset,
                limit,
            } => {
                let layout = options.read(input)?;
                with_grid(&layout, json!(layout.review_markers(lyrdb, offset, limit)?))
            }
            Self::Polygon { cell, element } => {
                let layout = cell.read(options)?;
                with_grid(&layout, json!(layout.polygon_info(&cell.cell, element)?))
            }
            Self::Polygons {
                cell,
                layer,
                placed,
                limit,
                tolerance_dbu,
                max_points,
            } => {
                let layers = BTreeSet::from([layer]);
                let layout = cell.read(selection(&layers, options))?;
                let rings = if placed {
                    if limit == 0 || !tolerance_dbu.is_finite() || tolerance_dbu <= 0.0 {
                        return Err("use a positive tolerance and expansion limit".into());
                    }
                    let mut shapes = layouttk::file_workflows::placed_rings(
                        &layout,
                        &cell.cell,
                        limit,
                        tolerance_dbu,
                    )?;
                    let rings = shapes.remove(&layer).unwrap_or_default();
                    geometry::fracture(&rings, max_points)?
                } else {
                    let stored = layout
                        .cells
                        .iter()
                        .find(|c| c.name == cell.cell)
                        .ok_or_else(|| format!("unknown cell {:?}", cell.cell))?;
                    stored
                        .elements
                        .iter()
                        .filter_map(|element| match element.unadorned() {
                            Element::Polygon { points, .. } => Some(points.clone()),
                            Element::Repeated { element, .. } => match element.unadorned() {
                                Element::Polygon { points, .. } => Some(points.clone()),
                                _ => None,
                            },
                            _ => None,
                        })
                        .collect()
                };
                let mut vertices = Vec::new();
                let mut indptr = vec![0];
                for ring in polygons(rings) {
                    vertices.extend(ring);
                    indptr.push(vertices.len());
                }
                json!({"dbu_nm": layout.dbu_meters * 1e9, "vertices": vertices, "indptr": indptr, "placed": placed})
            }
            Self::ReferenceBoxes { placement } => {
                let layout = placement.read(options)?;
                let boxes = layout.reference_boxes(
                    &placement.cell.cell,
                    placement.depth.unwrap_or(0),
                    placement.limit,
                    placement.tolerance_dbu,
                )?;
                with_grid(&layout, json!(boxes))
            }
            Self::Window {
                placement,
                layer,
                window,
            } => {
                let layers = BTreeSet::from([layer]);
                let layout = placement.read(selection(&layers, options))?;
                if placement.depth.is_some() {
                    return Err("window queries resolve all placements; omit --depth".into());
                }
                let (lo, hi) = window.corners();
                let mut matches = Vec::new();
                for element in layout.placed_in_windows(
                    &placement.cell.cell,
                    &[window],
                    Some(&layers),
                    placement.limit,
                )? {
                    let outline = element_outline(&element, placement.tolerance_dbu)?;
                    if geometry::hits_open_box(&outline, lo, hi) {
                        matches.push(outline);
                    }
                }
                with_grid(&layout, json!(polygons(matches)))
            }
        };
        out.report("ok", data)?;
        Ok(())
    }
}
