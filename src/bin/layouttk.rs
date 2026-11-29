use clap::{Parser, Subcommand};
use layouttk::file_workflows::{self, ClipOptions, Window};
use layouttk::{DEFAULT_OAS_BUDGET, Layer, Point, ReadOptions};
use std::collections::BTreeSet;
use std::fs::File;
use std::io::{self, BufReader};
use std::path::PathBuf;
use std::process::ExitCode;

#[path = "layouttk/create.rs"]
mod create;

#[derive(Parser)]
#[command(
    version,
    about = "Create, inspect, convert and extract integer-grid GDSII and OASIS layouts"
)]
struct Cli {
    /// Budget in bytes for retained OASIS data, independent of compressed file size.
    #[arg(long, global = true, default_value_t = DEFAULT_OAS_BUDGET)]
    oas_budget_bytes: usize,
    #[command(subcommand)]
    command: Command,
}

#[derive(Subcommand)]
enum Command {
    /// Create a layout from a versioned JSON specification. Use - to read stdin.
    Create {
        #[arg(value_name = "SPEC.json|-")]
        spec: PathBuf,
        output: PathBuf,
        /// Exact integer grid refinement. 2 halves the physical DBU and doubles all coordinates.
        #[arg(long, default_value_t = 1)]
        regrid_factor: u32,
    },
    /// Print library metadata, top cells, layers and stored element counts as JSON.
    Inspect { input: PathBuf },
    /// Scan a file for cell definitions, dependencies, layer pairs and repetition counts.
    Inventory {
        input: PathBuf,
        #[arg(long)]
        top: Option<String>,
        #[arg(long = "layer", value_parser = parse_layer, value_name = "LAYER/DATATYPE")]
        layers: Vec<Layer>,
    },
    /// Verify stored records and placed layer geometry of two files on the same grid.
    Verify {
        left: PathBuf,
        right: PathBuf,
        #[arg(long)]
        left_top: Option<String>,
        #[arg(long)]
        right_top: Option<String>,
        #[arg(long = "layer", value_parser = parse_layer, value_name = "LAYER/DATATYPE")]
        layers: Vec<Layer>,
        #[arg(long, default_value_t = layouttk::hierarchy::DEFAULT_EXPANSION_LIMIT)]
        limit: usize,
        #[arg(long, default_value_t = 0.25)]
        tolerance_dbu: f64,
    },
    /// Scan a file twice and write one flat geometry cell per requested window.
    Clip {
        input: PathBuf,
        output: PathBuf,
        #[arg(long)]
        top: String,
        #[arg(long = "window", value_parser = parse_window, value_name = "X0,Y0,X1,Y1", required = true, allow_hyphen_values = true)]
        windows: Vec<Window>,
        #[arg(long = "layer", value_parser = parse_layer, value_name = "LAYER/DATATYPE")]
        layers: Vec<Layer>,
        #[arg(long, default_value_t = layouttk::hierarchy::DEFAULT_EXPANSION_LIMIT)]
        placement_limit: usize,
        #[arg(long, default_value_t = 4_000_000)]
        output_vertex_limit: usize,
        #[arg(long, default_value_t = 0.25)]
        tolerance_dbu: f64,
    },
    /// Check that a target format can encode the source, without creating an output.
    Check {
        input: PathBuf,
        #[arg(long, value_name = "gds|oas")]
        to: layouttk::Format,
        /// Print all destination constraints and metadata normalizations as JSON.
        #[arg(long)]
        json: bool,
        /// Exact integer grid refinement. 2 halves the physical DBU and doubles all coordinates.
        #[arg(long, default_value_t = 1)]
        regrid_factor: u32,
    },
    /// Read and rewrite a layout. The output suffix selects the format.
    Convert {
        input: PathBuf,
        output: PathBuf,
        #[arg(long, default_value_t = 1)]
        regrid_factor: u32,
    },
    /// Select layers during read and optionally retain one cell with its dependencies.
    Extract {
        input: PathBuf,
        output: PathBuf,
        #[arg(long)]
        top: Option<String>,
        #[arg(long = "layer", value_parser = parse_layer, value_name = "LAYER/DATATYPE")]
        layers: Vec<Layer>,
        #[arg(long, default_value_t = 1)]
        regrid_factor: u32,
    },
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

fn print_report(status: &str, data: impl serde::Serialize) -> Result<(), serde_json::Error> {
    println!(
        "{}",
        serde_json::to_string_pretty(&serde_json::json!({
            "schema_version": 1, "status": status, "report": data,
        }))?
    );
    Ok(())
}

fn report<T>(result: layouttk::Result<T>) -> layouttk::Result<T> {
    result.inspect_err(|err| {
        let _ = print_report("error", serde_json::json!({"message":err.to_string()}));
    })
}

fn run(cli: Cli) -> Result<(), Box<dyn std::error::Error>> {
    let options = ReadOptions {
        oas_budget_bytes: cli.oas_budget_bytes,
        ..Default::default()
    };
    match cli.command {
        Command::Create {
            spec,
            output,
            regrid_factor,
        } => {
            let layout = if spec.as_os_str() == "-" {
                create::read(io::stdin().lock())?
            } else {
                create::read(BufReader::new(File::open(spec)?))?
            };
            layouttk::write(layout.with_regrid(regrid_factor)?.as_ref(), output)?;
        }
        Command::Check {
            input,
            to,
            json,
            regrid_factor,
        } => {
            if !json {
                let layout = options.read(input)?;
                layouttk::check_write(layout.with_regrid(regrid_factor)?.as_ref(), to)?;
            } else {
                use layouttk::conversion::{Diagnostic, Severity};
                let report = options
                    .read(&input)
                    .map_err(|e| ("input", e))
                    .and_then(|layout| {
                        let target = layout
                            .with_regrid(regrid_factor)
                            .map_err(|e| ("regrid_factor", e))?;
                        Ok(target.conversion_diagnostics(to))
                    });
                let rows = report.unwrap_or_else(|(field, err)| {
                    vec![Diagnostic {
                        severity: Severity::Error,
                        cell: None,
                        element: None,
                        layer: None,
                        field: field.into(),
                        reason: err.to_string(),
                    }]
                });
                let can_write = rows.iter().all(|row| row.severity != Severity::Error);
                let target = match to {
                    layouttk::Format::Gdsii => "gds",
                    layouttk::Format::Oasis => "oas",
                };
                println!(
                    "{}",
                    serde_json::to_string_pretty(&serde_json::json!({
                        "file":input, "target_format":target,"regrid_factor":regrid_factor,
                        "can_write":can_write,"diagnostics":rows,
                    }))?
                );
                if !can_write {
                    return Err("conversion preflight failed".into());
                }
            }
        }
        Command::Inspect { input } => {
            let layout = options.read(input)?;
            println!("{}", serde_json::to_string_pretty(&layout.summary())?);
        }
        Command::Inventory { input, top, layers } => {
            let layers = layers.into_iter().collect();
            let inventory = report(file_workflows::inventory(
                selection(&layers, options),
                input,
                top.as_deref(),
            ))?;
            print_report("ok", inventory)?;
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
            let comparison = report(file_workflows::verify(
                selection(&layers, options),
                left,
                right,
                left_top.as_deref(),
                right_top.as_deref(),
                limit,
                tolerance_dbu,
            ))?;
            let equal = comparison.geometry_equal && comparison.stored_equal;
            print_report(if equal { "equal" } else { "different" }, comparison)?;
            if !equal {
                return Err("verification found differences".into());
            }
        }
        Command::Clip {
            input,
            output,
            top,
            windows,
            layers,
            placement_limit,
            output_vertex_limit,
            tolerance_dbu,
        } => {
            let layers = layers.into_iter().collect();
            let layout = report(file_workflows::clip_file(
                input,
                &top,
                &windows,
                ClipOptions {
                    read: selection(&layers, options),
                    placement_limit,
                    output_vertex_limit,
                    tolerance_dbu,
                },
            ))?;
            report(layouttk::write(&layout, &output))?;
            let rows: Vec<_> = windows.iter().zip(&layout.cells).map(|(window, cell)|
                serde_json::json!({"cell": cell.name, "window": window, "polygons": cell.elements.len()})
            ).collect();
            print_report(
                "ok",
                serde_json::json!({
                    "file": output, "top": top, "dbu_nm": layout.dbu_meters * 1e9,
                    "dbu_meters": layout.dbu_meters, "output_kind": "flat_polygons",
                    "tolerance_dbu": tolerance_dbu, "windows": rows,
                }),
            )?;
        }
        Command::Convert {
            input,
            output,
            regrid_factor,
        } => {
            let layout = options.read(input)?;
            layouttk::write(layout.with_regrid(regrid_factor)?.as_ref(), output)?;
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
            layouttk::write(layout.with_regrid(regrid_factor)?.as_ref(), output)?;
        }
    }
    Ok(())
}

fn main() -> ExitCode {
    match run(Cli::parse()) {
        Ok(()) => ExitCode::SUCCESS,
        Err(err) => {
            eprintln!("layouttk: {err}");
            ExitCode::FAILURE
        }
    }
}
