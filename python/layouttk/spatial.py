"""Measurements and bounded queries in selected-cell integer DBU."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from fractions import Fraction

from . import hierarchy
from .metadata import Layer
from .region import Region


def pair(value):
    if (
        not isinstance(value, (tuple, list))
        or len(value) != 2
        or any(type(n) is not int or not 0 <= n <= 0xFFFFFFFF for n in value)
    ):
        raise ValueError("expected [layer, datatype] as unsigned 32-bit integers")
    return Layer(*value)


def edges(region):
    """Yield directed segments including closing edges and holes."""
    for ring in region:
        yield from zip(ring, ring[1:] + ring[:1])


def _sub(a, b):
    return a[0] - b[0], a[1] - b[1]


def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _on(a, d, t):
    return a[0] + t * d[0], a[1] + t * d[1]


def _projection(p, a, b):
    x, y = _sub(p, a)
    u, v = _sub(b, a)
    length2 = u * u + v * v
    t = min(1, max(0, Fraction(x * u + y * v, length2))) if length2 else 0
    return _on(a, (u, v), t)


@dataclass(frozen=True)
class Distance:
    squared: Fraction
    point_a: tuple
    point_b: tuple

    @property
    def distance(self):
        return math.sqrt(self.squared)


def nearest(left: Region, right: Region, *, limit=1_000_000) -> Distance:
    """Filled Euclidean distance. Keep exact rational witnesses until serialization."""
    if not left or not right:
        raise ValueError("distance requires two nonempty regions")
    if sum(map(len, left)) * sum(map(len, right)) > limit:
        raise ValueError("edge pair limit exceeded")
    for a, b in ((left, right), (right, left)):
        for ring in a:
            if b.contains(ring[0]):
                return Distance(Fraction(0), ring[0], ring[0])
    best = None
    for a, b in edges(left):
        u = _sub(b, a)
        for c, d in edges(right):
            v, w = _sub(d, c), _sub(c, a)
            det = _cross(u, v)
            if det:
                t, s = Fraction(_cross(w, v), det), Fraction(_cross(w, u), det)
                if 0 <= t <= 1 and 0 <= s <= 1:
                    p = _on(a, u, t)
                    return Distance(Fraction(0), p, p)
            for p, q in (
                (a, _projection(a, c, d)),
                (b, _projection(b, c, d)),
                (_projection(c, a, b), c),
                (_projection(d, a, b), d),
            ):
                x, y = _sub(p, q)
                square = x * x + y * y
                if best is None or square < best.squared:
                    best = Distance(Fraction(square), p, q)
    return best


def measure(layout, cell, layer, other=None, *, limit=1_000_000):
    layout._check_outline_budget(cell, 1_000_000)
    target = layout.cell(cell)
    region = target.region(pair(layer), limit=limit)
    report = dict(
        dbu_nm=layout.dbu_nm,
        bounds=region.bounds,
        area_dbu2=float(region.area),
        perimeter_dbu=math.fsum(math.hypot(*_sub(a, b)) for a, b in edges(region)),
    )
    if other is not None:
        second = target.region(pair(other), limit=limit)
        d = nearest(region, second, limit=limit)
        report.update(
            distance_dbu=d.distance,
            point_a=list(map(float, d.point_a)),
            point_b=list(map(float, d.point_b)),
            overlap_dbu2=float((region & second).area),
        )
    return report


def select(
    layout,
    cell,
    *,
    layers=None,
    kind=None,
    window=None,
    min_area=0,
    max_area=None,
    text=None,
    source=None,
    limit=100_000,
    max_results=100,
):
    """Filter placed objects. Path triples are (owner, stored index, repetition ordinal)."""
    filters = dict(
        layers=layers,
        kind=kind,
        window=window,
        min_area=min_area,
        max_area=max_area,
        text=text,
        source=source,
    )
    return json.loads(
        layout._select_json(
            cell, json.dumps(filters, allow_nan=False), limit, max_results
        )
    )


def differences(left, right, cell, *, right_cell=None, layers=None, limit=100_000):
    """Return directional changes in root coordinates and a two-layer-per-pair overlay."""
    if not math.isclose(left.dbu_meters, right.dbu_meters, rel_tol=1e-12):
        raise ValueError("grid mismatch: explicitly resample before comparison")
    right_cell = cell if right_cell is None else right_cell
    left._check_outline_budget(cell, 1_000_000)
    right._check_outline_budget(right_cell, 1_000_000)
    a, b = left.cell(cell), right.cell(right_cell)
    tags = (
        hierarchy.tags(left, cell, text=False)
        | hierarchy.tags(right, right_cell, text=False)
        if layers is None
        else {pair(v) for v in layers}
    )
    from ._native import Layout

    overlay = Layout("DIFF", dbu_meters=left.dbu_meters)
    overlay.add_cell("DIFF")
    rows = []
    for tag in sorted(tags):
        old, new = a.region(tag, limit=limit), b.region(tag, limit=limit)
        for direction, region in (("removed", old - new), ("added", new - old)):
            if region:
                dest = (len(rows) + 1, 0)
                region.add_to(overlay, "DIFF", dest)
                rows.append(
                    dict(
                        layer=tag,
                        change=direction,
                        overlay_layer=dest,
                        area_dbu2=float(region.area),
                        bounds=region.bounds,
                    )
                )
    return dict(geometry_equal=not rows, dbu_nm=left.dbu_nm, changes=rows), overlay
