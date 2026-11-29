use clap::{Parser, Subcommand};
use layouttk::{DEFAULT_OAS_BUDGET, Layer, ReadOptions};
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
            let mut layout = ReadOptions {
                layers: (!layers.is_empty()).then_some(&layers),
                ..options
            }
            .read(input)?;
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
