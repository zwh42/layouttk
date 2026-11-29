use clap::{Args, Subcommand};
use layouttk::geometry::{self, Axis, BooleanOp, Join, Ring, Sampling};
use layouttk::paths::{self, Vec2};
use layouttk::{Point, Transform};
use serde::Deserialize;
use std::path::PathBuf;

use std::io::BufRead;

use super::{CliResult, Output, read_json};

#[derive(Args)]
pub(super) struct Input {
    /// JSON request file. Pass - to read the request from stdin.
    #[arg(value_name = "REQUEST.json|-")]
    path: PathBuf,
}

#[derive(Subcommand)]
pub(super) enum Command {
    /// Combine polygon contours by union, intersection, difference or XOR.
    #[command(
        after_help = r#"JSON: {"op":"difference","subject":[[[0,0],[10,0],[10,10],[0,10]]],"clip":[[[2,2],[8,2],[8,8],[2,8]]]}
Choose union, intersection, difference (subject minus clip), or xor. clip defaults to an empty list.
Points are [x,y] in integer DBU. Use counterclockwise outer rings and clockwise holes.
report.result is a list of rings with the same winding convention."#
    )]
    Boolean(Input),
    /// Grow or shrink a filled region by a signed distance in DBU.
    #[command(
        after_help = r#"JSON: {"polygons":[[[0,0],[10,0],[10,10],[0,10]]],"distance":2,"join":"round"}
Positive distance grows and negative distance shrinks, in DBU.
Optional: join (miter by default, bevel, square, or round), miter_limit (default 2),
and tolerance (default 0.25 DBU). report.result is a list of rings."#
    )]
    Offset(Input),
    /// Split a region at sorted X or Y positions.
    #[command(
        after_help = r#"JSON: {"polygons":[[[0,0],[10,0],[10,10],[0,10]]],"positions":[4,6],"axis":"x"}
positions must be sorted integer DBU, along axis "x" or "y".
report.result holds the strips in order, with one more strip than cut positions."#
    )]
    Slice(Input),
    /// Test points against a filled region.
    #[command(
        after_help = r#"JSON: {"points":[[5,5],[15,5]],"polygons":[[[0,0],[10,0],[10,10],[0,10]]]}
Coordinates are integer DBU. include_boundary defaults to true.
report.result is a boolean per point, in input order."#
    )]
    Inside(Input),
    /// Split a region with holes into independent filled polygons.
    #[command(
        after_help = r#"JSON: {"polygons":[[[0,0],[10,0],[10,10],[0,10]]],"max_points":3}
max_points must be at least 3. Coordinates are integer DBU.
report.result contains independently filled polygons suitable for inserting into a layout."#
    )]
    Fracture(Input),
    /// Construct an axis-aligned rectangle.
    #[command(after_help = r#"JSON: {"corner1":[0,0],"corner2":[100,40]}
Provide opposite corners in integer DBU. report.result is one counterclockwise ring."#)]
    Rectangle(Input),
    /// Sample an ellipse on the integer grid.
    #[command(
        after_help = r#"JSON: {"center":[0,0],"radii":[50,30],"tolerance":0.25}
Radii are positive X and Y distances in DBU. tolerance defaults to 0.25 DBU.
report.result is one ring rounded to the integer grid."#
    )]
    Ellipse(Input),
    /// Make a solid or annular elliptical sector.
    #[command(
        after_help = r#"JSON: {"center":[0,0],"outer":[50,30],"inner":[40,20],"start_deg":0,"sweep_deg":90}
outer and optional inner are [x_radius,y_radius] in DBU. Omit inner for solid material.
Positive sweep angles go counterclockwise, up to 360 degrees. Use either tolerance
(default 0.25 DBU) or vertices for a fixed sample count. report.result is a list of rings."#
    )]
    EllipticSector(Input),
    /// Construct a regular polygon by center, radius, and number of sides.
    #[command(
        after_help = r#"JSON: {"center":[0,0],"radius":50,"sides":6,"angle_deg":0}
Use positive radius in DBU and at least three sides. angle_deg defaults to 0.
report.result is one ring on the integer grid."#
    )]
    RegularPolygon(Input),
    /// Round polygon corners using a shared radius or one radius per vertex.
    #[command(
        after_help = r#"JSON: {"points":[[0,0],[10,0],[10,10],[0,10]],"radius":2}
Use a nonnegative radius in DBU or a radius per unclosed contour vertex.
tolerance defaults to 0.25 DBU. report.result is a ring on the integer grid."#
    )]
    Fillet(Input),
    /// Reflect, rotate, magnify, or move a point list.
    #[command(
        after_help = r#"JSON: {"points":[[10,20]],"origin":[0,0],"translation":[5,0],"angle_deg":90}
Reflect about local X if reflect_x is true, magnify, rotate counterclockwise about origin,
then translate. Coordinates are integer DBU. origin and translation default to [0,0],
angle_deg to 0, magnification to 1, and reflect_x to false. report.result is a point list."#
    )]
    Transform(Input),
    /// Scale points by independent X and Y factors.
    #[command(after_help = r#"JSON: {"points":[[2,3],[4,6]],"sx":2,"sy":0.5}
Use integer DBU for points and origin. The origin defaults to [0,0].
report.result contains the scaled points rounded to the grid."#)]
    Scale(Input),
    /// Reflect points across the line between two given points.
    #[command(after_help = r#"JSON: {"points":[[10,20]],"a":[0,0],"b":[0,45]}
Use distinct points a and b on the mirror line. All coordinates are integer DBU.
report.result contains the reflected points rounded to the grid."#)]
    Mirror(Input),
    /// Turn text into filled mask polygons using the built-in vector font.
    #[command(
        after_help = r#"JSON: {"text":"CHIP 1","size":90,"origin":[0,0],"angle_deg":0,"horizontal":true}
size is the nominal character height in DBU. origin defaults to [0,0], angle_deg to 0,
and horizontal to true. Unsupported characters leave a blank. report.result is a list of rings."#
    )]
    PolygonText(Input),
    /// Sample a Bézier from continuous control points.
    #[command(
        after_help = r#"JSON: {"controls":[[0,0],[30,50],[100,0]],"tolerance":0.25}
Provide 2 to 256 control points in continuous DBU. tolerance defaults to 0.25 DBU.
report.result is an ordered list of [parameter,[x,y]] samples from parameter 0 to 1."#
    )]
    Bezier(Input),
    /// Build a continuous centerline from line, Bézier, arc, and spline sections.
    #[command(
        after_help = r#"JSON: {"start":[0,0],"segments":[{"kind":"line","end":[40,0]},{"kind":"turn","radius":20,"angle_deg":90}]}
Sections: line (end), bezier (controls), smooth_cubic (second,end), smooth_quadratic (end),
arc (radii,initial_deg,final_deg,rotation_deg), turn (radius,angle_deg),
interpolate (knots, options), sampled (points). Arc rotation_deg defaults to 0.
See geometry hobby --help for interpolation options. tolerance defaults to 0.25 DBU.
report.result contains points and endpoint in continuous DBU, plus heading_deg."#
    )]
    Curve(Input),
    /// Compute the two Bézier control points for each span of a Hobby spline.
    #[command(after_help = r#"JSON: {"points":[[0,0],[20,30],[40,0]]}
Optional options object: angles_deg (per point, null for automatic), tension_in, tension_out,
initial_curl, final_curl, cycle. Angles and tension arrays include the first point.
Angles default to automatic, tension and curl to 1, and cycle to false.
report.result contains two continuous [x,y] Bézier controls per span."#)]
    Hobby(Input),
    /// Build filled polygons for several path tracks with separate layer and width profiles.
    #[command(
        after_help = r#"JSON: {"start":[0,0],"tracks":[{"layer":"7/0","width":2}],"sections":[{"samples":[[0,[0,0]],[1,[50,0]]],"ends":[[4,0]]}]}
Each sample is [t,[x,y]]. Each section provides one of profiles (one [width,offset] pair per sample and track)
or ends (one [ending_width,ending_offset] per track). Tracks accept width, offset, join, cap, tolerance and miter_limit.
Samples must increase from t=0 to t=1. Widths and offsets are in continuous DBU.
Set robust to true to resolve rail intersections at section joins. report.result contains
stored polygon records suitable for edit add_element. See geometry stroke --help for styles."#
    )]
    BuildPath(Input),
    /// Sample an elliptical arc from its starting point.
    #[command(
        after_help = r#"JSON: {"start":[10,0],"radii":[10,5],"initial_deg":0,"final_deg":90}
Use positive X and Y radii in continuous DBU. The arc starts at start.
rotation_deg defaults to 0 and tolerance to 0.25 DBU. report.result contains [parameter,[x,y]] samples."#
    )]
    Arc(Input),
    /// Sample and round a continuous bend between three points.
    #[command(after_help = r#"JSON: {"a":[0,0],"b":[20,0],"c":[20,20],"radius":5}
The bend rounds the corner at b, between a and c. tolerance defaults to 0.25 DBU.
report.result contains continuous [x,y] coordinates in DBU."#)]
    PathFillet(Input),
    /// Compute a laterally displaced path spine.
    #[command(after_help = r#"JSON: {"points":[[0,0],[10,0]],"offsets":[2,2]}
Offsets are in continuous DBU, positive to the left of the spine.
Provide one per vertex or two per segment. report.result is the displaced point list."#)]
    OffsetSpine(Input),
    /// Snap continuous coordinates to the integer grid.
    #[command(after_help = r#"JSON: {"points":[[0.3,0.6],[10.1,20.5]]}
Input is continuous DBU. report.result has integer coordinates, with half-grid ties away from zero."#)]
    Snap(Input),
    /// Turn a variable-width path into a polygon.
    #[command(
        after_help = r#"JSON: {"points":[[0,0],[50,20],[100,20]],"widths":[3,6,6],"offsets":[0,0,2]}
Widths and offsets are in continuous DBU, per vertex or two per segment. Positive offset goes left.
join: natural (default), miter, bevel, round, or smooth.
cap: flush (default), extended, round, smooth, or {"custom":[begin,end]}.
tolerance defaults to 0.25 DBU and miter_limit to 2. report.result is one ring on the integer grid."#
    )]
    Stroke(Input),
    /// Turn sampled sections with separate width and offset profiles into a polygon.
    #[command(
        after_help = r#"JSON: {"sections":[{"points":[[0,0],[20,20]],"widths":[4,6],"offsets":[0,0]}]}
Each section has points, widths and offsets in continuous DBU. Style fields match stroke.
max_evals defaults to 8000000 intersection tests at each section boundary and side.
report.result is one ring on the integer grid."#
    )]
    RobustStroke(Input),
}

#[derive(Clone, Copy, Deserialize, Default)]
#[serde(from = "[i64; 2]")]
pub(super) struct Coord(pub(super) Point);

impl From<[i64; 2]> for Coord {
    fn from([x, y]: [i64; 2]) -> Self {
        Self(Point { x, y })
    }
}

#[derive(Deserialize)]
#[serde(from = "Vec<Coord>")]
struct Contour(Ring);

impl From<Vec<Coord>> for Contour {
    fn from(points: Vec<Coord>) -> Self {
        Self(points.into_iter().map(|point| point.0).collect())
    }
}

#[derive(Default, Deserialize)]
#[serde(from = "Vec<Contour>")]
struct Contours(Vec<Ring>);

impl From<Vec<Contour>> for Contours {
    fn from(rings: Vec<Contour>) -> Self {
        Self(rings.into_iter().map(|ring| ring.0).collect())
    }
}

#[derive(Clone, Copy, Deserialize)]
#[serde(from = "[f64; 2]")]
struct Continuous(Vec2);

impl From<[f64; 2]> for Continuous {
    fn from([x, y]: [f64; 2]) -> Self {
        Self(Vec2::new(x, y))
    }
}

#[derive(Deserialize)]
#[serde(from = "Vec<Continuous>")]
struct ContinuousPoints(Vec<Vec2>);

impl From<Vec<Continuous>> for ContinuousPoints {
    fn from(points: Vec<Continuous>) -> Self {
        Self(points.into_iter().map(|point| point.0).collect())
    }
}

#[derive(Debug, Deserialize)]
#[serde(rename_all = "snake_case")]
enum PolygonJoin {
    Miter,
    Bevel,
    Square,
    Round,
}

impl From<PolygonJoin> for Join {
    fn from(join: PolygonJoin) -> Self {
        match join {
            PolygonJoin::Miter => Self::Miter,
            PolygonJoin::Bevel => Self::Bevel,
            PolygonJoin::Square => Self::Square,
            PolygonJoin::Round => Self::Round,
        }
    }
}

#[derive(Deserialize)]
#[serde(rename_all = "snake_case")]
enum SliceAxis {
    X,
    Y,
}

fn default_tolerance() -> f64 {
    0.25
}

fn default_miter_limit() -> f64 {
    2.0
}

fn default_join() -> PolygonJoin {
    PolygonJoin::Miter
}

pub(super) fn one() -> f64 {
    1.0
}

pub(super) fn yes() -> bool {
    true
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Boolean {
    op: String,
    subject: Contours,
    #[serde(default)]
    clip: Contours,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Offset {
    polygons: Contours,
    distance: f64,
    #[serde(default = "default_join")]
    join: PolygonJoin,
    #[serde(default = "default_miter_limit")]
    miter_limit: f64,
    #[serde(default = "default_tolerance")]
    tolerance: f64,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Slice {
    polygons: Contours,
    positions: Vec<i64>,
    axis: SliceAxis,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Inside {
    points: Contour,
    polygons: Contours,
    #[serde(default = "yes")]
    include_boundary: bool,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Fracture {
    polygons: Contours,
    max_points: usize,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Rectangle {
    corner1: Coord,
    corner2: Coord,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Ellipse {
    center: Coord,
    radii: (f64, f64),
    #[serde(default = "default_tolerance")]
    tolerance: f64,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Sector {
    center: Coord,
    outer: (f64, f64),
    inner: Option<(f64, f64)>,
    start_deg: f64,
    sweep_deg: f64,
    tolerance: Option<f64>,
    vertices: Option<usize>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct RegularPolygon {
    center: Coord,
    radius: f64,
    sides: usize,
    #[serde(default)]
    angle_deg: f64,
}

#[derive(Deserialize)]
#[serde(untagged)]
enum Radius {
    Uniform(f64),
    PerCorner(Vec<f64>),
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Fillet {
    points: Contour,
    radius: Radius,
    #[serde(default = "default_tolerance")]
    tolerance: f64,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Transformation {
    points: Contour,
    #[serde(default)]
    origin: Coord,
    #[serde(default)]
    translation: Coord,
    #[serde(default)]
    angle_deg: f64,
    #[serde(default = "one")]
    magnification: f64,
    #[serde(default)]
    reflect_x: bool,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Scale {
    points: Contour,
    sx: f64,
    sy: f64,
    #[serde(default)]
    origin: Coord,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Mirror {
    points: Contour,
    a: Coord,
    b: Coord,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct PolygonText {
    text: String,
    size: f64,
    #[serde(default)]
    origin: Coord,
    #[serde(default)]
    angle_deg: f64,
    #[serde(default = "yes")]
    horizontal: bool,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Bezier {
    controls: ContinuousPoints,
    #[serde(default = "default_tolerance")]
    tolerance: f64,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Curve {
    start: Continuous,
    segments: Vec<CurveSegment>,
    #[serde(default = "default_tolerance")]
    tolerance: f64,
}

#[derive(Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case", deny_unknown_fields)]
enum CurveSegment {
    Line {
        end: Continuous,
    },
    Bezier {
        controls: ContinuousPoints,
    },
    SmoothCubic {
        second: Continuous,
        end: Continuous,
    },
    SmoothQuadratic {
        end: Continuous,
    },
    Arc {
        radii: Continuous,
        initial_deg: f64,
        final_deg: f64,
        #[serde(default)]
        rotation_deg: f64,
    },
    Turn {
        radius: f64,
        angle_deg: f64,
    },
    Interpolate {
        knots: ContinuousPoints,
        options: Option<SplineOptions>,
    },
    Sampled {
        points: ContinuousPoints,
    },
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Hobby {
    points: ContinuousPoints,
    options: Option<SplineOptions>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct SplineOptions {
    angles_deg: Option<Vec<Option<f64>>>,
    tension_in: Option<Vec<f64>>,
    tension_out: Option<Vec<f64>>,
    #[serde(default = "one")]
    initial_curl: f64,
    #[serde(default = "one")]
    final_curl: f64,
    #[serde(default)]
    cycle: bool,
}

impl Default for SplineOptions {
    fn default() -> Self {
        Self {
            angles_deg: None,
            tension_in: None,
            tension_out: None,
            initial_curl: 1.0,
            final_curl: 1.0,
            cycle: false,
        }
    }
}

impl SplineOptions {
    fn run<T>(
        self,
        n: usize,
        action: impl FnOnce(paths::HobbyOptions<'_>) -> layouttk::Result<T>,
    ) -> layouttk::Result<T> {
        let angles = self
            .angles_deg
            .unwrap_or_else(|| vec![None; n])
            .into_iter()
            .map(|a| a.map(f64::to_radians))
            .collect::<Vec<_>>();
        let tension_in = self.tension_in.unwrap_or_else(|| vec![1.0; n]);
        let tension_out = self.tension_out.unwrap_or_else(|| vec![1.0; n]);
        action(paths::HobbyOptions {
            angles: &angles,
            tension_in: &tension_in,
            tension_out: &tension_out,
            initial_curl: self.initial_curl,
            final_curl: self.final_curl,
            cycle: self.cycle,
        })
    }
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct BuildPath {
    start: Continuous,
    tracks: Vec<Track>,
    sections: Vec<BuildSection>,
    #[serde(default)]
    robust: bool,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Track {
    layer: String,
    width: f64,
    #[serde(default)]
    offset: f64,
    #[serde(default)]
    join: PathJoin,
    #[serde(default)]
    cap: PathCap,
    #[serde(default = "default_tolerance")]
    tolerance: f64,
    #[serde(default = "default_miter_limit")]
    miter_limit: f64,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct BuildSection {
    samples: Vec<(f64, Continuous)>,
    profiles: Option<Vec<Vec<(f64, f64)>>>,
    ends: Option<Vec<(f64, f64)>>,
}

fn centerline(request: Curve) -> CliResult<serde_json::Value> {
    let mut curve = paths::Curve::new(request.start.0, request.tolerance)?;
    for step in request.segments {
        match step {
            CurveSegment::Line { end } => {
                curve.line_to(end.0)?;
            }
            CurveSegment::Bezier { controls } => {
                curve.bezier_to(&controls.0)?;
            }
            CurveSegment::SmoothCubic { second, end } => {
                curve.smooth_cubic_to(second.0, end.0)?;
            }
            CurveSegment::SmoothQuadratic { end } => {
                curve.smooth_quadratic_to(end.0)?;
            }
            CurveSegment::Arc {
                radii,
                initial_deg,
                final_deg,
                rotation_deg,
            } => {
                curve.arc(
                    radii.0,
                    initial_deg.to_radians(),
                    final_deg.to_radians(),
                    rotation_deg.to_radians(),
                )?;
            }
            CurveSegment::Turn { radius, angle_deg } => {
                curve.turn(radius, angle_deg.to_radians())?;
            }
            CurveSegment::Interpolate { knots, options } => {
                options.unwrap_or_default().run(knots.0.len() + 1, |opts| {
                    curve.interpolate(&knots.0, &opts).map(|_| ())
                })?;
            }
            CurveSegment::Sampled { points } => {
                for point in points.0 {
                    curve.line_to(point)?;
                }
            }
        }
    }
    let points: Vec<_> = curve.points().iter().map(|p| [p.x, p.y]).collect();
    let end = curve.endpoint();
    Ok(
        serde_json::json!({"points": points, "endpoint": [end.x, end.y], "heading_deg": curve.heading().to_degrees()}),
    )
}

fn multitrack(request: BuildPath) -> CliResult<Vec<layouttk::Element>> {
    let tracks = request
        .tracks
        .into_iter()
        .map(|track| {
            Ok(paths::Track {
                layer: super::parse_layer(&track.layer)?,
                width: track.width,
                offset: track.offset,
                style: style(track.join, track.cap, track.tolerance, track.miter_limit),
            })
        })
        .collect::<CliResult<Vec<_>>>()?;
    let mut builder = paths::PathBuilder::new(request.start.0, &tracks)?;
    for section in request.sections {
        let samples: Vec<_> = section.samples.into_iter().map(|(t, p)| (t, p.0)).collect();
        if samples.first().map(|s| s.0) != Some(0.0)
            || samples.last().map(|s| s.0) != Some(1.0)
            || samples.windows(2).any(|w| w[0].0 >= w[1].0)
        {
            return Err("section sample parameters must increase from 0 to 1".into());
        }
        match (section.profiles, section.ends) {
            (Some(values), None) => {
                builder.append(&samples, &values)?;
            }
            (None, Some(values)) => {
                builder.taper(&samples, &values)?;
            }
            _ => return Err("supply profiles or ends for each path section".into()),
        }
    }
    Ok(builder.polygons(request.robust)?)
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Arc {
    start: Continuous,
    radii: Continuous,
    initial_deg: f64,
    final_deg: f64,
    #[serde(default)]
    rotation_deg: f64,
    #[serde(default = "default_tolerance")]
    tolerance: f64,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Bend {
    a: Continuous,
    b: Continuous,
    c: Continuous,
    radius: f64,
    #[serde(default = "default_tolerance")]
    tolerance: f64,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct OffsetSpine {
    points: ContinuousPoints,
    offsets: Vec<f64>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Snap {
    points: ContinuousPoints,
}

#[derive(Default, Deserialize)]
#[serde(rename_all = "snake_case")]
enum PathJoin {
    Miter,
    #[default]
    Natural,
    Bevel,
    Round,
    Smooth,
}

#[derive(Default, Deserialize)]
#[serde(rename_all = "snake_case")]
enum PathCap {
    #[default]
    Flush,
    Extended,
    Round,
    Smooth,
    Custom(f64, f64),
}

fn style(join: PathJoin, cap: PathCap, tolerance: f64, miter_limit: f64) -> paths::StrokeStyle {
    paths::StrokeStyle {
        join: match join {
            PathJoin::Miter => paths::Join::Miter,
            PathJoin::Natural => paths::Join::Natural,
            PathJoin::Bevel => paths::Join::Bevel,
            PathJoin::Round => paths::Join::Round,
            PathJoin::Smooth => paths::Join::Smooth,
        },
        cap: match cap {
            PathCap::Flush => paths::Cap::Flush,
            PathCap::Extended => paths::Cap::Extended,
            PathCap::Round => paths::Cap::Round,
            PathCap::Smooth => paths::Cap::Smooth,
            PathCap::Custom(a, b) => paths::Cap::Custom(a, b),
        },
        tolerance,
        miter_limit,
    }
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Stroke {
    points: ContinuousPoints,
    widths: Vec<f64>,
    offsets: Vec<f64>,
    #[serde(default)]
    join: PathJoin,
    #[serde(default)]
    cap: PathCap,
    #[serde(default = "default_tolerance")]
    tolerance: f64,
    #[serde(default = "default_miter_limit")]
    miter_limit: f64,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Section {
    points: ContinuousPoints,
    widths: Vec<f64>,
    offsets: Vec<f64>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct RobustStroke {
    sections: Vec<Section>,
    max_evals: Option<usize>,
    #[serde(default)]
    join: PathJoin,
    #[serde(default)]
    cap: PathCap,
    #[serde(default = "default_tolerance")]
    tolerance: f64,
    #[serde(default = "default_miter_limit")]
    miter_limit: f64,
}

fn pairs(ring: Ring) -> Vec<[i64; 2]> {
    ring.into_iter().map(|Point { x, y }| [x, y]).collect()
}

pub(super) fn polygons(rings: geometry::Region) -> Vec<Vec<[i64; 2]>> {
    rings.into_iter().map(pairs).collect()
}

fn continuous(points: Vec<Vec2>) -> Vec<[f64; 2]> {
    points.into_iter().map(|Vec2 { x, y }| [x, y]).collect()
}

fn samples(points: Vec<paths::Sample>) -> Vec<(f64, [f64; 2])> {
    points
        .into_iter()
        .map(|(s, Vec2 { x, y })| (s, [x, y]))
        .collect()
}

fn calculate<T: serde::de::DeserializeOwned, R: serde::Serialize>(
    input: Input,
    stdin: &mut dyn BufRead,
    out: &mut Output<'_>,
    f: impl FnOnce(T) -> CliResult<R>,
) -> CliResult<()> {
    #[derive(serde::Serialize)]
    struct Calculation<T> {
        result: T,
    }
    let result = f(read_json(&input.path, stdin)?)?;
    out.report("ok", Calculation { result })?;
    Ok(())
}

impl Command {
    pub(super) fn run(self, stdin: &mut dyn BufRead, out: &mut Output<'_>) -> CliResult<()> {
        match self {
            Self::Boolean(input) => calculate(input, stdin, out, |r: Boolean| {
                let op: BooleanOp = r.op.parse()?;
                Ok(polygons(geometry::boolean(&r.subject.0, &r.clip.0, op)?))
            }),
            Self::Offset(input) => calculate(input, stdin, out, |r: Offset| {
                Ok(polygons(geometry::offset(
                    &r.polygons.0,
                    r.distance,
                    r.join.into(),
                    r.miter_limit,
                    r.tolerance,
                )?))
            }),
            Self::Slice(input) => calculate(input, stdin, out, |r: Slice| {
                let axis = match r.axis {
                    SliceAxis::X => Axis::X,
                    SliceAxis::Y => Axis::Y,
                };
                let strips = geometry::slice(&r.polygons.0, &r.positions, axis)?;
                Ok(strips.into_iter().map(polygons).collect::<Vec<_>>())
            }),
            Self::Inside(input) => calculate(input, stdin, out, |r: Inside| {
                Ok(geometry::inside(
                    &r.points.0,
                    &r.polygons.0,
                    r.include_boundary,
                )?)
            }),
            Self::Fracture(input) => calculate(input, stdin, out, |r: Fracture| {
                Ok(polygons(geometry::fracture(&r.polygons.0, r.max_points)?))
            }),
            Self::Rectangle(input) => calculate(input, stdin, out, |r: Rectangle| {
                Ok(pairs(geometry::rectangle(r.corner1.0, r.corner2.0)?))
            }),
            Self::Ellipse(input) => calculate(input, stdin, out, |r: Ellipse| {
                Ok(pairs(geometry::ellipse(
                    r.center.0,
                    r.radii.0,
                    r.radii.1,
                    r.tolerance,
                )?))
            }),
            Self::EllipticSector(input) => calculate(input, stdin, out, |r: Sector| {
                let sampling = match (r.tolerance, r.vertices) {
                    (Some(_), Some(_)) => return Err("choose tolerance or vertices".into()),
                    (_, Some(n)) => Sampling::Vertices(n),
                    (tolerance, None) => {
                        Sampling::Tolerance(tolerance.unwrap_or_else(default_tolerance))
                    }
                };
                Ok(polygons(geometry::elliptic_sector(
                    r.center.0,
                    r.outer,
                    r.inner,
                    r.start_deg,
                    r.sweep_deg,
                    sampling,
                )?))
            }),
            Self::RegularPolygon(input) => calculate(input, stdin, out, |r: RegularPolygon| {
                Ok(pairs(geometry::regular_polygon(
                    r.center.0,
                    r.radius,
                    r.sides,
                    r.angle_deg,
                )?))
            }),
            Self::Fillet(input) => calculate(input, stdin, out, |r: Fillet| {
                Ok(pairs(match r.radius {
                    Radius::Uniform(value) => geometry::fillet(&r.points.0, value, r.tolerance)?,
                    Radius::PerCorner(values) => {
                        geometry::fillet_radii(&r.points.0, &values, r.tolerance)?
                    }
                }))
            }),
            Self::Transform(input) => calculate(input, stdin, out, |r: Transformation| {
                Ok(pairs(geometry::transform_points(
                    &r.points.0,
                    r.origin.0,
                    r.translation.0,
                    Transform {
                        angle_deg: r.angle_deg,
                        magnification: r.magnification,
                        reflect_x: r.reflect_x,
                    },
                )?))
            }),
            Self::Scale(input) => calculate(input, stdin, out, |r: Scale| {
                Ok(pairs(geometry::scale_points(
                    &r.points.0,
                    r.origin.0,
                    r.sx,
                    r.sy,
                )?))
            }),
            Self::Mirror(input) => calculate(input, stdin, out, |r: Mirror| {
                Ok(pairs(geometry::mirror_points(&r.points.0, r.a.0, r.b.0)?))
            }),
            Self::PolygonText(input) => calculate(input, stdin, out, |r: PolygonText| {
                Ok(polygons(super::font::polygon_text(
                    &r.text,
                    r.size,
                    r.origin.0,
                    r.horizontal,
                    r.angle_deg,
                )?))
            }),
            Self::Bezier(input) => calculate(input, stdin, out, |r: Bezier| {
                Ok(samples(paths::bezier(&r.controls.0, r.tolerance)?))
            }),
            Self::Curve(input) => calculate(input, stdin, out, centerline),
            Self::Hobby(input) => calculate(input, stdin, out, |r: Hobby| {
                let controls = r
                    .options
                    .unwrap_or_default()
                    .run(r.points.0.len(), |opts| {
                        paths::hobby_controls(&r.points.0, &opts)
                    })?;
                Ok(controls
                    .into_iter()
                    .map(|[a, b]| [[a.x, a.y], [b.x, b.y]])
                    .collect::<Vec<_>>())
            }),
            Self::BuildPath(input) => calculate(input, stdin, out, multitrack),
            Self::Arc(input) => calculate(input, stdin, out, |r: Arc| {
                Ok(samples(paths::arc(
                    r.start.0,
                    r.radii.0,
                    r.initial_deg.to_radians(),
                    r.final_deg.to_radians(),
                    r.rotation_deg.to_radians(),
                    r.tolerance,
                )?))
            }),
            Self::PathFillet(input) => calculate(input, stdin, out, |r: Bend| {
                Ok(continuous(paths::fillet(
                    r.a.0,
                    r.b.0,
                    r.c.0,
                    r.radius,
                    r.tolerance,
                )?))
            }),
            Self::OffsetSpine(input) => calculate(input, stdin, out, |r: OffsetSpine| {
                Ok(continuous(paths::offset_spine(&r.points.0, &r.offsets)?))
            }),
            Self::Snap(input) => calculate(input, stdin, out, |r: Snap| {
                Ok(pairs(paths::on_grid(&r.points.0)?))
            }),
            Self::Stroke(input) => calculate(input, stdin, out, |r: Stroke| {
                let style = style(r.join, r.cap, r.tolerance, r.miter_limit);
                Ok(pairs(paths::stroke(
                    &r.points.0,
                    &r.widths,
                    &r.offsets,
                    style,
                )?))
            }),
            Self::RobustStroke(input) => calculate(input, stdin, out, |r: RobustStroke| {
                let style = style(r.join, r.cap, r.tolerance, r.miter_limit);
                let sections: Vec<_> = r
                    .sections
                    .into_iter()
                    .map(|s| paths::StrokeSection {
                        points: s.points.0,
                        widths: s.widths,
                        offsets: s.offsets,
                    })
                    .collect();
                let mut callback =
                    |_| Err(layouttk::Error::Invalid("unexpected path callback".into()));
                Ok(pairs(match r.max_evals {
                    Some(max) => {
                        paths::robust_stroke_bounded(&sections, style, max, &mut callback)?
                    }
                    None => paths::robust_stroke(&sections, style, &mut callback)?,
                }))
            }),
        }
    }
}
