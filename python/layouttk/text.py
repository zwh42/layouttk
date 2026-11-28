"""Polygonal lettering in integer database units using gdspy's mask font."""

from math import cos, isfinite, radians, sin
from operator import index

from ._font import GLYPHS


def polygon_text(
    text: str,
    size: float,
    position: tuple[int, int] = (0, 0),
    *,
    horizontal: bool = True,
    angle_deg: float = 0.0,
) -> list[list[tuple[int, int]]]:
    """Return mask polygons with a nominal nine-unit character height.

    Text advances eight font units to the right or eleven down. New lines
    start below a horizontal line or to the right of a vertical column.
    Tabs follow gdspy's four-character layout. Unsupported characters
    occupy one blank space. Rotation is counterclockwise about position.
    Coordinates are snapped to the nearest DBU (ties to even) before
    translation. Increase size if a glyph would collapse on this grid.
    """
    if not isfinite(size) or size <= 0 or not isfinite(angle_deg):
        raise ValueError("size must be positive and finite, and angle_deg finite")
    ox, oy = map(index, position)
    radians_ccw = radians(angle_deg % 360)
    cx, sx = cos(radians_ccw), sin(radians_ccw)
    if angle_deg % 90 == 0:
        cx, sx = round(cx), round(sx)
    scale = size / 9
    pen_x = pen_y = 0
    rings = []
    for char in text:
        if char == "\n":
            if horizontal:
                pen_x, pen_y = 0, pen_y - 11
            else:
                pen_x, pen_y = pen_x + 8, 0
        elif char == "\t":
            if horizontal:
                pen_x += 32 - (pen_x + 8) % 32
            else:
                pen_y -= 11 + (pen_y - 22) % 44
        else:
            for glyph_ring in GLYPHS.get(char, ()):
                ring: list[tuple[int, int]] = []
                for gx, gy in glyph_ring:
                    x, y = scale * (pen_x + gx), scale * (pen_y + gy)
                    point = ox + round(cx * x - sx * y), oy + round(sx * x + cx * y)
                    if not ring or point != ring[-1]:
                        ring.append(point)
                if len(ring) > 1 and ring[0] == ring[-1]:
                    ring.pop()
                area2 = sum(
                    ring[i - 1][0] * y - ring[i - 1][1] * x
                    for i, (x, y) in enumerate(ring)
                )
                if not area2:
                    raise ValueError(
                        "glyph collapses on the integer grid; increase size"
                    )
                if any(
                    value < -(1 << 63) or value >= (1 << 63)
                    for p in ring
                    for value in p
                ):
                    raise OverflowError(
                        "polygon text exceeds the signed 64-bit DBU range"
                    )
                rings.append(ring)
            if horizontal:
                pen_x += 8
            else:
                pen_y -= 11
    return rings


def add_polygon_text(layout, cell, layer, text, size, position=(0, 0), **options):
    """Insert the rings from polygon_text into cell on a (layer, datatype) pair."""
    for points in polygon_text(text, size, position, **options):
        layout.add_polygon(cell, layer, points)
