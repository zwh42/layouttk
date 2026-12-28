"""Native GTK/Cairo presentation of placed outlines supplied by the Rust index."""

import math
import re
from typing import NamedTuple, Tuple

import cairo


PALETTE = [
    tuple(v / 255 for v in bytes.fromhex(s))
    for s in ("55D9F6", "B199FF", "FFCB70", "59E2AC", "FF8789", "81A6FF",
              "82A0BE", "E2F29D", "DE97E9", "72D0C0", "FEA07A", "95C1FF")
]
MIN, MAX = -(2**63), 2**63 - 1


def parse_area(text):
    """Exact local DBU from a CLI --window option or an SVG data-window-dbu."""
    if len(text.encode("utf-8")) > 512:
        return None
    text = text.strip().replace("，", ",")
    if text.startswith("--window="):
        text = text[9:]
    parts = text.split(",") if "," in text else text.split()
    if len(parts) != 4 or any(not re.fullmatch("[+-]?[0-9]+", p.strip()) for p in parts):
        return None
    box = list(map(int, parts))
    if not all(MIN <= n <= MAX for n in box) or box[0] >= box[2] or box[1] >= box[3]:
        return None
    return box


class LayerFilter:
    """Filter sidebar rows without changing the complete visibility set."""

    def __init__(self, text):
        words = text.replace("，", " ").replace(",", " ").split()
        self.numeric = {w for w in words if all(c in "0123456789/" for c in w)}
        self.names = [w.lower() for w in words if w not in self.numeric]
        self.active = bool(words)

    def matches(self, pair, name):
        if not self.active:
            return True
        number = str(pair[0])
        if self.numeric.intersection((number, number + "/", "{}/{}".format(*pair))):
            return True
        return bool(name) and any(w in name.lower() for w in self.names)


def layer_rgb(layer, index):
    if layer.get("color"):
        return tuple(v / 255 for v in bytes.fromhex(layer["color"][1:]))
    return PALETTE[index % len(PALETTE)]


def draw_swatch(ctx, width, height, rgb, visible):
    """An empty outline keeps the layer color identifiable while hidden."""
    ctx.set_source_rgb(*rgb)
    ctx.rectangle(1, 1, width - 2, height - 2)
    if visible:
        ctx.fill_preserve()
        ctx.set_source_rgba(0, 0, 0, 0.2)
    ctx.set_line_width(1.5)
    ctx.stroke()

def distance(dbu, nm):
    value = dbu * nm
    if value < 1000:
        return f"{value:.5g} nm"
    return f"{value / 1000:.6g} µm"


class Camera(NamedTuple):
    """Keep the origin integral, subtracting it before converting to screen pixels."""

    width: int
    height: int
    center: Tuple[int, int] = (0, 0)
    scale: float = 1.0  # DBU per logical pixel
    fraction: Tuple[float, float] = (0.0, 0.0)

    def fit(self, rect):
        left, bottom, right, top = rect or (-100, -100, 100, 100)
        zoom = max((right - left) / self.width, (top - bottom) / self.height) * 1.15
        center = (left + right) // 2, (top + bottom) // 2
        return Camera(self.width, self.height, center, max(0.02, zoom))

    def screen(self, x, y):
        return (
            self.width / 2 + (x - self.center[0] - self.fraction[0]) / self.scale,
            self.height / 2 - (y - self.center[1] - self.fraction[1]) / self.scale,
        )

    def world(self, x, y):
        return (
            self.center[0] + round((x - self.width / 2) * self.scale + self.fraction[0]),
            self.center[1] + round((self.height / 2 - y) * self.scale + self.fraction[1]),
        )

    def clip_window(self, a, b):
        """Screen rectangle to outward-rounded cell DBU, including reversed drags."""
        x0, x1 = max(0, min(a[0], b[0])), min(self.width, max(a[0], b[0]))
        y0, y1 = max(0, min(a[1], b[1])), min(self.height, max(a[1], b[1]))
        if x1 - x0 < 3 or y1 - y0 < 3:
            return None

        def edge(axis, pixels, extent, rounding):
            # Remove only round-off on grid lines, independently of the i64
            # origin. Python 3.6 on EL8 does not have math.ulp.
            value = pixels * self.scale + self.fraction[axis]
            magnitude = max(1., abs(self.fraction[axis]), extent * self.scale)
            limit = min(1e-7, 4 * 2.**-52 * magnitude)
            integer = round(value)
            offset = integer if abs(value - integer) <= limit else rounding(value)
            return max(MIN, min(MAX, self.center[axis] + offset))

        def corner(x, y, rounding):
            return [edge(0, x - self.width / 2, self.width, rounding),
                    edge(1, self.height / 2 - y, self.height, rounding)]

        bounds = corner(x0, y1, math.floor) + corner(x1, y0, math.ceil)
        return bounds if bounds[0] < bounds[2] and bounds[1] < bounds[3] else None

    def moved(self, dx, dy, scale=None):
        cx, cy = self.center
        dx += self.fraction[0]
        dy += self.fraction[1]
        center = (min(MAX, max(MIN, cx + round(dx))), min(MAX, max(MIN, cy + round(dy))))
        return Camera(
            self.width, self.height, center, scale or self.scale, (dx - round(dx), dy - round(dy))
        )

    def zoom(self, factor, anchor):
        x, y = anchor
        scale = min((MAX - MIN) / max(self.width, self.height), max(0.02, self.scale * factor))
        delta = self.scale - scale
        return self.moved((x - self.width / 2) * delta, (self.height / 2 - y) * delta, scale)

    @property
    def window(self):
        x, y = self.center
        dx = math.ceil(self.width * self.scale / 2 + abs(self.fraction[0]))
        dy = math.ceil(self.height * self.scale / 2 + abs(self.fraction[1]))
        return [max(MIN, x - dx), max(MIN, y - dy), min(MAX, x + dx), min(MAX, y + dy)]


def outline(ctx, camera, item):
    pts = item["points"]
    if item["kind"] == "text":
        x, y = camera.screen(*pts[0])
        ctx.rectangle(x - 3, y - 3, 6, 6)
    else:
        point = camera.screen
        ctx.move_to(*point(*pts[0]))
        for p in pts[1:]:
            ctx.line_to(*point(*p))
        ctx.close_path()


def draw_items(ctx, camera, items, colors):
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.set_line_width(1)
    ctx.set_font_size(12)
    occupied = set()
    for item in items:
        rgb = colors.get(tuple(item["layer"]), PALETTE[0])
        outline(ctx, camera, item)
        if item["kind"] == "proxy":
            ctx.set_dash([4, 4])
            ctx.set_source_rgba(*rgb, 0.8)
            ctx.stroke()
            ctx.set_dash([])
        elif item["kind"] == "text":
            # Retain every selectable anchor. Only place glyphs in free space.
            ctx.new_path()
            x, y = camera.screen(*item["points"][0])
            ctx.set_source_rgb(*rgb)
            ctx.arc(x, y, 1.75, 0, math.tau)
            ctx.fill()
            label = item["text"].replace("\x00", "�")
            if len(label) > 24:
                label = label[:23] + "…"
            width = ctx.text_extents(label)[2]
            slots = {
                (u, v)
                for u in range(int(x // 20), int((x + width + 12) // 20) + 1)
                for v in range(int((y - 22) // 18), int((y - 4) // 18) + 1)
            }
            if occupied.isdisjoint(slots) and x + width + 10 < camera.width:
                occupied.update(slots)
                ctx.set_source_rgba(0.059, 0.09, 0.141, 0.9)
                ctx.rectangle(x + 2, y - 20, width + 7, 17)
                ctx.fill()
                ctx.set_source_rgb(*rgb)
                ctx.move_to(x + 5, y - 7)
                ctx.show_text(label)
        else:
            left, bottom, right, top = ctx.path_extents()
            coverage = (right - left) * (top - bottom) / (camera.width * camera.height)
            ctx.set_source_rgba(*rgb, 0.10 if coverage > 0.2 else 0.45)
            ctx.fill_preserve()
            ctx.set_source_rgba(*rgb, 0.94)
            ctx.stroke()


def draw_grid(ctx, view, nm):
    # Keep between 40 and 100 px between major ticks at ordinary zoom levels.
    nominal = view.scale * 40
    base = 10 ** math.floor(math.log10(nominal))
    interval = max(1, next(base * n for n in (1, 2, 5, 10) if base * n >= nominal))
    step = interval / view.scale
    left = (view.width / 2 - (view.center[0] % interval + view.fraction[0]) / view.scale) % step
    top = (view.height / 2 + (view.center[1] % interval + view.fraction[1]) / view.scale) % step
    ctx.set_source_rgb(0.059, 0.09, 0.141)
    ctx.paint()
    ctx.set_source_rgba(0.64, 0.80, 0.97, 0.12)
    ctx.set_line_width(1)
    while left < view.width:
        ctx.move_to(math.floor(left) + 0.5, 0)
        ctx.rel_line_to(0, view.height)
        left += step
    while top < view.height:
        ctx.move_to(0, math.floor(top) + 0.5)
        ctx.rel_line_to(view.width, 0)
        top += step
    ctx.stroke()
    ctx.set_source_rgba(0.85, 0.93, 1, 0.9)
    ctx.set_line_width(1.5)
    ctx.move_to(20, view.height - 23)
    ctx.rel_line_to(0, 4)
    ctx.rel_line_to(step, 0)
    ctx.rel_line_to(0, -4)
    ctx.stroke()
    ctx.set_font_size(12)
    ctx.move_to(20, view.height - 29)
    ctx.show_text(distance(interval, nm))

def draw_clip(ctx, view, window, nm):
    if not window:
        return
    x0, y0, x1, y1 = window
    left, bottom = view.screen(x0, y0)
    right, top = view.screen(x1, y1)
    ctx.save()
    ctx.rectangle(0, 0, view.width, view.height)
    ctx.rectangle(left, top, right - left, bottom - top)
    ctx.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
    ctx.set_source_rgba(0, 0, 0, 0.43)
    ctx.fill()
    ctx.rectangle(left, top, right - left, bottom - top)
    ctx.set_dash([6, 3])
    ctx.set_line_width(1.5)
    ctx.set_source_rgb(1, 1, 1)
    ctx.stroke()
    ctx.set_font_size(13)
    label = "{} × {}  ·  SVG".format(distance(x1 - x0, nm), distance(y1 - y0, nm))
    width = ctx.text_extents(label)[2] + 12
    x, y = max(0, min(left, view.width - width)), max(0, top - 24)
    ctx.set_source_rgb(0.046, 0.078, 0.124)
    ctx.rectangle(x, y, width, 22)
    ctx.fill()
    ctx.set_source_rgb(1, 1, 1)
    ctx.move_to(x + 6, y + 16)
    ctx.show_text(label)
    ctx.restore()
