//! Count reachable definitions without flattening. Only grid checks enumerate placements.
use super::{BTreeMap, Element, Error, Layer, Layout, Result, repeat_count};
use serde::Serialize;
use std::collections::BTreeSet;

#[derive(Debug, Serialize)]
pub struct Audit {
    pub cell: String,
    pub dbu_nm: f64,
    pub cells: Vec<CellCount>,
    pub layers: Vec<LayerCount>,
    pub missing_layers: Vec<Layer>,
    pub grid: Option<GridCheck>,
    /// Only the requested layer and coordinate checks contribute to this result.
    pub passes: bool,
}

#[derive(Debug, Default, Serialize)]
pub struct CellCount {
    pub name: String,
    pub reference_records: u64,
    pub direct_instances: u64,
    pub placements: u64,
    pub empty_definition: bool,
    pub has_shapes: bool,
    pub has_text: bool,
}

#[derive(Debug, Serialize)]
pub struct LayerCount {
    pub layer: Layer,
    pub direct_shapes: u64,
    pub direct_texts: u64,
    pub placed_shapes: u64,
    pub placed_polygons: u64,
    pub placed_paths: u64,
    pub placed_circles: u64,
    pub placed_texts: u64,
}

#[derive(Debug, Serialize)]
pub struct GridCheck {
    pub grid_dbu: i64,
    pub checked_points: u64,
    pub off_grid_points: u64,
    pub examples: Vec<GridPoint>,
}

#[derive(Debug, Serialize)]
pub struct GridPoint {
    pub layer: Layer,
    pub placed_index: usize,
    pub kind: &'static str,
    pub point_index: usize,
    pub xy: [i64; 2],
}

fn add(total: &mut u64, count: u64, weight: u64) -> Result<()> {
    *total = count
        .checked_mul(weight)
        .and_then(|n| total.checked_add(n))
        .ok_or_else(|| Error::invalid("hierarchy audit count exceeds u64"))?;
    Ok(())
}

fn unpack(e: &Element) -> (&Element, u64) {
    match e.unadorned() {
        Element::Repeated { element, array } => (element, array.count()),
        other => (other, 1),
    }
}

impl Layout {
    /// Count records and logical occurrences in one subtree, optionally checking
    /// placed control points on an origin-aligned DBU grid. No geometry is merged.
    pub fn audit(
        &self,
        root: &str,
        required_layers: &[Layer],
        grid_dbu: Option<i64>,
        limit: usize,
        max_examples: usize,
    ) -> Result<Audit> {
        if limit == 0 || grid_dbu.is_some_and(|g| g <= 0) || max_examples > 1000 {
            return Err(Error::invalid(
                "use a positive limit and grid_dbu, and at most 1000 examples",
            ));
        }
        let mut order = Vec::new();
        self.validate_ordered(false, |i| order.push(i))?;
        let index = self.index()?;
        let &start = index
            .get(root)
            .ok_or_else(|| Error::invalid(format!("unknown cell {root:?}")))?;
        let mut counts: Vec<_> = self.cells.iter().map(|_| CellCount::default()).collect();
        counts[start].placements = 1;
        let mut layers = BTreeMap::new();
        for &i in &order {
            let weight = counts[i].placements;
            if weight == 0 {
                continue;
            }
            let definition = &self.cells[i];
            counts[i].name.clone_from(&definition.name);
            counts[i].empty_definition = definition.elements.is_empty();
            for record in &definition.elements {
                let (e, n) = unpack(record);
                if let Element::Reference { cell, array, .. } = e {
                    let child = &mut counts[index[cell.as_str()]];
                    let size = repeat_count(array.as_ref());
                    add(&mut child.reference_records, 1, 1)?;
                    add(&mut child.direct_instances, size, 1)?;
                    add(&mut child.placements, size, weight)?;
                    continue;
                }
                let layer = e.layer().expect("non-reference has layer");
                let row = layers.entry(layer).or_insert(LayerCount {
                    layer,
                    direct_shapes: 0,
                    direct_texts: 0,
                    placed_shapes: 0,
                    placed_polygons: 0,
                    placed_paths: 0,
                    placed_circles: 0,
                    placed_texts: 0,
                });
                let (direct, placed) = if matches!(e, Element::Text { .. }) {
                    counts[i].has_text = true;
                    (&mut row.direct_texts, &mut row.placed_texts)
                } else {
                    let kind = match e {
                        Element::Polygon { .. } => &mut row.placed_polygons,
                        Element::Path { .. } | Element::ExtendedPath { .. } => {
                            &mut row.placed_paths
                        }
                        Element::Circle { .. } => &mut row.placed_circles,
                        _ => unreachable!("unpacked material"),
                    };
                    add(kind, n, weight)?;
                    counts[i].has_shapes = true;
                    (&mut row.direct_shapes, &mut row.placed_shapes)
                };
                if i == start {
                    add(direct, n, 1)?;
                }
                add(placed, n, weight)?;
            }
        }
        for i in order.into_iter().rev() {
            if counts[i].placements == 0 {
                continue;
            }
            for record in &self.cells[i].elements {
                if let Element::Reference { cell, .. } = record.unadorned() {
                    let j = index[cell.as_str()];
                    counts[i].has_shapes |= counts[j].has_shapes;
                    counts[i].has_text |= counts[j].has_text;
                }
            }
        }
        counts.retain(|c| c.placements > 0);
        counts.sort_by(|a, b| a.name.cmp(&b.name));
        let missing_layers: Vec<_> = required_layers
            .iter()
            .copied()
            .collect::<BTreeSet<_>>()
            .into_iter()
            .filter(|l| layers.get(l).is_none_or(|row| row.placed_shapes == 0))
            .collect();
        let grid = grid_dbu
            .map(|g| self.check_points(root, g, limit, max_examples))
            .transpose()?;
        let passes =
            missing_layers.is_empty() && grid.as_ref().is_none_or(|g| g.off_grid_points == 0);
        Ok(Audit {
            cell: root.into(),
            dbu_nm: self.dbu_meters * 1e9,
            cells: counts,
            layers: layers.into_values().collect(),
            missing_layers,
            grid,
            passes,
        })
    }

    fn check_points(
        &self,
        root: &str,
        grid_dbu: i64,
        limit: usize,
        max_examples: usize,
    ) -> Result<GridCheck> {
        let mut grid = GridCheck {
            grid_dbu,
            checked_points: 0,
            off_grid_points: 0,
            examples: Vec::new(),
        };
        let mut placed_index = 0;
        self.visit_placements(root, None, limit, false, |record, p, _| {
            let (e, _) = unpack(record);
            let (kind, points) = match e {
                Element::Polygon { points, .. } => ("polygon", points.as_slice()),
                Element::Path { points, .. } | Element::ExtendedPath { points, .. } => {
                    ("path", points.as_slice())
                }
                Element::Circle { center, .. } => ("circle", std::slice::from_ref(center)),
                Element::Text { origin, .. } => ("text", std::slice::from_ref(origin)),
                _ => unreachable!("fully expanded leaf"),
            };
            if points.len() as u64 > limit as u64 - grid.checked_points {
                return Err(Error::invalid(format!("grid point limit {limit} exceeded")));
            }
            for (point_index, &point) in points.iter().enumerate() {
                let xy = p.point(point)?;
                add(&mut grid.checked_points, 1, 1)?;
                if xy.x % grid_dbu != 0 || xy.y % grid_dbu != 0 {
                    grid.off_grid_points += 1;
                    if grid.examples.len() < max_examples {
                        grid.examples.push(GridPoint {
                            layer: e.layer().unwrap(),
                            placed_index,
                            kind,
                            point_index,
                            xy: [xy.x, xy.y],
                        });
                    }
                }
            }
            placed_index += 1;
            Ok(())
        })?;
        Ok(grid)
    }
}
