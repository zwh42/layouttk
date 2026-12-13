"""Parametric mask marks and hierarchical placement templates in DBU."""

from collections.abc import Sequence
from fractions import Fraction
from math import atan2, degrees, isfinite, isqrt, sqrt
from operator import index
from typing import Literal

from . import hierarchy
from .cell import Cell
from .polygons import Polygon, PolygonSet
from .region import Point, Region

__all__ = [
    "add_block",
    "add_range_block",
    "add_wafer_grid",
    "alignment_mark",
    "strip_array",
    "vernier",
]

_Window = tuple[Point, Point]
_Placement = tuple[str, Point, tuple[int, int], Point]
_DEFAULT_LIMIT = hierarchy.DEFAULT_LIMIT


def _pair(values: Point) -> Point:
    x, y = map(index, values)
    return x, y


def _grid_point(values: Point) -> Point:
    point = _pair(values)
    if any(not -(1 << 63) <= v < 1 << 63 for v in point):
        raise OverflowError("template coordinate exceeds signed 64-bit DBU")
    return point


def _nonnegative_pair(values: Point) -> Point:
    pair = _pair(values)
    if min(pair) < 0:
        raise ValueError("gap must be nonnegative")
    return pair


def _positive(value: int, name: str) -> int:
    value = index(value)
    if value <= 0:
        raise ValueError(f"{name} must be positive")
    return value


def alignment_mark(size: Point, *, width: int) -> Region:
    """Cross centered on the origin with total X/Y spans and a common bar width.

    Odd spans snap their center half a DBU toward positive X or Y.
    """
    span_x, span_y = _pair(size)
    width = _positive(width, "width")
    if min(span_x, span_y) <= width:
        raise ValueError("both alignment mark spans must exceed width")
    low, high = width // 2, (width + 1) // 2
    return Region.box((-(span_x // 2), -low), ((span_x + 1) // 2, high)) | Region.box(
        (-low, -(span_y // 2)), (high, (span_y + 1) // 2)
    )


def vernier(
    tick_size: Point,
    *,
    pitches: Point,
    layers: tuple[tuple[int, int], tuple[int, int]],
    ticks_each_side: int = 5,
    gap: int = 0,
) -> PolygonSet:
    """Two rows of ticks centered in X, lower row first, one layer per row.

    Pitches are distinct and greater than tick width. The two central ticks
    line up in X. Rotate or translate the returned draft to place the marks.
    """
    width, height = _pair(tick_size)
    lower_pitch, upper_pitch = _pair(pitches)
    gap = index(gap)
    count = _positive(ticks_each_side, "ticks_each_side")
    if width <= 0 or height <= 0 or gap < 0:
        raise ValueError("tick dimensions must be positive and gap nonnegative")
    if min(lower_pitch, upper_pitch) <= width or lower_pitch == upper_pitch:
        raise ValueError("pitches must be distinct and greater than tick width")
    if 2 * (2 * count + 1) > _DEFAULT_LIMIT:
        raise ValueError("vernier exceeds the template polygon limit")
    lower, upper = layers
    rows = (
        (lower_pitch, lower, -(gap // 2) - height),
        (upper_pitch, upper, (gap + 1) // 2),
    )
    low, high = width // 2, (width + 1) // 2
    return PolygonSet(
        Polygon.rectangle(
            (i * pitch - low, y), (i * pitch + high, y + height), layer=layer
        )
        for pitch, layer, y in rows
        for i in range(-count, count + 1)
    )


def strip_array(
    start: Point,
    end: Point,
    size: Point,
    *,
    gap: int = 0,
    align: Literal["bottom", "center", "top"] = "center",
    angle_deg: float = 0,
    layer: tuple[int, int] = (0, 0),
    limit: int = _DEFAULT_LIMIT,
) -> PolygonSet:
    """Draft evenly spaced strips with equal unused length at the two ends.

    Size gives width along the line and length across it before rotation.
    Alignment puts the bottom, center or top of each strip on the line.
    Angle rotates each strip counterclockwise about its center after alignment.
    The returned draft snaps only when inserted. A short line gives an empty set.
    """
    sx, sy = _grid_point(start)
    ex, ey = _grid_point(end)
    width, height = _pair(size)
    gap = index(gap)
    limit = _positive(limit, "limit")
    if min(width, height) <= 0 or gap < 0 or not isfinite(angle_deg):
        raise ValueError(
            "strip dimensions must be positive, gap nonnegative and angle finite"
        )
    alignment: dict[str, int | Fraction] = {
        "bottom": 0, "center": Fraction(-height, 2), "top": -height
    }
    if align not in alignment:
        raise ValueError("align must be bottom, center or top")
    dx, dy = ex - sx, ey - sy
    length_squared = dx * dx + dy * dy
    if length_squared == 0:
        raise ValueError("strip array needs distinct endpoints")
    whole_length = isqrt(length_squared)
    pitch = width + gap
    count = (whole_length + gap) // pitch
    if count > limit:
        raise ValueError("strip array exceeds the template polygon limit")
    if count == 0:
        return PolygonSet()
    length: int | float = whole_length
    if length_squared != whole_length**2:
        if whole_length >= 2**51:
            raise ValueError("strip baseline exceeds the local DBU precision range")
        length = sqrt(length_squared)
    left, bottom = Fraction(-width, 2), alignment[align]
    heading = degrees(atan2(dy, dx))
    strip = Polygon.rectangle((left, bottom), (-left, bottom + height))
    strip.rotate(angle_deg % 360, (0, bottom + Fraction(height, 2))).rotate(heading)
    # Start from the baseline midpoint to preserve large integer translations.
    mx, my = Fraction(sx + ex, 2), Fraction(sy + ey, 2)
    ux, uy = Fraction(dx) / Fraction(length), Fraction(dy) / Fraction(length)
    first = Fraction((1 - count) * pitch, 2)
    return PolygonSet(
        (
            [(x + mx + along * ux, y + my + along * uy) for x, y in strip.points]
            for along in (first + i * pitch for i in range(count))
        ),
        layer=layer,
    )


def _usable_window(window: _Window, margin: int) -> _Window:
    (x0, y0), (x1, y1) = map(_grid_point, window)
    margin = index(margin)
    if margin < 0 or min(x1 - x0, y1 - y0) <= 2 * margin:
        raise ValueError(
            "window must have positive interior after its nonnegative margin"
        )
    return (x0 + margin, y0 + margin), (x1 - margin, y1 - margin)


def _footprint(cell: Cell, target: Cell | str, limit: int) -> tuple[str, Point, Point]:
    if isinstance(target, Cell):
        if target.layout is not cell.layout:
            raise ValueError(
                "import the target cell into this layout before placing it"
            )
        target = target.name
    bounds = hierarchy.bounds(cell.layout, target, limit=limit)
    if bounds is None or min(b - a for a, b in zip(*bounds)) <= 0:
        raise ValueError(f"target {target!r} needs positive-area placed bounds")
    return target, *bounds


def _placement(name: str, origin: Point, counts: Point, pitch: Point) -> _Placement:
    columns, rows = counts
    px, py = pitch
    return name, origin, counts, (px if columns > 1 else 0, py if rows > 1 else 0)


def add_block(
    cell: Cell,
    target: Cell | str,
    window: _Window,
    *,
    gap: Point = (0, 0),
    margin: int = 0,
    limit: int = _DEFAULT_LIMIT,
) -> int:
    """Fill a window from its lower-left corner using one compact cell array.

    The footprint uses placed geometry bounds. Gap is the X/Y separation
    between footprints. Return the number of instances, or zero if no die fits.
    """
    (x0, y0), (x1, y1) = _usable_window(window, margin)
    gx, gy = _nonnegative_pair(gap)
    name, (a, b), (c, d) = _footprint(cell, target, _positive(limit, "limit"))
    px, py = c - a + gx, d - b + gy
    columns, rows = (x1 - x0 + gx) // px, (y1 - y0 + gy) // py
    if columns and rows:
        cell.layout._add_reference_arrays(
            cell.name, [_placement(name, (x0 - a, y0 - b), (columns, rows), (px, py))]
        )
    return columns * rows


def add_range_block(
    cell: Cell,
    targets: Sequence[Cell | str],
    window: _Window,
    *,
    gap: Point = (0, 0),
    margin: int = 0,
    limit: int = _DEFAULT_LIMIT,
) -> tuple[int, ...]:
    """Place one bottom-aligned column per target in the given order.

    Each column repeats its target at its own Y pitch. Return instance counts
    in input order. If any target cannot fit, leave the destination unchanged.
    """
    (x, y0), (x1, y1) = _usable_window(window, margin)
    gx, gy = _nonnegative_pair(gap)
    limit = _positive(limit, "limit")
    if len(targets) > limit:
        raise ValueError("range block exceeds the template column limit")
    placements: list[_Placement] = []
    counts = []
    for target in targets:
        name, (a, b), (c, d) = _footprint(cell, target, limit)
        width, py = c - a, d - b + gy
        rows = (y1 - y0 + gy) // py
        if not rows or x + width > x1:
            raise ValueError(f"target {name!r} does not fit in the range block")
        placements.append(_placement(name, (x - a, y0 - b), (1, rows), (0, py)))
        counts.append(rows)
        x += width + gx
    cell.layout._add_reference_arrays(cell.name, placements)
    return tuple(counts)


def add_wafer_grid(
    cell: Cell,
    target: Cell | str,
    center: Point,
    radius: int,
    *,
    gap: Point = (0, 0),
    edge_clearance: int = 0,
    limit: int = _DEFAULT_LIMIT,
) -> int:
    """Tile a circular usable area with compact horizontal rows of instances.

    A die fits when all four placed footprint corners are within
    radius - edge_clearance. The central lattice site centers the footprint
    on center, with odd spans shifted half a DBU toward positive X or Y.
    Return the instance count. The limit bounds each footprint query and the
    number of candidate rows, including those with no valid columns.
    """
    cx, cy = _grid_point(center)
    radius = _positive(radius, "radius")
    edge_clearance = index(edge_clearance)
    if not 0 <= edge_clearance < radius:
        raise ValueError("edge_clearance must be nonnegative and smaller than radius")
    usable = radius - edge_clearance
    _grid_point((cx - usable, cy - usable))
    _grid_point((cx + usable, cy + usable))
    gx, gy = _nonnegative_pair(gap)
    limit = _positive(limit, "limit")
    name, (x0, y0), (x1, y1) = _footprint(cell, target, limit)
    px, py = x1 - x0 + gx, y1 - y0 + gy
    anchor_x, anchor_y = (x0 + x1) // 2, (y0 + y1) // 2
    left, right = x0 - anchor_x, x1 - anchor_x
    bottom, top = y0 - anchor_y, y1 - anchor_y
    first = -((usable + bottom) // py)
    last = (usable - top) // py
    if last - first + 1 > limit:
        raise ValueError("wafer grid exceeds the template row limit")
    placements: list[_Placement] = []
    count = 0
    for row in range(first, last + 1):
        dy = row * py
        far_y = max(abs(dy + bottom), abs(dy + top))
        reach = isqrt(usable**2 - far_y**2)
        first_column = -((reach + left) // px)
        last_column = (reach - right) // px
        columns = last_column - first_column + 1
        if columns > 0:
            origin = cx - anchor_x + first_column * px, cy - anchor_y + dy
            placements.append(_placement(name, origin, (columns, 1), (px, 0)))
            count += columns
    cell.layout._add_reference_arrays(cell.name, placements)
    return count
