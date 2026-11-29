use std::io::Write;
use std::path::Path;

use serde::Serialize;
use serde_json::json;

use super::CliResult;

#[derive(Clone, Copy, Serialize)]
pub(super) struct BatchRow<'a> {
    pub line: usize,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub id: Option<&'a str>,
}

pub(super) struct Output<'a> {
    pub writer: &'a mut dyn Write,
    pub json: bool,
    pub row: Option<BatchRow<'a>>,
    pub reported: bool,
}

impl Output<'_> {
    pub fn report(&mut self, status: &str, data: impl Serialize) -> CliResult<()> {
        #[derive(Serialize)]
        struct Report<'a, T> {
            schema_version: u32,
            #[serde(flatten, skip_serializing_if = "Option::is_none")]
            row: Option<BatchRow<'a>>,
            status: &'a str,
            report: T,
        }
        self.write_json(Report {
            schema_version: 1,
            row: self.row,
            status,
            report: data,
        })
    }

    fn write_json(&mut self, data: impl Serialize) -> CliResult<()> {
        if self.row.is_some() {
            serde_json::to_writer(&mut *self.writer, &data)?;
        } else {
            serde_json::to_writer_pretty(&mut *self.writer, &data)?;
        }
        self.writer.write_all(b"\n")?;
        self.writer.flush()?;
        self.reported = true;
        Ok(())
    }

    pub fn data(&mut self, data: impl Serialize) -> CliResult<()> {
        if self.json {
            self.report("ok", data)
        } else {
            self.write_json(data)
        }
    }

    pub fn file(&mut self, file: &Path) -> CliResult<()> {
        if self.json {
            self.report("ok", json!({"file": file.to_string_lossy()}))?;
        }
        Ok(())
    }

    pub fn text(&mut self, text: &str) -> CliResult<()> {
        if self.json {
            self.report("ok", json!({"text": text}))
        } else {
            Ok(self.writer.write_all(text.as_bytes())?)
        }
    }

    pub fn error(&mut self, code: &str, message: &str) -> CliResult<()> {
        if self.json {
            self.report("error", json!({"code": code, "message": message}))
        } else {
            self.report("error", json!({"message": message}))
        }
    }
}
