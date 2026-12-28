use clap::Subcommand;
use layouttk::hierarchy::{DEFAULT_EXPANSION_LIMIT, ImportOptions, NameConflict};
use layouttk::{
    Element, Layer, LayerName, Layout, Property, ReadOptions, Repetition, TableProperties,
    Transform,
};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::collections::{BTreeMap, BTreeSet};
use std::fs::File;
use std::io::{self, Write};
use std::path::{Path, PathBuf};

use super::{
    CliResult, Output,
    geometry::{Coord, yes},
    parse_layer, read_json, write_file,
};

#[derive(Subcommand)]
pub(super) enum Model {
    /// Export stored cells, geometry, and metadata as one JSON document on stdout.
    #[command(
        after_help = "Example: layouttk model export chip.oas --output chip.json\nOmit --output to print the model JSON on stdout. The version-1 document is directly accepted by model import. The layout field keeps the original DBU in metres, cells, elements, repeats and typed properties."
    )]
    Export {
        /// GDSII or OASIS layout to export.
        input: PathBuf,
        /// Write JSON to a file, atomically. Omit for stdout.
        #[arg(long)]
        output: Option<PathBuf>,
    },
    /// Write a layout from JSON created by model export, or from an equivalent document.
    #[command(
        after_help = "Example: layouttk model import chip.json restored.oas\nStart with JSON from model export. Unlike the short create format, this expects stored record fields with coordinates such as {\"x\":0,\"y\":0}. If validation or encoding fails, an existing output stays intact."
    )]
    Import {
        /// Model JSON from model export. Pass - for stdin.
        #[arg(value_name = "MODEL.json|-")]
        input: PathBuf,
        /// Layout to write. Use a .gds or .oas suffix.
        output: PathBuf,
        /// Exact grid refinement when encoding the output layout.
        #[arg(long, default_value_t = 1)]
        regrid_factor: u32,
    },
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct ModelFile<L> {
    version: u32,
    layout: L,
}

impl Model {
    pub(super) fn run(
        self,
        options: ReadOptions<'_>,
        stdin: &mut dyn io::BufRead,
        out: &mut Output<'_>,
    ) -> CliResult<()> {
        match self {
            Self::Export { input, output } => {
                let layout = options.read(input)?;
                let document = ModelFile {
                    version: 1,
                    layout: &layout,
                };
                if let Some(output) = output {
                    write_file(&output, |file| {
                        serde_json::to_writer_pretty(&mut *file, &document)?;
                        file.write_all(b"\n")?;
                        Ok(())
                    })?;
                    out.file(&output)?;
                } else {
                    out.data(document)?;
                }
            }
            Self::Import {
                input,
                output,
                regrid_factor,
            } => {
                let document: ModelFile<Layout> = read_json(&input, stdin)?;
                require_version(document.version)?;
                document.layout.validate()?;
                layouttk::write(
                    document.layout.with_regrid(regrid_factor)?.as_ref(),
                    &output,
                )?;
                out.file(&output)?;
            }
        }
        Ok(())
    }
}

fn require_version(version: u32) -> CliResult<()> {
    if version == 1 {
        Ok(())
    } else {
        Err(format!("unsupported JSON document version {version}; use version 1").into())
    }
}

pub(super) const EXAMPLE: &str = "Example: layouttk edit chip.oas edits.json edited.oas\nUse --help for the full JSON example and operation reference.";

pub(super) const HELP: &str = r#"Example: layouttk edit chip.oas edits.json edited.oas
Save this JSON in edits.json, or pass - as the edits filename and send it on stdin:
{"version":1,"operations":[{"op":"rename_cell","old":"TOP","new":"DIE"},{"op":"remap_layers","layers":{"7/0":"17/0"}}]}

Operations execute in order. Required fields are listed first; optional fields follow |.
  add_cell: cell
  add_element: cell, element (a record from model export)
  replace_label: cell, element (zero-based stored index), expected, text (all instances)
  edit_polygon: change (action add, replace or delete, cell, layer [7,0])
    add/replace: points in local integer DBU, implicit closing edge
    replace/delete: element (zero-based), expected (original local points)
  edit_polygon_at: change (replace/delete only), occurrence (path from query select)
    Isolates one placement from a true top. 64 path steps and 16 MiB copy limit.
    Changes affect all instances and repetitions of the source definition.
  add_polygons: cell, layer ("7/0"), polygons (list of rings in [x,y] coordinates)
  add_packed_polygons: cell, layer, vertices, indptr (prefix indices from query polygons)
  copy_cell: source, name | origin, transform
  rename_cell: old, new | update_references (defaults to true)
  retarget_references: old, new | allow_external
  remove_cell: cell | remove_references, allow_external
  import_cells: source (layout file), roots | names, layers, text_layers, conflict (error, rename or replace),
    include_dependencies (defaults to true), allow_external
  extract_cells: roots | include_dependencies (defaults to true), allow_external
  extract_elements: cell, indices (zero-based)
  extract_reference: cell, index (zero-based)
  remove_elements: cell, indices (zero-based)
  remap_layers: layers (e.g. {"7/0":"17/0"}) | text_layers, cells
  transform_elements: source, target, indices | origin, transform, replace
  flatten: cell | depth, limit, discard_reference_properties
  set_layout_properties: properties
  set_cell_properties: cell, properties
  set_cell_name_properties: cell, properties
  set_element_properties: cell, index, properties
  set_repetition: cell, index, repetition (null clears it)
  set_layer_names: layer_names
  set_table_properties: table_properties
  resample: dbu_nm | nearest
  reinterpret_dbu: dbu_nm

Origin is [x,y] in DBU and defaults to [0,0]. If provided, transform contains
angle_deg, magnification and reflect_x. For a no-op transform use 0, 1 and false.
Use model export to read stored element, repetition and property structures.
query elements and query polygons show element indices and packed point arrays.
Paths inside the edit request are relative to the current directory.
The final file is replaced only after all edits and target-format checks succeed.
Read report.file and report.operations, which has one result per requested edit.
If an edit fails, the diagnostic names its zero-based index in operations."#;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Spec {
    version: u32,
    operations: Vec<Operation>,
}

#[derive(Clone, Copy, Default, Deserialize)]
#[serde(rename_all = "snake_case")]
enum Conflict {
    #[default]
    Error,
    Rename,
    Replace,
}

impl From<Conflict> for NameConflict {
    fn from(conflict: Conflict) -> Self {
        match conflict {
            Conflict::Error => Self::Error,
            Conflict::Rename => Self::Rename,
            Conflict::Replace => Self::Replace,
        }
    }
}

#[derive(Deserialize)]
#[serde(tag = "op", rename_all = "snake_case", deny_unknown_fields)]
enum Operation {
    AddCell {
        cell: String,
    },
    AddElement {
        cell: String,
        element: Element,
    },
    ReplaceLabel {
        cell: String,
        element: usize,
        expected: String,
        text: String,
    },
    EditPolygon {
        change: layouttk::polygon_edit::PolygonEdit,
    },
    EditPolygonAt {
        change: layouttk::polygon_edit::PolygonEdit,
        occurrence: layouttk::polygon_edit::PolygonPath,
    },
    AddPolygons {
        cell: String,
        layer: String,
        polygons: Vec<Vec<Coord>>,
    },
    AddPackedPolygons {
        cell: String,
        layer: String,
        vertices: Vec<Coord>,
        indptr: Vec<usize>,
    },
    CopyCell {
        source: String,
        name: String,
        #[serde(default)]
        origin: Coord,
        #[serde(default)]
        transform: Transform,
    },
    RenameCell {
        old: String,
        new: String,
        #[serde(default = "yes")]
        update_references: bool,
    },
    RetargetReferences {
        old: String,
        new: String,
        #[serde(default)]
        allow_external: bool,
    },
    RemoveCell {
        cell: String,
        #[serde(default)]
        remove_references: bool,
        #[serde(default)]
        allow_external: bool,
    },
    ImportCells {
        source: PathBuf,
        roots: Vec<String>,
        #[serde(default)]
        conflict: Conflict,
        #[serde(default)]
        names: BTreeMap<String, String>,
        #[serde(default)]
        layers: LayerMap,
        text_layers: Option<LayerMap>,
        #[serde(default = "yes")]
        include_dependencies: bool,
        #[serde(default)]
        allow_external: bool,
    },
    ExtractCells {
        roots: Vec<String>,
        #[serde(default = "yes")]
        include_dependencies: bool,
        #[serde(default)]
        allow_external: bool,
    },
    ExtractElements {
        cell: String,
        indices: BTreeSet<usize>,
    },
    ExtractReference {
        cell: String,
        index: usize,
    },
    RemoveElements {
        cell: String,
        indices: BTreeSet<usize>,
    },
    RemapLayers {
        layers: LayerMap,
        text_layers: Option<LayerMap>,
        cells: Option<BTreeSet<String>>,
    },
    TransformElements {
        source: String,
        target: String,
        indices: BTreeSet<usize>,
        #[serde(default)]
        origin: Coord,
        #[serde(default)]
        transform: Transform,
        #[serde(default)]
        replace: bool,
    },
    Flatten {
        cell: String,
        depth: Option<usize>,
        #[serde(default = "expansion_limit")]
        limit: usize,
        #[serde(default)]
        discard_reference_properties: bool,
    },
    SetLayoutProperties {
        properties: Vec<Property>,
    },
    SetCellProperties {
        cell: String,
        properties: Vec<Property>,
    },
    SetCellNameProperties {
        cell: String,
        properties: Vec<Property>,
    },
    SetElementProperties {
        cell: String,
        index: usize,
        properties: Vec<Property>,
    },
    SetRepetition {
        cell: String,
        index: usize,
        repetition: Option<Repetition>,
    },
    SetLayerNames {
        layer_names: Vec<LayerName>,
    },
    SetTableProperties {
        table_properties: Vec<TableProperties>,
    },
    Resample {
        dbu_nm: f64,
        #[serde(default)]
        nearest: bool,
    },
    ReinterpretDbu {
        dbu_nm: f64,
    },
}

fn expansion_limit() -> usize {
    DEFAULT_EXPANSION_LIMIT
}

#[derive(Deserialize, Default)]
#[serde(try_from = "BTreeMap<String, String>")]
struct LayerMap(BTreeMap<Layer, Layer>);

impl TryFrom<BTreeMap<String, String>> for LayerMap {
    type Error = String;

    fn try_from(values: BTreeMap<String, String>) -> Result<Self, Self::Error> {
        let mut result = BTreeMap::new();
        for (before, after) in values {
            let key = parse_layer(&before).map_err(|e| format!("source layer {before:?}: {e}"))?;
            let target = parse_layer(&after).map_err(|e| format!("target layer {after:?}: {e}"))?;
            if result.insert(key, target).is_some() {
                return Err(format!("duplicate mapping for {before:?}"));
            }
        }
        Ok(Self(result))
    }
}

fn get_cell<'a>(layout: &'a mut Layout, name: &str) -> CliResult<&'a mut layouttk::Cell> {
    layout
        .cells
        .iter_mut()
        .find(|cell| cell.name == name)
        .ok_or_else(|| format!("unknown cell {name:?}").into())
}

fn get_element<'a>(layout: &'a mut Layout, cell: &str, index: usize) -> CliResult<&'a mut Element> {
    get_cell(layout, cell)?
        .elements
        .get_mut(index)
        .ok_or_else(|| format!("cell {cell:?} has no element at index {index}").into())
}

fn read_layout(path: &Path, options: ReadOptions<'_>) -> CliResult<Layout> {
    // References in a library fragment may be linked by later edits. The output
    // still passes through the normal writer, which requires a complete layout.
    Ok(options.read_fragment(File::open(path)?, true)?)
}

impl Operation {
    fn apply(self, layout: &mut Layout, options: ReadOptions<'_>) -> CliResult<Value> {
        match self {
            Self::AddCell { cell } => {
                layout.add_cell(cell)?;
            }
            Self::AddElement { cell, element } => layout.add_element(&cell, element)?,
            Self::ReplaceLabel {
                cell,
                element,
                expected,
                text,
            } => layout.replace_label(&cell, element, &expected, &text)?,
            Self::EditPolygon { change } => {
                let element = layout.edit_polygon(&change)?;
                return Ok(json!({"cell": change.cell(), "element": element}));
            }
            Self::EditPolygonAt { change, occurrence } => {
                return Ok(serde_json::to_value(
                    layout.edit_polygon_at(&change, &occurrence)?,
                )?);
            }
            Self::AddPolygons {
                cell,
                layer,
                polygons,
            } => {
                let layer = parse_layer(&layer)?;
                for ring in polygons {
                    layout.add_element(
                        &cell,
                        Element::Polygon {
                            layer,
                            points: ring.into_iter().map(|p| p.0).collect(),
                        },
                    )?;
                }
            }
            Self::AddPackedPolygons {
                cell,
                layer,
                vertices,
                indptr,
            } => {
                let layer = parse_layer(&layer)?;
                if indptr.first() != Some(&0)
                    || indptr.last() != Some(&vertices.len())
                    || indptr
                        .windows(2)
                        .any(|w| w[1].checked_sub(w[0]).is_none_or(|n| n < 3))
                {
                    return Err("indptr must start at 0, end at the vertex count, and describe rings of at least three vertices".into());
                }
                for pair in indptr.windows(2) {
                    layout.add_element(
                        &cell,
                        Element::Polygon {
                            layer,
                            points: vertices[pair[0]..pair[1]].iter().map(|p| p.0).collect(),
                        },
                    )?;
                }
            }
            Self::CopyCell {
                source,
                name,
                origin,
                transform,
            } => {
                layout.copy_cell(&source, &name, origin.0, transform)?;
            }
            Self::RenameCell {
                old,
                new,
                update_references,
            } => {
                layout.rename_definition(&old, &new, update_references)?;
            }
            Self::RetargetReferences {
                old,
                new,
                allow_external,
            } => {
                let count = layout.retarget_references(&old, &new, allow_external)?;
                return Ok(json!({"references": count}));
            }
            Self::RemoveCell {
                cell,
                remove_references,
                allow_external,
            } => {
                layout.remove_definition(&cell, remove_references, allow_external)?;
            }
            Self::ImportCells {
                source,
                roots,
                conflict,
                names,
                layers,
                text_layers,
                include_dependencies,
                allow_external,
            } => {
                let source = read_layout(&source, options)?;
                let names = layout.import_selection(
                    &source,
                    &roots,
                    ImportOptions {
                        conflict: conflict.into(),
                        names: &names,
                        layers: &layers.0,
                        text_layers: text_layers.as_ref().map(|map| &map.0),
                        include_dependencies,
                        allow_external,
                    },
                )?;
                return Ok(json!({"names": names}));
            }
            Self::ExtractCells {
                roots,
                include_dependencies,
                allow_external,
            } => {
                *layout = layout.select_cells(&roots, include_dependencies, allow_external)?;
            }
            Self::ExtractElements { cell, indices } => {
                *layout = layout.extract_elements(&cell, &indices)?;
            }
            Self::ExtractReference { cell, index } => {
                *layout = layout.reference_layout(&cell, index)?;
            }
            Self::RemoveElements { cell, indices } => {
                let count = layout.remove_elements(&cell, &indices)?;
                return Ok(json!({"elements": count}));
            }
            Self::RemapLayers {
                layers,
                text_layers,
                cells,
            } => {
                let count = layout.remap_tags(
                    &layers.0,
                    text_layers.as_ref().map(|map| &map.0),
                    cells.as_ref(),
                )?;
                return Ok(json!({"elements": count}));
            }
            Self::TransformElements {
                source,
                target,
                indices,
                origin,
                transform,
                replace,
            } => {
                layout
                    .transform_elements(&source, &target, &indices, origin.0, transform, replace)?;
            }
            Self::Flatten {
                cell,
                depth,
                limit,
                discard_reference_properties,
            } => {
                if limit == 0 {
                    return Err("use a positive expansion limit".into());
                }
                layout.flatten_cell(&cell, depth, limit, discard_reference_properties)?;
            }
            Self::SetLayoutProperties { properties } => layout.properties = properties,
            Self::SetCellProperties { cell, properties } => {
                get_cell(layout, &cell)?.properties = properties
            }
            Self::SetCellNameProperties { cell, properties } => {
                get_cell(layout, &cell)?.name_properties = properties
            }
            Self::SetElementProperties {
                cell,
                index,
                properties,
            } => get_element(layout, &cell, index)?.set_properties(properties),
            Self::SetRepetition {
                cell,
                index,
                repetition,
            } => get_element(layout, &cell, index)?.set_repetition(repetition)?,
            Self::SetLayerNames { layer_names } => layout.layer_names = layer_names,
            Self::SetTableProperties { table_properties } => {
                layout.table_properties = table_properties
            }
            Self::Resample { dbu_nm, nearest } => {
                let rounding = if nearest {
                    layouttk::GridRounding::Nearest
                } else {
                    layouttk::GridRounding::Exact
                };
                *layout = layout.resample(dbu_nm / 1e9, rounding)?;
            }
            Self::ReinterpretDbu { dbu_nm } => *layout = layout.reinterpret_dbu(dbu_nm / 1e9)?,
        }
        Ok(Value::Null)
    }
}

pub(super) fn run(
    input: PathBuf,
    spec: PathBuf,
    output: PathBuf,
    regrid_factor: u32,
    options: ReadOptions<'_>,
    stdin: &mut dyn io::BufRead,
    out: &mut Output<'_>,
) -> CliResult<()> {
    let spec: Spec = read_json(&spec, stdin)?;
    require_version(spec.version)?;
    let mut layout = read_layout(&input, options)?;
    let mut results = Vec::with_capacity(spec.operations.len());
    for (index, operation) in spec.operations.into_iter().enumerate() {
        results.push(
            operation
                .apply(&mut layout, options)
                .map_err(|err| format!("operations[{index}]: {err}"))?,
        );
    }
    layouttk::write(layout.with_regrid(regrid_factor)?.as_ref(), &output)?;
    out.report(
        "ok",
        json!({"file": output.to_string_lossy(), "operations": results}),
    )?;
    Ok(())
}
