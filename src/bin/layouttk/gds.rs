use clap::Subcommand;
use layouttk::ReadOptions;
use layouttk::gds_tools::{self, GdsIndex, GdsWriter, Timestamp};
use serde::Deserialize;
use serde_json::json;
use std::fs::{self, File};
use std::io;
use std::path::PathBuf;

use super::{CliResult, print_report, read_json, write_file};

#[derive(Subcommand)]
pub(super) enum Command {
    /// Read physical user unit and database grid spacing without decoding geometry.
    Units { input: PathBuf },
    /// List raw cell offsets, lengths, and direct dependencies.
    Index { input: PathBuf },
    /// Hash GDSII content with SHA-1 after ignoring timestamps and trailing padding.
    Hash { input: PathBuf },
    /// Write the timestamp-independent byte stream used by the content hash.
    Canonical { input: PathBuf, output: PathBuf },
    /// Copy original cell records directly from a GDSII file.
    RawCell {
        input: PathBuf,
        output: PathBuf,
        #[arg(long)]
        cell: String,
    },
    /// Encode a stored cell as GDSII structure records using the source layout grid.
    Cell {
        input: PathBuf,
        output: PathBuf,
        #[arg(long)]
        cell: String,
        #[arg(long, value_parser = parse_timestamp, value_name = "YEAR,MONTH,DAY,HOUR,MINUTE,SECOND")]
        timestamp: Option<Timestamp>,
    },
    /// Encode one zero-based stored element as a standalone sequence of GDSII records.
    Element {
        input: PathBuf,
        output: PathBuf,
        #[arg(long)]
        cell: String,
        #[arg(long)]
        index: usize,
    },
    /// Copy a GDSII file with replacement library and structure timestamps.
    Timestamp {
        input: PathBuf,
        output: PathBuf,
        #[arg(long, value_parser = parse_timestamp, value_name = "YEAR,MONTH,DAY,HOUR,MINUTE,SECOND")]
        timestamp: Timestamp,
    },
    /// Assemble typed and raw GDSII cells into one library.
    #[command(
        after_help = r#"JSON: {"version":1,"name":"MASK","dbu_nm":1,"timestamp":[2026,1,1,0,0,0],"cells":[{"kind":"layout","file":"source.oas","cell":"TOP"},{"kind":"raw","file":"leaf.bin"}]}
Each raw structure must already use the destination grid. Layout sources are checked against that grid."#
    )]
    Assemble {
        #[arg(value_name = "REQUEST.json|-")]
        spec: PathBuf,
        output: PathBuf,
    },
}

fn parse_timestamp(value: &str) -> Result<Timestamp, String> {
    let invalid = || "expected six unsigned integers separated by commas".to_owned();
    value
        .split(',')
        .map(str::parse::<u16>)
        .collect::<Result<Vec<_>, _>>()
        .map_err(|_| invalid())?
        .try_into()
        .map_err(|_| invalid())
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Assembly {
    version: u32,
    name: String,
    dbu_nm: f64,
    unit_nm: Option<f64>,
    timestamp: Timestamp,
    cells: Vec<CellSource>,
    #[serde(default)]
    allow_external: bool,
}

#[derive(Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case", deny_unknown_fields)]
enum CellSource {
    Raw {
        file: PathBuf,
    },
    Gds {
        file: PathBuf,
        cell: String,
    },
    Layout {
        file: PathBuf,
        cell: String,
        timestamp: Option<Timestamp>,
    },
}

impl Command {
    pub(super) fn run(self, options: ReadOptions<'_>) -> CliResult<()> {
        match self {
            Self::Units { input } => {
                let (unit, dbu) = gds_tools::get_gds_units(File::open(input)?)?;
                print_report("ok", json!({"unit_nm": unit * 1e9, "dbu_nm": dbu * 1e9}))?;
            }
            Self::Index { input } => {
                let index = GdsIndex::read(File::open(input)?)?;
                let cells: Vec<_> = index.cells.into_iter().map(|(name, cell)| json!({
                    "name": name, "offset": cell.offset, "length": cell.length, "dependencies": cell.dependencies,
                })).collect();
                print_report(
                    "ok",
                    json!({
                        "unit_nm": index.unit_meters * 1e9, "dbu_nm": index.dbu_meters * 1e9, "cells": cells
                    }),
                )?;
            }
            Self::Hash { input } => {
                let hash = gds_tools::gdsii_hash(File::open(input)?)?;
                print_report("ok", json!({"sha1": hash}))?;
            }
            Self::Canonical { input, output } => {
                let source = File::open(input)?;
                write_file(&output, |file| {
                    Ok(gds_tools::canonical_content(source, file)?)
                })?;
            }
            Self::RawCell {
                input,
                output,
                cell,
            } => {
                let mut source = File::open(input)?;
                let index = GdsIndex::read(&mut source)?;
                let record = index
                    .cells
                    .get(&cell)
                    .ok_or_else(|| format!("unknown cell {cell:?}"))?;
                write_file(&output, |file| Ok(record.copy_to(&mut source, file)?))?;
            }
            Self::Cell {
                input,
                output,
                cell,
                timestamp,
            } => {
                let layout = options.read_fragment(File::open(input)?, true)?;
                let bytes = gds_tools::cell_bytes(&layout, &cell, timestamp)?;
                write_file(&output, |file| Ok(io::Write::write_all(file, &bytes)?))?;
            }
            Self::Element {
                input,
                output,
                cell,
                index,
            } => {
                let layout = options.read_fragment(File::open(input)?, true)?;
                let bytes = gds_tools::element_bytes(&layout, &cell, index)?;
                write_file(&output, |file| Ok(io::Write::write_all(file, &bytes)?))?;
            }
            Self::Timestamp {
                input,
                output,
                timestamp,
            } => {
                let source = File::open(input)?;
                write_file(&output, |file| {
                    Ok(gds_tools::rewrite_timestamps(source, file, timestamp)?)
                })?;
            }
            Self::Assemble { spec, output } => {
                let spec: Assembly = read_json(&spec)?;
                if spec.version != 1 {
                    return Err("GDSII assembly expects version 1".into());
                }
                let dbu = spec.dbu_nm / 1e9;
                write_file(&output, |file| {
                    let mut writer = GdsWriter::new(
                        file,
                        &spec.name,
                        spec.unit_nm.unwrap_or(1_000.0) / 1e9,
                        dbu,
                        spec.timestamp,
                    )?
                    .allow_external_references(spec.allow_external);
                    for cell in spec.cells {
                        match cell {
                            CellSource::Raw { file } => writer.write_raw_cell(&fs::read(file)?)?,
                            CellSource::Gds { file, cell } => {
                                let mut source = File::open(file)?;
                                let index = GdsIndex::read(&mut source)?;
                                if index.dbu_meters != dbu {
                                    return Err("raw GDSII cell and output grids differ".into());
                                }
                                let range = index
                                    .cells
                                    .get(&cell)
                                    .ok_or_else(|| format!("unknown cell {cell:?}"))?;
                                let mut bytes = Vec::new();
                                range.copy_to(&mut source, &mut bytes)?;
                                writer.write_raw_cell(&bytes)?;
                            }
                            CellSource::Layout {
                                file,
                                cell,
                                timestamp,
                            } => {
                                let layout = options.read_fragment(File::open(file)?, true)?;
                                writer.write_layout_cell(&layout, &cell, timestamp)?;
                            }
                        }
                    }
                    writer.finish()?;
                    Ok(())
                })?;
            }
        }
        Ok(())
    }
}
