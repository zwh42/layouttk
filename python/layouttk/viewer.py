"""Standalone SVG drawings and offline HTML layout viewers (coordinates in DBU)."""

from __future__ import annotations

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


def write_svg(layout, path, *, cell=None, **options):
    """Write a UTF-8 drawing to path."""
    Path(path).write_text(to_svg(layout, cell, **options), encoding="utf-8")


# The HTML viewer follows the system appearance. Standalone SVG exports
# keep their own palette and never depend on these HTML controls.
_VIEWER_PALETTE = (
    ("#6D3DE1", "#B498FF"),
    ("#10796F", "#60D5BF"),
    ("#B35524", "#F4A366"),
    ("#3871AF", "#84BCFF"),
    ("#B23E72", "#F994BF"),
    ("#607B2C", "#B5CF77"),
    ("#8E558F", "#D4A6E3"),
    ("#56667C", "#A7BBCF"),
)

_VIEWER_CSS = """
:root {
  color-scheme:light; --canvas:#FFFFFF; --side:#FAF9FC; --ink:#211D2B; --muted:#655F73;
  --line:#ECEAF2; --accent:#6D3DE1; --tint:#EEE8FF; --edge:#DAD6E4; --copper:#B35524;
  --bar:56px; font:14px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",system-ui,sans-serif;
  background:var(--canvas); color:var(--ink); accent-color:var(--accent);
}
:root[data-theme=dark] {
  color-scheme:dark; --canvas:#17141F; --side:#1E1B27; --ink:#F6F4FC; --muted:#BDB6CD;
  --line:#302B3C; --accent:#B498FF; --tint:#392D53; --edge:#494255; --copper:#F4A366;
}
* {box-sizing:border-box}
body {margin:0; display:flex; height:100vh; height:100dvh}
button,select,input {color:inherit; font:inherit; margin:0; cursor:pointer}
button,select {border:1px solid transparent; border-radius:8px; height:32px}
button {display:inline-flex; gap:6px; align-items:center; justify-content:center; background:none}
select {min-width:0; background:var(--canvas); border-color:var(--edge); padding:0 6px}
button:hover {background:var(--line)}
button[aria-pressed=true] {background:var(--tint); color:var(--accent)}
:focus-visible {outline:2px solid var(--accent); outline-offset:2px}
aside {flex:0 0 272px; background:var(--side); border-right:1px solid var(--line); overflow:auto}
h1,header {display:flex; align-items:center; height:var(--bar); border-bottom:1px solid var(--line)}
h1 {gap:9px; margin:0; padding:0 18px; letter-spacing:-.8px; font-size:21px; font-weight:650}
h1 svg {color:var(--accent); width:28px; height:28px}
section {padding:16px; border-bottom:1px solid var(--line)}
.field,.layer {display:grid; align-items:center; gap:8px}
.field {grid-template-columns:48px minmax(0,1fr); color:var(--muted); font-size:13px}
.field + .field {margin-top:10px}
.field select {color:var(--ink)}
h2 {margin:0; font-weight:600; font-size:14px}
.heading {display:flex; align-items:center; gap:6px; margin-bottom:5px}
.heading span {margin-right:auto; color:var(--muted); font-size:13px}
.heading button {color:var(--accent); font-size:13px; font-weight:500; padding:0 5px}
.layer {grid-template-columns:minmax(0,1fr) 28px 102px; min-height:40px; font-variant-numeric:tabular-nums}
.layer label {cursor:pointer; display:flex; align-items:center; gap:8px; min-height:36px; overflow-wrap:anywhere}
.layer select {font-size:13px; text-transform:capitalize; background-color:transparent}
.layer label:has(:not(:checked)) {color:var(--muted)}
input[type=checkbox] {width:16px; height:16px; flex-shrink:0}
input[type=color] {appearance:none; background:none; border:0; padding:4px; width:28px; height:28px}
input[type=color]::-webkit-color-swatch-wrapper {padding:0}
input[type=color]::-webkit-color-swatch {border-radius:5px; border:1px solid #0002}
input[type=color]::-moz-color-swatch {border-radius:5px; border:1px solid #0002}
aside p {margin:16px; color:var(--muted); font-size:13px; line-height:1.6}
main {display:flex; flex:1; min-width:0; flex-direction:column}
header {flex:none; gap:12px; padding:0 14px; font-size:13px; font-weight:500}
header button {height:34px; min-width:34px; padding:0 7px}
header svg {width:18px; height:18px; stroke:currentColor; stroke-width:1.7; stroke-linecap:round;
  stroke-linejoin:round; fill:none}
.tools {display:flex; align-items:center; gap:3px}
.tools + .tools {border-left:1px solid var(--line); padding-left:12px}
.appearance {margin-left:auto}
.appearance label svg {display:none}
button[hidden] {display:none}
#drawing {width:100%; height:100%; flex:1; min-height:0; touch-action:none; cursor:grab; outline-offset:-3px}
#drawing:active {cursor:grabbing}
#drawing.crosshair {cursor:crosshair}
#drawing.grid {
  background-image:linear-gradient(var(--line) 1px,transparent 1px),
    linear-gradient(90deg,var(--line) 1px,transparent 1px);
  background-size:var(--step) var(--step);
}
#drawing [id^=box-] rect {stroke:var(--muted)}
footer {display:flex; gap:20px; align-items:center; padding:8px 16px; min-height:42px;
  border-top:1px solid var(--line); color:var(--muted); font-size:13px; font-variant-numeric:tabular-nums}
#scale {flex:none; white-space:nowrap; font-size:12px; text-align:center; color:var(--ink); line-height:1.2}
#scale::after {content:""; display:block; height:4px; margin-top:2px; border:solid; border-width:0 1px 1px}
#cursor {margin-left:auto; white-space:pre}
output {overflow-wrap:anywhere; max-height:25vh; overflow:auto}
@media(max-width:980px) {
  header {gap:6px; padding:0 8px}
  header span {display:none}
  .tools + .tools {padding-left:6px}
}
@media(max-width:740px) {
  aside {position:absolute; width:min(300px,100%); top:var(--bar); bottom:0; z-index:1;
    box-shadow:8px 10px 24px #1B123415}
  aside h1 {border:none}
  section {padding-top:8px}
  .layer {min-height:44px}
  header button,.field select {height:38px}
  footer {gap:12px; padding:8px}
  #cursor {display:none}
}
@media(max-width:500px) {
  header {gap:2px; padding:0 4px}
  .tools {gap:0}
  .tools + .tools {padding-left:2px}
  .appearance label {position:relative; overflow:hidden; width:34px; height:38px; display:grid; place-items:center}
  .appearance label svg {display:block}
  .appearance label:focus-within {outline:2px solid var(--accent); border-radius:8px}
  #theme {position:absolute; inset:0; width:100%; height:100%; opacity:0}
}
@media(max-width:360px) {
  header button,.appearance label {min-width:30px; width:30px; padding:0}
}
"""

_VIEWER_SCRIPT = """
const byId = id => document.getElementById(id);
const svg = byId('drawing');
const cell = byId('cell'), depth = byId('depth'), root = byId('root-cell');
const line = byId('ruler'), status = byId('status'), cursor = byId('cursor');
const dbu = Number(svg.dataset.dbuMeters), cache = byId('depth-cache');
const point = (x, y) => new DOMPoint(x, y);
const scenePoint = e => point(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM().inverse());
const viewBox = () => ['x','y','width','height'].map(k => svg.viewBox.baseVal[k]);
const fmt = n => Number(n.toPrecision(7)).toString();
const sidebar = byId('sidebar'), toggle = byId('toggle'), grid = byId('grid');
const compact = matchMedia('(max-width:740px)');
function showSidebar(show) {
  sidebar.hidden = !show;
  toggle.setAttribute('aria-expanded',String(show));
}
function adaptLayout() { showSidebar(!compact.matches); }
adaptLayout();
compact.addEventListener('change',adaptLayout);
toggle.onclick = () => {
  showSidebar(sidebar.hidden);
  if (!sidebar.hidden) cell.focus();
};
grid.onclick = () => grid.setAttribute('aria-pressed',String(svg.classList.toggle('grid')));
const labels = byId('labels');
labels.hidden = !svg.querySelector('text');
labels.onclick = () => {
  const show = labels.getAttribute('aria-pressed') !== 'true';
  labels.setAttribute('aria-pressed',String(show));
  svg.style.setProperty('--labels',show ? 'visible' : 'hidden');
};
// Anchor the grid at the layout origin, accounting for SVG letterboxing.
// Below one DBU only the scale bar subdivides further.
function updateScale() {
  const matrix = svg.getScreenCTM(), bounds = svg.getBoundingClientRect();
  if (!matrix || !(matrix.a > 0)) return;
  const target = 100 / matrix.a, power = 10 ** Math.floor(Math.log10(target));
  const step = (target >= 5 * power ? 5 : target >= 2 * power ? 2 : 1) * power;
  const interval = Math.max(1, Math.round(step)) * matrix.a;
  const x = (matrix.e - bounds.left) % interval, y = (matrix.f - bounds.top) % interval;
  svg.style.setProperty('--step',interval+'px');
  svg.style.backgroundPosition = x+'px '+y+'px';
  const scale = byId('scale'), metres = step * dbu;
  scale.style.width = step * matrix.a+'px';
  scale.textContent = metres < 1e-6 ? fmt(metres * 1e9)+' nm' :
    metres < 1e-3 ? fmt(metres * 1e6)+' µm' : fmt(metres * 1e3)+' mm';
}
new ResizeObserver(updateScale).observe(svg);
function setView(v) {
  svg.setAttribute('viewBox', v.join(' '));
  updateScale();
}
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
function resetRuler() {
  start = null;
  line.setAttribute('visibility','hidden');
  status.textContent = mode === 'measure' ? 'Select the first point' :
    mode === 'box' ? 'Drag a rectangle to zoom' : cell.title + ' · ' + fmt(dbu * 1e9) + ' nm / DBU';
}
function selectCell() {
  cache.replaceChildren();
  const id = cell.value, n = depth.value;
  root.setAttribute('href','#' + (n === '' ? id : limited(id, Number(n))));
  const name = cell.selectedOptions[0].textContent;
  cell.title = name;
  svg.setAttribute('aria-label',name);
  svg.querySelector('title').textContent = name;
  document.title = name + ' · layouttk';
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
  endDrag();
  mode = next; resetRuler();
  byId('pan').setAttribute('aria-pressed',String(mode === 'pan'));
  byId('measure').setAttribute('aria-pressed',String(mode === 'measure'));
  byId('box-zoom').setAttribute('aria-pressed',String(mode === 'box'));
  svg.classList.toggle('crosshair',mode !== 'pan');
}
byId('pan').onclick = () => setMode('pan');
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
  if (e.button !== 0 || !e.isPrimary) return;
  if (compact.matches && !sidebar.hidden) {
    showSidebar(false);
    return;
  }
  svg.focus({preventScroll:true});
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
  }
  const p = scenePoint(e);
  if (mode === 'measure' && start) ruler(p);
  cursor.textContent = 'X ' + Math.round(p.x) + '   Y ' + Math.round(-p.y) + ' DBU';
});
svg.onpointerleave = () => { cursor.textContent = ''; };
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
    if (labels.getAttribute('aria-pressed') === 'false') return;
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
document.addEventListener('keydown',e => {
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.key === 'Escape') {
    if (compact.matches && !sidebar.hidden) { showSidebar(false); toggle.focus(); }
    else setMode('pan');
    return;
  }
  if (e.target.matches('input,select')) return;
  if (e.key === 'p') setMode('pan');
  else if (e.key === 'b') setMode('box');
  else if (e.key === 'm') setMode('measure');
  else if (e.key === 'g') grid.click();
  else if (e.key === 'l' && !labels.hidden) labels.click();
  else if (e.key === '+' || e.key === '=') zoom(0.8);
  else if (e.key === '-') zoom(1.25);
  else if (e.key === 'Home' || e.key === 'f') fit();
  else {
    const shifts = {ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]};
    if (!(e.key in shifts)) return;
    const [x,y,w,h] = viewBox(), [dx,dy] = shifts[e.key];
    setView([x+dx*w/10,y+dy*h/10,w,h]);
  }
  e.preventDefault();
});
const theme = byId('theme'), systemDark = matchMedia('(prefers-color-scheme: dark)');
const layers = document.querySelectorAll('.layer');
function changeTheme() {
  const system = systemDark.matches ? 'dark' : 'light';
  const scheme = theme.value === 'system' ? system : theme.value;
  document.documentElement.dataset.theme = scheme;
  for (const row of layers) {
    const color = row.querySelector('input[type=color]');
    if (color.dataset[scheme]) {
      color.value = color.dataset[scheme];
      row.dispatchEvent(new Event('input'));
    }
  }
}
theme.onchange = changeTheme;
systemDark.addEventListener('change',changeTheme);
function showLayers(visible) {
  for (const row of layers) {
    row.querySelector('input[type=checkbox]').checked = visible;
    row.dispatchEvent(new Event('input'));
  }
}
byId('all').onclick = () => showLayers(true);
byId('none').onclick = () => showLayers(false);
for (const row of layers) {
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
  // A manual swatch change, like a Python override, applies in both appearances.
  color.oninput = color.onchange = () => {
    delete color.dataset.light;
    delete color.dataset.dark;
  };
  row.addEventListener('input',update); row.addEventListener('change',update); update();
}
changeTheme();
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
        if shape.tag == "text":
            shape.set("visibility", "var(--labels, visible)")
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
    supplies a fallback color or pattern. Only unspecified colors follow
    system, light or dark appearance. max_instances bounds each cell's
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
    drawing.svg.set("aria-describedby", "help")
    drawing.svg.set("class", "grid")
    SubElement(drawing.defs, "g", {"id": "depth-cache"})
    SubElement(
        drawing.svg,
        "line",
        {
            "id": "ruler",
            "stroke": "var(--copper)",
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
            "fill": "var(--accent)",
            "fill-opacity": "0.15",
            "stroke": "var(--accent)",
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
        light, dark = _VIEWER_PALETTE[i % len(_VIEWER_PALETTE)]
        color = colors.get(tag, colors.get("default", light))
        themed = (
            ""
            if tag in colors or "default" in colors
            else f' data-light="{light}" data-dark="{dark}"'
        )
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
            f'<input type="color" aria-label="Color {label}" value="{color}"{themed}>'
            f'<select aria-label="Pattern {label}">{pattern_options}</select></div>'
        )
    svg = tostring(drawing.svg, encoding="unicode")
    document = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(_xml_text(drawing.cell))} · layouttk</title><style>{_VIEWER_CSS}</style></head><body>
<aside id="sidebar" aria-label="Layout settings">
<h1><svg aria-hidden="true" viewBox="0 0 100 100" fill="currentColor">
  <path d="M6 6H22V48A30 30 0 0 0 52 78H94V94H52A46 46 0 0 1 6 48Z"/>
  <path d="M33 6H49V48A3 3 0 0 0 52 51H94V67H52A19 19 0 0 1 33 48Z"/>
  <circle cx="78" cy="22" r="15"/>
</svg>layouttk</h1>
<section aria-label="Hierarchy">
  <label class="field">Cell <select id="cell" aria-label="Cell">{cells}</select></label>
  <label class="field">Depth <select id="depth" aria-label="Depth">{"".join(depth_options)}</select></label>
</section>
<section aria-labelledby="layers">
  <div class="heading"><h2 id="layers">Layers</h2><span>{len(layers)}</span>
    <button id="all" aria-label="Show all layers">All</button>
    <button id="none" aria-label="Hide all layers">None</button>
  </div>
  {"".join(layers) or "No layers"}
</section>
<p id="help">Drag to pan. Scroll to zoom or Shift-drag a rectangle. Double-click a shape to inspect it.</p>
<p>Use the arrow keys to pan, + and − to zoom, and Home to fit. Press Escape to return to pan.</p>
</aside>
<main>
<header aria-label="Viewer controls">
  <button id="toggle" title="Toggle sidebar" aria-label="Toggle sidebar" aria-controls="sidebar" aria-expanded="true">
    <svg aria-hidden="true" viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="16" rx="3"/><path d="M9 4v16"/></svg>
  </button>
  <div class="tools" role="group" aria-label="Navigation">
    <button id="pan" title="Pan (P)" aria-label="Pan" aria-pressed="true">
      <svg aria-hidden="true" viewBox="0 0 24 24"><path d="M8 13V5a1.5 1.5 0 0 1 3 0v6-8a1.5 1.5 0 0 1 3 0v8-6a1.5 1.5 0 0 1 3 0v7-4a1.5 1.5 0 0 1 3 0v6a7 7 0 0 1-7 7h-1c-3 0-5-2-6-4l-3-5a1.6 1.6 0 0 1 2.5-2z"/></svg>
      <span>Pan</span>
    </button>
    <button id="box-zoom" title="Box zoom (B)" aria-label="Box zoom" aria-pressed="false">
      <svg aria-hidden="true" viewBox="0 0 24 24"><path d="M3 9V4h5m8 0h5v5M3 15v5h5m8 0h5v-5M9 12h6m-3-3v6"/></svg>
      <span>Box zoom</span>
    </button>
    <button id="measure" title="Measure (M)" aria-label="Measure" aria-pressed="false">
      <svg aria-hidden="true" viewBox="0 0 24 24"><path d="M2 16 16 2l6 6L8 22zM6 12l3 3m0-6 2 2m1-5 3 3"/></svg>
      <span>Measure</span>
    </button>
  </div>
  <div class="tools" role="group" aria-label="Zoom">
    <button id="out" aria-label="Zoom out" title="Zoom out (−)">
      <svg aria-hidden="true" viewBox="0 0 24 24"><circle cx="10" cy="10" r="7"/><path d="m15 15 6 6M7 10h6"/></svg>
    </button>
    <button id="in" aria-label="Zoom in" title="Zoom in (+)">
      <svg aria-hidden="true" viewBox="0 0 24 24"><circle cx="10" cy="10" r="7"/><path d="m15 15 6 6M7 10h6m-3-3v6"/></svg>
    </button>
    <button id="fit" aria-label="Fit" title="Fit (F or Home)">
      <svg aria-hidden="true" viewBox="0 0 24 24"><path d="M3 9V4h5m8 0h5v5m0 6v5h-5m-8 0H3v-5"/><rect x="8" y="9" width="8" height="6" rx="1"/></svg>
      <span>Fit</span>
    </button>
  </div>
  <div class="tools appearance" role="group" aria-label="Display">
    <button id="grid" aria-label="Show grid" title="Toggle grid (G)" aria-pressed="true">
      <svg aria-hidden="true" viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="18" rx="3"/><path d="M9 3v18m6-18v18M3 9h18M3 15h18"/></svg>
    </button>
    <button id="labels" aria-label="Show labels" title="Toggle labels (L)" aria-pressed="true">
      <svg aria-hidden="true" viewBox="0 0 24 24"><path d="M5 8V5h14v3M12 5v14m-4 0h8"/></svg>
    </button>
    <label title="Appearance">
      <svg aria-hidden="true" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 0 0 18z" fill="currentColor"/></svg>
      <select id="theme" aria-label="Appearance">
        <option value="system">System</option><option value="light">Light</option><option value="dark">Dark</option>
      </select>
    </label>
  </div>
</header>
{svg}
<footer><div id="scale"></div><output id="status" aria-live="polite"></output><span id="cursor"></span></footer>
</main>
<script>{_VIEWER_SCRIPT}</script></body></html>"""
    Path(path).write_text(document, encoding="utf-8")
