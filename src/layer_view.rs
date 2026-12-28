//! Exchange a single, numeric KLayout layer view without editing the layout.
//! The interchange subset includes names, RGB color and effective visibility.
//! Group hierarchy, order, dither patterns and other rendering styles are not replayed.
use crate::hierarchy::scene::SceneIndex;
use crate::layer_scan::LayerScan;
use crate::{Element, Error, Interval, Layer, Layout, Result};
use roxmltree::{Document, Node, ParsingOptions};
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};
use std::io::{Read, Write};
use std::path::Path;

pub const MAX_LYP_BYTES: usize = 4 * 1024 * 1024;

const COLORS: [&str; 12] = [
    "#55D9F6", "#B199FF", "#FFCB70", "#59E2AC", "#FF8789", "#81A6FF", "#82A0BE", "#E2F29D",
    "#DE97E9", "#72D0C0", "#FEA07A", "#95C1FF",
];

pub(crate) fn default_color(i: usize) -> &'static str {
    COLORS[i % COLORS.len()]
}

pub(crate) fn xml(text: &str) -> String {
    let mut out = String::new();
    for c in text.chars() {
        match c {
            '&' => out.push_str("&amp;"),
            '<' => out.push_str("&lt;"),
            '>' => out.push_str("&gt;"),
            '"' => out.push_str("&quot;"),
            '\t' | '\n' | '\r' => out.push(c),
            c if c >= ' ' && c != '\u{fffe}' && c != '\u{ffff}' => out.push(c),
            _ => out.push('\u{fffd}'),
        }
    }
    out
}

pub(crate) fn save_new(path: &Path, suffix: &str, bytes: &[u8]) -> Result<()> {
    if !path
        .extension()
        .is_some_and(|s| s.eq_ignore_ascii_case(suffix))
    {
        return Err(Error::invalid(format!("expected a new .{suffix} filename")));
    }
    let dir = path
        .parent()
        .filter(|d| !d.as_os_str().is_empty())
        .unwrap_or(Path::new("."));
    let mut tmp = tempfile::NamedTempFile::new_in(dir)?;
    tmp.write_all(bytes)?;
    tmp.persist_noclobber(path).map_err(|e| e.error)?;
    Ok(())
}

#[derive(Debug, Clone, Serialize)]
pub struct LayerEntry {
    #[serde(flatten)]
    pub layer: Layer,
    pub name: Option<String>,
    pub visible: bool,
    color: String,
}

impl LayerEntry {
    pub fn color(&self) -> &str {
        &self.color
    }
}

/// Resolved entries in numeric order. Unlisted layout layers stay visible.
/// Extra layers from a PDK are counted, never introduced into the layout.
#[derive(Debug, Clone, Serialize)]
pub struct LayerView {
    layers: Vec<LayerEntry>,
    pub matched: usize,
    pub unused: usize,
}

fn contains(range: Interval, number: u32) -> bool {
    match range {
        Interval::All => true,
        Interval::Exactly(v) => number == v,
        Interval::AtMost(v) => number <= v,
        Interval::AtLeast(v) => number >= v,
        Interval::Range(start, end) => (start..=end).contains(&number),
    }
}

fn source(s: &str) -> Result<Layer> {
    let invalid = || {
        Error::invalid(format!(
            "unsupported .lyp source {s:?}, use numeric layer/datatype for layout 1"
        ))
    };
    let (pair, index) = s.split_once('@').unwrap_or((s, "1"));
    if !matches!(index, "1" | "*") {
        return Err(invalid());
    }
    let (n, d) = pair.split_once('/').ok_or_else(invalid)?;
    let number = n.parse().map_err(|_| invalid())?;
    let datatype = d.parse().map_err(|_| invalid())?;
    Ok(Layer { number, datatype })
}

#[derive(Default)]
struct Style {
    name: Option<String>,
    color: Option<String>,
    hidden: bool,
}

fn field<'a>(node: Node<'a, '_>, name: &str) -> Result<Option<&'a str>> {
    let mut fields = node.children().filter(|c| c.has_tag_name(name));
    let Some(child) = fields.next() else {
        return Ok(None);
    };
    if fields.next().is_some() || child.children().any(|c| c.is_element()) {
        return Err(Error::invalid(format!("invalid .lyp field {name}")));
    }
    Ok(child.text().map(str::trim).filter(|v| !v.is_empty()))
}

fn parse(bytes: &[u8]) -> Result<BTreeMap<Layer, Style>> {
    if bytes.len() > MAX_LYP_BYTES {
        return Err(Error::invalid(".lyp exceeds 4 MiB"));
    }
    let input = std::str::from_utf8(bytes).map_err(|_| Error::invalid("expected UTF-8 .lyp"))?;
    let doc = Document::parse_with_options(
        input,
        ParsingOptions {
            allow_dtd: false,
            nodes_limit: 300_000,
            ..Default::default()
        },
    )
    .map_err(|e| Error::invalid(format!("invalid .lyp: {e}")))?;
    let root = doc.root_element();
    if !root.has_tag_name("layer-properties") {
        return Err(Error::invalid("expected one .lyp layer-properties tab"));
    }
    let mut styles = BTreeMap::new();
    let mut pending: Vec<_> = root
        .children()
        .filter(|c| c.has_tag_name("properties"))
        .map(|c| (c, false))
        .collect();
    while let Some((node, hidden)) = pending.pop() {
        let hidden = match field(node, "visible")? {
            None | Some("true" | "1") => hidden,
            Some("false" | "0") => true,
            _ => return Err(Error::invalid("expected true or false in .lyp visible")),
        };
        let before = pending.len();
        pending.extend(
            node.children()
                .filter(|c| c.has_tag_name("group-members"))
                .map(|c| (c, hidden)),
        );
        if before != pending.len() {
            if let Some(s) = field(node, "source")?
                && !matches!(s, "*/*@*" | "*/*" | "*/*@1" | "*")
            {
                return Err(Error::invalid(format!(
                    "unsupported .lyp group source {s:?}"
                )));
            }
            continue;
        }
        let layer = source(
            field(node, "source")?.ok_or_else(|| Error::invalid("missing .lyp layer source"))?,
        )?;
        let color = field(node, "fill-color")?.or(field(node, "frame-color")?);
        if let Some(s) = color
            && !(s.len() == 7
                && s.starts_with('#')
                && s[1..].bytes().all(|c| c.is_ascii_hexdigit()))
        {
            return Err(Error::invalid("expected #RRGGBB in .lyp color"));
        }
        let style = Style {
            hidden,
            name: field(node, "name")?.map(str::to_owned),
            color: color.map(str::to_ascii_uppercase),
        };
        if styles.insert(layer, style).is_some() {
            return Err(Error::invalid(format!(
                "duplicate .lyp source {}/{}",
                layer.number, layer.datatype
            )));
        }
    }
    Ok(styles)
}

fn read_profile(path: &Path) -> Result<Vec<u8>> {
    if !path.is_file() {
        return Err(Error::invalid("expected a regular .lyp file"));
    }
    let mut bytes = Vec::new();
    std::fs::File::open(path)?
        .take(MAX_LYP_BYTES as u64 + 1)
        .read_to_end(&mut bytes)?;
    Ok(bytes)
}

impl SceneIndex {
    /// Use the original stream's palette even for a selected-layer review.
    pub fn layer_view(&self, lyp: Option<&[u8]>) -> Result<LayerView> {
        let styles = lyp.map(parse).transpose()?.unwrap_or_default();
        let view = LayerView::resolve(self.layout(), styles, self.layer_scan())?;
        if lyp.is_some() && view.matched == 0 {
            return Err(Error::invalid("no .lyp sources match this layout"));
        }
        Ok(view)
    }

    /// Resolve a numeric KLayout layer file on this scene.
    pub fn read_layer_view(&self, path: impl AsRef<Path>) -> Result<LayerView> {
        self.layer_view(Some(&read_profile(path.as_ref())?))
    }
}

impl LayerView {
    /// Use the original layer names and the same colors as the desktop viewer.
    pub fn new(layout: &Layout) -> Result<Self> {
        Self::resolve(layout, BTreeMap::new(), None)
    }

    /// Resolve a single UTF-8 layer view against a specific document.
    pub fn from_lyp(layout: &Layout, bytes: &[u8]) -> Result<Self> {
        let view = Self::resolve(layout, parse(bytes)?, None)?;
        if view.matched == 0 {
            return Err(Error::invalid("no .lyp sources match this layout"));
        }
        Ok(view)
    }

    pub fn read(layout: &Layout, path: impl AsRef<Path>) -> Result<Self> {
        Self::from_lyp(layout, &read_profile(path.as_ref())?)
    }

    fn resolve(
        layout: &Layout,
        mut styles: BTreeMap<Layer, Style>,
        scan: Option<&LayerScan>,
    ) -> Result<Self> {
        let mut tags = BTreeMap::<Layer, (bool, bool)>::new();
        for e in layout.cells.iter().flat_map(|c| &c.elements) {
            if let Some(tag) = e.layer() {
                let (shapes, texts) = tags.entry(tag).or_default();
                let base = match e.unadorned() {
                    Element::Repeated { element, .. } => element.unadorned(),
                    other => other,
                };
                if matches!(base, Element::Text { .. }) {
                    *texts = true;
                } else {
                    *shapes = true;
                }
            }
        }
        let total = styles.len();
        if tags.len() > 100_000 {
            return Err(Error::invalid("layer view exceeds 100000 layers"));
        }
        let mut remaining = 8 * 1024 * 1024usize;
        let layers = tags
            .into_iter()
            .enumerate()
            .map(|(i, (layer, (shapes, texts)))| {
                let i = scan
                    .and_then(|source| source.layers.binary_search_by_key(&layer, |r| r.layer).ok())
                    .unwrap_or(i);
                let style = styles.remove(&layer).unwrap_or_default();
                let name = style.name.as_deref().or_else(|| {
                    layout
                        .layer_names
                        .iter()
                        .find(|rule| {
                            ((rule.text && texts) || (!rule.text && shapes))
                                && contains(rule.layers, layer.number)
                                && contains(rule.datatypes, layer.datatype)
                        })
                        .map(|rule| rule.name.as_str())
                });
                remaining = remaining
                    .checked_sub(name.map_or(0, str::len))
                    .ok_or_else(|| Error::invalid("layer view names exceed 8 MiB"))?;
                Ok(LayerEntry {
                    layer,
                    name: name.map(str::to_owned),
                    visible: !style.hidden,
                    color: style.color.unwrap_or_else(|| default_color(i).to_owned()),
                })
            })
            .collect::<Result<Vec<_>>>()?;
        Ok(Self {
            layers,
            matched: total - styles.len(),
            unused: styles.len(),
        })
    }

    pub fn layers(&self) -> &[LayerEntry] {
        &self.layers
    }

    /// Reapply this view to an edited snapshot. Retain colors, visibility
    /// and names for surviving pairs. New layers use the document defaults.
    pub fn rebind(&self, layout: &Layout) -> Result<Self> {
        let mut view = Self::new(layout)?;
        for row in &mut view.layers {
            if let Some(previous) = self.entry(row.layer) {
                row.clone_from(previous);
                view.matched += 1;
            }
        }
        view.unused = self.layers.len() - view.matched;
        if view
            .layers
            .iter()
            .map(|l| l.name.as_ref().map_or(0, String::len))
            .sum::<usize>()
            > 8 * 1024 * 1024
        {
            return Err(Error::invalid("layer view names exceed 8 MiB"));
        }
        Ok(view)
    }

    pub fn entry(&self, layer: Layer) -> Option<&LayerEntry> {
        self.layers
            .binary_search_by_key(&layer, |e| e.layer)
            .ok()
            .map(|i| &self.layers[i])
    }

    pub fn visible(&self) -> BTreeSet<Layer> {
        self.layers
            .iter()
            .filter(|e| e.visible)
            .map(|e| e.layer)
            .collect()
    }

    /// An explicit selection replaces the view's visibility, as in a desktop layer panel.
    pub fn set_visible(&mut self, layers: &BTreeSet<Layer>) -> Result<()> {
        if layers.iter().any(|&l| self.entry(l).is_none()) {
            return Err(Error::invalid("selected layer is absent from this layout"));
        }
        for e in &mut self.layers {
            e.visible = layers.contains(&e.layer);
        }
        Ok(())
    }

    /// Save a flat, single-document KLayout .lyp without replacing any file.
    pub fn save_new(&self, path: impl AsRef<Path>) -> Result<()> {
        if self.layers.is_empty() {
            return Err(Error::invalid("no layers to save"));
        }
        let mut data = Vec::new();
        writeln!(
            data,
            r#"<?xml version="1.0" encoding="utf-8"?>
<layer-properties>"#
        )?;
        for e in &self.layers {
            let color = e.color();
            let name = e.name.as_deref().unwrap_or_default();
            if name.len() > MAX_LYP_BYTES {
                return Err(Error::invalid(".lyp exceeds 4 MiB"));
            }
            writeln!(
                data,
                " <properties><frame-color>{color}</frame-color><fill-color>{color}</fill-color><visible>{}</visible><name>{}</name><source>{}/{}@1</source></properties>",
                e.visible,
                xml(name),
                e.layer.number,
                e.layer.datatype
            )?;
            if data.len() > MAX_LYP_BYTES {
                return Err(Error::invalid(".lyp exceeds 4 MiB"));
            }
        }
        writeln!(data, "</layer-properties>")?;
        if data.len() > MAX_LYP_BYTES || self.layers.len() > 20_000 {
            return Err(Error::invalid(".lyp exceeds 4 MiB or 20000 layers"));
        }
        save_new(path.as_ref(), "lyp", &data)
    }
}
