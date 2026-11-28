"""A name-bound cell handle for interactive construction and hierarchy queries."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from ._native import Layout
from . import hierarchy
from .metadata import Layer, Property
from .region import Region, Point


@dataclass(frozen=True, slots=True)
class Cell:
    """A live view of a named definition. Snapshots from elements() are independent.

    The handle retains its Layout. Obtain a new handle after renaming a definition.
    All lengths and translations are in integer database units.
    """

    layout: Layout
    name: str

    def __iter__(self) -> Iterator[dict]:
        """Iterate independent element snapshots in storage order."""
        return iter(self.elements())

    def add_polygon(self, points: Sequence[Point], *, layer: Layer) -> None:
        self.layout.add_polygon(self.name, layer, points)

    def add_region(
        self, region: Region, *, layer: Layer, max_points: int = 199
    ) -> None:
        region.add_to(self.layout, self.name, layer, max_points=max_points)

    def add_reference(
        self, target: Cell | str, origin: Point = (0, 0), **transform
    ) -> None:
        if isinstance(target, Cell):
            if target.layout is not self.layout:
                raise ValueError(
                    "import the target cell into this layout before placing it"
                )
            target = target.name
        self.layout.add_reference(self.name, target, origin, **transform)

    def layers(self, *, recursive: bool = True) -> tuple[Layer, ...]:
        return tuple(
            Layer(*tag) for tag in self.layout.layers_in(self.name, recursive=recursive)
        )

    def elements(self) -> list[dict]:
        return self.layout.elements(self.name)

    def region(
        self,
        layer: Layer,
        *,
        depth: int | None = None,
        tolerance: float = 0.25,
        limit: int = hierarchy.DEFAULT_LIMIT,
    ) -> Region:
        """Union of the selected placed geometry; path/curve tolerance is in DBU."""
        records = hierarchy.polygons(
            self.layout,
            self.name,
            layer=layer,
            depth=depth,
            tolerance=tolerance,
            limit=limit,
        )
        # File boundaries represent independent filled shapes regardless of winding.
        rings = []
        for _, pts in records:
            signed = sum(
                x * pts[(i + 1) % len(pts)][1] - y * pts[(i + 1) % len(pts)][0]
                for i, (x, y) in enumerate(pts)
            )
            rings.append(pts if signed >= 0 else pts[::-1])
        return Region(rings)

    def set_properties(
        self, properties: Sequence[Property], *, element: int | None = None
    ) -> None:
        self.layout.set_properties(properties, cell=self.name, element=element)

    def get_properties(self, *, element: int | None = None) -> list[Property]:
        return self.layout.get_properties(cell=self.name, element=element)


def _iter_cells(layout: Layout) -> Iterator[Cell]:
    names = layout.cell_names
    return (Cell(layout, name) for name in names)
