//! Count stored records in one pass before choosing layers for a read-only view.
//! An array counts as one stored record. Neither operation expands placements.
use crate::{Element, Error, Format, Layer, Layout, ReadOptions, Result};
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};
use std::io::Read;

#[derive(Clone, Debug, Serialize, PartialEq, Eq)]
pub struct LayerCount {
    #[serde(flatten)]
    pub layer: Layer,
    pub shapes: u64,
    pub texts: u64,
}

#[derive(Debug, Serialize, PartialEq)]
pub struct LayerScan {
    pub format: &'static str,
    pub dbu_nm: f64,
    pub cells: usize,
    pub top_cells: Vec<String>,
    pub references: u64,
    pub layers: Vec<LayerCount>,
}

impl LayerScan {
    /// Validate the stream and count all shapes and labels without keeping their
    /// geometry. Retain cell metadata and references under a byte budget.
    /// Parser buffers, the table of at most 100,000 pairs and indexes are extra.
    pub fn read_from(input: impl Read, budget: usize) -> Result<Self> {
        Self::decode(input, &BTreeSet::new(), budget).map(|(_, scan)| scan)
    }

    pub(crate) fn decode(
        input: impl Read,
        wanted: &BTreeSet<Layer>,
        budget: usize,
    ) -> Result<(Layout, Self)> {
        if budget == 0 {
            return Err(Error::invalid("layer review needs a positive byte budget"));
        }
        let mut table = BTreeMap::<Layer, LayerCount>::new();
        let mut references = 0;
        // Keep references even if all geometry in a target cell was filtered.
        // Count records before filtering so colors and the preview describe
        // the same source even when earlier numeric pairs aren't loaded.
        let mut filter = |_: usize, record: &Element| {
            let Some(layer) = record.layer() else {
                references += 1;
                return Ok(true);
            };
            let row = table.entry(layer).or_insert_with(|| LayerCount {
                layer,
                shapes: 0,
                texts: 0,
            });
            let base = match record.unadorned() {
                Element::Repeated { element, .. } => element.unadorned(),
                other => other,
            };
            if matches!(base, Element::Text { .. }) {
                row.texts += 1;
            } else {
                row.shapes += 1;
            }
            if table.len() > 100_000 {
                return Err(Error::invalid("layer review exceeds 100000 pairs"));
            }
            Ok(wanted.contains(&layer))
        };
        let (layout, format) = ReadOptions {
            layers: None,
            oas_budget_bytes: budget,
        }
        .read_bounded_cells(input, false, None, &mut filter, Some(budget))?;
        if let Some(tag) = wanted.iter().find(|tag| !table.contains_key(tag)) {
            return Err(Error::invalid(format!(
                "selected layer {}/{} is absent from this layout",
                tag.number, tag.datatype
            )));
        }
        let dbu_nm = layout.dbu_meters * 1e9;
        if !dbu_nm.is_finite() {
            return Err(Error::invalid("invalid DBU in nm"));
        }
        let scan = Self {
            format: match format {
                Format::Gdsii => "gds",
                Format::Oasis => "oas",
            },
            dbu_nm,
            cells: layout.cells.len(),
            top_cells: layout.summary().top_cells,
            references,
            layers: table.into_values().collect(),
        };
        Ok((layout, scan))
    }
}
