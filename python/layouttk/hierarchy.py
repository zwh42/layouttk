"""Cell definition edits and placed geometry queries with integer DBU coordinates.

A depth of zero inspects a cell's direct content. Each further level descends
one reference edge. Polygon, label and path queries exclude unresolved levels.
Element indices refer to the current order of Layout.elements(cell).
"""

from collections.abc import Callable, Iterable, Mapping
from typing import Any, Literal

from . import _native

Layout = _native.Layout
Tag = tuple[int, int]
Point = tuple[int, int]
Element = dict[str, Any]
DEFAULT_LIMIT = 1_000_000


def dependencies(layout: Layout, cell: str, *, recursive: bool = True) -> list[str]:
    """Return distinct referenced cell names in file order, without expanding arrays."""
    return _native.dependencies(layout, cell, recursive)


def copy_cell(
    layout: Layout,
    source: str,
    name: str,
    *,
    origin: Point = (0, 0),
    angle_deg: float = 0,
    magnification: float = 1,
    reflect_x: bool = False,
) -> None:
    """Copy a cell definition and its metadata. Nested references remain references."""
    _native.copy_cell(layout, source, name, origin, angle_deg, magnification, reflect_x)


def import_cells(
    layout: Layout,
    source: Layout,
    roots: Iterable[str],
    *,
    rename_conflicts: bool = False,
    conflict: str = "error",
    names: Mapping[str, str] | None = None,
    layers: Mapping[Tag, Tag] | None = None,
    text_layers: Mapping[Tag, Tag] | None = None,
    include_dependencies: bool = True,
    allow_external_references: bool = False,
    regrid_factor: int = 1,
    rounding: Literal["exact", "nearest"] | None = None,
) -> dict[str, str]:
    """Copy a dependency closure and return the name of every imported cell.

    conflict="replace" explicitly replaces existing definitions and their callers
    follow the replacement. "rename" allocates unique names. The mapping of names
    and tags applies simultaneously. regrid_factor refines the source grid by
    an exact integer before checking the match with the destination DBU. For
    arbitrary target units select rounding="exact" or explicitly permit "nearest".
    With include_dependencies=False, link the selected definitions against cells
    in the receiving layout. Unresolved names require allow_external_references.
    text_layers overrides the shape tag map for labels. Used OASIS name and
    string table annotations follow the imported cells, including nested owners.
    Incompatible annotations on the same unique PROPNAME fail atomically.
    """
    if rename_conflicts:
        if conflict != "error":
            raise ValueError("choose rename_conflicts or conflict")
        conflict = "rename"
    roots = list(roots)
    if regrid_factor != 1 and rounding is not None:
        raise ValueError("choose regrid_factor or rounding")
    if regrid_factor != 1 or rounding is not None or layout is source:
        source = _native.extract_cells(
            source,
            roots,
            include_dependencies,
            allow_external_references or not include_dependencies,
            regrid_factor,
            (layout.dbu_meters, rounding) if rounding is not None else None,
        )
    return _native.import_cells(
        layout,
        source,
        roots,
        conflict,
        dict(names or {}),
        dict(layers or {}),
        None if text_layers is None else dict(text_layers),
        include_dependencies,
        allow_external_references,
    )


def extract_elements(layout: Layout, cell: str, indices: Iterable[int]) -> Layout:
    """Keep selected direct elements and their dependencies for metrics or export."""
    return _native.extract_elements(layout, cell, set(indices))


def rename_cell(
    layout: Layout, old: str, new: str, *, update_references: bool = True
) -> None:
    """Rename one definition. Disable updates to retain the old placement names."""
    _native.rename_cell(layout, old, new, update_references)


def remove_cell(
    layout: Layout,
    name: str,
    *,
    remove_references: bool = False,
    allow_external_references: bool = False,
) -> None:
    """Remove a definition. Explicitly delete placements or retain them as external."""
    _native.remove_cell(layout, name, remove_references, allow_external_references)


def replace_references(
    layout: Layout, old: str, new: str, *, allow_external_references: bool = False
) -> int:
    """Retarget references atomically. A cycle fails the entire edit."""
    return _native.replace_references(layout, old, new, allow_external_references)


def remap_layers(
    layout: Layout,
    mapping: Mapping[Tag, Tag],
    *,
    cells: Iterable[str] | None = None,
    text_mapping: Mapping[Tag, Tag] | None = None,
) -> int:
    """Apply simultaneous layer/type substitutions to stored elements.

    Names in cells select definitions directly. Shared descendants are untouched
    unless selected. An explicit text_mapping overrides mapping for labels.
    This operation does not rewrite layer-name intervals.
    """
    return _native.remap_layers(
        layout,
        dict(mapping),
        None if cells is None else set(cells),
        None if text_mapping is None else dict(text_mapping),
    )


def remove_elements(
    layout: Layout, cell: str, predicate: Callable[[Element], bool]
) -> int:
    """Remove stored elements selected from a snapshot (including references)."""
    records = layout.elements(cell)
    selected = {i for i, e in enumerate(records) if predicate(e)}
    return _native.remove_elements(layout, cell, selected)


def transform_elements(
    layout: Layout,
    cell: str,
    indices: Iterable[int],
    *,
    origin: Point = (0, 0),
    angle_deg: float = 0,
    magnification: float = 1,
    reflect_x: bool = False,
    copy_to: str | None = None,
) -> None:
    """Transform selected elements in place, or append independent copies to copy_to.

    Reflection about x is applied before rotation and positive uniform
    magnification. Translation follows. Array vectors are in parent coordinates.
    """
    _native.transform_elements(
        layout,
        cell,
        cell if copy_to is None else copy_to,
        set(indices),
        origin,
        angle_deg,
        magnification,
        reflect_x,
        copy_to is None,
    )


def placed_elements(
    layout: Layout, cell: str, *, depth: int | None = None, limit: int = DEFAULT_LIMIT
) -> list[Element]:
    """Return snapshots in root coordinates. At the depth boundary keep references.

    Parent placement properties are not inherited by child shapes. The limit
    bounds both emitted objects and visited placements/repeated instances.
    """
    return _native.placed_elements(layout, cell, depth, limit)


def flatten(
    layout: Layout,
    cell: str,
    *,
    depth: int | None = None,
    limit: int = DEFAULT_LIMIT,
    discard_reference_properties: bool = False,
) -> None:
    """Replace this cell's content atomically; other cell definitions stay available."""
    _native.flatten_cell(layout, cell, depth, limit, discard_reference_properties)


def _query(
    layout: Layout,
    cell: str,
    kind: str,
    layer: Tag | None,
    depth: int | None,
    limit: int,
    transform_labels: bool = True,
) -> list[Element]:
    return [
        e
        for e in _native.placed_elements(layout, cell, depth, limit, transform_labels)
        if e["kind"] == kind and (layer is None or e.get("layer") == layer)
    ]


def labels(
    layout: Layout,
    cell: str,
    *,
    layer: Tag | None = None,
    depth: int | None = None,
    limit: int = DEFAULT_LIMIT,
    transform_style: bool = True,
) -> list[Element]:
    """Return placed text anchors. Disable transform_style to retain each label's own orientation and size."""
    return _query(layout, cell, "text", layer, depth, limit, transform_style)


def paths(
    layout: Layout,
    cell: str,
    *,
    layer: Tag | None = None,
    depth: int | None = None,
    limit: int = DEFAULT_LIMIT,
) -> list[Element]:
    """Return placed native paths, including widths and any non-default ends."""
    return _query(layout, cell, "path", layer, depth, limit)


def polygons(
    layout: Layout,
    cell: str,
    *,
    layer: Tag | None = None,
    depth: int | None = None,
    tolerance: float = 0.25,
    limit: int = DEFAULT_LIMIT,
) -> list[tuple[Tag, list[Point]]]:
    """Return (layer, vertices) for polygons, circles and stroked paths. Tolerance is in DBU."""
    return _native.polygon_contours(layout, cell, depth, limit, tolerance, layer)


def tags(
    layout: Layout, cell: str, *, depth: int | None = None, text: bool | None = None
) -> set[Tag]:
    """Distinct shape/text tags reachable at this depth; repetitions stay compact."""
    return _native.tags_at_depth(layout, cell, depth, text)


def area_by_layer(
    layout: Layout,
    cell: str,
    *,
    depth: int | None = None,
    tolerance: float = 0.25,
    limit: int = DEFAULT_LIMIT,
) -> dict[Tag, float]:
    """Sum areas in square DBU. Count overlaps separately and exclude text.

    Native circles have analytic area. Paths use grid-rounded outlines at the
    supplied tolerance. At finite depth only resolved geometry contributes.
    """
    return _native.area_by_layer(layout, cell, depth, limit, tolerance)


def area(
    layout: Layout,
    cell: str,
    *,
    depth: int | None = None,
    tolerance: float = 0.25,
    limit: int = DEFAULT_LIMIT,
) -> float:
    return sum(
        area_by_layer(
            layout, cell, depth=depth, tolerance=tolerance, limit=limit
        ).values(),
        0.0,
    )


def bounds(
    layout: Layout,
    cell: str,
    *,
    depth: int | None = None,
    tolerance: float = 0.25,
    limit: int = DEFAULT_LIMIT,
) -> tuple[Point, Point] | None:
    """Grid bounds of resolved shapes; labels alone yield None. Paths use stroked outlines."""
    return _native.bounds_in(layout, cell, depth, limit, tolerance)


def reference_layout(layout: Layout, cell: str, index: int) -> Layout:
    """Extract a single stored reference, its transform/array and dependency closure.

    The result can be independently inspected with polygons/labels/paths/area/bounds.
    """
    return _native.reference_layout(layout, cell, index)


def extract_cells(
    layout: Layout,
    roots: Iterable[str],
    *,
    include_dependencies: bool = True,
    allow_external_references: bool = False,
) -> Layout:
    """Extract definitions and their metadata. Permit external names to create a fragment."""
    return _native.extract_cells(
        layout, list(roots), include_dependencies, allow_external_references
    )


def reference_boxes(
    layout: Layout,
    cell: str,
    *,
    depth: int,
    tolerance: float = 0.25,
    limit: int = DEFAULT_LIMIT,
) -> list[tuple[str, list[Point]]]:
    """Return (target name, footprint polygon) for references beyond the depth limit.

    Each polygon is the child's local bounding box transformed into the root
    coordinate system. For a depth-limited drawing, add these to polygons(...).
    """
    return _native.reference_boxes(layout, cell, depth, limit, tolerance)
