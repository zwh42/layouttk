"""Filled polygon regions in integer database units."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from fractions import Fraction
from typing import Self

from . import _native

Point = tuple[int, int]
Contour = tuple[Point, ...]


class Region:
    """A merged polygon set with nonzero winding and immutable contours.

    A counterclockwise outer boundary encloses material. A clockwise boundary
    within it encloses a hole. Boolean and sizing operations return new regions.
    """

    __slots__ = ("_contours",)

    def __init__(self, contours: Iterable[Sequence[Point]] = ()) -> None:
        normalized = _native.boolean(list(contours), [], "union")
        self._contours: tuple[Contour, ...] = tuple(map(tuple, normalized))

    @classmethod
    def _from_result(cls, contours: Sequence[Sequence[Point]]) -> Self:
        result = cls.__new__(cls)
        result._contours = tuple(map(tuple, contours))
        return result

    @classmethod
    def box(cls, corner1: Point, corner2: Point) -> Self:
        return cls([_native.rectangle(corner1, corner2)])

    @property
    def contours(self) -> tuple[Contour, ...]:
        return self._contours

    @property
    def area(self) -> Fraction:
        """Exact filled area in square DBU, including half-grid triangle areas."""
        twice_area = sum(
            x * ring[(i + 1) % len(ring)][1] - y * ring[(i + 1) % len(ring)][0]
            for ring in self
            for i, (x, y) in enumerate(ring)
        )
        return Fraction(twice_area, 2)

    @property
    def bounds(self) -> tuple[Point, Point] | None:
        """Integer-grid lower-left and upper-right corners; None for an empty region."""
        if not self._contours:
            return None
        points = (point for ring in self._contours for point in ring)
        xmin, ymin = xmax, ymax = next(points)
        for x, y in points:
            xmin, xmax = min(xmin, x), max(xmax, x)
            ymin, ymax = min(ymin, y), max(ymax, y)
        return (xmin, ymin), (xmax, ymax)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Region):
            return NotImplemented
        return self._contours == other._contours or not (self ^ other)

    def __iter__(self) -> Iterator[Contour]:
        return iter(self._contours)

    def __bool__(self) -> bool:
        return bool(self._contours)

    def _boolean(self, other: Region, operation: str) -> Self:
        if not isinstance(other, Region):
            return NotImplemented
        return type(self)._from_result(
            _native.boolean(self._contours, other._contours, operation)
        )

    def __or__(self, other: Region) -> Self:
        return self._boolean(other, "union")

    __add__ = __or__

    def __and__(self, other: Region) -> Self:
        return self._boolean(other, "intersection")

    def __sub__(self, other: Region) -> Self:
        return self._boolean(other, "difference")

    def __xor__(self, other: Region) -> Self:
        return self._boolean(other, "xor")

    def distance(self, other: Region, *, limit: int = 1_000_000):
        """Return the minimum filled distance with exact witness points in DBU."""
        from .spatial import nearest
        return nearest(self, other, limit=limit)

    def sized(
        self,
        distance: float,
        *,
        join: str = "miter",
        miter_limit: float = 2.0,
        tolerance: float = 0.25,
    ) -> Self:
        contours = _native.offset(
            self._contours,
            distance,
            join=join,
            miter_limit=miter_limit,
            tolerance=tolerance,
        )
        return type(self)._from_result(contours)

    def contains(self, point: Point, *, include_boundary: bool = True) -> bool:
        return _native.inside(
            [point], self._contours, include_boundary=include_boundary
        )[0]

    def polygons(self, *, max_points: int = 199) -> list[list[Point]]:
        """Return independent filled rings safe for insertion into a file."""
        return _native.fracture(self._contours, max_points)

    def add_to(
        self,
        layout: _native.Layout,
        cell: str,
        layer: tuple[int, int],
        *,
        max_points: int = 199,
    ) -> None:
        for ring in self.polygons(max_points=max_points):
            layout.add_polygon(cell, layer, ring)
