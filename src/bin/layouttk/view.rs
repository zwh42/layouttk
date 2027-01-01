use clap::{Args, Subcommand};
use layouttk::hierarchy::{DEFAULT_EXPANSION_LIMIT, element_outline};
use layouttk::layer_view::LayerView;
use layouttk::{Element, Layer, Point, ReadOptions};
use std::collections::{BTreeMap, BTreeSet};
use std::io::{BufWriter, Write};
use std::path::PathBuf;

use super::{CliResult, Output, parse_layer, selection, write_file};

#[derive(Args)]
pub(super) struct Drawing {
    /// GDSII or OASIS layout to draw.
    input: PathBuf,
    /// File to write. Use .svg for drawings and fragments, or .html for a preview.
    output: PathBuf,
    /// Cell whose placed shapes and labels are drawn.
    #[arg(long)]
    cell: String,
    /// Draw a layer/type pair. Repeat for several pairs or omit for all layers.
    #[arg(long, value_parser = parse_layer, value_name = "LAYER/DATATYPE")]
    layer: Vec<Layer>,
    /// Maximum expanded placements and records to draw.
    #[arg(long, default_value_t = DEFAULT_EXPANSION_LIMIT)]
    limit: usize,
    /// Outline tolerance for curves in the drawing, in DBU.
    #[arg(long, default_value_t = 0.25)]
    tolerance_dbu: f64,
}

#[derive(Subcommand)]
pub(super) enum Command {
    /// Count stored shapes and texts by exact layer/type without keeping geometry.
    #[command(
        after_help = "Example: layouttk view scan chip.oas --format json\nA repeated record counts once. Use these numeric pairs with view svg --read-layers. The retained data budget is --oas-budget-bytes for both formats in this mode."
    )]
    Scan {
        /// GDSII or OASIS file to scan.
        input: PathBuf,
    },
    /// Export a standalone SVG drawing of the selected placed geometry.
    #[command(
        after_help = "Example: layouttk view svg chip.oas chip.svg --cell TOP --layer 7/0\nOpen chip.svg in a browser or SVG viewer. The default drawing fits the placed shapes and labels. With --window=0,0,2000,1500, export the exact area into a new .svg with one group per selected layer (100000 objects and 500000 vertices maximum). Successful writes are quiet."
    )]
    Svg {
        #[command(flatten)]
        drawing: Drawing,
        /// Clip to exactly this cell-space rectangle in DBU. Writes a new layered .svg.
        #[arg(long, value_parser=super::parse_window, value_name="X0,Y0,X1,Y1", allow_hyphen_values=true)]
        window: Option<layouttk::file_workflows::Window>,
        /// Omit text anchors and labels in a window export.
        #[arg(long, requires = "window")]
        no_labels: bool,
        /// Omit the dark canvas in a window export.
        #[arg(long, requires = "window")]
        transparent: bool,
        /// Apply numeric KLayout layer colors, names and visibility. Explicit --layer overrides visibility.
        #[arg(long, requires = "window")]
        lyp: Option<PathBuf>,
        /// Only load --layer pairs while decoding. Limit retained data in both formats with --oas-budget-bytes.
        #[arg(long, requires_all = ["window", "layer"])]
        read_layers: bool,
    },
    /// Write a new KLayout layer view (.lyp) for all layers, optionally choosing which are visible.
    #[command(
        after_help = "Example: layouttk view layers chip.gds review.lyp --layer 7/0 --layer 7/1\nUse --lyp process.lyp to start from a numeric single-layout KLayout layer view."
    )]
    Layers {
        /// Source GDSII or OASIS layout.
        input: PathBuf,
        /// New .lyp file to open with the layout in KLayout.
        output: PathBuf,
        /// Optional input KLayout .lyp file.
        #[arg(long)]
        lyp: Option<PathBuf>,
        /// Visible layer/type pairs. Omit for all layers or the loaded view.
        #[arg(long, value_parser=parse_layer, value_name="LAYER/DATATYPE")]
        layer: Vec<Layer>,
    },
    /// Export a self-contained HTML preview with layer controls for a browser.
    #[command(
        after_help = "Example: layouttk view html chip.oas chip.html --cell TOP\nOpen the file locally. Filter layers, measure distances and press R to select DBU bounds for SVG export."
    )]
    Html(Drawing),
    /// Open placed mask shapes as an interactive, offline 3D layer stack.
    #[command(
        name = "3d",
        after_help = "Example: layouttk view 3d chip.oas stack.html --cell TOP --layer 7/0\nOpen the new file locally. Drag to orbit, Shift-drag to pan and scroll to zoom. Without --stack, heights are illustrative. A stack is a JSON array like [{\"layer\":[7,0],\"bottom_nm\":0,\"thickness_nm\":90}]. Text is omitted."
    )]
    Stack {
        /// GDSII or OASIS file to view.
        input: PathBuf,
        /// New self-contained .html file. Existing files are never replaced.
        output: PathBuf,
        /// Cell whose placed geometry is drawn. Defaults to the unique top.
        #[arg(long)]
        cell: Option<String>,
        /// Restrict the model to this rectangle in cell DBU. Omit to fit all selected material.
        #[arg(long, value_parser=super::parse_window, value_name="X0,Y0,X1,Y1", allow_hyphen_values=true)]
        window: Option<layouttk::file_workflows::Window>,
        /// Include a numeric pair. Repeat for more layers. Overrides .lyp visibility.
        #[arg(long, value_parser=parse_layer, value_name="LAYER/DATATYPE")]
        layer: Vec<Layer>,
        /// Load colors, names and visibility from a numeric KLayout layer view.
        #[arg(long)]
        lyp: Option<PathBuf>,
        /// JSON file with bottom_nm and thickness_nm for every rendered pair.
        #[arg(long)]
        stack: Option<PathBuf>,
        /// Only decode selected --layer pairs, with --oas-budget-bytes for either format.
        #[arg(long, requires = "layer")]
        read_layers: bool,
        /// Maximum placed shapes before clipping and merging (1..100000).
        #[arg(long, default_value_t = 100_000)]
        limit: usize,
        /// Curve outline tolerance in DBU.
        #[arg(long, default_value_t = 0.25)]
        tolerance_dbu: f64,
    },
    /// Export an embeddable SVG group, optionally for one stored element.
    #[command(
        after_help = "Example: layouttk view fragment chip.oas label.svg --cell TOP --element 2\nThe file contains a group to insert into an existing SVG. It keeps the cell's coordinate origin and flips the Y axis for SVG. Use query elements to find the stored element index."
    )]
    Fragment {
        #[command(flatten)]
        drawing: Drawing,
        /// Zero-based stored element index. Omit to draw the whole selected cell.
        #[arg(long)]
        element: Option<usize>,
    },
}

enum Format {
    Svg,
    Html,
    Fragment,
}

fn xml(text: &str) -> String {
    let mut output = String::new();
    for ch in text.chars() {
        match ch {
            '&' => output.push_str("&amp;"),
            '<' => output.push_str("&lt;"),
            '>' => output.push_str("&gt;"),
            '"' => output.push_str("&quot;"),
            '\'' => output.push_str("&apos;"),
            '\t' | '\n' | '\r' => output.push(ch),
            c if c as u32 >= 0x20 && c != '\u{fffe}' && c != '\u{ffff}' => output.push(c),
            _ => output.push('\u{fffd}'),
        }
    }
    output
}

enum Draw {
    Polygon(Vec<Point>),
    Label(Point, String),
}

const PALETTE: [&str; 6] = [
    "#58abe8", "#f49a51", "#91c567", "#e890c6", "#e5d36b", "#62d3c8",
];

/// Share the offline UI with Python, but stream the flat drawing directly to
/// the atomic output file instead of retaining another copy of every polygon.
fn viewer_controls(
    out: &mut impl Write,
    escaped_cell: &str,
    layers: &BTreeMap<Layer, Vec<Draw>>,
) -> std::io::Result<&'static str> {
    const FRAME: &str = include_str!("../../../python/layouttk/_viewer/frame.html");
    const STYLES: &str = include_str!("../../../python/layouttk/_viewer/style.css");
    const BRAND: &str = include_str!("../../../python/layouttk/_viewer/brand.svg");
    let (head, rest) = FRAME.split_once("<!--@layers-->").expect("layer list slot");
    let (stage, footer) = rest.split_once("<!--@drawing-->").expect("drawing slot");
    let header = head
        .replace("/*@styles*/", STYLES)
        .replace("<!--@brand-->", BRAND)
        .replace("<!--@navigator-->", "")
        .replace("<!--@cell-->", escaped_cell);
    out.write_all(header.as_bytes())?;
    for (i, tag) in layers.keys().enumerate() {
        let (n, d) = (tag.number, tag.datatype);
        let color = PALETTE[i % PALETTE.len()];
        writeln!(
            out,
            r#"<div class="layer" data-layer="{n}-{d}"><label><input type="checkbox" checked value="{n}-{d}"> {n}/{d}</label><input type="color" aria-label="Color {n}/{d}" value="{color}"></div>"#
        )?;
    }
    out.write_all(stage.as_bytes())?;
    Ok(footer)
}

fn render(
    drawing: Drawing,
    index: Option<usize>,
    format: Format,
    options: ReadOptions<'_>,
    out: &mut Output<'_>,
) -> CliResult<()> {
    if drawing.limit == 0 || !drawing.tolerance_dbu.is_finite() || drawing.tolerance_dbu <= 0.0 {
        return Err("use a positive tolerance and expansion limit".into());
    }
    let layers: BTreeSet<_> = drawing.layer.into_iter().collect();
    // An explicit element index refers to its original position in the file.
    let mut layout = if index.is_some() {
        options
    } else {
        selection(&layers, options)
    }
    .read(drawing.input)?;
    if let Some(index) = index {
        layout = layout.extract_elements(&drawing.cell, &BTreeSet::from([index]))?;
    }
    let mut by_layer = BTreeMap::<Layer, Vec<Draw>>::new();
    let mut bounds: Option<(Point, Point)> = None;
    let mut include = |point: Point| {
        if let Some((lo, hi)) = &mut bounds {
            lo.x = lo.x.min(point.x);
            lo.y = lo.y.min(point.y);
            hi.x = hi.x.max(point.x);
            hi.y = hi.y.max(point.y);
        } else {
            bounds = Some((point, point));
        }
    };
    for element in layout.placed_elements(&drawing.cell, None, drawing.limit, false)? {
        let Some(layer) = element.layer() else {
            continue;
        };
        if !layers.is_empty() && !layers.contains(&layer) {
            continue;
        }
        let item = if let Element::Text { origin, text, .. } = element.unadorned() {
            include(*origin);
            Draw::Label(*origin, text.clone())
        } else {
            let outline = element_outline(&element, drawing.tolerance_dbu)?;
            if outline.len() < 3 {
                continue;
            }
            outline.iter().copied().for_each(&mut include);
            Draw::Polygon(outline)
        };
        by_layer.entry(layer).or_default().push(item);
    }
    let (lo, hi) = bounds.unwrap_or_default();
    let width = (i128::from(hi.x) - i128::from(lo.x)).max(1);
    let height = (i128::from(hi.y) - i128::from(lo.y)).max(1);
    let label_size = (width.max(height) / 60).max(1);
    let margin = (width.max(height) / 20).max(label_size * 2);
    let cell = xml(&drawing.cell);
    write_file(&drawing.output, |file| {
        let mut out = BufWriter::new(file);
        let html = matches!(format, Format::Html);
        let footer = if html {
            Some(viewer_controls(&mut out, &cell, &by_layer)?)
        } else {
            None
        };
        if matches!(format, Format::Fragment) {
            writeln!(
                out,
                "<g xmlns=\"http://www.w3.org/2000/svg\" data-cell-name=\"{cell}\">"
            )?;
        } else {
            let mut attrs = String::new();
            if html {
                attrs = format!(
                    r#" id="drawing" tabindex="0" aria-label="{cell}" data-dbu-meters="{}" data-origin-x="{}" data-origin-y="{}""#,
                    layout.dbu_meters, lo.x, hi.y
                );
            }
            writeln!(
                out,
                "<svg{attrs} xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"{} {} {} {}\" role=\"img\"><title>{cell}</title>",
                -margin,
                -margin,
                width + 2 * margin,
                height + 2 * margin
            )?;
        }
        let xy = |p: Point| {
            if matches!(format, Format::Fragment) {
                (i128::from(p.x), -i128::from(p.y))
            } else {
                (
                    i128::from(p.x) - i128::from(lo.x),
                    i128::from(hi.y) - i128::from(p.y),
                )
            }
        };
        for (i, (tag, shapes)) in by_layer.into_iter().enumerate() {
            let color = PALETTE[i % PALETTE.len()];
            writeln!(
                out,
                "<g data-layer=\"{}-{}\" fill=\"{color}\"><title>{}/{}</title>",
                tag.number, tag.datatype, tag.number, tag.datatype
            )?;
            for shape in shapes {
                match shape {
                    Draw::Polygon(points) => {
                        write!(out, "<polygon fill-rule=\"nonzero\" points=\"")?;
                        for (i, corner) in points.into_iter().enumerate() {
                            if i > 0 {
                                write!(out, " ")?;
                            }
                            let (x, y) = xy(corner);
                            write!(out, "{x},{y}")?;
                        }
                        writeln!(out, "\"/>")?;
                    }
                    Draw::Label(location, text) => {
                        let (x, y) = xy(location);
                        writeln!(
                            out,
                            "<text x=\"{x}\" y=\"{y}\" font-size=\"{label_size}\">{}</text>",
                            xml(&text)
                        )?;
                    }
                }
            }
            writeln!(out, "</g>")?;
        }
        if matches!(format, Format::Fragment) {
            writeln!(out, "</g>")?;
        } else {
            if html {
                writeln!(
                    out,
                    r##"<line id="ruler" stroke="#fff" stroke-width="2" vector-effect="non-scaling-stroke" visibility="hidden" pointer-events="none"/>
<rect id="zoom-selection" fill="#67d1de" fill-opacity=".15" stroke="#67d1de" stroke-dasharray="4 2" vector-effect="non-scaling-stroke" visibility="hidden" pointer-events="none"/>"##
                )?;
            }
            writeln!(out, "</svg>")?;
        }
        if let Some(footer) = footer {
            out.write_all(
                footer
                    .replace(
                        "/*@script*/",
                        include_str!("../../../python/layouttk/_viewer/viewer.js"),
                    )
                    .as_bytes(),
            )?;
        }
        out.flush()?;
        Ok(())
    })?;
    out.file(&drawing.output)
}

impl Command {
    pub(super) fn run(self, options: ReadOptions<'_>, out: &mut Output<'_>) -> CliResult<()> {
        match self {
            Self::Scan { input } => out.data(layouttk::layer_scan::LayerScan::read_from(
                std::fs::File::open(input)?,
                options.oas_budget_bytes,
            )?),
            Self::Layers {
                input,
                output,
                lyp,
                layer,
            } => {
                let layout = options.read(input)?;
                let mut view = if let Some(path) = lyp {
                    LayerView::read(&layout, path)?
                } else {
                    LayerView::new(&layout)?
                };
                if !layer.is_empty() {
                    view.set_visible(&layer.into_iter().collect())?;
                }
                view.save_new(&output)?;
                if out.json {
                    out.report(
                        "ok",
                        serde_json::json!({"file":output.to_string_lossy(),"layer_view":view}),
                    )?;
                }
                Ok(())
            }
            Self::Svg {
                drawing,
                window: None,
                ..
            } => render(drawing, None, Format::Svg, options, out),
            Self::Svg {
                drawing,
                window: Some(window),
                no_labels,
                transparent,
                lyp,
                read_layers,
            } => {
                use layouttk::hierarchy::scene::{SceneIndex, SvgOptions};
                let layers: BTreeSet<_> = drawing.layer.into_iter().collect();
                let scene = if read_layers {
                    SceneIndex::read_layers(
                        std::fs::File::open(&drawing.input)?,
                        &layers,
                        options.oas_budget_bytes,
                    )?
                } else {
                    SceneIndex::new(options.read(&drawing.input)?)?
                };
                let view = lyp.map(|path| scene.read_layer_view(path)).transpose()?;
                let clip = scene.svg_clip(
                    &drawing.cell,
                    window,
                    SvgOptions {
                        layers: (!layers.is_empty()).then_some(&layers),
                        view: view.as_ref(),
                        limit: drawing.limit,
                        tolerance_dbu: drawing.tolerance_dbu,
                        labels: !no_labels,
                        transparent,
                    },
                )?;
                clip.save_new(&drawing.output)?;
                if out.json {
                    out.report("ok", serde_json::json!({"file": drawing.output.to_string_lossy(), "svg": clip.report}))?;
                }
                Ok(())
            }
            Self::Html(drawing) => render(drawing, None, Format::Html, options, out),
            Self::Stack {
                input,
                output,
                cell,
                window,
                layer,
                lyp,
                stack,
                read_layers,
                limit,
                tolerance_dbu,
            } => {
                use layouttk::hierarchy::scene::{LayerHeight, SceneIndex, Viewer3dOptions};
                use std::io::Read;
                let stack = stack
                    .map(|path| -> CliResult<Vec<LayerHeight>> {
                        if !std::fs::metadata(&path)?.is_file() {
                            return Err("expected a regular JSON file for --stack".into());
                        }
                        let file = std::fs::File::open(path)?;
                        let mut bytes = Vec::new();
                        file.take(1024 * 1024 + 1).read_to_end(&mut bytes)?;
                        if bytes.len() > 1024 * 1024 {
                            return Err("3D stack exceeds 1 MiB".into());
                        }
                        Ok(serde_json::from_slice(&bytes)?)
                    })
                    .transpose()?;
                let layers: BTreeSet<_> = layer.into_iter().collect();
                let scene = if read_layers {
                    SceneIndex::read_layers(
                        std::fs::File::open(input)?,
                        &layers,
                        options.oas_budget_bytes,
                    )?
                } else {
                    SceneIndex::new(options.read(input)?)?
                };
                let view = lyp.map(|path| scene.read_layer_view(path)).transpose()?;
                let viewer = scene.viewer_3d(
                    cell.as_deref(),
                    window,
                    Viewer3dOptions {
                        layers: (!layers.is_empty()).then_some(&layers),
                        view: view.as_ref(),
                        stack: stack.as_deref(),
                        tolerance_dbu,
                        limit,
                    },
                )?;
                viewer.save_new(&output)?;
                if out.json {
                    out.report("ok", serde_json::json!({"file":output.to_string_lossy(), "view3d":viewer.report}))?;
                }
                Ok(())
            }
            Self::Fragment { drawing, element } => {
                render(drawing, element, Format::Fragment, options, out)
            }
        }
    }
}
