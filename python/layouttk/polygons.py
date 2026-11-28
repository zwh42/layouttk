"""Editable polygon drafts in DBU. Grid rounding happens at an explicit output boundary."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator, Sequence
from copy import deepcopy
from fractions import Fraction
from itertools import groupby
from numbers import Integral, Real
from operator import index
from typing import Self, TypeAlias

from . import _native
from ._native import Layout
from .metadata import Layer, Property

Coordinate: TypeAlias = int | float | Fraction
DraftPoint: TypeAlias = tuple[Coordinate, Coordinate]
ExactPoint: TypeAlias = tuple[Fraction, Fraction]
Ring: TypeAlias = tuple[ExactPoint, ...]
GridPoint: TypeAlias = tuple[int, int]
_I64_MAX = (1 << 63) - 1


def _number(value: Coordinate) -> Fraction:
    if isinstance(value, bool):
        raise TypeError("boolean is not a drawing coordinate")
    if isinstance(value, Integral):
        return Fraction(index(value))
    if isinstance(value, Fraction):
        return value
    if isinstance(value, (float, Real)):
        if not math.isfinite(value):
            raise ValueError("drawing coordinates and transforms must be finite")
        if abs(value) >= 2**52:
            raise ValueError(
                "large drawing values require an int or Fraction to retain DBU precision"
            )
        numerator, denominator = value.as_integer_ratio()
        return Fraction(numerator, denominator)
    raise TypeError("drawing coordinates must be int, float or Fraction")


def _point(point: DraftPoint) -> ExactPoint:
    x, y = point
    return _number(x), _number(y)


def _ring(points: Iterable[DraftPoint]) -> Ring:
    ring = tuple(k for k, _ in groupby(map(_point, points)))
    if len(ring) > 1 and ring[-1] == ring[0]:
        ring = ring[:-1]
    if len(set(ring)) < 3:
        raise ValueError("a polygon needs at least three distinct vertices")
    return ring


def _area(ring: Ring) -> Fraction:
    twice_area = Fraction()
    ax, ay = ring[-1]
    for bx, by in ring:
        twice_area += ax * by - ay * bx
        ax, ay = bx, by
    return abs(twice_area) / 2


def _grid_ring(
    ring: Ring, spacing: Fraction, anchor: GridPoint = (0, 0)
) -> list[GridPoint]:
    a, b = anchor
    snapped = [
        (x - a, y - b)
        for (x, y), _ in groupby(
            (round(x / spacing), round(y / spacing)) for x, y in ring
        )
    ]
    if len(snapped) > 1 and snapped[-1] == snapped[0]:
        snapped.pop()
    if any(v < -(1 << 63) or v > _I64_MAX for point in snapped for v in point):
        raise OverflowError("snapped polygon exceeds signed 64-bit coordinates")
    if len(snapped) < 3:
        raise ValueError("polygon collapses on the requested grid")
    (x0, y0), (x1, y1) = snapped[:2]
    if all((x1 - x0) * (y - y0) == (y1 - y0) * (x - x0) for x, y in snapped[2:]):
        raise ValueError("polygon collapses to a line on the requested grid")
    return snapped


def _layer(layer: tuple[int, int]) -> Layer:
    number, datatype = (index(v) for v in layer)
    if not (0 <= number < (1 << 32) and 0 <= datatype < (1 << 32)):
        raise ValueError("layer and datatype must fit unsigned 32-bit fields")
    return Layer(number, datatype)


class _Drawing(ABC):
    @abstractmethod
    def _members(self) -> tuple[Polygon, ...]: ...

    def copy(self) -> Self:
        """Copy the draft and its ordered, per-shape properties independently."""
        return deepcopy(self)

    def _map(self, transform: Callable[[Fraction, Fraction], ExactPoint]) -> Self:
        shapes = self._members()
        updated = [tuple(transform(x, y) for x, y in shape.points) for shape in shapes]
        for shape, points in zip(shapes, updated):
            shape._points = points
        return self

    def translate(self, dx: Coordinate, dy: Coordinate) -> Self:
        """Translate all vertices, retaining their fractional offsets."""
        u, v = _point((dx, dy))
        return self._map(lambda x, y: (x + u, y + v))

    def scale(
        self, sx: Coordinate, sy: Coordinate | None = None, center: DraftPoint = (0, 0)
    ) -> Self:
        """Scale each axis about center. A single factor gives uniform scaling."""
        x0, y0 = _point(center)
        u, v = _number(sx), _number(sx if sy is None else sy)
        return self._map(lambda x, y: (x0 + (x - x0) * u, y0 + (y - y0) * v))

    def mirror(self, line_start: DraftPoint, line_end: DraftPoint = (0, 0)) -> Self:
        """Reflect exactly across the line through two distinct points."""
        ax, ay = _point(line_start)
        bx, by = _point(line_end)
        u, v = bx - ax, by - ay
        norm = u * u + v * v
        if not norm:
            raise ValueError("a mirror line needs two distinct points")
        c, s = (u * u - v * v) / norm, 2 * u * v / norm
        return self._map(
            lambda x, y: (
                ax + c * (x - ax) + s * (y - ay),
                ay + s * (x - ax) - c * (y - ay),
            )
        )

    def rotate(self, angle_deg: Coordinate, center: DraftPoint = (0, 0)) -> Self:
        """Rotate counterclockwise in degrees. Quarter turns use exact coefficients.

        Other angles use binary64 sine and cosine, retained as rational coefficients.
        A local radius above 2^50 DBU is rejected for those angles to limit
        precision loss in the rotation. A large integer center remains exact.
        """
        angle = _number(angle_deg) % 360
        x0, y0 = _point(center)
        exact = angle % 90 == 0
        c: Fraction | int
        s: Fraction | int
        if exact:
            c, s = ((1, 0), (0, 1), (-1, 0), (0, -1))[int(angle // 90)]
        else:
            radians = math.radians(float(angle))
            c, s = Fraction(math.cos(radians)), Fraction(math.sin(radians))

        def apply(x: Fraction, y: Fraction) -> ExactPoint:
            u, v = x - x0, y - y0
            if not exact and max(abs(u), abs(v)) > 2**50:
                raise ValueError("non-cardinal rotation exceeds local DBU precision")
            return x0 + c * u - s * v, y0 + s * u + c * v

        return self._map(apply)

    @property
    def bounds(self) -> tuple[ExactPoint, ExactPoint] | None:
        """Unsnapped axis-aligned bounds, or None for an empty set."""
        points = (p for shape in self._members() for p in shape.points)
        first = next(points, None)
        if first is None:
            return None
        xmin, ymin = xmax, ymax = first
        for x, y in points:
            xmin, xmax, ymin, ymax = (
                min(xmin, x),
                max(xmax, x),
                min(ymin, y),
                max(ymax, y),
            )
        return (xmin, ymin), (xmax, ymax)

    @property
    def area(self) -> Fraction:
        """Sum unsigned shoelace areas in square DBU, counting overlaps separately."""
        return sum((_area(p.points) for p in self._members()), start=Fraction())

    def area_by_layer(self) -> dict[Layer, Fraction]:
        areas: dict[Layer, Fraction] = defaultdict(Fraction)
        for p in self._members():
            areas[p.layer] += _area(p.points)
        return dict(areas)

    def add_to(self, layout: Layout, cell: str) -> None:
        """Snap to nearest DBU, ties to even; append independent boundaries and metadata."""
        if cell not in layout.cell_names:
            raise ValueError(f"unknown cell {cell!r}")
        # Staging validates every snapped contour and the native metadata types
        # before modifying the destination. Appending copies a single Rust batch.
        staged = Layout(dbu_meters=layout.dbu_meters)
        staged.add_cell(cell)
        for i, p in enumerate(self._members()):
            staged.add_polygon(cell, p.layer, p.snapped_points())
            if p.properties:
                staged.set_properties(p.properties, cell=cell, element=i)
        _native._append_polygon_draft(layout, cell, staged)

    def offset(
        self,
        distance: Coordinate,
        *,
        join_first: bool = False,
        precision: Coordinate = 1,
        join: str = "miter",
        miter_limit: float = 2.0,
        tolerance: Coordinate = 0.25,
        properties: Sequence[Property] | None = None,
    ) -> PolygonSet:
        """Return new offset polygons on a temporary grid of spacing precision DBU.

        Choose the finest spacing needed for this operation. E.g. Fraction(1, 8)
        uses eighth-DBU coordinates through offsetting; add_to later rounds once
        to the layout's grid. The kernel supports 2^41 temporary ticks of input
        extent per group. Distance and round-join tolerance remain in draft DBU.

        By default each shape is sized independently and keeps its layer and
        properties. join_first=True unions shapes on each layer before sizing.
        To merge differing properties on a layer, provide the output properties
        explicitly. Hole-bearing results are split into independent filled pieces.
        """
        spacing, delta, tol = _number(precision), _number(distance), _number(tolerance)
        if spacing <= 0 or tol <= 0:
            raise ValueError("precision and tolerance must be positive")
        groups: dict[object, list[Polygon]] = defaultdict(list)
        for i, p in enumerate(self._members()):
            groups[p.layer if join_first else i].append(p)
        result = PolygonSet()
        for shapes in groups.values():
            representative = shapes[0]
            attrs = (
                representative.properties if properties is None else tuple(properties)
            )
            if properties is None and any(p.properties != attrs for p in shapes[1:]):
                raise ValueError(
                    "joining polygons with different properties needs explicit output properties"
                )
            ax, ay = (round(v / spacing) for v in representative.points[0])
            outlines = []
            for p in shapes:
                ring = _grid_ring(p.points, spacing, (ax, ay))
                outlines.extend(_native.boolean([ring], [], "union"))
            resized = _native.offset(
                outlines,
                float(delta / spacing),
                join=join,
                miter_limit=miter_limit,
                tolerance=float(tol / spacing),
            )
            for ring in _native.fracture(resized, _I64_MAX):
                points = ((spacing * (x + ax), spacing * (y + ay)) for x, y in ring)
                result._shapes.append(
                    Polygon(points, layer=representative.layer, properties=attrs)
                )
        return result


class Polygon(_Drawing):
    """One editable contour, one layer/datatype, and its own ordered properties.

    All lengths are in DBU. int and Fraction inputs are exact. A float uses its
    binary64 value; pass a Fraction for an exact decimal or rational coordinate.
    Input points and metadata are copied. The points property is an immutable
    snapshot. Transform methods update this draft in place and return it.
    """

    def __init__(
        self,
        points: Iterable[DraftPoint],
        *,
        layer: tuple[int, int] = (0, 0),
        properties: Sequence[Property] = (),
    ) -> None:
        self._points = _ring(points)
        self.layer = layer
        self.properties = properties

    @property
    def layer(self) -> Layer:
        return self._layer

    @layer.setter
    def layer(self, layer: tuple[int, int]) -> None:
        self._layer = _layer(layer)

    @property
    def properties(self) -> tuple[Property, ...]:
        return self._properties

    @properties.setter
    def properties(self, values: Sequence[Property]) -> None:
        self._properties = deepcopy(tuple(values))

    def _members(self) -> tuple[Polygon, ...]:
        return (self,)

    @property
    def points(self) -> Ring:
        return self._points

    def snapped_points(self) -> list[GridPoint]:
        """Independent integer vertices, rounded to the nearest DBU with even ties."""
        return _grid_ring(self.points, Fraction(1))

    @classmethod
    def rectangle(
        cls,
        corner1: DraftPoint,
        corner2: DraftPoint,
        *,
        layer: tuple[int, int] = (0, 0),
        properties: Sequence[Property] = (),
    ) -> Self:
        """Build an unsnapped counterclockwise rectangle from two opposite corners."""
        (a, b), (c, d) = _point(corner1), _point(corner2)
        x, u = sorted((a, c))
        y, v = sorted((b, d))
        return cls(((x, y), (u, y), (u, v), (x, v)), layer=layer, properties=properties)


class PolygonSet(_Drawing):
    """Ordered independent polygons. Iteration exposes the set's owned, editable members.

    Passed-in Polygon objects are copied, including their properties. Raw rings
    receive the constructor's layer and properties. Overlaps and duplicates are
    preserved through transformation and export.
    """

    def __init__(
        self,
        polygons: Iterable[Polygon | Iterable[DraftPoint]] = (),
        *,
        layer: tuple[int, int] = (0, 0),
        properties: Sequence[Property] = (),
    ) -> None:
        self._shapes = [
            p.copy()
            if isinstance(p, Polygon)
            else Polygon(p, layer=layer, properties=properties)
            for p in polygons
        ]

    def _members(self) -> tuple[Polygon, ...]:
        return tuple(self._shapes)

    @property
    def polygons(self) -> tuple[Polygon, ...]:
        return self._members()

    def __len__(self) -> int:
        return len(self._shapes)

    def __iter__(self) -> Iterator[Polygon]:
        return iter(self._shapes)

    @classmethod
    def from_layout(cls, layout: Layout, cell: str) -> Self:
        """Copy stored local polygon boundaries and their attributes in file order.

        References and repetitions remain in the source. Use hierarchy.polygons
        to construct a draft from placed/expanded outlines.
        """
        result = cls()
        for e in layout.elements(cell):
            if e["kind"] == "polygon":
                result._shapes.append(
                    Polygon(
                        e["points"],
                        layer=e["layer"],
                        properties=e.get("properties", ()),
                    )
                )
        return result
