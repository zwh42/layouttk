//! Disposable, local material cache. Source order is significant for clip output.
//! Each block belongs to one cell and carries up to four local extents.
//! A footer locates the checksummed directory without rereading material.
use super::{Aabb, ClipOptions, ClipPlan, HashedInput, Window, material, validate_clip};
use crate::{Element, Error, Layer, Layout, ReadOptions, Result};
use flate2::{Compression, read::ZlibDecoder, write::ZlibEncoder};
use serde::{Deserialize, Serialize};
use sha1::{Digest, Sha1};
use std::collections::BTreeSet;
use std::fs::File;
use std::io::{self, Read, Seek, SeekFrom, Write};
use std::path::Path;
use std::sync::Mutex;

const MAGIC: &[u8; 8] = b"LTKIDX02";
const FOOTER: u64 = 8 + 20 + 8;
const MAX_DIRECTORY: u64 = 512 << 20;
const MAX_BLOCK: u64 = 256 << 20;

#[derive(Serialize, Deserialize)]
struct Block {
    cell: usize,
    bounds: Vec<Aabb>,
    pad: i128,
    offset: u64,
    length: u64,
    digest: [u8; 20],
}

#[derive(Serialize, Deserialize)]
struct Directory {
    version: String,
    source: [u8; 20],
    layers: Option<BTreeSet<Layer>>,
    budget: usize,
    plan: ClipPlan,
    blocks: Vec<Block>,
}

fn invalid(e: serde_json::Error) -> Error {
    Error::invalid(format!("clip index encoding: {e}"))
}

#[derive(Default)]
struct Builder {
    blocks: Vec<Block>,
    data: Vec<u8>,
    cell: usize,
    bounds: Vec<Aabb>,
    pad: i128,
}

// Keep record order, but avoid reading an entire block for the gap between
// distant runs of shapes. The heuristic affects pruning only. Every original
// box is contained by at least one stored extent.
fn span(bb: Aabb) -> i128 {
    bb.max_x - bb.min_x + (bb.max_y - bb.min_y)
}

impl Builder {
    fn include(&mut self, next: Aabb) {
        let can_split = self.bounds.len() < 4;
        let Some(nearest) = self
            .bounds
            .iter_mut()
            .min_by_key(|bb| span(bb.union(next)) - span(**bb))
        else {
            self.bounds.push(next);
            return;
        };
        let joined = nearest.union(next);
        if can_split && span(joined) > 2 * (span(*nearest) + span(next)) {
            self.bounds.push(next);
        } else {
            *nearest = joined;
        }
    }

    fn take_bounds(&mut self) -> Vec<Aabb> {
        let mut boxes = std::mem::take(&mut self.bounds);
        if boxes.len() > 1 {
            let hull = boxes.iter().copied().reduce(Aabb::union).unwrap();
            if span(hull) <= 2 * boxes.iter().copied().map(span).sum::<i128>() {
                boxes.clear();
                boxes.push(hull);
            }
        }
        boxes
    }

    fn flush(&mut self, file: &mut File) -> Result<()> {
        if self.data.is_empty() {
            return Ok(());
        }
        if self.data.len() as u64 > MAX_BLOCK {
            return Err(Error::invalid("clip index record exceeds block size limit"));
        }
        let mut encoder = ZlibEncoder::new(Vec::new(), Compression::fast());
        encoder.write_all(&self.data)?;
        let bytes = encoder.finish()?;
        let bounds = self.take_bounds();
        self.blocks.push(Block {
            cell: self.cell,
            bounds,
            pad: std::mem::take(&mut self.pad),
            offset: file.stream_position()?,
            length: bytes.len() as u64,
            digest: Sha1::digest(&bytes).into(),
        });
        file.write_all(&bytes)?;
        self.data.clear();
        Ok(())
    }
}

fn check_source(path: &Path, before: &std::fs::Metadata) -> Result<()> {
    let after = path.metadata()?;
    if before.len() != after.len() || before.modified()? != after.modified()? {
        return Err(Error::invalid("source changed while opening clip index"));
    }
    Ok(())
}

fn build(
    path: &Path,
    mut source: File,
    cache: &Path,
    read: ReadOptions<'_>,
) -> Result<(File, Directory)> {
    let before = source.metadata()?;
    let mut tmp = tempfile::NamedTempFile::new_in(cache.parent().unwrap_or(Path::new(".")))?;
    let mut hash = Sha1::new();
    let mut writer = Builder::default();
    let mut input = HashedInput {
        file: &mut source,
        hash: &mut hash,
    };
    let plan = ClipPlan::scan(&mut input, read, |cell, element, bounds, pad| {
        if cell != writer.cell || writer.data.len() >= 64 * 1024 {
            writer.flush(tmp.as_file_mut())?;
        }
        writer.cell = cell;
        if let Some(bb) = bounds {
            writer.include(bb);
        }
        writer.pad = writer.pad.max(pad);
        serde_json::to_writer(&mut writer.data, element.unadorned()).map_err(invalid)?;
        writer.data.push(b'\n');
        Ok(())
    })?;
    // Include trailing padding even when a decoder stops at the end record.
    io::copy(&mut input, &mut io::sink())?;
    writer.flush(tmp.as_file_mut())?;
    let directory = Directory {
        version: env!("CARGO_PKG_VERSION").to_owned(),
        source: hash.finalize().into(),
        layers: read.layers.cloned(),
        budget: read.oas_budget_bytes,
        plan,
        blocks: writer.blocks,
    };
    let bytes = serde_json::to_vec(&directory).map_err(invalid)?;
    let size = bytes.len() as u64;
    if size > MAX_DIRECTORY {
        return Err(Error::invalid("clip index directory size limit exceeded"));
    }
    tmp.write_all(&bytes)?;
    tmp.write_all(&size.to_le_bytes())?;
    tmp.write_all(&Sha1::digest(&bytes))?;
    tmp.write_all(MAGIC)?;
    check_source(path, &before)?;
    let file = tmp.persist_noclobber(cache).map_err(|e| e.error)?;
    Ok((file, directory))
}

fn reopen(mut source: File, file: &mut File, read: ReadOptions<'_>) -> Result<Directory> {
    let bad = || Error::invalid("invalid or damaged clip index");
    let end = file.metadata()?.len().checked_sub(FOOTER).ok_or_else(bad)?;
    file.seek(SeekFrom::Start(end))?;
    let mut length = [0; 8];
    let mut digest = [0; 20];
    let mut magic = [0; 8];
    file.read_exact(&mut length)?;
    file.read_exact(&mut digest)?;
    file.read_exact(&mut magic)?;
    let length = u64::from_le_bytes(length);
    if &magic != MAGIC || length > MAX_DIRECTORY || length > end {
        return Err(bad());
    }
    let start = end - length;
    file.seek(SeekFrom::Start(start))?;
    let mut bytes = vec![0; length as usize];
    file.read_exact(&mut bytes)?;
    if Sha1::digest(&bytes)[..] != digest {
        return Err(bad());
    }
    let dir: Directory = serde_json::from_slice(&bytes).map_err(invalid)?;
    drop(bytes);
    if dir.version != env!("CARGO_PKG_VERSION")
        || dir.layers.as_ref() != read.layers
        || dir.budget != read.oas_budget_bytes
    {
        return Err(Error::invalid(
            "clip index version, layers or read budget mismatch",
        ));
    }
    let n = dir.plan.graph.cells.len();
    if dir.plan.local_bounds.len() != n || dir.plan.local_abs_pad.len() != n {
        return Err(bad());
    }
    dir.plan.graph.validate()?;
    let mut pos = 0;
    for block in &dir.blocks {
        if block.offset != pos
            || block.cell >= n
            || block.length > MAX_BLOCK * 2
            || block.bounds.len() > 4
        {
            return Err(bad());
        }
        pos = pos.checked_add(block.length).ok_or_else(bad)?;
    }
    if pos != start {
        return Err(bad());
    }
    let mut hash = Sha1::new();
    io::copy(
        &mut HashedInput {
            file: &mut source,
            hash: &mut hash,
        },
        &mut io::sink(),
    )?;
    if hash.finalize()[..] != dir.source {
        return Err(Error::invalid("clip index source fingerprint mismatch"));
    }
    Ok(dir)
}

/// A reusable snapshot for clipping new windows without decoding the source again.
/// Use only trusted local cache paths. Checksums detect accidental damage, not forgery.
pub struct ClipIndex {
    file: Mutex<File>,
    dir: Directory,
    reused: bool,
}

impl ClipIndex {
    /// Build a new .lti file in one decode, or check an existing index against the
    /// entire input and the exact layer selection and OASIS budget. Never replace a file.
    pub fn open(
        path: impl AsRef<Path>,
        cache: impl AsRef<Path>,
        read: ReadOptions<'_>,
    ) -> Result<Self> {
        let cache = cache.as_ref();
        if cache.extension().and_then(|x| x.to_str()) != Some("lti") {
            return Err(Error::invalid("clip index requires a .lti filename"));
        }
        let path = path.as_ref();
        let source = File::open(path)?;
        let (file, dir, reused) = match File::open(cache) {
            Ok(mut file) => {
                let before = source.metadata()?;
                let dir = reopen(source, &mut file, read)?;
                check_source(path, &before)?;
                (file, dir, true)
            }
            Err(e) if e.kind() == io::ErrorKind::NotFound => {
                let (file, dir) = build(path, source, cache, read)?;
                (file, dir, false)
            }
            Err(e) => return Err(e.into()),
        };
        Ok(Self {
            file: Mutex::new(file),
            dir,
            reused,
        })
    }

    /// Whether open verified a previously built cache.
    pub fn reused(&self) -> bool {
        self.reused
    }

    /// Number of independently readable blocks in the cache.
    pub fn blocks(&self) -> usize {
        self.dir.blocks.len()
    }

    /// Read options fixed when the index was built.
    pub fn read_options(&self) -> ReadOptions<'_> {
        ReadOptions {
            layers: self.dir.layers.as_ref(),
            oas_budget_bytes: self.dir.budget,
        }
    }

    /// Same output and limits as clip_file. The read policy must match the index.
    /// Returns the layout and the number of material blocks read for these windows.
    pub fn clip(
        &self,
        top: &str,
        windows: &[Window],
        options: ClipOptions<'_>,
    ) -> Result<(Layout, usize)> {
        validate_clip(windows, &options)?;
        if options.read.layers != self.dir.layers.as_ref()
            || options.read.oas_budget_bytes != self.dir.budget
        {
            return Err(Error::invalid("clip index layers or read budget mismatch"));
        }
        let mut count = 0;
        let layout =
            self.dir
                .plan
                .clip(top, windows, options, |selected, intersects, filter| {
                    let mut bytes = Vec::new();
                    let mut data = Vec::new();
                    for block in &self.dir.blocks {
                        if !selected[block.cell] {
                            continue;
                        }
                        let mut hit = block.bounds.is_empty();
                        for &bb in &block.bounds {
                            if intersects(block.cell, bb, block.pad)? {
                                hit = true;
                                break;
                            }
                        }
                        if !hit {
                            continue;
                        }
                        bytes.resize(block.length as usize, 0);
                        {
                            let mut file = self
                                .file
                                .lock()
                                .map_err(|_| Error::invalid("clip index unavailable"))?;
                            file.seek(SeekFrom::Start(block.offset))?;
                            file.read_exact(&mut bytes)?;
                        }
                        if Sha1::digest(&bytes)[..] != block.digest {
                            return Err(Error::invalid("damaged clip index block"));
                        }
                        count += 1;
                        data.clear();
                        ZlibDecoder::new(&bytes[..])
                            .take(MAX_BLOCK + 1)
                            .read_to_end(&mut data)?;
                        if data.len() as u64 > MAX_BLOCK {
                            return Err(Error::invalid("clip index block size limit exceeded"));
                        }
                        for value in
                            serde_json::Deserializer::from_slice(&data).into_iter::<Element>()
                        {
                            let element = value.map_err(invalid)?;
                            element.validate()?;
                            if !material(&element) {
                                return Err(Error::invalid("unexpected clip index element"));
                            }
                            filter(block.cell, &element)?;
                        }
                    }
                    Ok(())
                })?;
        Ok((layout, count))
    }
}
