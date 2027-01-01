//! A window in cell coordinates, independent of the on-screen level of detail.
use super::{MAX_POINTS, Query, SceneIndex, SceneItem};
use crate::file_workflows::Window;
use crate::geometry::{self, BooleanOp, Region, Ring};
use crate::{Error, Layer, Point, Result};
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};
use std::io::Write;
use std::path::Path;

use crate::layer_view::{LayerView, default_color, save_new, xml};

#[derive(Clone, Copy)]
pub struct SvgOptions<'a> {
    /// None selects the view visibility or all layers. An empty selection is rejected.
    pub layers: Option<&'a BTreeSet<Layer>>,
    /// KLayout colors and aliases. Use its visibility unless layers are provided.
    pub view: Option<&'a LayerView>,
    pub labels: bool,
    pub transparent: bool,
    pub tolerance_dbu: f64,
    /// Maximum placed objects before polygon clipping. Hard cap 100,000.
    pub limit: usize,
}

impl Default for SvgOptions<'_> {
    fn default() -> Self {
        Self {
            layers: None,
            view: None,
            labels: true,
            transparent: false,
            tolerance_dbu: 0.25,
            limit: 100_000,
        }
    }
}

#[derive(Debug, Serialize)]
pub struct SvgReport {
    pub cell: String,
    pub window: [i64; 4],
    pub dbu_nm: f64,
    pub layers: Vec<[u32; 2]>,
    pub paths: usize,
    pub labels: usize,
    /// Preserved text records initially hidden to avoid overlapping glyphs.
    pub hidden_labels: usize,
    pub vertices: usize,
    pub size_bytes: usize,
}

pub struct SvgClip {
    pub report: SvgReport,
    bytes: Vec<u8>,
}

impl SvgClip {
    pub fn as_bytes(&self) -> &[u8] {
        &self.bytes
    }

    /// Publish a completed drawing to a new .svg file without replacing any file.
    pub fn save_new(&self, path: impl AsRef<Path>) -> Result<()> {
        save_new(path.as_ref(), "svg", &self.bytes)
    }
}

pub(super) fn clipped(ring: Ring, window: Window) -> Result<Region> {
    let Some(bounds) = Window::bounds(&ring) else {
        return Ok(Vec::new());
    };
    let Some(area) = bounds.intersection(window) else {
        return Ok(Vec::new());
    };
    if window.contains(bounds) {
        return Ok(vec![ring]);
    }
    let (lo, hi) = area.corners();
    let rect = geometry::rectangle(lo, hi)?;
    if geometry::axis_aligned_rect(&ring).is_some() {
        return Ok(vec![rect]);
    }
    geometry::boolean(&[ring], &[rect], BooleanOp::Intersection)
}

// Keep labels at their anchors. Prefer shorter port names across *all* layers.
// Each row stores disjoint intervals, not one allocation per glyph.
fn dense_labels(items: &[SceneItem], lo: Point, hi: Point, font: f64) -> Vec<bool> {
    let mut order: Vec<_> = items
        .iter()
        .enumerate()
        .filter_map(|(i, item)| item.text.as_ref().map(|text| (text.chars().count(), i)))
        .collect();
    let has_shapes = items.len() > order.len();
    order.sort_unstable();
    let mut hidden = vec![false; items.len()];
    let mut rows = BTreeMap::<u128, BTreeMap<u128, u128>>::new();
    for (length, i) in order {
        let [u, v] = items[i].points[0];
        let left = ((i128::from(u) - i128::from(lo.x)) as f64 / font).floor() as u128;
        let row = ((i128::from(hi.y) - i128::from(v)) as f64 / font).floor() as u128;
        let right = left + (length.max(1) * 2 / 3 + 1) as u128;
        if length > 36 && has_shapes
            || (row..=row + 1).any(|r| {
                rows.get(&r)
                    .and_then(|intervals| intervals.range(..=right).next_back())
                    .is_some_and(|(_, &end)| end >= left)
            })
        {
            hidden[i] = true;
        } else {
            for r in row..=row + 1 {
                rows.entry(r).or_default().insert(left, right);
            }
        }
    }
    hidden
}

impl SceneIndex {
    /// Clip placed geometry against the exact window, then map +Y upward to
    /// SVG +Y downward. Text uses its anchor and is clipped to the viewport.
    /// Exceeding any traversal/vertex budget fails without a partial drawing.
    pub fn svg_clip(&self, cell: &str, window: Window, options: SvgOptions<'_>) -> Result<SvgClip> {
        if options.limit == 0 || !options.tolerance_dbu.is_finite() || options.tolerance_dbu <= 0. {
            return Err(Error::invalid(
                "SVG requires a positive limit and finite positive tolerance",
            ));
        }
        let native = (options.view.is_none()
            && (self.source.is_some() || !self.layout.layer_names.is_empty()))
        .then(|| self.layer_view(None))
        .transpose()?;
        let style = options.view.or(native.as_ref());
        let visible = options
            .view
            .filter(|_| options.layers.is_none())
            .map(LayerView::visible);
        let layers = options.layers.or(visible.as_ref());
        if layers.is_some_and(BTreeSet::is_empty) {
            return Err(Error::invalid("select at least one visible layer"));
        }
        if let Some(unknown) = layers.and_then(|set| set.difference(&self.all_layers).next()) {
            return Err(Error::invalid(format!(
                "selected layer {}/{} is absent from this layout",
                unknown.number, unknown.datatype
            )));
        }
        let (lo, hi) = window.corners();
        let bounds = [lo.x, lo.y, hi.x, hi.y];
        let mut selection = self.collect(
            cell,
            bounds,
            layers,
            Query::Export {
                tolerance: options.tolerance_dbu,
                labels: options.labels,
            },
            options.limit.min(100_000),
        )?;
        if selection.truncated {
            return Err(Error::invalid(
                "SVG export exceeded its resource limits. Select fewer layers or a smaller window.",
            ));
        }
        let mut data = Vec::new();
        let x = |v: i64| i128::from(v) - i128::from(lo.x);
        let y = |v: i64| i128::from(hi.y) - i128::from(v);
        let (w, h) = (x(hi.x), y(lo.y));
        let dbu_nm = self.layout.dbu_meters * 1e9;
        if !dbu_nm.is_finite() {
            return Err(Error::invalid("invalid DBU in nm"));
        }
        let mut report = SvgReport {
            cell: cell.to_owned(),
            window: bounds,
            dbu_nm,
            layers: Vec::new(),
            paths: 0,
            labels: 0,
            hidden_labels: 0,
            vertices: 0,
            size_bytes: 0,
        };
        writeln!(
            data,
            r#"<svg xmlns="http://www.w3.org/2000/svg" xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" viewBox="0 0 {w} {h}" overflow="hidden" data-window-dbu="{} {} {} {}" data-dbu-nm="{dbu_nm}"><title>{}</title>"#,
            lo.x,
            lo.y,
            hi.x,
            hi.y,
            xml(cell)
        )?;
        writeln!(
            data,
            r#"<defs><clipPath id="window"><rect width="{w}" height="{h}"/></clipPath></defs>"#
        )?;
        if !options.transparent {
            writeln!(
                data,
                r##"<rect id="background" width="{w}" height="{h}" fill="#0C1420"/>"##
            )?;
        }
        let font = w.min(h) as f64 / 44.;
        let halo = if options.transparent {
            ""
        } else {
            r##" paint-order="stroke" stroke="#0C1420" stroke-width=".22em" stroke-linejoin="round""##
        };
        // Different placements may share an element number. Sort on the
        // actual output geometry to keep label tie-breaks and bytes stable
        // after refitting the index, undoing an edit or reopening a file.
        selection.items.sort_unstable_by(|a, b| {
            (a.layer, &a.points, &a.text).cmp(&(b.layer, &b.points, &b.text))
        });
        let dense = dense_labels(&selection.items, lo, hi, font);
        let mut groups = BTreeMap::<_, Vec<_>>::new();
        for (item, hide) in selection.items.into_iter().zip(dense) {
            groups.entry(item.layer).or_default().push((item, hide));
        }
        for (i, layer) in self.all_layers.iter().enumerate().rev() {
            if layers.is_some_and(|l| !l.contains(layer)) {
                continue;
            }
            let (n, d) = (layer.number, layer.datatype);
            let tag = [n, d];
            let entry = style.and_then(|view| view.entry(*layer));
            let color = entry.map_or_else(|| default_color(i), |e| e.color());
            let title = match entry.and_then(|e| e.name.as_deref()) {
                None => format!("{n}/{d}"),
                Some(name) => format!("{n}/{d} · {}", xml(name)),
            };
            if report.layers.len() >= 4096 {
                return Err(Error::invalid("SVG clip exceeds 4096 selected layers"));
            }
            report.layers.push(tag);
            writeln!(
                data,
                r#"<g id="layer-{n}-{d}" data-layer="{n}-{d}" inkscape:groupmode="layer" inkscape:label="{title}" fill="{color}" clip-path="url(#window)"><title>{title}</title>"#
            )?;
            let mut items = groups.remove(&tag).unwrap_or_default();
            items.sort_by_key(|(item, _)| item.text.is_some());
            let mut hidden = Vec::new();
            for (item, hide) in items {
                if let Some(text) = item.text {
                    let [u, v] = item.points[0];
                    let (tx, ty) = (x(u), y(v));
                    let sink = if hide {
                        report.hidden_labels += 1;
                        &mut hidden
                    } else {
                        &mut data
                    };
                    writeln!(
                        sink,
                        r#"<text x="{tx}" y="{ty}" font-size="{font}" font-family="monospace" xml:space="preserve"{halo}>{}</text>"#,
                        xml(&text)
                    )?;
                    report.labels += 1;
                } else {
                    let ring = item
                        .points
                        .into_iter()
                        .map(|[x, y]| Point { x, y })
                        .collect();
                    let region = clipped(ring, window)?;
                    if region.is_empty() {
                        continue;
                    }
                    let footprint =
                        region
                            .iter()
                            .flatten()
                            .fold((w, h, 0, 0), |(a, b, c, d), p| {
                                let (u, v) = (x(p.x), y(p.y));
                                (a.min(u), b.min(v), c.max(u), d.max(v))
                            });
                    let opacity = if (footprint.2 - footprint.0) * 100 > w * 65
                        && (footprint.3 - footprint.1) * 100 > h * 65
                    {
                        ".07"
                    } else {
                        ".42"
                    };
                    write!(
                        data,
                        r#"<path fill-rule="nonzero" fill-opacity="{opacity}" stroke="{color}" stroke-opacity=".87" stroke-width=".85" vector-effect="non-scaling-stroke" d=""#
                    )?;
                    for contour in region {
                        report.vertices += contour.len();
                        if report.vertices > MAX_POINTS {
                            return Err(Error::invalid("SVG clip exceeds 500000 output vertices"));
                        }
                        for (j, p) in contour.into_iter().enumerate() {
                            write!(
                                data,
                                "{}{},{}",
                                if j == 0 { 'M' } else { 'L' },
                                x(p.x),
                                y(p.y)
                            )?;
                        }
                        write!(data, "Z")?;
                    }
                    writeln!(data, "\"/>")?;
                    report.paths += 1;
                }
            }
            if !hidden.is_empty() {
                writeln!(
                    data,
                    r#"<g id="hidden-labels-{n}-{d}" inkscape:groupmode="layer" inkscape:label="Dense labels" display="none">"#
                )?;
                data.extend_from_slice(&hidden);
                writeln!(data, "</g>")?;
            }
            writeln!(data, "</g>")?;
        }
        if report.paths + report.labels == 0 {
            return Err(Error::invalid(
                "no visible geometry or labels inside the selected window",
            ));
        }
        writeln!(data, "</svg>")?;
        report.layers.reverse();
        report.size_bytes = data.len();
        Ok(SvgClip {
            report,
            bytes: data,
        })
    }
}
