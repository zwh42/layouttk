"""GTK 4 shell. The native controls hold UI state only."""

import re
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_foreign("cairo")
from canvas import DARK, LIGHT, MAX, MIN, Canvas  # noqa: E402
from engine import EXAMPLE, Engine  # noqa: E402
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402


def displacement(value):
    """Interpret an exact signed DBU delta without passing it through a float."""
    value = value.strip()
    if len(value) > 20 or not re.fullmatch(r"[+-]?[0-9]+", value):
        raise ValueError("Enter a signed integer in DBU for each offset.")
    number = int(value)
    if not MIN <= number <= MAX:
        raise ValueError("Offsets must fit in signed 64-bit DBU.")
    return number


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
        self.palette = DARK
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
        controls = box(heading("Layers"))
        for name, show in (("All", True), ("None", False)):
            button = Gtk.Button(label=name)
            button.add_css_class("flat")
            button.connect("clicked", lambda _, active=show: self.toggle_all(active))
            controls.append(button)
        self.set_end_child(box(controls, scroll(self.layers), vertical=True, margin=12))
        self.set_position(340)

    def populate(self, report):
        self.cells = {row["name"]: row for row in report["cells"]}
        self.roots = report["top_cells"] or list(self.cells)
        self.count.set_text(f"{len(self.cells):,}")
        self.search.set_text("")
        self._filter()
        self.layers.set_model(None)
        self.layer_keys = [(row["number"], row["datatype"]) for row in report["layers"]]
        self.visible_layers = set(self.layer_keys)
        names = [
            f"{number}/{datatype}" + ("   " + layer["name"] if layer.get("name") else "")
            for (number, datatype), layer in zip(self.layer_keys, report["layers"])
        ]
        self.layers.set_model(Gtk.NoSelection.new(Gtk.StringList.new(names)))
        return self.layer_colors()

    def layer_colors(self):
        return {key: self.palette.layer(i) for i, key in enumerate(self.layer_keys)}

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
        swatch.set_draw_func(self._swatch, self.palette.layer(index))
        check.get_child().get_last_child().set_text(name)
        check.set_tooltip_text(name)
        check.update_property([Gtk.AccessibleProperty.LABEL], ["Show layer " + name])
        check.layer = self.layer_keys[index]
        check.set_active(check.layer in self.visible_layers)

    def _swatch(self, area, ctx, w, h, rgb):
        ctx.set_source_rgb(*rgb)
        ctx.rectangle(1, 1, w - 2, h - 2)
        ctx.fill_preserve()
        fg = area.get_color()
        ctx.set_source_rgba(fg.red, fg.green, fg.blue, 0.35)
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
        self.visible_layers = set(self.layer_keys) if active else set()
        model = self.layers.get_model()
        if model:
            self.layers.set_model(Gtk.NoSelection.new(model.get_model()))
        self.layers_changed()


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
        self.busy = self.confirming = False
        self.editable = self.dirty = self.can_undo = self.can_redo = False
        self.revision = self.saved_revision = 0
        self.connect("close-request", self._close_requested)
        self.details = line()
        self.details.set_selectable(True)
        self.cursor = Gtk.Label()
        self.grid = Gtk.Label()
        self.summary = Gtk.Label()
        self.spinner = Gtk.Spinner()
        self.nav = Navigator(self.choose_cell, self.layers_changed)
        self.canvas = Canvas(self.refresh, self._detail, self.cursor.set_text)
        self.title_label = line("layouttk")
        self.title_label.set_xalign(0.5)
        self.title_label.add_css_class("heading")
        self.subtitle = line("GDSII and OASIS")
        self.subtitle.set_xalign(0.5)
        self.subtitle.add_css_class("dim-label")
        self.install_actions()
        self.set_titlebar(self.header())
        self.pane = Gtk.Paned(
            orientation=Gtk.Orientation.HORIZONTAL,
            start_child=self.nav,
            end_child=self.canvas,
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
        settings = self.get_settings()
        for prop in (
            "gtk-theme-name",
            "gtk-application-prefer-dark-theme",
            "gtk-interface-color-scheme",
        ):
            if settings.find_property(prop):
                settings.connect("notify::" + prop, self._system_theme)
        self.connect("realize", self._system_theme)
        self._apply_theme()

    def _system_theme(self, *_):
        GLib.idle_add(self._apply_theme)

    def _apply_theme(self):
        mode = self.lookup_action("appearance").get_state().get_string()
        # GTK 4.10+ exposes the widget's resolved foreground, including
        # custom and high-contrast themes with no conventional theme name.
        fg = self.get_color()
        dark = (0.213 * fg.red + 0.715 * fg.green + 0.072 * fg.blue) > 0.5
        palette = DARK if (dark if mode == "system" else mode == "dark") else LIGHT
        if self.canvas.palette is palette:
            return
        self.canvas.palette = self.nav.palette = palette
        self.canvas.colors = self.nav.layer_colors()
        model = self.nav.layers.get_model()
        if model:
            self.nav.layers.set_model(Gtk.NoSelection.new(model.get_model()))
        # Repaint from the active frame. Changing appearance never mutates
        # the session, camera, selection, ruler or layer filter.
        if self.canvas.scene:
            self.canvas.display(self.canvas.items)
        self.canvas.queue_draw()

    def install_actions(self):
        def action(name, function, *accels, state=None):
            if state is None:
                entry = Gio.SimpleAction.new(name, None)
                entry.connect("activate", lambda *_: function())
            else:
                entry = Gio.SimpleAction.new_stateful(name, None, GLib.Variant("b", state))

                def change(a, value):
                    a.set_state(value)
                    function(value.get_boolean())

                entry.connect("change-state", change)
            self.add_action(entry)
            self.get_application().set_accels_for_action("win." + name, list(accels))

        appearance = Gio.SimpleAction.new_stateful(
            "appearance", GLib.VariantType.new("s"), GLib.Variant("s", "system")
        )

        def change_appearance(action, value):
            action.set_state(value)
            self._apply_theme()

        appearance.connect("change-state", change_appearance)
        self.add_action(appearance)
        action("open", self.choose_file, "<Control>o")
        action("example", lambda: self.open(EXAMPLE))
        action("compare", lambda: self.choose_file(compare=True), "<Control><Shift>o")
        action("save-as", self.save_dialog, "<Control><Shift>s", "<Control>s")
        action("undo", lambda: self.edit("undo"), "<Control>z")
        action("redo", lambda: self.edit("redo"), "<Control><Shift>z", "<Control>y")
        action("move", lambda: self.edit_dialog("move"), "<Control><Shift>m")
        action("set-text", lambda: self.edit_dialog("set_text"), "<Control>e")
        action("fit", self.canvas.fit, "<Control>0")
        action("zoom-in", lambda: self.canvas.zoom(0.8), "<Control>plus", "<Control>equal")
        action("zoom-out", lambda: self.canvas.zoom(1.25), "<Control>minus")
        action("ruler", self.measure, "<Control>m", state=False)
        action("sidebar", self.nav.set_visible, "<Control>b", state=True)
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
        history = box(
            action_button("undo", "Undo (Ctrl+Z)", "edit-undo-symbolic"),
            action_button("redo", "Redo (Ctrl+Shift+Z)", "edit-redo-symbolic"),
            gap=0,
        )
        history.add_css_class("linked")
        bar.pack_start(history)
        bar.pack_start(self.spinner)
        menu = Gio.Menu()
        selected = Gio.Menu()
        selected.append("Move Instance…", "win.move")
        selected.append("Edit Label…", "win.set-text")
        menu.append_section("Selection", selected)
        menu.append("Save a Copy…", "win.save-as")
        menu.append("Compare with…", "win.compare")
        menu.append("Check GDSII export", "win.check-gds")
        menu.append("Check OASIS export", "win.check-oas")
        appearance = Gio.Menu()
        appearance.append("Follow System", "win.appearance::system")
        appearance.append("Light", "win.appearance::light")
        appearance.append("Dark", "win.appearance::dark")
        menu.append_submenu("Canvas Appearance", appearance)
        if EXAMPLE.is_file():
            menu.append("Open example", "win.example")
        bar.pack_end(
            Gtk.MenuButton(
                menu_model=menu, icon_name="open-menu-symbolic", tooltip_text="Layout actions"
            )
        )
        bar.pack_end(
            action_button("save-as", "Save a copy (Ctrl+Shift+S)", "document-save-as-symbolic")
        )
        bar.pack_end(
            action_button("ruler", "Measure two points (Ctrl+M)", title="Measure", toggle=True)
        )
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
        title = Gtk.Label(label="Open a layout")
        title.add_css_class("title-1")
        actions = box(action_button("open", "Open layout", title="Open File…"), gap=10)
        actions.get_first_child().add_css_class("suggested-action")
        if EXAMPLE.is_file():
            actions.append(action_button("example", "Open SiEPIC MZI", title="Open Example"))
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
        if active:
            self.epoch += 1
        self.spinner.set_spinning(active)
        self.nav.set_sensitive(not active)
        for name in (
            "open",
            "example",
            "check-oas",
            "check-gds",
            "compare",
            "ruler",
            "fit",
            "sidebar",
            "search",
            "zoom-in",
            "zoom-out",
        ):
            self.lookup_action(name).set_enabled(
                not active and (name in ("open", "example") or self.path is not None)
            )

        self._edit_actions()

    def _edit_actions(self):
        item = self.canvas.selected or {}
        movable = item.get("instance_element") is not None and item["kind"] != "proxy"
        for name, enabled in (
            ("save-as", self.path is not None),
            ("move", movable),
            ("set-text", item.get("kind") == "text"),
            ("undo", self.can_undo),
            ("redo", self.can_redo),
        ):
            self.lookup_action(name).set_enabled(self.editable and not self.busy and enabled)

    @property
    def unsaved(self):
        # The engine always compares to the original file. A copy can be saved
        # at any revision and undo/redo can return to that exact revision.
        return self.dirty and self.revision != self.saved_revision

    def _history(self, report):
        self.editable = "revision" in report
        self.can_undo = report.get("can_undo", False)
        self.can_redo = report.get("can_redo", False)
        self.dirty = report.get("dirty", False)
        self.revision = report.get("revision", 0)
        title = self.path.name + (" •" if self.unsaved else "")
        self.title_label.set_text(title)
        self.title_label.set_tooltip_text(str(self.path))
        self.set_title(f"{title} — layouttk")

    def _close_requested(self, _):
        if self.busy or self.confirming:
            return True
        if not self.unsaved:
            return False
        self._confirm_discard(self.destroy)
        return True

    def _confirm_discard(self, proceed):
        self.confirming = True
        alert = Gtk.AlertDialog(
            message=f"Save a copy of {self.path.name} before continuing?",
            detail="Unsaved changes will be lost if discarded. The original file stays intact.",
            buttons=["Cancel", "Discard Changes", "Save a Copy…"],
            cancel_button=0,
            default_button=0,
        )

        def chosen(dialog, result):
            self.confirming = False
            try:
                answer = dialog.choose_finish(result)
            except GLib.Error:
                return
            if answer == 1:
                proceed()
            elif answer == 2:
                self.save_dialog(proceed)

        alert.choose(self, None, chosen)

    def _drop(self, target, file, x, y):
        if self.busy or not file.get_path():
            return False
        self.open(Path(file.get_path()))
        return True

    def choose_file(self, compare=False):
        dialog = Gtk.FileDialog(title="Compare with" if compare else "Open layout")
        layouts = Gtk.FileFilter(name="GDSII / OASIS")
        for ext in ("gds", "gdsii", "gds2", "oas", "oasis"):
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
                self.open(Path(file.get_path()))

        dialog.open(self, None, finish)

    def open(self, path):
        if self.busy or self.confirming:
            return
        if self.unsaved:
            self._confirm_discard(lambda: self._open(path))
        else:
            self._open(path)

    def _open(self, path):
        self._busy(True)

        def opened(report, error):
            if error:
                self._busy(False)
                self.error(error)
                if self.path:
                    self.refresh()
                return
            self.path = path.absolute()
            self.saved_revision = 0
            self._history(report)
            self.canvas.nm = report["dbu_nm"]
            self.grid.set_text(f"{self.canvas.nm:.6g} nm / DBU")
            self.canvas.colors = self.nav.populate(report)
            self.pages.set_visible_child_name("view")
            self._busy(False)
            if self.nav.roots:
                self.choose_cell(self.nav.roots[0])
            else:
                self.cell = None
                self.subtitle.set_text("No cells")
                self.canvas.clear_scene()
                self.summary.set_text("Empty layout")

        self.engine.request("open", opened, path=str(path.absolute()))

    def save_dialog(self, proceed=None):
        picker = Gtk.FileDialog(title="Save a copy to a new GDSII or OASIS file")
        picker.set_initial_folder(Gio.File.new_for_path(str(self.path.parent)))
        picker.set_initial_name(self.path.stem + "-edited" + self.path.suffix)

        def finish(dialog, result):
            try:
                file = dialog.save_finish(result)
            except GLib.Error as exc:
                if not exc.matches(Gtk.dialog_error_quark(), Gtk.DialogError.DISMISSED):
                    self.error(str(exc))
                return
            if not file.get_path():
                self.error("Choose a local file.")
                return
            self.save_copy(Path(file.get_path()), proceed)

        picker.save(self, None, finish)

    def save_copy(self, destination, proceed=None):
        if self.busy:
            return
        if destination.exists() or destination.is_symlink():
            self.error("Choose a new file name. Existing files cannot be replaced.")
            return
        self._busy(True)

        def saved(report, error):
            if not error:
                self.saved_revision = report["revision"]
                self._history(report)
            self._busy(False)
            self.refresh()
            if error:
                self.error(error)
                return
            self._detail(f"Copy saved · {destination}")
            if proceed:
                proceed()

        # Never resolve a final symlink into a different output path. The
        # engine enforces no-replace semantics atomically at publication.
        self.engine.request("save_as", saved, path=str(destination.absolute()))

    def edit_dialog(self, op):
        item = self.canvas.selected
        if self.busy or not item or item["kind"] == "proxy":
            return
        moving = op == "move"
        if moving:
            cell, element = self.cell, item.get("instance_element")
            if element is None:
                return
            title, action = "Move Instance", "Move"
            note = (
                "Moves the direct instance in this cell, including its contents. "
                "Every use of the parent cell reflects this move."
            )
        else:
            if item["kind"] != "text":
                return
            cell, element = item["cell"], item["element"]
            title, action = "Edit Label", "Apply"
            note = (
                "Changes this TEXT record in the definition and affects all instances of the cell."
            )
        dialog = Gtk.Window(
            title=title, transient_for=self, modal=True, default_width=440, resizable=False
        )
        scope = line(f"{cell}  ·  {'Reference' if moving else 'Text'} #{element}")
        scope.set_tooltip_text(scope.get_text())
        scope.add_css_class("heading")
        content = box(
            scope,
            Gtk.Label(label=note, xalign=0, wrap=True, max_width_chars=48),
            vertical=True,
            margin=20,
            gap=12,
        )
        if moving:
            entries = []
            for caption in ("ΔX (DBU)", "ΔY (DBU)"):
                entry = Gtk.Entry(text="0", hexpand=True, activates_default=True)
                label = Gtk.Label(label=caption, xalign=0, width_chars=10)
                label.set_mnemonic_widget(entry)
                content.append(box(label, entry, gap=12))
                entries.append(entry)
            focus = entries[0]
            focus.select_region(0, -1)
        else:
            # Gtk.Entry silently truncates strings above 65534 bytes. Keep the
            # full label (including line breaks) in a scrollable text buffer.
            focus = Gtk.TextView(
                wrap_mode=Gtk.WrapMode.WORD_CHAR,
                accepts_tab=False,
                monospace=True,
                left_margin=8,
                right_margin=8,
                top_margin=8,
                bottom_margin=8,
            )
            focus.update_property([Gtk.AccessibleProperty.LABEL], ["Label text"])
            buffer = focus.get_buffer()
            buffer.set_text(item["text"].replace("\x00", "�"))
            buffer.select_range(*buffer.get_bounds())
            content.append(Gtk.ScrolledWindow(child=focus, min_content_height=92, has_frame=True))
        warning = Gtk.Label(xalign=0, wrap=True, max_width_chars=48, visible=False)
        warning.add_css_class("error")
        content.append(warning)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda *_: dialog.close())
        apply = Gtk.Button(label=action)
        apply.add_css_class("suggested-action")

        def submit(*_):
            try:
                if moving:
                    dx, dy = (displacement(entry.get_text()) for entry in entries)
                    if not dx and not dy:
                        raise ValueError("Change at least one offset.")
                    params = {"dx": dx, "dy": dy}
                else:
                    text = buffer.get_text(*buffer.get_bounds(), True)
                    if not text.isascii() or "\x00" in text:
                        raise ValueError("Use ASCII text without NUL characters.")
                    if text == item["text"]:
                        raise ValueError("Enter a different label.")
                    params = {"text": text}
            except ValueError as exc:
                warning.set_text(str(exc))
                warning.set_visible(True)
                return
            dialog.close()
            self.edit(op, cell=cell, element=element, **params)

        apply.connect("clicked", submit)
        actions = box(cancel, apply, gap=8)
        actions.set_halign(Gtk.Align.END)
        content.append(actions)
        dialog.set_child(content)
        dialog.set_default_widget(apply)
        escape = Gtk.EventControllerKey.new()

        def key_pressed(_, key, *__):
            if key == Gdk.KEY_Escape:
                dialog.close()
                return True
            return False

        escape.connect("key-pressed", key_pressed)
        dialog.add_controller(escape)
        focus.grab_focus()
        self._show_editor(dialog)

    def _show_editor(self, dialog):
        dialog.present()

    def edit(self, op, **fields):
        if self.busy:
            return
        self._busy(True)

        def edited(report, error):
            if not error:
                self._history(report)
                # Supported edits change extents, never the dependency graph
                # or layer set. Retain expansion, search, visibility and camera.
                for cell in report["cells"]:
                    self.nav.cells[cell["name"]] = cell
                self.canvas.bounds = self.nav.cells[self.cell]["bounds"]
                self.canvas.clear_scene()
            self._busy(False)
            if error:
                self.error(error)
            else:
                self._detail(
                    {
                        "move": "Instance moved",
                        "set_text": "Label changed",
                        "undo": "Change undone",
                        "redo": "Change redone",
                    }[op]
                )
            self.refresh()

        self.engine.request(op, edited, **fields)

    def choose_cell(self, name):
        if name not in self.nav.cells:
            return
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
        self._edit_actions()
        self.details.set_text(value)
        self.details.set_tooltip_text(value or None)

    def measure(self, active):
        self.canvas.measure = active
        self.canvas.clear()
        self.canvas.set_cursor_from_name("crosshair" if active else "default")
        self.canvas.grab_focus()

    def error(self, message):
        self.last_error = message
        if not self.get_application().smoke:
            alert = Gtk.AlertDialog(message="Unable to complete the operation", detail=message)
            alert.show(self)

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
