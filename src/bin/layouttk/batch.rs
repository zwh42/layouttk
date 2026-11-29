use std::fs::File;
use std::io::{BufRead, BufReader, Cursor, Read, Write};
use std::path::PathBuf;

use serde::{Deserialize, Deserializer};
use serde_json::value::RawValue;

use super::{CliResult, Command, Output, output::BatchRow};

pub(super) const HELP: &str = "Example: printf '%s\\n' '{\"id\":\"scan\",\"args\":[\"inventory\",\"chip.oas\"]}' | layouttk batch
Each nonblank JSONL line is an object with args (an array of CLI argument strings), optional id (a string), and optional input (JSON supplied as stdin to this command).
Arguments use the same syntax as a single invocation. Use - in a command's JSON input position to read its input field. Paths are relative to the working directory.
Stdout is JSONL with the request's line number and optional id. The batch stops on the first failure or verification difference unless --keep-going is set. Any such result makes the batch exit 1.
The limit is 1 MiB per line, including the newline. Use files for large inputs. Batch commands cannot be nested. Each successful write is committed before the next request.";

const MAX_LINE_BYTES: usize = 1024 * 1024;

#[derive(clap::Args)]
pub(super) struct Args {
    /// JSONL request file. Use - or omit to read stdin.
    #[arg(value_name = "REQUESTS.jsonl|-", default_value = "-")]
    requests: PathBuf,
    /// Continue after an invalid request, processing error, or verification difference.
    #[arg(long)]
    keep_going: bool,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Request<'a> {
    args: Vec<String>,
    id: Option<String>,
    #[serde(borrow, default, deserialize_with = "inline_input")]
    input: Option<&'a RawValue>,
}

fn inline_input<'de, D: Deserializer<'de>>(
    deserializer: D,
) -> Result<Option<&'de RawValue>, D::Error> {
    <&RawValue>::deserialize(deserializer).map(Some)
}

fn row<'a>(writer: &'a mut dyn Write, line: usize, id: Option<&'a str>) -> Output<'a> {
    Output {
        writer,
        json: true,
        row: Some(BatchRow { line, id }),
        reported: false,
    }
}

fn execute(request: &Request<'_>, budget: usize, out: &mut Output<'_>) -> CliResult<bool> {
    let args = std::iter::once("layouttk").chain(request.args.iter().map(String::as_str));
    let cli = match super::parse(args, budget) {
        Ok(cli) => cli,
        Err(err) if !err.use_stderr() => {
            out.text(&err.to_string())?;
            return Ok(true);
        }
        Err(err) => {
            out.error("invalid_arguments", &err.to_string())?;
            return Ok(false);
        }
    };
    if matches!(cli.command, Command::Batch(_)) {
        out.error("invalid_arguments", "batch commands cannot be nested")?;
        return Ok(false);
    }
    let mut input = Cursor::new(request.input.map_or("", RawValue::get).as_bytes());
    if let Err(err) = super::run(cli, &mut input, out) {
        if !out.reported {
            out.error("operation_failed", &err.to_string())?;
        }
        return Ok(false);
    }
    Ok(true)
}

pub(super) fn run(
    args: Args,
    budget: usize,
    stdin: &mut dyn BufRead,
    writer: &mut dyn Write,
) -> CliResult<()> {
    let mut file;
    let source = if args.requests.as_os_str() == "-" {
        stdin
    } else {
        file = BufReader::new(File::open(&args.requests)?);
        &mut file
    };
    let mut any_failed = false;
    let mut bytes = Vec::new();
    for line in 1.. {
        bytes.clear();
        if (&mut *source)
            .take((MAX_LINE_BYTES + 1) as u64)
            .read_until(b'\n', &mut bytes)?
            == 0
        {
            break;
        }
        let ok = if bytes.len() > MAX_LINE_BYTES {
            row(writer, line, None).error("invalid_request", "request line exceeds 1 MiB")?;
            if args.keep_going && !bytes.ends_with(b"\n") {
                source.skip_until(b'\n')?;
            }
            false
        } else if bytes.iter().all(u8::is_ascii_whitespace) {
            continue;
        } else {
            match serde_json::from_slice::<Request>(&bytes) {
                Ok(request) => execute(
                    &request,
                    budget,
                    &mut row(writer, line, request.id.as_deref()),
                )?,
                Err(err) => {
                    row(writer, line, None).error("invalid_request", &err.to_string())?;
                    false
                }
            }
        };
        if !ok {
            any_failed = true;
            if !args.keep_going {
                break;
            }
        }
    }
    if any_failed {
        return Err("batch request failed".into());
    }
    Ok(())
}
