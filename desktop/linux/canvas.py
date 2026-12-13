"""GTK/Cairo viewport, selection and grid-snapped drawing in integer DBU."""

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
    rgb("17141F"),
    rgb("302B3C"),
    rgb("F2AC78"),
    rgb("F6F4FC"),
    0.42,
    tuple(map(rgb, ("B498FF", "64CCBF", "E9B777", "8BAEFF", "F394AD", "C3CC83", "CC9DCD"))),
)
LIGHT = Palette(
    rgb("FFFFFF"),
    rgb("ECEAF2"),
    rgb("994717"),
    rgb("211D2B"),
    0.28,
    tuple(map(rgb, ("6D3DE1", "00786E", "925700", "315FA8", "B02F5D", "5A7025", "8E4D91"))),
)
SELECTION_LIMIT = 4096
SELECT_TOOLS = ("inspect", "marquee")
DRAW_TOOLS = ("rectangle", "polygon", "path")
HINTS = {
    "inspect": "Select an object   ·   Shift-click to add or remove   ·   Drag empty space to pan",
    "marquee": "Drag around editable shapes   ·   Shift adds to the selection   ·   Esc cancels",
    "pan": "Drag to pan   ·   Scroll to zoom",
    "measure": "Click two points to measure",
    "rectangle": "Drag a rectangle or click opposite corners   ·   Esc cancels",
    "polygon": "Click vertices   ·   Double-click or press Enter to finish   ·   Esc cancels",
    "path": "Click points   ·   Double-click or press Enter to finish   ·   Esc cancels",
}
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
        if rect is None:
            return Camera(self.width, self.height, scale=10000 / min(self.width, self.height))
        left, bottom, right, top = rect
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


def draw_items(ctx, camera, items, colors, palette, labels=True, expand=False):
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
            if not labels:
                continue
            label = item["text"].replace("\x00", "�")
            if not expand and len(label) > 24:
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


def draw_grid(ctx, view, nm, palette, grid=1):
    # Show only major lines when the snap lattice is too dense. Keep the
    # scale bar legible even when a single snap interval spans the viewport.
    def interval(unit):
        nominal = max(1, view.scale * 40 / unit)
        base = 10 ** math.floor(math.log10(nominal))
        return unit * next(base * n for n in (1, 2, 5, 10) if base * n >= nominal)

    spacing = interval(grid)
    step = spacing / view.scale

    def offset(axis, size, sign):
        # Reduce the integral center first to preserve low bits far from (0, 0).
        half = spacing // 2
        value = (sign * view.center[axis] + half) % spacing - half
        return (size / 2 + (value + sign * view.fraction[axis]) / view.scale) % step

    left = offset(0, view.width, -1)
    top = offset(1, view.height, 1)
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
    scale_bar = spacing if step < view.width / 3 else interval(1)
    ctx.set_source_rgba(*palette.ink, 0.90)
    ctx.set_line_width(1.5)
    ctx.move_to(20, view.height - 23)
    ctx.rel_line_to(0, 4)
    ctx.rel_line_to(scale_bar / view.scale, 0)
    ctx.rel_line_to(0, -4)
    ctx.stroke()
    ctx.set_font_size(12)
    ctx.move_to(20, view.height - 29)
    ctx.show_text(distance(scale_bar, nm))


class Canvas(Gtk.DrawingArea):
    def __init__(self, refresh, details, cursor, draw=None, translate=None):
        super().__init__(hexpand=True, vexpand=True, focusable=True)
        self.refresh, self.details, self.cursor = refresh, details, cursor
        self.view = Camera(1, 1)
        self.nm = 1
        self.colors = {}
        self.palette = DARK
        self.scene = None
        self.items = []
        self.bounds = None
        self.submit = draw
        self.translate = translate
        self.drag_delta = None
        self.tool = "inspect"
        self.expand_labels = False
        self.measure = False
        self.step = 1
        self.path_width = 100
        self.draw_color = None
        self.draft = []
        self.selection = []
        self.truncated = False
        self.marker = self.marquee_end = None
        self.press = None
        self.press_count = 0
        self.start = self.end = self.pointer = None
        self.fitted = True
        self.connect("resize", self._resize)
        self.set_draw_func(self._draw)
        self.update_property([Gtk.AccessibleProperty.LABEL], ["Layout viewport"])

        motion = Gtk.EventControllerMotion.new()
        motion.connect("motion", self._motion)
        motion.connect("leave", self._leave)
        self.add_controller(motion)
        # GestureClick provides GTK's native multi-click timing. Group it
        # with the primary drag gesture so the release only commits once.
        taps = Gtk.GestureClick.new()
        taps.connect("pressed", self._pressed)
        self.add_controller(taps)
        for button in (Gdk.BUTTON_PRIMARY, Gdk.BUTTON_MIDDLE):
            drag = Gtk.GestureDrag.new()
            drag.set_button(button)
            drag.connect("drag-begin", self._begin)
            drag.connect("drag-update", self._update)
            drag.connect("drag-end", self._end)
            self.add_controller(drag)
            if button == Gdk.BUTTON_PRIMARY:
                drag.group(taps)
        wheel = Gtk.EventControllerScroll.new(Gtk.EventControllerScrollFlags.VERTICAL)
        wheel.connect("scroll", self._wheel)
        self.add_controller(wheel)
        keys = Gtk.EventControllerKey.new()
        keys.connect("key-pressed", self._key)
        self.add_controller(keys)

    @property
    def selected(self):
        return self.selection[0] if self.selection else None

    @property
    def secondary(self):
        return self.selection[1] if len(self.selection) > 1 else None

    def set_tool(self, name):
        # Box-select, then switch to Inspect to move the same objects.
        retain = self.tool in SELECT_TOOLS and name in SELECT_TOOLS
        self.tool = name
        self.measure = name == "measure"
        self.clear(keep_selection=retain)
        self.grab_focus()

    def clear(self, keep_selection=False):
        self.drag_delta = self.marquee_end = self.marker = None
        self.end = self.start = self.press = None
        self.draft.clear()
        if not keep_selection:
            self.selection.clear()
        self._selection_changed()
        self._cursor_shape()
        self.queue_draw()

    def _cursor_shape(self):
        name = {"inspect": "default", "pan": "grab"}.get(self.tool, "crosshair")
        self.set_cursor_from_name("crosshair" if self.measure else name)

    def clear_scene(self):
        self.truncated = False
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

    def _snap(self, offset, center=0):
        # Round to the lattice just once. Rounding to a whole DBU first
        # would shift an even grid's midpoint when zoomed in. Keep the
        # absolute center integral, including at coordinates beyond 2**53.
        whole = math.floor(offset)
        low, remainder = divmod(center + whole, self.step)
        delta = (2 * remainder - self.step) + 2 * (offset - whole)
        if delta > 0 or (delta == 0 and low >= 0):
            low += 1
        return max(-(-MIN // self.step), min(MAX // self.step, low)) * self.step

    def snapped(self, x, y):
        def snap(axis, pixels):
            offset = pixels * self.view.scale + self.view.fraction[axis]
            return self._snap(offset, self.view.center[axis])

        return snap(0, x - self.view.width / 2), snap(1, self.view.height / 2 - y)

    def _motion(self, controller, x, y):
        self.pointer = x, y
        drawing = self.tool in DRAW_TOOLS
        wx, wy = self.snapped(x, y) if drawing else self.view.world(x, y)
        self.cursor(f"{wx:,}   {wy:,}  DBU")
        if drawing or (self.start and not self.end):
            self.queue_draw()

    def _leave(self, controller):
        self.pointer = None
        self.cursor("")
        self.queue_draw()

    def _pressed(self, gesture, count, x, y):
        self.press_count = count

    def _begin(self, drag, x, y):
        self.grab_focus()
        self.origin = self.view
        self.press = x, y
        self.dragging = False
        self.middle = drag.get_button() == Gdk.BUTTON_MIDDLE
        self.extend = bool(drag.get_current_event_state() & Gdk.ModifierType.SHIFT_MASK)
        self.drag_delta = self.marquee_end = None
        if (
            not self.middle
            and not self.extend
            and self.tool == "inspect"
            and self.selection
            and self.translate
            and all(item.get("editable") for item in self.selection)
            and self._hit(x, y, self.selection)
        ):
            self.drag_delta = (0, 0)

    def _update(self, drag, dx, dy):
        if self.press is None or (not self.dragging and math.hypot(dx, dy) < 3):
            return
        self.dragging = True
        if self.drag_delta is not None:
            self.set_cursor_from_name("move")
            self.drag_delta = (
                self._snap(dx * self.origin.scale),
                self._snap(-dy * self.origin.scale),
            )
            self.queue_draw()
        elif not self.middle and self.tool == "marquee":
            self.marquee_end = (
                max(0, min(self.view.width, self.press[0] + dx)),
                max(0, min(self.view.height, self.press[1] + dy)),
            )
            self.queue_draw()
        elif not self.middle and self.tool == "rectangle":
            if not self.draft:
                self.draft.append(self.snapped(*self.press))
            self._motion(drag, self.press[0] + dx, self.press[1] + dy)
        else:
            self.set_cursor_from_name("grabbing")
            self.move(self.origin.moved(-dx * self.origin.scale, dy * self.origin.scale))

    def _end(self, drag, dx, dy):
        if self.press is None:
            return
        if self.dragging or math.hypot(dx, dy) >= 3:
            self._update(drag, dx, dy)
            if self.drag_delta is not None:
                delta, self.drag_delta = self.drag_delta, None
                self.queue_draw()
                if any(delta):
                    self.translate(*delta)
            elif self.marquee_end is not None:
                end, self.marquee_end = self.marquee_end, None
                if self.origin != self.view:
                    self.details("View changed. Drag a new selection box.")
                    self.queue_draw()
                else:
                    self.marquee(self.view.world(*self.press), self.view.world(*end), self.extend)
            elif not self.middle and self.tool == "rectangle":
                self.click(self.press[0] + dx, self.press[1] + dy)
        elif not self.middle:
            if self.press_count == 2 and self.tool in ("polygon", "path"):
                # The first tap may already have closed the polygon.
                if self.draft:
                    self.finish()
            else:
                self.click(*self.press, extend=self.extend)
        self.press = None
        self.drag_delta = None
        self._cursor_shape()

    def _wheel(self, controller, dx, dy):
        if self.drag_delta is not None or self.marquee_end is not None:
            return True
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
            if self.drag_delta is not None or self.marquee_end is not None:
                self.press = self.drag_delta = self.marquee_end = None
                self._cursor_shape()
                self.queue_draw()
            else:
                self.clear()
        elif key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and self.draft:
            self.finish()
        elif key == Gdk.KEY_BackSpace and self.draft:
            self.draft.pop()
            self.details(HINTS[self.tool])
            self.queue_draw()
        else:
            return False
        return True

    def finish(self):
        if self.tool not in DRAW_TOOLS:
            return
        required = 3 if self.tool == "polygon" else 2
        if len(self.draft) < required:
            self.details(f"{self.tool.title()} needs at least {required} points   ·   Esc cancels")
            return
        points, self.draft = self.draft, []
        self.queue_draw()
        if self.submit:
            self.submit(self.tool, points)

    def _vertex(self, point):
        if self.draft and self.tool == "rectangle":
            x, y = self.draft[0]
            if point[0] == x or point[1] == y:
                self.details("Choose a corner with nonzero width and height   ·   Esc cancels")
                return
            self.draft.append(point)
            self.finish()
        elif self.tool == "polygon" and len(self.draft) >= 3 and point == self.draft[0]:
            self.finish()
        elif not self.draft or self.draft[-1] != point:
            self.draft.append(point)
            if self.tool == "rectangle":
                self.details(f"From {point} DBU   ·   Choose the opposite corner   ·   Esc cancels")
            else:
                self.details(
                    f"{len(self.draft)} points   ·   Enter to finish   ·   Backspace to undo"
                )

    def click(self, x, y, extend=False):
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
        elif self.tool in DRAW_TOOLS:
            self._vertex(self.snapped(x, y))
        elif self.tool in SELECT_TOOLS:
            self._pick(x, y, extend)
        self.queue_draw()

    @staticmethod
    def _identity(item):
        # Frame refreshes replace object instances. Include the placement path
        # so inspecting two instances of the same definition remains possible.
        return item["cell"], item["element"], item["path"]

    def _hit(self, x, y, items, chosen=None):
        ctx = cairo.Context(cairo.ImageSurface(cairo.FORMAT_A8, 1, 1))
        ctx.set_line_width(6)
        latest = -1
        fallback = None
        for item in reversed(items):
            outline(ctx, self.view, item)
            if ctx.in_fill(x, y) or ctx.in_stroke(x, y):
                index = chosen.get(self._identity(item)) if chosen else None
                if index is None:
                    return item
                # Shift can reach an object underneath the selected ones. If
                # all hits are selected, drop the most recent hit first.
                if index > latest:
                    latest, fallback = index, item
            ctx.new_path()
        return fallback

    def _pick(self, x, y, extend):
        chosen = (
            {self._identity(item): i for i, item in enumerate(self.selection)} if extend else {}
        )
        hit = self._hit(x, y, self.items, chosen)
        if not extend:
            self.selection.clear()
        if hit:
            key = self._identity(hit)
            if key in chosen:
                self.selection.pop(chosen[key])
            elif len(self.selection) >= SELECTION_LIMIT:
                self.details("Selection limit reached (4,096). Remove a shape to add another.")
                return
            else:
                self.selection.append(hit)
        self._selection_changed()

    def marquee(self, start, end, extend=False):
        """Select complete local bounds in a DBU box, never a reduced preview contour."""
        self.queue_draw()
        if self.truncated:
            self.details("Partial frame. Zoom in or hide layers before using Marquee.")
            return
        if self.scene and self.scene[0] != self.view:
            self.details("Waiting for the current frame. Drag a new box when the view is ready.")
            return
        left, right = sorted((start[0], end[0]))
        bottom, top = sorted((start[1], end[1]))
        xmin, ymin, xmax, ymax = self.view.window
        left, right = max(left, xmin), min(right, xmax)
        bottom, top = max(bottom, ymin), min(top, ymax)
        # Preserve Shift-click order for the existing operands. Newly enclosed
        # shapes follow in stable element order independent of layer stacking.
        keep = self.selection if extend else []
        seen = {self._identity(item) for item in keep}
        enclosed = []
        for item in self.items:
            if not item.get("editable") or not item.get("local_bounds"):
                continue
            x0, y0, x1, y1 = item["local_bounds"]
            if left <= x0 and bottom <= y0 and x1 <= right and y1 <= top:
                key = self._identity(item)
                if key in seen:
                    continue
                seen.add(key)
                if len(seen) > SELECTION_LIMIT:
                    self.details("Over 4,096 objects. Drag a smaller box or hide layers.")
                    return
                enclosed.append(item)
        self.selection = keep + sorted(enclosed, key=lambda item: item["element"])
        self._selection_changed()

    def _selection_changed(self):
        if not self.selection:
            self.details(HINTS["measure" if self.measure else self.tool])
            return
        if len(self.selection) > 2:
            count = len(self.selection)
            layers = len({tuple(item["layer"]) for item in self.selection})
            hint = "Shift-drag to add" if self.tool == "marquee" else "Shift-click to add or remove"
            layer_count = "1 layer" if layers == 1 else f"{layers:,} layers"
            self.details(f"{count:,} selected   ·   {layer_count}   ·   {hint}")
            return

        def title(item):
            n, d = item["layer"]
            label = "  " + item["text"].replace("\x00", "�") if item["text"] else ""
            source = f"{item['cell']} #{item['element']}"
            return f"{item['kind'].title()}{label}   ·   {n}/{d}   ·   {source}"

        item = self.selected
        if self.secondary:
            self.details(f"A  {title(item)}     →     B  {title(self.secondary)}")
        else:
            self.details(
                f"A  {title(item)}   ·   {item['path']}   ·   Local {item['local_bounds']} DBU"
            )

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
        dense = (
            not self.expand_labels
            and self.view.scale >= self.view.fit(self.bounds).scale / 3
            and sum(i["kind"] == "text" for i in self.items) > 20
        )
        draw_items(
            cairo.Context(surface),
            self.view,
            self.items,
            self.colors,
            self.palette,
            labels=not dense,
            expand=self.expand_labels,
        )
        self.scene = self.view, surface
        self.queue_draw()

    def _draw(self, area, ctx, width, height):
        draw_grid(ctx, self.view, self.nm, self.palette, self.step)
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
        if len(self.selection) > 2:
            self._group_outline(ctx)
        elif self.selection:
            self._highlight(ctx, self.selected, "A")
            if self.secondary:
                self._highlight(ctx, self.secondary, "B")
        if self.marker is not None:
            x0, y0, x1, y1 = self.marker
            self._box(ctx, self.view.screen(x0, y0), self.view.screen(x1, y1), diagnostic=True)
        if self.marquee_end is not None:
            self._box(ctx, self.press, self.marquee_end)
        if self.drag_delta is not None and self.dragging:
            dx, dy = self.drag_delta
            u, v = dx / self.view.scale, -dy / self.view.scale
            violet = self.palette.layers[0]
            ctx.save()
            ctx.translate(u, v)
            self._group_outline(ctx, ghost=True)
            ctx.restore()
            self._readout(
                ctx,
                f"Δx {dx:,}   Δy {dy:,} DBU",
                self.press[0] + u + 12,
                self.press[1] + v - 14,
                violet,
            )
        if self.tool in DRAW_TOOLS:
            self._preview(ctx)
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
            x, y = (a[0] + b[0]) / 2 + 8, (a[1] + b[1]) / 2 - 10
            self._readout(ctx, text, x, y, self.palette.accent)

    def _group_outline(self, ctx, ghost=False):
        ctx.save()
        violet = self.palette.layers[0]
        if ghost:
            ctx.set_dash([6, 3])
        ctx.set_line_width(2)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        for item in self.selection:
            outline(ctx, self.view, item)
            ctx.set_source_rgba(*violet, 0.28 if ghost else 0.17)
            ctx.fill_preserve()
            ctx.set_source_rgb(*violet)
            ctx.stroke()
        ctx.restore()

    def _box(self, ctx, a, b, diagnostic=False):
        x0, x1 = sorted((a[0], b[0]))
        y0, y1 = sorted((a[1], b[1]))
        if diagnostic:
            color = rgb("FF7898" if self.palette is DARK else "BF2758")
            # Leave a halo even for a point or zero-width spacing marker.
            x0, y0, x1, y1 = x0 - 5, y0 - 5, x1 + 5, y1 + 5
        else:
            color = self.palette.layers[0]
        ctx.save()
        ctx.rectangle(x0, y0, x1 - x0, y1 - y0)
        ctx.set_source_rgba(*color, 0.09)
        ctx.fill_preserve()
        ctx.set_line_width(4)
        ctx.set_source_rgb(*self.palette.background)
        ctx.stroke_preserve()
        if not diagnostic:
            ctx.set_dash([5, 3])
        ctx.set_line_width(2)
        ctx.set_source_rgb(*color)
        ctx.stroke()
        ctx.restore()

    def _readout(self, ctx, text, x, y, color):
        ctx.set_font_size(13)
        span = ctx.text_extents(text).x_advance
        x = max(8, min(self.view.width - span - 8, x))
        y = max(19, min(self.view.height - 8, y))
        ctx.set_source_rgb(*color)
        ctx.rectangle(x - 5, y - 15, span + 10, 20)
        ctx.fill()
        ctx.set_source_rgb(*self.palette.background)
        ctx.move_to(x, y)
        ctx.show_text(text)

    def _handle(self, ctx, x, y):
        ctx.arc(x, y, 4, 0, math.tau)
        ctx.set_source_rgb(*self.palette.layers[0])
        ctx.fill_preserve()
        ctx.set_source_rgb(*self.palette.background)
        ctx.set_line_width(1.5)
        ctx.stroke()

    def _highlight(self, ctx, item, label):
        ctx.save()
        outline(ctx, self.view, item)
        left, top, right, bottom = ctx.path_extents()
        violet = self.palette.layers[0]
        ctx.set_source_rgba(*violet, 0.16)
        ctx.fill_preserve()
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        ctx.set_line_width(4)
        ctx.set_source_rgb(*self.palette.background)
        ctx.stroke_preserve()
        ctx.set_line_width(2)
        ctx.set_source_rgb(*violet)
        if label == "B":
            ctx.set_dash([6, 3])
        ctx.stroke()
        ctx.set_dash([])
        if right - left >= 18 and bottom - top >= 18:
            for x in (left, right):
                for y in (top, bottom):
                    self._handle(ctx, x, y)
        if right >= 0 and bottom >= 0 and left <= self.view.width and top <= self.view.height:
            # Place A and B at opposite corners even for identical outlines.
            x, y = (left, top - 16) if label == "A" else (right, bottom + 16)
            x = max(12, min(self.view.width - 12, x))
            y = max(12, min(self.view.height - 12, y))
            ctx.arc(x, y, 10, 0, math.tau)
            ctx.set_source_rgb(*self.palette.ink)
            ctx.fill_preserve()
            ctx.set_source_rgb(*self.palette.background)
            ctx.set_line_width(1.5)
            ctx.stroke()
            ctx.set_font_size(12)
            ctx.move_to(x - ctx.text_extents(label).x_advance / 2, y + 4)
            ctx.show_text(label)
        ctx.restore()

    def _preview(self, ctx):
        ctx.save()
        points = [self.view.screen(*point) for point in self.draft]
        if self.pointer:
            target = self.snapped(*self.pointer)
            hover = self.view.screen(*target)
            if not points or hover != points[-1]:
                points.append(hover)
        if len(points) >= 2:
            color = self.draw_color or self.palette.layers[0]
            x, y = points[0]
            if self.tool == "rectangle":
                u, v = points[-1]
                ctx.rectangle(x, y, u - x, v - y)
                points = [(x, y), (x, v), (u, v), (u, y)]
            else:
                ctx.move_to(x, y)
                for point in points[1:]:
                    ctx.line_to(*point)
                if self.tool == "polygon":
                    ctx.close_path()
            ctx.set_line_join(cairo.LINE_JOIN_ROUND)
            ctx.set_source_rgba(*color, 0.24)
            if self.tool == "path":
                width = self.path_width / self.view.scale
                ctx.set_line_width(min(width, 4 * max(self.view.width, self.view.height)))
                ctx.stroke_preserve()
            else:
                ctx.fill_preserve()
            ctx.set_line_width(1.75)
            ctx.set_dash([6, 3])
            ctx.set_source_rgb(*color)
            ctx.stroke()
            ctx.set_dash([])
        for point in points:
            self._handle(ctx, *point)
        if self.tool == "rectangle" and self.draft and self.pointer:
            dx, dy = (abs(a - b) for a, b in zip(self.draft[0], target))
            text = f"{dx:,} × {dy:,} DBU"
            self._readout(ctx, text, hover[0] + 12, hover[1] - 12, self.palette.layers[0])
        ctx.restore()
