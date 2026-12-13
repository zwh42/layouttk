"""Native GTK/Cairo presentation of placed outlines supplied by the Rust index."""

import math
from typing import NamedTuple, Tuple

import cairo


PALETTE = [
    tuple(v / 255 for v in bytes.fromhex(s))
    for s in ("54D6EF", "AC91FF", "FFCA66", "55DEAB", "FF8678", "88A7FF", "E084D6")
]
MIN, MAX = -(2**63), 2**63 - 1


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
