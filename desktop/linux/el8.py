#!/usr/bin/python3 -B
"""GTK 3 shell for Enterprise Linux 8's system Python. No wheel required."""
# ruff: noqa: E402  GI versions must be set before importing the widgets.

import argparse
import json
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_foreign("cairo")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango
from start import welcome
from ui_text import Labels, language, tr

from delivery import AreaDialog, CopyDialog, layer_dialog, marker_dialog, open_document
from drawing import Camera, LayerFilter, layer_rgb, draw_clip, draw_grid, draw_items, draw_swatch
from engine import EXAMPLE, INVERTER, Engine
from polygons import PolygonEditor


class Viewer(Gtk.Window):
    def __init__(self, smoke):
        super().__init__(title="layouttk · EL8")
        self.set_icon_from_file(str(Path(__file__).resolve().with_name("layouttk.png")))
        self.set_default_size(980, 660)
        self.smoke = smoke
        self.result = 1 if smoke else 0
        self.engine = Engine()
        self.connect("destroy", self.shutdown)
        self.camera = Camera(1, 1)
        self.items, self.bounds, self.colors = [], {}, {}
        self.generation = 0
        self.truncated = False
        self.nm, self.drag = 1, None
        self.path, self.selected = None, None
        self.complete_controls = []
        self.labels = Labels()
        bind = self.labels.bind
        shell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(shell)
        self.pages = Gtk.Stack()
        shell.pack_start(self.pages, True, True, 0)
        self.pages.add_named(welcome(self.labels, self.start_action), "welcome")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.pages.add_named(box, "view")
        toolbar = Gtk.Box(spacing=5, margin=6)
        box.pack_start(toolbar, False, False, 0)

        def menu(title):
            field = bind(Gtk.MenuButton(), label=title)
            items = Gtk.Menu()
            field.set_popup(items)
            toolbar.pack_start(field, False, False, 0)
            return items

        def item(items, title, action, full=False):
            field = bind(Gtk.MenuItem(), label=title)
            field.connect("activate", action)
            if full:
                self.complete_controls.append(field)
            items.append(field)
            field.show()

        def tool(title, action, tip=None):
            field = bind(Gtk.Button(), label=title, tooltip_text=tip or title)
            field.connect("clicked", action)
            toolbar.pack_start(field, False, False, 0)
            return field

        files = menu("File")
        item(files, "New layout (1 nm grid)", lambda _: self.load(None))
        item(files, "Open selected layers…   Ctrl+Shift+L", lambda _: self.choose(selected_layers=True))
        item(files, "Save layout copy…", self.copy, True)
        item(files, "Export 3D HTML…", lambda _: self.view_3d(export=True))
        if EXAMPLE.is_file():
            item(files, "Open photonics example", lambda _: self.load(EXAMPLE))
        if INVERTER.is_file():
            item(files, "Edit inverter example", lambda _: self.load(INVERTER, 13))
        tool("Open", self.choose, "Open layout (Ctrl+O)")
        maintenance = menu("Maintenance")
        item(maintenance, "Check GDSII export", lambda _: self.check("gds"), True)
        item(maintenance, "Check OASIS export", lambda _: self.check("oas"), True)
        item(maintenance, "Compare with…", lambda _: self.choose(compare=True), True)
        for title, op in (("Doctor", "doctor"), ("Preview repair", "repair"),
                          ("Preview optimization", "optimize")):
            item(maintenance, title, lambda _, command=op: self.engine.request(command, self.report), True)
        item(maintenance, "Load markers (.lyrdb)…", lambda _: marker_dialog(self, self.status.set_text))
        views = menu("Layer view (.lyp)")
        for title, action in (("Load layer view…", "load"), ("Save layer view…", "save"),
                              ("Reset layer view", "reset")):
            item(views, title, lambda source, name=action: self.layer_view(source, name))

        self.cells = Gtk.ComboBoxText()
        for renderer in self.cells.get_cells():
            renderer.set_property("ellipsize", Pango.EllipsizeMode.MIDDLE)
            renderer.set_property("width-chars", 10)
            renderer.set_property("max-width-chars", 24)
        self.cell_handler = self.cells.connect("changed", self.fit)
        toolbar.pack_start(self.cells, True, True, 0)
        tool("Fit", self.fit)
        tool("Area…", self.enter_area, "Go to area or export SVG by DBU coordinates (Ctrl+J)")
        self.clip = bind(Gtk.ToggleButton(), label="SVG Clip",
                         tooltip_text="Drag to export visible layers (Ctrl+3)")
        self.clip_box = None
        self.connect("key-press-event", self.escape)
        toolbar.pack_start(self.clip, False, False, 0)
        tool("3D", self.view_3d, "Open visible layers in a local 3D view (Ctrl+4)")
        for control in self.complete_controls:
            control.set_sensitive(False)
        box.pack_start(Gtk.Separator(), False, False, 0)
        body = Gtk.Box()
        box.pack_start(body, True, True, 0)
        scroll = Gtk.ScrolledWindow()
        scroll.set_size_request(180, -1)
        self.layers = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        scroll.add(self.layers)
        sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5, margin=6)
        controls = Gtk.Box(spacing=4)
        self.layer_search = bind(
            Gtk.SearchEntry(), placeholder_text="Layer or name",
            tooltip_text="Layer numbers, pairs or names, e.g. 1/0 1/10 1/99. Enter shows only matches.")
        self.layer_search.set_width_chars(16)
        self.layer_search.connect("changed", self._filter_layers)
        self.layer_search.connect("activate", self._isolate)
        self.layer_buttons = []
        title = Gtk.Box(spacing=8, margin=4)
        title.pack_start(bind(Gtk.Label(xalign=0), label="Layers"), True, True, 0)
        self.layer_count = Gtk.Label()
        title.pack_end(self.layer_count, False, False, 0)
        sidebar.pack_start(title, False, False, 0)
        for show in (True, False):
            button = Gtk.Button()
            button.connect("clicked", lambda _, active=show: self.toggle_all(active))
            self.layer_buttons.append(button)
            controls.pack_start(button, True, True, 0)
        sidebar.pack_start(controls, False, False, 0)
        sidebar.pack_start(self.layer_search, False, False, 0)
        sidebar.pack_start(scroll, True, True, 0)
        body.pack_start(sidebar, False, False, 0)
        self.canvas = Gtk.DrawingArea()
        self.canvas.set_can_focus(True)
        body.pack_start(self.canvas, True, True, 0)
        self.canvas.add_events(
            Gdk.EventMask.SCROLL_MASK
            | Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
        )
        for signal, callback in (
            ("draw", self.draw),
            ("size-allocate", self.resize),
            ("scroll-event", self.zoom),
            ("button-press-event", self.start),
            ("motion-notify-event", self.pan),
            ("button-release-event", self.stop),
        ):
            self.canvas.connect(signal, callback)
        self.status = Gtk.Label(xalign=0, hexpand=True, selectable=True, ellipsize=Pango.EllipsizeMode.END)
        self.editor = PolygonEditor(self)
        self.clip.connect("toggled", self.toggle_clip)
        toolbar.pack_start(self.editor.toggle, False, False, 0)
        box.pack_start(self.editor.bar, False, False, 4)
        box.reorder_child(self.editor.bar, 2)
        self.connect("delete-event", self.editor.close)
        bottom = Gtk.Box(spacing=8, margin=6)
        bottom.pack_start(self.status, True, True, 6)
        self.locale = Gtk.MenuButton(label="English / 中文")
        languages = Gtk.Menu()
        self.choices = {}
        group = None
        for tag, title in (("system", "System default"), ("en", "English"), ("zh-CN", "简体中文")):
            choice = Gtk.RadioMenuItem.new_with_label_from_widget(group, tr(title))
            group = choice
            self.choices[tag] = choice
            choice.set_active(tag == language())
            languages.append(choice)
        for tag, choice in self.choices.items():
            choice.connect("toggled", self.language_changed, tag)
        languages.show_all()
        self.locale.set_popup(languages)
        bottom.pack_end(self.locale, False, False, 0)
        shell.pack_start(Gtk.Separator(), False, False, 0)
        shell.pack_start(bottom, False, False, 0)
        self.drag_dest_set(Gtk.DestDefaults.ALL, [], Gdk.DragAction.COPY)
        self.drag_dest_add_uri_targets()
        self.connect("drag-data-received", self.dropped)

    def dropped(self, widget, context, x, y, data, info, timestamp):
        uris = data.get_uris()
        path = Gio.File.new_for_uri(uris[0]).get_path() if uris else None
        if path:
            self.load(path)
        else:
            self.status.set_text(tr("Choose a local file."))

    def start_action(self, action):
        if action in ("open", "open-layers"):
            self.choose(selected_layers=action == "open-layers")
        elif action == "new":
            self.load(None)
        elif action == "example":
            self.load(EXAMPLE)
        elif action == "inverter":
            self.load(INVERTER, 13)

    def language_changed(self, choice, tag):
        if choice.get_active() and tag != language():
            self.switch_language(tag)

    def switch_language(self, tag, save=True):
        saved = self.labels.switch(tag, save)
        self.choices[tag].set_active(True)
        self.choices["system"].set_label(tr("System default"))
        if self.path:
            self.set_document_title()
            self._filter_layers()
            self.status.set_text(self.summary())
            self.editor.relabel()
        if not saved:
            self.status.set_text(tr("Could not save this preference. The change applies to this session only."))

    def set_document_title(self):
        prefix = tr("Selected layers · Read-only · ") if self.editor.read_only else ""
        self.set_title(prefix + Path(self.path).name + " — layouttk · EL8")

    def summary(self):
        if self.truncated:
            return tr("Partial preview · zoom in")
        return tr("{} items · {} nm/DBU").format(len(self.items), self.nm)

    def shutdown(self, *_):
        self.engine.close()
        Gtk.main_quit()

    def toggle_clip(self, control):
        if control.get_active():
            if not self.editor.can_switch():
                control.set_active(False)
                return
            self.editor.cancel()
            self.selected = None
            self.editor.candidates = []
            self.editor.update()
            self.canvas.queue_draw()
        self.canvas.grab_focus()

    def choose(self, button=None, compare=False, selected_layers=False):
        dialog = Gtk.FileChooserDialog(
            title=tr("Open selected layers") if selected_layers else tr("Choose layout"),
            transient_for=self, action=Gtk.FileChooserAction.OPEN
        )
        dialog.add_buttons(
            tr("Cancel"), Gtk.ResponseType.CANCEL, tr("Open"), Gtk.ResponseType.OK
        )
        if dialog.run() == Gtk.ResponseType.OK:
            path = dialog.get_filename()
            if compare:
                self.engine.request(
                    "compare", self.report, path=path, cell=self.cells.get_active_text()
                )
            else:
                self.load(path, selected_layers=selected_layers)
        dialog.destroy()

    def check(self, target):
        self.engine.request("check", self.report, to=target)

    def report(self, data, error):
        text = error or json.dumps(data, indent=2, ensure_ascii=False)
        dialog = Gtk.Dialog(title=tr("layouttk report"), transient_for=self)
        dialog.add_button(tr("Close"), Gtk.ResponseType.CLOSE)
        view = Gtk.TextView(editable=False, monospace=True)
        view.get_buffer().set_text(text)
        scroll = Gtk.ScrolledWindow()
        scroll.add(view)
        dialog.get_content_area().add(scroll)
        dialog.set_default_size(720, 480)
        dialog.show_all()
        dialog.run()
        dialog.destroy()

    def load(self, path, select_element=None, selected_layers=False):
        self.editor.ask_discard(lambda: self._load(path, select_element, selected_layers))

    def _load(self, path, select_element=None, selected_layers=False):
        self.status.set_text(tr("Opening…"))
        self.set_sensitive(False)
        self.generation += 1

        def result(data, error):
            self.set_sensitive(True)
            if not error:
                self.path, self.selected = path or "Untitled.gds", None
            self.opened(data, error)
            if not error and select_element is not None and not self.editor.read_only:
                self.editor.focus = (self.cells.get_active_text(), select_element, None)
            if path is None and not error:
                self.editor.toggle.set_active(True)

        open_document(self, path, selected_layers, result,
                      lambda active: self.set_sensitive(not active), self.status.set_text)

    def copy(self, *_):
        if self.path and not self.editor.read_only and not self.engine.running and self.editor.can_switch():
            CopyDialog(self, self.path, self.selected, self.status.set_text).present()

    def opened(self, data, error):
        if error or not data["top_cells"]:
            self.status.set_text(error or tr("No top cells"))
            return
        self.last_area = None
        self.editor.reset(data)
        for control in self.complete_controls:
            control.set_sensitive(not self.editor.read_only)
        self.pages.set_visible_child_name("view")
        self.set_document_title()
        self.cells.remove_all()
        self.nm = data["dbu_nm"]
        self.bounds = {c["name"]: c["bounds"] for c in data["cells"]}
        for name in sorted(self.bounds):
            self.cells.append_text(name)
        self.layer_search.set_text("")
        self.apply_layer_view(data)
        self.cells.set_active(sorted(self.bounds).index(data["top_cells"][0]))

    def layer_view(self, _, action):
        if self.path and not self.engine.running:
            visible = [b.pair for b in self.layers.get_children() if b.get_active()]
            layer_dialog(self, action, visible, self.apply_layer_view, self.status.set_text,
                         lambda busy: self.set_sensitive(not busy))

    def apply_layer_view(self, data):
        for child in self.layers.get_children():
            self.layers.remove(child)
        self.colors = {}
        for i, row in enumerate(data["layers"]):
            pair = row["number"], row["datatype"]
            self.colors[pair] = layer_rgb(row, i)
            title = "{}/{} {}".format(*pair, row["name"] or "")
            toggle = Gtk.CheckButton()
            line = Gtk.Box(spacing=8, margin=2)
            swatch = Gtk.DrawingArea(valign=Gtk.Align.CENTER)
            swatch.set_size_request(14, 14)
            swatch.connect("draw", self.draw_layer, pair, toggle)
            line.pack_start(swatch, False, False, 0)
            line.pack_start(Gtk.Label(label=title, xalign=0, ellipsize=Pango.EllipsizeMode.END),
                            True, True, 0)
            toggle.add(line)
            toggle.get_accessible().set_name(title)
            toggle.set_tooltip_text(title)
            toggle.pair = pair
            toggle.layer_name = row["name"]
            toggle.set_active(row.get("visible", True))
            toggle.change_id = toggle.connect("toggled", self.refresh)
            self.layers.pack_start(toggle, False, False, 0)
        self.layers.show_all()
        self._filter_layers()
        self.refresh()

    def draw_layer(self, area, ctx, pair, toggle):
        draw_swatch(ctx, area.get_allocated_width(), area.get_allocated_height(),
                    self.colors[pair], toggle.get_active())

    def _filter_layers(self, *_):
        query = LayerFilter(self.layer_search.get_text())
        any_matches = False
        for toggle in self.layers.get_children():
            matched = query.matches(toggle.pair, toggle.layer_name)
            toggle.set_visible(matched)
            any_matches |= matched
        labels = (tr("Only"), tr("Hide")) if query.active else (tr("All"), tr("None"))
        for button, label in zip(self.layer_buttons, labels):
            button.set_label(label)
            button.set_sensitive(any_matches)

    def _isolate(self, *_):
        if LayerFilter(self.layer_search.get_text()).active:
            self.toggle_all(True)

    def toggle_all(self, active):
        toggles = self.layers.get_children()
        if not any(b.get_visible() for b in toggles):
            return
        for toggle in toggles:
            if active or toggle.get_visible():
                toggle.handler_block(toggle.change_id)
                toggle.set_active(active and toggle.get_visible())
                toggle.handler_unblock(toggle.change_id)
        self.refresh()
        self.canvas.grab_focus()

    def fit(self, control=None):
        name = self.cells.get_active_text()
        if name is not None:
            if control is self.cells:
                if self.editor.points:
                    if name != self.drawing_cell:
                        self.cells.set_active(sorted(self.bounds).index(self.drawing_cell))
                        self.editor.can_switch()
                    return
                self.last_area = None
                self.drawing_cell = name
                self.cells.set_tooltip_text(name)
                self.editor.cancel()
                self.selected = None
                self.editor.candidates = []
                self.items = []
            self.camera = self.camera.fit(self.bounds[name])
            self.refresh()

    def resize(self, widget, rect):
        first = min(self.camera.width, self.camera.height) <= 1
        self.camera = self.camera._replace(
            width=max(1, rect.width), height=max(1, rect.height)
        )
        # The launcher hides the canvas until the first open. Only now do we
        # know its real dimensions. Subsequent resizes must preserve zoom.
        if first and self.cells.get_active_text():
            self.fit()
        else:
            self.refresh()

    def start(self, widget, event):
        self.canvas.grab_focus()
        self.dragged = False
        self.drag = event.x, event.y

    def escape(self, widget, event):
        if (event.keyval in (Gdk.KEY_l, Gdk.KEY_L) and event.state & Gdk.ModifierType.CONTROL_MASK
                and event.state & Gdk.ModifierType.SHIFT_MASK):
            self.choose(selected_layers=True)
            return True
        if self.get_focus() is self.layer_search:
            if event.keyval == Gdk.KEY_Escape:
                self.layer_search.set_text("")
                self.canvas.grab_focus()
                return True
            return False
        if event.keyval == Gdk.KEY_o and event.state & Gdk.ModifierType.CONTROL_MASK:
            self.choose()
            return True
        if event.keyval == Gdk.KEY_n and event.state & Gdk.ModifierType.CONTROL_MASK:
            self.load(None)
            return True
        if not self.path:
            return False
        if self.get_focus() is not self.editor.layer and self.editor.key(event.keyval, event.state):
            return True
        if event.keyval == Gdk.KEY_j and event.state & Gdk.ModifierType.CONTROL_MASK:
            self.enter_area()
            return True
        if event.keyval == Gdk.KEY_3 and event.state & Gdk.ModifierType.CONTROL_MASK:
            self.clip.set_active(not self.clip.get_active())
            return True
        if event.keyval == Gdk.KEY_4 and event.state & Gdk.ModifierType.CONTROL_MASK:
            self.view_3d()
            return True
        if event.keyval == Gdk.KEY_Escape:
            self.clip.set_active(False)
            self.drag = self.clip_box = None
            self.canvas.queue_draw()
            return True
        return False

    def stop(self, widget, event):
        a, self.drag = self.drag, None
        self.clip_box = None
        self.canvas.queue_draw()
        if a and not self.dragged and not self.clip.get_active() and not self.engine.running:
            self.editor.clicked(event.x, event.y, event.state & Gdk.ModifierType.SHIFT_MASK)
        if not a or not self.clip.get_active():
            return
        window = self.camera.clip_window(a, (event.x, event.y))
        if window:
            self.export_svg(window)

    def enter_area(self, *_):
        if self.cells.get_active_text() and not self.engine.running and self.editor.can_switch():
            AreaDialog(self).present()

    def view_3d(self, *_, export=False):
        from native3d import open_view, save_html

        cell = self.cells.get_active_text()
        if not cell or self.engine.running or not self.editor.can_switch():
            return
        layers = [b.pair for b in self.layers.get_children() if b.get_active()]
        if not layers:
            self.status.set_text(tr("Select at least one layer before exporting."))
            return
        self.status.set_text(tr("Building 3D view…"))

        def ready(report, error):
            if error:
                self.status.set_text(error)
            elif not report:
                self.status.set_text("")
            elif export:
                self.status.set_text(tr("Saved 3D HTML"))
            else:
                self.status.set_text(tr("3D View"))
                open_view(self, report)

        if export:
            save_html(self, cell, self.camera.window, layers, ready)
        else:
            self.engine.view_3d(cell, self.camera.window, layers, ready)

    def export_svg(self, window):
        cell = self.cells.get_active_text()
        if not window or not cell:
            return
        self.last_area = cell, window
        layers = [b.pair for b in self.layers.get_children() if b.get_active()]
        if not layers:
            self.status.set_text(tr("Select at least one layer before exporting."))
            return
        dialog = Gtk.FileChooserDialog(title=tr("Save a new layered SVG"), transient_for=self,
                                       action=Gtk.FileChooserAction.SAVE)
        dialog.add_buttons(tr("Cancel"), Gtk.ResponseType.CANCEL, tr("Save"), Gtk.ResponseType.OK)
        dialog.set_current_name("clip.svg")
        options = Gtk.Box(spacing=10)
        labels = Gtk.CheckButton(label=tr("Include labels"))
        labels.set_active(True)
        transparent = Gtk.CheckButton(label=tr("Transparent background"))
        options.add(labels)
        options.add(transparent)
        options.show_all()
        dialog.set_extra_widget(options)
        if dialog.run() == Gtk.ResponseType.OK:
            self.engine.request("export_svg", self.report, path=dialog.get_filename(),
                                cell=cell, layers=layers, window=window,
                                labels=labels.get_active(), transparent=transparent.get_active())
            self.clip.set_active(False)
        dialog.destroy()

    def pan(self, widget, event):
        if self.editor.active:
            self.editor.hover(event.x, event.y, event.state & Gdk.ModifierType.SHIFT_MASK)
        elif self.drag and self.clip.get_active():
            self.clip_box = self.camera.clip_window(self.drag, (event.x, event.y))
            self.canvas.queue_draw()
        elif self.drag:
            x, y = self.drag
            if not self.dragged and (event.x - x)**2 + (event.y - y)**2 <= 9:
                return
            self.dragged = True
            scale = self.camera.scale
            self.camera = self.camera.moved(
                (x - event.x) * scale, (event.y - y) * scale
            )
            self.drag = event.x, event.y
            self.refresh()

    def zoom(self, widget, event):
        if self.drag and self.clip.get_active():
            return True
        factor = 0.75 if event.direction == Gdk.ScrollDirection.UP else 4 / 3
        self.camera = self.camera.zoom(factor, (event.x, event.y))
        self.refresh()
        return True

    def refresh(self, *_):
        cell = self.cells.get_active_text()
        if cell is None or min(self.camera.width, self.camera.height) <= 1:
            return
        self.generation += 1
        token = self.generation
        view = self.camera

        def display(data, error):
            if token != self.generation:
                return
            self.items = [] if error else sorted(
                data["items"], key=lambda item: (item["kind"] != "text", item["layer"]), reverse=True)
            self.truncated = bool(data and data["truncated"])
            self.status.set_text(error or self.summary())
            self.editor.displayed(self.items)
            self.canvas.queue_draw()

        toggles = self.layers.get_children()
        visible = [b.pair for b in toggles if b.get_active()]
        self.layer_count.set_text("{}/{}".format(len(visible), len(toggles)))
        self.engine.request(
            "frame",
            display,
            cell=cell,
            window=view.window,
            dbu_per_pixel=view.scale,
            layers=visible,
        )

    def draw(self, widget, ctx):
        draw_grid(ctx, self.camera, self.nm)
        draw_items(ctx, self.camera, self.items, self.colors)
        if self.selected:
            from drawing import outline
            outline(ctx, self.camera, self.selected)
            ctx.set_source_rgb(1, 1, 1)
            ctx.set_line_width(2)
            ctx.stroke()
        self.editor.draw(ctx)
        draw_clip(ctx, self.camera, self.clip_box, self.nm)
        if self.smoke and self.items:
            self.smoke = False
            GLib.idle_add(self.exercise)

    def exercise(self):
        import traceback
        from types import SimpleNamespace
        from smoke_delivery import exercise_delivery

        if Path(self.path).resolve() == INVERTER.resolve():
            assert self.selected["element"] == 13 and self.selected["layer"] == [65, 20]
        self.clip.set_active(True)
        view = self.camera
        assert view.scale <= 1.3 * view.fit(self.bounds[self.cells.get_active_text()]).scale
        self.start(None, SimpleNamespace(x=view.width, y=view.height))
        self.pan(None, SimpleNamespace(x=0, y=0))
        rectangle = self.clip_box
        self.escape(None, SimpleNamespace(keyval=Gdk.KEY_Escape, state=0))
        assert rectangle and not self.clip_box and not self.clip.get_active()
        print("GTK3 minimum window", self.get_preferred_width()[0], self.get_preferred_height()[0], flush=True)
        run = exercise_delivery(self, self.path, self.items, self.cells.get_active_text(), rectangle)

        def check():
            try:
                if not self.engine.running:
                    next(run)
                return True
            except StopIteration:
                print("GTK3 smoke passed", len(self.items), flush=True)
                self.result = 0
            except Exception:
                traceback.print_exc()
            self.destroy()
            return False

        GLib.timeout_add(100, check)
        return False


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", nargs="?")
    parser.add_argument("--smoke-test", action="store_true")
    args = parser.parse_args()
    window = Viewer(args.smoke_test)
    window.show_all()
    if args.path:
        inverter = args.smoke_test and Path(args.path).resolve() == INVERTER.resolve()
        window.load(args.path, select_element=13 if inverter else None)
    if args.smoke_test:
        def timeout():
            print("GTK3 smoke timed out at request {}. {}".format(
                window.engine.serial, window.status.get_text()), file=sys.stderr)
            window.destroy()
            return False
        GLib.timeout_add_seconds(45, timeout)
    Gtk.main()
    sys.exit(window.result)
