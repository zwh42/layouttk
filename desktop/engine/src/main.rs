//! Single-document desktop worker. Edits replace in-memory snapshots, never the input file.
mod copy;
mod document;
mod edit;
mod mesh;

use document::{compare, open_report, read_layout};
use layouttk::Layer;
use layouttk::hierarchy::scene::SceneIndex;
use layouttk::layer_view::LayerView;
use serde::{Deserialize, Serialize};
use std::collections::BTreeSet;
use std::io::{self, BufRead, Read, Write};
use std::path::PathBuf;

const MAX_REQUEST: usize = 1024 * 1024;
const MAX_REPLY: usize = 32 * 1024 * 1024;
const MAX_ERROR: usize = 8192;
const MAX_ITEMS: usize = 25_000;

#[derive(Deserialize)]
struct Request {
    id: i64,
    #[serde(flatten)]
    command: Command,
}

#[derive(Deserialize)]
#[serde(tag = "op", rename_all = "snake_case", deny_unknown_fields)]
enum Command {
    NewLayout {
        #[serde(default)]
        discard_changes: bool,
    },
    Open {
        path: PathBuf,
        #[serde(default)]
        discard_changes: bool,
    },
    ScanLayers {
        path: PathBuf,
    },
    OpenLayers {
        path: PathBuf,
        layers: Vec<[u32; 2]>,
        stamp: String,
        #[serde(default)]
        discard_changes: bool,
    },
    Markers {
        path: PathBuf,
        #[serde(default)]
        offset: usize,
        limit: Option<usize>,
    },
    PolygonInfo {
        cell: String,
        element: usize,
    },
    EditPolygon {
        revision: u64,
        change: layouttk::polygon_edit::PolygonEdit,
        occurrence: Option<layouttk::polygon_edit::PolygonPath>,
        #[serde(default)]
        confirm_shared: bool,
    },
    Undo {
        revision: u64,
    },
    Redo {
        revision: u64,
    },
    Frame {
        cell: String,
        window: [i64; 4],
        layers: Option<Vec<[u32; 2]>>,
        dbu_per_pixel: f64,
    },
    LayerView {
        path: Option<PathBuf>,
    },
    ExportLayers {
        path: PathBuf,
        layers: Vec<[u32; 2]>,
    },
    ExportSvg {
        path: PathBuf,
        cell: String,
        window: [i64; 4],
        layers: Vec<[u32; 2]>,
        labels: Option<bool>,
        transparent: Option<bool>,
    },
    #[serde(rename = "mesh_3d")]
    Mesh3d {
        cell: String,
        window: [i64; 4],
        layers: Vec<[u32; 2]>,
        stack: Option<Vec<layouttk::hierarchy::scene::LayerHeight>>,
    },
    #[serde(rename = "export_3d")]
    Export3d {
        path: PathBuf,
        cell: String,
        window: [i64; 4],
        layers: Vec<[u32; 2]>,
        stack: Option<Vec<layouttk::hierarchy::scene::LayerHeight>>,
    },
    Doctor,
    Repair,
    Optimize,
    Check {
        to: String,
        expand_repetitions: Option<u64>,
        label_edit: Option<copy::LabelEdit>,
        #[serde(default)]
        oas_text_anchors: bool,
    },
    ExportCopy {
        path: PathBuf,
        expand_repetitions: Option<u64>,
        label_edit: Option<copy::LabelEdit>,
        #[serde(default)]
        oas_text_anchors: bool,
    },
    Compare {
        path: PathBuf,
        cell: String,
    },
}

type Result<T> = std::result::Result<T, Failure>;

#[derive(Debug)]
struct Failure {
    code: &'static str,
    error: String,
}

impl Failure {
    fn new(code: &'static str, message: impl ToString) -> Self {
        // Decoder and schema diagnostics can include an entire input string.
        let mut error = message.to_string();
        if error.len() > MAX_ERROR {
            error.truncate(error.floor_char_boundary(MAX_ERROR - '…'.len_utf8()));
            error.push('…');
        }
        Self { code, error }
    }

    fn response(self, id: i64) -> Vec<u8> {
        serde_json::to_vec(&serde_json::json!({
            "id": id, "ok": false, "code": self.code, "error": self.error,
        }))
        .expect("JSON failure contains only strings, booleans and integers")
    }
}

impl From<layouttk::Error> for Failure {
    fn from(error: layouttk::Error) -> Self {
        let code = match error {
            layouttk::Error::Invalid(_) => "invalid_layout",
            layouttk::Error::Unsupported(_) => "unsupported",
            layouttk::Error::Io(_) => "io",
        };
        Self::new(code, error)
    }
}

impl From<io::Error> for Failure {
    fn from(error: io::Error) -> Self {
        Self::new("io", error)
    }
}

// Buffer a complete response so an encoding failure cannot corrupt the next JSON line.
#[derive(Default)]
struct ResponseBuffer(Vec<u8>);

impl Write for ResponseBuffer {
    fn write(&mut self, bytes: &[u8]) -> io::Result<usize> {
        if bytes.len() > MAX_REPLY - self.0.len() {
            return Err(io::Error::other("response exceeds 32 MiB"));
        }
        self.0.extend_from_slice(bytes);
        Ok(bytes.len())
    }

    fn flush(&mut self) -> io::Result<()> {
        Ok(())
    }
}

fn success(id: i64, report: impl Serialize) -> Result<Vec<u8>> {
    #[derive(Serialize)]
    struct Response<T> {
        id: i64,
        ok: bool,
        report: T,
    }
    let mut buf = ResponseBuffer::default();
    serde_json::to_writer(
        &mut buf,
        &Response {
            id,
            ok: true,
            report,
        },
    )
    .map_err(|e| Failure::new("response_limit", e))?;
    Ok(buf.0)
}

#[derive(Default)]
struct Session {
    scene: Option<SceneIndex>,
    view: Option<LayerView>,
    profile: Option<LayerView>,
    history: edit::History,
    // Only a successful mesh_3d reply is followed by a binary frame.
    payload: Vec<u8>,
}

impl Session {
    fn current(&self) -> Result<&SceneIndex> {
        self.scene
            .as_ref()
            .ok_or_else(|| Failure::new("no_document", "Open a layout first"))
    }

    fn execute(&mut self, request: Request) -> Result<Vec<u8>> {
        let id = request.id;
        if self
            .scene
            .as_ref()
            .and_then(SceneIndex::layer_scan)
            .is_some()
            && !matches!(
                &request.command,
                Command::ScanLayers { .. }
                    | Command::OpenLayers { .. }
                    | Command::Open { .. }
                    | Command::NewLayout { .. }
                    | Command::Frame { .. }
                    | Command::Markers { .. }
                    | Command::LayerView { .. }
                    | Command::ExportLayers { .. }
                    | Command::ExportSvg { .. }
                    | Command::Export3d { .. }
                    | Command::Mesh3d { .. }
            )
        {
            return Err(Failure::new(
                "partial_view",
                "Only selected layers are loaded. Open the full layout to edit, verify or save a layout copy.",
            ));
        }
        match request.command {
            Command::ScanLayers { path } => success(id, document::scan_layers(&path)?),
            next @ (Command::NewLayout { discard_changes }
            | Command::OpenLayers {
                discard_changes, ..
            }
            | Command::Open {
                discard_changes, ..
            }) => {
                if self.history.modified() && !discard_changes {
                    return Err(Failure::new(
                        "unsaved",
                        "Save a layout copy or explicitly discard edits first",
                    ));
                }
                let scene = match next {
                    Command::Open { path, .. } => SceneIndex::new(read_layout(&path)?)?,
                    Command::OpenLayers {
                        path,
                        layers,
                        stamp,
                        ..
                    } => document::open_layers(&path, layers, &stamp)?,
                    _ => {
                        let mut layout = layouttk::Layout::new("LAYOUT", 1e-9)?;
                        layout.add_cell("TOP")?;
                        SceneIndex::new(layout)?
                    }
                };
                let view = scene.layer_view(None)?;
                let reply = success(id, open_report(&scene, view.layers())?)?;
                self.profile = None;
                self.history = edit::History::default();
                self.view = Some(view);
                // Keep the previous snapshot until the full metadata reply is ready.
                self.scene = Some(scene);
                Ok(reply)
            }
            Command::Markers {
                path,
                offset,
                limit,
            } => {
                if !path.is_absolute() {
                    return Err(Failure::new("invalid_request", "Expected an absolute path"));
                }
                success(
                    id,
                    self.current()?
                        .layout()
                        .review_markers(path, offset, limit.unwrap_or(128))?,
                )
            }
            Command::PolygonInfo { cell, element } => {
                success(id, self.current()?.polygon_info(&cell, element)?)
            }
            Command::EditPolygon {
                revision,
                change,
                occurrence,
                confirm_shared,
            } => self.change_polygon(id, revision, change, occurrence, confirm_shared),
            Command::Undo { revision } => self.play_edit(id, revision, false),
            Command::Redo { revision } => self.play_edit(id, revision, true),
            Command::Frame {
                cell,
                window,
                layers,
                dbu_per_pixel,
            } => {
                let layers = layers.map(|pairs| {
                    pairs
                        .into_iter()
                        .map(|[number, datatype]| Layer { number, datatype })
                        .collect::<BTreeSet<_>>()
                });
                let items = self.current()?.render(
                    &cell,
                    window,
                    layers.as_ref(),
                    dbu_per_pixel,
                    MAX_ITEMS,
                )?;
                success(id, items)
            }
            Command::LayerView { path } => {
                let scene = self.current()?;
                let view = if let Some(ref path) = path {
                    if !path.is_absolute() {
                        return Err(Failure::new("invalid_request", "Expected an absolute path"));
                    }
                    scene.read_layer_view(path)?
                } else {
                    scene.layer_view(None)?
                };
                let reply = success(id, &view)?;
                self.profile = path.as_ref().map(|_| view.clone());
                self.view = Some(view);
                Ok(reply)
            }
            Command::ExportLayers { path, layers } => {
                if !path.is_absolute() {
                    return Err(Failure::new("invalid_request", "Expected an absolute path"));
                }
                let mut view = self
                    .view
                    .clone()
                    .ok_or_else(|| Failure::new("no_document", "Open a layout first"))?;
                view.set_visible(
                    &layers
                        .into_iter()
                        .map(|[number, datatype]| Layer { number, datatype })
                        .collect(),
                )?;
                let reply = success(id, &view)?;
                view.save_new(path)?;
                Ok(reply)
            }
            Command::ExportSvg {
                path,
                cell,
                window: [x0, y0, x1, y1],
                layers,
                labels,
                transparent,
            } => {
                use layouttk::{Point, file_workflows::Window, hierarchy::scene::SvgOptions};
                if !path.is_absolute() {
                    return Err(Failure::new("invalid_request", "Expected an absolute path"));
                }
                let layers = layers
                    .into_iter()
                    .map(|[number, datatype]| Layer { number, datatype })
                    .collect();
                let clip = self.current()?.svg_clip(
                    &cell,
                    Window::new(Point { x: x0, y: y0 }, Point { x: x1, y: y1 })?,
                    SvgOptions {
                        layers: Some(&layers),
                        view: self.view.as_ref(),
                        labels: labels.unwrap_or(true),
                        transparent: transparent.unwrap_or(false),
                        ..Default::default()
                    },
                )?;
                let reply = success(id, &clip.report)?;
                clip.save_new(path)?;
                Ok(reply)
            }
            Command::Mesh3d {
                cell,
                window: [x0, y0, x1, y1],
                layers,
                stack,
            } => {
                use layouttk::{Point, file_workflows::Window, hierarchy::scene::Viewer3dOptions};
                let layers = layers
                    .into_iter()
                    .map(|[number, datatype]| Layer { number, datatype })
                    .collect();
                let solids = self.current()?.solids_3d(
                    Some(&cell),
                    Some(Window::new(Point { x: x0, y: y0 }, Point { x: x1, y: y1 })?),
                    Viewer3dOptions {
                        layers: Some(&layers),
                        view: self.view.as_ref(),
                        stack: stack.as_deref(),
                        ..Default::default()
                    },
                )?;
                let (report, payload) = mesh::encode(solids)?;
                let reply = success(id, report)?;
                self.payload = payload;
                Ok(reply)
            }
            Command::Export3d {
                path,
                cell,
                window: [x0, y0, x1, y1],
                layers,
                stack,
            } => {
                use layouttk::{Point, file_workflows::Window, hierarchy::scene::Viewer3dOptions};
                if !path.is_absolute() {
                    return Err(Failure::new("invalid_request", "Expected an absolute path"));
                }
                let layers = layers
                    .into_iter()
                    .map(|[number, datatype]| Layer { number, datatype })
                    .collect();
                let viewer = self.current()?.viewer_3d(
                    Some(&cell),
                    Some(Window::new(Point { x: x0, y: y0 }, Point { x: x1, y: y1 })?),
                    Viewer3dOptions {
                        layers: Some(&layers),
                        view: self.view.as_ref(),
                        stack: stack.as_deref(),
                        ..Default::default()
                    },
                )?;
                let reply = success(id, &viewer.report)?;
                viewer.save_new(path)?;
                Ok(reply)
            }
            mode @ (Command::Doctor | Command::Repair | Command::Optimize) => {
                let repair = matches!(mode, Command::Repair);
                let (_, report) = self.current()?.layout().maintenance(
                    repair,
                    repair,
                    matches!(mode, Command::Optimize),
                )?;
                success(id, report)
            }
            Command::Check {
                to,
                expand_repetitions,
                label_edit,
                oas_text_anchors,
            } => {
                let format = match to.as_str() {
                    "gds" => layouttk::Format::Gdsii,
                    "oas" => layouttk::Format::Oasis,
                    _ => return Err(Failure::new("invalid_request", "Expected gds or oas")),
                };
                let (_, report) = copy::prepare(
                    self.current()?.layout(),
                    format,
                    expand_repetitions,
                    label_edit,
                    oas_text_anchors,
                )?;
                success(id, report)
            }
            Command::ExportCopy {
                path,
                expand_repetitions,
                label_edit,
                oas_text_anchors,
            } => {
                let exact = label_edit.is_none();
                let reply = copy::export(
                    id,
                    self.current()?.layout(),
                    &path,
                    expand_repetitions,
                    label_edit,
                    oas_text_anchors,
                )?;
                if exact {
                    self.history.mark_saved();
                }
                Ok(reply)
            }
            Command::Compare { path, cell } => {
                success(id, compare(self.current()?, &read_layout(&path)?, &cell)?)
            }
        }
    }

    fn request(&mut self, line: &[u8]) -> Vec<u8> {
        match serde_json::from_slice::<Request>(line) {
            Ok(request) => {
                let id = request.id;
                self.execute(request).unwrap_or_else(|e| e.response(id))
            }
            Err(error) => {
                #[derive(Deserialize)]
                struct Correlation {
                    id: i64,
                }
                let id = serde_json::from_slice::<Correlation>(line).map_or(0, |q| q.id);
                Failure::new("invalid_request", error).response(id)
            }
        }
    }
}

fn main() -> io::Result<()> {
    let mut input = io::stdin().lock();
    let mut output = io::stdout().lock();
    let mut session = Session::default();
    let mut line = Vec::new();
    loop {
        line.clear();
        let count = input
            .by_ref()
            .take(MAX_REQUEST as u64 + 1)
            .read_until(b'\n', &mut line)?;
        if count == 0 {
            return Ok(());
        }
        let response = if count > MAX_REQUEST {
            if !line.ends_with(b"\n") {
                input.skip_until(b'\n')?;
            }
            Failure::new("request_limit", "request exceeds 1 MiB").response(0)
        } else {
            session.request(&line)
        };
        output.write_all(&response)?;
        output.write_all(b"\n")?;
        output.write_all(&std::mem::take(&mut session.payload))?;
        output.flush()?;
    }
}
