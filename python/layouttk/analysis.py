"""Compare stored layouts, query placed polygons, and clip geometry to DBU windows."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from math import isclose, isfinite
from operator import index
from typing import Any

from . import _native, hierarchy
from ._native import Layout, LayoutError
from .metadata import Layer
from .region import Contour, Point, Region

Window = tuple[Point, Point]
DEFAULT_LIMIT = 100_000


@dataclass(frozen=True)
class Change:
    left: Any
    right: Any


@dataclass
class LayoutComparison:
    """Geometry differences by top and layer, and stored differences by owner.

    Only nonempty differences appear. Each records entry contains unmatched
    snapshots on either side, including duplicate occurrences. A grid mismatch
    sets geometry_error and leaves xor empty. Geometry then has unknown equality.
    """

    xor: dict[str, dict[Layer, Region]]
    cells: dict[str, dict[str, Change]]
    library: dict[str, Change]
    geometry_error: str | None = None

    @property
    def geometry_equal(self) -> bool | None:
        """True for empty XOR, False for changed material, None for incompatible grids."""
        return None if self.geometry_error else not self.xor

    @property
    def equal(self) -> bool:
        return not (self.geometry_error or self.xor or self.cells or self.library)


def _freeze(obj):
    if isinstance(obj, dict):
        return tuple((k, _freeze(v)) for k, v in sorted(obj.items()))
    if isinstance(obj, (tuple, list)):
        return tuple(map(_freeze, obj))
    return obj


def _changed_records(left, right):
    """Order-independent multiset diff; preserve encounter order in the report."""

    def unmatched(records, other):
        counts = Counter(map(_freeze, other))
        out = []
        for record in records:
            key = _freeze(record)
            if counts[key]:
                counts[key] -= 1
            else:
                out.append(record)
        return out

    a, b = unmatched(left, right), unmatched(right, left)
    return Change(a, b) if a or b else None


def _definition(layout, name):
    groups = defaultdict(list)
    for record in layout.elements(name):
        shape = dict(record)
        properties = shape.pop("properties", ())
        kind = shape["kind"]
        if kind == "repeated":
            kind = shape["element"]["kind"]
        groups[kind].append(shape)
        if properties:
            groups["element_properties"].append(
                {"owner": shape, "properties": properties}
            )
    return groups


def _options(tolerance, limit):
    if not isfinite(tolerance) or tolerance <= 0:
        raise ValueError("tolerance must be positive and finite in DBU")
    if isinstance(limit, bool) or index(limit) < 1:
        raise ValueError("limit must be a positive integer")


def _layer_set(layers):
    return None if layers is None else {Layer(*tag) for tag in layers}


def _outlines(layout, top, layers, tolerance, limit):
    available = hierarchy.tags(layout, top, text=False)
    selected_tags = available if layers is None else available & layers
    if not selected_tags:
        return []
    selected = next(iter(selected_tags)) if len(selected_tags) == 1 else None
    return [
        (Layer(*tag), points)
        for tag, points in hierarchy.polygons(
            layout, top, layer=selected, tolerance=tolerance, limit=limit
        )
        if layers is None or tag in layers
    ]


def _merge(records):
    # Each stored boundary is filled independently of its winding. Normalizing
    # before accumulation also handles keyholed polygons and reflected instances.
    grouped = defaultdict(list)
    for tag, points in records:
        grouped[tag].extend(Region([points]).contours)
    return {layer: Region(contours) for layer, contours in grouped.items()}


def compare_layouts(
    left: Layout,
    right: Layout,
    *,
    tops: Iterable[str] | None = None,
    layers: Iterable[Layer] | None = None,
    tolerance: float = 0.25,
    limit: int = DEFAULT_LIMIT,
) -> LayoutComparison:
    """Compare all stored definitions and compute placed-geometry XOR.

    By default XOR covers each top name from either layout and every shape
    layer. Explicit tops and layers restrict geometry. Text, placement,
    repetition and typed-property differences remain visible in the stored
    comparison, which ignores element ordering and preserves property ordering.
    Identical geometric definitions and dependencies skip instance expansion.

    tolerance bounds path/circle approximation in DBU. Polygon XOR uses zero
    difference tolerance. Both layouts must share a DBU (relative discrepancy
    up to 1e-12 accommodates file real encodings). If grids differ, inspect
    geometry_error and regrid explicitly before requesting XOR. Expansion is
    bounded per top and input by limit; exceeding it raises LayoutError.
    """
    _options(tolerance, limit)
    layers = _layer_set(layers)
    report = LayoutComparison({}, {}, {})
    left_names, right_names = set(left.cell_names), set(right.cell_names)
    dirty = set()
    for field in ("name", "top_cells"):
        a, b = getattr(left, field), getattr(right, field)
        if a != b:
            report.library[field] = Change(a, b)
    if (a := left.get_properties()) != (b := right.get_properties()):
        report.library["properties"] = Change(a, b)
    for field in ("layer_names", "table_properties"):
        if change := _changed_records(getattr(left, field), getattr(right, field)):
            report.library[field] = change

    for name in sorted(left_names | right_names):
        changes = {}
        if name not in left_names or name not in right_names:
            changes["present"] = Change(name in left_names, name in right_names)
            dirty.add(name)
        a = _definition(left, name) if name in left_names else {}
        b = _definition(right, name) if name in right_names else {}
        for kind in sorted(a.keys() | b.keys()):
            if change := _changed_records(a.get(kind, ()), b.get(kind, ())):
                changes[kind] = change
                if kind not in ("text", "element_properties"):
                    dirty.add(name)
        for field, use_name in (("properties", False), ("name_properties", True)):
            a_props = (
                left.get_properties(cell=name, cell_name=use_name)
                if name in left_names
                else []
            )
            b_props = (
                right.get_properties(cell=name, cell_name=use_name)
                if name in right_names
                else []
            )
            if a_props != b_props:
                changes[field] = Change(a_props, b_props)
        if changes:
            report.cells[name] = changes
    if not isclose(left.dbu_meters, right.dbu_meters, rel_tol=1e-12, abs_tol=0):
        report.library["dbu_meters"] = Change(left.dbu_meters, right.dbu_meters)
        report.geometry_error = "geometry XOR requires compatible database units"
        return report

    roots = (
        set(tops) if tops is not None else set(left.top_cells) | set(right.top_cells)
    )
    all_names = left_names | right_names
    for name in sorted(roots):
        if name not in all_names:
            raise LayoutError(f"unknown comparison root {name!r}")
        if not dirty:
            continue
        if name in left_names and name in right_names and name not in dirty:
            deps = set(hierarchy.dependencies(left, name)) | set(
                hierarchy.dependencies(right, name)
            )
            if deps.isdisjoint(dirty):
                continue
        regions = [
            _merge(_outlines(lay, name, layers, tolerance, limit))
            if name in names
            else {}
            for lay, names in ((left, left_names), (right, right_names))
        ]
        a, b = regions
        for layer in sorted(a.keys() | b.keys()):
            if layer in a and layer in b:
                material = a[layer] ^ b[layer]
            else:
                material = a[layer] if layer in a else b[layer]
            if material:
                report.xor.setdefault(name, {})[layer] = material
    return report


def _box(window: Window):
    (x0, y0), (x1, y1) = window
    values = tuple(index(v) for v in (x0, y0, x1, y1))
    x0, y0, x1, y1 = values
    if x0 >= x1 or y0 >= y1 or any(v < -(1 << 63) or v >= (1 << 63) for v in values):
        raise ValueError("a window needs ordered i64 corners and positive area")
    return values


def _bounds(ring):
    xs, ys = zip(*ring)
    return min(xs), min(ys), max(xs), max(ys)


def _overlaps(a, b):
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def _hits_open_box(region, box):
    # Exact segment/rectangle separating-axis test. A boundary crossing the
    # open window leaves material on one side, even below one DBU of area.
    # With no such crossing, the center classifies the entire open window.
    x0, y0, x1, y1 = box
    center_x2, center_y2 = x0 + x1, y0 + y1
    filled = False
    for ring in region:
        ax, ay = ring[-1]
        for bx, by in ring:
            dx, dy = bx - ax, by - ay
            if (
                max(ax, bx) > x0
                and min(ax, bx) < x1
                and max(ay, by) > y0
                and min(ay, by) < y1
            ):
                signs = [
                    dx * (y - ay) - dy * (x - ax) for x in (x0, x1) for y in (y0, y1)
                ]
                if min(signs) < 0 < max(signs):
                    return True
            side = dx * (center_y2 - 2 * ay) - dy * (center_x2 - 2 * ax)
            if (2 * ay <= center_y2 < 2 * by and side > 0) or (
                2 * by <= center_y2 < 2 * ay and side < 0
            ):
                filled = not filled
            ax, ay = bx, by
    return filled


def _candidate_offsets(array, base, windows, limit):
    """Reject disjoint lattice blocks using exact integer corner extrema."""
    x0, y0, x1, y1 = base
    seen = 0
    found = []

    def visit():
        nonlocal seen
        seen += 1
        if seen > 128 * (limit + 1):
            raise LayoutError("window candidate search exceeded its work limit")

    def keep(x, y):
        if len(found) >= limit:
            raise LayoutError("window placement limit exceeded")
        found.append((x, y))

    if "offsets" in array:
        from itertools import chain

        for x, y in chain([(0, 0)], array["offsets"]):
            visit()
            if any(_overlaps((x0 + x, y0 + y, x1 + x, y1 + y), w) for w in windows):
                keep(x, y)
        return found

    cx, cy = array["column_step"]
    rx, ry = array["row_step"]
    stack = [(0, array["columns"] - 1, 0, array["rows"] - 1)]
    while stack:
        c0, c1, r0, r1 = stack.pop()
        visit()
        x = c0 * cx + r0 * rx
        y = c0 * cy + r0 * ry
        dc, dr = c1 - c0, r1 - r0
        dx, dy, ex, ey = dc * cx, dc * cy, dr * rx, dr * ry
        hull = (
            x0 + x + min(dx, 0) + min(ex, 0),
            y0 + y + min(dy, 0) + min(ey, 0),
            x1 + x + max(dx, 0) + max(ex, 0),
            y1 + y + max(dy, 0) + max(ey, 0),
        )
        if not any(_overlaps(hull, w) for w in windows):
            continue
        if dc == dr == 0:
            keep(x, y)
        elif dc and (not dr or max(abs(dx), abs(dy)) >= max(abs(ex), abs(ey))):
            mid = (c0 + c1) // 2
            stack.extend(((mid + 1, c1, r0, r1), (c0, mid, r0, r1)))
        else:
            mid = (r0 + r1) // 2
            stack.extend(((c0, c1, mid + 1, r1), (c0, c1, r0, mid)))
    return found


def _base_bounds(layout, top, i, record, tolerance, limit):
    if record["kind"] == "reference":
        single = hierarchy.reference_layout(layout, top, i)
        single.set_repetition(top, 0)
    else:
        e = record["element"]
        single = Layout()
        single.add_cell(top)
        tag = e["layer"]
        if e["kind"] == "polygon":
            return _bounds(e["points"])
        if e["kind"] == "circle":
            x, y = e["center"]
            r = e["radius"]
            return x - r, y - r, x + r, y + r
        if e["kind"] == "text":
            return None
        single.add_path(
            top,
            tag,
            e["points"],
            e["width"],
            ends=e.get("ends"),
            absolute_width=e.get("absolute_width", False),
        )
    bounds = hierarchy.bounds(single, top, tolerance=tolerance, limit=limit)
    if bounds is None:
        return None
    (x0, y0), (x1, y1) = bounds
    # Half-grid ties can round differently after an integer translation across zero.
    return x0 - 1, y0 - 1, x1 + 1, y1 + 1


def _window_records(layout, top, windows, layers, tolerance, limit):
    if not windows or layers == set():
        return []
    records = layout.elements(top)
    arrays = [(i, r) for i, r in enumerate(records) if r.get("array")]
    work = layout
    if arrays:
        work = layout.extract(top)
        remove = set()
        remaining = limit
        for i, r in arrays:
            if r["kind"] == "reference":
                tags = hierarchy.tags(layout, r["target"], text=False)
                relevant = bool(tags) and (
                    layers is None or not tags.isdisjoint(layers)
                )
            else:
                relevant = r["element"]["kind"] != "text" and (
                    layers is None or r["layer"] in layers
                )
            box = (
                _base_bounds(layout, top, i, r, tolerance, limit) if relevant else None
            )
            candidates = (
                _candidate_offsets(r["array"], box, windows, remaining) if box else []
            )
            if not candidates:
                remove.add(i)
                continue
            remaining -= len(candidates)
            first_x, first_y = candidates[0]
            work.set_repetition(top, i)
            if first_x or first_y:
                hierarchy.transform_elements(work, top, [i], origin=(first_x, first_y))
            if len(candidates) > 1:
                work.set_repetition(
                    top, i, [(x - first_x, y - first_y) for x, y in candidates[1:]]
                )
        if remove:
            _native.remove_elements(work, top, remove)
    return [
        (tag, ring, _bounds(ring))
        for tag, ring in _outlines(work, top, layers, tolerance, limit)
    ]


def query_window(
    layout: Layout,
    top: str,
    window: Window,
    *,
    layers: Iterable[Layer] | None = None,
    tolerance: float = 0.25,
    limit: int = DEFAULT_LIMIT,
) -> list[tuple[Layer, list[Point]]]:
    """Return full placed polygon outlines with positive-area overlap, retaining duplicates.

    The window is ((xmin, ymin), (xmax, ymax)) in root DBU. Boundary-only
    contacts are excluded. Positive sub-grid intersections count as hits. Text is omitted; paths and circles use tolerance in
    DBU. Top-level regular arrays are pruned by lattice-block bounds. Irregular
    offsets are scanned. Nested arrays use bounded native traversal.
    """
    _options(tolerance, limit)
    box = _box(window)
    records = _window_records(layout, top, [box], _layer_set(layers), tolerance, limit)
    return [
        (tag, ring)
        for tag, ring, bounds in records
        if _overlaps(bounds, box) and _hits_open_box(Region([ring]), box)
    ]


def clip_windows(
    layout: Layout,
    top: str,
    windows: Iterable[Window],
    *,
    layers: Iterable[Layer] | None = None,
    tolerance: float = 0.25,
    limit: int = DEFAULT_LIMIT,
) -> list[dict[Layer, Region]]:
    """Return one layer-to-filled-region map per window, in input order and root DBU.

    Each result is actual clipped material. Empty maps indicate empty windows.
    Candidate arrays are pruned against all windows before one native traversal;
    the remaining placed outlines are materialized and bbox-filtered per window.
    limit bounds placed expansion, and the lattice search has a proportional
    work cap. The input layout stays compact. This API works on a decoded
    layout in memory.
    """
    _options(tolerance, limit)
    boxes = [_box(w) for w in windows]
    records = _window_records(layout, top, boxes, _layer_set(layers), tolerance, limit)
    shapes = [
        (tag, Region([ring]), bounds)
        for tag, ring, bounds in records
        if any(_overlaps(bounds, box) for box in boxes)
    ]
    result = []
    for box in boxes:
        grouped: dict[Layer, list[Contour]] = defaultdict(list)
        for tag, source, bounds in shapes:
            if not _overlaps(bounds, box):
                continue
            x0, y0 = max(box[0], bounds[0]), max(box[1], bounds[1])
            x1, y1 = min(box[2], bounds[2]), min(box[3], bounds[3])
            region = source
            if (x0, y0, x1, y1) != bounds:
                region = region & Region.box((x0, y0), (x1, y1))
            grouped[tag].extend(region.contours)
        result.append({tag: Region(rings) for tag, rings in grouped.items() if rings})
    return result
