"""A navigation aid built from the fitted GTK frame, with no extra engine queries."""

import math

import cairo
from canvas import Camera
from gi.repository import Gtk

WIDTH, HEIGHT = 146, 96


class Overview(Gtk.DrawingArea):
    def __init__(self, canvas):
        super().__init__(
            content_width=WIDTH,
            content_height=HEIGHT,
            visible=False,
            halign=Gtk.Align.END,
            valign=Gtk.Align.END,
            margin_end=12,
            margin_bottom=12,
            tooltip_text="Cell overview · Click to center the view",
        )
        self.canvas = canvas
        self.mask = None
        self.set_cursor_from_name("pointer")
        self.update_property([Gtk.AccessibleProperty.LABEL], ["Cell overview"])
        self.set_draw_func(self._draw)
        click = Gtk.GestureClick.new()
        click.set_button(1)
        click.connect("pressed", self._center)
        self.add_controller(click)

    def clear(self):
        self.mask = None
        self.set_visible(False)

    def update_view(self):
        view, bounds = self.canvas.view, self.canvas.bounds
        zoomed = (
            bounds is not None
            and view.width >= WIDTH * 2
            and view.height >= HEIGHT * 2
            and view.scale < view.fit(bounds).scale
        )
        self.set_visible(zoomed)
        if zoomed:
            self.queue_draw()

    def frame(self):
        canvas = self.canvas
        self.update_view()
        if canvas.bounds is None or canvas.scene is None:
            return
        view, scene = canvas.scene
        if view != view.fit(canvas.bounds) or canvas.truncated:
            return
        # Cache only coverage from the transparent scene. Tint it at draw time
        # so appearance changes never reuse the previous palette's colors.
        mini = Camera(WIDTH, HEIGHT).fit(canvas.bounds)
        self.mask = cairo.ImageSurface(cairo.FORMAT_A8, WIDTH * 2, HEIGHT * 2)
        self.mask.set_device_scale(2, 2)
        ctx = cairo.Context(self.mask)
        ctx.translate(*mini.screen(*view.center))
        ratio = view.scale / mini.scale
        ctx.scale(ratio, ratio)
        ctx.set_source_surface(scene, -view.width / 2, -view.height / 2)
        ctx.get_source().set_filter(cairo.FILTER_GOOD)
        ctx.paint()

    def _center(self, gesture, count, x, y):
        canvas = self.canvas
        if not canvas.is_sensitive() or canvas.bounds is None:
            return
        mini = Camera(self.get_width(), self.get_height()).fit(canvas.bounds)
        cx, cy = mini.world(x, y)
        left, bottom, right, top = canvas.bounds
        target = max(left, min(right, cx)), max(bottom, min(top, cy))
        view = canvas.view
        canvas.move(Camera(view.width, view.height, target, view.scale))
        canvas.grab_focus()

    @staticmethod
    def _span(center, extent, size):
        # Leave an edge indicator even when the user pans away from the cell.
        start = max(3, center - extent / 2)
        end = min(size - 3, center + extent / 2)
        length = max(5, end - start)
        return min(size - length - 3, max(3, start)), length

    def _draw(self, area, ctx, width, height):
        canvas = self.canvas
        if canvas.bounds is None:
            return
        palette, view = canvas.palette, canvas.view
        mini = Camera(width, height).fit(canvas.bounds)
        ctx.save()
        for i, point in enumerate(
            ((9, 9), (width - 9, 9), (width - 9, height - 9), (9, height - 9))
        ):
            angle = math.pi * (1 + i / 2)
            ctx.arc(*point, 8, angle, angle + math.pi / 2)
        ctx.close_path()
        ctx.set_source_rgba(*palette.background, 0.97)
        ctx.fill_preserve()
        ctx.set_line_width(1)
        ctx.set_source_rgba(*palette.ink, 0.27)
        ctx.stroke_preserve()
        ctx.clip()
        ctx.set_source_rgba(*palette.ink, 0.7)
        if self.mask is not None:
            ctx.mask_surface(self.mask, 0, 0)
        else:
            left, bottom, right, top = canvas.bounds
            x, y = mini.screen(left, top)
            u, v = mini.screen(right, bottom)
            ctx.set_dash([3, 3])
            ctx.rectangle(x, y, max(1, u - x), max(1, v - y))
            ctx.stroke()
            ctx.set_dash([])
        x, y = mini.screen(*view.center)
        scale = view.scale / mini.scale
        x, w = self._span(x + view.fraction[0] / mini.scale, view.width * scale, width)
        y, h = self._span(y - view.fraction[1] / mini.scale, view.height * scale, height)
        ctx.rectangle(x, y, w, h)
        ctx.set_source_rgba(*palette.layers[0], 0.15)
        ctx.fill_preserve()
        ctx.set_source_rgb(*palette.layers[0])
        ctx.set_line_width(1.75)
        ctx.stroke()
        ctx.restore()
