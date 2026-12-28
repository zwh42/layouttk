"""GTK4 canvas and input handling."""
import math
import cairo

from ui_text import tr
from gi.repository import Gdk, Gtk
from drawing import Camera, PALETTE as PALETTE, distance, draw_clip, draw_grid, draw_items, outline


class Canvas(Gtk.DrawingArea):
    def __init__(self, refresh, details, cursor, export_svg, cancel_svg):
        super().__init__(hexpand=True, vexpand=True, focusable=True)
        self.refresh, self.details, self.cursor = refresh, details, cursor
        self.view = Camera(1, 1)
        self.nm = 1
        self.colors = {}
        self.scene = None
        self.items = []
        self.bounds = None
        self.measure = False
        self.clipping = False
        self.clip_box = None
        self.export_svg, self.cancel_svg = export_svg, cancel_svg
        self.press = None
        self.start = self.end = self.pointer = self.selected = None
        self.fitted = True
        self.connect("resize", self._resize)
        self.set_draw_func(self._draw)
        self.update_property([Gtk.AccessibleProperty.LABEL], [tr("Layout viewport")])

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
        self.clip_box = self.press = None
        self.end = self.start = self.selected = None
        self.editor.candidates = []
        self.editor.update()
        self.details(tr("Drag to export visible layers · Esc to cancel") if self.clipping else
                     tr("Click two points to measure") if self.measure else "")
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
        if self.editor.active:
            self.editor.hover(x, y, controller.get_current_event_state() & Gdk.ModifierType.SHIFT_MASK)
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
        if self.press is None:
            return
        if self.editor.active:
            return
        if self.clipping:
            x, y = self.press
            self.clip_box = self.origin.clip_window(self.press, (x + dx, y + dy))
            self.queue_draw()
            return
        if self.dragging or math.hypot(dx, dy) >= 3:
            self.dragging = True
            self.set_cursor_from_name("grabbing")
            self.move(self.origin.moved(-dx * self.origin.scale, dy * self.origin.scale))

    def _end(self, drag, dx, dy):
        if self.press is None:
            return
        if self.editor.active:
            x, y = self.press
            self.press = None
            shift = drag and drag.get_current_event_state() & Gdk.ModifierType.SHIFT_MASK
            self.editor.clicked(x+dx, y+dy, shift)
            return
        if self.clipping:
            self._update(drag, dx, dy)
            window = self.clip_box
            self.clip_box = self.press = None
            self.queue_draw()
            if window:
                self.export_svg(window)
            return
        if self.dragging:
            self._update(drag, dx, dy)
        else:
            self.click(*self.press)
        self.press = None
        self.set_cursor_from_name("crosshair" if self.measure else "default")

    def _wheel(self, controller, dx, dy):
        if self.clipping and self.press is not None:
            return True
        self.zoom(math.exp(max(-1.5, min(1.5, dy * 0.23))), self.pointer)
        return True

    def _key(self, controller, key, keycode, modifiers):
        if self.editor.key(key, modifiers):
            return True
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
            if self.clipping:
                self.cancel_svg()
            self.clear()
        else:
            return False
        return True

    def click(self, x, y):
        if self.measure:
            p = self.view.world(x, y)
            if not self.start or self.end:
                self.start, self.end = p, None
                self.details(tr("From {} DBU   ·   Choose an endpoint").format(p))
            else:
                self.end = p
                dx, dy = p[0] - self.start[0], p[1] - self.start[1]
                self.details(
                    f"{distance(math.hypot(dx, dy), self.nm)}   ·   Δx {dx:,}   Δy {dy:,} DBU"
                )
        else:
            self.clear()
            self.editor.clicked(x, y)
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
        draw_items(cairo.Context(surface), self.view, self.items, self.colors)
        self.scene = self.view, surface
        self.editor.displayed(self.items)
        self.queue_draw()

    def _draw(self, area, ctx, width, height):
        draw_grid(ctx, self.view, self.nm)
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
            ctx.set_source_rgba(1, 1, 1, 0.18)
            ctx.fill_preserve()
            ctx.set_source_rgb(1, 1, 1)
            ctx.set_line_width(2)
            ctx.stroke()
        if self.start:
            world = self.end or (self.view.world(*self.pointer) if self.pointer else self.start)
            a, b = self.view.screen(*self.start), self.view.screen(*world)
            ctx.set_source_rgb(1.0, 0.82, 0.32)
            ctx.move_to(*a)
            ctx.line_to(*b)
            ctx.set_line_width(2)
            ctx.stroke()
            for point in (a, b):
                ctx.arc(*point, 4, 0, math.tau)
                ctx.fill()
            text = distance(math.hypot(world[0] - self.start[0], world[1] - self.start[1]), self.nm)
            ctx.set_font_size(13)
            ctx.move_to((a[0] + b[0]) / 2 + 8, (a[1] + b[1]) / 2 - 10)
            ctx.show_text(text)
        self.editor.draw(ctx)
        draw_clip(ctx, self.view, self.clip_box, self.nm)
