"""GTK 3/4 native 3D snapshot. All controls operate on a single GPU upload."""

import math
import sys

from gi.repository import Gtk, Gdk, GLib, Pango

from drawing import LayerFilter, distance
from ui_text import tr

GTK4 = Gtk.get_major_version() >= 4


class Stack:
    def __init__(self, report):
        self.window = report["window"]
        x, y, right, top = self.window
        self.span = max(right - x, top - y)
        self.size = ((right - x) / self.span, (top - y) / self.span)
        self.span_nm = self.span * report["dbu_nm"]
        self.layers = []
        offset = 0
        for i, item in enumerate(report["layers"]):
            rgb = [int(item["color"][j:j+2], 16) / 255 for j in (1, 3, 5)]
            self.layers.append(dict(item, visible=True, rgb=rgb, offset=offset, index=i))
            offset += 16 * (item["boxes"] + item["edges"]) + 24 * item["caps"]
        self.axis, self.slice, self.flip = 0, 0.5, False
        self.grid, self.translucent, self.exponent = True, False, 0.0
        self.spread = 0.24 if len(self.layers) > 1 and not report["explicit_heights"] else 0
        self.preset("orbit")
        self.arrange()

    def preset(self, view):
        self.yaw = math.radians(62 if self.size[0] < self.size[1] else 28) if view == "orbit" else 0
        self.tilt = {"orbit": math.pi*.205, "top": math.pi/2, "front": 0}[view]
        self.fit()

    def fit(self):
        self.zoom, self.dx, self.dy = 1, 0, 0

    def zoom_by(self, factor, x=0, y=0):
        zoom = max(.08, min(4096, self.zoom * factor))
        self.dx = x - (x - self.dx) * (zoom/self.zoom)
        self.dy = y - (y - self.dy) * (zoom/self.zoom)
        self.zoom = zoom

    def arrange(self):
        self.depth, self.opaque, self.transparent = 0, [], []
        order = sorted(self.layers, key=lambda item: item["bottom_nm"])
        bottom, factor = order[0]["bottom_nm"], 2**self.exponent
        for i, layer in enumerate(order):
            z = (layer["bottom_nm"]-bottom)/self.span_nm*factor + self.spread*i/max(1, len(order)-1)
            h = layer["thickness_nm"]/self.span_nm*factor
            self.depth = max(self.depth, z + h)
            if layer["visible"] and layer["opacity"] > 0:
                alpha = layer["opacity"] * (.46 if self.translucent else 1)
                group = self.transparent if alpha < 1 else self.opaque
                group.append((layer, z, h, alpha))

    def set_height(self, index, z, h):
        if not math.isfinite(z) or not z + h > z or h/self.span_nm/8 < 1.4013e-45:
            return False
        low, high = z, z+h
        for i, item in enumerate(self.layers):
            if i != index:
                low = min(low, item["bottom_nm"])
                high = max(high, item["bottom_nm"] + item["thickness_nm"])
        if not (high-low)/self.span_nm*128 <= 3.4028234e38:
            return False
        self.layers[index].update(bottom_nm=z, thickness_nm=h)
        return True

    def coordinate(self):
        i = 1 if self.axis == 2 else 0
        return self.window[i] + int(self.slice * (self.window[i+2] - self.window[i]) + .5)

    def cut(self):
        if not self.axis:
            return 0, 0, 1, 0
        sign = -1 if self.flip else 1
        i = self.axis-1
        at = (self.coordinate()-self.window[i])/self.span
        return (sign if i == 0 else 0, sign if i == 1 else 0, at*sign, 1)


def child(parent, widget):
    if GTK4:
        parent.set_child(widget)
    else:
        parent.add(widget)


def append(parent, widget):
    if GTK4:
        parent.append(widget)
    else:
        parent.add(widget)


def box(*widgets, **kwargs):
    margin = kwargs.pop("margin", 0)
    group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if kwargs.pop("vertical", False)
                    else Gtk.Orientation.HORIZONTAL, spacing=kwargs.pop("gap", 7),
                    margin_start=margin, margin_end=margin, margin_top=margin, margin_bottom=margin, **kwargs)
    for widget in widgets:
        append(group, widget)
    return group


def button(title, action):
    item = Gtk.Button(label=title)
    item.connect("clicked", lambda *_: action())
    return item


def slider(label, low, high, value, change):
    scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, high, (high-low)/1000)
    scale.set_draw_value(False)
    scale.set_hexpand(True)
    scale.set_tooltip_text(label)
    scale.set_value(value)
    scale.connect("value-changed", lambda s: change(s.get_value()))
    return scale


class NativeView(Gtk.Window):
    def __init__(self, owner, report):
        super().__init__(transient_for=owner, destroy_with_parent=True,
                         title=report["cell"] + " — " + tr("3D View"))
        self.set_default_size(1140, 730)
        self.source = report
        self.stack = Stack(report)
        self.index, self.updating = len(self.stack.layers)-1, False
        self.renderer, self.failure, self.frames = None, None, 0
        self.pick, self.pointer = None, None
        self.area = area = Gtk.GLArea(hexpand=True, vexpand=True)
        area.set_required_version(3, 3)
        if GTK4 and hasattr(area, "set_allowed_apis"):
            area.set_allowed_apis(Gdk.GLAPI.GL)
        else:
            area.set_use_es(False)
        area.set_has_depth_buffer(True)
        area.set_auto_render(False)
        area.connect("realize", self.realize_gl)
        area.connect("unrealize", self.release_gl)
        area.connect("render", self.render_gl)
        self.events()

        self.grid = Gtk.CheckButton(label=tr("Show Grid"), active=True)
        self.grid.connect("toggled", lambda b: self.adjust("grid", b.get_active()))
        self.translucent = Gtk.CheckButton(label=tr("Translucent"))
        self.translucent.connect("toggled", lambda b: self.adjust("translucent", b.get_active()))
        x, y, right, top = self.stack.window
        scale = report["dbu_nm"]
        size = distance(right-x, scale) + " × " + distance(top-y, scale)
        dimensions = Gtk.Label(label=size, hexpand=True, ellipsize=Pango.EllipsizeMode.END)
        dimensions.set_tooltip_text(tr("XY window size"))
        tools = box(button(tr("Orbit"), lambda: self.view("orbit")),
                    button(tr("Top"), lambda: self.view("top")),
                    button(tr("Front"), lambda: self.view("front")),
                    button(tr("Fit"), self.fit), dimensions,
                    self.grid, self.translucent, button(tr("Reset"), self.reset), margin=9)
        self.axis = Gtk.ComboBoxText()
        for title in (tr("Off"), "X", "Y"):
            self.axis.append_text(title)
        self.axis.set_active(0)
        self.axis.connect("changed", lambda combo: self.adjust("axis", combo.get_active()))
        self.position = slider(tr("Section position"), 0, 1, .5, lambda v: self.adjust("slice", v))
        self.coord = Gtk.Entry(width_chars=10)
        self.coord.connect("activate", self.set_coordinate)
        self.flip = Gtk.ToggleButton(label=tr("Flip"))
        self.flip.connect("toggled", lambda b: self.adjust("flip", b.get_active()))
        self.section = box(self.position, self.coord, Gtk.Label(label="DBU"), self.flip, hexpand=True)
        cut = box(Gtk.Label(label=tr("Section")), self.axis, self.section, margin=8)
        self.hint = Gtk.Label(label=tr("Drag to rotate. Shift-drag to pan. Scroll to zoom. Click a layer to inspect it."),
                              ellipsize=Pango.EllipsizeMode.END, margin_bottom=8)
        surface = Gtk.Overlay(hexpand=True, vexpand=True)
        child(surface, area)
        self.compass = Gtk.DrawingArea(width_request=92, height_request=92,
                                       halign=Gtk.Align.END, valign=Gtk.Align.START)
        surface.add_overlay(self.compass)
        if GTK4:
            self.compass.set_can_target(False)
            self.compass.set_draw_func(self.draw_compass)
        else:
            surface.set_overlay_pass_through(self.compass, True)
            self.compass.connect("draw", self.draw_compass)
        left = box(tools, surface, cut, self.hint, vertical=True, gap=0, hexpand=True)
        self.message = Gtk.Label(xalign=0, wrap=True, max_width_chars=38)
        self.message.set_visible(False)
        child(self, box(left, Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), self.inspector(), gap=0))
        if not GTK4:
            self.get_child().show_all()
            self.message.hide()
        self.select(self.index)
        self.adjust("axis", 0)

    def inspector(self):
        self.search = Gtk.SearchEntry(placeholder_text=tr("Find layer"))
        self.search.connect("search-changed", self.filter_layers)
        titles = box(Gtk.Label(label=tr("Layers"), xalign=0, hexpand=True),
                     button(tr("All"), lambda: self.isolate(None)),
                     button(tr("Isolate"), lambda: self.isolate(self.index)))
        self.listing = Gtk.ListBox()
        self.rows = []
        for i, layer in enumerate(self.stack.layers):
            check = Gtk.CheckButton(active=True)
            check.connect("toggled", lambda b, j=i: self.change_layer(j, "visible", b.get_active()))
            pair = "{}/{}".format(*layer["pair"])
            check.set_tooltip_text(pair)
            swatch = Gtk.Label()
            swatch.set_markup('<span foreground="{}">■</span>'.format(layer["color"]))
            title = pair + (" · " + layer["name"] if layer["name"] else "")
            label = Gtk.Label(label=title, xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END, max_width_chars=15)
            label.set_tooltip_text(title)
            row = Gtk.ListBoxRow()
            row.layer = i
            child(row, box(check, swatch, label, Gtk.Label(label=str(layer["shapes"])), margin=4))
            self.rows.append((row, check, swatch))
        for row, _, _ in reversed(self.rows):
            append(self.listing, row)
        self.listing.connect("row-selected", lambda _, row: self.select(row.layer) if row else None)
        scroll = Gtk.ScrolledWindow(vexpand=True)
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        child(scroll, self.listing)
        self.selected = Gtk.Label(xalign=0, hexpand=True)
        self.color = Gtk.ColorButton()
        self.color.set_tooltip_text(tr("Color"))
        self.color.connect("color-set", self.set_color)
        edit = box(self.color, self.selected, button(tr("Apply"), self.apply))
        self.bottom, self.thickness = Gtk.Entry(width_chars=9), Gtk.Entry(width_chars=9)
        for field in (self.bottom, self.thickness):
            field.connect("activate", lambda *_: self.apply())
        dimensions = box(box(Gtk.Label(label=tr("Bottom (nm)"), xalign=0), self.bottom, vertical=True),
                         box(Gtk.Label(label=tr("Thickness (nm)"), xalign=0), self.thickness, vertical=True))
        self.opacity = slider(tr("Opacity"), 0, 1, 1, lambda v: self.change_layer(self.index, "opacity", v))
        self.alpha = Gtk.Label(width_chars=5)
        self.spread = slider(tr("Spacing"), 0, 1, self.stack.spread, lambda v: self.adjust("spread", v))
        self.spread.set_sensitive(len(self.stack.layers) > 1)
        self.exponent = slider(tr("Z scale"), -3, 7, 0, lambda v: self.adjust("exponent", v))
        self.factor, self.spacing = Gtk.Label(width_chars=6), Gtk.Label(width_chars=5)
        self.note = Gtk.Label(label=tr("Illustrative heights"), xalign=0)
        return box(titles, self.search, scroll, Gtk.Separator(), edit, dimensions,
                   box(Gtk.Label(label=tr("Opacity")), self.opacity, self.alpha), Gtk.Separator(), self.note,
                   box(Gtk.Label(label=tr("Spacing")), self.spread, self.spacing),
                   box(Gtk.Label(label=tr("Z scale")), self.exponent, self.factor),
                   self.message, vertical=True, margin=12, width_request=245)

    def draw_compass(self, widget, ctx, *_):
        a, b = math.sin(self.stack.yaw), math.cos(self.stack.yaw)
        s, c = math.sin(self.stack.tilt), math.cos(self.stack.tilt)
        ctx.set_line_width(1.6)
        ctx.set_font_size(11)
        for label, x, y, rgb in (("X", b, a*s, (1, .6, .48)), ("Y", a, -b*s, (.44, .88, .74)),
                                 ("Z", 0, -c, (.60, .77, 1))):
            if math.hypot(x, y) < .08:
                continue
            ctx.set_source_rgb(*rgb)
            ctx.move_to(46, 46)
            ctx.line_to(46+26*x, 46+26*y)
            ctx.stroke()
            ctx.move_to(42+36*x, 50+36*y)
            ctx.show_text(label)
        ctx.set_source_rgb(1, 1, 1)
        ctx.arc(46, 46, 2.5, 0, 2*math.pi)
        ctx.fill()

    def filter_layers(self, entry):
        match = LayerFilter(entry.get_text())
        for layer, (row, _, _) in zip(self.stack.layers, self.rows):
            row.set_visible(match.matches(layer["pair"], layer["name"]))

    def select(self, index):
        row, _, _ = self.rows[index]
        if self.listing.get_selected_row() != row:
            self.listing.select_row(row)
            return
        self.index = index
        layer = self.stack.layers[index]
        self.selected.set_text("{}/{}".format(*layer["pair"]))
        self.bottom.set_text("{:.7g}".format(layer["bottom_nm"]))
        self.thickness.set_text("{:.7g}".format(layer["thickness_nm"]))
        color = Gdk.RGBA()
        color.parse(layer["color"])
        self.color.set_rgba(color)
        self.updating = True
        self.opacity.set_value(layer["opacity"])
        self.alpha.set_text("{:.0%}".format(layer["opacity"]))
        self.updating = False

    def change_layer(self, index, key, value):
        if self.updating:
            return
        self.stack.layers[index][key] = value
        if key == "opacity":
            self.alpha.set_text("{:.0%}".format(value))
        self.stack.arrange()
        self.area.queue_render()

    def set_color(self, source):
        color = source.get_rgba()
        rgb = (color.red, color.green, color.blue)
        hex_color = "#" + "".join("{:02x}".format(round(c*255)) for c in rgb)
        self.stack.layers[self.index].update(color=hex_color, rgb=rgb)
        self.rows[self.index][2].set_markup('<span foreground="{}">■</span>'.format(hex_color))
        self.area.queue_render()

    def isolate(self, index):
        self.updating = True
        for i, (_, check, _) in enumerate(self.rows):
            visible = index is None or i == index
            self.stack.layers[i]["visible"] = visible
            check.set_active(visible)
        self.updating = False
        self.stack.arrange()
        self.area.queue_render()

    def apply(self):
        try:
            def value(field, key):
                original = self.stack.layers[self.index][key]
                return original if field.get_text() == "{:.7g}".format(original) else float(field.get_text())
            z, h = value(self.bottom, "bottom_nm"), value(self.thickness, "thickness_nm")
            valid = self.stack.set_height(self.index, z, h)
        except ValueError:
            valid = False
        if not valid:
            self.message.set_text(tr("Enter a finite bottom and a positive thickness in nm."))
            self.message.show()
            return
        self.message.hide()
        self.note.set_text(tr("Custom heights"))
        self.stack.arrange()
        self.area.queue_render()

    def adjust(self, field, value):
        if self.updating:
            return
        setattr(self.stack, field, value)
        if field == "axis" and value:
            self.position.set_value(.5)
            self.flip.set_active(math.sin(self.stack.yaw) < 0 if value == 1 else math.cos(self.stack.yaw) > 0)
        if field in ("axis", "slice"):
            self.section.set_sensitive(self.stack.axis != 0)
            self.coord.set_text(str(self.stack.coordinate()))
        if field in ("spread", "exponent", "translucent"):
            self.stack.arrange()
        self.factor.set_text("{:.3g}×".format(2**self.stack.exponent))
        self.spacing.set_text("{:.0%}".format(self.stack.spread))
        self.area.queue_render()

    def set_coordinate(self, entry):
        i = self.stack.axis-1
        low, high = self.stack.window[i], self.stack.window[i+2]
        try:
            number = int(entry.get_text())
            if not low <= number <= high:
                raise ValueError
            self.position.set_value((number-low)/(high-low))
            self.message.hide()
        except ValueError:
            entry.set_text(str(self.stack.coordinate()))
            self.message.set_text(tr("Enter a coordinate inside the DBU window."))
            self.message.show()

    def reset(self):
        self.updating = True
        self.stack = Stack(self.source)
        self.compass.queue_draw()
        self.spread.set_value(self.stack.spread)
        self.exponent.set_value(0)
        self.grid.set_active(True)
        self.translucent.set_active(False)
        self.axis.set_active(0)
        self.position.set_value(.5)
        self.flip.set_active(False)
        self.search.set_text("")
        self.message.hide()
        self.note.set_text(tr("Illustrative heights"))
        for layer, (_, check, swatch) in zip(self.stack.layers, self.rows):
            check.set_active(True)
            swatch.set_markup('<span foreground="{}">■</span>'.format(layer["color"]))
        self.updating = False
        self.select(len(self.rows)-1)
        self.adjust("axis", 0)

    def view(self, name):
        self.stack.preset(name)
        self.compass.queue_draw()
        self.area.queue_render()

    def fit(self):
        self.stack.fit()
        self.area.queue_render()

    def unavailable(self, detail):
        self.failure = str(detail)
        self.hint.set_text(tr("OpenGL 3.3 is unavailable. Use Export 3D HTML to open this view elsewhere."))
        self.hint.set_tooltip_text(self.failure)
        print("layouttk 3D: " + self.failure, file=sys.stderr)

    def realize_gl(self, area):
        area.make_current()
        if area.get_error():
            self.unavailable(area.get_error())
            return
        try:
            from stack_gl import Renderer
            self.renderer = Renderer(self.source["data"])
            self.failure = None
            area.queue_render()
        except (AttributeError, ImportError, OSError, ValueError, RuntimeError) as exc:
            self.unavailable(exc)

    def release_gl(self, area):
        if self.renderer:
            area.make_current()
            if not area.get_error():
                self.renderer.close()
            self.renderer = None

    def render_gl(self, area, context):
        if not self.renderer:
            return False
        size = (max(1, area.get_allocated_width()), max(1, area.get_allocated_height()), area.get_scale_factor())
        if self.pick is not None:
            index = self.renderer.draw(self.stack, *size, pick=self.pick)
            self.pick = None
            if 0 <= index < len(self.rows):
                # Changing the sidebar during GTK's snapshot invalidates
                # its allocation in the middle of painting the window.
                GLib.idle_add(self.show_pick, index)
        self.renderer.draw(self.stack, *size)
        self.frames += 1
        return True

    def show_pick(self, index):
        if self.renderer:
            self.search.set_text("")
            self.filter_layers(self.search)
            self.select(index)
            self.rows[index][0].grab_focus()
        return False

    def events(self):
        area = self.area
        if GTK4:
            drag = Gtk.GestureDrag(button=0)
            drag.connect("drag-begin", lambda g, x, y: self.start_drag(x, y, g.get_current_button(),
                                                                       g.get_current_event_state()))
            drag.connect("drag-update", lambda g, dx, dy: self.drag(dx, dy))
            drag.connect("drag-end", lambda g, dx, dy: self.end_drag())
            area.add_controller(drag)
            move = Gtk.EventControllerMotion()
            move.connect("motion", lambda _, x, y: setattr(self, "pointer", (x, y)))
            area.add_controller(move)
            scroll = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL)
            scroll.connect("scroll", lambda _, dx, dy: self.zoom(-dy))
            area.add_controller(scroll)
            keys = Gtk.EventControllerKey()
            keys.connect("key-pressed", lambda _, key, code, state: self.key(key))
            self.add_controller(keys)
        else:
            area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                            Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.SCROLL_MASK |
                            Gdk.EventMask.SMOOTH_SCROLL_MASK)
            area.connect("button-press-event", lambda _, e: self.start_drag(e.x, e.y, e.button, e.state))
            area.connect("button-release-event", lambda *_: self.end_drag())
            area.connect("motion-notify-event", self.motion)
            area.connect("scroll-event", self.scroll)
            self.connect("key-press-event", lambda _, e: self.key(e.keyval))
        self.start = None

    def start_drag(self, x, y, button, mods):
        self.set_focus(None)
        self.start = (x, y)
        self.panning = button != 1 or mods & Gdk.ModifierType.SHIFT_MASK
        self.previous = (0, 0)
        self.moved = False

    def motion(self, _, event):
        self.pointer = (event.x, event.y)
        if self.start:
            self.drag(event.x-self.start[0], event.y-self.start[1])

    def drag(self, dx, dy):
        if not self.start or (not self.moved and math.hypot(dx, dy) < 2):
            return
        self.moved = True
        x, y = dx-self.previous[0], dy-self.previous[1]
        self.previous = (dx, dy)
        if self.panning:
            self.stack.dx += x
            self.stack.dy += y
        else:
            self.stack.yaw += x*.008
            self.compass.queue_draw()
            self.stack.tilt = max(-math.pi/2, min(math.pi/2, self.stack.tilt+y*.008))
        self.area.queue_render()

    def end_drag(self):
        if self.start and not self.panning and not self.moved:
            self.pick = self.start
            self.area.queue_render()
        self.start = None

    def scroll(self, _, event):
        self.pointer = event.x, event.y
        if event.direction == Gdk.ScrollDirection.SMOOTH:
            return self.zoom(-event.delta_y)
        return self.zoom(1 if event.direction == Gdk.ScrollDirection.UP else -1)

    def zoom(self, delta):
        x, y = 0, 0
        if self.pointer:
            x = self.pointer[0]-self.area.get_allocated_width()/2
            y = self.pointer[1]-self.area.get_allocated_height()/2
        self.stack.zoom_by(1.16**max(-10, min(10, delta)), x, y)
        self.area.queue_render()
        return True

    def key(self, key):
        focus = self.get_focus()
        if isinstance(focus, Gtk.Editable):
            return False
        if key in (Gdk.KEY_f, Gdk.KEY_0):
            self.fit()
        elif key in (Gdk.KEY_1, Gdk.KEY_2, Gdk.KEY_3):
            self.view({Gdk.KEY_1: "orbit", Gdk.KEY_2: "top", Gdk.KEY_3: "front"}[key])
        elif key in (Gdk.KEY_x, Gdk.KEY_X):
            self.axis.set_active(0 if self.stack.axis else 1)
        elif key in (Gdk.KEY_g, Gdk.KEY_G):
            self.grid.set_active(not self.grid.get_active())
        elif key in (Gdk.KEY_t, Gdk.KEY_T):
            self.translucent.set_active(not self.translucent.get_active())
        elif key in (Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_minus):
            self.stack.zoom_by(1/1.3 if key == Gdk.KEY_minus else 1.3)
            self.area.queue_render()
        else:
            return False
        return True


def open_view(owner, report):
    view = NativeView(owner, report)
    owner.stack_preview = view

    def closed(*_):
        if owner.stack_preview is view:
            owner.stack_preview = None
        return False

    view.connect("close-request" if GTK4 else "delete-event", closed)
    view.present()


def save_html(owner, cell, window, layers, done):
    def save(path):
        if not path:
            return done(None, None)
        if not path.lower().endswith(".html"):
            path += ".html"
        owner.engine.request("export_3d", done, path=path, cell=cell, window=window, layers=layers)

    title = tr("Export 3D HTML…")
    if GTK4:
        dialog = Gtk.FileDialog(title=title)
        dialog.set_initial_name("layouttk-3d.html")

        def finish(chooser, result):
            try:
                path = chooser.save_finish(result).get_path()
            except GLib.Error as exc:
                done(None, None if exc.matches(Gtk.dialog_error_quark(), Gtk.DialogError.DISMISSED) else str(exc))
                return
            if path is None:
                done(None, tr("Choose a local .html file."))
            else:
                save(path)

        dialog.save(owner, None, finish)
    else:
        dialog = Gtk.FileChooserDialog(title=title, transient_for=owner, action=Gtk.FileChooserAction.SAVE)
        dialog.add_buttons(tr("Cancel"), Gtk.ResponseType.CANCEL, tr("Save"), Gtk.ResponseType.OK)
        dialog.set_current_name("layouttk-3d.html")
        path = dialog.get_filename() if dialog.run() == Gtk.ResponseType.OK else None
        dialog.destroy()
        save(path)
