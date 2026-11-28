"""GDSII stream utilities compatible with gdspy's cell and timestamp conventions."""

from __future__ import annotations

import datetime as dt
import io
import os
import shutil
import tempfile
from collections.abc import Iterable
from typing import Any, BinaryIO, Self

from ._native import (
    Layout,
    _gds_cell_bytes,
    _gds_cells,
    _gds_element_bytes,
    _gds_set_timestamp,
    _gds_sha1,
    _gds_units,
    _GdsWriter,
)

_Path = str | os.PathLike[str]


def _source(source: _Path | BinaryIO) -> tuple[_Path | None, bytes]:
    if hasattr(source, "read"):
        return None, source.read()
    return source, b""


def _timestamp(value: dt.datetime) -> tuple[int, int, int, int, int, int]:
    return (value.year, value.month, value.day, value.hour, value.minute, value.second)


def get_gds_units(infile: _Path | BinaryIO) -> tuple[float, float]:
    """Return the file's (user unit, database-unit precision), both in metres."""
    if hasattr(infile, "read"):
        # Stop at UNITS and leave a caller-owned stream at the following record,
        # including for chunked streams that cannot seek.
        def read_exact(size: int) -> bytes:
            data = bytearray()
            while len(data) < size:
                block = infile.read(size - len(data))
                if not block:
                    raise ValueError("truncated GDSII header")
                data.extend(block)
            return bytes(data)

        data = bytearray()
        while True:
            header = read_exact(4)
            size = int.from_bytes(header[:2], "big")
            if (
                size < 4
                or size % 2
                or header[2]
                not in {
                    0,
                    1,
                    2,
                    3,
                    31,
                    32,
                    34,
                    35,
                    54,
                    55,
                    56,
                    57,
                    58,
                    59,
                }
            ):
                raise ValueError("invalid GDSII library header")
            data.extend(header)
            data.extend(read_exact(size - 4))
            if header[2] == 3:
                return _gds_units(None, bytes(data))
    return _gds_units(infile, b"")


def get_binary_cells(infile: _Path | BinaryIO) -> dict[str, bytes]:
    """Load original BGNSTR…ENDSTR byte strings, keyed by cell name.

    When reusing the cells in another stream, retain the source database unit
    and include their referenced cells.
    """
    return _gds_cells(*_source(infile))


def element_bytes(layout: Layout, cell: str, index: int) -> bytes:
    """Encode one stored element, addressed by its zero-based index in the cell.

    The returned fragment starts with BOUNDARY, PATH, TEXT, SREF or AREF,
    includes the element's ordered PROPATTR/PROPVALUE records, and ends at
    ENDEL. Library metadata, the cell envelope and referenced cells are
    outside its scope. Unsupported element features raise a layout error.

    The fragment uses layout.dbu_meters. To use a different destination
    grid, pass the result of layout.regrid(factor) or layout.resample(dbu).
    """
    return _gds_element_bytes(layout, cell, index)


def cell_bytes(
    layout: Layout, cell: str, *, timestamp: dt.datetime | None = None
) -> bytes:
    """Encode an editable cell from BGNSTR to ENDSTR on its current DBU grid.

    Includes STRNAME and the element records in stored order. Both BGNSTR
    timestamps use the specified datetime or the regular writer's fixed
    default. Pass these bytes to GdsWriter.write_binary_cells in a library
    with matching precision. Add referenced cell definitions separately.
    """
    return _gds_cell_bytes(layout, cell, _timestamp(timestamp) if timestamp else None)


def gdsii_hash(filename: _Path | BinaryIO, engine: Any = None) -> str:
    """Hash sorted raw cell bodies; library metadata and cell timestamps are excluded."""
    if engine is None:
        return _gds_sha1(*_source(filename))
    for body in sorted(raw[28:-4] for raw in get_binary_cells(filename).values()):
        engine.update(body)
    return engine.hexdigest()


def set_gdsii_timestamp(filename: _Path, timestamp: dt.datetime) -> None:
    """Atomically update all library and cell timestamps using the supplied calendar fields."""
    _gds_set_timestamp(filename, _timestamp(timestamp))


class GdsWriter:
    """Incrementally assemble a GDSII library, committing the output on close.

    Use write_cell(layout, name=...) for a native Layout, write_cell(cell) for a
    gdspy-compatible object exposing to_gds, or write_binary_cells(...) for raw
    structures that already use the writer's precision.
    """

    def __init__(
        self,
        outfile: _Path | BinaryIO,
        name: str = "library",
        unit: float = 1e-6,
        precision: float = 1e-9,
        timestamp: dt.datetime | None = None,
        *,
        allow_external_references: bool = False,
    ) -> None:
        self._destination: BinaryIO | None = None
        self._directory: tempfile.TemporaryDirectory[str] | None = None
        self._target: _Path
        if isinstance(outfile, (str, os.PathLike)):
            self._target = outfile
        else:
            self._destination = outfile
            self._directory = tempfile.TemporaryDirectory()
            self._target = os.path.join(self._directory.name, "stream.gds")
        self._timestamp = timestamp or dt.datetime.now()
        self._writer = _GdsWriter(
            self._target,
            name,
            unit,
            precision,
            _timestamp(self._timestamp),
            allow_external_references,
        )
        self._scale = unit / precision
        self._closed = False

    def write_cell(
        self,
        cell: Any,
        timestamp: dt.datetime | None = None,
        *,
        name: str | None = None,
    ) -> GdsWriter:
        if isinstance(cell, Layout):
            if name is None:
                (name,) = cell.cell_names
            self._writer.write_layout_cell(
                cell, name, _timestamp(timestamp) if timestamp else None
            )
        elif hasattr(cell, "to_gds"):
            buffer = io.BytesIO()
            cell.to_gds(buffer, self._scale, timestamp or self._timestamp)
            self._writer.write_binary_cell(buffer.getvalue())
        else:
            raise TypeError("expected Layout or a cell with a to_gds method")
        return self

    def write_binary_cells(self, binary_cells: Iterable[bytes]) -> GdsWriter:
        for data in binary_cells:
            self._writer.write_binary_cell(data)
        return self

    def close(self) -> None:
        if self._closed:
            return
        try:
            self._writer.close()
            if self._destination is not None:
                with open(self._target, "rb") as source:
                    shutil.copyfileobj(source, self._destination)
        finally:
            self._closed = True
            if self._directory:
                self._directory.cleanup()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        if exc_type is None:
            self.close()
        else:
            self._writer.abort()
            self._closed = True
            if self._directory:
                self._directory.cleanup()
