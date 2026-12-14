"""Restartable disk-backed windows of placed material, not a hierarchy archive."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from itertools import islice
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from ._native import ClipIndex, Layout, __version__
from .analysis import _box
from .spatial import pair
from .hierarchy import rename_cell


def fingerprint(path):
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _stamp(path):
    s = path.stat()
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


class TileStore:
    """Index exact integer tile coordinates in SQLite. Iterate lazily or fetch one tile."""

    def __init__(
        self,
        path,
        cell,
        cache,
        *,
        size,
        index=None,
        layers=None,
        halo=0,
        limit=100_000,
        vertex_limit=1_000_000,
        oas_budget_bytes=512 * 1024**2,
    ):
        self.path, self.cache = Path(path).resolve(strict=True), Path(cache).resolve()
        if self.cache.exists() and self.path.samefile(self.cache):
            raise ValueError("cache must be separate from input")
        if type(size) is not int or size <= 0 or type(halo) is not int or halo < 0:
            raise ValueError(
                "size must be positive and halo nonnegative in integer DBU"
            )
        self.size, self.halo, self.cell = size, halo, cell
        self.layers = None if layers is None else sorted(set(map(pair, layers)))
        self.options = dict(
            layers=self.layers,
            placement_limit=limit,
            output_vertex_limit=vertex_limit,
            oas_budget_bytes=oas_budget_bytes,
        )
        self.stamp = _stamp(self.path)
        self.sha256 = fingerprint(self.path)
        self._check()
        self.key = json.dumps(
            [2, __version__, self.sha256, cell, size, halo, self.options]
        )
        self.index = None
        if index is not None:
            if Path(index).resolve() == self.cache:
                raise ValueError("clip index must be separate from tile cache")
            self.index = ClipIndex(
                self.path, index, layers=self.layers, oas_budget_bytes=oas_budget_bytes
            )
            self._check()
        with closing(sqlite3.connect(self.cache)) as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS tiles (
                source TEXT, x INTEGER, y INTEGER, data BLOB, digest BLOB,
                PRIMARY KEY(source,x,y)) WITHOUT ROWID""")

    def _check(self):
        if _stamp(self.path) != self.stamp:
            raise ValueError("tile source changed; reopen TileStore")

    def window(self, x, y, *, expanded=False):
        margin = self.halo if expanded else 0
        s = self.size
        window = (
            (x * s - margin, y * s - margin),
            ((x + 1) * s + margin, (y + 1) * s + margin),
        )
        _box(window)
        return window

    def fetch(self, x, y):
        """One WIN_1 cell in root coordinates. Halo is included if configured."""
        return self._batch([(x, y)])[0]

    def _batch(self, indices):
        self._check()
        tiles, missing = {}, []
        with closing(sqlite3.connect(self.cache, timeout=60)) as conn:
            for x, y in indices:
                window = self.window(x, y, expanded=True)
                row = conn.execute(
                    "SELECT data,digest FROM tiles WHERE source=? AND x=? AND y=?",
                    (self.key, x, y),
                ).fetchone()
                if row and hashlib.sha256(row[0]).digest() == row[1]:
                    tiles[x, y] = Layout.from_bytes(row[0])
                else:
                    missing.append(((x, y), window))
            if missing:
                windows = [w for _, w in missing]
                if self.index is None:
                    clip = Layout.clip_file(
                        self.path, self.cell, windows, **self.options
                    )
                else:
                    clip, _ = self.index.clip(
                        self.cell,
                        windows,
                        placement_limit=self.options["placement_limit"],
                        output_vertex_limit=self.options["output_vertex_limit"],
                    )
                self._check()
                with conn:
                    for i, ((x, y), _) in enumerate(missing, 1):
                        name = f"WIN_{i}"
                        tile = clip.extract(name)
                        if i != 1:
                            rename_cell(tile, name, "WIN_1")
                        data = tile.to_bytes("oas")
                        conn.execute(
                            "INSERT OR REPLACE INTO tiles VALUES (?,?,?,?,?)",
                            (self.key, x, y, data, hashlib.sha256(data).digest()),
                        )
                        tiles[x, y] = tile
        self._check()
        return [tiles[index] for index in indices]

    def scan(self, window, *, workers=1, batch_size=8, max_tiles=10_000):
        """Yield aligned core windows in row order. Each batch shares one clip budget."""
        if type(workers) is not int or not 1 <= workers <= 16:
            raise ValueError("workers must be 1..16")
        if type(batch_size) is not int or not 1 <= batch_size <= 64:
            raise ValueError("batch_size must be 1..64")
        x, y, u, v = _box(window)
        s = self.size
        nx, ny = (u - 1) // s - x // s + 1, (v - 1) // s - y // s + 1
        if nx * ny > max_tiles:
            raise ValueError("tile limit exceeded")
        jobs = (
            (i, j)
            for j in range(y // s, y // s + ny)
            for i in range(x // s, x // s + nx)
        )
        with ThreadPoolExecutor(max_workers=workers) as pool:
            pending = deque()
            while batch := list(islice(jobs, batch_size)):
                pending.append((batch, pool.submit(self._batch, batch)))
                if len(pending) == workers:
                    keys, future = pending.popleft()
                    for key, tile in zip(keys, future.result(), strict=True):
                        yield key, self.window(*key), tile
            for keys, future in pending:
                for key, tile in zip(keys, future.result(), strict=True):
                    yield key, self.window(*key), tile
