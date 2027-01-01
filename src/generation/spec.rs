//! The version 1 JSON language shared by create and generation.
use super::mask::{ImageReport, ImageSpec};
use crate::{Array, Element, Error, Layer, Layout, Point, Repetition, Result, Transform};
use serde::{Deserialize, Serialize};
use std::io::Read;

#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub(super) struct LayoutSpec {
    version: u32,
    name: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    dbu_nm: Option<f64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    dbu_meters: Option<f64>,
    cells: Vec<CellSpec>,
}

#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct CellSpec {
    name: String,
    #[serde(default)]
    elements: Vec<ElementSpec>,
}

#[derive(Deserialize, Serialize)]
#[serde(tag = "kind", rename_all = "snake_case", deny_unknown_fields)]
enum ElementSpec {
    Image(ImageSpec),
    Rectangle {
        layer: (u32, u32),
        corner1: [i64; 2],
        corner2: [i64; 2],
    },
    Polygon {
        layer: (u32, u32),
        points: Vec<[i64; 2]>,
    },
    Path {
        layer: (u32, u32),
        points: Vec<[i64; 2]>,
        width: i64,
    },
    Circle {
        layer: (u32, u32),
        center: [i64; 2],
        radius: u64,
    },
    Text {
        layer: (u32, u32),
        origin: [i64; 2],
        text: String,
    },
    Reference {
        target: String,
        origin: [i64; 2],
        #[serde(default)]
        angle_deg: f64,
        #[serde(default)]
        reflect_x: bool,
        #[serde(skip_serializing_if = "Option::is_none")]
        magnification: Option<f64>,
        #[serde(skip_serializing_if = "Option::is_none")]
        array: Option<ArraySpec>,
    },
}

#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct ArraySpec {
    columns: u32,
    rows: u32,
    column_step: [i64; 2],
    row_step: [i64; 2],
}

impl From<ArraySpec> for Repetition {
    fn from(spec: ArraySpec) -> Self {
        Self::Regular(Array {
            columns: spec.columns,
            rows: spec.rows,
            column_step: point(spec.column_step),
            row_step: point(spec.row_step),
        })
    }
}

fn point([x, y]: [i64; 2]) -> Point {
    Point { x, y }
}

fn layer((number, datatype): (u32, u32)) -> Layer {
    Layer { number, datatype }
}

impl TryFrom<ElementSpec> for Element {
    type Error = Error;

    fn try_from(spec: ElementSpec) -> Result<Self> {
        Ok(match spec {
            ElementSpec::Image(_) => {
                return Err(Error::invalid(
                    "image elements require generate and a PNG or JPEG input",
                ));
            }
            ElementSpec::Rectangle {
                layer: tag,
                corner1,
                corner2,
            } => Self::Polygon {
                layer: layer(tag),
                points: crate::geometry::rectangle(point(corner1), point(corner2))?,
            },
            ElementSpec::Polygon { layer: tag, points } => Self::Polygon {
                layer: layer(tag),
                points: points.into_iter().map(point).collect(),
            },
            ElementSpec::Path {
                layer: tag,
                points,
                width,
            } => Self::Path {
                layer: layer(tag),
                points: points.into_iter().map(point).collect(),
                width,
            },
            ElementSpec::Circle {
                layer: tag,
                center,
                radius,
            } => Self::Circle {
                layer: layer(tag),
                center: point(center),
                radius,
            },
            ElementSpec::Text {
                layer: tag,
                origin,
                text,
            } => Self::Text {
                layer: layer(tag),
                origin: point(origin),
                text,
                text_reference: None,
                style: None,
            },
            ElementSpec::Reference {
                target,
                origin,
                angle_deg,
                reflect_x,
                magnification,
                array,
            } => Self::Reference {
                cell: target,
                origin: point(origin),
                transform: Transform {
                    angle_deg,
                    reflect_x,
                    magnification: magnification.unwrap_or(1.0),
                },
                array: array.map(Repetition::from),
            },
        })
    }
}

impl LayoutSpec {
    pub(super) fn parse(reader: impl Read) -> Result<Self> {
        let spec: Self = serde_json::from_reader(reader)
            .map_err(|err| Error::invalid(format!("invalid JSON layout specification: {err}")))?;
        if spec.version != 1 {
            return Err(Error::invalid(format!(
                "unsupported layout specification version {}",
                spec.version
            )));
        }
        Ok(spec)
    }

    fn empty_layout(&self) -> Result<Layout> {
        let dbu_meters = match (self.dbu_nm, self.dbu_meters) {
            (Some(nm), None) => nm / 1e9,
            (None, Some(meters)) => meters,
            _ => {
                return Err(Error::invalid(
                    "layout specification requires either dbu_nm or dbu_meters",
                ));
            }
        };
        Layout::new(&self.name, dbu_meters)
    }

    /// Additional restrictions only for the bounded, single-root generator.
    pub(super) fn check_request(&self, has_image: bool) -> Result<()> {
        self.empty_layout()?;
        if self.cells.is_empty() || self.cells.len() > super::MAX_CELLS {
            return Err(Error::invalid(format!(
                "expected 1..={} cells",
                super::MAX_CELLS
            )));
        }
        let mut images = 0;
        for cell in &self.cells {
            for (index, element) in cell.elements.iter().enumerate() {
                let invalid = |reason| {
                    Error::invalid(format!("cell {:?}, element {index}: {reason}", cell.name))
                };
                match element {
                    ElementSpec::Image(image) => {
                        images += 1;
                        if !(1..=i64::MAX as u64).contains(&image.pixel_size) {
                            return Err(invalid(
                                "pixel_size must be a positive signed 64-bit DBU value",
                            ));
                        }
                    }
                    ElementSpec::Circle { radius, .. }
                        if !(1..=i64::MAX as u64).contains(radius) =>
                    {
                        return Err(invalid("radius must be a positive signed 64-bit DBU value"));
                    }
                    ElementSpec::Reference {
                        angle_deg,
                        magnification,
                        array,
                        ..
                    } => {
                        // Keep preview bounds exact without ever flattening a repeated polygon.
                        if angle_deg % 90.0 != 0.0 || magnification.unwrap_or(1.0) != 1.0 {
                            return Err(invalid(
                                "generate requires unit scale and quarter turns; use create for other transforms",
                            ));
                        }
                        if let Some(a) = array {
                            if a.columns == 0 || a.rows == 0 || (a.columns == 1 && a.rows == 1) {
                                return Err(invalid(
                                    "use positive columns and rows; omit array for a single instance",
                                ));
                            }
                            if (a.columns > 1 && a.column_step == [0, 0])
                                || (a.rows > 1 && a.row_step == [0, 0])
                            {
                                return Err(invalid("repeated axes need nonzero step vectors"));
                            }
                        }
                    }
                    _ => {}
                }
            }
        }
        if images != usize::from(has_image) {
            return Err(Error::invalid(
                "provide exactly one PNG or JPEG for one image element, or omit both",
            ));
        }
        Ok(())
    }

    pub(super) fn build(
        self,
        image: Option<&[u8]>,
        limit: usize,
    ) -> Result<(Layout, Option<ImageReport>)> {
        let mut layout = self.empty_layout()?;
        let mut report = None;
        for cell in self.cells {
            let definition = layout.add_cell(cell.name)?;
            for (i, spec) in cell.elements.into_iter().enumerate() {
                let context = |err: Error| {
                    Error::invalid(format!("cell {:?}, element {i}: {err}", definition.name))
                };
                if let (ElementSpec::Image(mask), Some(bytes)) = (&spec, image) {
                    let (rectangles, info) = mask
                        .convert(bytes, &definition.name, limit)
                        .map_err(context)?;
                    definition.elements.extend(rectangles);
                    report = Some(info);
                } else {
                    definition
                        .elements
                        .push(Element::try_from(spec).map_err(context)?);
                }
            }
        }
        Ok((layout, report))
    }
}
