"""Common mask shapes as filled regions on the integer DBU grid."""

from math import cos, isfinite, pi
from operator import index

from . import _native
from .region import Point, Region

__all__ = ["arc", "box", "disk", "ellipse", "regular_outline"]


def box(corner1: Point, corner2: Point, *, width: int) -> Region:
    """Stroke a rectangle with mitered corners and an integer DBU width.

    The corners specify the centerline. With odd width the centerline snaps
    half a DBU toward positive X and Y. A collapsed opening leaves a filled box.
    """
    width = index(width)
    if width <= 0:
        raise ValueError("width must be positive")
    (x0, y0), _, (x1, y1), _ = _native.rectangle(corner1, corner2)
    low, high = width // 2, (width + 1) // 2
    outer = Region.box((x0 - low, y0 - low), (x1 + high, y1 + high))
    if min(x1 - x0, y1 - y0) <= width:
        return outer
    return outer - Region.box((x0 + high, y0 + high), (x1 - low, y1 - low))


def ellipse(
    center: Point,
    radius_x: float,
    radius_y: float,
    *,
    inner: tuple[float, float] | None = None,
    start_deg: float = 0,
    sweep_deg: float = 360,
    tolerance: float | None = None,
    vertices: int | None = None,
) -> Region:
    """Create a solid or annular elliptical sector between geometric polar angles."""
    return Region(
        _native.elliptic_sector(
            center,
            (radius_x, radius_y),
            inner=inner,
            start_deg=start_deg,
            sweep_deg=sweep_deg,
            tolerance=tolerance,
            vertices=vertices,
        )
    )


def disk(
    center: Point,
    radius: float,
    *,
    inner_radius: float = 0,
    start_deg: float = 0,
    sweep_deg: float = 360,
    tolerance: float | None = None,
    vertices: int | None = None,
) -> Region:
    """Create a solid disk, annulus, or circular sector."""
    return ellipse(
        center,
        radius,
        radius,
        inner=(inner_radius, inner_radius) if inner_radius != 0 else None,
        start_deg=start_deg,
        sweep_deg=sweep_deg,
        tolerance=tolerance,
        vertices=vertices,
    )


def arc(
    center: Point,
    radius: float,
    *,
    width: float,
    start_deg: float = 0,
    sweep_deg: float = 360,
    tolerance: float | None = None,
    vertices: int | None = None,
) -> Region:
    """Stroke a circular centerline with radial ends, or close it into a ring."""
    if not isfinite(radius) or radius <= 0 or not isfinite(width) or width <= 0:
        raise ValueError("radius and width must be positive and finite")
    return disk(
        center,
        radius + width / 2,
        inner_radius=max(0, radius - width / 2),
        start_deg=start_deg,
        sweep_deg=sweep_deg,
        tolerance=tolerance,
        vertices=vertices,
    )


def regular_outline(
    center: Point, radius: float, sides: int, *, width: float, angle_deg: float = 0
) -> Region:
    """Stroke a regular polygon with mitered corners and the given circumradius."""
    if not isfinite(width) or width <= 0:
        raise ValueError("width must be positive and finite")
    sides = index(sides)
    if not 3 <= sides <= 1_000_000 or not isfinite(radius) or radius <= 0:
        raise ValueError("use 3..=1000000 sides and a positive finite radius")
    delta = width / (2 * cos(pi / sides))
    outer = Region(
        [_native.regular_polygon(center, radius + delta, sides, angle_deg=angle_deg)]
    )
    inner_radius = radius - delta
    if inner_radius <= 0:
        return outer
    return outer - Region(
        [_native.regular_polygon(center, inner_radius, sides, angle_deg=angle_deg)]
    )
