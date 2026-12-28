"""Small polygon editor shared by GTK 4 and Enterprise Linux 8 (GTK 3)."""

import math
import re
import time

import cairo
from ui_text import tr
from gi.repository import Gdk, GLib, Gtk

from delivery import GTK4
from drawing import outline


def pack(box, *widgets):
    for widget in widgets:
        if GTK4:
            box.append(widget)
        else:
            box.pack_start(widget, widget.get_hexpand(), True, 0)


def button(name, action, tip=None):
    field = Gtk.Button(label=name)
    field.connect("clicked", lambda *_: action())
    field.set_tooltip_text(tip or name)
    return field


def entry(value, width=10):
    field = Gtk.Entry()
    field.set_text(value)
    field.set_width_chars(width)
    return field


def confirm(owner, message, action, yes, local=None):
    choices = [(tr("Cancel"), None)]
    if local:
        choices.append((tr("Delete only here"), local))
    choices.append((action, yes))

    def choose(index):
        if 0 < index < len(choices):
            choices[index][1]()

    if GTK4:
        dialog = Gtk.AlertDialog(message=message, buttons=[label for label, _ in choices], cancel_button=0,
                                 default_button=0)

        def done(d, result):
            try:
                choose(d.choose_finish(result))
            except GLib.Error:
                return

        dialog.choose(owner, None, done)
    else:
        dialog = Gtk.MessageDialog(transient_for=owner, modal=True, text=message)
        for i, (label, _) in enumerate(choices):
            dialog.add_button(label, i)
        dialog.set_default_response(0)
        index = dialog.run()
        dialog.destroy()
        choose(index)


def pick(view, items, x, y):
    """Keep overlapping shapes in painter's order for cycling with Space."""
    ctx = cairo.Context(cairo.ImageSurface(cairo.FORMAT_A8, 1, 1))
    ctx.set_line_width(6)
    for item in reversed(items):
        outline(ctx, view, item)
        if ctx.in_fill(x, y) or ctx.in_stroke(x, y):
            yield item
        ctx.new_path()


def identity(item):
    return (item["cell"], item["element"], item["path"], item["kind"],
            tuple(tuple(t) for t in item.get("occurrence", ())))


def coordinate_text(dbu, pm):
    if not pm:
        return str(dbu)
    whole, fraction = divmod(abs(dbu) * pm, 1000000)
    return ("-" if dbu < 0 else "") + ("{}.{:06d}".format(whole, fraction)).rstrip("0").rstrip(".")


def coordinate_value(text, pm):
    text = text.strip()
    if not pm:
        if not re.fullmatch(r"[+-]?[0-9]{1,20}", text):
            raise ValueError()
        return int(text, 10)
    if len(text) > 36 or not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]{0,6})?|\.[0-9]{1,6})", text):
        raise ValueError()
    whole, _, fraction = text.lstrip("+-").partition(".")
    value, remainder = divmod(int(whole + fraction.ljust(6, "0"), 10), pm)
    if remainder:
        raise ValueError()
    return -value if text.startswith("-") else value


class Coordinates(Gtk.Window):
    """A bounded number of live entries even for an 8190-vertex boundary."""

    PAGE = 9

    def __init__(self, editor, info, occurrence=None):
        super().__init__(title=tr("Polygon vertices · Q"), modal=True, transient_for=editor.owner)
        self.set_destroy_with_parent(True)
        self.editor, self.info = editor, info
        self.occurrence = occurrence
        self.rows = [[str(x), str(y)] for x, y in info["points"]]
        self.pm = None
        self.start = self.focus = 0
        self.projected = []
        self.loading = False
        body = Gtk.Box(spacing=18)
        for side in ("start", "end", "top", "bottom"):
            getattr(body, "set_margin_" + side)(18)
        if GTK4:
            self.set_child(body)
        else:
            self.add(body)
        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.drawing = Gtk.DrawingArea()
        self.drawing.set_size_request(230, 185)
        self.drawing.set_tooltip_text(tr("Click a vertex to edit its coordinates."))
        if GTK4:
            self.drawing.set_draw_func(self.draw)
            gesture = Gtk.GestureClick.new()
            gesture.connect("pressed", lambda _, count, x, y: self.pick_vertex(x, y))
            self.drawing.add_controller(gesture)
        else:
            self.drawing.connect("draw", lambda w, c: self.draw(
                w, c, w.get_allocated_width(), w.get_allocated_height()))
            self.drawing.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
            self.drawing.connect("button-press-event", lambda _, event: self.pick_vertex(event.x, event.y))
        caption = "{}  ·  #{}\n{}/{}  ·  {:.10g} nm/DBU".format(
            info["cell"], info["element"], *info["layer"], editor.nm)
        self.confirmed = Gtk.CheckButton(label=tr("Apply to all instances\nand repetitions"))
        self.error = Gtk.Label(xalign=0, wrap=True, max_width_chars=30)
        pack(column, Gtk.Label(label=caption, xalign=0, wrap=True, max_width_chars=30),
             self.drawing, Gtk.Label(label=tr("Cell-local coordinates.\nThe last edge closes automatically."), xalign=0))
        self.microns = Gtk.CheckButton(label=tr("Coordinates in µm"))
        if editor.pm:
            self.microns.connect("toggled", self.switch_units)
            pack(column, self.microns)
        if occurrence:
            if GTK4:
                self.local = Gtk.CheckButton(label=tr("Only here"))
                self.confirmed.set_group(self.local)
            else:
                self.local = Gtk.RadioButton.new_with_label_from_widget(None, tr("Only here"))
                self.confirmed = Gtk.RadioButton.new_with_label_from_widget(self.local, tr("All placements"))
            self.local.set_active(True)
            self.local.set_tooltip_text(tr("Separate the selected occurrence. Shared cells may be copied."))
            pack(column, self.local, self.confirmed)
        elif info["referenced"] or info["repeated"]:
            pack(column, self.confirmed)
        else:
            self.confirmed.set_active(True)
        pack(column, self.error)
        grid = Gtk.Grid(column_spacing=6, row_spacing=5)
        self.entries = []
        self.headers = [Gtk.Label(label=title) for title in ("#", "X (DBU)", "Y (DBU)")]
        for i, title in enumerate(self.headers):
            grid.attach(title, i, 0, 1, 1)
        for i in range(self.PAGE):
            fields = [Gtk.Label(width_chars=5, xalign=1), entry("", 12), entry("", 12),
                      button("+", lambda i=i: self.insert(i), tr("Insert vertex after")),
                      button("−", lambda i=i: self.remove(i), tr("Remove vertex"))]
            self.entries.append(fields)
            for j, field in enumerate(fields):
                grid.attach(field, j, i+1, 1, 1)
                if j in (1, 2):
                    field.connect("changed", self.changed, i, j-1)
                    field.connect("activate", lambda *_: self.submit())
                    field.connect("notify::has-focus", self.focus_row, i)
                    if GTK4:
                        focus = Gtk.EventControllerFocus.new()
                        focus.connect("enter", lambda _, i=i: self.select(i))
                        field.add_controller(focus)
        self.prev = button("‹", lambda: self.page(self.start-self.PAGE), tr("Previous vertices"))
        self.next = button("›", lambda: self.page(self.start+self.PAGE), tr("Next vertices"))
        self.count = Gtk.Label()
        self.apply = button(tr("Apply"), self.submit)
        actions = Gtk.Box(spacing=6)
        pack(actions, self.prev, self.count, self.next, Gtk.Label(hexpand=True),
             button(tr("Cancel"), self.dismiss), self.apply)
        grid.attach(actions, 0, self.PAGE+1, 5, 1)
        pack(body, column, grid)
        if not GTK4:
            self.show_all()
        self.page(0)
        if GTK4:
            keys = Gtk.EventControllerKey.new()
            keys.connect("key-pressed", lambda _, key, *_args: self.shortcut(key))
            self.add_controller(keys)
        else:
            self.connect("key-press-event", lambda _, event: self.shortcut(event.keyval))
        self.connect("close-request" if GTK4 else "delete-event", lambda *_: self.dismiss())

    def shortcut(self, key):
        return self.dismiss() if key == Gdk.KEY_Escape else False

    def dismiss(self):
        if not self.editor.pending and self.editor.dialog is self:
            self.set_focus(None)
            self.editor.dialog = None
            self.destroy()
            self.editor.owner.canvas.grab_focus()
        return True

    def pick_vertex(self, x, y):
        if not self.projected or len(self.projected) != len(self.rows):
            return
        def distance(i):
            a, b = self.projected[i]
            return (x - a)**2 + (y - b)**2
        k = min(range(len(self.projected)), key=distance)
        if k // self.PAGE != self.start // self.PAGE:
            self.page((k // self.PAGE) * self.PAGE)
        self.select(k - self.start)
        field = self.entries[k - self.start][1]
        field.grab_focus()
        field.select_region(0, -1)

    def page(self, start):
        self.start = max(0, min(start, ((len(self.rows)-1)//self.PAGE)*self.PAGE))
        self.loading = True
        for i, fields in enumerate(self.entries):
            k = self.start + i
            for field in fields:
                field.set_visible(k < len(self.rows))
            if k < len(self.rows):
                fields[0].set_text(str(k+1))
                fields[1].set_text(self.rows[k][0])
                fields[2].set_text(self.rows[k][1])
                fields[3].set_sensitive(len(self.rows) < 8190)
                fields[4].set_sensitive(len(self.rows) > 3)
        self.loading = False
        self.prev.set_sensitive(self.start > 0)
        self.next.set_sensitive(self.start+self.PAGE < len(self.rows))
        self.count.set_text("{}–{} / {}".format(self.start+1, min(len(self.rows), self.start+self.PAGE), len(self.rows)))
        self.error.set_text("")
        self.select(max(0, min(self.focus - self.start, self.PAGE - 1, len(self.rows) - self.start - 1)))

    def focus_row(self, field, _, i):
        if field.has_focus():
            self.select(i)

    def select(self, i):
        self.focus = self.start+i
        for index, fields in enumerate(self.entries):
            number = str(self.start + index + 1)
            if i == index:
                fields[0].set_markup("<b>▸ " + number + "</b>")
            else:
                fields[0].set_text(number)
        self.drawing.queue_draw()

    def changed(self, field, i, axis):
        if not self.loading:
            self.rows[self.start+i][axis] = field.get_text()
            self.error.set_text("")
            self.select(i)

    def parsed(self):
        try:
            values = [[coordinate_value(v, self.pm) for v in p] for p in self.rows]
            if all(-(2**63) <= v < 2**63 for p in values for v in p):
                return values
        except ValueError:
            pass
        return None

    def invalid(self):
        self.error.set_text(tr("Enter µm on the DBU grid (up to six decimals).") if self.pm
                            else tr("Use integer coordinates in DBU."))

    def switch_units(self, control):
        if control.get_active() == bool(self.pm):
            return
        points = self.parsed()
        if not points:
            control.set_active(bool(self.pm))
            self.invalid()
            return
        self.pm = self.editor.pm if control.get_active() else None
        self.rows = [[coordinate_text(v, self.pm) for v in p] for p in points]
        for header, axis in zip(self.headers[1:], "XY"):
            header.set_text("{} ({})".format(axis, "µm" if self.pm else "DBU"))
        self.page(self.start)

    def insert(self, i):
        points = self.parsed()
        if not points:
            self.invalid()
            return
        k = self.start+i
        a, b = points[k], points[(k+1) % len(points)]
        def mid(u, v):
            value = u + v
            return value // 2 if value >= 0 else -((-value) // 2)
        self.rows.insert(k+1, [coordinate_text(mid(u, v), self.pm) for u, v in zip(a, b)])
        self.page(((k+1)//self.PAGE)*self.PAGE)
        self.entries[k+1-self.start][1].grab_focus()

    def remove(self, i):
        if len(self.rows) > 3:
            self.rows.pop(self.start+i)
            self.page(self.start)

    def draw(self, _, ctx, width, height):
        self.projected = []
        ctx.set_source_rgb(.046, .078, .124)
        ctx.paint()
        points = self.parsed()
        if not points:
            return
        x, y = zip(*points)
        left, top = min(x), max(y)
        w, h = max(x)-left, top-min(y)
        scale = min((width-46)/max(w, 1), (height-46)/max(h, 1))
        xy = [((width-w*scale)/2+(a-left)*scale, (height-h*scale)/2+(top-b)*scale) for a, b in points]
        self.projected = xy
        for p in xy:
            ctx.line_to(*p)
        ctx.close_path()
        ctx.set_source_rgba(.3, .85, 1, .3)
        ctx.fill_preserve()
        ctx.set_source_rgb(.3, .85, 1)
        ctx.stroke()
        for i, (u, v) in enumerate(xy):
            if len(xy) > 80 and i != self.focus:
                continue
            ctx.set_source_rgb(*((1, .84, .2) if i == self.focus else (1, 1, 1)))
            ctx.arc(u, v, 4 if i == self.focus else 2.5, 0, 2*math.pi)
            ctx.fill()
            if len(xy) <= 18 or i == self.focus:
                ctx.move_to(u-4, v-7)
                ctx.show_text(str(i+1))

    def submit(self):
        points = self.parsed()
        if not points:
            self.invalid()
        elif self.occurrence and self.local.get_active():
            self.editor.apply("replace", self.info, points, occurrence=self.occurrence)
        elif not self.confirmed.get_active():
            self.error.set_text(tr("Confirm the shared definition first."))
        else:
            self.editor.apply("replace", self.info, points)


class PolygonEditor:
    def __init__(self, owner):
        self.owner = owner
        self.pending = False
        self.dialog = None
        bind = owner.labels.bind

        def tool(title, action, tip=None):
            return bind(button("", action), label=title, tooltip_text=tip or title)

        self.toggle = bind(Gtk.ToggleButton(), label="Polygon", tooltip_text="Draw a polygon (P)")
        self.toggle.connect("toggled", self.mode)
        self.bar = Gtk.Box(spacing=6)
        if not GTK4:
            self.bar.set_no_show_all(True)
        self.layer = entry("1/0", 10)
        bind(self.layer, tooltip_text="Drawing layer/datatype, e.g. 7/0")
        self.layer.connect("activate", lambda *_: self.owner.canvas.grab_focus())
        self.count = Gtk.Label()
        self.finish = tool("Finish", self.complete, "Enter or double-click to close")
        self.actions = [
            tool("Vertices (Q)", self.properties),
            tool("Delete", lambda: self.properties(True), "Delete polygon"),
            tool("Undo", lambda: self.request("undo"), "Ctrl+Z"),
            tool("Redo", lambda: self.request("redo"), "Ctrl+Shift+Z"),
            tool("Save copy…", owner.save_copy if GTK4 else owner.copy, "Ctrl+S"),
        ]
        self.tools = [bind(Gtk.Label(), label="Layer"), self.layer, self.count, self.finish,
                      tool("Remove last", self.pop), tool("Cancel", self.cancel)]
        pack(self.bar, *(self.tools + self.actions))
        self.reset()

    @property
    def active(self):
        return self.toggle.get_active()

    @property
    def cell(self):
        return self.owner.cell if GTK4 else self.owner.cells.get_active_text()

    @property
    def nm(self):
        return self.owner.canvas.nm if GTK4 else self.owner.nm

    @property
    def view(self):
        return self.owner.canvas.view if GTK4 else self.owner.camera

    @property
    def scene(self):
        return self.owner.canvas if GTK4 else self.owner

    def reset(self, report=None):
        self.pm = (report or {}).get("dbu_pm")
        self.read_only = (report or {}).get("read_only", False)
        self.references = {target for c in (report or {}).get("cells", []) for target in c["dependencies"]}
        self.points, self.candidates = [], []
        self.revision = self.cycle = 0
        self.modified = self.undo = self.redo = self.pending = False
        self.pointer = self.last = self.focus = None
        self.cancel()
        self.update()

    def text(self, message):
        if GTK4:
            self.owner._detail(message)
        else:
            self.owner.status.set_text(message)

    def ask_discard(self, proceed):
        if self.pending:
            return
        if self.modified or self.points:
            confirm(self.owner, tr("Discard unsaved polygons? Save a layout copy first to keep edits."),
                    tr("Discard"), proceed)
        else:
            proceed()

    def close(self, *_):
        if not self.modified and not self.points and not self.pending:
            return False
        self.ask_discard(self.owner.destroy)
        return True

    def mode(self, *_):
        self.marker = None
        self.points, self.pointer, self.last = [], None, None
        self.candidates = []
        if self.active:
            if self.read_only or not self.owner.path or self.pending:
                self.cancel()
                return
            selected = self.scene.selected
            if GTK4:
                self.owner.cancel_svg()
                self.owner.lookup_action("ruler").change_state(GLib.Variant("b", False))
                visible = sorted(self.owner.nav.visible_layers)
            else:
                self.owner.clip.set_active(False)
                visible = [b.pair for b in self.owner.layers.get_children() if b.get_active()]
            pair = selected["layer"] if selected else (visible or [(1, 0)])[0]
            self.layer.set_text("{}/{}".format(*pair))
            self.text(tr("Click vertices · Shift for H/V · Double-click or Enter to finish · Esc to cancel"))
        else:
            self.text("")
        self.scene.selected = None
        self.owner.canvas.grab_focus()
        self.owner.canvas.queue_draw()
        self.update()

    def cancel(self):
        self.marker = None
        self.toggle.set_active(False)

    def relabel(self):
        if self.scene.selected:
            self.select(self.scene.selected)
        elif self.active:
            self.text(tr("Click vertices · Shift for H/V · Double-click or Enter to finish · Esc to cancel"))
        elif GTK4 and self.scene.clipping:
            self.text(tr("Drag to export visible layers · Esc to cancel"))
        elif GTK4 and self.scene.measure and not self.scene.end:
            self.text(tr("From {} DBU   ·   Choose an endpoint").format(self.scene.start)
                      if self.scene.start else tr("Click two points to measure"))
        self.update()

    def can_switch(self):
        if self.points:
            self.text(tr("Finish this polygon first or press Esc to discard it."))
            self.owner.canvas.grab_focus()
            return False
        return not self.pending

    def update(self):
        polygon = self.scene.selected and self.scene.selected["kind"] == "polygon"
        flags = [polygon, polygon, self.undo, self.redo, self.modified]
        for item, visible in zip(self.actions, flags):
            item.set_visible(bool(visible) and not self.active)
        for item in self.tools:
            item.set_visible(self.active)
        self.count.set_text(tr("{} vertices").format(len(self.points)))
        self.finish.set_sensitive(len(self.points) >= 3)
        self.bar.set_visible(not self.read_only and bool(self.active or any(flags)))
        self.bar.set_sensitive(not self.pending)
        self.toggle.set_sensitive(not self.pending and not self.read_only and bool(self.owner.path))

    def key(self, key, mods):
        if not self.owner.path or self.pending or (GTK4 and self.owner.busy):
            return False
        if self.read_only and key not in (Gdk.KEY_space, Gdk.KEY_Escape):
            return False
        if mods & Gdk.ModifierType.CONTROL_MASK:
            if key in (Gdk.KEY_z, Gdk.KEY_Z, Gdk.KEY_y):
                redo = key == Gdk.KEY_y or bool(mods & Gdk.ModifierType.SHIFT_MASK)
                if self.points:
                    if not redo:
                        self.pop()
                elif (self.redo if redo else self.undo):
                    self.request("redo" if redo else "undo")
                return True
            if key == Gdk.KEY_s:
                (self.owner.save_copy if GTK4 else self.owner.copy)()
                return True
            return False
        if key in (Gdk.KEY_p, Gdk.KEY_P):
            self.toggle.set_active(True)
        elif key in (Gdk.KEY_q, Gdk.KEY_Q):
            self.properties()
        elif key in (Gdk.KEY_BackSpace, Gdk.KEY_Delete):
            if self.active:
                self.pop()
            else:
                self.properties(True)
        elif key == Gdk.KEY_space and self.candidates and not self.active:
            self.cycle = (self.cycle + 1) % len(self.candidates)
            self.select(self.candidates[self.cycle])
        elif key == Gdk.KEY_Escape and self.active:
            self.cancel()
        elif key == Gdk.KEY_Escape and self.marker:
            self.marker = None
            self.owner.canvas.queue_draw()
        elif key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and self.active:
            self.complete()
        else:
            return False
        return True

    def select(self, item):
        self.scene.selected = item
        if item:
            kind = tr(item["kind"].title())
            if item["text"]:
                kind += " " + item["text"]
            text = "{} · {}/{} · {}".format(kind, *item["layer"], item["cell"])
            if not self.read_only:
                text += " #{}".format(item["element"])
                if item["path"] and item["path"] != item["cell"]:
                    text += " · " + item["path"]
                if item["kind"] == "polygon":
                    text += tr(" · Q vertices · Delete")
            if len(self.candidates) > 1:
                text += tr(" · Space for next")
            self.text(text + tr(" · Local {} DBU").format(item["local_bounds"]))
        else:
            self.text("")
        self.update()
        self.owner.canvas.queue_draw()

    def clicked(self, x, y, shift=False):
        if self.pending:
            return
        self.marker = None
        if not self.active:
            self.candidates = list(pick(self.view, self.scene.items, x, y))
            self.cycle = 0
            self.select(self.candidates[0] if self.candidates else None)
            return
        now = time.monotonic()
        self.hover(x, y, shift)
        if self.last and now-self.last[0] < .45 and math.hypot(x-self.last[1], y-self.last[2]) < 4:
            self.last = None
            self.complete()
            return
        self.last = now, x, y
        if len(self.points) >= 3:
            u, v = self.view.screen(*self.points[0])
            if math.hypot(u-x, v-y) <= 5:
                self.complete()
                return
        if len(self.points) < 8190 and self.pointer not in self.points:
            self.points.append(self.pointer)
            self.update()
        self.owner.canvas.queue_draw()

    def hover(self, x, y, shift):
        a, b = self.view.world(x, y)
        if shift and self.points:
            u, v = self.points[-1]
            if abs(u-a) > abs(v-b):
                b = v
            else:
                a = u
        self.pointer = a, b
        self.owner.canvas.queue_draw()

    def pop(self):
        if self.points:
            self.points.pop()
            self.last = None
            self.update()
            self.owner.canvas.queue_draw()

    def draw(self, ctx):
        selected = self.scene.selected
        if not self.read_only and selected and selected["kind"] == "polygon" and len(selected["points"]) <= 64:
            ctx.save()
            ctx.new_path()
            for point in selected["points"]:
                x, y = self.view.screen(*point)
                ctx.rectangle(x-3, y-3, 6, 6)
            ctx.set_source_rgb(1, 1, 1)
            ctx.fill_preserve()
            ctx.set_source_rgb(.06, .09, .14)
            ctx.set_line_width(1)
            ctx.stroke()
            ctx.restore()
        if self.marker and self.marker[0] == self.cell:
            bounds = self.marker[1]
            a, b = self.view.screen(*bounds[:2]), self.view.screen(*bounds[2:])
            ctx.save()
            ctx.new_path()
            ctx.rectangle(a[0]-4, b[1]-4, b[0]-a[0]+8, a[1]-b[1]+8)
            ctx.set_source_rgb(.06, .09, .14)
            ctx.set_line_width(4)
            ctx.stroke_preserve()
            ctx.set_source_rgb(1, .36, .39)
            ctx.set_dash([5, 3])
            ctx.set_line_width(2)
            ctx.stroke()
            ctx.restore()
        if not self.active or not self.points:
            return
        ctx.save()
        pts = [self.view.screen(*p) for p in self.points]
        ctx.new_path()
        for p in pts:
            ctx.line_to(*p)
        if self.pointer:
            ctx.line_to(*self.view.screen(*self.pointer))
        ctx.set_source_rgba(.28, .85, 1, .33)
        ctx.fill_preserve()
        ctx.set_source_rgb(1, 1, 1)
        ctx.set_line_width(1.5)
        ctx.stroke()
        if len(pts) > 1 and self.pointer:
            ctx.set_dash([4, 4])
            ctx.move_to(*self.view.screen(*self.pointer))
            ctx.line_to(*pts[0])
            ctx.stroke()
        for i, p in enumerate(pts):
            ctx.arc(*p, 5 if i == 0 else 3, 0, 2*math.pi)
            ctx.fill()
        ctx.restore()

    def properties(self, delete=False):
        item = self.scene.selected
        if self.read_only or self.pending or self.dialog or not item or item["kind"] != "polygon":
            return
        self.pending = True

        def ready(info, error):
            self.pending = False
            if error:
                self.text(error)
            elif not self.scene.selected or identity(self.scene.selected) != identity(item):
                return
            elif delete:
                if item.get("occurrence"):
                    message = tr("Delete this polygon and its properties? Only here keeps the other placements unchanged.")
                    confirm(self.owner, message, tr("Delete everywhere"),
                            lambda: self.apply("delete", info),
                            lambda: self.apply("delete", info, occurrence=item["occurrence"]))
                elif info["referenced"] or info["repeated"] or info["properties"]:
                    message = tr("Delete polygon and its properties in every placement of {}?").format(info["cell"])
                    confirm(self.owner, message, tr("Delete"), lambda: self.apply("delete", info))
                else:
                    self.apply("delete", info)
            else:
                self.dialog = Coordinates(self, info, item.get("occurrence"))
                self.dialog.present()

        self.owner.engine.request("polygon_info", ready, cell=item["cell"], element=item["element"])

    def complete(self):
        if len(self.points) < 3 or self.pending or not self.cell:
            return
        try:
            fields = self.layer.get_text().split("/")
            if any(not re.fullmatch(r"[0-9]{1,10}", v.strip()) for v in fields):
                raise ValueError()
            layer = [int(v) for v in fields]
            if len(layer) != 2 or any(not 0 <= n <= 2**32-1 for n in layer):
                raise ValueError()
        except ValueError:
            self.text(tr("Enter layer/datatype, for example 7/0"))
            return
        info = dict(layer=layer, cell=self.cell, referenced=self.cell in self.references)
        if info["referenced"]:
            confirm(self.owner, tr("Change every placement of {}?").format(self.cell), tr("Apply to all"),
                    lambda: self.apply("add", info, self.points))
        else:
            self.apply("add", info, self.points)

    def apply(self, action, info, points=None, occurrence=None):
        change = dict(action=action, cell=info["cell"], layer=info["layer"])
        if action != "add":
            change.update(element=info["element"], expected=info["points"])
        if points is not None:
            change["points"] = points
        if occurrence is not None:
            self.request("edit_polygon", change=change, occurrence=occurrence)
        else:
            self.request("edit_polygon", change=change,
                         confirm_shared=bool(info.get("referenced") or info.get("repeated")))

    def request(self, op, **fields):
        if self.read_only or self.pending or (GTK4 and self.owner.busy):
            return
        self.pending = True
        if self.dialog:
            self.dialog.set_focus(None)
            self.dialog.set_sensitive(False)
        if GTK4:
            self.owner._busy(True)
        else:
            self.owner.set_sensitive(False)
        self.update()

        def done(report, error):
            self.pending = False
            if GTK4:
                self.owner._busy(False)
            else:
                self.owner.set_sensitive(True)
            self.update()
            if error:
                if self.dialog:
                    self.dialog.set_sensitive(True)
                    self.dialog.error.set_text(error)
                else:
                    self.text(error)
                return
            if self.dialog:
                self.dialog.dismiss()
            self.cancel()
            self.revision, self.modified = report["revision"], report["modified"]
            self.undo, self.redo = report["can_undo"], report["can_redo"]
            selected = self.scene.selected
            self.candidates, self.scene.selected = [], None
            if report["focus_element"] is not None:
                path = report.get("focus_occurrence") or (selected["path"] if selected else None)
                self.focus = report["focus_cell"], report["focus_element"], path
            else:
                self.focus = None
            if "instance" in report:
                self.references = {target for c in report["cells"] for target in c["dependencies"]}
            if GTK4:
                known = self.owner.canvas.colors
                visible = self.owner.nav.visible_layers
                self.owner.nav.cells = {c["name"]: c for c in report["cells"]}
                if "instance" in report:
                    self.owner.nav.count.set_text("{:,}".format(len(self.owner.nav.cells)))
                    self.owner.nav._filter()
                    if self.cell not in self.owner.nav.cells:
                        self.owner.choose_cell(report["top_cells"][0])
                self.scene.bounds = self.owner.nav.cells[self.cell]["bounds"]
            else:
                known = self.owner.colors
                visible = {b.pair for b in self.owner.layers.get_children() if b.get_active()}
                self.owner.bounds = {c["name"]: c["bounds"] for c in report["cells"]}
                if "instance" in report:
                    previous = self.cell
                    active = previous if previous in self.owner.bounds else report["top_cells"][0]
                    names = sorted(self.owner.bounds)
                    # Updating the list of variants must not fit the entire chip
                    # while the user is editing one corner at high zoom.
                    cells = self.owner.cells
                    cells.handler_block(self.owner.cell_handler)
                    try:
                        cells.remove_all()
                        for name in names:
                            cells.append_text(name)
                        cells.set_active(names.index(active))
                    finally:
                        cells.handler_unblock(self.owner.cell_handler)
                    if previous != active:
                        self.owner.fit(cells)
            change = fields.get("change", {})
            for layer in report["layers"]:
                tag = layer["number"], layer["datatype"]
                added = change.get("action") == "add" and tag == tuple(change["layer"])
                layer["visible"] = tag in visible or added or (tag not in known and layer.get("visible", True))
            self.owner.apply_layer_view(report)
            self.update()
            self.owner.canvas.grab_focus()

        self.owner.engine.request(op, done, revision=self.revision, **fields)

    def displayed(self, items):
        if self.focus:
            cell, index, path = self.focus
            matches = [i for i in items if (i["cell"], i["element"]) == (cell, index)
                       and i["kind"] == "polygon"]
            if isinstance(path, list):
                match = next((i for i in matches if i.get("occurrence") == path), None)
            else:
                match = next((i for i in matches if i["path"] == path), matches[0] if matches else None)
            self.focus = None
            self.select(match)
        elif self.scene.selected:
            # Resizing to show the toolbar must not erase a pick or change the selected instance.
            key = identity(self.scene.selected)
            wanted = {identity(i) for i in self.candidates}
            wanted.add(key)
            live = {identity(i): i for i in items if identity(i) in wanted}
            self.candidates = [live[identity(i)] for i in self.candidates if identity(i) in live]
            self.cycle = next((j for j, i in enumerate(self.candidates) if identity(i) == key), 0)
            if key not in live:
                self.candidates = []
            self.select(live.get(key))
        self.update()
