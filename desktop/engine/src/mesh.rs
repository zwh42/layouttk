//! One compact upload per snapshot. Z, visibility, section and camera changes
//! never require another request or another copy of the mask geometry.
use crate::{Failure, MAX_REPLY, Result};
use layouttk::{Point, geometry, hierarchy::scene::SolidStack3d};
use serde::Serialize;

#[derive(Serialize)]
pub(super) struct Report {
    encoding: &'static str,
    byte_length: usize,
    cell: String,
    window: [i64; 4],
    dbu_nm: f64,
    explicit_heights: bool,
    shapes: usize,
    vertices: usize,
    triangles: usize,
    layers: Vec<Layer>,
}

#[derive(Serialize)]
struct Layer {
    pair: [u32; 2],
    name: Option<String>,
    color: String,
    shapes: usize,
    boxes: usize,
    caps: usize,
    edges: usize,
    bottom_nm: f64,
    thickness_nm: f64,
    opacity: f64,
}

pub(super) fn encode(solids: SolidStack3d) -> Result<(Report, Vec<u8>)> {
    let [x0, y0, x1, y1] = solids.window;
    // Subtract in integer DBU even on files whose origin cannot fit in a double.
    let width = (x1 - x0) as f64;
    let height = (y1 - y0) as f64;
    let span = width.max(height);
    let default_height = 0.14 * (span * solids.dbu_nm) / solids.layers.len().max(4) as f64;
    let mut report = Report {
        encoding: "xy-f32le-v1",
        byte_length: 0,
        cell: solids.cell,
        window: solids.window,
        dbu_nm: solids.dbu_nm,
        explicit_heights: solids.stack.is_some(),
        shapes: 0,
        vertices: 0,
        triangles: 0,
        layers: Vec::with_capacity(solids.layers.len()),
    };
    let mut bytes = Vec::new();
    for (i, layer) in solids.layers.into_iter().enumerate() {
        let mut put = |p: Point| {
            let x = ((p.x - x0) as f64 / span) as f32;
            let y = ((p.y - y0) as f64 / span) as f32;
            bytes.extend_from_slice(&x.to_le_bytes());
            bytes.extend_from_slice(&y.to_le_bytes());
        };
        let count: usize = layer.contours().iter().map(Vec::len).sum();
        let (boxes, caps, edges) = if layer.only_boxes() {
            // A rectangle in a hole is NOT an independent solid. Only use this
            // fast path for layers made entirely of positive rectangular rings.
            for ring in layer.contours() {
                let (lo, hi) = geometry::axis_aligned_rect(ring).expect("checked rectangle");
                put(lo);
                put(hi);
            }
            (layer.contours().len(), 0, 0)
        } else {
            let triangles = layer.triangles()?;
            for &triangle in &triangles {
                triangle.into_iter().for_each(&mut put);
            }
            for ring in layer.contours() {
                let mut prev = ring[ring.len() - 1];
                for &p in ring {
                    put(prev);
                    put(p);
                    prev = p;
                }
            }
            (0, triangles.len(), count)
        };
        if bytes.len() > MAX_REPLY {
            return Err(Failure::new("response_limit", "3D mesh exceeds 32 MiB"));
        }
        let (bottom_nm, thickness_nm) = solids
            .stack
            .as_ref()
            .map_or((i as f64 * default_height, default_height), |stack| {
                (stack[i].bottom_nm, stack[i].thickness_nm)
            });
        // Same visual treatment of wide cover masks as the offline viewer.
        let translucent =
            i > 0 && solids.stack.is_none() && layer.twice_area() as f64 >= 0.7 * width * height;
        report.triangles += boxes * 12 + 2 * (caps + edges);
        report.shapes += layer.shapes;
        report.vertices += count;
        report.layers.push(Layer {
            pair: layer.pair,
            name: layer.name,
            color: layer.color,
            shapes: layer.shapes,
            boxes,
            caps,
            edges,
            bottom_nm,
            thickness_nm,
            opacity: if translucent { 0.15 } else { 1.0 },
        });
    }
    report.byte_length = bytes.len();
    Ok((report, bytes))
}
