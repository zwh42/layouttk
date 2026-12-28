//! Navigate geometry in a KLayout [report database](https://www.klayout.de/rdb_format.html).
//! Only cell-local review windows are returned. This does not evaluate rules,
//! change visited flags, expand placements or attest to a layout revision.

use crate::{Error, Layout, Result};
use num_bigint::BigInt;
use num_integer::Integer;
use num_traits::{ToPrimitive, Zero};
use roxmltree::{Document, Node, ParsingOptions};
use serde::Serialize;
use std::collections::BTreeSet;
use std::io::Read;
use std::path::Path;

/// Resource limits for a UTF-8 XML marker report and one page of locations.
pub const MAX_BYTES: usize = 8 * 1024 * 1024;
pub const MAX_RESULTS: usize = 512;

#[derive(Debug, Serialize)]
pub struct MarkerLocation {
    /// One-based item number in the original report, including skipped items.
    pub item: usize,
    pub cell: String,
    /// KLayout category path, including any quotes used by the file.
    pub category: String,
    pub description: String,
    /// Conservative cell-local lower and upper corners, rounded outward in DBU.
    pub bounds: [i64; 4],
    /// A nonempty padded window suitable for rendering a point or a line.
    pub window: [i64; 4],
}

#[derive(Debug, Serialize)]
pub struct MarkerReport {
    pub top_cell: Option<String>,
    pub items: usize,
    pub located: usize,
    /// Includes global items and messages with no supported geometry.
    pub unlocated: usize,
    /// Items referring to a cell that could not be resolved by exact name.
    pub unmatched_cells: usize,
    /// Values with an unsupported format. Such items are skipped in full.
    pub unsupported_values: usize,
    /// Zero-based offset among locatable items, or None after the last page.
    pub next_offset: Option<usize>,
    pub locations: Vec<MarkerLocation>,
}

struct Grid {
    coefficient: BigInt,
    exponent: i32,
}

impl Grid {
    fn new(layout: &Layout) -> Result<Self> {
        if let Some(pm) = layout.dbu_picometres() {
            return Ok(Self {
                coefficient: pm.into(),
                exponent: -6,
            });
        }
        let (n, e) = crate::resample::decimal(layout.dbu_meters)?;
        Ok(Self {
            coefficient: n.into(),
            exponent: e + 6,
        })
    }

    // Divide decimal micrometres by the grid without a float intermediary.
    fn interval(&self, token: &str) -> Result<(i64, i64)> {
        let bad = || Error::invalid("invalid .lyrdb coordinate");
        let token = token.trim();
        if token.len() > 64 {
            return Err(bad());
        }
        let (number, exponent) = if let Some((v, e)) = token.split_once(['E', 'e']) {
            let e: i32 = e.parse().map_err(|_| bad())?;
            if !(-80..=80).contains(&e) {
                return Err(bad());
            }
            (v, e)
        } else {
            (token, 0)
        };
        let sign = number.starts_with('-');
        let number = number.strip_prefix(['-', '+']).unwrap_or(number);
        let (whole, frac) = number.split_once('.').unwrap_or((number, ""));
        let digits = [whole, frac].concat();
        if digits.is_empty() || !digits.bytes().all(|b| b.is_ascii_digit()) {
            return Err(bad());
        }
        let mut n = digits.parse::<BigInt>().map_err(|_| bad())?;
        if sign {
            n = -n;
        }
        let mut d = self.coefficient.clone();
        let shift = exponent - frac.len() as i32 - self.exponent;
        if shift > 0 {
            n *= BigInt::from(10_u32).pow(shift as u32);
        } else if shift < 0 {
            d *= BigInt::from(10_u32).pow(shift.unsigned_abs());
        }
        let overflow = || Error::invalid(".lyrdb coordinate exceeds signed DBU range");
        let (lower, rem) = n.div_mod_floor(&d);
        let lo = lower.to_i64().ok_or_else(overflow)?;
        let hi = lo
            .checked_add(i64::from(!rem.is_zero()))
            .ok_or_else(overflow)?;
        Ok((lo, hi))
    }
}

#[derive(Default)]
struct Area(Option<[i64; 4]>);

impl Area {
    fn include(&mut self, grid: &Grid, s: &str, min: usize, max: usize) -> Result<()> {
        let mut count = 0;
        for point in s.split(';') {
            let (x, y) = point.split_once(',').ok_or_else(bad_geometry)?;
            let (l, r) = grid.interval(x)?;
            let (b, t) = grid.interval(y)?;
            self.0 = Some(match self.0 {
                Some([x0, y0, x1, y1]) => [l.min(x0), b.min(y0), r.max(x1), t.max(y1)],
                None => [l, b, r, t],
            });
            count += 1;
        }
        if !(min..=max).contains(&count) {
            return Err(bad_geometry());
        }
        Ok(())
    }

    fn add(&mut self, grid: &Grid, value: &str) -> Result<bool> {
        let Some((kind, body)) = value.trim().split_once(':') else {
            return Ok(false);
        };
        fn inner(s: &str) -> Result<&str> {
            s.trim()
                .strip_prefix('(')
                .and_then(|v| v.strip_suffix(')'))
                .ok_or_else(bad_geometry)
        }
        match kind {
            "text" | "float" | "string" => (),
            "edge" | "box" => self.include(grid, inner(body)?, 2, 2)?,
            "polygon" => {
                for ring in inner(body)?.split('/') {
                    self.include(grid, ring, 3, usize::MAX)?;
                }
            }
            "edge-pair" => {
                let (a, b) = body.split_once('/').ok_or_else(bad_geometry)?;
                self.include(grid, inner(a)?, 2, 2)?;
                self.include(grid, inner(b)?, 2, 2)?;
            }
            _ => return Ok(false),
        }
        Ok(true)
    }
}

fn bad_geometry() -> Error {
    Error::invalid("invalid geometry in .lyrdb value")
}

fn padded([l, b, r, t]: [i64; 4]) -> [i64; 4] {
    let pad = (l.abs_diff(r).max(b.abs_diff(t)) / 8).max(1) as i64;
    [
        l.saturating_sub(pad),
        b.saturating_sub(pad),
        r.saturating_add(pad),
        t.saturating_add(pad),
    ]
}

fn field<'a>(row: Node<'a, '_>, key: &str) -> &'a str {
    row.children()
        .find(|c| c.has_tag_name(key))
        .and_then(|c| c.text())
        .unwrap_or("")
}

impl Layout {
    /// Read a regular local marker file, bounded to 8 MiB.
    pub fn review_markers(
        &self,
        path: impl AsRef<Path>,
        offset: usize,
        limit: usize,
    ) -> Result<MarkerReport> {
        let path = path.as_ref();
        if !path.is_file() {
            return Err(Error::invalid("expected a regular .lyrdb file"));
        }
        let mut bytes = Vec::new();
        std::fs::File::open(path)?
            .take(MAX_BYTES as u64 + 1)
            .read_to_end(&mut bytes)?;
        self.review_marker_bytes(&bytes, offset, limit)
    }

    /// Review a page of cell-local boxes, edges, edge pairs and polygons.
    /// Quantize bounds outward. Never infer an instance path or consume images.
    pub fn review_marker_bytes(
        &self,
        bytes: &[u8],
        offset: usize,
        limit: usize,
    ) -> Result<MarkerReport> {
        if bytes.len() > MAX_BYTES {
            return Err(Error::invalid(".lyrdb exceeds 8 MiB"));
        }
        if !(1..=MAX_RESULTS).contains(&limit) {
            return Err(Error::invalid("marker limit must be 1..512"));
        }
        let input =
            std::str::from_utf8(bytes).map_err(|_| Error::invalid("expected UTF-8 .lyrdb"))?;
        let doc = Document::parse_with_options(
            input,
            ParsingOptions {
                allow_dtd: false,
                nodes_limit: 400_000,
                ..Default::default()
            },
        )
        .map_err(|e| Error::invalid(format!("invalid .lyrdb: {e}")))?;
        let root = doc.root_element();
        if !root.has_tag_name("report-database") {
            return Err(Error::invalid("expected .lyrdb report-database"));
        }
        let mut lists = root.children().filter(|n| n.has_tag_name("items"));
        let Some(list) = lists.next() else {
            return Err(Error::invalid("missing .lyrdb items"));
        };
        if lists.next().is_some() {
            return Err(Error::invalid("duplicate .lyrdb items"));
        }
        let names = self
            .cells
            .iter()
            .map(|c| c.name.as_str())
            .collect::<BTreeSet<_>>();
        let top = field(root, "top-cell");
        if !top.is_empty() && !names.contains(top) {
            return Err(Error::invalid(
                "the .lyrdb top cell is absent from this layout",
            ));
        }
        let grid = Grid::new(self)?;
        let mut report = MarkerReport {
            top_cell: (!top.is_empty()).then(|| top.to_owned()),
            items: 0,
            located: 0,
            unlocated: 0,
            unmatched_cells: 0,
            unsupported_values: 0,
            next_offset: None,
            locations: Vec::new(),
        };
        for item in list.children().filter(|n| n.is_element()) {
            if !item.has_tag_name("item") {
                return Err(Error::invalid("unexpected .lyrdb item"));
            }
            report.items += 1;
            let cell = field(item, "cell");
            if cell.is_empty() {
                continue;
            }
            if !names.contains(cell) {
                report.unmatched_cells += 1;
                continue;
            }
            let mut area = Area::default();
            let mut supported = true;
            for value in item
                .children()
                .filter(|n| n.has_tag_name("values"))
                .flat_map(|n| n.children().filter(|v| v.is_element()))
            {
                if !value.has_tag_name("value") || !area.add(&grid, value.text().unwrap_or(""))? {
                    report.unsupported_values += 1;
                    supported = false;
                }
            }
            let Some(bounds) = area.0.filter(|_| supported) else {
                continue;
            };
            report.located += 1;
            if report.located <= offset || report.locations.len() >= limit {
                continue;
            }
            let category = field(item, "category");
            if cell.len() > 1024 || category.len() > 1024 {
                return Err(Error::invalid(".lyrdb location name exceeds 1024 bytes"));
            }
            report.locations.push(MarkerLocation {
                item: report.items,
                cell: cell.into(),
                category: category.into(),
                description: format!("#{} · {} · {}", report.items, category, cell),
                bounds,
                window: padded(bounds),
            });
        }
        report.unlocated = report.items - report.located;
        if offset.saturating_add(limit) < report.located {
            report.next_offset = Some(offset + limit);
        }
        Ok(report)
    }
}
