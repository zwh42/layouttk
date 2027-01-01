//! Self-contained, bounded 3D review of placed mask contours. The model stores
//! XY once. Both caps and the walls share those vertices at any Z scale.
use super::{MAX_POINTS, Query, SceneIndex, svg};
use crate::file_workflows::Window;
use crate::geometry::{self, BooleanOp, Region};
use crate::layer_view::{LayerView, save_new};
use crate::{Error, Layer, Point, Result};
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::path::Path;

const MAX_LAYERS: usize = 4096;
const BOX_BATCH: usize = 1024;

/// An explicit extrusion of one numeric pair. Heights are in nanometres,
/// independent of the XY database grid. Negative bottom elevations are valid.
#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct LayerHeight {
    pub layer: [u32; 2],
    pub bottom_nm: f64,
    pub thickness_nm: f64,
}

#[derive(Clone, Copy)]
pub struct Viewer3dOptions<'a> {
    /// Explicit pairs override profile visibility. None uses the profile or all layers.
    pub layers: Option<&'a BTreeSet<Layer>>,
    /// Optional numeric KLayout colors, names and visibility.
    pub view: Option<&'a LayerView>,
    /// One height per rendered pair. None means an illustrative numeric stack.
    pub stack: Option<&'a [LayerHeight]>,
    /// Sampling tolerance for curves before snapping to integer DBU.
    pub tolerance_dbu: f64,
    /// Maximum placed shapes before clipping and union, 1..=100000.
    pub limit: usize,
}

impl Default for Viewer3dOptions<'_> {
    fn default() -> Self {
        Self {
            layers: None,
            view: None,
            stack: None,
            tolerance_dbu: 0.25,
            limit: 100_000,
        }
    }
}

#[derive(Debug, Serialize)]
pub struct Viewer3dReport {
    pub cell: String,
    /// Requested clip or tight placed material bounds, in cell DBU.
    pub window: [i64; 4],
    pub dbu_nm: f64,
    /// Rendered pairs, sorted by bottom elevation, then numeric pair.
    pub layers: Vec<[u32; 2]>,
    /// None for a purely illustrative stack. Only populated pairs are returned.
    pub stack: Option<Vec<LayerHeight>>,
    /// Placed shapes before same-layer union. Text is excluded.
    pub shapes: usize,
    /// Number of XY vertices on merged contours, including holes.
    pub vertices: usize,
    /// Both caps and all side walls at the initial, uncut view.
    pub triangles: usize,
    pub size_bytes: usize,
}

pub struct Viewer3d {
    pub report: Viewer3dReport,
    bytes: Vec<u8>,
}

impl Viewer3d {
    pub fn as_bytes(&self) -> &[u8] {
        &self.bytes
    }

    /// Publish the complete offline viewer without replacing any file.
    pub fn save_new(&self, path: impl AsRef<Path>) -> Result<()> {
        save_new(path.as_ref(), "html", &self.bytes)
    }
}

#[derive(Serialize)]
struct Mesh<'a> {
    pair: [u32; 2],
    name: Option<&'a str>,
    color: &'a str,
    shapes: usize,
    // End offsets into points describe implicit closed, oriented contours.
    points: Vec<[i64; 2]>,
    ends: Vec<usize>,
    faces: Vec<[usize; 3]>,
}

// On a large contact array the general polygon union and second union inside
// fracture can dominate load time. Prove separation on the integer grid. Start
// events sort before end events at equal X so even touching edges take the
// ordinary union path. Active Y intervals are disjoint until the first hit.
fn separated_boxes(rings: &Region) -> bool {
    let mut events = Vec::with_capacity(2 * rings.len());
    for ring in rings {
        let Some((lo, hi)) = geometry::axis_aligned_rect(ring) else {
            return false;
        };
        if geometry::signed_twice_area(ring) <= 0 {
            return false;
        }
        events.push((lo.x, false, lo.y, hi.y));
        events.push((hi.x, true, lo.y, hi.y));
    }
    events.sort_unstable();
    let mut active = BTreeMap::new();
    for (_, end, lo, hi) in events {
        if end {
            active.remove(&lo);
        } else {
            if active
                .range(..=hi)
                .next_back()
                .is_some_and(|(_, &y)| y >= lo)
            {
                return false;
            }
            active.insert(lo, hi);
        }
    }
    true
}

/// Placed mask geometry for a 3D renderer, before choosing a transport or
/// allocating GPU buffers. Contours retain absolute integer DBU coordinates.
pub struct SolidStack3d {
    pub cell: String,
    pub window: [i64; 4],
    pub dbu_nm: f64,
    /// Absent for an illustrative stack. Otherwise aligned with `layers`.
    pub stack: Option<Vec<LayerHeight>>,
    pub layers: Vec<SolidLayer3d>,
}

/// A union on one layer. Its holes are clockwise, its outer rings counterclockwise.
pub struct SolidLayer3d {
    pub pair: [u32; 2],
    pub name: Option<String>,
    pub color: String,
    pub shapes: usize,
    contours: Region,
}

impl SolidLayer3d {
    pub fn contours(&self) -> &[geometry::Ring] {
        &self.contours
    }

    /// Exact doubled area on the bounded display grid, excluding holes.
    pub fn twice_area(&self) -> i128 {
        self.contours
            .iter()
            .map(|r| geometry::signed_twice_area(r))
            .sum()
    }

    /// True only when each contour can be drawn as a complete box. A rectangular
    /// hole must go through the general tessellator along with its outer ring.
    pub fn only_boxes(&self) -> bool {
        self.contours
            .iter()
            .all(|r| geometry::axis_aligned_rect(r).is_some() && geometry::signed_twice_area(r) > 0)
    }

    /// Counterclockwise cap triangles. For an extrusion use reversed winding
    /// for the lower cap and one wall for each oriented contour edge.
    pub fn triangles(&self) -> Result<Vec<[Point; 3]>> {
        if self.contours.len() >= BOX_BATCH && self.only_boxes() {
            let mut faces = Vec::with_capacity(2 * self.contours.len());
            for ring in &self.contours {
                faces.push([ring[0], ring[1], ring[2]]);
                faces.push([ring[2], ring[3], ring[0]]);
            }
            return Ok(faces);
        }
        let mut area = self.twice_area();
        let pieces = geometry::fracture(&self.contours, 3)?;
        let mut result = Vec::with_capacity(pieces.len());
        for tri in pieces {
            let [a, b, c] = tri.as_slice() else {
                return Err(Error::invalid("3D face is not a triangle"));
            };
            let signed = geometry::signed_twice_area(&tri);
            result.push(if signed < 0 {
                [*b, *a, *c]
            } else {
                [*a, *b, *c]
            });
            area -= signed.abs();
        }
        if area != 0 || result.is_empty() {
            return Err(Error::invalid("3D cap area differs from its mask"));
        }
        Ok(result)
    }
}

impl Mesh<'_> {
    fn triangulate(&mut self, layer: &SolidLayer3d, origin: Point) -> Result<()> {
        let mut indices = HashMap::new();
        for ring in layer.contours() {
            for p in ring {
                indices.insert((p.x, p.y), self.points.len());
                self.points.push([p.x - origin.x, p.y - origin.y]);
            }
            self.ends.push(self.points.len());
        }
        let lookup = |p: Point| {
            indices
                .get(&(p.x, p.y))
                .copied()
                .ok_or_else(|| Error::invalid("3D face is off the boundary grid"))
        };
        for [a, b, c] in layer.triangles()? {
            self.faces.push([lookup(a)?, lookup(b)?, lookup(c)?]);
        }
        Ok(())
    }
}

fn resolve_stack(
    stack: Option<&[LayerHeight]>,
    pairs: &mut [[u32; 2]],
) -> Result<Option<Vec<LayerHeight>>> {
    let Some(stack) = stack else { return Ok(None) };
    if stack.is_empty() || stack.len() > MAX_LAYERS {
        return Err(Error::invalid("3D stack needs 1..4096 layers"));
    }
    let mut heights = BTreeMap::new();
    for &entry in stack {
        let [l, d] = entry.layer;
        let top = entry.bottom_nm + entry.thickness_nm;
        if !top.is_finite() || top <= entry.bottom_nm || !entry.bottom_nm.is_finite() {
            return Err(Error::invalid(format!(
                "layer {l}/{d} needs finite bottom_nm and positive thickness_nm"
            )));
        }
        if heights.insert(entry.layer, entry).is_some() {
            return Err(Error::invalid(format!("duplicate 3D stack layer {l}/{d}")));
        }
    }
    for pair @ [l, d] in pairs.iter() {
        if !heights.contains_key(pair) {
            return Err(Error::invalid(format!("missing 3D stack layer {l}/{d}")));
        }
    }
    pairs.sort_by(|a, b| heights[a].bottom_nm.total_cmp(&heights[b].bottom_nm));
    let bottom = heights[&pairs[0]].bottom_nm;
    if pairs.iter().any(|p| {
        let h = heights[p];
        !(h.bottom_nm + h.thickness_nm - bottom).is_finite()
    }) {
        return Err(Error::invalid("3D stack height span is too large"));
    }
    Ok(Some(pairs.iter().map(|p| heights[p]).collect()))
}

impl SceneIndex {
    /// Prepare placed, unioned masks for native display. Omit the cell only for a
    /// single root. Omit the window to fit selected geometry. Traversal uses
    /// exact placements, never display proxies. Overlapping shapes on the same
    /// pair are merged. Text, properties and unselected records are excluded.
    pub fn solids_3d(
        &self,
        cell: Option<&str>,
        window: Option<Window>,
        options: Viewer3dOptions<'_>,
    ) -> Result<SolidStack3d> {
        if !(1..=100_000).contains(&options.limit)
            || !options.tolerance_dbu.is_finite()
            || options.tolerance_dbu <= 0.
        {
            return Err(Error::invalid(
                "3D requires a limit in 1..100000 and a finite positive tolerance",
            ));
        }
        let cell = match cell {
            Some(name) => name,
            None => {
                let mut tops = self
                    .layout
                    .cells
                    .iter()
                    .zip(&self.incoming)
                    .filter(|(_, incoming)| **incoming == 0);
                match (tops.next(), tops.next()) {
                    (Some((top, _)), None) => &top.name,
                    _ => {
                        return Err(Error::invalid(
                            "specify a cell for a layout without a unique top",
                        ));
                    }
                }
            }
        };
        let empty = || Error::invalid("no visible 3D geometry in this cell or window");
        let bounds = match window {
            Some(w) => {
                let (lo, hi) = w.corners();
                [lo.x, lo.y, hi.x, hi.y]
            }
            None => self.bounds(cell)?.ok_or_else(empty)?,
        };
        let native = options
            .view
            .is_none()
            .then(|| self.layer_view(None))
            .transpose()?;
        let view = options
            .view
            .or(native.as_ref())
            .expect("resolved layer view");
        let visible = options
            .view
            .filter(|_| options.layers.is_none())
            .map(LayerView::visible);
        let layers = options.layers.or(visible.as_ref());
        if let Some(selected) = layers {
            if selected.is_empty() {
                return Err(Error::invalid("select at least one visible layer"));
            }
            if let Some(l) = selected.difference(&self.all_layers).next() {
                return Err(Error::invalid(format!(
                    "selected layer {}/{} is absent from this layout",
                    l.number, l.datatype
                )));
            }
        }
        if bounds[0] >= bounds[2] || bounds[1] >= bounds[3] {
            return Err(empty());
        }
        let selection = self.collect(
            cell,
            bounds,
            layers,
            Query::Export {
                tolerance: options.tolerance_dbu,
                labels: false,
            },
            options.limit,
        )?;
        let over = || {
            Error::invalid(
                "3D export exceeded its resource limits. Select fewer layers or a smaller window.",
            )
        };
        if selection.truncated {
            return Err(over());
        }
        let mut groups = BTreeMap::<_, (usize, Region)>::new();
        let mut remaining = MAX_POINTS;
        for item in selection.items {
            let ring = item
                .points
                .into_iter()
                .map(|[x, y]| Point { x, y })
                .collect();
            // A reflected instance must add material, never cancel its neighbor.
            // A boolean clip already normalizes the winding of all output rings.
            let region = match window {
                Some(w) if Window::bounds(&ring).is_some_and(|b| !w.contains(b)) => {
                    svg::clipped(ring, w)?
                }
                _ => geometry::normalize_ring(ring)?,
            };
            if region.is_empty() {
                continue;
            }
            remaining = remaining
                .checked_sub(region.iter().map(Vec::len).sum())
                .ok_or_else(over)?;
            let (count, group) = groups.entry(item.layer).or_default();
            *count += 1;
            group.extend(region);
            if groups.len() > MAX_LAYERS {
                return Err(over());
            }
        }
        if groups.is_empty() {
            return Err(empty());
        }
        let [x0, y0, x1, y1] = if window.is_some() {
            bounds
        } else {
            groups
                .values()
                .flat_map(|(_, rings)| rings.iter().flatten())
                .fold(
                    [i64::MAX, i64::MAX, i64::MIN, i64::MIN],
                    |[a, b, c, d], p| [a.min(p.x), b.min(p.y), c.max(p.x), d.max(p.y)],
                )
        };
        let dbu_nm = self.layout.dbu_meters * 1e9;
        let span = x1.abs_diff(x0).max(y1.abs_diff(y0));
        if span > 1 << 41 || !(dbu_nm * span as f64).is_finite() || dbu_nm <= 0. {
            return Err(Error::invalid(
                "invalid 3D span or DBU. Select a window up to 2^41 DBU.",
            ));
        }
        let mut pairs: Vec<_> = groups.keys().copied().collect();
        let stack = resolve_stack(options.stack, &mut pairs)?;
        // Renderers rebase Z at the lowest rendered layer. Validate the
        // normalized dimensions across the viewer's full 1/8..128 zoom range.
        if let Some(heights) = &stack {
            let span_nm = dbu_nm * span as f64;
            let minimum = heights[0].bottom_nm;
            if heights.iter().any(|h| {
                let top = (h.bottom_nm - minimum + h.thickness_nm) / span_nm;
                !(top * 128.0).is_finite()
                    || top * 128.0 > f64::from(f32::MAX)
                    || (h.thickness_nm / span_nm / 8.0) as f32 == 0.0
            }) {
                return Err(Error::invalid(
                    "3D heights exceed the display range for this window",
                ));
            }
        }
        let mut layers = Vec::with_capacity(pairs.len());
        let mut vertices = 0;
        for pair @ [number, datatype] in pairs {
            let entry = view
                .entry(Layer { number, datatype })
                .ok_or_else(|| Error::invalid("3D layer missing from layer view"))?;
            let (shapes, rings) = groups.remove(&pair).expect("collected pair");
            let contours = if rings.len() >= BOX_BATCH && separated_boxes(&rings) {
                rings
            } else {
                geometry::boolean(&rings, &[], BooleanOp::Union)?
            };
            vertices += contours.iter().map(Vec::len).sum::<usize>();
            if vertices > MAX_POINTS {
                return Err(over());
            }
            layers.push(SolidLayer3d {
                pair,
                name: entry.name.clone(),
                color: entry.color().to_owned(),
                shapes,
                contours,
            });
        }
        Ok(SolidStack3d {
            cell: cell.to_owned(),
            window: [x0, y0, x1, y1],
            dbu_nm,
            stack,
            layers,
        })
    }

    /// Export the same placed solids as an interactive, self-contained HTML file.
    /// See [Self::solids_3d] for selection, units and clipping rules.
    pub fn viewer_3d(
        &self,
        cell: Option<&str>,
        window: Option<Window>,
        options: Viewer3dOptions<'_>,
    ) -> Result<Viewer3d> {
        let solids = self.solids_3d(cell, window, options)?;
        let [x0, y0, x1, y1] = solids.window;
        let dbu_nm = solids.dbu_nm;
        let mut report = Viewer3dReport {
            cell: solids.cell,
            window: solids.window,
            dbu_nm,
            layers: solids.layers.iter().map(|l| l.pair).collect(),
            stack: solids.stack,
            shapes: 0,
            vertices: 0,
            triangles: 0,
            size_bytes: 0,
        };
        let mut meshes = Vec::with_capacity(solids.layers.len());
        for layer in &solids.layers {
            let [number, datatype] = layer.pair;
            let mut mesh = Mesh {
                pair: layer.pair,
                name: layer.name.as_deref(),
                color: &layer.color,
                shapes: layer.shapes,
                points: Vec::new(),
                ends: Vec::new(),
                faces: Vec::new(),
            };
            mesh.triangulate(layer, Point { x: x0, y: y0 })
                .map_err(|err| Error::invalid(format!("3D layer {number}/{datatype}: {err}")))?;
            report.shapes += layer.shapes;
            report.vertices += mesh.points.len();
            report.triangles += 2 * (mesh.points.len() + mesh.faces.len());
            meshes.push(mesh);
        }
        // Subtract the origin on the integer grid, *before* handing values to
        // JavaScript. Absolute coordinates can exceed Number.MAX_SAFE_INTEGER.
        #[derive(Serialize)]
        struct Model<'a> {
            cell: &'a str,
            dbu_nm: f64,
            origin: [String; 2],
            size: [i64; 2],
            stack: &'a Option<Vec<LayerHeight>>,
            layers: Vec<Mesh<'a>>,
        }
        let model = Model {
            cell: &report.cell,
            dbu_nm,
            origin: [x0.to_string(), y0.to_string()],
            size: [x1 - x0, y1 - y0],
            stack: &report.stack,
            layers: meshes,
        };
        let json = serde_json::to_string(&model).map_err(|err| Error::invalid(err.to_string()))?;
        // No user strings in executable JS, attributes, or the template.
        // Escaping '<' also prevents premature termination of the data script.
        let bytes = include_str!("../../../python/layouttk/_viewer/stack.html")
            .replace(
                "<!--@brand-->",
                include_str!("../../../python/layouttk/_viewer/brand.svg"),
            )
            .replace(
                "/*@styles*/",
                include_str!("../../../python/layouttk/_viewer/stack.css"),
            )
            .replace(
                "/*@render*/",
                include_str!("../../../python/layouttk/_viewer/mesh.js"),
            )
            .replace(
                "/*@controls*/",
                include_str!("../../../python/layouttk/_viewer/stack.js"),
            )
            .replace("/*@model*/", &json.replace('<', "\\u003c"))
            .into_bytes();
        report.size_bytes = bytes.len();
        Ok(Viewer3d { report, bytes })
    }
}
