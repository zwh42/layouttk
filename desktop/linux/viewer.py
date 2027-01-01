"""GTK 4 shell. The native controls hold UI state only."""

import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_foreign("cairo")
from drawing import LayerFilter, draw_swatch, layer_rgb  # noqa: E402
from canvas import Canvas  # noqa: E402
from delivery import AreaDialog, CopyDialog, layer_dialog, marker_dialog, open_document  # noqa: E402
from polygons import PolygonEditor  # noqa: E402
from engine import EXAMPLE, INVERTER, Engine  # noqa: E402
from start import welcome  # noqa: E402
from ui_text import Labels, language, tr  # noqa: E402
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


def heading(labels, title):
    label = labels.bind(Gtk.Label(xalign=0, hexpand=True), label=title)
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


class Navigator(Gtk.Paned):
    """Expand direct dependencies on demand. Search covers all definitions."""

    def __init__(self, labels, activate, layers_changed):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.layers_changed = layers_changed
        self.activate = activate
        self.cells = {}
        self.roots = []
        self.visible_layers = set()
        self.search = labels.bind(Gtk.SearchEntry(), placeholder_text="Find a cell")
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
                box(heading(labels, "Cells"), self.count),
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
        self.layer_search = labels.bind(
            Gtk.SearchEntry(), placeholder_text="Layer or name",
            tooltip_text="Layer numbers, pairs or names, e.g. 1/0 1/10 1/99. Enter shows only matches.")
        self.layer_search.connect("changed", self._filter_layers)
        self.layer_search.connect("activate", self._isolate)
        self.layer_count = Gtk.Label()
        self.layer_count.add_css_class("dim-label")
        controls = box(heading(labels, "Layers"), self.layer_count, gap=4)
        self.layer_buttons = []
        for show in (True, False):
            button = Gtk.Button()
            button.add_css_class("flat")
            button.connect("clicked", lambda _, active=show: self.toggle_all(active))
            self.layer_buttons.append(button)
            controls.append(button)
        self.set_end_child(box(controls, self.layer_search, scroll(self.layers), vertical=True, margin=12))
        self._filter_layers()
        self.set_resize_start_child(False)
        self.initial_divider = None

    def populate(self, report):
        self.cells = {row["name"]: row for row in report["cells"]}
        self.roots = report["top_cells"] or list(self.cells)
        # A flat cell needs a single row. Preserve a divider the user moved.
        if self.initial_divider is None or self.get_position() == self.initial_divider:
            self.initial_divider = min(270, 116 + 36 * len(self.cells))
            self.set_position(self.initial_divider)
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
        self.count_layers()
        query = LayerFilter(self.layer_search.get_text())
        self.filtered_keys = [k for k in self.layer_keys if query.matches(k, self.layer_names[k])]
        names = ["{}/{}".format(*k) + ("   " + self.layer_names[k] if self.layer_names[k] else "")
                 for k in self.filtered_keys]
        self.layers.set_model(Gtk.NoSelection.new(Gtk.StringList.new(names)))
        labels = (tr("Only"), tr("Hide")) if query.active else (tr("All"), tr("None"))
        for button, label in zip(self.layer_buttons, labels):
            button.set_label(label)
            button.set_sensitive(bool(names))

    def count_layers(self):
        self.layer_count.set_text(f"{len(self.visible_layers)}/{len(self.layer_keys)}")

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
        swatch.set_draw_func(self._swatch, self.colors[self.filtered_keys[index]], check)
        check.get_child().get_last_child().set_text(name)
        check.set_tooltip_text(name)
        check.update_property([Gtk.AccessibleProperty.LABEL], [tr("Show layer ") + name])
        check.layer = self.filtered_keys[index]
        check.set_active(check.layer in self.visible_layers)

    def _swatch(self, area, ctx, w, h, rgb, check):
        draw_swatch(ctx, w, h, rgb, check.get_active())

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
        check.get_child().get_first_child().queue_draw()
        self.count_layers()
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
        self.count_layers()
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
        self.summary = Gtk.Label(ellipsize=Pango.EllipsizeMode.END, max_width_chars=44)
        self.spinner = Gtk.Spinner()
        self.labels = Labels()
        self.nav = Navigator(self.labels, self.choose_cell, self.layers_changed)
        self.canvas = Canvas(self.refresh, self._detail, self.cursor.set_text, self.export_svg, self.cancel_svg)
        self.title_label = line("layouttk")
        self.title_label.set_xalign(0.5)
        self.title_label.add_css_class("heading")
        self.subtitle = line(tr("GDSII and OASIS"))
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
        self.pages = Gtk.Stack(vexpand=True, hhomogeneous=False, vhomogeneous=False)
        self.pages.add_named(welcome(self.labels, lambda key: self.lookup_action(key).activate(None)), "welcome")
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

        locale = Gio.SimpleAction.new_stateful(
            "language", GLib.VariantType.new("s"), GLib.Variant("s", language()))
        locale.connect("activate", lambda _, tag: self.switch_language(tag.get_string()))
        self.add_action(locale)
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
        action("view-3d", self.view_3d, "<Control>4")
        action("html-3d", lambda: self.view_3d(export=True))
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

        # A minimal installation can list a symbolic theme icon but lack
        # the SVG loader that paints it. Keep every action legible as text.
        def tool(action, tooltip, title, toggle=False):
            button = (Gtk.ToggleButton if toggle else Gtk.Button)(action_name="win." + action)
            self.labels.bind(button, tooltip_text=tooltip, label=title)
            button.connect("notify::tooltip-text", lambda b, *_: b.update_property(
                [Gtk.AccessibleProperty.LABEL], [b.get_tooltip_text()]))
            button.update_property([Gtk.AccessibleProperty.LABEL], [tr(tooltip)])
            return button

        sidebar = tool("sidebar", "Toggle sidebar (Ctrl+B)", "Sidebar", toggle=True)
        browse = tool("open", "Open layout (Ctrl+O)", "Open")
        bar.pack_start(sidebar)
        bar.pack_start(browse)
        bar.pack_start(self.spinner)
        self.options = self.labels.bind(Gtk.MenuButton(), label="More", tooltip_text="Layout actions")
        self.locale = Gtk.MenuButton(label="English / 中文")
        self.populate_menu()
        bar.pack_end(self.locale)
        bar.pack_end(self.options)
        bar.pack_end(self.editor.toggle)
        clip = tool("svg", "Drag a rectangle to export visible layers (Ctrl+3)", title="SVG Clip", toggle=True)
        preview = tool("view-3d", "Open visible layers in a local 3D view (Ctrl+4)", "3D")
        ruler = tool("ruler", "Measure two points (Ctrl+M)", title="Measure", toggle=True)
        bar.pack_end(preview)
        bar.pack_end(clip)
        bar.pack_end(ruler)
        zoom = box(
            tool("zoom-out", "Zoom out (Ctrl+−)", "−"),
            tool("fit", "Fit cell (Ctrl+0)", "Fit"),
            tool("zoom-in", "Zoom in (Ctrl++)", "+"),
            gap=0,
        )
        zoom.add_css_class("linked")
        bar.pack_end(zoom)
        self.document_controls = [browse, sidebar, self.options, self.editor.toggle, preview, clip, ruler, zoom]
        for button in self.document_controls:
            button.set_visible(False)
        return bar

    def populate_menu(self):
        menu, files, inspect, layers, svg, examples, languages = (Gio.Menu() for _ in range(7))
        files.append(tr("New layout (1 nm grid)"), "win.new")
        files.append(tr("Open selected layers…"), "win.open-layers")
        files.append(tr("Save layout copy…"), "win.copy")
        files.append(tr("Export 3D HTML…"), "win.html-3d")
        menu.append_section(None, files)
        inspect.append(tr("Compare with…"), "win.compare")
        inspect.append(tr("Load markers (.lyrdb)…"), "win.markers")
        inspect.append(tr("Check GDSII export"), "win.check-gds")
        inspect.append(tr("Check OASIS export"), "win.check-oas")
        maintenance = Gio.Menu()
        maintenance.append(tr("Doctor"), "win.doctor")
        maintenance.append(tr("Preview repair"), "win.repair")
        maintenance.append(tr("Preview optimization"), "win.optimize")
        inspect.append_submenu(tr("Maintenance"), maintenance)
        layers.append(tr("Load layer view…"), "win.layers-load")
        layers.append(tr("Save layer view…"), "win.layers-save")
        layers.append(tr("Reset layer view"), "win.layers-reset")
        inspect.append_submenu(tr("Layer view (.lyp)"), layers)
        menu.append_section(None, inspect)
        svg.append(tr("Go to area or export SVG…"), "win.area")
        svg.append(tr("Include labels in SVG"), "win.svg-labels")
        svg.append(tr("Transparent SVG background"), "win.svg-transparent")
        menu.append_section(tr("SVG Clip"), svg)
        if EXAMPLE.is_file():
            examples.append(tr("Open photonics example"), "win.example")
        if INVERTER.is_file():
            examples.append(tr("Edit inverter example"), "win.inverter")
        menu.append_section(None, examples)
        languages.append(tr("System default"), "win.language::system")
        languages.append("English", "win.language::en")
        languages.append("简体中文", "win.language::zh-CN")
        menu.append_submenu(tr("Language / 中文"), languages)
        self.locale.set_menu_model(languages)
        self.options.set_menu_model(menu)

    def switch_language(self, tag, save=True):
        self.lookup_action("language").set_state(GLib.Variant("s", tag))
        saved = self.labels.switch(tag, save)
        self.populate_menu()
        self.nav._filter_layers()
        self.canvas.update_property([Gtk.AccessibleProperty.LABEL], [tr("Layout viewport")])
        if self.path:
            self.set_document_title()
            self.editor.relabel()
            self.update_summary()
        else:
            self.subtitle.set_text(tr("GDSII and OASIS"))
        if not saved:
            self.error(tr("Could not save this preference. The change applies to this session only."))

    def set_document_title(self):
        title = (tr("Selected layers · Read-only · ") if self.editor.read_only else "") + self.path.name
        self.set_title(f"{title} — layouttk")
        self.title_label.set_text(title)
        self.title_label.set_tooltip_text(str(self.path) if self.path.is_absolute() else tr("New layout · 1 nm/DBU"))

    def update_summary(self):
        if self.canvas.scene is None:
            return
        text = tr("{:,} objects").format(len(self.canvas.items))
        if self.truncated:
            text += tr(" · Partial view. Zoom in or hide layers.")
        if any(item["kind"] == "proxy" for item in self.canvas.items):
            text += tr(" · Array preview")
        self.summary.set_text(text)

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
            "view-3d",
            "html-3d",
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
        title = tr("Open selected layers") if selected_layers else tr("Compare with") if compare else tr("Open layout")
        dialog = Gtk.FileDialog(title=title)
        layouts = Gtk.FileFilter(name="GDSII / OASIS")
        for ext in ("gds", "gdsii", "gds2", "oas", "oasis", "gds.gz", "gdsii.gz", "gds2.gz", "oas.gz", "oasis.gz"):
            layouts.add_suffix(ext)
        options = Gio.ListStore.new(Gtk.FileFilter)
        options.append(layouts)
        other = Gtk.FileFilter(name=tr("All files"))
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
                self.error(tr("Choose a local file."))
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
            self.canvas.nm = report["dbu_nm"]
            self.grid.set_text(f"{self.canvas.nm:.6g} nm / DBU")
            self._detail("")
            self.canvas.colors = self.nav.populate(report)
            self.last_area = None
            self.editor.reset(report)
            self.set_document_title()
            self.locale.set_visible(False)
            for control in self.document_controls:
                control.set_visible(True)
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
        self.summary.set_text(tr("Drawing…"))

        def ready(report, error):
            if version != self.epoch:
                return
            if error:
                self.canvas.clear_scene()
                self.summary.set_text(tr("Frame failed"))
                self.error(error)
                return
            self.truncated = report["truncated"]
            self.canvas.display(report["items"])
            self.update_summary()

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

    def view_3d(self, export=False):
        from native3d import open_view, save_html

        if self.busy or not self.cell or not self.editor.can_switch():
            return
        layers = sorted(self.nav.visible_layers)
        if not layers:
            self.error(tr("Select at least one layer before exporting."))
            return

        def ready(report, error):
            self._busy(False)
            self.refresh()
            if error:
                self.error(error)
            elif report and not export:
                open_view(self, report)
            elif report:
                self._detail(tr("Saved 3D HTML"))

        self._busy(True)
        self.summary.set_text(tr("Building 3D view…"))
        if export:
            save_html(self, self.cell, self.canvas.view.window, layers, ready)
        else:
            self.engine.view_3d(self.cell, self.canvas.view.window, layers, ready)

    def export_svg(self, window):
        if self.busy:
            return
        self.last_area = self.cell, window
        layers = sorted(self.nav.visible_layers)
        if not layers:
            self.error(tr("Select at least one layer before exporting."))
            return
        cell = self.cell
        labels = self.lookup_action("svg-labels").get_state().get_boolean()
        transparent = self.lookup_action("svg-transparent").get_state().get_boolean()
        self._busy(True)
        dialog = Gtk.FileDialog(title=tr("Save new SVG · {} · {} layers").format(cell, len(layers)))
        dialog.set_initial_name(self.path.stem + "-clip.svg")

        def done(report, error):
            self._busy(False)
            self.refresh()
            if error:
                self.error(error)
            elif report:
                self.cancel_svg()
                self._detail(tr("Saved SVG · {} paths · {} labels ({} hidden)").format(report['paths'], report['labels'], report['hidden_labels']))

        def finish(chooser, result):
            try:
                file = chooser.save_finish(result)
            except GLib.Error as exc:
                done(None, None if exc.matches(Gtk.dialog_error_quark(), Gtk.DialogError.DISMISSED) else str(exc))
                return
            if not file.get_path():
                done(None, tr("Choose a local .svg file."))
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
            alert = Gtk.AlertDialog(message=tr("Unable to complete the operation"), detail=message)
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
                tr("Records: {} → {}").format(report['records_before'], report['records_after']),
                tr("Duplicates removed: {}").format(report['removed_duplicates']),
                tr("Vertices removed: {}").format(report['removed_vertices']),
                tr("Compacted runs: {}").format(report['compacted_runs']),
            ]
            rows.extend(f"{key}: {value}" for key, value in report["findings"].items())
            for item in report["examples"]:
                index = "" if item["element"] is None else f" #{item['element']}"
                rows.append(f"{item['cell']}{index} · {item['code']}")
            self.report(tr("{} · Read-only · All cells").format(tr(op.title())), rows)

        self.engine.request(op, result)

    def check(self, target):
        self._busy(True)

        def result(report, error):
            self._busy(False)
            self.refresh()
            if error:
                self.error(error)
                return
            title = tr("Can write this format") if report["can_write"] else tr("Export needs changes")
            rows = []
            for issue in report["diagnostics"]:
                location = issue.get("cell") or tr("Library")
                if issue.get("element") is not None:
                    location += f" #{issue['element']}"
                if layer := issue.get("layer"):
                    location += f" · {layer['number']}/{layer['datatype']}"
                rows.append(f"{location} · {issue['field']}\n{issue['reason']}")
            self.report(f"{target.upper()} · {title}", rows or [tr("No encoding issues found.")])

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
                tr("Geometry   {}").format(tr("Equal") if report["geometry_equal"] else tr("Different")),
                tr("Records   {}").format(tr("Equal") if report["stored_equal"] else tr("Different")),
            ]
            if report.get("library_properties_differ"):
                lines.append(tr("Library properties differ"))
            for diff in report["layer_differences"]:
                layer = diff["layer"]
                lines.append(
                    tr("{}/{}   ·   {} differing contours").format(layer['number'], layer['datatype'], diff['differing_contours'])
                )
            for diff in report["cell_differences"]:
                fields = ", ".join(
                    tr(key.title())
                    for key in ("missing", "shapes", "texts", "placements", "properties")
                    if diff[key]
                )
                lines.append(f"{diff['cell']}   ·   {fields}")
            self.report(tr("Compare with {}").format(path.name), lines, report.get("locations", []))

        self.engine.request("compare", result, path=str(path.resolve()), cell=self.cell)

    def report(self, title, rows, locations=()):
        dialog = Gtk.Window(
            title=title, transient_for=self, modal=True, default_width=520, default_height=330
        )
        details = Gtk.Label(label="\n\n".join(rows), wrap=True, selectable=True, xalign=0, yalign=0)
        actions = box()
        close = Gtk.Button(label=tr("Close"))
        close.connect("clicked", lambda *_: dialog.close())
        if locations:
            choices = Gtk.DropDown.new_from_strings(
                [f"{i + 1}. {place['description']}" for i, place in enumerate(locations)]
            )
            jump = Gtk.Button(label=tr("Show difference"))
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
