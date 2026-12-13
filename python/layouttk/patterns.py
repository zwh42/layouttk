"""Reproducible mask test patterns and their top-coordinate measurement tables."""

from collections.abc import Sequence
from operator import index
from typing import Any

from . import templates
from ._native import Layout
from .metadata import Layer
from .region import Point

__all__ = ["line_space_matrix"]

_DEFAULT_LINE = Layer(1)
_DEFAULT_LABEL = Layer(10)
_DEFAULT_ALIGNMENT = Layer(11)
_DEFAULT_VERNIER = (Layer(12), Layer(13))


def _axis(values: Sequence[int], name: str) -> tuple[int, ...]:
    axis = tuple(map(index, values))
    if not axis or min(axis) <= 0 or len(set(axis)) != len(axis):
        raise ValueError(f"{name} must contain distinct positive DBU values")
    return axis


def _layer(value: Layer) -> Layer:
    number, datatype = value
    return Layer(index(number), index(datatype))


def line_space_matrix(
    widths: Sequence[int] = (80, 100, 120),
    gaps: Sequence[int] = (100, 150, 200),
    *,
    count: int = 10,
    length: int = 10_000,
    pitch: Point | None = None,
    dbu_nm: float = 1,
    line_layer: Layer = _DEFAULT_LINE,
    label_layer: Layer = _DEFAULT_LABEL,
    alignment_layer: Layer = _DEFAULT_ALIGNMENT,
    vernier_layers: tuple[Layer, Layer] = _DEFAULT_VERNIER,
    limit: int = 100_000,
) -> tuple[Layout, dict[str, Any]]:
    """Build vertical line groups, ID labels, a cross and a two-layer vernier.

    Widths run along +X and edge-to-edge gaps along +Y in caller order. Each
    group has one subcell and a TEXT label anchored 2000 DBU above its lines.
    Dimensions are integer DBU. With no pitch, the widest group gets at least
    2000 DBU clearance and each label at least 2000 DBU before the next row.
    The line count across all groups must not exceed limit.

    Return a new Layout and a JSON-ready snapshot of the design parameters
    and positions in TOP. Subsequent edits do not update the snapshot.
    """
    count, length, limit = index(count), index(length), index(limit)
    if count < 2 or length <= 0:
        raise ValueError("count must be at least two and length must be positive")
    if not len(widths) or not len(gaps):
        raise ValueError("provide at least one width and one gap")
    if len(widths) * len(gaps) * count > limit:
        raise ValueError("matrix exceeds the line limit")
    widths = _axis(widths, "widths")
    gaps = _axis(gaps, "gaps")
    max_span = count * max(widths) + (count - 1) * max(gaps)
    label_y = length + 2_000
    if pitch is None:
        pitch = (max(10_000, max_span + 2_000), max(20_000, label_y + 2_000))
    dx, dy = map(index, pitch)
    if dx <= max_span or dy <= label_y:
        raise ValueError("pitch must clear the widest group and the label anchors")

    line_layer = _layer(line_layer)
    label_layer = _layer(label_layer)
    alignment_layer = _layer(alignment_layer)
    lower, upper = map(_layer, vernier_layers)
    layers = (line_layer, label_layer, alignment_layer, lower, upper)
    if len(set(layers)) != len(layers):
        raise ValueError("line, label, alignment and both vernier layers must be distinct")

    layout = Layout("LINES", dbu_nm=dbu_nm)
    top = layout.add_cell("TOP")
    groups = []
    for i, width in enumerate(widths):
        for j, gap in enumerate(gaps):
            name = f"W{width}_S{gap}"
            span = count * width + (count - 1) * gap
            x, y = i * dx, j * dy
            if max(x + span, y + label_y) >= 1 << 63:
                raise OverflowError(f"{name} placement exceeds signed 64-bit DBU")
            group = layout.add_cell(name)
            strips = templates.strip_array(
                (0, 0),
                (span, 0),
                (width, length),
                gap=gap,
                align="bottom",
                layer=line_layer,
                limit=limit,
            )
            strips.add_to(layout, group.name)
            layout.add_text(group.name, label_layer, (0, label_y), name)
            top.add_reference(group, (x, y))
            groups.append(
                {
                    "id": name,
                    "cell": group.name,
                    "origin": [x, y],
                    "label_origin": [x, y + label_y],
                    "layer": list(line_layer),
                    "width": width,
                    "gap": gap,
                    "span": span,
                }
            )

    cross = layout.add_cell("ALIGN")
    cross.add_region(templates.alignment_mark((3600, 3600), width=400), layer=alignment_layer)
    cross_origin = (0, -5_000)
    top.add_reference(cross, cross_origin)

    vernier = layout.add_cell("VERNIER")
    templates.vernier(
        (200, 1200),
        pitches=(600, 620),
        layers=(lower, upper),
        ticks_each_side=5,
        gap=400,
    ).add_to(layout, vernier.name)
    vernier_origin = (10_000, -5_000)
    top.add_reference(vernier, vernier_origin)

    return layout, {
        "schema_version": 1,
        "dbu_nm": layout.dbu_nm,
        "top": top.name,
        "count": count,
        "length": length,
        "pitch": [dx, dy],
        "label_layer": list(label_layer),
        "groups": groups,
        "alignment": {
            "cell": cross.name,
            "origin": list(cross_origin),
            "layer": list(alignment_layer),
        },
        "vernier": {
            "cell": vernier.name,
            "origin": list(vernier_origin),
            "layers": [list(lower), list(upper)],
        },
    }
