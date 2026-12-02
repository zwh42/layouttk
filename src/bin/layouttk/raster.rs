use clap::{Args, Subcommand};
use flate2::{Compression, Crc, write::ZlibEncoder};
use layouttk::file_workflows::Window;
use layouttk::hierarchy::{DEFAULT_EXPANSION_LIMIT, element_outline};
use layouttk::{Element, Layer, Layout, Point, ReadOptions};
use num_bigint::BigInt;
use num_integer::Integer;
use num_traits::{Signed, ToPrimitive};
use serde::Deserialize;
use std::collections::{BTreeMap, BTreeSet};
use std::io::Write;
use std::path::PathBuf;

use super::{
    CliResult, Output, geometry::Coord, parse_layer, parse_window, read_json, selection, write_file,
};

const MAX_SIDE: usize = 65_536;
const MAX_PIXELS: usize = 16_777_216;
const MAX_CROSSINGS: usize = 16_777_216;

#[derive(Subcommand)]
pub(super) enum Command {
    /// Add filled pixels from a JSON mask, creating a layout if no --input is supplied.
    #[command(
        after_help = r#"Example: layouttk raster add-mask mask.json mask.oas --cell TOP --layer 7/0
JSON: {"pixels":[[1,0,1],[0,1,0]],"dbu_nm":1,"pixel_size":4,"origin":[0,0]}
Save the JSON in mask.json or pass - for stdin. Rows must have the same length. Zero and false are empty.
Row 0 is the top row. origin is the lower-left corner in cell DBU (default [0,0]).
pixel_size is one pixel's side in integer DBU (default 1). Supply dbu_nm for a new layout.
With --input, the target cell must already exist and any supplied dbu_nm must match its grid."#
    )]
    AddMask {
        /// JSON mask. Pass - to read it from stdin.
        #[arg(value_name = "MASK.json|-")]
        spec: PathBuf,
        /// Layout to write. Use a .gds or .oas suffix.
        output: PathBuf,
        /// Existing layout to add pixels to. Omit to create a new file.
        #[arg(long)]
        input: Option<PathBuf>,
        /// Target cell name.
        #[arg(long)]
        cell: String,
        /// Output shape layer/datatype pair.
        #[arg(long, value_parser = parse_layer, value_name = "LAYER/DATATYPE")]
        layer: Layer,
    },
    /// Sample placed material as a JSON image of true and false pixels.
    #[command(
        after_help = "Example: layouttk raster to-mask chip.oas --cell TOP --layer 7/0 --window=0,0,100,40 --pixel-size 5\nRead report.pixels, report.dbu_nm and report.pixel_size. Pixels are sampled at their centers. Row 0 is the top row. Both window dimensions must be multiples of the pixel size."
    )]
    ToMask(Sample),
    /// Write the sampled window as a grayscale PNG with filled pixels white.
    #[command(
        after_help = "Example: layouttk raster png chip.oas roi.png --cell TOP --layer 7/0 --window=0,0,100,40 --pixel-size 5\nThis example writes a 20 by 8 pixel PNG. It samples pixel centers on the layout grid. Row 0 is the top row. Filled material is white, and empty pixels are black."
    )]
    Png {
        #[command(flatten)]
        sample: Sample,
        /// PNG destination. Open this file in an image viewer.
        output: PathBuf,
    },
}

#[derive(Args)]
pub(super) struct Sample {
    /// GDSII or OASIS source layout.
    input: PathBuf,
    /// Cell whose coordinates define the sampling window.
    #[arg(long)]
    cell: String,
    /// Shape layer/datatype pair to sample.
    #[arg(long, value_parser = parse_layer, value_name = "LAYER/DATATYPE")]
    layer: Layer,
    /// Lower-left and upper-right corners in integer DBU of the selected cell.
    #[arg(long, value_parser = parse_window, value_name = "X0,Y0,X1,Y1", allow_hyphen_values = true)]
    window: Window,
    /// Side of each square pixel in DBU. Must divide both dimensions of the window.
    #[arg(long, default_value_t = 1)]
    pixel_size: u64,
    /// Outline tolerance for paths and circles in DBU.
    #[arg(long, default_value_t = 0.25)]
    tolerance_dbu: f64,
    /// Maximum expanded placements and records to sample.
    #[arg(long, default_value_t = DEFAULT_EXPANSION_LIMIT)]
    limit: usize,
}

#[derive(Deserialize)]
#[serde(untagged)]
enum Pixel {
    Bool(bool),
    Signed(i64),
    Unsigned(u64),
}

impl Pixel {
    fn filled(&self) -> bool {
        match self {
            Self::Bool(value) => *value,
            Self::Signed(value) => *value != 0,
            Self::Unsigned(value) => *value != 0,
        }
    }
}

fn default_pitch() -> u64 {
    1
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Mask {
    pixels: Vec<Vec<Pixel>>,
    dbu_nm: Option<f64>,
    #[serde(default)]
    origin: Coord,
    #[serde(default = "default_pitch")]
    pixel_size: u64,
}

fn dimensions(width: i128, height: i128, pitch: u64) -> CliResult<(usize, usize)> {
    let step = i128::from(pitch);
    if step == 0 || width % step != 0 || height % step != 0 {
        return Err("pixel size must be positive and divide both window dimensions".into());
    }
    let columns = usize::try_from(width / step)?;
    let rows = usize::try_from(height / step)?;
    if rows == 0
        || columns == 0
        || rows > MAX_SIDE
        || columns > MAX_SIDE
        || rows.checked_mul(columns).is_none_or(|n| n > MAX_PIXELS)
    {
        return Err(format!(
            "image dimensions must be in 1..={MAX_SIDE} and total at most {MAX_PIXELS} pixels"
        )
        .into());
    }
    Ok((columns, rows))
}

fn add_mask(mut layout: Layout, cell: &str, layer: Layer, mask: Mask) -> CliResult<Layout> {
    let rows = mask.pixels.len();
    let cols = mask.pixels.first().map_or(0, |row| row.len());
    dimensions(cols as i128, rows as i128, 1)?;
    if mask.pixel_size == 0 || mask.pixels.iter().any(|row| row.len() != cols) {
        return Err("use a positive pixel size and a rectangular matrix".into());
    }
    let cell = layout
        .cells
        .iter_mut()
        .find(|c| c.name == cell)
        .ok_or_else(|| format!("unknown cell {cell:?}"))?;
    let pitch = i128::from(mask.pixel_size);
    let x = |column: usize| i64::try_from(i128::from(mask.origin.0.x) + column as i128 * pitch);
    let y = |row: usize| i64::try_from(i128::from(mask.origin.0.y) + (rows - row) as i128 * pitch);
    x(cols)?;
    y(0)?;

    let mut active = BTreeMap::<(usize, usize), usize>::new();
    for row in 0..=rows {
        let mut runs = BTreeMap::new();
        if let Some(pixels) = mask.pixels.get(row) {
            let mut left = None;
            let filled = pixels.iter().map(Pixel::filled).chain([false]);
            for (col, filled) in filled.enumerate() {
                if filled {
                    left.get_or_insert(col);
                } else if let Some(start) = left.take() {
                    runs.insert((start, col), active.remove(&(start, col)).unwrap_or(row));
                }
            }
        }
        for ((left, right), top) in active {
            let lo = Point {
                x: x(left)?,
                y: y(row)?,
            };
            let hi = Point {
                x: x(right)?,
                y: y(top)?,
            };
            cell.elements.push(Element::Polygon {
                layer,
                points: layouttk::geometry::rectangle(lo, hi)?,
            });
        }
        active = runs;
    }
    Ok(layout)
}

fn crossing_column(base: i128, dy: i128, left: i128, dx: i128, step: i128, cols: usize) -> usize {
    if let Some(sum) = base
        .checked_mul(dy)
        .and_then(|a| left.checked_mul(dx).and_then(|b| a.checked_add(b)))
        && let Some(denominator) = step.checked_mul(dy)
    {
        return Integer::div_ceil(&sum, &denominator).clamp(0, cols as i128) as usize;
    }
    let num = BigInt::from(base) * dy + BigInt::from(left) * dx;
    if num.is_negative() {
        return 0;
    }
    let column = num.div_ceil(&(BigInt::from(step) * dy));
    column.to_usize().unwrap_or(cols).min(cols)
}

fn paint(
    image: &mut [Vec<bool>],
    ring: &[Point],
    origin: Point,
    pitch: u64,
    budget: &mut usize,
) -> CliResult<()> {
    let rows = image.len();
    let cols = image[0].len();
    let pitch = i128::from(pitch);
    let step = 2 * pitch;
    let mut events = BTreeMap::<usize, Vec<(usize, i64)>>::new();
    for (&a, &b) in ring.iter().zip(ring.iter().cycle().skip(1)) {
        if a.y == b.y {
            continue;
        }
        let (a, b, winding) = if a.y < b.y { (a, b, 1) } else { (b, a, -1) };
        let low = 2 * (i128::from(a.y) - i128::from(origin.y)) - pitch;
        let high = 2 * (i128::from(b.y) - i128::from(origin.y)) - pitch;
        let base = 2 * (i128::from(a.x) - i128::from(origin.x)) - pitch;
        let dx = i128::from(b.x) - i128::from(a.x);
        let dy = i128::from(b.y) - i128::from(a.y);
        let start = Integer::div_ceil(&low, &step).clamp(0, rows as i128) as usize;
        let end = Integer::div_ceil(&high, &step).clamp(0, rows as i128) as usize;
        *budget = budget
            .checked_sub(end - start)
            .ok_or("raster scanline crossing budget exceeded")?;
        for row in start..end {
            let column = crossing_column(base, dy, row as i128 * step - low, dx, step, cols);
            events.entry(row).or_default().push((column, winding));
        }
    }
    for (row, mut crossings) in events {
        crossings.sort_unstable();
        let mut winding = 0;
        let mut left = 0;
        for (right, delta) in crossings {
            if winding != 0 && left < right {
                image[rows - 1 - row][left..right].fill(true);
            }
            winding += delta;
            left = right;
        }
    }
    Ok(())
}

fn sample_mask(spec: &Sample, options: ReadOptions<'_>) -> CliResult<(Vec<Vec<bool>>, f64)> {
    if spec.limit == 0 || !spec.tolerance_dbu.is_finite() || spec.tolerance_dbu <= 0.0 {
        return Err("use a positive tolerance and expansion limit".into());
    }
    let (lo, hi) = spec.window.corners();
    let (cols, rows) = dimensions(
        i128::from(hi.x) - i128::from(lo.x),
        i128::from(hi.y) - i128::from(lo.y),
        spec.pixel_size,
    )?;
    let layers = BTreeSet::from([spec.layer]);
    let layout = selection(&layers, options).read(&spec.input)?;
    let mut mask = vec![vec![false; cols]; rows];
    let mut budget = MAX_CROSSINGS;
    for element in
        layout.placed_in_windows(&spec.cell, &[spec.window], Some(&layers), spec.limit)?
    {
        let ring = element_outline(&element, spec.tolerance_dbu)?;
        if ring.len() >= 3 {
            let (mut min_x, mut min_y, mut max_x, mut max_y) =
                (ring[0].x, ring[0].y, ring[0].x, ring[0].y);
            for p in &ring[1..] {
                min_x = min_x.min(p.x);
                min_y = min_y.min(p.y);
                max_x = max_x.max(p.x);
                max_y = max_y.max(p.y);
            }
            if max_x <= lo.x || min_x >= hi.x || max_y <= lo.y || min_y >= hi.y {
                continue;
            }
            paint(&mut mask, &ring, lo, spec.pixel_size, &mut budget)?;
        }
    }
    Ok((mask, layout.dbu_meters * 1e9))
}

fn write_png(mask: &[Vec<bool>], out: &mut impl Write) -> CliResult<()> {
    fn chunk(out: &mut impl Write, name: &[u8; 4], data: &[u8]) -> CliResult<()> {
        out.write_all(&u32::try_from(data.len())?.to_be_bytes())?;
        out.write_all(name)?;
        out.write_all(data)?;
        let mut crc = Crc::new();
        crc.update(name);
        crc.update(data);
        out.write_all(&crc.sum().to_be_bytes())?;
        Ok(())
    }

    out.write_all(b"\x89PNG\r\n\x1a\n")?;
    let mut header = [0; 13];
    header[..4].copy_from_slice(&u32::try_from(mask[0].len())?.to_be_bytes());
    header[4..8].copy_from_slice(&u32::try_from(mask.len())?.to_be_bytes());
    header[8] = 8;
    chunk(out, b"IHDR", &header)?;
    let mut compressed = ZlibEncoder::new(Vec::new(), Compression::default());
    let mut row = vec![0; mask[0].len() + 1];
    for pixels in mask {
        for (value, pixel) in row[1..].iter_mut().zip(pixels) {
            *value = if *pixel { 255 } else { 0 };
        }
        compressed.write_all(&row)?;
    }
    chunk(out, b"IDAT", &compressed.finish()?)?;
    chunk(out, b"IEND", &[])
}

impl Command {
    pub(super) fn run(
        self,
        options: ReadOptions<'_>,
        stdin: &mut dyn std::io::BufRead,
        out: &mut Output<'_>,
    ) -> CliResult<()> {
        match self {
            Self::AddMask {
                spec,
                output,
                input,
                cell,
                layer,
            } => {
                let mask: Mask = read_json(&spec, stdin)?;
                let layout = if let Some(input) = input {
                    let layout = options.read(input)?;
                    if mask
                        .dbu_nm
                        .is_some_and(|dbu| !layouttk::compatible_dbu(dbu / 1e9, layout.dbu_meters))
                    {
                        return Err("mask dbu_nm and layout grid differ".into());
                    }
                    layout
                } else {
                    let mut layout = Layout::new(
                        "MASK",
                        mask.dbu_nm.ok_or("a new layout needs dbu_nm")? / 1e9,
                    )?;
                    layout.add_cell(&cell)?;
                    layout
                };
                let layout = add_mask(layout, &cell, layer, mask)?;
                layouttk::write(&layout, &output)?;
                out.file(&output)?;
            }
            Self::ToMask(spec) => {
                let (pixels, dbu_nm) = sample_mask(&spec, options)?;
                #[derive(serde::Serialize)]
                struct MaskReport {
                    pixels: Vec<Vec<bool>>,
                    dbu_nm: f64,
                    window: Window,
                    pixel_size: u64,
                }
                out.report(
                    "ok",
                    MaskReport {
                        pixels,
                        dbu_nm,
                        window: spec.window,
                        pixel_size: spec.pixel_size,
                    },
                )?;
            }
            Self::Png { sample, output } => {
                let (pixels, _) = sample_mask(&sample, options)?;
                write_file(&output, |file| write_png(&pixels, file))?;
                out.file(&output)?;
            }
        }
        Ok(())
    }
}
