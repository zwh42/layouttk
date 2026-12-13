//! Single-document, read-only desktop worker. The owning window controls its lifetime.
mod document;

use document::{compare, open_report, preflight, read_layout};
use layouttk::Layer;
use layouttk::hierarchy::scene::SceneIndex;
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
    Open {
        path: PathBuf,
    },
    Frame {
        cell: String,
        window: [i64; 4],
        layers: Option<Vec<[u32; 2]>>,
        dbu_per_pixel: f64,
    },
    Doctor,
    Repair,
    Optimize,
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
}

impl Session {
    fn current(&self) -> Result<&SceneIndex> {
        self.scene
            .as_ref()
            .ok_or_else(|| Failure::new("no_document", "Open a layout first"))
    }

    fn execute(&mut self, request: Request) -> Result<Vec<u8>> {
        let id = request.id;
        match request.command {
            Command::Open { path } => {
                let scene = SceneIndex::new(read_layout(&path)?)?;
                let reply = success(id, open_report(&scene)?)?;
                // Keep the previous snapshot until the full metadata reply is ready.
                self.scene = Some(scene);
                Ok(reply)
            }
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
            mode @ (Command::Doctor | Command::Repair | Command::Optimize) => {
                let repair = matches!(mode, Command::Repair);
                let (_, report) = self.current()?.layout().maintenance(
                    repair,
                    repair,
                    matches!(mode, Command::Optimize),
                )?;
                success(id, report)
            }
            Command::Check { to } => success(id, preflight(self.current()?.layout(), &to)?),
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
        output.flush()?;
    }
}
