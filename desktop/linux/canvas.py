"""Native GTK/Cairo presentation of placed outlines supplied by the Rust index."""

import math
from dataclasses import dataclass

import cairo
from gi.repository import Gdk, Gtk


def rgb(hex_value):
    return tuple(channel / 255 for channel in bytes.fromhex(hex_value))


@dataclass(frozen=True)
class Palette:
    background: tuple
    grid: tuple
    accent: tuple
    ink: tuple
    fill: float
    layers: tuple

    def layer(self, index):
        return self.layers[index % len(self.layers)]


DARK = Palette(
    rgb("0F1724"),
    rgb("263449"),
    rgb("FFD166"),
    rgb("FFFFFF"),
    0.45,
    tuple(map(rgb, ("54D6EF", "AC91FF", "FFCA66", "55DEAB", "FF8678", "88A7FF", "E084D6"))),
)
LIGHT = Palette(
    rgb("F7F9FC"),
    rgb("DDE4EF"),
    rgb("874400"),
    rgb("10203B"),
    0.32,
    tuple(map(rgb, ("1551B8", "7136AC", "925700", "006B61", "B33449", "3756A3", "963781"))),
)
MIN, MAX = -(2**63), 2**63 - 1


def distance(dbu, nm):
    value = dbu * nm
    if value < 1000:
        return f"{value:.5g} nm"
    return f"{value / 1000:.6g} µm"


@dataclass(frozen=True)
class Camera:
    """Keep the origin integral, subtracting it before converting to screen pixels."""

    width: int
    height: int
    center: tuple[int, int] = (0, 0)
    scale: float = 1.0  # DBU per logical pixel
    fraction: tuple[float, float] = (0.0, 0.0)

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


def draw_items(ctx, camera, items, colors, palette):
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.set_line_width(1)
    ctx.set_font_size(12)
    occupied = set()
    for item in items:
        rgb = colors.get(tuple(item["layer"]), palette.layers[0])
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
            width = ctx.text_extents(label).width
            slots = {
                (u, v)
                for u in range(int(x // 20), int((x + width + 12) // 20) + 1)
                for v in range(int((y - 22) // 18), int((y - 4) // 18) + 1)
            }
            if occupied.isdisjoint(slots) and x + width + 10 < camera.width:
                occupied.update(slots)
                ctx.set_source_rgba(*palette.background, 0.95)
                ctx.rectangle(x + 2, y - 20, width + 7, 17)
                ctx.fill()
                ctx.set_source_rgb(*rgb)
                ctx.move_to(x + 5, y - 7)
                ctx.show_text(label)
        else:
            left, bottom, right, top = ctx.path_extents()
            coverage = (right - left) * (top - bottom) / (camera.width * camera.height)
            ctx.set_source_rgba(*rgb, 0.10 if coverage > 0.2 else palette.fill)
            ctx.fill_preserve()
            ctx.set_source_rgba(*rgb, 0.94)
            ctx.stroke()


def draw_grid(ctx, view, nm, palette):
    # Keep between 40 and 100 px between major ticks at ordinary zoom levels.
    nominal = view.scale * 40
    base = 10 ** math.floor(math.log10(nominal))
    interval = max(1, next(base * n for n in (1, 2, 5, 10) if base * n >= nominal))
    step = interval / view.scale
    left = (view.width / 2 - (view.center[0] % interval + view.fraction[0]) / view.scale) % step
    top = (view.height / 2 + (view.center[1] % interval + view.fraction[1]) / view.scale) % step
    ctx.set_source_rgb(*palette.background)
    ctx.paint()
    ctx.set_source_rgb(*palette.grid)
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
    ctx.set_source_rgba(*palette.ink, 0.90)
    ctx.set_line_width(1.5)
    ctx.move_to(20, view.height - 23)
    ctx.rel_line_to(0, 4)
    ctx.rel_line_to(step, 0)
    ctx.rel_line_to(0, -4)
    ctx.stroke()
    ctx.set_font_size(12)
    ctx.move_to(20, view.height - 29)
    ctx.show_text(distance(interval, nm))


class Canvas(Gtk.DrawingArea):
    def __init__(self, refresh, details, cursor):
        super().__init__(hexpand=True, vexpand=True, focusable=True)
        self.refresh, self.details, self.cursor = refresh, details, cursor
        self.view = Camera(1, 1)
        self.nm = 1
        self.colors = {}
        self.palette = DARK
        self.scene = None
        self.items = []
        self.bounds = None
        self.measure = False
        self.start = self.end = self.pointer = self.selected = None
        self.fitted = True
        self.connect("resize", self._resize)
        self.set_draw_func(self._draw)
        self.update_property([Gtk.AccessibleProperty.LABEL], ["Layout viewport"])

        motion = Gtk.EventControllerMotion.new()
        motion.connect("motion", self._motion)
        motion.connect("leave", self._leave)
        self.add_controller(motion)
        drag = Gtk.GestureDrag.new()
        drag.connect("drag-begin", self._begin)
        drag.connect("drag-update", self._update)
        drag.connect("drag-end", self._end)
        self.add_controller(drag)
        wheel = Gtk.EventControllerScroll.new(Gtk.EventControllerScrollFlags.VERTICAL)
        wheel.connect("scroll", self._wheel)
        self.add_controller(wheel)
        keys = Gtk.EventControllerKey.new()
        keys.connect("key-pressed", self._key)
        self.add_controller(keys)

    def clear(self):
        self.end = self.start = self.selected = None
        self.details("Click two points to measure" if self.measure else "")
        self.queue_draw()

    def clear_scene(self):
        self.scene = None
        self.items = []
        self.clear()

    def _resize(self, widget, width, height):
        if width > 0 and height > 0:
            old = self.view
            self.view = Camera(width, height, old.center, old.scale, old.fraction)
            if self.fitted:
                self.fit()
            else:
                self.refresh()

    def fit(self):
        self.fitted = True
        self.view = self.view.fit(self.bounds)
        self.refresh()

    def move(self, camera):
        self.fitted = False
        self.view = camera
        self.queue_draw()
        self.refresh()

    def zoom(self, factor, anchor=None):
        self.move(self.view.zoom(factor, anchor or (self.view.width / 2, self.view.height / 2)))

    def _motion(self, controller, x, y):
        self.pointer = x, y
        wx, wy = self.view.world(x, y)
        self.cursor(f"{wx:,}   {wy:,}  DBU")
        if self.start and not self.end:
            self.queue_draw()

    def _leave(self, controller):
        self.pointer = None
        self.cursor("")
        self.queue_draw()

    def _begin(self, drag, x, y):
        self.grab_focus()
        self.origin = self.view
        self.press = x, y
        self.dragging = False

    def _update(self, drag, dx, dy):
        if self.dragging or math.hypot(dx, dy) >= 3:
            self.dragging = True
            self.set_cursor_from_name("grabbing")
            self.move(self.origin.moved(-dx * self.origin.scale, dy * self.origin.scale))

    def _end(self, drag, dx, dy):
        if self.dragging:
            self._update(drag, dx, dy)
        else:
            self.click(*self.press)
        self.set_cursor_from_name("crosshair" if self.measure else "default")

    def _wheel(self, controller, dx, dy):
        self.zoom(math.exp(max(-1.5, min(1.5, dy * 0.23))), self.pointer)
        return True

    def _key(self, controller, key, keycode, modifiers):
        steps = {
            Gdk.KEY_Left: (-1, 0),
            Gdk.KEY_Right: (1, 0),
            Gdk.KEY_Up: (0, 1),
            Gdk.KEY_Down: (0, -1),
        }
        if key in steps:
            x, y = steps[key]
            self.move(self.view.moved(x * 64 * self.view.scale, y * 64 * self.view.scale))
        elif key == Gdk.KEY_Escape:
            self.clear()
        else:
            return False
        return True

    def click(self, x, y):
        if self.measure:
            p = self.view.world(x, y)
            if not self.start or self.end:
                self.start, self.end = p, None
                self.details(f"From {p} DBU   ·   Choose an endpoint")
            else:
                self.end = p
                dx, dy = p[0] - self.start[0], p[1] - self.start[1]
                self.details(
                    f"{distance(math.hypot(dx, dy), self.nm)}   ·   Δx {dx:,}   Δy {dy:,} DBU"
                )
        else:
            self.clear()
            ctx = cairo.Context(cairo.ImageSurface(cairo.FORMAT_A8, 1, 1))
            ctx.set_line_width(6)
            for item in reversed(self.items):
                outline(ctx, self.view, item)
                if ctx.in_fill(x, y) or ctx.in_stroke(x, y):
                    self.selected = item
                    n, d = item["layer"]
                    kind = item["kind"].title()
                    label = "  " + item["text"].replace("\x00", "�") if item["text"] else ""
                    self.details(
                        f"{kind}{label}   ·   {n}/{d}   ·   {item['path']}   ·   "
                        f"{item['cell']} #{item['element']}   ·   Local {item['local_bounds']} DBU"
                    )
                    break
                ctx.new_path()
        self.queue_draw()

    def display(self, items):
        # Match both painter's order and picking order to the top-down layer list.
        self.items = sorted(
            items,
            key=lambda item: (
                item["kind"] != "text",
                item["layer"] if item["kind"] != "text" else [],
            ),
            reverse=True,
        )
        # Reproject this image during gestures while the next Rust window is pending.
        ratio = self.get_scale_factor()
        w, h = self.view.width * ratio, self.view.height * ratio
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        surface.set_device_scale(ratio, ratio)
        draw_items(cairo.Context(surface), self.view, self.items, self.colors, self.palette)
        self.scene = self.view, surface
        self.queue_draw()

    def _draw(self, area, ctx, width, height):
        draw_grid(ctx, self.view, self.nm, self.palette)
        if self.scene:
            old, image = self.scene
            x, y = self.view.screen(*old.center)
            x += old.fraction[0] / self.view.scale
            y -= old.fraction[1] / self.view.scale
            factor = old.scale / self.view.scale
            ctx.save()
            ctx.translate(x, y)
            ctx.scale(factor, factor)
            ctx.set_source_surface(image, -old.width / 2, -old.height / 2)
            ctx.paint()
            ctx.restore()
        if self.selected:
            outline(ctx, self.view, self.selected)
            ctx.set_source_rgba(*self.palette.ink, 0.18)
            ctx.fill_preserve()
            ctx.set_source_rgb(*self.palette.ink)
            ctx.set_line_width(2)
            ctx.stroke()
        if self.start:
            world = self.end or (self.view.world(*self.pointer) if self.pointer else self.start)
            a, b = self.view.screen(*self.start), self.view.screen(*world)
            ctx.set_source_rgb(*self.palette.accent)
            ctx.move_to(*a)
            ctx.line_to(*b)
            ctx.set_line_width(2)
            ctx.stroke()
            for point in (a, b):
                ctx.arc(*point, 4, 0, math.tau)
                ctx.fill()
            text = distance(math.hypot(world[0] - self.start[0], world[1] - self.start[1]), self.nm)
            ctx.set_font_size(13)
            span = ctx.text_extents(text).x_advance
            x = max(8, min(width - span - 8, (a[0] + b[0]) / 2 + 8))
            y = max(19, min(height - 8, (a[1] + b[1]) / 2 - 10))
            ctx.set_source_rgb(*self.palette.accent)
            ctx.rectangle(x - 5, y - 15, span + 10, 20)
            ctx.fill()
            ctx.set_source_rgb(*self.palette.background)
            ctx.move_to(x, y)
            ctx.show_text(text)
