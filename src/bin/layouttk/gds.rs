use clap::Subcommand;
use layouttk::ReadOptions;
use layouttk::gds_tools::{self, GdsIndex, GdsWriter, Timestamp};
use serde::Deserialize;
use serde_json::json;
use std::fs::{self, File};
use std::io;
use std::path::PathBuf;

use super::{CliResult, Output, read_json, write_file};

#[derive(Subcommand)]
pub(super) enum Command {
    /// Read physical user unit and database grid spacing without decoding geometry.
    #[command(
        after_help = "Example: layouttk gds units chip.gds\nreport.unit_nm is the GDSII user unit in nanometres. report.dbu_nm is the size of one integer grid step in nanometres."
    )]
    Units {
        /// GDSII file whose header will be read.
        input: PathBuf,
    },
    /// List raw cell offsets, lengths, and direct dependencies.
    #[command(
        after_help = "Example: layouttk gds index chip.gds\nRead report.cells for names, byte offsets, byte lengths and direct dependencies. Offsets start at the beginning of the input file."
    )]
    Index {
        /// GDSII file to index.
        input: PathBuf,
    },
    /// Hash GDSII content with SHA-1 after ignoring timestamps and trailing padding.
    #[command(
        after_help = "Example: layouttk gds hash chip.gds\nRead report.sha1. It compares canonical GDSII records, ignoring timestamps and final padding. For a full byte-for-byte download check, use the release SHA-256 checksum."
    )]
    Hash {
        /// GDSII file whose canonical content will be hashed.
        input: PathBuf,
    },
    /// Write the timestamp-independent byte stream used by the content hash.
    #[command(
        after_help = "Example: layouttk gds canonical chip.gds canonical.bin\nThe binary output is the input to the GDSII content hash. Use convert to write a normal layout."
    )]
    Canonical {
        /// GDSII source file.
        input: PathBuf,
        /// File to write with the canonical record bytes.
        output: PathBuf,
    },
    /// Copy original cell records directly from a GDSII file.
    #[command(
        after_help = "Example: layouttk gds raw-cell chip.gds leaf.bin --cell LEAF\nThe result holds a raw structure and its original record bytes, without referenced cell definitions. Use gds assemble to build a library."
    )]
    RawCell {
        /// GDSII source file.
        input: PathBuf,
        /// File to write with the original structure record bytes.
        output: PathBuf,
        /// Exact stored cell name.
        #[arg(long)]
        cell: String,
    },
    /// Encode a stored cell as GDSII structure records using the source layout grid.
    #[command(
        after_help = "Example: layouttk gds cell chip.oas leaf.bin --cell LEAF\nThis encodes one cell from either input format on its original grid. Use gds assemble to combine structure records into a GDSII library."
    )]
    Cell {
        /// GDSII or OASIS source layout.
        input: PathBuf,
        /// File to write with the cell's GDSII structure records.
        output: PathBuf,
        /// Exact stored cell name.
        #[arg(long)]
        cell: String,
        /// Timestamp as six integers separated by commas.
        #[arg(long, value_parser = parse_timestamp, value_name = "YEAR,MONTH,DAY,HOUR,MINUTE,SECOND")]
        timestamp: Option<Timestamp>,
    },
    /// Encode one zero-based stored element as a standalone sequence of GDSII records.
    #[command(
        after_help = "Example: layouttk gds element chip.oas first.bin --cell TOP --index 0\nUse query elements without --placed to locate the index. The output contains only the element records."
    )]
    Element {
        /// GDSII or OASIS source layout.
        input: PathBuf,
        /// File to write with the element's GDSII record bytes.
        output: PathBuf,
        /// Exact stored cell name.
        #[arg(long)]
        cell: String,
        /// Zero-based stored element index.
        #[arg(long)]
        index: usize,
    },
    /// Copy a GDSII file with replacement library and structure timestamps.
    #[command(
        after_help = "Example: layouttk gds timestamp chip.gds dated.gds --timestamp 2026,3,4,12,0,0\nUpdates the timestamp in the library header and all structures. Other bytes, including file padding, are copied. Verify the canonical content with gds hash."
    )]
    Timestamp {
        /// GDSII source file.
        input: PathBuf,
        /// GDSII copy to write with the replacement timestamps.
        output: PathBuf,
        /// Timestamp as six integers separated by commas.
        #[arg(long, value_parser = parse_timestamp, value_name = "YEAR,MONTH,DAY,HOUR,MINUTE,SECOND")]
        timestamp: Timestamp,
    },
    /// Assemble typed and raw GDSII cells into one library.
    #[command(after_help = r#"Example: layouttk gds assemble cells.json combined.gds
JSON: {"version":1,"name":"MASK","dbu_nm":1,"timestamp":[2026,1,1,0,0,0],"cells":[{"kind":"layout","file":"source.oas","cell":"TOP"},{"kind":"raw","file":"leaf.bin"}]}
Each cell source is one of:
  layout: file (GDSII or OASIS), cell, optional timestamp
  gds:    file (GDSII), cell (copy original structure bytes)
  raw:    file (standalone GDSII structure bytes)
Use the destination dbu_nm for raw structures. Grid spacing for gds and layout sources is checked.
Optional unit_nm sets the user unit, default 1000 nm. Set allow_external to true to permit missing
external cell definitions. Paths in the JSON are relative to the current directory."#)]
    Assemble {
        /// Assembly JSON. Pass - for stdin.
        #[arg(value_name = "REQUEST.json|-")]
        spec: PathBuf,
        /// GDSII library to write.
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
    pub(super) fn run(
        self,
        options: ReadOptions<'_>,
        stdin: &mut dyn io::BufRead,
        out: &mut Output<'_>,
    ) -> CliResult<()> {
        match self {
            Self::Units { input } => {
                let (unit, dbu) = gds_tools::get_gds_units(File::open(input)?)?;
                out.report("ok", json!({"unit_nm": unit * 1e9, "dbu_nm": dbu * 1e9}))?;
            }
            Self::Index { input } => {
                let index = GdsIndex::read(File::open(input)?)?;
                let cells: Vec<_> = index.cells.into_iter().map(|(name, cell)| json!({
                    "name": name, "offset": cell.offset, "length": cell.length, "dependencies": cell.dependencies,
                })).collect();
                out.report(
                    "ok",
                    json!({
                        "unit_nm": index.unit_meters * 1e9, "dbu_nm": index.dbu_meters * 1e9, "cells": cells
                    }),
                )?;
            }
            Self::Hash { input } => {
                let hash = gds_tools::gdsii_hash(File::open(input)?)?;
                out.report("ok", json!({"sha1": hash}))?;
            }
            Self::Canonical { input, output } => {
                let source = File::open(input)?;
                write_file(&output, |file| {
                    Ok(gds_tools::canonical_content(source, file)?)
                })?;
                out.file(&output)?;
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
                out.file(&output)?;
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
                out.file(&output)?;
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
                out.file(&output)?;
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
                out.file(&output)?;
            }
            Self::Assemble { spec, output } => {
                let spec: Assembly = read_json(&spec, stdin)?;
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
                out.file(&output)?;
            }
        }
        Ok(())
    }
}
