//! One transport layer outside the layout stream. Both codecs consume EOF,
//! so CRC failures and trailing garbage cannot be hidden behind END/ENDLIB.
use std::io::{self, Read, Write};
use std::path::Path;

pub(super) fn compressed(path: &Path) -> bool {
    path.extension()
        .is_some_and(|ext| ext.eq_ignore_ascii_case("gz"))
}

pub(super) struct Limited<T> {
    pub inner: T,
    pub remaining: usize,
}

fn too_large() -> io::Error {
    io::Error::new(
        io::ErrorKind::InvalidData,
        "gzip layout exceeds the 512 MiB uncompressed limit",
    )
}

impl<T: Read> Read for Limited<T> {
    fn read(&mut self, buf: &mut [u8]) -> io::Result<usize> {
        // Probe for one extra byte, including when the last allowed byte
        // was exactly at the end of the previous buffer.
        let cap = buf.len().min(self.remaining + 1);
        let count = self.inner.read(&mut buf[..cap])?;
        self.remaining = self.remaining.checked_sub(count).ok_or_else(too_large)?;
        Ok(count)
    }
}

impl<T: Write> Write for Limited<T> {
    fn write(&mut self, buf: &[u8]) -> io::Result<usize> {
        if buf.len() > self.remaining {
            return Err(too_large());
        }
        let count = self.inner.write(buf)?;
        self.remaining -= count;
        Ok(count)
    }

    fn flush(&mut self) -> io::Result<()> {
        self.inner.flush()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn limit_probes_eof_and_rejects_an_extra_byte() {
        let mut stream = Limited {
            inner: &b"abc"[..],
            remaining: 2,
        };
        stream.read_exact(&mut [0; 2]).unwrap();
        assert!(stream.read(&mut [0; 1]).is_err());
        let mut stream = Limited {
            inner: &b"ab"[..],
            remaining: 2,
        };
        stream.read_exact(&mut [0; 2]).unwrap();
        assert_eq!(stream.read(&mut [0; 1]).unwrap(), 0);
        let mut stream = Limited {
            inner: Vec::new(),
            remaining: 2,
        };
        stream.write_all(b"ab").unwrap();
        assert!(stream.write_all(b"c").is_err());
        assert_eq!(stream.inner, b"ab");
    }
}
