//! Preview a single-root OASIS design, then publish its checked bytes to a new file.
//!
//! The agent translates free-form requests to version 1 JSON. Short bilingual
//! array and image requests also work offline with [Request::from_prompt].
//! No paths, network access or executable expressions occur in a specification.
//!
//! ```
//! use layouttk::generation::{Request, DEFAULT_LIMIT};
//! let request = Request::from_prompt(
//!     "Create a 3x2 array of rectangles on layer 7/0, size 80x40 nm, pitch 200x120 nm"
//! )?;
//! let result = request.generate(None, DEFAULT_LIMIT, layouttk::DEFAULT_OAS_BUDGET)?;
//! assert_eq!(result.report().bounds, Some([[0, 0], [480, 160]]));
//! assert_eq!(result.report().audit.layers[0].placed_shapes, 6);
//! # Ok::<(), layouttk::Error>(())
//! ```
pub mod mask;
mod prompt;
mod spec;

use crate::hierarchy::audit::Audit;
use crate::{Element, Error, Format, Layout, Point, ReadOptions, Repetition, Result, Transform};
use serde::Serialize;
use sha2::{Digest, Sha256};
use spec::LayoutSpec;
use std::io::Read;
use std::path::Path;

pub const MAX_SPEC_BYTES: usize = 1024 * 1024;
pub const MAX_PROMPT_BYTES: usize = 4096;
pub const MAX_CELLS: usize = 256;
pub const MAX_LAYERS: usize = 256;
pub const DEFAULT_LIMIT: usize = crate::hierarchy::DEFAULT_EXPANSION_LIMIT;

/// Machine-readable request limits shared by the CLI, Python, Flow and MCP.
/// A server may further restrict image bytes, placements and readback memory.
pub fn limits() -> std::collections::BTreeMap<&'static str, usize> {
    [
        ("max_spec_bytes", MAX_SPEC_BYTES),
        ("max_prompt_bytes", MAX_PROMPT_BYTES),
        ("max_cells", MAX_CELLS),
        ("max_layers", MAX_LAYERS),
        ("max_image_bytes", mask::MAX_IMAGE_BYTES),
        ("max_pixels", mask::MAX_PIXELS),
        ("max_side", mask::MAX_SIDE),
        ("max_rectangles", mask::MAX_RECTANGLES),
        ("default_limit", DEFAULT_LIMIT),
        ("default_oas_budget_bytes", crate::DEFAULT_OAS_BUDGET),
    ]
    .into()
}

/// Parse the original `layouttk create` JSON format without imposing the
/// single-root, image, placement or output restrictions of [Request].
pub fn read_spec(reader: impl Read) -> Result<Layout> {
    LayoutSpec::parse(reader)?
        .build(None, usize::MAX)
        .map(|(layout, _)| layout)
}

fn digest(bytes: &[u8]) -> String {
    hex(&Sha256::digest(bytes))
}

fn hex(bytes: &[u8]) -> String {
    use std::fmt::Write;
    let mut s = String::with_capacity(bytes.len() * 2);
    for byte in bytes {
        write!(&mut s, "{byte:02x}").expect("writing to a String");
    }
    s
}

fn json_error(error: serde_json::Error) -> Error {
    Error::invalid(error.to_string())
}

// OASIS one-dimensional repetitions store only the active step. A skewed
// row vector may be decoded as a column vector without changing any placement.
fn linear_reference(e: &Element) -> Option<(&str, Point, Transform, u32, Point)> {
    let Element::Reference {
        cell,
        origin,
        transform,
        array: Some(Repetition::Regular(a)),
    } = e
    else {
        return None;
    };
    let (count, step) = match (a.columns, a.rows) {
        (1, rows) => (rows, a.row_step),
        (columns, 1) => (columns, a.column_step),
        _ => return None,
    };
    Some((cell, *origin, *transform, count, step))
}

fn check_readback(source: &Layout, actual: &Layout) -> Result<()> {
    if !crate::compatible_dbu(source.dbu_meters, actual.dbu_meters)
        || source.cells.len() != actual.cells.len()
    {
        return Err(Error::invalid(
            "OASIS readback differs in grid or cell count",
        ));
    }
    for (cell, other) in source.cells.iter().zip(&actual.cells) {
        if cell.name != other.name || cell.elements.len() != other.elements.len() {
            return Err(Error::invalid(format!(
                "OASIS readback differs at cell {:?}",
                cell.name
            )));
        }
        for (i, (a, b)) in cell.elements.iter().zip(&other.elements).enumerate() {
            if a != b && !linear_reference(a).is_some_and(|r| Some(r) == linear_reference(b)) {
                return Err(Error::invalid(format!(
                    "OASIS readback differs at cell {:?}, element {i}",
                    cell.name
                )));
            }
        }
    }
    Ok(())
}

/// Parsed design without any file access.
pub struct Request {
    spec: LayoutSpec,
    from_prompt: bool,
}

impl Request {
    /// Parse a declarative layout, including at most one image element.
    pub fn from_json(bytes: &[u8]) -> Result<Self> {
        if bytes.len() > MAX_SPEC_BYTES {
            return Err(Error::invalid("generation specification exceeds 1 MiB"));
        }
        Ok(Self {
            spec: LayoutSpec::parse(bytes)?,
            from_prompt: false,
        })
    }

    /// Interpret a short array or image description. Unknown or ambiguous
    /// clauses are rejected. For multi-layer or custom cells use [Self::from_json].
    pub fn from_prompt(text: &str) -> Result<Self> {
        if text.len() > MAX_PROMPT_BYTES {
            return Err(Error::invalid("generation prompt exceeds 4096 bytes"));
        }
        let spec = serde_json::from_value(prompt::parse(text)?).map_err(json_error)?;
        Ok(Self {
            spec,
            from_prompt: true,
        })
    }

    /// Check request fields and image binding without opening a source or encoding a layout.
    pub fn validate(&self, has_image: bool) -> Result<()> {
        self.spec.check_request(has_image)
    }

    /// Encode and reopen in memory. Limit applies independently to non-root
    /// placements and placed shape/text records. Image bytes never supply paths.
    pub fn generate(
        self,
        image: Option<&[u8]>,
        limit: usize,
        oas_budget_bytes: usize,
    ) -> Result<GeneratedOasis> {
        self.validate(image.is_some())?;
        if limit == 0 || oas_budget_bytes == 0 {
            return Err(Error::invalid(
                "generation limit and OASIS readback budget must be positive",
            ));
        }
        if image.is_some_and(|bytes| bytes.len() > mask::MAX_IMAGE_BYTES) {
            return Err(Error::invalid("image input exceeds 32 MiB"));
        }
        let resolved_spec = self
            .from_prompt
            .then(|| serde_json::to_value(&self.spec))
            .transpose()
            .map_err(json_error)?;
        let canonical = serde_json::to_vec(&self.spec).map_err(json_error)?;
        let mut hash = Sha256::new();
        hash.update((canonical.len() as u64).to_be_bytes());
        hash.update(&canonical);
        if let Some(bytes) = image {
            hash.update(bytes);
        }
        let input_sha256 = hex(&hash.finalize());

        let (layout, image) = self.spec.build(image, limit)?;
        layout.validate()?;
        let summary = layout.summary();
        let [top] = summary.top_cells.as_slice() else {
            return Err(Error::invalid("generate requires exactly one top cell"));
        };
        if summary.layers.is_empty() || summary.layers.len() > MAX_LAYERS {
            return Err(Error::invalid(format!(
                "generate requires 1..={MAX_LAYERS} layer pairs"
            )));
        }
        let audit = layout.audit(top, &[], None, limit, 0)?;
        let placements: u128 = audit.cells.iter().map(|c| u128::from(c.placements)).sum();
        let records: u128 = audit
            .layers
            .iter()
            .map(|l| u128::from(l.placed_shapes) + u128::from(l.placed_texts))
            .sum();
        if placements - 1 > limit as u128 || records > limit as u128 {
            return Err(Error::invalid(format!(
                "generation exceeds placement or record limit {limit}"
            )));
        }
        let mut bytes = Vec::new();
        crate::write_to(&layout, &mut bytes, Format::Oasis)?;
        let restored = ReadOptions {
            layers: None,
            oas_budget_bytes,
        }
        .read_from(bytes.as_slice())?;
        check_readback(&layout, &restored)?;
        let bounds = restored
            .bounds_in(top, None, limit, 0.25)?
            .map(|(lo, hi)| [[lo.x, lo.y], [hi.x, hi.y]]);
        let report = Report {
            input_sha256,
            sha256: digest(&bytes),
            size_bytes: bytes.len(),
            audit,
            bounds,
            image,
            resolved_spec,
        };
        Ok(GeneratedOasis {
            layout: restored,
            bytes,
            report,
        })
    }
}

/// Coordinates in bounds are placed material in the root cell. The image
/// dimensions and origin refer to the unplaced, untrimmed pixel grid.
#[derive(Serialize)]
pub struct Report {
    pub input_sha256: String,
    pub sha256: String,
    pub size_bytes: usize,
    pub audit: Audit,
    pub bounds: Option<[[i64; 2]; 2]>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub image: Option<mask::ImageReport>,
    /// Replayable v1 request returned for the offline prompt shorthand.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub resolved_spec: Option<serde_json::Value>,
}

/// The decoded layout and the identical bytes used for preview and publication.
pub struct GeneratedOasis {
    layout: Layout,
    bytes: Vec<u8>,
    report: Report,
}

impl GeneratedOasis {
    pub fn report(&self) -> &Report {
        &self.report
    }

    pub fn as_bytes(&self) -> &[u8] {
        &self.bytes
    }

    pub fn into_layout(self) -> Layout {
        self.layout
    }

    pub fn check_input(&self, expected: &str) -> Result<()> {
        if self.report.input_sha256 != expected {
            return Err(Error::invalid("generation input fingerprint mismatch"));
        }
        Ok(())
    }

    /// Atomically publish the previewed bytes. Never replace an existing path.
    pub fn save_new(&self, path: impl AsRef<Path>) -> Result<()> {
        let path = path.as_ref();
        let suffix = if path
            .extension()
            .is_some_and(|s| s.eq_ignore_ascii_case("oasis"))
        {
            "oasis"
        } else {
            "oas"
        };
        crate::layer_view::save_new(path, suffix, &self.bytes)
    }
}
