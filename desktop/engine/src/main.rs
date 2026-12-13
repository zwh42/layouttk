//! Single-document desktop worker. The owning window controls its lifetime.
mod document;
mod drawing;
mod drc;
mod editor;
mod instances;
mod layers;
mod pcell;
mod ring;
mod rules;
mod shapes;
mod snap;

use document::{compare, preflight, read_layout};
use editor::{Edit, Editor};
use layouttk::Layer;
use serde::{Deserialize, Serialize};
use shapes::Action;
use std::collections::BTreeSet;
use std::io::{self, BufRead, Read, Write};
use std::path::PathBuf;

const MAX_REQUEST: usize = 1024 * 1024;
const MAX_REPLY: usize = 32 * 1024 * 1024;
const MAX_ERROR: usize = 8192;
const MAX_ITEMS: usize = 25_000;
const MAX_HISTORY_BYTES: usize = 8 * 1024 * 1024;

#[derive(Deserialize)]
struct Request {
    id: i64,
    #[serde(flatten)]
    command: Command,
}

#[derive(Deserialize)]
#[serde(tag = "op", rename_all = "snake_case", deny_unknown_fields)]
enum Command {
    New {
        cell: String,
        dbu_nm: f64,
    },
    AddCell {
        name: String,
    },
    Draw {
        cell: String,
        layer: [u32; 2],
        kind: String,
        points: Vec<[i64; 2]>,
        width: Option<i64>,
    },
    Geometry {
        cell: String,
        element: usize,
    },
    Reshape {
        cell: String,
        element: usize,
        points: Vec<[i64; 2]>,
        width: Option<i64>,
    },
    Translate {
        cell: String,
        elements: Vec<usize>,
        dx: i64,
        dy: i64,
    },
    Transform {
        cell: String,
        elements: Vec<usize>,
        operation: String,
        pivot: Option<[i64; 2]>,
    },
    Duplicate {
        cell: String,
        elements: Vec<usize>,
        columns: u32,
        rows: u32,
        dx: i64,
        dy: i64,
    },
    Relayer {
        cell: String,
        elements: Vec<usize>,
        layer: [u32; 2],
    },
    LayerBoolean {
        cell: String,
        left: [u32; 2],
        right: [u32; 2],
        operation: String,
        layer: [u32; 2],
    },
    Ring {
        cell: String,
        layer: [u32; 2],
        center: [i64; 2],
        radius: i64,
        width: i64,
        gap: i64,
        length: i64,
    },
    Instance {
        cell: String,
        element: usize,
    },
    Place {
        cell: String,
        element: Option<usize>,
        target: String,
        origin: [i64; 2],
        angle: f64,
        mirror: bool,
    },
    RemoveInstance {
        cell: String,
        element: usize,
    },
    RingPcell {
        cell: String,
        element: Option<usize>,
        center: [i64; 2],
        parameters: pcell::Parameters,
    },
    Drc {
        cell: String,
        layer: [u32; 2],
        grid: i64,
        min_width: i64,
        min_space: i64,
        min_area: i64,
    },
    InspectRules {
        cell: String,
        layer: [u32; 2],
        grid: i64,
        min_width: i64,
        min_space: i64,
    },
    Delete {
        cell: String,
        elements: Vec<usize>,
    },
    Boolean {
        cell: String,
        elements: Vec<usize>,
        operation: String,
        layer: [u32; 2],
        keep_originals: bool,
    },
    Open {
        path: PathBuf,
    },
    Frame {
        cell: String,
        window: [i64; 4],
        layers: Option<Vec<[u32; 2]>>,
        dbu_per_pixel: f64,
    },
    Move {
        cell: String,
        element: usize,
        dx: i64,
        dy: i64,
    },
    SetText {
        cell: String,
        element: usize,
        text: String,
    },
    Undo,
    Redo,
    SaveAs {
        path: PathBuf,
    },
    Check {
        to: String,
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
            layouttk::Error::Io(ref e) if e.kind() == io::ErrorKind::FileTooLarge => "file_limit",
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
    editor: Option<Editor>,
}

impl Session {
    fn current(&mut self) -> Result<&mut Editor> {
        self.editor
            .as_mut()
            .ok_or_else(|| Failure::new("no_document", "Open a layout first"))
    }

    fn replace_document(&mut self, id: i64, editor: Editor) -> Result<Vec<u8>> {
        let reply = editor.inventory(id)?;
        // Keep the previous snapshot until the full metadata reply is ready.
        self.editor = Some(editor);
        Ok(reply)
    }

    fn execute(&mut self, request: Request) -> Result<Vec<u8>> {
        let id = request.id;
        match request.command {
            Command::Open { path } => self.replace_document(id, Editor::open(&path)?),
            Command::New { cell, dbu_nm } => self.replace_document(id, Editor::new(cell, dbu_nm)?),
            Command::AddCell { name } => self.current()?.add_cell(id, name),
            Command::Draw {
                cell,
                layer,
                kind,
                points,
                width,
            } => self.current()?.shapes(
                id,
                &cell,
                Action::Append(drawing::draw(&kind, layer, points, width)?),
            ),
            Command::Geometry { cell, element } => self.current()?.geometry(id, &cell, element),
            Command::Reshape {
                cell,
                element,
                points,
                width,
            } => self.current()?.shapes(
                id,
                &cell,
                Action::Reshape {
                    element,
                    points,
                    width,
                },
            ),
            Command::Translate {
                cell,
                elements,
                dx,
                dy,
            } => self
                .current()?
                .shapes(id, &cell, Action::Translate { elements, dx, dy }),
            Command::Transform {
                cell,
                elements,
                operation,
                pivot,
            } => self.current()?.shapes(
                id,
                &cell,
                Action::Transform {
                    elements,
                    operation,
                    pivot,
                },
            ),
            Command::Duplicate {
                cell,
                elements,
                columns,
                rows,
                dx,
                dy,
            } => self.current()?.shapes(
                id,
                &cell,
                Action::Duplicate {
                    elements,
                    columns,
                    rows,
                    dx,
                    dy,
                },
            ),
            Command::Relayer {
                cell,
                elements,
                layer,
            } => self
                .current()?
                .shapes(id, &cell, Action::Relayer { elements, layer }),
            Command::Ring {
                cell,
                layer,
                center,
                radius,
                width,
                gap,
                length,
            } => self.current()?.shapes(
                id,
                &cell,
                Action::AppendMany(ring::ring(layer, center, radius, width, gap, length)?),
            ),
            Command::LayerBoolean {
                cell,
                left,
                right,
                operation,
                layer,
            } => {
                let editor = self.current()?;
                let shapes =
                    layers::boolean(editor.scene().cell(&cell)?, left, right, &operation, layer)?;
                editor.shapes(id, &cell, Action::AppendMany(shapes))
            }
            Command::Instance { cell, element } => {
                let editor = self.current()?;
                let parent = editor.definition(&cell)?;
                success(
                    id,
                    instances::inspect(editor.scene().layout(), parent, element)?,
                )
            }
            Command::Place {
                cell,
                element,
                target,
                origin,
                angle,
                mirror,
            } => self.current()?.placement(id, &cell, |layout, parent| {
                instances::prepare(layout, parent, element, &target, origin, angle, mirror)
            }),
            Command::RemoveInstance { cell, element } => {
                self.current()?.placement(id, &cell, |layout, parent| {
                    instances::remove(layout, parent, element).map(Some)
                })
            }
            Command::RingPcell {
                cell,
                element,
                center,
                parameters,
            } => self
                .current()?
                .ring_pcell(id, &cell, element, center, parameters),
            Command::Drc {
                cell,
                layer,
                grid,
                min_width,
                min_space,
                min_area,
            } => {
                let layout = self.current()?.scene().layout();
                success(
                    id,
                    drc::check(layout, &cell, layer, grid, min_width, min_space, min_area)?,
                )
            }
            Command::InspectRules {
                cell,
                layer,
                grid,
                min_width,
                min_space,
            } => {
                let definition = self.current()?.scene().cell(&cell)?;
                success(
                    id,
                    rules::inspect_rules(definition, layer, grid, min_width, min_space)?,
                )
            }
            Command::Delete { cell, elements } => {
                self.current()?.shapes(id, &cell, Action::Delete(elements))
            }
            Command::Boolean {
                cell,
                elements,
                operation,
                layer,
                keep_originals,
            } => self.current()?.shapes(
                id,
                &cell,
                Action::Boolean {
                    elements,
                    operation,
                    layer,
                    keep_originals,
                },
            ),
            Command::Move {
                cell,
                element,
                dx,
                dy,
            } => self
                .current()?
                .edit(id, &cell, element, Edit::Move { dx, dy }),
            Command::SetText {
                cell,
                element,
                text,
            } => self.current()?.edit(id, &cell, element, Edit::Text(text)),
            Command::Undo => self.current()?.undo(id),
            Command::Redo => self.current()?.redo(id),
            Command::SaveAs { path } => self.current()?.save_as(id, &path),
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
                let scene = self.current()?.scene();
                let items =
                    scene.render(&cell, window, layers.as_ref(), dbu_per_pixel, MAX_ITEMS)?;
                success(id, document::frame_report(scene, &cell, items, window)?)
            }
            Command::Check { to } => success(id, preflight(self.current()?.scene().layout(), &to)?),
            Command::Compare { path, cell } => success(
                id,
                compare(self.current()?.scene(), &read_layout(&path)?, &cell)?,
            ),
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
        output.flush()?;
    }
}
