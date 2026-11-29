use layouttk::{Array, Element, Error, Layer, Layout, Point, Repetition, Transform};
use serde::Deserialize;
use std::io::Read;

pub(super) const EXAMPLE: &str = "Example: layouttk create input.json chip.oas\nUse --help for the full JSON example and element fields.";

pub(super) const HELP: &str = r#"Example: layouttk create input.json chip.oas
Save this JSON as input.json, or pass - as the input filename and send it on stdin:
{"version":1,"name":"MASK","dbu_nm":1,"cells":[{"name":"TOP","elements":[{"kind":"rectangle","layer":[7,0],"corner1":[0,0],"corner2":[100,40]}]}]}

The file uses version 1, a library name and an array of named cells. Use a positive
dbu_nm (nanometres per integer grid step) or the legacy dbu_meters, one field only.
A cell may omit elements to stay empty. References can point to cells defined later.
Coordinates and dimensions below are integer DBU. A layer is [layer, datatype].

Element kind and required fields:
  rectangle: layer, corner1, corner2 (opposite [x,y] corners)
  polygon:   layer, points (at least 3 [x,y] vertices, closing edge is implicit)
  path:      layer, points, width (nonnegative, flush ends)
  circle:    layer, center, radius (requires OASIS output)
  text:      layer (second number is texttype), origin, text
  reference: target (cell name), origin. Optional angle_deg (counterclockwise,
             default 0), reflect_x (before rotation, default false), magnification
             (default 1) and array {columns, rows, column_step, row_step}.
             Array step vectors are [x,y] in the containing cell's coordinates.

Output is quiet on success. Inspect the result with layouttk inventory chip.oas.
Use model import for typed properties, styled text and other stored element forms.
If encoding fails, an existing output file stays intact."#;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct LayoutSpec {
    version: u32,
    name: String,
    dbu_nm: Option<f64>,
    dbu_meters: Option<f64>,
    cells: Vec<CellSpec>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct CellSpec {
    name: String,
    #[serde(default)]
    elements: Vec<ElementSpec>,
}

#[derive(Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case", deny_unknown_fields)]
enum ElementSpec {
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
        magnification: Option<f64>,
        array: Option<ArraySpec>,
    },
}

#[derive(Deserialize)]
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

    fn try_from(spec: ElementSpec) -> Result<Self, Error> {
        Ok(match spec {
            ElementSpec::Rectangle {
                layer: tag,
                corner1,
                corner2,
            } => Self::Polygon {
                layer: layer(tag),
                points: layouttk::geometry::rectangle(point(corner1), point(corner2))?,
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

pub(super) fn read(reader: impl Read) -> Result<Layout, Box<dyn std::error::Error>> {
    let spec: LayoutSpec = serde_json::from_reader(reader)
        .map_err(|err| format!("invalid JSON layout specification: {err}"))?;
    if spec.version != 1 {
        return Err(format!("unsupported layout specification version {}", spec.version).into());
    }
    let dbu_meters = match (spec.dbu_nm, spec.dbu_meters) {
        (Some(nm), None) => nm / 1e9,
        (None, Some(meters)) => meters,
        _ => return Err("layout specification requires either dbu_nm or dbu_meters".into()),
    };
    let mut layout = Layout::new(spec.name, dbu_meters)?;
    for cell in spec.cells {
        let definition = layout.add_cell(cell.name)?;
        definition.elements = cell
            .elements
            .into_iter()
            .enumerate()
            .map(|(i, spec)| {
                Element::try_from(spec)
                    .map_err(|err| format!("cell {:?}, element {i}: {err}", definition.name))
            })
            .collect::<Result<_, _>>()?;
    }
    Ok(layout)
}
