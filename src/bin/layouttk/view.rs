use clap::{Args, Subcommand};
use layouttk::hierarchy::{DEFAULT_EXPANSION_LIMIT, element_outline};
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
    /// Export a standalone SVG drawing of the selected placed geometry.
    #[command(
        after_help = "Example: layouttk view svg chip.oas chip.svg --cell TOP --layer 7/0\nOpen chip.svg in a browser or SVG viewer. The drawing uses a fitted view box based on the placed shapes and labels. Successful writes are quiet."
    )]
    Svg(Drawing),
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

// Match the paired light and dark layer swatches in view/preview.css.
const HTML_COLORS: usize = 8;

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
                include_str!("view/header.html"),
                cell = cell,
                x = lo.x,
                y = hi.y,
                dbu = layout.dbu_meters * 1e9,
                count = by_layer.values().map(Vec::len).sum::<usize>(),
                css = include_str!("view/preview.css")
            )?;
            for (i, tag) in by_layer.keys().enumerate() {
                writeln!(
                    out,
                    r#"<label class="layer tone-{}"><span></span>{}/{}<input type="checkbox" checked value="{}-{}"></label>"#,
                    i % HTML_COLORS,
                    tag.number,
                    tag.datatype,
                    tag.number,
                    tag.datatype
                )?;
            }
            write!(out, "{}", include_str!("view/tools.html"))?;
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
            write!(out, r#"<g data-layer="{}-{}" "#, tag.number, tag.datatype)?;
            if matches!(format, Format::Html) {
                write!(out, r#"class="tone-{}""#, i % HTML_COLORS)?;
            } else {
                write!(out, r#"fill="{}""#, palette[i % palette.len()])?;
            }
            writeln!(out, "><title>{}/{}</title>", tag.number, tag.datatype)?;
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
                include_str!("view/footer.html"),
                script = include_str!("view/preview.js")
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
            Self::Svg(drawing) => render(drawing, None, Format::Svg, options, out),
            Self::Html(drawing) => render(drawing, None, Format::Html, options, out),
            Self::Fragment { drawing, element } => {
                render(drawing, element, Format::Fragment, options, out)
            }
        }
    }
}
