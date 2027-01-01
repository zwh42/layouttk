use clap::{CommandFactory, FromArgMatches, Parser, Subcommand, ValueEnum};
use layouttk::file_workflows::{self, ClipOptions, Window};
use layouttk::{DEFAULT_OAS_BUDGET, Layer, Point, ReadOptions};
use std::collections::BTreeSet;
use std::ffi::OsString;
use std::fs::File;
use std::io::{self, BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::ExitCode;

use output::Output;

#[path = "layouttk/batch.rs"]
mod batch;
#[path = "layouttk/create.rs"]
mod create;
#[path = "layouttk/edit.rs"]
mod edit;
#[path = "layouttk/font.rs"]
mod font;
#[path = "layouttk/gds.rs"]
mod gds;
#[path = "layouttk/generate.rs"]
mod generate;
#[path = "layouttk/geometry.rs"]
mod geometry;
#[path = "layouttk/output.rs"]
mod output;
#[path = "layouttk/query.rs"]
mod query;
#[path = "layouttk/raster.rs"]
mod raster;
#[path = "layouttk/view.rs"]
mod view;

#[derive(Parser)]
#[command(
    version,
    about = "Create, inspect, edit, compare and convert GDSII and OASIS layouts",
    after_help = "Examples:\n  layouttk inventory chip.oas --summary\n  layouttk extract chip.oas metal.gds --top TOP --layer 7/0\n  layouttk clip chip.oas roi.oas --top TOP --layer 7/0 --window=0,0,100,40\n\nRead top_cells and layers from inventory before choosing a cell and layer.\n7/0 means layer 7, datatype 0. DBU is one grid step. Multiply coordinates by dbu_nm to get nanometres.\n\nUse layouttk <command> --help for examples and options.\nUse layouttk guide --lang zh-CN for the built-in Chinese guide, or guide --lang en for English.\nUse layouttk describe --json for the complete command index, or describe --json query bounds for one command.\nFor scripts, use --format json for a single result or batch for a JSONL request stream."
)]
struct Cli {
    /// Budget in bytes for retained OASIS data, independent of compressed file size.
    #[arg(long, global = true, default_value_t = DEFAULT_OAS_BUDGET)]
    oas_budget_bytes: usize,
    /// Use a versioned JSON report for each result, including file writes and errors.
    #[arg(long, global = true, value_enum)]
    format: Option<OutputFormat>,
    #[command(subcommand)]
    command: Command,
}

#[derive(Subcommand)]
enum Command {
    /// Diagnose stored duplicates, empty cells and degenerate records without writing.
    #[command(
        after_help = "Example: layouttk doctor chip.oas --format json\nRead report.findings and up to 100 examples with stored indices."
    )]
    Doctor {
        /// GDSII or OASIS input file.
        input: PathBuf,
    },
    /// Clean unannotated records on a copy. Omit OUTPUT for a dry run.
    #[command(
        after_help = "Example: layouttk repair chip.gds clean.oas --simplify --deduplicate\nRead removed_vertices and removed_duplicates. Duplicate removal also affects repeated placements."
    )]
    Repair {
        /// GDSII or OASIS input file.
        input: PathBuf,
        /// Destination file distinct from input. Omit to preview changes.
        output: Option<PathBuf>,
        /// Remove exactly duplicated unannotated records, including references.
        #[arg(long)]
        deduplicate: bool,
        /// Remove redundant collinear polygon vertices.
        #[arg(long)]
        simplify: bool,
    },
    /// Compact adjacent translated runs into OASIS arrays. Omit OUTPUT for a dry run.
    #[command(
        after_help = "Example: layouttk optimize chip.gds compact.oas\nRead report.compacted_runs and records_after. Compression may change stored indices."
    )]
    Optimize {
        /// Merge identical unannotated non-root definitions, losing alias names.
        #[arg(long)]
        fold_cells: bool,
        /// GDSII or OASIS input file.
        input: PathBuf,
        /// Destination file distinct from input. Omit to preview changes.
        output: Option<PathBuf>,
    },
    /// Preview or create OASIS from a prompt, pattern array or PNG/JPEG specification.
    #[command(after_help = generate::HELP)]
    Generate(generate::Args),
    /// Create a layout from a versioned JSON specification. Use - to read stdin.
    #[command(after_help = create::EXAMPLE, after_long_help = create::HELP)]
    Create {
        /// JSON layout specification. Pass - to read it from stdin.
        #[arg(value_name = "SPEC.json|-")]
        spec: PathBuf,
        /// Layout to write. Use a .gds or .oas suffix.
        output: PathBuf,
        /// Exact integer grid refinement. 2 halves the physical DBU and doubles all coordinates.
        #[arg(long, default_value_t = 1)]
        regrid_factor: u32,
    },
    /// Print library metadata, top cells, layers and stored element counts as JSON.
    #[command(
        after_help = "Example: layouttk inspect chip.oas\nStdout is JSON with top_cells, layers, cell_count, element_counts and dbu_meters (metres per grid step). Counts are stored records, so one compact array counts once. Use inventory --summary for DBU in nanometres and embedded layer names, or inventory for per-cell and repetition counts."
    )]
    Inspect {
        /// GDSII or OASIS file to inspect.
        input: PathBuf,
    },
    /// Scan a file for cell definitions, dependencies, layer pairs and repetition counts.
    #[command(
        after_help = "Examples:\n  layouttk inventory chip.oas --summary\n  layouttk inventory chip.oas --top TOP --layer 7/0\nRead report.dbu_nm, report.top_cells and report.layers. Each layer row has number, datatype, shape_names and text_names. For text, datatype holds the texttype. The file-wide layer_names table includes unused and ranged OASIS declarations. Per-cell counts describe stored records and local repetitions."
    )]
    Inventory {
        /// GDSII or OASIS file to scan.
        input: PathBuf,
        /// Return DBU, top cells and layer metadata without per-cell counts.
        #[arg(long)]
        summary: bool,
        /// Include only this cell and its dependencies. Omit to scan every cell.
        #[arg(long)]
        top: Option<String>,
        /// Select a layer/type pair such as 7/0. Repeat to keep several pairs.
        #[arg(long = "layer", value_parser = parse_layer, value_name = "LAYER/DATATYPE")]
        layers: Vec<Layer>,
    },
    /// Verify stored records and placed layer geometry of two files on the same grid.
    #[command(
        after_help = "Example: layouttk verify source.gds copy.oas --left-top TOP --right-top TOP\nInputs must use matching grids. If needed, use resample first.\nRead report.geometry_equal for placed material and report.stored_equal for stored cells, placements, text and properties. Use report.cell_differences and report.layer_differences to locate changes. Status equal returns exit 0. Status different or a processing error returns exit 1."
    )]
    Verify {
        /// First layout file, typically the reference.
        left: PathBuf,
        /// Second layout file, typically the candidate.
        right: PathBuf,
        /// Cell to compare in LEFT. Omit if LEFT has exactly one top cell.
        #[arg(long)]
        left_top: Option<String>,
        /// Cell to compare in RIGHT. Omit if RIGHT has exactly one top cell.
        #[arg(long)]
        right_top: Option<String>,
        /// Compare only this layer/type pair. Repeat to select several pairs.
        #[arg(long = "layer", value_parser = parse_layer, value_name = "LAYER/DATATYPE")]
        layers: Vec<Layer>,
        /// Maximum expanded placements and elements per input.
        #[arg(long, default_value_t = layouttk::hierarchy::DEFAULT_EXPANSION_LIMIT)]
        limit: usize,
        /// Outline tolerance for paths and circles in DBU. This is not an XOR area threshold.
        #[arg(long, default_value_t = 0.25)]
        tolerance_dbu: f64,
    },
    /// Write one clipped cell per window, using two scans or a reusable index.
    #[command(
        after_help = "Example: layouttk clip chip.oas roi.oas --top TOP --layer 7/0 --window=0,0,1000,800\nRepeat --window for multiple windows. Each produces a cell named WIN_1, WIN_2 and so on, including empty windows. The JSON report maps windows to cells. Compact regular arrays are pruned before expansion. By default output is flat filled polygons in the original top-cell coordinates. Add --keep-hierarchy to retain subcells and compact arrays strictly inside a window."
    )]
    Clip {
        /// GDSII or OASIS input file.
        input: PathBuf,
        /// Layout to write. Use a .gds or .oas suffix.
        output: PathBuf,
        /// Build or verify a trusted local .lti material index for this source and layer selection.
        #[arg(long, value_name = "CACHE.lti")]
        index: Option<PathBuf>,
        /// Cell whose coordinate system defines all windows.
        #[arg(long)]
        top: String,
        /// Lower-left and upper-right corners in integer DBU. Use --window=-10,0,100,40 for negatives.
        #[arg(long = "window", value_parser = parse_window, value_name = "X0,Y0,X1,Y1", required = true, allow_hyphen_values = true)]
        windows: Vec<Window>,
        /// Keep a layer/datatype pair. Repeat to select several pairs. Omit to keep all shape layers.
        #[arg(long = "layer", value_parser = parse_layer, value_name = "LAYER/DATATYPE")]
        layers: Vec<Layer>,
        /// Maximum number of placements to expand.
        #[arg(long, default_value_t = layouttk::hierarchy::DEFAULT_EXPANSION_LIMIT)]
        placement_limit: usize,
        /// Maximum total polygon vertices written across all windows.
        #[arg(long, default_value_t = 4_000_000)]
        output_vertex_limit: usize,
        /// Outline tolerance for paths and circles in DBU.
        #[arg(long, default_value_t = 0.25)]
        tolerance_dbu: f64,
        /// Preserve subcells and compact regular arrays that lie strictly inside each window.
        #[arg(long)]
        keep_hierarchy: bool,
    },
    /// Check that a target format can encode the source, without creating an output.
    #[command(
        after_help = "Example: layouttk check chip.oas --to gds --json\nRead can_write and diagnostics. Each diagnostic identifies a field and can identify a cell, element or layer. Exit 0 means the target can be written. Exit 1 means an error occurred. Without --json, success is quiet and the first error goes to stderr."
    )]
    Check {
        /// GDSII or OASIS file to check.
        input: PathBuf,
        /// Output format to check, gds for GDSII or oas for OASIS.
        #[arg(long, value_name = "gds|oas")]
        to: layouttk::Format,
        /// Print all destination constraints and metadata normalizations as JSON.
        #[arg(long)]
        json: bool,
        /// Exact integer grid refinement. 2 halves the physical DBU and doubles all coordinates.
        #[arg(long, default_value_t = 1)]
        regrid_factor: u32,
        /// GDSII only. Expand unsupported repetitions up to LIMIT replacement records. Keep valid AREFs.
        #[arg(long, value_name = "LIMIT")]
        expand_repetitions: Option<u64>,
        /// OASIS only. Discard GDSII label styles and local text transforms, retaining strings and anchors.
        #[arg(long)]
        oas_text_anchors: bool,
    },
    /// Read and rewrite a layout. The output suffix selects the format.
    #[command(
        after_help = "Example: layouttk convert chip.oas chip.gds\nRun layouttk check chip.oas --to gds --json to see conversion diagnostics first. Successful conversion writes OUTPUT and is quiet. If encoding fails, an existing OUTPUT stays intact."
    )]
    Convert {
        /// GDSII or OASIS file to read.
        input: PathBuf,
        /// Destination layout. Use a .gds or .oas suffix.
        output: PathBuf,
        /// Exact grid refinement. 2 halves the physical DBU and doubles coordinates.
        #[arg(long, default_value_t = 1)]
        regrid_factor: u32,
        /// GDSII only. Expand unsupported repetitions up to LIMIT replacement records. Keep valid AREFs.
        #[arg(long, value_name = "LIMIT")]
        expand_repetitions: Option<u64>,
        /// OASIS only. Discard GDSII label styles and local text transforms, retaining strings and anchors.
        #[arg(long)]
        oas_text_anchors: bool,
    },
    /// Select layers during read and optionally retain one cell with its dependencies.
    #[command(
        after_help = "Example: layouttk extract chip.oas metal.gds --top TOP --layer 7/0\nFirst run layouttk inventory chip.oas to find cell names and layer pairs. Repeat --layer to keep several pairs. Kept cells retain their hierarchy and representable properties, and some definitions may be empty. Successful extraction is quiet. Run layouttk inventory metal.gds to check the result."
    )]
    Extract {
        /// GDSII or OASIS file to read.
        input: PathBuf,
        /// Layout to write. Use a .gds or .oas suffix.
        output: PathBuf,
        /// Keep this cell and its dependencies. Omit to keep every definition.
        #[arg(long)]
        top: Option<String>,
        /// Keep a layer/type pair. Repeat to keep several pairs. Omit to keep all layers.
        #[arg(long = "layer", value_parser = parse_layer, value_name = "LAYER/DATATYPE")]
        layers: Vec<Layer>,
        /// Exact grid refinement. 2 halves the physical DBU and doubles coordinates.
        #[arg(long, default_value_t = 1)]
        regrid_factor: u32,
    },
    /// Calculate polygon and path geometry from JSON without opening a layout file.
    #[command(
        subcommand,
        after_help = "Run layouttk geometry <method> --help for its JSON example, fields and result. Save the example JSON in a file and pass its filename, or pass - and send JSON on stdin. Read report.result on success. A ring is a list of [x,y] points with an implicit closing edge. For filled regions, use counterclockwise outer rings and clockwise holes. Lengths use grid steps (DBU). Continuous DBU accept fractional values."
    )]
    Geometry(geometry::Command),
    /// Compute a Boolean operation on two placed layers and write the result.
    #[command(
        after_help = "Example: layouttk boolean a.oas b.oas result.gds --op difference --left-top TOP --right-top TOP --left-layer 7/0 --right-layer 8/0 --output-layer 7/0\nInputs must have the same grid. Both layers are resolved into their respective top-cell coordinates. Difference subtracts RIGHT from LEFT. The result is a flat TOP cell, with holes split into independently filled polygons. Empty results are valid and contain an empty TOP cell. Read report.file and report.polygons."
    )]
    Boolean {
        /// Layout supplying the first layer.
        left: PathBuf,
        /// Layout supplying the second layer. It may be the same file as LEFT.
        right: PathBuf,
        /// Layout to write. Use a .gds or .oas suffix.
        output: PathBuf,
        /// Choose union, intersection, difference, or xor.
        #[arg(long)]
        op: layouttk::geometry::BooleanOp,
        /// Cell whose placed shapes supply the first layer.
        #[arg(long)]
        left_top: String,
        /// Cell whose placed shapes supply the second layer.
        #[arg(long)]
        right_top: String,
        /// Shape layer/datatype to use from LEFT.
        #[arg(long, value_parser = parse_layer, value_name = "LAYER/DATATYPE")]
        left_layer: Layer,
        /// Shape layer/datatype to use from RIGHT.
        #[arg(long, value_parser = parse_layer, value_name = "LAYER/DATATYPE")]
        right_layer: Layer,
        /// Layer/datatype for the resulting polygons in TOP.
        #[arg(long, value_parser = parse_layer, value_name = "LAYER/DATATYPE")]
        output_layer: Layer,
        /// Outline tolerance for paths and circles in DBU.
        #[arg(long, default_value_t = 0.25)]
        tolerance_dbu: f64,
        /// Maximum expanded placements and elements per input.
        #[arg(long, default_value_t = layouttk::hierarchy::DEFAULT_EXPANSION_LIMIT)]
        limit: usize,
    },
    /// Get placed shapes, bounds, areas, labels, or cell information as JSON.
    #[command(
        subcommand,
        after_help = "Example: layouttk query bounds chip.oas --cell TOP\nFind an exact cell name with layouttk inventory. Run layouttk query <method> --help for the result fields, units and a command example."
    )]
    Query(query::Command),
    /// Apply a versioned set of cell, layer, or element edits in one file write.
    #[command(after_help = edit::EXAMPLE, after_long_help = edit::HELP)]
    Edit {
        /// GDSII or OASIS file to edit.
        input: PathBuf,
        /// JSON list of operations. Pass - to read it from stdin.
        #[arg(value_name = "EDITS.json|-")]
        spec: PathBuf,
        /// Layout to write after all edits succeed. Use a .gds or .oas suffix.
        output: PathBuf,
        /// Exact grid refinement when encoding the edited layout.
        #[arg(long, default_value_t = 1)]
        regrid_factor: u32,
    },
    /// Re-express the layout on a new grid while preserving physical dimensions.
    #[command(
        after_help = "Example: layouttk resample chip.oas fine.oas --dbu-nm 0.5\nThe default exact mode fails if any dimension falls between points on the target grid. Use --rounding nearest to allow rounding. It rounds half-grid ties away from zero. The output file is written only after validation succeeds."
    )]
    Resample {
        /// GDSII or OASIS file on the original grid.
        input: PathBuf,
        /// Layout to write on the target grid. Use a .gds or .oas suffix.
        output: PathBuf,
        /// Physical size of one new grid step in nanometres.
        #[arg(long)]
        dbu_nm: f64,
        /// Use nearest-grid rounding when an exact conversion is unavailable.
        #[arg(long, value_enum, default_value = "exact")]
        rounding: Rounding,
    },
    /// Change the physical size of a grid step, keeping stored coordinates unchanged.
    #[command(
        after_help = "Example: layouttk reinterpret-dbu chip.oas scaled.oas --dbu-nm 2\nA length of 100 DBU stays 100 DBU. On a 2 nm grid it measures 200 nm. Use resample to preserve physical dimensions while changing the stored coordinates."
    )]
    ReinterpretDbu {
        /// GDSII or OASIS file to rescale.
        input: PathBuf,
        /// Layout to write with the new units. Use a .gds or .oas suffix.
        output: PathBuf,
        /// Physical size of one new grid step in nanometres.
        #[arg(long)]
        dbu_nm: f64,
    },
    /// Inspect GDSII units and records, hash content, or work with raw cells.
    #[command(
        subcommand,
        after_help = "Example: layouttk gds index chip.gds\nUse layouttk gds <method> --help for the input format, output and options. Use inventory for GDSII or OASIS layout content."
    )]
    Gds(gds::Command),
    /// Exchange binary masks with layout layers, or export a window as PNG.
    #[command(
        subcommand,
        after_help = "Example: layouttk raster png chip.oas roi.png --cell TOP --layer 7/0 --window=0,0,100,40 --pixel-size 5\nRow 0 is the top row. Use layouttk raster <method> --help for pixel sizes and examples."
    )]
    Raster(raster::Command),
    /// Export layer drawings as SVG or a self-contained 2D or 3D HTML preview.
    #[command(
        subcommand,
        after_help = "Examples: layouttk view html chip.oas preview.html --cell TOP\n          layouttk view 3d chip.oas stack.html --cell TOP\nOpen the result in a browser on the same machine. It uses no network assets."
    )]
    View(view::Command),
    /// Export or import the stored model as versioned JSON, including properties.
    #[command(
        after_help = "Example: layouttk model export chip.oas --output chip.json\n         layouttk model import chip.json restored.oas\nThe JSON includes stored records, properties and repetitions. Use create for a shorter input format for simple layouts."
    )]
    Model {
        #[command(subcommand)]
        command: edit::Model,
    },
    /// List the commands and parameters supported by this binary.
    #[command(
        after_help = "Examples: layouttk describe --json\n          layouttk describe --json geometry offset\nWith no command path, the JSON contains the full command tree. Supplying a path returns only that command or group and its arguments. Without --json, this prints help text."
    )]
    Describe {
        /// Print the command index as JSON on stdout.
        #[arg(long)]
        json: bool,
        /// Optional command path, for example query bounds.
        #[arg(value_name = "COMMAND")]
        command: Vec<String>,
    },
    /// Run a stream of layouttk commands with one JSON result per request.
    #[command(after_help = batch::HELP)]
    Batch(batch::Args),
    /// Export the bundled Agent Skill and offline exercises to a new ZIP file.
    #[command(
        after_help = "Example: layouttk skill layouttk-skill.zip\nExtract under a skills directory, keeping the layouttk/ folder. Existing files are not replaced."
    )]
    Skill {
        /// New output .zip path. Contains layouttk/SKILL.md, references and assets.
        output: PathBuf,
    },
    /// Print the built-in command-line guide in English or Simplified Chinese.
    #[command(
        after_help = "Example: layouttk guide --lang zh-CN\nStdout is a Markdown guide with examples for extracting, checking and processing layouts. It is built into the binary."
    )]
    Guide {
        /// Language of the guide.
        #[arg(long, value_enum, default_value = "en")]
        lang: Language,
    },
}

#[derive(Clone, Copy, ValueEnum)]
enum OutputFormat {
    Json,
}

#[derive(Clone, Copy, ValueEnum)]
enum Language {
    En,
    #[value(name = "zh-CN", aliases = ["zh-cn", "zh"])]
    ZhCn,
}

#[derive(Clone, Copy, ValueEnum)]
enum Rounding {
    Exact,
    Nearest,
}

type CliResult<T> = Result<T, Box<dyn std::error::Error>>;

fn read_json<T: serde::de::DeserializeOwned>(path: &Path, input: &mut dyn BufRead) -> CliResult<T> {
    Ok(if path.as_os_str() == "-" {
        serde_json::from_reader(input)?
    } else {
        serde_json::from_reader(BufReader::new(File::open(path)?))?
    })
}

fn write_file(path: &Path, write: impl FnOnce(&mut File) -> CliResult<()>) -> CliResult<()> {
    let dir = path
        .parent()
        .filter(|p| !p.as_os_str().is_empty())
        .unwrap_or(Path::new("."));
    let mut temp = tempfile::NamedTempFile::new_in(dir)?;
    write(temp.as_file_mut())?;
    temp.as_file_mut().flush()?;
    temp.persist(path).map_err(|e| e.error)?;
    Ok(())
}

fn maintenance(
    options: ReadOptions<'_>,
    input: &Path,
    output: Option<PathBuf>,
    deduplicate: bool,
    simplify: bool,
    optimize: Option<bool>,
    out: &mut Output<'_>,
) -> CliResult<()> {
    let source = options.read(input)?;
    let (input_layout, aliases) = if optimize == Some(true) {
        source.fold_cells()?
    } else {
        (source, Default::default())
    };
    let (layout, report) = input_layout.maintenance(deduplicate, simplify, optimize.is_some())?;
    let mut data = serde_json::to_value(report)?;
    data["cell_aliases"] = serde_json::json!(aliases);
    if let Some(path) = output {
        if path.exists() && path.canonicalize()? == input.canonicalize()? {
            return Err("choose an output distinct from the input".into());
        }
        data["input_bytes"] = input.metadata()?.len().into();
        if optimize.is_some() {
            layouttk::write_compressed_oasis(&layout, &path)?;
        } else {
            layouttk::write(&layout, &path)?;
        }
        data["output_bytes"] = path.metadata()?.len().into();
        data["file"] = serde_json::json!(path);
    }
    out.report("ok", data)?;
    Ok(())
}

fn stdout_contract(path: &[&str]) -> serde_json::Value {
    let (default, conditional, json) = match path {
        ["batch"] => ("jsonl", None, "jsonl"),
        ["check"] => ("none", Some(("--json", "json")), "report"),
        ["describe"] => ("help", Some(("--json", "report")), "report"),
        ["model", "export"] => ("model_json", Some(("--output", "none")), "report"),
        ["inspect"] => ("json", None, "report"),
        ["guide"] => ("markdown", None, "report"),
        ["skill" | "create" | "convert" | "extract" | "resample" | "reinterpret-dbu"]
        | [
            "gds",
            "canonical" | "raw-cell" | "cell" | "element" | "timestamp" | "assemble",
        ]
        | ["model", "import"]
        | ["raster", "add-mask" | "png"]
        | ["view", "layers" | "svg" | "html" | "3d" | "fragment"] => ("none", None, "report"),
        _ => ("report", None, "report"),
    };
    serde_json::json!({
        "default": default,
        "conditional": conditional.map(|(option, kind)| serde_json::json!({"option": option, "kind": kind})),
        "format_json": json,
    })
}

fn command_index(command: &clap::Command, path: &[&str]) -> serde_json::Value {
    let commands: Vec<_> = command
        .get_subcommands()
        .filter(|sub| sub.get_name() != "help")
        .map(|sub| {
            let mut path = path.to_vec();
            path.push(sub.get_name());
            command_index(sub, &path)
        })
        .collect();
    let stdin = command.get_positionals().find_map(|arg| {
        let name = arg.get_value_names()?.first()?.as_str();
        let format = if name.ends_with(".json|-") {
            "json"
        } else if name.ends_with(".jsonl|-") {
            "jsonl"
        } else {
            return None;
        };
        Some(serde_json::json!({"argument": arg.get_id().as_str(), "value": "-", "format": format}))
    });
    let mut index = serde_json::json!({
        "path": path,
        "aliases": command.get_visible_aliases().collect::<Vec<_>>(),
        "name": command.get_name(),
        "about": command.get_about().map(ToString::to_string),
        "details": command.get_after_long_help().or_else(|| command.get_after_help()).map(ToString::to_string),
        "arguments": command.get_arguments().map(|arg| serde_json::json!({
            "id": arg.get_id().as_str(),
            "long": arg.get_long(),
            "short": arg.get_short(),
            "position": arg.get_index(),
            "required": arg.is_required_set(),
            "global": arg.is_global_set(),
            "min_values": arg.get_num_args().map(|range| range.min_values()),
            "max_values": arg.get_num_args().map(|range| range.max_values()).filter(|max| *max != usize::MAX),
            "help": arg.get_help().map(ToString::to_string),
            "value_names": arg.get_value_names().into_iter().flatten().map(|name| name.as_str()).collect::<Vec<_>>(),
            "defaults": arg.get_default_values().iter().map(|v| v.to_string_lossy()).collect::<Vec<_>>(),
            "takes_values": arg.get_action().takes_values(),
            "repeatable": matches!(arg.get_action(), clap::ArgAction::Append | clap::ArgAction::Count),
            "choices": arg.get_possible_values().iter().map(|v| v.get_name()).collect::<Vec<_>>(),
        })).collect::<Vec<_>>(),
        "stdin": stdin,
        "stdout": commands.is_empty().then(|| stdout_contract(path)),
        "commands": commands,
    });
    if path == ["generate"] {
        index["limits"] = serde_json::json!(layouttk::generation::limits());
    }
    index
}

fn describe(json: bool, path: &[String], out: &mut Output<'_>) -> CliResult<()> {
    let mut root = Cli::command();
    root.build();
    let mut command = &mut root;
    let mut canonical_path = Vec::new();
    for (index, name) in path.iter().enumerate() {
        command = command.find_subcommand_mut(name).ok_or_else(|| {
            format!(
                "unknown command path {:?}. Use layouttk --help",
                path[..=index].join(" ")
            )
        })?;
        canonical_path.push(command.get_name().to_owned());
    }
    if json || out.json {
        let path: Vec<_> = canonical_path.iter().map(String::as_str).collect();
        out.report(
            "ok",
            serde_json::json!({"version": env!("CARGO_PKG_VERSION"), "cli": command_index(command, &path)}),
        )?;
    } else {
        out.text(&command.render_long_help().to_string())?;
    }
    Ok(())
}

fn parse_layer(value: &str) -> Result<Layer, String> {
    let (number, datatype) = value.split_once('/').ok_or("expected LAYER/DATATYPE")?;
    Ok(Layer {
        number: number.parse().map_err(|_| "invalid layer number")?,
        datatype: datatype.parse().map_err(|_| "invalid datatype")?,
    })
}

fn parse_window(value: &str) -> Result<Window, String> {
    let error = "expected four signed integers X0,Y0,X1,Y1";
    let coords = value
        .split(',')
        .map(str::parse::<i64>)
        .collect::<Result<Vec<_>, _>>()
        .map_err(|_| error)?;
    let [x0, y0, x1, y1] = coords.as_slice() else {
        return Err(error.into());
    };
    Window::new(Point { x: *x0, y: *y0 }, Point { x: *x1, y: *y1 }).map_err(|e| e.to_string())
}

fn selection<'a>(layers: &'a BTreeSet<Layer>, options: ReadOptions<'a>) -> ReadOptions<'a> {
    ReadOptions {
        layers: (!layers.is_empty()).then_some(layers),
        ..options
    }
}

struct PreparedConversion {
    layout: layouttk::Layout,
    expansion: Option<layouttk::hierarchy::GdsExpansion>,
    text_changes: Option<layouttk::conversion::TextChanges>,
}

fn prepare_conversion(
    mut layout: layouttk::Layout,
    to: layouttk::Format,
    factor: u32,
    limit: Option<u64>,
    anchors: bool,
) -> Result<PreparedConversion, (&'static str, layouttk::Error)> {
    let text_changes = if anchors {
        if to != layouttk::Format::Oasis {
            return Err((
                "oas_text_anchors",
                layouttk::Error::Invalid("--oas-text-anchors requires OASIS output".into()),
            ));
        }
        Some(
            layout
                .project_oas_text_anchors()
                .map_err(|e| ("oas_text_anchors", e))?,
        )
    } else {
        None
    };
    let layout = if factor == 1 {
        layout
    } else {
        layout
            .regrid_exact(factor)
            .map_err(|e| ("regrid_factor", e))?
    };
    if let Some(limit) = limit {
        if to != layouttk::Format::Gdsii {
            return Err((
                "expand_repetitions",
                layouttk::Error::Invalid("--expand-repetitions requires GDSII output".into()),
            ));
        }
        let (copy, stats) = layout
            .expand_for_gds(limit)
            .map_err(|e| ("expand_repetitions", e))?;
        Ok(PreparedConversion {
            layout: copy,
            expansion: Some(stats),
            text_changes,
        })
    } else {
        Ok(PreparedConversion {
            layout,
            expansion: None,
            text_changes,
        })
    }
}

fn run(cli: Cli, stdin: &mut dyn BufRead, out: &mut Output<'_>) -> CliResult<()> {
    let options = ReadOptions {
        oas_budget_bytes: cli.oas_budget_bytes,
        ..Default::default()
    };
    match cli.command {
        Command::Generate(args) => args.run(options, stdin, out)?,
        Command::Create {
            spec,
            output,
            regrid_factor,
        } => {
            let layout = if spec.as_os_str() == "-" {
                layouttk::generation::read_spec(&mut *stdin)?
            } else {
                layouttk::generation::read_spec(BufReader::new(File::open(spec)?))?
            };
            layouttk::write(layout.with_regrid(regrid_factor)?.as_ref(), &output)?;
            out.file(&output)?;
        }
        Command::Check {
            input,
            to,
            json,
            regrid_factor,
            expand_repetitions,
            oas_text_anchors,
        } => {
            let prepared = options
                .read(&input)
                .map_err(|e| ("input", e))
                .and_then(|layout| {
                    prepare_conversion(
                        layout,
                        to,
                        regrid_factor,
                        expand_repetitions,
                        oas_text_anchors,
                    )
                });
            if !json && !out.json {
                layouttk::check_write(&prepared.map_err(|(_, e)| e)?.layout, to)?;
            } else {
                use layouttk::conversion::{Diagnostic, Severity};
                let expansion = prepared.as_ref().ok().and_then(|p| p.expansion);
                let text_changes = prepared.as_ref().ok().and_then(|p| p.text_changes.as_ref());
                let report = prepared
                    .as_ref()
                    .map(|p| p.layout.conversion_diagnostics(to));
                let rows = report.unwrap_or_else(|(field, err)| {
                    vec![Diagnostic {
                        severity: Severity::Error,
                        cell: None,
                        element: None,
                        layer: None,
                        field: (*field).into(),
                        reason: err.to_string(),
                    }]
                });
                let can_write = rows.iter().all(|row| row.severity != Severity::Error);
                let target = match to {
                    layouttk::Format::Gdsii => "gds",
                    layouttk::Format::Oasis => "oas",
                };
                let mut data = serde_json::json!({
                    "file": input.to_string_lossy(), "target_format": target, "regrid_factor": regrid_factor,
                    "can_write": can_write, "diagnostics": rows,
                });
                if let Some(stats) = expansion {
                    data["expansion"] = serde_json::json!(stats);
                }
                if let Some(changes) = text_changes {
                    data["text_changes"] = serde_json::json!(changes);
                }
                if !can_write {
                    let message = "conversion preflight failed";
                    if out.json {
                        data["code"] = "conversion_preflight_failed".into();
                        data["message"] = message.into();
                        out.report("error", data)?;
                    } else {
                        out.data(data)?;
                    }
                    return Err(message.into());
                }
                out.data(data)?;
            }
        }
        Command::Doctor { input } => {
            let (_, report) = options.read(input)?.maintenance(false, false, false)?;
            out.report("ok", report)?;
        }
        Command::Repair {
            input,
            output,
            deduplicate,
            simplify,
        } => {
            if !deduplicate && !simplify {
                return Err("choose --deduplicate or --simplify".into());
            }
            maintenance(options, &input, output, deduplicate, simplify, None, out)?;
        }
        Command::Optimize {
            input,
            output,
            fold_cells,
        } => maintenance(options, &input, output, false, false, Some(fold_cells), out)?,
        Command::Inspect { input } => {
            let layout = options.read(input)?;
            out.data(layout.summary())?;
        }
        Command::Inventory {
            input,
            top,
            layers,
            summary,
        } => {
            let layers = layers.into_iter().collect();
            let inventory =
                file_workflows::inventory(selection(&layers, options), input, top.as_deref())?;
            if summary {
                out.report("ok", inventory.summary())?;
            } else {
                out.report("ok", inventory)?;
            }
        }
        Command::Verify {
            left,
            right,
            left_top,
            right_top,
            layers,
            limit,
            tolerance_dbu,
        } => {
            let layers: BTreeSet<_> = layers.into_iter().collect();
            let comparison = file_workflows::verify(
                selection(&layers, options),
                left,
                right,
                left_top.as_deref(),
                right_top.as_deref(),
                limit,
                tolerance_dbu,
            )?;
            let equal = comparison.geometry_equal && comparison.stored_equal;
            out.report(if equal { "equal" } else { "different" }, comparison)?;
            if !equal {
                return Err("verification found differences".into());
            }
        }
        Command::Clip {
            input,
            output,
            index,
            top,
            windows,
            layers,
            placement_limit,
            output_vertex_limit,
            tolerance_dbu,
            keep_hierarchy,
        } => {
            if output.exists() && output.canonicalize()? == input.canonicalize()? {
                return Err("choose an output distinct from the input".into());
            }
            let layers = layers.into_iter().collect();
            let options = ClipOptions {
                read: selection(&layers, options),
                placement_limit,
                output_vertex_limit,
                tolerance_dbu,
                keep_hierarchy,
            };
            let mut stats = None;
            let layout = if let Some(cache) = index {
                let index = file_workflows::ClipIndex::open(&input, &cache, options.read)?;
                let (layout, read) = index.clip(&top, &windows, options)?;
                stats = Some(serde_json::json!({
                    "file": cache.to_string_lossy(),
                    "reused": index.reused(),
                    "blocks": index.blocks(),
                    "blocks_read": read,
                }));
                layout
            } else {
                file_workflows::clip_file(input, &top, &windows, options)?
            };
            layouttk::write(&layout, &output)?;
            let rows = file_workflows::clip_window_reports(&layout, &windows, keep_hierarchy);
            let mut report = serde_json::json!({
                "file": output.to_string_lossy(), "top": top, "dbu_nm": layout.dbu_meters * 1e9,
                "dbu_meters": layout.dbu_meters,
                "output_kind": if keep_hierarchy { "hierarchical" } else { "flat_polygons" },
                "tolerance_dbu": tolerance_dbu, "windows": rows,
            });
            if let Some(stats) = stats {
                report["index"] = stats;
            }
            if keep_hierarchy {
                report["retained_cells"] =
                    serde_json::json!(layout.cells.len().saturating_sub(windows.len()));
            }
            out.report("ok", report)?;
        }
        Command::Convert {
            input,
            output,
            regrid_factor,
            expand_repetitions,
            oas_text_anchors,
        } => {
            if oas_text_anchors
                && output.exists()
                && input.canonicalize()? == output.canonicalize()?
            {
                return Err("choose a different output for lossy text conversion".into());
            }
            let layout = options.read(input)?;
            let prepared = prepare_conversion(
                layout,
                layouttk::Format::from_path(&output)?,
                regrid_factor,
                expand_repetitions,
                oas_text_anchors,
            )
            .map_err(|(_, e)| e)?;
            layouttk::write(&prepared.layout, &output)?;
            if let Some(expansion) = prepared.expansion
                && out.json
            {
                out.report(
                    "ok",
                    serde_json::json!({"file": output.to_string_lossy(), "expansion": expansion}),
                )?;
            } else if let Some(changes) = prepared.text_changes
                && out.json
            {
                out.report(
                    "ok",
                    serde_json::json!({
                        "file": output.to_string_lossy(), "text_changes": changes,
                    }),
                )?;
            } else {
                out.file(&output)?;
            }
        }
        Command::Extract {
            input,
            output,
            top,
            layers,
            regrid_factor,
        } => {
            let layers: BTreeSet<_> = layers.into_iter().collect();
            let mut layout = selection(&layers, options).read(input)?;
            if let Some(top) = top {
                layout.retain_tree(&top)?;
            }
            layouttk::write(layout.with_regrid(regrid_factor)?.as_ref(), &output)?;
            out.file(&output)?;
        }
        Command::Geometry(command) => command.run(stdin, out)?,
        Command::Boolean {
            left,
            right,
            output,
            op,
            left_top,
            right_top,
            left_layer,
            right_layer,
            output_layer,
            tolerance_dbu,
            limit,
        } => {
            if !tolerance_dbu.is_finite() || tolerance_dbu <= 0.0 || limit == 0 {
                return Err("use a positive tolerance and expansion limit".into());
            }
            let a = selection(&BTreeSet::from([left_layer]), options).read(left)?;
            let b = selection(&BTreeSet::from([right_layer]), options).read(right)?;
            if !layouttk::compatible_dbu(a.dbu_meters, b.dbu_meters) {
                return Err("input grids differ; use layouttk resample to match them".into());
            }
            let left = file_workflows::placed_rings(&a, &left_top, limit, tolerance_dbu)?;
            let right = file_workflows::placed_rings(&b, &right_top, limit, tolerance_dbu)?;
            let subject = left.get(&left_layer).map(Vec::as_slice).unwrap_or_default();
            let clip = right
                .get(&right_layer)
                .map(Vec::as_slice)
                .unwrap_or_default();
            let rings = layouttk::geometry::boolean(subject, clip, op)?;
            let polygons = layouttk::geometry::fracture(&rings, 8_190)?;
            let mut layout = layouttk::Layout::new("BOOLEAN", a.dbu_meters)?;
            let top = layout.add_cell("TOP")?;
            top.elements.extend(
                polygons
                    .into_iter()
                    .map(|points| layouttk::Element::Polygon {
                        layer: output_layer,
                        points,
                    }),
            );
            let count = top.elements.len();
            layouttk::write(&layout, &output)?;
            out.report(
                "ok",
                serde_json::json!({"file": output.to_string_lossy(), "top": "TOP", "polygons": count}),
            )?;
        }
        Command::Query(command) => command.run(options, out)?,
        Command::Edit {
            input,
            spec,
            output,
            regrid_factor,
        } => {
            edit::run(input, spec, output, regrid_factor, options, stdin, out)?;
        }
        Command::Resample {
            input,
            output,
            dbu_nm,
            rounding,
        } => {
            let rounding = match rounding {
                Rounding::Exact => layouttk::GridRounding::Exact,
                Rounding::Nearest => layouttk::GridRounding::Nearest,
            };
            let layout = options.read(input)?.resample(dbu_nm / 1e9, rounding)?;
            layouttk::write(&layout, &output)?;
            out.file(&output)?;
        }
        Command::ReinterpretDbu {
            input,
            output,
            dbu_nm,
        } => {
            let layout = options.read(input)?.reinterpret_dbu(dbu_nm / 1e9)?;
            layouttk::write(&layout, &output)?;
            out.file(&output)?;
        }
        Command::Gds(command) => command.run(options, stdin, out)?,
        Command::Raster(command) => command.run(options, stdin, out)?,
        Command::View(command) => command.run(options, out)?,
        Command::Model { command } => command.run(options, stdin, out)?,
        Command::Describe { json, command } => describe(json, &command, out)?,
        Command::Batch(args) => batch::run(args, cli.oas_budget_bytes, stdin, out.writer)?,
        Command::Skill { output } => {
            layouttk::skill::save_new(&output)?;
            out.file(&output)?;
        }
        Command::Guide { lang } => {
            let guide = match lang {
                Language::En => include_str!("../../docs/en/command-line.md"),
                Language::ZhCn => include_str!("../../docs/zh-CN/command-line.md"),
            };
            out.text(guide)?;
        }
    }
    Ok(())
}

fn parse(
    args: impl IntoIterator<Item = impl Into<OsString> + Clone>,
    budget: usize,
) -> Result<Cli, clap::Error> {
    let matches = Cli::command().try_get_matches_from(args)?;
    let mut cli = Cli::from_arg_matches(&matches)?;
    if matches.value_source("oas_budget_bytes") == Some(clap::parser::ValueSource::DefaultValue) {
        cli.oas_budget_bytes = budget;
    }
    Ok(cli)
}

fn main() -> ExitCode {
    let args: Vec<_> = std::env::args_os().collect();
    let mut stdin = io::stdin().lock();
    let mut stdout = io::stdout().lock();
    let mut out = Output {
        writer: &mut stdout,
        json: false,
        row: None,
        reported: false,
    };
    let cli = match parse(args.iter(), DEFAULT_OAS_BUDGET) {
        Ok(cli) => cli,
        Err(err) => {
            let explicit_json = args
                .iter()
                .skip(1)
                .take_while(|arg| *arg != "--")
                .enumerate()
                .any(|(index, arg)| {
                    arg == "--format=json"
                        || (arg == "--format"
                            && args.get(index + 2).is_some_and(|value| value == "json"))
                });
            if explicit_json && err.use_stderr() {
                out.json = true;
                let _ = out.error("invalid_arguments", &err.to_string());
            }
            let _ = err.print();
            return ExitCode::from(err.exit_code() as u8);
        }
    };
    out.json = cli.format.is_some();
    let structured_error = matches!(
        cli.command,
        Command::Generate(_)
            | Command::Inventory { .. }
            | Command::Verify { .. }
            | Command::Clip { .. }
            | Command::Boolean { .. }
            | Command::Geometry(_)
            | Command::Query(_)
            | Command::Edit { .. }
            | Command::Resample { .. }
            | Command::ReinterpretDbu { .. }
            | Command::Gds(_)
            | Command::Model { .. }
            | Command::Raster(_)
            | Command::View(_)
            | Command::Describe { json: true, .. }
    );
    let is_batch = matches!(cli.command, Command::Batch(_));
    match run(cli, &mut stdin, &mut out) {
        Ok(()) => ExitCode::SUCCESS,
        Err(err) => {
            if !is_batch && !out.reported && (out.json || structured_error) {
                let _ = out.error("operation_failed", &err.to_string());
            }
            eprintln!("layouttk: {err}");
            ExitCode::FAILURE
        }
    }
}
