//! Bounded, provenance-preserving spatial queries.
use super::{Element, Error, Layout, Point, Result, element_outline, ring_area, transform_element};
use serde::{Deserialize, Serialize};

#[derive(Debug, Default, Deserialize)]
#[serde(deny_unknown_fields, default)]
pub struct Filter {
    pub layers: Option<Vec<(u32, u32)>>,
    pub kind: Option<String>,
    pub window: Option<[[i64; 2]; 2]>,
    pub min_area: f64,
    pub max_area: Option<f64>,
    pub text: Option<String>,
    pub source: Option<String>,
}

#[derive(Serialize)]
pub struct Selection {
    pub cell: String,
    pub dbu_nm: f64,
    pub count: usize,
    pub truncated: bool,
    pub records: Vec<Hit>,
}

#[derive(Serialize)]
pub struct Hit {
    pub path: Vec<(String, usize, u64)>,
    pub placed_index: usize,
    pub layer: (u32, u32),
    pub kind: &'static str,
    pub area_dbu2: f64,
    pub bounds: Option<[[i64; 2]; 2]>,
    pub text: Option<String>,
}

impl Layout {
    /// Path triples identify the containing definition, stored index and repetition ordinal.
    pub fn select(
        &self,
        root: &str,
        f: &Filter,
        limit: usize,
        max_results: usize,
    ) -> Result<Selection> {
        if max_results > 1000
            || limit == 0
            || !f.min_area.is_finite()
            || f.min_area < 0.
            || f.max_area.is_some_and(|a| !a.is_finite() || a < f.min_area)
            || f.window.is_some_and(|[[x, y], [u, v]]| x >= u || y >= v)
            || !matches!(
                f.kind.as_deref(),
                None | Some("polygon" | "circle" | "path" | "text")
            )
        {
            return Err(Error::invalid(
                "invalid selection kind, area, window or limits",
            ));
        }
        let mut result = Selection {
            cell: root.to_string(),
            dbu_nm: self.dbu_meters * 1e9,
            count: 0,
            truncated: false,
            records: Vec::new(),
        };
        let mut ordinal = 0;
        let mut vertices = 0;
        self.visit_placements(root, None, limit, false, |record, p, path| {
            let placed_index = ordinal;
            ordinal += 1;
            let raw = match record.unadorned() {
                Element::Repeated { element, .. } => element.as_ref(),
                e => e,
            };
            let kind = match raw {
                Element::Polygon { .. } => "polygon",
                Element::Text { .. } => "text",
                Element::Circle { .. } => "circle",
                Element::Path { .. } | Element::ExtendedPath { .. } => "path",
                _ => unreachable!(),
            };
            let tag = raw.layer().unwrap();
            let layer = (tag.number, tag.datatype);
            if f.layers.as_ref().is_some_and(|ls| !ls.contains(&layer))
                || f.kind.as_ref().is_some_and(|k| k != kind)
                || f.source
                    .as_ref()
                    .is_some_and(|s| s != path.last().unwrap().0)
                || f.text
                    .as_ref()
                    .is_some_and(|s| !matches!(raw,Element::Text{text,..} if text.contains(s)))
            {
                return Ok(());
            }
            let (points, text) = if let Element::Text { origin, text, .. } = raw {
                (vec![p.point(*origin)?], Some(text))
            } else {
                let mut e = raw.clone();
                transform_element(&mut e, p)?;
                (element_outline(&e, 0.25)?, None)
            };
            vertices += points.len();
            if vertices > 4_000_000 {
                return Err(Error::invalid("selection vertex budget exceeded"));
            }
            if let Some([[x, y], [u, v]]) = f.window {
                let hit = if text.is_some() {
                    (x..u).contains(&points[0].x) && (y..v).contains(&points[0].y)
                } else {
                    crate::geometry::hits_open_box(&points, Point { x, y }, Point { x: u, y: v })
                };
                if !hit {
                    return Ok(());
                }
            }
            let area_dbu2 = ring_area(&points);
            if area_dbu2 < f.min_area || f.max_area.is_some_and(|max| area_dbu2 > max) {
                return Ok(());
            }
            result.count += 1;
            if result.records.len() >= max_results {
                result.truncated = true;
                return Ok(());
            }
            let bounds = points.first().map(|a| {
                points.iter().fold([[a.x, a.y]; 2], |[[x, y], [u, v]], p| {
                    [[x.min(p.x), y.min(p.y)], [u.max(p.x), v.max(p.y)]]
                })
            });
            result.records.push(Hit {
                path: path
                    .iter()
                    .map(|&(name, i, n)| (name.to_owned(), i, n))
                    .collect(),
                placed_index,
                layer,
                kind,
                bounds,
                area_dbu2,
                text: text.cloned(),
            });
            Ok(())
        })?;
        Ok(result)
    }
}
