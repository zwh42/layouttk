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
        after_help = "Example: layouttk view html chip.oas chip.html --cell TOP\nOpen the file locally. Styles and layer toggles are included in the file."
    )]
    Html(Drawing),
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
        if matches!(format, Format::Html) {
            writeln!(
                out,
                "<!doctype html><html lang=en><meta charset=utf-8><title>{cell} · layouttk</title>"
            )?;
            writeln!(
                out,
                "<style>body{{font:16px system-ui;background:#101923;color:#e7eef3;margin:1rem}}svg{{display:block;width:100%;height:80vh;background:#18242f;border:1px solid #435260}}label{{margin-right:1em}}</style><h1>{cell}</h1><p>Grid step: {} nm</p><fieldset><legend>Visible layers</legend>",
                layout.dbu_meters * 1e9
            )?;
            for tag in by_layer.keys() {
                writeln!(
                    out,
                    "<label><input type=checkbox checked value=\"{}-{}\"> {}/{}</label>",
                    tag.number, tag.datatype, tag.number, tag.datatype
                )?;
            }
            writeln!(out, "</fieldset>")?;
        }
        if matches!(format, Format::Fragment) {
            writeln!(
                out,
                "<g xmlns=\"http://www.w3.org/2000/svg\" data-cell-name=\"{cell}\">"
            )?;
        } else {
            writeln!(
                out,
                "<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"{} {} {} {}\" role=\"img\"><title>{cell}</title>",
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
        let palette = [
            "#58abe8", "#f49a51", "#91c567", "#e890c6", "#e5d36b", "#62d3c8",
        ];
        for (i, (tag, shapes)) in by_layer.into_iter().enumerate() {
            let color = palette[i % palette.len()];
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
            writeln!(out, "</svg>")?;
        }
        if matches!(format, Format::Html) {
            writeln!(
                out,
                "<script>for(const input of document.querySelectorAll('input[type=checkbox]'))input.addEventListener('change',()=>{{for(const layer of document.querySelectorAll('g[data-layer]'))if(layer.dataset.layer===input.value)layer.style.display=input.checked?'':'none';}});</script></html>"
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
            Self::Fragment { drawing, element } => {
                render(drawing, element, Format::Fragment, options, out)
            }
        }
    }
}
