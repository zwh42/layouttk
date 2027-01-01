use std::fs::File;
use std::io::{BufRead, Read};
use std::path::PathBuf;

use layouttk::ReadOptions;
use layouttk::generation::{DEFAULT_LIMIT, MAX_SPEC_BYTES, Request, mask::MAX_IMAGE_BYTES};

use super::{CliResult, Output};

pub(super) const HELP: &str = r#"Examples:
  layouttk generate --prompt "Create a 3x2 array of rectangles on layer 7/0, size 80x40 nm, pitch 200x120 nm"
  layouttk generate --prompt "在 7/0 层生成 3 列 2 行圆阵列，直径 80 nm，周期 200 nm" -o dots.oas
  layouttk generate --image logo.png --prompt "image on layer 7/0, pixel 10 nm, luma threshold 128, dark" -o logo.oas
  layouttk generate design.json --output chip.oas --input-sha256 DIGEST

Omit --output to encode and read back in memory. Inspect report.audit, bounds,
input_sha256 and, for a prompt, resolved_spec. Repeat with a fresh .oas/.oasis name.
A prompt uses a rectangle (size), square (side), circle (radius or diameter) or image. Specify
layer L/D, dimensions in nm or um, optional grid (default 1 nm) and origin (x,y) nm
(default 0,0; circle center or lower-left). Arrays use columns x rows, pitch or
edge gap. You can give both x pitch and y pitch. Image arrays require pitch.
Unrecognized clauses fail. See describe --json generate for limits.

For custom or multi-layer patterns use the v1 JSON syntax from create --help:
{"version":1,"name":"MASK","dbu_nm":1,"cells":[{"name":"TOP","elements":[{"kind":"reference","target":"P","origin":[0,0],"array":{"columns":3,"rows":2,"column_step":[200,0],"row_step":[0,120]}}]},{"name":"P","elements":[{"kind":"rectangle","layer":[7,0],"corner1":[0,0],"corner2":[80,40]}]}]}
Use one top cell, unit scale and quarter turns. Add one image element with --image:
{"kind":"image","layer":[7,0],"origin":[0,0],"pixel_size":10,"channel":"luma","threshold":128,"foreground":"dark"}
Channel: luma, red, green, blue or alpha. Light selects >= threshold, dark selects <.
Prompts also accept a comparison such as luma >= 128 or alpha < 128.
Fully transparent pixels are empty on color channels. Row zero is at the top.
Image limits: 32 MiB, 16777216 pixels, 262144 merged rectangles. JSON limit: 1 MiB."#;

#[derive(clap::Args)]
pub(super) struct Args {
    /// Version 1 design JSON, or - for stdin. Use exactly one of SPEC and --prompt.
    #[arg(
        value_name = "SPEC.json|-",
        required_unless_present = "prompt",
        conflicts_with = "prompt"
    )]
    spec: Option<PathBuf>,
    /// Short English or Chinese description with explicit layer, shape and measurements.
    #[arg(long, value_name = "TEXT")]
    prompt: Option<String>,
    /// Local PNG or JPEG corresponding to the one image element.
    #[arg(long)]
    image: Option<PathBuf>,
    /// New OASIS filename. Without this option no file is written.
    #[arg(short, long)]
    output: Option<PathBuf>,
    /// Require the normalized design and image fingerprint from a previous preview.
    #[arg(long)]
    input_sha256: Option<String>,
    /// Maximum placements and maximum placed shape/text records, counted separately.
    #[arg(long, default_value_t = DEFAULT_LIMIT)]
    limit: usize,
}

fn read_limited(reader: impl Read, limit: usize) -> CliResult<Vec<u8>> {
    let mut bytes = Vec::new();
    reader.take(limit as u64 + 1).read_to_end(&mut bytes)?;
    Ok(bytes)
}

impl Args {
    pub(super) fn run(
        self,
        options: ReadOptions<'_>,
        stdin: &mut dyn BufRead,
        out: &mut Output<'_>,
    ) -> CliResult<()> {
        let request = if let Some(text) = self.prompt {
            Request::from_prompt(&text)?
        } else {
            let path = self.spec.ok_or("supply a prompt or a specification")?;
            let bytes = if path.as_os_str() == "-" {
                read_limited(stdin, MAX_SPEC_BYTES)?
            } else {
                read_limited(File::open(path)?, MAX_SPEC_BYTES)?
            };
            Request::from_json(&bytes)?
        };
        request.validate(self.image.is_some())?;
        let image = self
            .image
            .map(|path| read_limited(File::open(path)?, MAX_IMAGE_BYTES))
            .transpose()?;
        let result = request.generate(image.as_deref(), self.limit, options.oas_budget_bytes)?;
        if let Some(expected) = self.input_sha256 {
            result.check_input(&expected)?;
        }
        let mut report = serde_json::to_value(result.report())?;
        if let Some(path) = self.output {
            result.save_new(&path)?;
            report["file"] = path.to_string_lossy().as_ref().into();
        }
        out.report("ok", report)
    }
}
