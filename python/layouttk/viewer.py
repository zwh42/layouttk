"""Standalone SVG drawings and offline HTML layout viewers (coordinates in DBU)."""

from __future__ import annotations

import hashlib
import json
from graphlib import CycleError, TopologicalSorter
from html import escape
from itertools import product
from math import cos, hypot, isfinite, radians, sin
from pathlib import Path
from re import fullmatch
from uuid import uuid4
from xml.etree.ElementTree import Element, SubElement, tostring

_COLORS = ("#67d1de", "#ffb45c", "#a2d579", "#d7a4f6", "#f8868a", "#81aaff")
_STYLES = {
    "fill",
    "fill-opacity",
    "fill-rule",
    "opacity",
    "stroke",
    "stroke-width",
    "stroke-opacity",
    "stroke-linecap",
    "stroke-linejoin",
    "stroke-dasharray",
    "font-family",
    "font-weight",
    "font-style",
}


def _num(n):
    return str(n) if isinstance(n, int) else repr(float(n)).removesuffix(".0")


def _numbers(seq):
    return " ".join(map(_num, seq))


def _box(points):
    xs, ys = zip(*points)
    return min(xs), min(ys), max(xs), max(ys)


def _corners(box):
    x0, y0, x1, y1 = box
    return product((x0, x1), (y0, y1))


def _grow(box, margin):
    x0, y0, x1, y1 = box
    return x0 - margin, y0 - margin, x1 + margin, y1 + margin


def _transform(origin, style, box):
    x, y = origin
    a = style.get("angle_deg", 0)
    m = style.get("magnification", 1)
    my = -m if style.get("reflect_x") else m
    attr = f"translate({_numbers(origin)}) rotate({_num(a)}) scale({_numbers((m, my))})"
    if box is None:
        return attr, None
    c, s = cos(radians(a % 360)), sin(radians(a % 360))
    if a % 90 == 0:
        c, s = round(c), round(s)
    bb = _box(
        (x + m * u * c - my * v * s, y + m * u * s + my * v * c)
        for u, v in _corners(box)
    )
    return attr, bb


def _viewport(box, pad):
    x0, y0, x1, y1 = box or (0, 0, 1, 1)
    span = max(x1 - x0, y1 - y0, 1)
    margin = (
        span * float(pad[:-1]) / 100
        if isinstance(pad, str) and pad.endswith("%")
        else float(pad)
    )
    if not isfinite(margin) or margin < 0:
        raise ValueError("padding must be nonnegative and finite")
    return (
        x0 - margin,
        -y1 - margin,
        max(1, x1 - x0) + 2 * margin,
        max(1, y1 - y0) + 2 * margin,
    )


def _xml_text(s):
    # Binary layouts may contain control characters that XML cannot represent.
    return "".join(
        c
        if c in "\t\n\r"
        or 32 <= ord(c) <= 0xD7FF
        or 0xE000 <= ord(c) <= 0xFFFD
        or 0x10000 <= ord(c) <= 0x10FFFF
        else "\ufffd"
        for c in s
    )


def _style(attrs):
    unknown = set(attrs) - _STYLES
    if unknown:
        raise ValueError(f"unsupported SVG presentation attribute: {sorted(unknown)}")
    return {k: str(v) for k, v in attrs.items()}


def _paint(e, layer_ids, styles, fontstyles, label_size, magnification):
    tag = tuple(e["layer"])
    layer = layer_ids[tag]
    color = f"var(--{layer}-color, {_COLORS[int(layer[1:]) % len(_COLORS)]})"
    fill = f"var(--{layer}-fill, {color})"
    kind = e["kind"]
    attrs = {
        "class": layer,
        "data-layer": f"{tag[0]}/{tag[1]}",
        "display": f"var(--{layer}-display, inline)",
    }
    if kind == "polygon":
        pts = e["points"]
        node = Element(
            "polygon",
            attrs | {"points": " ".join(f"{x},{y}" for x, y in pts), "fill": fill},
        )
        bb = _box(pts)
    elif kind == "path":
        pts = list(e["points"])
        width = (
            abs(e["width"]) / magnification
            if e.get("absolute_width")
            else abs(e["width"])
        )
        ends = e.get("ends", "flush")
        cap = "butt"
        if isinstance(ends, (tuple, list)):
            # Explicit GDS extensions displace each endpoint along the tangent.
            for endpoint, inward, amount in ((0, 1, ends[0]), (-1, -2, ends[1])):
                x, y = pts[endpoint]
                original = e["points"]
                ux, uy = x - original[inward][0], y - original[inward][1]
                length = hypot(ux, uy)
                if length:
                    pts[endpoint] = x + amount * ux / length, y + amount * uy / length
        else:
            cap = {"flush": "butt", "half_width": "square", "round": "round"}[ends]
        node = Element(
            "polyline",
            attrs
            | {
                "points": " ".join(f"{_num(x)},{_num(y)}" for x, y in pts),
                "fill": "none",
                "stroke": color,
                "stroke-width": _num(width),
                "stroke-linejoin": "miter",
                "stroke-linecap": cap,
            },
        )
        # A miter join may extend four half-widths beyond its centerline.
        bb = _grow(_box(pts), (2 if len(pts) > 2 else 0.5) * width)
    elif kind == "circle":
        x, y = e["center"]
        r = e["radius"]
        node = Element(
            "circle", attrs | {"cx": str(x), "cy": str(y), "r": str(r), "fill": fill}
        )
        bb = (x - r, y - r, x + r, y + r)
    elif kind == "text":
        style = e.get("style") or {}
        presentation = style.get("presentation", 0)
        h, v = presentation & 3, (presentation >> 2) & 3
        label = _xml_text(e["text"])
        width = 0.62 * label_size * len(label)
        left = -h * width / 2
        bottom = (v / 2 - 1) * label_size
        transformation, bb = _transform(
            e["origin"], style, (left, bottom, left + width, bottom + label_size)
        )
        node = Element(
            "text",
            attrs
            | {
                "transform": transformation + " scale(1 -1)",
                "fill": color,
                "font-family": "monospace",
                "font-size": _num(label_size),
                "text-anchor": ("start", "middle", "end")[h],
                "dominant-baseline": ("text-before-edge", "central", "text-after-edge")[
                    v
                ],
                "textLength": _num(width),
                "lengthAdjust": "spacingAndGlyphs",
            },
        )
        node.text = label
    else:
        raise ValueError(f"unsupported SVG element {kind!r}")
    node.attrib.update(_style((fontstyles if kind == "text" else styles).get(tag, {})))
    return node, bb


def _uses(e):
    """Visit reference targets even when wrapped in a repetition."""
    if e["kind"] == "reference":
        yield e["target"]
    elif e["kind"] == "repeated":
        yield from _uses(e["element"])


def _offsets(a, limit):
    if a is None:
        yield 0, 0
    elif "offsets" in a:
        if len(a["offsets"]) + 1 > limit:
            raise ValueError("SVG instance limit exceeded")
        yield 0, 0
        yield from a["offsets"]
    else:
        cols, rows = a["columns"], a["rows"]
        if rows * cols > limit:
            raise ValueError("SVG instance limit exceeded")
        ux, uy = a["column_step"]
        vx, vy = a["row_step"]
        for i in range(cols):
            for j in range(rows):
                yield i * ux + j * vx, i * uy + j * vy


class _Drawing:
    def __init__(
        self,
        layout,
        cell,
        *,
        all_cells,
        style,
        fontstyle,
        pad,
        label_size,
        max_instances,
    ):
        if not isfinite(label_size) or label_size <= 0:
            raise ValueError("label_size must be positive and finite")
        names = layout.cell_names
        if not names:
            raise ValueError("layout contains no cells")
        self.cell = cell if cell is not None else next(iter(layout.top_cells), names[0])
        known = set(names)
        if self.cell not in known:
            raise ValueError(f"unknown cell {self.cell!r}")
        elements, deps = {}, {}
        stack = list(names) if all_cells else [self.cell]
        while stack:
            name = stack.pop()
            if name in elements:
                continue
            if name not in known:
                raise ValueError(f"unresolved cell reference {name!r}")
            elements[name] = layout.elements(name)
            deps[name] = {t for e in elements[name] for t in _uses(e)}
            stack.extend(deps[name])
        try:
            order = list(TopologicalSorter(deps).static_order())
        except CycleError as exc:
            raise ValueError(f"cyclic cell references: {exc.args[1]}") from exc

        self.ids = {name: f"c{i}" for i, name in enumerate(sorted(elements))}

        # GDS absolute widths must survive ancestor magnification. Share each
        # cell definition except when it needs a different local stroke width.
        def shape_of(item):
            return item["element"] if item["kind"] == "repeated" else item

        absolute = {}
        for name in order:
            absolute[name] = any(
                shape_of(e).get("absolute_width") for e in elements[name]
            ) or any(absolute[t] for t in deps[name])

        def target_key(ref, scale):
            name = ref["target"]
            return name, scale * ref["magnification"] if absolute[name] else 1

        variants = {(name, 1): cid for name, cid in self.ids.items()}
        by_name = {name: {1} for name in elements}
        for name in reversed(order):
            refs = [
                shape_of(e)
                for e in elements[name]
                if shape_of(e)["kind"] == "reference"
            ]
            for scale in by_name[name]:
                for ref in refs:
                    key = target_key(ref, scale)
                    if key not in variants:
                        if (
                            not isfinite(key[1])
                            or key[1] == 0
                            or len(variants) > max_instances + len(elements)
                        ):
                            raise ValueError(
                                "SVG reference scale or instance limit exceeded"
                            )
                        variants[key] = f"v{len(variants)}"
                        by_name[key[0]].add(key[1])

        tags = sorted(
            {
                tuple(e["layer"])
                for items in elements.values()
                for e in items
                if "layer" in e
            }
        )
        self.layers = {tag: f"l{i}" for i, tag in enumerate(tags)}
        self.svg = Element(
            "svg",
            {
                "xmlns": "http://www.w3.org/2000/svg",
                "id": "drawing",
                "role": "img",
                "aria-label": _xml_text(self.cell),
                "data-dbu-meters": _num(layout.dbu_meters),
            },
        )
        SubElement(self.svg, "title").text = _xml_text(self.cell)
        self.defs = SubElement(self.svg, "defs")
        self.views = {}
        self.paths = []
        boxes, costs = {}, {}
        for name, scale in ((n, s) for n in order for s in sorted(by_name[n])):
            cid = variants[name, scale]
            cellgroup = SubElement(
                self.defs, "g", {"id": cid, "data-cell-name": _xml_text(name)}
            )
            geom = None
            geometry_runs = 0
            bounds, cost = [], 0
            for i, item in enumerate(elements[name]):
                is_repeated = item["kind"] == "repeated"
                e = item["element"] if is_repeated else item
                repetition = item.get("array")
                is_ref = e["kind"] == "reference"
                if is_ref:
                    target = target_key(e, scale)
                    shape = Element(
                        "use",
                        {"href": "#" + variants[target], "data-cell": variants[target]},
                    )
                    t, bb = _transform(e["origin"], e, boxes[target])
                    shape.set("transform", t)
                    unit_cost = 1 + costs[target]
                    geom = None
                else:
                    # Share contiguous runs of shapes while preserving paint order
                    # when local polygons and reference placements are interleaved.
                    if geom is None:
                        group_id = (
                            "shapes-"
                            + cid
                            + (f"-{geometry_runs}" if geometry_runs else "")
                        )
                        geom = SubElement(self.defs, "g", {"id": group_id})
                        SubElement(cellgroup, "use", {"href": "#" + group_id})
                        geometry_runs += 1
                    shape, bb = _paint(
                        e, self.layers, style or {}, fontstyle or {}, label_size, scale
                    )
                    if all_cells and e["kind"] == "path":
                        self.paths.append((shape, bb))
                    unit_cost = 1
                parent = cellgroup if is_ref else geom
                if repetition is None:
                    cost += unit_cost
                    if cost > max_instances:
                        raise ValueError(f"SVG instance limit exceeded in {name!r}")
                    parent.append(shape)
                    if bb:
                        bounds.extend(((bb[0], bb[1]), (bb[2], bb[3])))
                    continue
                if not is_ref:
                    sid = f"{cid}-shape-{i}"
                    shape.set("id", sid)
                    self.defs.append(shape)
                for dx, dy in _offsets(repetition, (max_instances - cost) // unit_cost):
                    cost += unit_cost
                    if is_ref:
                        use = SubElement(parent, "use", dict(shape.attrib))
                        use.set("transform", f"translate({_numbers((dx, dy))}) " + t)
                    else:
                        SubElement(
                            parent,
                            "use",
                            {"href": "#" + sid, "x": str(dx), "y": str(dy)},
                        )
                    if bb:
                        bounds.extend(
                            ((bb[0] + dx, bb[1] + dy), (bb[2] + dx, bb[3] + dy))
                        )
            costs[name, scale] = cost
            bounds_box = _box(bounds) if bounds else None
            boxes[name, scale] = bounds_box
            if scale == 1:
                self.views[name] = _viewport(bounds_box, pad)
            marker = SubElement(self.defs, "g", {"id": "box-" + cid})
            if bounds_box:
                x0, y0, x1, y1 = bounds_box
                rect = SubElement(
                    marker,
                    "rect",
                    {
                        "x": _num(x0),
                        "y": _num(y0),
                        "width": _num(x1 - x0),
                        "height": _num(y1 - y0),
                        "fill": "none",
                        "stroke": "#99a5af",
                        "stroke-dasharray": "4 3",
                        "vector-effect": "non-scaling-stroke",
                    },
                )
                SubElement(rect, "title").text = _xml_text(name)
        self.svg.set("viewBox", _numbers(self.views[self.cell]))
        self.scene = SubElement(self.svg, "g", {"transform": "scale(1 -1)"})
        SubElement(
            self.scene, "use", {"id": "root-cell", "href": "#" + self.ids[self.cell]}
        )


def to_svg(
    layout,
    cell=None,
    *,
    style=None,
    fontstyle=None,
    background=None,
    pad="5%",
    scaling=1,
    label_size=12,
    max_instances=100_000,
):
    """Return a standalone SVG of cell, defaulting to the first top cell.

    All positions and label_size use database units. scaling sets intrinsic
    pixels per DBU. pad is a DBU margin or a percentage of the longer side.
    style and fontstyle map layer/type pairs to SVG presentation attributes.
    """
    if not isfinite(scaling) or scaling <= 0:
        raise ValueError("scaling must be positive and finite")
    drawing = _Drawing(
        layout,
        cell,
        all_cells=False,
        style=style,
        fontstyle=fontstyle,
        pad=pad,
        label_size=label_size,
        max_instances=max_instances,
    )
    x, y, w, h = drawing.views[drawing.cell]
    drawing.svg.set("width", _num(w * scaling))
    drawing.svg.set("height", _num(h * scaling))
    if background is not None:
        drawing.svg.insert(
            -1,
            Element(
                "rect",
                {
                    "x": _num(x),
                    "y": _num(y),
                    "width": _num(w),
                    "height": _num(h),
                    "fill": background,
                },
            ),
        )
    _static_paint(drawing.svg)
    return tostring(drawing.svg, encoding="unicode")


def _static_paint(root):
    # Static SVG also works with SVG 1.1 renderers without CSS variables.
    root.set("xmlns:xlink", "http://www.w3.org/1999/xlink")
    for node in root.iter():
        if "href" in node.attrib:
            node.set("xlink:href", node.get("href"))
        lid = node.get("class")
        if lid is not None:
            node.attrib.pop("display", None)
            for paint in ("fill", "stroke"):
                if node.get(paint, "").startswith("var(--" + lid):
                    node.set(paint, _COLORS[int(lid[1:]) % len(_COLORS)])


def svg_fragment(
    layout,
    cell,
    *,
    element=None,
    origin=(0, 0),
    angle_deg=0,
    scaling=1,
    style=None,
    fontstyle=None,
    label_size=12,
    max_instances=100_000,
    id_prefix=None,
):
    """Return an embeddable SVG group for a cell or one stored element index.

    The group carries its own definitions, including referenced cells. Its
    origin, rotation (counterclockwise degrees) and uniform scale apply in
    layout coordinates before converting y-up DBU to SVG y-down coordinates.
    Layer/type style and fontstyle maps follow to_svg. Give each fragment a
    unique id_prefix for reproducible IDs; by default IDs are unique per call.
    """
    x, y = origin
    if not all(isfinite(v) for v in (x, y, angle_deg, scaling)) or scaling <= 0:
        raise ValueError("fragment placement must be finite with positive scaling")
    prefix = id_prefix if id_prefix is not None else "lt-" + uuid4().hex
    if (
        not isinstance(prefix, str)
        or fullmatch(r"[a-zA-Z_][a-zA-Z0-9_.-]*", prefix) is None
    ):
        raise ValueError(
            "id_prefix must be a valid identifier beginning with a letter or underscore"
        )
    if element is not None:
        from .hierarchy import extract_elements

        layout = extract_elements(layout, cell, [element])
    drawing = _Drawing(
        layout,
        cell,
        all_cells=False,
        style=style,
        fontstyle=fontstyle,
        pad=0,
        label_size=label_size,
        max_instances=max_instances,
    )
    root = Element(
        "g", {"xmlns": "http://www.w3.org/2000/svg", "data-cell-name": _xml_text(cell)}
    )
    root.append(drawing.defs)
    paint = SubElement(
        root,
        "g",
        {
            "transform": (
                f"scale(1 -1) translate({_numbers((x, y))}) rotate({_num(angle_deg)}) scale({_num(scaling)})"
            )
        },
    )
    SubElement(paint, "use", {"href": "#" + drawing.ids[cell]})
    for node in root.iter():
        if "id" in node.attrib:
            node.set("id", prefix + "-" + node.get("id"))
        if "href" in node.attrib:
            node.set("href", "#" + prefix + "-" + node.get("href")[1:])
        node.attrib.pop("data-cell", None)
    _static_paint(root)
    return tostring(root, encoding="unicode")


def _sidecar(source, suffix, mib):
    limit = mib * 1024 * 1024
    if isinstance(source, bytes):
        data = source
    else:
        if not Path(source).is_file():
            raise ValueError(f"expected a regular .{suffix} file")
        with open(source, "rb") as stream:
            data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f".{suffix} exceeds {mib} MiB")
    return data, hashlib.sha256(data).hexdigest()


def review_markers(layout, lyrdb, *, offset=0, limit=128, lyrdb_sha256=None):
    """Return a page of KLayout marker locations in cell-local integer DBU.

    lyrdb is a regular path or UTF-8 bytes, up to 8 MiB. Offset counts
    locatable items. The source item number is one-based. Use window for
    clipping and bounds for the outward-rounded marker envelope.
    """
    if type(offset) is not int or not 0 <= offset < 2**63:
        raise ValueError("marker offset must be a nonnegative integer below 2**63")
    if type(limit) is not int or not 1 <= limit <= 512:
        raise ValueError("marker limit must be 1..512")
    data, digest = _sidecar(lyrdb, "lyrdb", 8)
    if lyrdb_sha256 is not None and digest != lyrdb_sha256:
        raise ValueError("marker report fingerprint mismatch")
    return json.loads(layout._markers_json(data, offset=offset, limit=limit)) | {"lyrdb_sha256": digest}


def _lyp_bytes(source, expected=None):
    if source is None:
        if expected is not None:
            raise ValueError("lyp_sha256 requires lyp")
        return None, {}
    data, digest = _sidecar(source, "lyp", 4)
    if expected is not None and digest != expected:
        raise ValueError("layer view fingerprint mismatch")
    return data, {"lyp_sha256": digest}


def scan_layers(path, *, budget_bytes=512 * 1024**2):
    """Count stored shape and text records by layer, without retaining geometry.

    Keep cell names and references for validation. The retained-data budget
    excludes decoder buffers, the layer table, and indexes. Repetitions count
    once. Layer numbers and text types share the numeric datatype column.
    """
    from ._native import _scan_layers_json

    if type(budget_bytes) is not int or not 0 < budget_bytes < 2**63:
        raise ValueError("budget_bytes must be a positive integer")
    return json.loads(_scan_layers_json(path, budget_bytes))


def write_layer_view(layout, path=None, *, layers=None, lyp=None, lyp_sha256=None):
    """Resolve a KLayout numeric layer view or save it to a new .lyp file.

    An explicit layer list replaces visibility. Missing PDK layers stay visible.
    The returned dict includes names, colors, flags and match counts.
    """
    from .spatial import pair

    data, hashes = _lyp_bytes(lyp, lyp_sha256)
    if layers is not None:
        layers = [pair(tag) for tag in layers]
    return json.loads(layout._layer_view_json(layers=layers, output=path, lyp=data)) | hashes


def write_svg_clip(layout, path, *, cell, window, layers=None, labels=True,
                   transparent=False, tolerance_dbu=0.25, limit=100_000,
                   lyp=None, lyp_sha256=None):
    """Export a new, layered SVG or pass path=None to preview its report.

    Pass a Layout or a reusable SvgClipIndex snapshot. An optional .lyp file
    supplies colors, names and visibility. Explicit layers override visibility.
    Pass two ordered integer DBU corners in the selected cell. No margins or
    display proxies are added. All requested layers use the same coordinate
    system. The operation fails on empty material and labels or budget overflow.
    """
    from .analysis import _box
    from .spatial import pair

    x0, y0, x1, y1 = _box(window)
    if layers is not None:
        layers = [pair(tag) for tag in layers]
    if type(labels) is not bool or type(transparent) is not bool:
        raise ValueError("labels and transparent must be booleans")
    if type(limit) is not int or not 0 < limit < 2**63:
        raise ValueError("positive limit required")
    from ._native import SvgClipIndex

    if any(type(v) is not int for v in (x0, y0, x1, y1)):
        raise ValueError("SVG requires integer DBU coordinates")
    if type(tolerance_dbu) not in (float, int) or not isfinite(tolerance_dbu) or tolerance_dbu <= 0:
        raise ValueError("expected a positive SVG tolerance")
    data, hashes = _lyp_bytes(lyp, lyp_sha256)
    index = layout if isinstance(layout, SvgClipIndex) else SvgClipIndex(layout)
    return json.loads(index._svg_clip_json(
        cell, ((x0, y0), (x1, y1)), layers=layers, labels=labels, lyp=data,
        transparent=transparent, tolerance_dbu=tolerance_dbu, limit=limit, output=path,
    )) | hashes


def write_svg(layout, path, *, cell=None, **options):
    """Write a UTF-8 drawing to path."""
    Path(path).write_text(to_svg(layout, cell, **options), encoding="utf-8")


_VIEWER_CSS = """
:root {color-scheme:dark;font:15px/1.45 system-ui,sans-serif;color:#ecf2f6;background:#161c20}
* {box-sizing:border-box}
body {margin:0;display:grid;grid-template-columns:minmax(14rem,19rem) 1fr;height:100dvh}
aside {overflow:auto;padding:1rem;border-right:1px solid #41494d}
h1 {font-size:1.2rem;margin:0 0 1rem} h2 {font-size:1rem;margin:1.5rem 0 .5rem}
button,select,input {font:inherit;accent-color:#67d1de}
button,select {padding:.3rem .5rem;background:#283237;color:inherit;border:1px solid #657176;border-radius:4px}
button {cursor:pointer} button[aria-pressed=true] {background:#29606a}
.controls {display:flex;gap:.4rem;flex-wrap:wrap;margin:.6rem 0}
.field {display:grid;grid-template-columns:4rem 1fr;gap:.5rem;margin:.4rem 0;align-items:center}
select {min-width:0} .layer {display:grid;grid-template-columns:1fr 2.2rem 5.6rem;gap:.3rem;margin:.3rem 0;align-items:center}
input[type=color] {width:2rem;height:2rem;padding:0} small {color:#b6c6cb}
main {min-width:0;min-height:0;display:flex;flex-direction:column}
#drawing {width:100%;height:100%;flex:1;min-height:0;touch-action:none;background:#10171b;cursor:grab}
#drawing.crosshair {cursor:crosshair}
output {padding:.5rem 1rem;background:#20282d;font-variant-numeric:tabular-nums}
@media(max-width:650px) {body{grid-template-columns:1fr;grid-template-rows:auto 1fr}aside{max-height:35dvh;border-bottom:1px solid #41494d}.layer{max-width:24rem}}
"""

_VIEWER_SCRIPT = """
const byId = id => document.getElementById(id);
const svg = byId('drawing'), ns = svg.namespaceURI;
const cell = byId('cell'), depth = byId('depth'), root = byId('root-cell');
const line = byId('ruler'), status = byId('status');
const dbu = Number(svg.dataset.dbuMeters), cache = byId('depth-cache');
const point = (x, y) => new DOMPoint(x, y);
const scenePoint = e => point(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM().inverse());
const viewBox = () => ['x','y','width','height'].map(k => svg.viewBox.baseVal[k]);
const setView = v => svg.setAttribute('viewBox', v.join(' '));
const fmt = n => Number(n.toPrecision(7)).toString();
function fit() { setView(cell.selectedOptions[0].dataset.view.split(' ').map(Number)); }
function limited(id, n) {
  const key = id + '-depth-' + n;
  if (byId(key)) return key;
  const group = byId(id).cloneNode(true);
  group.id = key;
  for (const ref of group.querySelectorAll('use[data-cell]')) {
    const child = ref.dataset.cell;
    ref.setAttribute('href', '#' + (n === 0 ? 'box-' + child : limited(child, n - 1)));
  }
  cache.append(group);
  return key;
}
let start = null, drag = null, mode = 'pan';
const selection = byId('zoom-selection');
function resetRuler() { start = null; line.setAttribute('visibility','hidden'); status.textContent = 'Ready'; }
function selectCell() {
  cache.replaceChildren();
  const id = cell.value, n = depth.value;
  root.setAttribute('href','#' + (n === '' ? id : limited(id, Number(n))));
  svg.setAttribute('aria-label',cell.selectedOptions[0].textContent);
  resetRuler();
}
cell.onchange = () => { selectCell(); fit(); };
depth.onchange = selectCell;
byId('fit').onclick = fit;
function zoom(factor, at) {
  const [x,y,w,h] = viewBox();
  at ??= point(x + w/2, y + h/2);
  setView([at.x + (x-at.x)*factor, at.y + (y-at.y)*factor, w*factor, h*factor]);
}
byId('in').onclick = () => zoom(0.8);
byId('out').onclick = () => zoom(1.25);
svg.addEventListener('wheel', e => {
  e.preventDefault(); zoom(Math.exp(Math.sign(e.deltaY) * 0.15),scenePoint(e));
}, {passive:false});
function setMode(next) {
  mode = next; resetRuler();
  byId('measure').setAttribute('aria-pressed',String(mode === 'measure'));
  byId('box-zoom').setAttribute('aria-pressed',String(mode === 'box'));
  svg.classList.toggle('crosshair',mode !== 'pan');
  if (mode === 'measure') status.textContent = 'Select the first point';
  if (mode === 'box') status.textContent = 'Drag a rectangle to zoom';
}
byId('measure').onclick = () => setMode(mode === 'measure' ? 'pan' : 'measure');
byId('box-zoom').onclick = () => setMode(mode === 'box' ? 'pan' : 'box');
function ruler(p) {
  line.setAttribute('x1',start.x); line.setAttribute('y1',start.y);
  line.setAttribute('x2',p.x); line.setAttribute('y2',p.y);
  line.setAttribute('visibility','visible');
  const dx = p.x-start.x, dy = start.y-p.y, distance = Math.hypot(dx,dy);
  status.textContent = fmt(distance) + ' DBU · ' + fmt(distance*dbu*1e6) +
    ' µm · Δx ' + fmt(dx) + ' · Δy ' + fmt(dy);
}
svg.addEventListener('pointerdown',e => {
  if (e.button !== 0) return;
  if (mode === 'measure') {
    const p = scenePoint(e);
    if (start) { ruler(p); start=null; } else { start=p; ruler(p); }
  } else {
    drag = {x:e.clientX,y:e.clientY,box:viewBox(),matrix:svg.getScreenCTM().inverse(),
            select:mode === 'box' || e.shiftKey};
    svg.setPointerCapture(e.pointerId);
  }
});
svg.addEventListener('pointermove',e => {
  if (drag) {
    const a = point(drag.x,drag.y).matrixTransform(drag.matrix);
    const b = point(e.clientX,e.clientY).matrixTransform(drag.matrix);
    if (drag.select) {
      selection.setAttribute('x',Math.min(a.x,b.x)); selection.setAttribute('y',Math.min(a.y,b.y));
      selection.setAttribute('width',Math.abs(b.x-a.x)); selection.setAttribute('height',Math.abs(b.y-a.y));
      selection.setAttribute('visibility','visible');
    } else {
      const [x,y,w,h] = drag.box; setView([x+a.x-b.x,y+a.y-b.y,w,h]);
    }
  } else if (mode === 'measure' && start) ruler(scenePoint(e));
});
function endDrag() { drag=null; selection.setAttribute('visibility','hidden'); }
svg.addEventListener('pointerup',e => {
  if (drag?.select && Math.abs(e.clientX-drag.x) >= 4 && Math.abs(e.clientY-drag.y) >= 4) {
    const a = point(drag.x,drag.y).matrixTransform(drag.matrix), b = scenePoint(e);
    setView([Math.min(a.x,b.x),Math.min(a.y,b.y),Math.abs(a.x-b.x),Math.abs(a.y-b.y)]);
  }
  endDrag();
});
svg.addEventListener('lostpointercapture',endDrag);
svg.addEventListener('pointercancel',endDrag);
// A browser retargets events on SVG use instances to their outermost use.
// Walk their source definitions in reverse paint order to identify a hit.
function inspect(node, p, cellName) {
  const transform = node.transform?.baseVal.consolidate()?.matrix;
  if (transform) p = p.matrixTransform(transform.inverse());
  if (node.tagName === 'use') {
    const id = node.getAttribute('href').slice(1);
    return inspect(byId(id),point(p.x - node.x.baseVal.value, p.y - node.y.baseVal.value),cellName);
  }
  if (node.tagName === 'g') {
    cellName = node.dataset.cellName || cellName;
    for (let i=node.children.length-1; i>=0; --i) {
      const hit = inspect(node.children[i],p,cellName);
      if (hit) return hit;
    }
    return;
  }
  const tag = node.dataset.layer;
  if (!tag || svg.style.getPropertyValue('--'+node.getAttribute('class')+'-display') === 'none') return;
  let hit;
  if (node.tagName === 'text') {
    const b = node.getBBox();
    hit = p.x >= b.x && p.y >= b.y && p.x <= b.x+b.width && p.y <= b.y+b.height;
  } else if (node.tagName === 'polyline') hit = node.isPointInStroke(p);
  else hit = node.isPointInFill(p);
  if (!hit) return;
  const detail = node.points ? ' · '+node.points.numberOfItems+' vertices' :
    node.tagName === 'text' ? ' · '+node.textContent : '';
  return cellName+' · '+node.tagName+' · layer '+tag+detail;
}
svg.addEventListener('dblclick', e => {
  if (mode !== 'pan') return;
  const p = scenePoint(e);
  status.textContent = inspect(root,point(p.x,-p.y),'') || 'No shape at this point';
});
svg.addEventListener('keydown',e => {
  if (e.key === 'Escape') { endDrag(); setMode('pan'); return; }
  if (e.key === '+' || e.key === '=') zoom(0.8);
  else if (e.key === '-') zoom(1.25);
  else if (e.key === 'Home') fit();
  else {
    const shifts = {ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]};
    if (!(e.key in shifts)) return;
    const [x,y,w,h] = viewBox(), [dx,dy] = shifts[e.key];
    setView([x+dx*w/10,y+dy*h/10,w,h]);
  }
  e.preventDefault();
});
for (const row of document.querySelectorAll('.layer')) {
  const layer = row.dataset.layer, [show,color,pattern] = row.querySelectorAll('input, select');
  function update() {
    svg.style.setProperty('--'+layer+'-display',show.checked ? 'inline' : 'none');
    svg.style.setProperty('--'+layer+'-color',color.value);
    const outline = pattern.value === 'outline';
    const fill = pattern.value === 'solid' ? color.value : outline ? 'none' : 'url(#'+layer+'-'+pattern.value.replaceAll(' ','-')+')';
    svg.style.setProperty('--'+layer+'-fill',fill);
    svg.style.setProperty('--'+layer+'-edge',outline ? color.value : 'none');
    svg.style.setProperty('--'+layer+'-wire',outline ? color.value : fill);
    if (outline) svg.style.removeProperty('--'+layer+'-wire-filter');
    else svg.style.setProperty('--'+layer+'-wire-filter','none');
  }
  row.addEventListener('input',update); row.addEventListener('change',update); update();
}
selectCell();
"""


# Numbered presets follow the fill families in gdspy's layout viewer.
_PATTERNS = (
    "dense dots",
    "hatch",
    "back hatch",
    "vertical",
    "horizontal",
    "crosshatch",
    "grid",
    "dots",
    "solid",
    "outline",
)
_LINES = {
    "hatch": "M-2 2L2 -2 M0 8L8 0 M6 10L10 6",
    "back hatch": "M-2 6L2 10 M0 0L8 8 M6 -2L10 2",
    "vertical": "M4 0V8",
    "horizontal": "M0 4H8",
}
_LINES["crosshatch"] = _LINES["hatch"] + " " + _LINES["back hatch"]
_LINES["grid"] = _LINES["vertical"] + " " + _LINES["horizontal"]


def _pattern_tiles(defs, lid, pitch, color):
    for name in _PATTERNS[:8]:
        node = SubElement(
            defs,
            "pattern",
            {
                "id": lid + "-" + name.replace(" ", "-"),
                "patternUnits": "userSpaceOnUse",
                "width": _num(pitch),
                "height": _num(pitch),
                "viewBox": "0 0 8 8",
            },
        )
        ink = f"var(--{lid}-color, {color})"
        if name in _LINES:
            SubElement(node, "path", {"d": _LINES[name], "stroke": ink})
        elif name == "dots":
            SubElement(node, "circle", {"cx": "4", "cy": "4", "r": "1.7", "fill": ink})
        else:
            for y in range(0, 8, 2):
                for x in (1 + y % 4, 5 + y % 4):
                    SubElement(
                        node,
                        "circle",
                        {"cx": str(x), "cy": str(y + 1), "r": ".8", "fill": ink},
                    )


def _viewer_outlines(drawing, pitch):
    for shape in drawing.defs.iter():
        if shape.tag in ("polygon", "circle") and "data-layer" in shape.attrib:
            shape.set("stroke", f"var(--{shape.get('class')}-edge, none)")
            shape.set("vector-effect", "non-scaling-stroke")
    # For a PATH, its fabrication width is already the SVG stroke. Subtract
    # the eroded interior in outline mode to keep both edges and its end caps.
    for i, (path, box) in enumerate(drawing.paths):
        lid = path.get("class")
        fid = f"wire-edge-{i}"
        path.set("stroke", f"var(--{lid}-wire)")
        path.set("filter", f"var(--{lid}-wire-filter, url(#{fid}))")
        x, y, x1, y1 = _grow(box, 1)
        edge = SubElement(
            drawing.defs,
            "filter",
            {
                "id": fid,
                "filterUnits": "userSpaceOnUse",
                "x": _num(x),
                "y": _num(y),
                "width": _num(x1 - x),
                "height": _num(y1 - y),
            },
        )
        SubElement(
            edge,
            "feMorphology",
            {
                "in": "SourceAlpha",
                "operator": "erode",
                "radius": _num(min(pitch / 8, float(path.get("stroke-width")) / 2)),
                "result": "interior",
            },
        )
        SubElement(
            edge,
            "feComposite",
            {"in": "SourceGraphic", "in2": "interior", "operator": "out"},
        )


def write_viewer(
    layout,
    path,
    *,
    cell=None,
    depth=None,
    hidden_layers=(),
    colors=None,
    patterns=None,
    label_size=12,
    max_instances=100_000,
):
    """Write an offline HTML viewer with cell, depth, layer and ruler controls.

    depth=0 draws the selected cell and outlines its direct references. None
    draws the full hierarchy. colors maps layer/type pairs to #rrggbb colors;
    patterns accepts names or gdspy indices 0 through 9. The 'default' key
    supplies a fallback color or pattern. max_instances bounds each cell's
    rendered instance count. The viewer names distances in DBU and micrometres.
    """
    drawing = _Drawing(
        layout,
        cell,
        all_cells=True,
        style=None,
        fontstyle=None,
        pad="5%",
        label_size=label_size,
        max_instances=max_instances,
    )
    if depth is not None and (not isinstance(depth, int) or depth < 0):
        raise ValueError("depth must be a nonnegative integer or None")
    drawing.svg.set("tabindex", "0")
    SubElement(drawing.defs, "g", {"id": "depth-cache"})
    SubElement(
        drawing.svg,
        "line",
        {
            "id": "ruler",
            "stroke": "#ffffff",
            "stroke-width": "2",
            "pointer-events": "none",
            "vector-effect": "non-scaling-stroke",
            "visibility": "hidden",
        },
    )
    SubElement(
        drawing.svg,
        "rect",
        {
            "id": "zoom-selection",
            "fill": "#67d1de",
            "fill-opacity": "0.15",
            "stroke": "#67d1de",
            "stroke-dasharray": "4 2",
            "pointer-events": "none",
            "vector-effect": "non-scaling-stroke",
            "visibility": "hidden",
        },
    )
    options = []
    for name, cid in drawing.ids.items():
        selected = " selected" if name == drawing.cell else ""
        box = _numbers(drawing.views[name])
        options.append(
            f'<option value="{cid}" data-view="{box}"{selected}>{escape(_xml_text(name))}</option>'
        )
    cells = "".join(options)
    # A traversal may descend at most once through each cell in the DAG.
    count = len(drawing.ids)
    depth_options = ['<option value="">All</option>']
    for i in range(count):
        selected = (
            " selected" if depth is not None and i == min(depth, count - 1) else ""
        )
        depth_options.append(f'<option value="{i}"{selected}>{i}</option>')
    layers = []
    hidden_layers = set(hidden_layers)
    span = max(drawing.views[drawing.cell][2:])
    pitch = max(span / 100, 1)
    _viewer_outlines(drawing, pitch)
    colors, patterns = colors or {}, patterns or {}
    for i, (tag, lid) in enumerate(drawing.layers.items()):
        color = colors.get(tag, colors.get("default", _COLORS[i % len(_COLORS)]))
        if (
            len(color) != 7
            or color[0] != "#"
            or any(c not in "0123456789abcdefABCDEF" for c in color[1:])
        ):
            raise ValueError("viewer colors must use #rrggbb")
        pattern = patterns.get(tag, patterns.get("default", "solid"))
        if (
            isinstance(pattern, int)
            and not isinstance(pattern, bool)
            and 0 <= pattern < len(_PATTERNS)
        ):
            pattern = _PATTERNS[pattern]
        if pattern not in _PATTERNS:
            raise ValueError(
                f"viewer pattern must be 0 through 9 or one of {_PATTERNS}"
            )
        _pattern_tiles(drawing.defs, lid, pitch, color)
        pattern_options = "".join(
            f"<option{' selected' if p == pattern else ''}>{p}</option>"
            for p in _PATTERNS
        )
        label = f"{tag[0]}/{tag[1]}"
        checked = "" if tag in hidden_layers else " checked"
        layers.append(
            f'<div class="layer" data-layer="{lid}"><label><input type="checkbox"{checked}> {label}</label>'
            f'<input type="color" aria-label="Color {label}" value="{color}">'
            f'<select aria-label="Pattern {label}">{pattern_options}</select></div>'
        )
    svg = tostring(drawing.svg, encoding="unicode")
    document = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(_xml_text(drawing.cell))} · Layout viewer</title><style>{_VIEWER_CSS}</style></head><body>
<aside><h1>Layout viewer</h1>
<label class="field">Cell <select id="cell" aria-label="Cell">{cells}</select></label>
<label class="field">Depth <select id="depth" aria-label="Depth">{"".join(depth_options)}</select></label>
<div class="controls"><button id="in" aria-label="Zoom in">+</button><button id="out" aria-label="Zoom out">−</button>
<button id="fit">Fit</button><button id="box-zoom" aria-pressed="false">Box zoom</button><button id="measure" aria-pressed="false">Measure</button></div>
<small>Drag to pan. Scroll to zoom or Shift-drag a rectangle. Double-click a shape to inspect it. Measure between two points.</small>
<h2>Layers</h2>{"".join(layers)}</aside>
<main>{svg}<output id="status" aria-live="polite">Ready</output></main>
<script>{_VIEWER_SCRIPT}</script></body></html>"""
    Path(path).write_text(document, encoding="utf-8")
