//! Shared top-down pixel grid for JSON masks and local image files.
use crate::{Element, Error, Layer, Point, Result};
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;
use std::io::Cursor;
use zune_jpeg::{
    JpegDecoder,
    zune_core::{bytestream::ZCursor, colorspace::ColorSpace, options::DecoderOptions},
};

pub const MAX_SIDE: usize = 65_536;
pub const MAX_PIXELS: usize = 16_777_216;
pub const MAX_IMAGE_BYTES: usize = 32 * 1024 * 1024;
pub const MAX_RECTANGLES: usize = 262_144;

/// Row zero is the top edge. The entire grid, including empty margins,
/// starts at the lower-left origin in local cell DBU.
pub struct MaskGrid {
    pub columns: usize,
    pub rows: usize,
    pub origin: Point,
    pub pixel_size: u64,
}

impl MaskGrid {
    fn check_dimensions(columns: usize, rows: usize) -> Result<()> {
        if columns == 0
            || rows == 0
            || columns > MAX_SIDE
            || rows > MAX_SIDE
            || columns.checked_mul(rows).is_none_or(|n| n > MAX_PIXELS)
        {
            return Err(Error::invalid(format!(
                "image dimensions must be in 1..={MAX_SIDE} and total at most {MAX_PIXELS} pixels"
            )));
        }
        Ok(())
    }

    /// Merge equal horizontal runs in adjacent rows, without constructing
    /// individual pixel polygons. Call filled(row, column) once per pixel.
    pub fn rectangles(
        &self,
        layer: Layer,
        limit: usize,
        mut filled: impl FnMut(usize, usize) -> bool,
    ) -> Result<Vec<Element>> {
        let Self {
            columns,
            rows,
            origin,
            pixel_size,
        } = *self;
        Self::check_dimensions(columns, rows)?;
        if pixel_size == 0 {
            return Err(Error::invalid("pixel_size must be positive"));
        }
        let offset = |base: i64, n: usize| {
            i64::try_from(i128::from(base) + n as i128 * i128::from(pixel_size))
                .map_err(|_| Error::invalid("image grid exceeds signed 64-bit DBU"))
        };
        offset(origin.x, columns)?;
        offset(origin.y, rows)?;
        let point = |column, row| -> Result<Point> {
            Ok(Point {
                x: offset(origin.x, column)?,
                y: offset(origin.y, rows - row)?,
            })
        };
        let mut elements = Vec::new();
        let mut active = BTreeMap::new();
        for row in 0..=rows {
            let mut runs = BTreeMap::new();
            if row < rows {
                let mut left = None;
                for col in 0..=columns {
                    if col < columns && filled(row, col) {
                        left.get_or_insert(col);
                    } else if let Some(start) = left.take() {
                        runs.insert((start, col), active.remove(&(start, col)).unwrap_or(row));
                    }
                }
            }
            for ((left, right), top) in active {
                if elements.len() >= limit {
                    return Err(Error::invalid(format!(
                        "image exceeds rectangle limit {limit}"
                    )));
                }
                elements.push(Element::Polygon {
                    layer,
                    points: crate::geometry::rectangle(point(left, row)?, point(right, top)?)?,
                });
            }
            active = runs;
        }
        Ok(elements)
    }
}

#[derive(Clone, Copy, Deserialize, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum Channel {
    Luma,
    Red,
    Green,
    Blue,
    Alpha,
}

#[derive(Clone, Copy, Deserialize, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum Foreground {
    Light,
    Dark,
}

#[derive(Clone, Copy, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct ImageSpec {
    pub layer: [u32; 2],
    pub origin: [i64; 2],
    pub pixel_size: u64,
    pub channel: Channel,
    pub threshold: u8,
    pub foreground: Foreground,
}

#[derive(Serialize)]
pub struct ImageReport {
    pub cell: String,
    #[serde(flatten)]
    pub options: ImageSpec,
    pub columns: usize,
    pub rows: usize,
    pub filled_pixels: usize,
    pub rectangles: usize,
    pub sha256: String,
}

// Keep the decoder's native channel count. Expanding the entire image to
// RGBA would require up to another 64 MiB before the first mask run.
struct Pixels {
    columns: usize,
    rows: usize,
    channels: usize,
    samples: Vec<u8>,
}

impl Pixels {
    fn rgba(&self, row: usize, col: usize) -> [u8; 4] {
        let first = (row * self.columns + col) * self.channels;
        match self.samples[first..first + self.channels] {
            [l] => [l, l, l, 255],
            [l, a] => [l, l, l, a],
            [r, g, b] => [r, g, b, 255],
            [r, g, b, a] => [r, g, b, a],
            _ => unreachable!("checked channel count"),
        }
    }
}

fn decode_error(err: impl std::fmt::Display) -> Error {
    Error::invalid(format!("image decoding failed: {err}"))
}

fn decode(bytes: &[u8]) -> Result<Pixels> {
    let image = if bytes.starts_with(b"\x89PNG\r\n\x1a\n") {
        let limits = png::Limits {
            bytes: 128 * 1024 * 1024,
        };
        let mut decoder = png::Decoder::new_with_limits(Cursor::new(bytes), limits);
        decoder.set_ignore_text_chunk(true);
        decoder.set_ignore_iccp_chunk(true);
        // Expand palettes, tRNS and low bit depths. Keep 16-bit samples until
        // rounding, as stripping the low byte can move a threshold boundary.
        decoder.set_transformations(png::Transformations::EXPAND);
        let mut reader = decoder.read_info().map_err(decode_error)?;
        let columns = reader.info().width as usize;
        let rows = reader.info().height as usize;
        MaskGrid::check_dimensions(columns, rows)?;
        if reader.info().animation_control.is_some() {
            return Err(Error::invalid("use a single-frame PNG"));
        }
        let size = reader
            .output_buffer_size()
            .filter(|&size| size <= MAX_PIXELS * 8)
            .ok_or_else(|| Error::invalid("PNG image buffer too large"))?;
        let mut samples = vec![0; size];
        let frame = reader.next_frame(&mut samples).map_err(decode_error)?;
        samples.truncate(frame.buffer_size());
        if frame.bit_depth == png::BitDepth::Sixteen {
            for i in 0..samples.len() / 2 {
                let value = u16::from_be_bytes([samples[2 * i], samples[2 * i + 1]]);
                samples[i] = ((u32::from(value) + 128) / 257) as u8;
            }
            samples.truncate(samples.len() / 2);
        }
        Pixels {
            columns,
            rows,
            channels: frame.color_type.samples(),
            samples,
        }
    } else if bytes.starts_with(&[0xff, 0xd8, 0xff]) {
        let options = DecoderOptions::default()
            .set_max_width(MAX_SIDE)
            .set_max_height(MAX_SIDE)
            .set_strict_mode(false);
        let mut decoder = JpegDecoder::new_with_options(ZCursor::new(bytes), options);
        decoder.decode_headers().map_err(decode_error)?;
        let (columns, rows) = decoder
            .dimensions()
            .ok_or_else(|| Error::invalid("missing JPEG image dimensions"))?;
        MaskGrid::check_dimensions(columns, rows)?;
        let color = match decoder.input_colorspace() {
            Some(c @ (ColorSpace::Luma | ColorSpace::LumaA | ColorSpace::RGBA)) => c,
            _ => ColorSpace::RGB,
        };
        decoder.set_options(options.jpeg_set_out_colorspace(color));
        let samples = decoder.decode().map_err(decode_error)?;
        Pixels {
            columns,
            rows,
            channels: color.num_components(),
            samples,
        }
    } else {
        return Err(Error::invalid("expected PNG or JPEG bytes"));
    };
    if !(1..=4).contains(&image.channels)
        || image.samples.len() != image.columns * image.rows * image.channels
    {
        return Err(Error::invalid("unexpected decoded image size"));
    }
    Ok(image)
}

impl ImageSpec {
    fn filled(&self, [r, g, b, a]: [u8; 4]) -> bool {
        let value = match self.channel {
            Channel::Alpha => a,
            _ if a == 0 => return false,
            Channel::Luma => {
                ((299 * u32::from(r) + 587 * u32::from(g) + 114 * u32::from(b) + 500) / 1000) as u8
            }
            Channel::Red => r,
            Channel::Green => g,
            Channel::Blue => b,
        };
        match self.foreground {
            Foreground::Light => value >= self.threshold,
            Foreground::Dark => value < self.threshold,
        }
    }

    pub(super) fn convert(
        &self,
        bytes: &[u8],
        cell: &str,
        limit: usize,
    ) -> Result<(Vec<Element>, ImageReport)> {
        let image = decode(bytes)?;
        if matches!(self.channel, Channel::Alpha) && !matches!(image.channels, 2 | 4) {
            return Err(Error::invalid("the input has no alpha channel"));
        }
        let grid = MaskGrid {
            columns: image.columns,
            rows: image.rows,
            origin: Point {
                x: self.origin[0],
                y: self.origin[1],
            },
            pixel_size: self.pixel_size,
        };
        let mut filled_pixels = 0;
        let layer = Layer {
            number: self.layer[0],
            datatype: self.layer[1],
        };
        let rectangles = grid.rectangles(layer, limit.min(MAX_RECTANGLES), |row, col| {
            let fill = self.filled(image.rgba(row, col));
            filled_pixels += usize::from(fill);
            fill
        })?;
        if rectangles.is_empty() {
            return Err(Error::invalid(
                "the image selected no pixels; check channel, foreground and threshold",
            ));
        }
        let report = ImageReport {
            cell: cell.into(),
            options: *self,
            columns: grid.columns,
            rows: grid.rows,
            filled_pixels,
            rectangles: rectangles.len(),
            sha256: super::digest(bytes),
        };
        Ok((rectangles, report))
    }
}
