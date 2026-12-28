//! Whole-document delivery from the immutable snapshot, never the display frame.
use crate::{
    Failure, Result,
    document::{base, read_layout},
    success,
};
use layouttk::conversion::{Diagnostic, Severity, TextChanges};
use layouttk::hierarchy::GdsExpansion;
use layouttk::{Cell, Element, Format, Layer, Layout};
use serde::{Deserialize, Serialize};
use std::{borrow::Cow, collections::BTreeMap, path::Path};

#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct LabelEdit {
    cell: String,
    element: usize,
    expected: String,
    text: String,
}

#[derive(Serialize)]
pub struct Preflight {
    can_write: bool,
    diagnostics: Vec<Diagnostic>,
    #[serde(skip_serializing_if = "Option::is_none")]
    label_edit: Option<LabelEdit>,
    #[serde(skip_serializing_if = "Option::is_none")]
    expansion: Option<GdsExpansion>,
    #[serde(skip_serializing_if = "Option::is_none")]
    text_changes: Option<TextChanges>,
}

pub fn prepare(
    source: &Layout,
    format: Format,
    limit: Option<u64>,
    label_edit: Option<LabelEdit>,
    oas_text_anchors: bool,
) -> Result<(Cow<'_, Layout>, Preflight)> {
    if let Some(n) = limit
        && (format != Format::Gdsii || !(1..=100_000).contains(&n))
    {
        return Err(Failure::new(
            "invalid_request",
            "Expansion requires GDSII and a limit of 1..100000",
        ));
    }
    let mut model = Cow::Borrowed(source);
    let text_changes = if oas_text_anchors {
        if format != Format::Oasis {
            return Err(Failure::new(
                "invalid_request",
                "Anchor-only text requires OASIS output",
            ));
        }
        Some(model.to_mut().project_oas_text_anchors()?)
    } else {
        None
    };
    if let Some(edit) = &label_edit {
        model
            .to_mut()
            .replace_label(&edit.cell, edit.element, &edit.expected, &edit.text)?;
    }
    let mut expansion = None;
    if let Some(n) = limit {
        let (copy, stats) = model.expand_for_gds(n)?;
        model = Cow::Owned(copy);
        expansion = Some(stats);
    }
    let diagnostics = model.conversion_diagnostics(format);
    let can_write = diagnostics
        .iter()
        .all(|row| row.severity != Severity::Error);
    Ok((
        model,
        Preflight {
            can_write,
            diagnostics,
            label_edit,
            expansion,
            text_changes,
        },
    ))
}

// Readback checks on definitions, without flattening or comparing display
// approximations. Allow the encoder to normalize the geometric record type.
#[derive(PartialEq, Eq, PartialOrd, Ord)]
enum Record<'a> {
    Shape(Layer),
    Label(Layer, i64, i64, &'a str),
    Placement(&'a str, i64, i64),
}

fn records(cell: &Cell) -> Vec<Record<'_>> {
    let mut result: Vec<_> = cell
        .elements
        .iter()
        .map(|e| match base(e) {
            Element::Text {
                layer,
                origin,
                text,
                ..
            } => Record::Label(*layer, origin.x, origin.y, text),
            Element::Reference { cell, origin, .. } => Record::Placement(cell, origin.x, origin.y),
            shape => Record::Shape(shape.layer().expect("validated geometry")),
        })
        .collect();
    result.sort_unstable();
    result
}

fn check_readback(source: &Layout, saved: &Layout) -> Result<()> {
    if (source.dbu_meters - saved.dbu_meters).abs() > source.dbu_meters * 1e-12
        || source.cells.len() != saved.cells.len()
    {
        return Err(Failure::new(
            "readback",
            "Output database unit or cell count changed",
        ));
    }
    let cells: BTreeMap<_, _> = saved.cells.iter().map(|c| (&c.name, c)).collect();
    for cell in &source.cells {
        if cells
            .get(&cell.name)
            .is_none_or(|other| records(cell) != records(other))
        {
            return Err(Failure::new(
                "readback",
                format!("Output records changed in cell {:?}", cell.name),
            ));
        }
    }
    Ok(())
}

pub fn export(
    id: i64,
    source: &Layout,
    path: &Path,
    limit: Option<u64>,
    label_edit: Option<LabelEdit>,
    oas_text_anchors: bool,
) -> Result<Vec<u8>> {
    let (Some(parent), Some(name)) = (path.parent(), path.file_name()) else {
        return Err(Failure::new(
            "invalid_request",
            "Expected a new layout filename",
        ));
    };
    if !path.is_absolute() {
        return Err(Failure::new("invalid_request", "Expected an absolute path"));
    }
    if path.try_exists()? {
        return Err(Failure::new(
            "io",
            "File already exists. Choose a new filename.",
        ));
    }
    let format = Format::from_path(path)?;
    let (model, report) = prepare(source, format, limit, label_edit, oas_text_anchors)?;
    if !report.can_write {
        let reason = report
            .diagnostics
            .iter()
            .find(|row| row.severity == Severity::Error)
            .expect("error");
        return Err(Failure::new(
            "preflight",
            format!(
                "{}: {}. Run preflight for details.",
                reason.field, reason.reason
            ),
        ));
    }
    let reply = success(id, report)?;
    let dir = tempfile::tempdir_in(parent)?;
    let staged = dir.path().join(name);
    layouttk::write(&model, &staged)?;
    check_readback(&model, &read_layout(&staged)?)?;
    // Use a no-replace rename where available. Even a racing symlink cannot
    // replace the destination. Older Unix systems can fall back to a hard link.
    tempfile::TempPath::try_from_path(staged)?
        .persist_noclobber(path)
        .map_err(|e| e.error)?;
    Ok(reply)
}
