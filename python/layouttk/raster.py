"""Exchange binary image masks with selected integer-grid layout layers."""

from __future__ import annotations

from collections import defaultdict
from operator import index
from os import PathLike
from typing import TYPE_CHECKING

from . import analysis
from .arrays import PolygonBatch, _numpy
from .hierarchy import DEFAULT_LIMIT

if TYPE_CHECKING:
    import numpy as np

    from ._native import Layout
    from .analysis import Window


def _pitch(pixel_size: int) -> int:
    pitch = index(pixel_size)
    if pitch <= 0:
        raise ValueError("pixel_size must be a positive integer in DBU")
    return pitch


def _rectangles(mask):
    """Merge an identical horizontal run across consecutive rows."""
    np = _numpy()
    active = {}
    for row, values in enumerate(mask):
        edges = np.flatnonzero(np.diff(values, prepend=False, append=False))
        current = {}
        for start, stop in edges.reshape(-1, 2):
            span = int(start), int(stop)
            current[span] = active.pop(span, row)
        for (left, right), top in active.items():
            yield left, top, right, row
        active = current
    for (left, right), top in active.items():
        yield left, top, right, len(mask)


def add_mask(
    layout: Layout,
    cell: str,
    layer: tuple[int, int],
    mask: np.ndarray,
    *,
    origin: tuple[int, int] = (0, 0),
    pixel_size: int = 1,
) -> None:
    """Insert filled pixels from a 2-D bool or integer image into a cell.

    Zero is empty and nonzero is filled. Image row 0 is the top row. Origin
    is the lower-left corner in cell-local DBU. Pixel size is the side of a
    square in DBU. Adjacent runs may share one rectangular polygon.
    """
    np = _numpy()
    if np.ma.isMaskedArray(mask) and np.ma.is_masked(mask):
        raise ValueError("mask contains masked values")
    values = np.asarray(mask)
    if values.ndim != 2 or not all(values.shape):
        raise ValueError(
            "mask must have nonzero height and width and shape (rows, columns)"
        )
    if values.dtype.kind not in "biu":
        raise TypeError("mask must have a boolean or integer dtype")
    pitch = _pitch(pixel_size)
    x0, y0 = map(index, origin)
    height, width = values.shape
    x1, y1 = x0 + width * pitch, y0 + height * pitch
    analysis._box(((x0, y0), (x1, y1)))

    rings = []
    for left, top, right, bottom in _rectangles(values.astype(bool, copy=False)):
        xl, xr = x0 + left * pitch, x0 + right * pitch
        yb, yt = y1 - bottom * pitch, y1 - top * pitch
        rings.append(((xl, yb), (xr, yb), (xr, yt), (xl, yt)))
    vertices = np.asarray(rings, dtype=np.int64).reshape(-1, 2)
    indptr = np.arange(0, len(vertices) + 1, 4, dtype=np.int64)
    PolygonBatch.from_numpy(vertices, indptr).add_to(layout, cell, layer)


def _ceil_div(numerator: int, denominator: int) -> int:
    return -(-numerator // denominator)


def _paint(mask, ring, x0: int, y0: int, pitch: int) -> None:
    # Quantize exact scanline crossings into the first column at or to their
    # right. Use doubled relative coordinates to keep half-DBU samples exact.
    rows, columns = mask.shape
    step = 2 * pitch
    events = defaultdict(list)
    previous = ring[-1]
    for current in ring:
        (ax, ay), (bx, by) = previous, current
        previous = current
        if ay == by:
            continue
        winding = 1 if ay < by else -1
        if winding < 0:
            ax, ay, bx, by = bx, by, ax, ay
        low = 2 * (ay - y0) - pitch
        high = 2 * (by - y0) - pitch
        dx, dy = bx - ax, by - ay
        base = (2 * (ax - x0) - pitch) * dy
        for row in range(
            max(0, _ceil_div(low, step)), min(rows, _ceil_div(high, step))
        ):
            column = _ceil_div(base + (row * step - low) * dx, step * dy)
            events[row].append((max(0, min(columns, column)), winding))

    for row, crossings in events.items():
        active = left = 0
        for right, winding in sorted(crossings):
            if active and left < right:
                mask[row, left:right] = True
            active += winding
            left = right


def to_mask(
    layout: Layout,
    cell: str,
    layer: tuple[int, int],
    window: Window,
    *,
    pixel_size: int = 1,
    tolerance: float = 0.25,
    limit: int = DEFAULT_LIMIT,
) -> np.ndarray:
    """Sample placed material in a root-coordinate DBU window as a bool image.

    The window contains lower-left and upper-right corners. Each side must
    divide evenly by pixel_size. Row 0 is at the top. Pixel centers use a
    half-open scanline rule. Boundaries are filled independently and combined
    by union. Text labels are excluded. Curves use the outline tolerance in
    DBU, and limit bounds hierarchy expansion.
    """
    np = _numpy()
    pitch = _pitch(pixel_size)
    box = analysis._box(window)
    x0, y0, x1, y1 = box
    columns, xrem = divmod(x1 - x0, pitch)
    rows, yrem = divmod(y1 - y0, pitch)
    if xrem or yrem:
        raise ValueError("window dimensions must be multiples of pixel_size")
    analysis._options(tolerance, limit)
    records = analysis._window_records(
        layout, cell, [box], {tuple(layer)}, tolerance, limit
    )
    mask = np.zeros((rows, columns), dtype=np.bool_)
    # Rasterize bottom-up into a view while returning ordinary image row order.
    bottom_up = mask[::-1]
    for _, ring, bounds in records:
        if analysis._overlaps(bounds, box):
            _paint(bottom_up, ring, x0, y0, pitch)
    return mask


def write_png(
    layout: Layout,
    cell: str,
    layer: tuple[int, int],
    window: Window,
    path: str | PathLike[str],
    *,
    pixel_size: int = 1,
    tolerance: float = 0.25,
    limit: int = DEFAULT_LIMIT,
) -> None:
    """Write the selected window as a grayscale PNG, with filled pixels white."""
    try:
        from PIL import Image
    except ImportError as exc:
        raise ImportError(
            "write_png requires Pillow. Install layouttk[image]."
        ) from exc

    mask = to_mask(
        layout,
        cell,
        layer,
        window,
        pixel_size=pixel_size,
        tolerance=tolerance,
        limit=limit,
    )
    Image.fromarray(mask.astype("uint8") * 255).save(path, format="PNG")
