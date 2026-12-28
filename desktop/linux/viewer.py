"""GTK 4 shell. The native controls hold UI state only."""

import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_foreign("cairo")
from drawing import LayerFilter, layer_rgb  # noqa: E402
from canvas import Canvas  # noqa: E402
from delivery import AreaDialog, CopyDialog, layer_dialog, marker_dialog, open_document  # noqa: E402
from polygons import PolygonEditor  # noqa: E402
from engine import EXAMPLE, INVERTER, Engine  # noqa: E402
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402


def box(*children, vertical=False, gap=6, margin=0):
    group = Gtk.Box(
        orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL,
        spacing=gap,
        margin_start=margin,
        margin_end=margin,
        margin_top=margin,
        margin_bottom=margin,
    )
    for child in children:
        group.append(child)
    return group


def heading(title):
    label = Gtk.Label(label=title, xalign=0, hexpand=True)
    label.add_css_class("heading")
    return label


def line(text=""):
    return Gtk.Label(
        label=text,
        xalign=0,
        hexpand=True,
        ellipsize=Pango.EllipsizeMode.MIDDLE,
        single_line_mode=True,
    )


def scroll(widget):
    return Gtk.ScrolledWindow(
        child=widget,
        vexpand=True,
        hscrollbar_policy=Gtk.PolicyType.NEVER,
    )


def action_button(action, tooltip, icon=None, title=None, toggle=False):
    button = (Gtk.ToggleButton if toggle else Gtk.Button)(
        action_name="win." + action, tooltip_text=tooltip
    )
    if icon and title:
        button.set_child(box(Gtk.Image.new_from_icon_name(icon), Gtk.Label(label=title)))
    elif icon:
        button.set_icon_name(icon)
    else:
        button.set_label(title)
    button.update_property([Gtk.AccessibleProperty.LABEL], [title or tooltip])
    return button


class Navigator(Gtk.Paned):
    """Expand direct dependencies on demand. Search covers all definitions."""

    def __init__(self, activate, layers_changed):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.layers_changed = layers_changed
        self.activate = activate
        self.cells = {}
        self.roots = []
        self.visible_layers = set()
        self.search = Gtk.SearchEntry(placeholder_text="Find a cell")
        self.search.connect("search-changed", lambda *_: self._filter())
        self.search.connect("activate", self._first_result)
        self.count = Gtk.Label()
        self.count.add_css_class("dim-label")

        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", self._setup)
        factory.connect("bind", self._bind)
        self.tree = Gtk.ListView(factory=factory, single_click_activate=True)
        self.tree.connect("activate", self._select)
        self.tree.add_css_class("navigation-sidebar")
        self.set_start_child(
            box(
                box(heading("Cells"), self.count),
                self.search,
                scroll(self.tree),
                vertical=True,
                margin=12,
                gap=9,
            )
        )
        layer_factory = Gtk.SignalListItemFactory()
        layer_factory.connect("setup", self._setup_layer)
        layer_factory.connect("bind", self._bind_layer)
        self.layers = Gtk.ListView(factory=layer_factory)
        self.layer_keys = []
        self.layer_names = {}
        self.layer_search = Gtk.SearchEntry(placeholder_text="Layer or name")
        self.layer_search.set_tooltip_text(
            "Layer numbers, pairs or names, e.g. 1/0 1/10 1/99. Enter shows only matches.")
        self.layer_search.connect("changed", self._filter_layers)
        self.layer_search.connect("activate", self._isolate)
        controls = box(heading("Layers"))
        self.layer_buttons = []
        for name, show in (("All", True), ("None", False)):
            button = Gtk.Button(label=name)
            button.add_css_class("flat")
            button.connect("clicked", lambda _, active=show: self.toggle_all(active))
            self.layer_buttons.append(button)
            controls.append(button)
        self.set_end_child(box(controls, self.layer_search, scroll(self.layers), vertical=True, margin=12))
        self._filter_layers()
        self.set_position(340)

    def populate(self, report):
        self.cells = {row["name"]: row for row in report["cells"]}
        self.roots = report["top_cells"] or list(self.cells)
        self.count.set_text(f"{len(self.cells):,}")
        self.search.set_text("")
        self.layer_search.set_text("")
        self._filter()
        return self.populate_layers(report)

    def populate_layers(self, report):
        self.layers.set_model(None)
        self.layer_keys = [(row["number"], row["datatype"]) for row in report["layers"]]
        self.visible_layers = {k for k, row in zip(self.layer_keys, report["layers"])
                               if row.get("visible", True)}
        self.colors = {key: layer_rgb(row, i) for i, (key, row) in
                       enumerate(zip(self.layer_keys, report["layers"]))}
        self.layer_names = {k: row.get("name") for k, row in zip(self.layer_keys, report["layers"])}
        self._filter_layers()
        return self.colors

    def _filter_layers(self, *_):
        query = LayerFilter(self.layer_search.get_text())
        self.filtered_keys = [k for k in self.layer_keys if query.matches(k, self.layer_names[k])]
        names = ["{}/{}".format(*k) + ("   " + self.layer_names[k] if self.layer_names[k] else "")
                 for k in self.filtered_keys]
        self.layers.set_model(Gtk.NoSelection.new(Gtk.StringList.new(names)))
        labels = ("Only", "Hide") if query.active else ("All", "None")
        for button, label in zip(self.layer_buttons, labels):
            button.set_label(label)
            button.set_sensitive(bool(names))

    def _isolate(self, *_):
        if LayerFilter(self.layer_search.get_text()).active:
            self.toggle_all(True)

    def _setup_layer(self, _, row):
        swatch = Gtk.DrawingArea(content_width=14, content_height=14, valign=Gtk.Align.CENTER)
        check = Gtk.CheckButton(child=box(swatch, line(), margin=4, gap=10))
        check.connect("toggled", self._toggle)
        row.set_child(check)

    def _bind_layer(self, _, row):
        name = row.get_item().get_string()
        index = row.get_position()
        check = row.get_child()
        swatch = check.get_child().get_first_child()
        swatch.set_draw_func(self._swatch, self.colors[self.filtered_keys[index]])
        check.get_child().get_last_child().set_text(name)
        check.set_tooltip_text(name)
        check.update_property([Gtk.AccessibleProperty.LABEL], ["Show layer " + name])
        check.layer = self.filtered_keys[index]
        check.set_active(check.layer in self.visible_layers)

    def _swatch(self, area, ctx, w, h, rgb):
        ctx.set_source_rgb(*rgb)
        ctx.rectangle(1, 1, w - 2, h - 2)
        ctx.fill_preserve()
        ctx.set_source_rgba(0, 0, 0, 0.2)
        ctx.stroke()

    def _setup(self, _, row):
        row.set_child(Gtk.TreeExpander(child=line(), margin_top=5, margin_bottom=5))

    def _bind(self, _, row):
        node = row.get_item()
        label = node.get_item().get_string()
        expander = row.get_child()
        expander.set_list_row(node)
        expander.get_child().set_text(label)
        expander.set_tooltip_text(label)

    def _filter(self):
        query = self.search.get_text().strip().casefold()
        names = [s for s in self.cells if query in s.casefold()] if query else self.roots
        cells = self.cells

        def children(item):
            deps = cells[item.get_string()]["dependencies"]
            return Gtk.StringList.new(deps) if deps and not query else None

        model = Gtk.TreeListModel.new(Gtk.StringList.new(names), False, False, children)
        self.tree.set_model(Gtk.SingleSelection.new(model))

    def _first_result(self, *_):
        self._filter()
        if self.tree.get_model().get_n_items():
            self._select(self.tree, 0)

    def _select(self, tree, position):
        name = tree.get_model().get_item(position).get_item().get_string()
        self.activate(name)

    def _toggle(self, check):
        # Binding a recycled row can itself cause a toggled signal.
        if check.get_active() == (check.layer in self.visible_layers):
            return
        self.visible_layers.symmetric_difference_update((check.layer,))
        self.layers_changed()

    def toggle_all(self, active):
        if not self.filtered_keys:
            return
        if active:
            self.visible_layers = set(self.filtered_keys)
        else:
            self.visible_layers.difference_update(self.filtered_keys)
        model = self.layers.get_model()
        if model:
            self.layers.set_model(Gtk.NoSelection.new(model.get_model()))
        self.layers_changed()
        self.get_root().canvas.grab_focus()


class Viewer(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="layouttk", default_width=1240, default_height=800)
        theme = Gtk.IconTheme.get_for_display(self.get_display())
        theme.add_search_path(str(Path(__file__).resolve().parent))
        self.set_icon_name("layouttk")
        self.set_size_request(820, 540)
        self.engine = Engine()
        self.path = self.cell = None
        self.epoch = 0
        self.busy = False
        self.details = line()
        self.details.set_selectable(True)
        self.cursor = Gtk.Label()
        self.grid = Gtk.Label()
        self.summary = Gtk.Label()
        self.spinner = Gtk.Spinner()
        self.nav = Navigator(self.choose_cell, self.layers_changed)
        self.canvas = Canvas(self.refresh, self._detail, self.cursor.set_text, self.export_svg, self.cancel_svg)
        self.title_label = line("layouttk")
        self.title_label.set_xalign(0.5)
        self.title_label.add_css_class("heading")
        self.subtitle = line("GDSII and OASIS")
        self.subtitle.set_xalign(0.5)
        self.subtitle.add_css_class("dim-label")
        self.canvas.editor = self.editor = PolygonEditor(self)
        self.connect("close-request", self.editor.close)
        self.install_actions()
        self.set_titlebar(self.header())
        self.pane = Gtk.Paned(
            orientation=Gtk.Orientation.HORIZONTAL,
            start_child=self.nav,
            end_child=box(self.editor.bar, self.canvas, vertical=True, gap=0),
            position=276,
            resize_start_child=False,
            shrink_start_child=False,
            vexpand=True,
        )
        status = box(self.summary, self.details, self.cursor, self.grid, gap=16, margin=9)
        self.pages = Gtk.Stack(vexpand=True)
        self.pages.add_named(self.welcome(), "welcome")
        self.pages.add_named(box(self.pane, Gtk.Separator(), status, vertical=True, gap=0), "view")
        self.set_child(self.pages)
        target = Gtk.DropTarget.new(Gio.File, Gdk.DragAction.COPY)
        target.connect("drop", self._drop)
        self.add_controller(target)
        self._busy(False)

    def install_actions(self):
        def action(name, function, *accels, state=None):
            if state is None:
                entry = Gio.SimpleAction.new(name, None)
                entry.connect("activate", lambda *_: function())
            else:
                entry = Gio.SimpleAction.new_stateful(name, None, GLib.Variant("b", state))

                def change(a, value):
                    if name in ("svg", "ruler") and value.get_boolean() and not self.editor.can_switch():
                        return
                    a.set_state(value)
                    function(value.get_boolean())

                entry.connect("change-state", change)
            self.add_action(entry)
            self.get_application().set_accels_for_action("win." + name, list(accels))

        action("open", self.choose_file, "<Control>o")
        action("open-layers", lambda: self.choose_file(selected_layers=True), "<Control><Shift>l")
        action("new", lambda: self.open(None), "<Control>n")
        action("example", lambda: self.open(EXAMPLE))
        action("inverter", lambda: self.open(INVERTER, select_element=13))
        action("compare", lambda: self.choose_file(compare=True), "<Control><Shift>o")
        action("markers", lambda: marker_dialog(self, self._detail))
        action("fit", self.canvas.fit, "<Control>0")
        action("zoom-in", lambda: self.canvas.zoom(0.8), "<Control>plus", "<Control>equal")
        action("zoom-out", lambda: self.canvas.zoom(1.25), "<Control>minus")
        for mode in ("load", "save", "reset"):
            action("layers-" + mode, lambda mode=mode: self.layer_view(mode))
        action("copy", self.save_copy, "<Control><Shift>e")
        action("svg", self.svg_mode, "<Control>3", state=False)
        action("area", self.enter_area, "<Control>j")
        action("svg-labels", lambda _: None, state=True)
        action("svg-transparent", lambda _: None, state=False)
        action("ruler", self.measure, "<Control>m", state=False)
        action("sidebar", self.nav.set_visible, "<Control>b", state=True)
        for op in ("doctor", "repair", "optimize"):
            action(op, lambda op=op: self.maintenance(op))
        action("check-gds", lambda: self.check("gds"))
        action("check-oas", lambda: self.check("oas"))
        action("close", self.close, "<Control>w", "<Control>q")
        action("search", self.search, "<Control>f")

    def search(self):
        self.lookup_action("sidebar").change_state(GLib.Variant("b", True))
        self.nav.search.grab_focus()

    def header(self):
        bar = Gtk.HeaderBar(title_widget=box(self.title_label, self.subtitle, vertical=True, gap=1))
        bar.pack_start(
            action_button(
                "sidebar", "Toggle sidebar (Ctrl+B)", "sidebar-show-symbolic", toggle=True
            )
        )
        bar.pack_start(
            action_button("open", "Open layout (Ctrl+O)", "document-open-symbolic", "Open")
        )
        bar.pack_start(self.spinner)
        bar.pack_end(self.editor.toggle)
        menu = Gio.Menu()
        menu.append("New layout (1 nm grid)", "win.new")
        menu.append("Open selected layers…", "win.open-layers")
        menu.append("Save layout copy…", "win.copy")
        menu.append("Compare with…", "win.compare")
        menu.append("Load markers (.lyrdb)…", "win.markers")
        menu.append("Doctor", "win.doctor")
        menu.append("Preview repair", "win.repair")
        menu.append("Preview optimization", "win.optimize")
        menu.append("Check GDSII export", "win.check-gds")
        menu.append("Check OASIS export", "win.check-oas")
        layers = Gio.Menu()
        layers.append("Load layer view…", "win.layers-load")
        layers.append("Save layer view…", "win.layers-save")
        layers.append("Reset layer view", "win.layers-reset")
        menu.append_submenu("Layer view (.lyp)", layers)
        svg = Gio.Menu()
        svg.append("Go to area or export SVG…", "win.area")
        svg.append("Include labels in SVG", "win.svg-labels")
        svg.append("Transparent SVG background", "win.svg-transparent")
        menu.append_section("SVG Clip", svg)
        if EXAMPLE.is_file():
            menu.append("Open photonics example", "win.example")
        if INVERTER.is_file():
            menu.append("Edit inverter example", "win.inverter")
        bar.pack_end(
            Gtk.MenuButton(
                menu_model=menu, icon_name="open-menu-symbolic", tooltip_text="Layout actions"
            )
        )
        bar.pack_end(
            action_button("ruler", "Measure two points (Ctrl+M)", title="Measure", toggle=True)
        )
        bar.pack_end(action_button("svg", "Drag a rectangle to export visible layers (Ctrl+3)",
                                   title="SVG Clip", toggle=True))
        zoom = box(
            action_button("zoom-out", "Zoom out (Ctrl+−)", "zoom-out-symbolic"),
            action_button("fit", "Fit cell (Ctrl+0)", "zoom-fit-best-symbolic"),
            action_button("zoom-in", "Zoom in (Ctrl++)", "zoom-in-symbolic"),
            gap=0,
        )
        zoom.add_css_class("linked")
        bar.pack_end(zoom)
        return bar

    def welcome(self):
        artwork = Gtk.Image(icon_name="document-open-symbolic", pixel_size=56)
        artwork.add_css_class("dim-label")
        title = Gtk.Label(label="Open or create a layout")
        title.add_css_class("title-1")
        actions = box(action_button("open", "Open layout", title="Open File…"), gap=10)
        actions.get_first_child().add_css_class("suggested-action")
        actions.append(action_button("new", "Blank TOP cell, 1 nm/DBU (Ctrl+N)", title="New Layout"))
        if EXAMPLE.is_file():
            actions.append(action_button("example", "Open SiEPIC MZI", title="Photonics Example"))
        if INVERTER.is_file():
            actions.append(action_button("inverter", "Press Q to edit the selected polygon", title="Edit Inverter"))
        actions.set_halign(Gtk.Align.CENTER)
        content = box(
            artwork,
            title,
            Gtk.Label(label="Drop a GDSII or OASIS file here"),
            actions,
            vertical=True,
            gap=16,
        )
        content.set_valign(Gtk.Align.CENTER)
        return content

    def _busy(self, active):
        self.busy = active
        self.spinner.set_spinning(active)
        self.nav.set_sensitive(not active)
        self.editor.toggle.set_sensitive(not active and self.path is not None and not self.editor.read_only)
        self.editor.bar.set_sensitive(not active)
        for name in (
            "new",
            "open",
            "open-layers",
            "example",
            "inverter",
            "doctor",
            "repair",
            "optimize",
            "check-oas",
            "check-gds",
            "compare",
            "markers",
            "copy",
            "layers-load",
            "layers-save",
            "layers-reset",
            "svg",
            "area",
            "svg-labels",
            "svg-transparent",
            "ruler",
            "fit",
            "sidebar",
            "search",
            "zoom-in",
            "zoom-out",
        ):
            requires_full = name in ("doctor", "repair", "optimize", "check-oas", "check-gds", "compare", "copy")
            self.lookup_action(name).set_enabled(
                not active and not (requires_full and self.editor.read_only) and
                (name in ("open", "open-layers", "new", "example", "inverter") or self.path is not None)
            )

    def _drop(self, target, file, x, y):
        if self.busy or not file.get_path():
            return False
        self.open(Path(file.get_path()))
        return True

    def choose_file(self, compare=False, selected_layers=False):
        title = "Open selected layers" if selected_layers else "Compare with" if compare else "Open layout"
        dialog = Gtk.FileDialog(title=title)
        layouts = Gtk.FileFilter(name="GDSII / OASIS")
        for ext in ("gds", "gdsii", "gds2", "oas", "oasis", "gds.gz", "gdsii.gz", "gds2.gz", "oas.gz", "oasis.gz"):
            layouts.add_suffix(ext)
        options = Gio.ListStore.new(Gtk.FileFilter)
        options.append(layouts)
        other = Gtk.FileFilter(name="All files")
        other.add_pattern("*")
        options.append(other)
        dialog.set_filters(options)

        def finish(chooser, result):
            try:
                file = chooser.open_finish(result)
            except GLib.Error as exc:
                if not exc.matches(Gtk.dialog_error_quark(), Gtk.DialogError.DISMISSED):
                    self.error(str(exc))
                return
            if not file.get_path():
                self.error("Choose a local file.")
            elif compare:
                self.compare(Path(file.get_path()))
            else:
                self.open(Path(file.get_path()), selected_layers=selected_layers)

        dialog.open(self, None, finish)

    def open(self, path, select_element=None, selected_layers=False):
        if not self.busy:
            self.editor.ask_discard(lambda: self._load(path, select_element, selected_layers))

    def _load(self, path, select_element=None, selected_layers=False):
        self.epoch += 1
        self._busy(True)

        def opened(report, error):
            if error:
                self._busy(False)
                self.error(error)
                if self.path:
                    self.refresh()
                return
            self.path = path.resolve() if path is not None else Path("Untitled.gds")
            title = ("Selected layers · Read-only · " if report.get("read_only") else "") + self.path.name
            self.set_title(f"{title} — layouttk")
            self.title_label.set_text(title)
            self.title_label.set_tooltip_text(str(self.path) if path else "New layout · 1 nm/DBU")
            self.canvas.nm = report["dbu_nm"]
            self.grid.set_text(f"{self.canvas.nm:.6g} nm / DBU")
            self._detail("")
            self.canvas.colors = self.nav.populate(report)
            self.last_area = None
            self.editor.reset(report)
            self.pages.set_visible_child_name("view")
            self._busy(False)
            self.choose_cell(self.nav.roots[0])
            if select_element is not None and not self.editor.read_only:
                self.editor.focus = (self.cell, select_element, None)
            if path is None:
                self.editor.toggle.set_active(True)

        open_document(self, path, selected_layers, opened, self._busy, self._detail)

    def choose_cell(self, name):
        if name not in self.nav.cells or not self.editor.can_switch():
            return
        self.editor.cancel()
        if name != self.cell:
            self.last_area = None
        self.cell = name
        self.subtitle.set_text(name)
        self.subtitle.set_tooltip_text(name)
        self.canvas.bounds = self.nav.cells[name]["bounds"]
        self.canvas.clear_scene()
        self.canvas.fit()
        self.canvas.grab_focus()

    def layers_changed(self):
        self.canvas.clear_scene()
        self.refresh()

    def refresh(self):
        self.epoch += 1
        version = self.epoch
        if not self.cell or self.busy or self.canvas.view.width <= 1:
            return
        view = self.canvas.view
        self.summary.set_text("Drawing…")

        def ready(report, error):
            if version != self.epoch:
                return
            if error:
                self.canvas.clear_scene()
                self.summary.set_text("Frame failed")
                self.error(error)
                return
            items = report["items"]
            self.canvas.display(items)
            text = f"{len(items):,} objects"
            if report["truncated"]:
                text += " · Partial view. Zoom in or hide layers."
            if any(item["kind"] == "proxy" for item in items):
                text += " · Array preview"
            self.summary.set_text(text)

        fields = {"cell": self.cell, "window": view.window, "dbu_per_pixel": view.scale}
        if len(self.nav.visible_layers) < len(self.canvas.colors):
            fields["layers"] = sorted(self.nav.visible_layers)
        self.engine.request("frame", ready, **fields)

    def _detail(self, value):
        self.details.set_text(value)
        self.details.set_tooltip_text(value or None)

    def cancel_svg(self):
        self.lookup_action("svg").change_state(GLib.Variant("b", False))

    def svg_mode(self, active):
        if active:
            self.editor.cancel()
        if active and self.canvas.measure:
            self.lookup_action("ruler").change_state(GLib.Variant("b", False))
        self.canvas.clipping = active
        self.canvas.clear()
        self.canvas.set_cursor_from_name("crosshair" if active else "default")
        self.canvas.grab_focus()

    def apply_layer_view(self, report):
        self.canvas.colors = self.nav.populate_layers(report)
        self.layers_changed()

    def layer_view(self, mode):
        layer_dialog(self, mode, sorted(self.nav.visible_layers), self.apply_layer_view,
                     self._detail, self._busy)

    def save_copy(self):
        if self.path and not self.busy and not self.editor.read_only and self.editor.can_switch():
            CopyDialog(self, self.path, self.canvas.selected, self._detail).present()

    def enter_area(self):
        if self.cell and not self.busy and self.editor.can_switch():
            AreaDialog(self).present()

    def export_svg(self, window):
        if self.busy:
            return
        self.last_area = self.cell, window
        layers = sorted(self.nav.visible_layers)
        if not layers:
            self.error("Select at least one layer before exporting.")
            return
        cell = self.cell
        labels = self.lookup_action("svg-labels").get_state().get_boolean()
        transparent = self.lookup_action("svg-transparent").get_state().get_boolean()
        self._busy(True)
        dialog = Gtk.FileDialog(title=f"Save new SVG · {cell} · {len(layers)} layers")
        dialog.set_initial_name(self.path.stem + "-clip.svg")

        def done(report, error):
            self._busy(False)
            self.refresh()
            if error:
                self.error(error)
            elif report:
                self.cancel_svg()
                self._detail(f"Saved SVG · {report['paths']} paths · {report['labels']} labels "
                             f"({report['hidden_labels']} hidden)")

        def finish(chooser, result):
            try:
                file = chooser.save_finish(result)
            except GLib.Error as exc:
                done(None, None if exc.matches(Gtk.dialog_error_quark(), Gtk.DialogError.DISMISSED) else str(exc))
                return
            if not file.get_path():
                done(None, "Choose a local .svg file.")
                return
            self.engine.request("export_svg", done, path=file.get_path(), window=window,
                                layers=layers, cell=cell, labels=labels, transparent=transparent)

        dialog.save(self, None, finish)

    def measure(self, active):
        if active:
            self.editor.cancel()
        if active and self.canvas.clipping:
            self.cancel_svg()
        self.canvas.measure = active
        self.canvas.clear()
        self.canvas.set_cursor_from_name("crosshair" if active else "default")
        self.canvas.grab_focus()

    def error(self, message):
        self.last_error = message
        if not self.get_application().smoke:
            alert = Gtk.AlertDialog(message="Unable to complete the operation", detail=message)
            alert.show(self)

    def maintenance(self, op):
        self._busy(True)

        def result(report, error):
            self._busy(False)
            self.refresh()
            if error:
                self.error(error)
                return
            rows = [
                f"Records: {report['records_before']} → {report['records_after']}",
                f"Duplicates removed: {report['removed_duplicates']}",
                f"Vertices removed: {report['removed_vertices']}",
                f"Compacted runs: {report['compacted_runs']}",
            ]
            rows.extend(f"{key}: {value}" for key, value in report["findings"].items())
            for item in report["examples"]:
                index = "" if item["element"] is None else f" #{item['element']}"
                rows.append(f"{item['cell']}{index} · {item['code']}")
            self.report(f"{op.title()} · Read-only · All cells", rows)

        self.engine.request(op, result)

    def check(self, target):
        self._busy(True)

        def result(report, error):
            self._busy(False)
            self.refresh()
            if error:
                self.error(error)
                return
            title = "Can write this format" if report["can_write"] else "Export needs changes"
            rows = []
            for issue in report["diagnostics"]:
                location = issue.get("cell") or "Library"
                if issue.get("element") is not None:
                    location += f" #{issue['element']}"
                if layer := issue.get("layer"):
                    location += f" · {layer['number']}/{layer['datatype']}"
                rows.append(f"{location} · {issue['field']}\n{issue['reason']}")
            self.report(f"{target.upper()} · {title}", rows or ["No encoding issues found."])

        self.engine.request("check", result, to=target)

    def compare(self, path):
        self._busy(True)

        def result(report, error):
            self._busy(False)
            self.refresh()
            if error:
                self.error(error)
                return
            lines = [
                f"Geometry   {'Equal' if report['geometry_equal'] else 'Different'}",
                f"Records   {'Equal' if report['stored_equal'] else 'Different'}",
            ]
            if report.get("library_properties_differ"):
                lines.append("Library properties differ")
            for diff in report["layer_differences"]:
                layer = diff["layer"]
                lines.append(
                    f"{layer['number']}/{layer['datatype']}   ·   {diff['differing_contours']} differing contours"
                )
            for diff in report["cell_differences"]:
                fields = ", ".join(
                    key
                    for key in ("missing", "shapes", "texts", "placements", "properties")
                    if diff[key]
                )
                lines.append(f"{diff['cell']}   ·   {fields}")
            self.report(f"Compare with {path.name}", lines, report.get("locations", []))

        self.engine.request("compare", result, path=str(path.resolve()), cell=self.cell)

    def report(self, title, rows, locations=()):
        dialog = Gtk.Window(
            title=title, transient_for=self, modal=True, default_width=520, default_height=330
        )
        details = Gtk.Label(label="\n\n".join(rows), wrap=True, selectable=True, xalign=0, yalign=0)
        actions = box()
        close = Gtk.Button(label="Close")
        close.connect("clicked", lambda *_: dialog.close())
        if locations:
            choices = Gtk.DropDown.new_from_strings(
                [f"{i + 1}. {place['description']}" for i, place in enumerate(locations)]
            )
            jump = Gtk.Button(label="Show difference")
            jump.add_css_class("suggested-action")

            def show(*_):
                location = locations[choices.get_selected()]
                dialog.close()
                self.nav.layer_search.set_text("")
                self.nav.toggle_all(True)
                self.choose_cell(location["cell"])
                self.canvas.move(self.canvas.view.fit(location["bounds"]))
                self._detail(location["description"])

            jump.connect("clicked", show)
            actions.append(choices)
            actions.append(jump)
        actions.append(close)
        actions.set_halign(Gtk.Align.END)
        dialog.set_child(box(scroll(details), actions, vertical=True, gap=16, margin=18))
        dialog.present()


def run(path, smoke):
    app = Gtk.Application(
        application_id="io.github.nanoopc.layouttk", flags=Gio.ApplicationFlags.NON_UNIQUE
    )
    app.smoke = smoke
    app.result = 1

    def activate(app):
        window = Viewer(app)
        app.connect("shutdown", lambda *_: window.engine.close())
        if smoke:
            from smoke import exercise

            exercise(window, path)
        else:
            window.present()
            if path:
                window.open(path)
            app.result = 0

    app.connect("activate", activate)
    exit_code = app.run([sys.argv[0]])
    return exit_code or app.result
