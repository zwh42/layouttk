"""GTK 4 shell. The native controls hold UI state only."""

import re
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_foreign("cairo")
from canvas import DARK, LIGHT, MAX, MIN, Canvas
from drawing import (
    OPERATIONS,
    TOOLS,
    DrawingSettings,
    install_style,
    number_field,
    symbol,
    tool_strip,
    unsigned,
)
from engine import EXAMPLE, Engine
from gi.repository import Gdk, Gio, GLib, Gtk, Pango
from inspector import RULES, TRANSFORMS, WORKFLOWS, Inspector, tools_menu
from overview import Overview
from workflows import workflow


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


def action_button(action, tooltip, icon=False, title=None, toggle=False):
    button = (Gtk.ToggleButton if toggle else Gtk.Button)(
        action_name="win." + action, tooltip_text=tooltip
    )
    if icon and title:
        button.set_child(box(symbol(action), Gtk.Label(label=title)))
    elif icon:
        button.set_child(symbol(action))
    else:
        button.set_label(title)
    button.update_property([Gtk.AccessibleProperty.LABEL], [title or tooltip])
    return button


class Navigator(Gtk.Paned):
    """Expand direct dependencies on demand. Search covers all definitions."""

    def __init__(self, activate, layers_changed, drawing):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.drawing = drawing
        self.add_css_class("layouttk-nav")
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
        add_cell = action_button("add-cell", "New Cell (Ctrl+Shift+N)", True)
        add_cell.add_css_class("flat")
        self.set_start_child(
            box(
                box(heading("Cells"), self.count, add_cell),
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
        self.active_layer = None
        self.bound_rows = set()
        layer_factory.connect("unbind", lambda _, row: self.bound_rows.discard(row.get_child()))
        self.layers = Gtk.ListView(factory=layer_factory)
        self.layer_keys = []
        self.layer_names = []
        self.layer_indices = []
        self._hidden = set()
        self._saved_hidden = None
        self.layer_search = Gtk.SearchEntry(placeholder_text="Find a layer or datatype")
        self.layer_search.connect("search-changed", self.filter_layers)
        controls = box(heading("Layers"), gap=2)

        def control(title, tip, perform):
            button = Gtk.Button(label=title, tooltip_text=tip)
            button.set_css_classes(["flat"])
            button.connect("clicked", lambda _: perform())
            controls.append(button)
            return button

        control("All", "Show all layers", lambda: self.toggle_all(True))
        control("None", "Hide all layers", lambda: self.toggle_all(False))
        self.restore_button = control(
            "Restore", "Restore visibility from before layer isolation", self.restore_layers
        )
        self.restore_button.set_sensitive(False)
        self.set_end_child(
            box(
                controls,
                self.layer_search,
                scroll(self.layers),
                vertical=True,
                margin=12,
                gap=8,
            )
        )
        self.set_position(220)
        self.set_shrink_end_child(False)
        self.set_shrink_start_child(False)

    def populate(self, report):
        self.cells = {row["name"]: row for row in report["cells"]}
        self.roots = report["top_cells"] or list(self.cells)
        self.count.set_text(f"{len(self.cells):,}")
        self.search.set_text("")
        self._filter()
        return self.set_layers(report["layers"], reset=True)

    def update_hierarchy(self, report):
        cells = {row["name"]: row for row in report["cells"]}
        roots = report["top_cells"] or list(cells)
        changed = (
            roots != self.roots
            or cells.keys() != self.cells.keys()
            or any(
                cell["dependencies"] != self.cells[name]["dependencies"]
                for name, cell in cells.items()
            )
        )
        self.cells, self.roots = cells, roots
        if changed:
            self.count.set_text(f"{len(cells):,}")
            self._filter()

    def set_layers(self, layers, reset=False, reveal=None):
        # Preserve existing filters by key even when indices shift on undo.
        if reset:
            self._saved_hidden = None
            self.restore_button.set_sensitive(False)
            self.layer_search.set_text("")
        self._hidden = set() if reset else self._hidden_mask()
        self._hidden.discard(reveal)
        self.layers.set_model(None)
        self.layer_keys = [(row["number"], row["datatype"]) for row in layers]
        self.visible_layers = set(self.layer_keys) - self._hidden
        self.layer_names = [
            f"{number}/{datatype}" + ("   " + layer["name"] if layer.get("name") else "")
            for (number, datatype), layer in zip(self.layer_keys, layers)
        ]
        self.filter_layers()
        return self.layer_colors()

    def _hidden_mask(self):
        # Retain hidden keys temporarily absent after deleting the last shape
        # on a layer, so undo cannot silently show that layer again.
        return (self._hidden | set(self.layer_keys)) - self.visible_layers

    def filter_layers(self, *_):
        # Filtering rows does not change the frame mask, palette or active layer.
        query = self.layer_search.get_text().strip().casefold()
        self.layer_indices = [
            i for i, name in enumerate(self.layer_names) if not query or query in name.casefold()
        ]
        names = [self.layer_names[i] for i in self.layer_indices]
        self.layers.set_model(Gtk.NoSelection.new(Gtk.StringList.new(names)))

    def isolate(self, key):
        if key not in self.layer_keys:
            return
        # Moving between isolated layers must preserve the original mask.
        if self._saved_hidden is None:
            self._saved_hidden = self._hidden_mask()
            self.restore_button.set_sensitive(True)
        self.visible_layers = {key}
        self.filter_layers()
        self.layers_changed()

    def restore_layers(self):
        if self._saved_hidden is None:
            return
        self._hidden = self._saved_hidden
        self._saved_hidden = None
        self.visible_layers = set(self.layer_keys) - self._hidden
        self.restore_button.set_sensitive(False)
        self.filter_layers()
        self.layers_changed()

    def layer_colors(self):
        return {key: self.palette.layer(i) for i, key in enumerate(self.layer_keys)}

    def _setup_layer(self, _, row):
        swatch = Gtk.DrawingArea(content_width=14, content_height=14, valign=Gtk.Align.CENTER)
        check = Gtk.CheckButton(child=box(swatch, line(), margin=4, gap=10), hexpand=True)
        check.connect("toggled", self._toggle)
        isolate = Gtk.Button(child=symbol("isolate"))
        isolate.add_css_class("flat")
        isolate.connect("clicked", lambda *_: self.isolate(check.layer))
        use = Gtk.Button(child=symbol("layer"))
        use.add_css_class("flat")
        use.connect("clicked", lambda *_: self.drawing.use_layer(check.layer))
        row.set_child(box(check, isolate, use, gap=2))

    def _bind_layer(self, _, row):
        name = row.get_item().get_string()
        index = self.layer_indices[row.get_position()]
        check = row.get_child().get_first_child()
        for button, action in (
            (check.get_next_sibling(), "Isolate layer "),
            (row.get_child().get_last_child(), "Draw on layer "),
        ):
            button.set_tooltip_text(action + name)
            button.update_property([Gtk.AccessibleProperty.LABEL], [action + name])
        swatch = check.get_child().get_first_child()
        swatch.set_draw_func(self._swatch, self.palette.layer(index))
        check.get_child().get_last_child().set_text(name)
        check.set_tooltip_text(name)
        check.update_property([Gtk.AccessibleProperty.LABEL], ["Show layer " + name])
        check.layer = self.layer_keys[index]
        check.set_active(check.layer in self.visible_layers)
        self.bound_rows.add(row.get_child())
        self._highlight(row.get_child())

    def highlight_target(self, layer):
        self.active_layer = layer
        for content in self.bound_rows:
            self._highlight(content)

    def _highlight(self, content):
        if content.get_first_child().layer == self.active_layer:
            content.add_css_class("active-layer")
        else:
            content.remove_css_class("active-layer")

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

    def show_path(self, trail):
        model = self.tree.get_model()
        if not model:
            return
        start = 0
        for depth, name in enumerate(trail):
            for i in range(start, model.get_n_items()):
                row = model.get_item(i)
                if row.get_depth() < depth:
                    break
                if row.get_depth() == depth and row.get_item().get_string() == name:
                    if depth == len(trail) - 1:
                        model.set_selected(i)
                    else:
                        row.set_expanded(True)
                    start = i + 1
                    break
            else:
                return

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
        if active:
            self._hidden.clear()
        self.visible_layers = set(self.layer_keys) if active else set()
        self.filter_layers()
        self.layers_changed()


class Viewer(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="layouttk", default_width=1240, default_height=800)
        theme = Gtk.IconTheme.get_for_display(self.get_display())
        theme.add_search_path(str(Path(__file__).resolve().parent))
        self.set_icon_name("layouttk")
        install_style(self.get_display())
        self.set_size_request(820, 540)
        self.engine = Engine()
        self.path = self.cell = None
        self.parents = []
        self.instance_key = self.instance_info = self.instance_token = None
        self.resume_handles = None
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
        self.drawing = DrawingSettings(self.settings_changed)
        self.inspector = Inspector(self.drawing, self.show_issue, self.close_issues)
        self.nav = Navigator(self.choose_cell, self.layers_changed, self.drawing)
        self.canvas = Canvas(
            self.refresh,
            self._detail,
            self.cursor.set_text,
            self.draw,
            self.translate,
            self.reshape,
        )
        self.overview = Overview(self.canvas)
        viewport = Gtk.Overlay(child=self.canvas, hexpand=True, vexpand=True)
        viewport.add_overlay(self.overview)
        keys = Gtk.EventControllerKey.new()
        keys.connect("key-pressed", self._canvas_key)
        self.canvas.add_controller(keys)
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
            end_child=viewport,
            position=250,
            resize_start_child=False,
            shrink_start_child=False,
            vexpand=True,
        )
        status = box(
            self.summary,
            Gtk.Separator(orientation=Gtk.Orientation.VERTICAL),
            self.details,
            self.cursor,
            self.grid,
            gap=12,
            margin=9,
        )
        status.add_css_class("layouttk-status")
        self.strip = tool_strip()
        menu = Gtk.MenuButton(
            menu_model=tools_menu(),
            label="Tools",
            always_show_arrow=True,
            tooltip_text="Cell and selection tools",
        )
        self.snap = action_button(
            "smart-snap",
            "Smart Snap (Ctrl+Shift+G) · Hold Alt for grid only",
            True,
            "Snap",
            toggle=True,
        )
        self.snap.add_css_class("flat")
        tools = box(
            self.strip,
            self.snap,
            menu,
            Gtk.Separator(orientation=Gtk.Orientation.VERTICAL),
            action_button("inspector", "Toggle Inspector (Ctrl+I)", True, toggle=True),
            gap=4,
        )
        tools.add_css_class("layouttk-tools")
        tools.get_last_child().add_css_class("flat")
        self.canvas.connect("resize", self._compact_tools)
        self.pages = Gtk.Stack(vexpand=True)
        self.pages.add_named(self.welcome(), "welcome")
        self.pages.add_named(
            box(
                tools,
                Gtk.Separator(),
                box(self.pane, self.inspector, gap=0),
                Gtk.Separator(),
                status,
                vertical=True,
                gap=0,
            ),
            "view",
        )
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

    def _compact_tools(self, *_):
        # The compact strip retains the active label, icons and keyboard hints.
        compact = self.get_width() < 1020
        self.snap.get_child().get_last_child().set_visible(not compact)
        for widget in self.strip:
            if isinstance(widget, Gtk.ToggleButton):
                widget.get_child().get_last_child().set_visible(not compact or widget.get_active())

    def _system_theme(self, *_):
        GLib.idle_add(self._apply_theme)

    def _apply_theme(self):
        mode = self.lookup_action("appearance").get_state().get_string()
        # GTK 4.10+ exposes the widget's resolved foreground, including
        # custom and high-contrast themes with no conventional theme name.
        fg = self.get_color()
        dark = (0.213 * fg.red + 0.715 * fg.green + 0.072 * fg.blue) > 0.5
        palette = DARK if (dark if mode == "system" else mode == "dark") else LIGHT
        self.pages.remove_css_class("layouttk-light" if palette is DARK else "layouttk-dark")
        self.pages.add_css_class("layouttk-dark" if palette is DARK else "layouttk-light")
        if self.canvas.palette is palette:
            return
        self.canvas.palette = self.nav.palette = palette
        self.canvas.colors = self.nav.layer_colors()
        self.settings_changed()
        model = self.nav.layers.get_model()
        if model:
            self.nav.layers.set_model(Gtk.NoSelection.new(model.get_model()))
        # Repaint from the active frame. Changing appearance never mutates
        # the session, camera, selection, ruler or layer filter.
        if self.canvas.scene:
            self.canvas.display(self.canvas.items)
        self.overview.queue_draw()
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
        tool = Gio.SimpleAction.new_stateful(
            "tool", GLib.VariantType.new("s"), GLib.Variant("s", "inspect")
        )

        def change_tool(action, value):
            name = value.get_string()
            action.set_state(value)
            self.lookup_action("ruler").set_state(GLib.Variant("b", name == "measure"))
            self.canvas.set_tool(name)
            GLib.idle_add(self._compact_tools)

        tool.connect("change-state", change_tool)
        self.add_action(tool)
        for i, (name, _, _) in enumerate(TOOLS, 1):
            self.get_application().set_accels_for_action(f"win.tool::{name}", [f"<Control>{i}"])
        action("new", lambda: self.open(None), "<Control>n")
        action("open", self.choose_file, "<Control>o")
        action("example", lambda: self.open(EXAMPLE))
        action("compare", lambda: self.choose_file(compare=True), "<Control><Shift>o")
        action("save-as", self.save_dialog, "<Control><Shift>s", "<Control>s")
        action("undo", lambda: self.edit("undo"), "<Control>z")
        action("redo", lambda: self.edit("redo"), "<Control><Shift>z", "<Control>y")
        action("move", lambda: self.edit_dialog("move"), "<Control><Shift>m")
        action("set-text", lambda: self.edit_dialog("set_text"), "<Control>e")
        action("translate", lambda: self.edit_dialog("translate"), "<Control>t")
        action("vertices", self.edit_vertices, "<Control><Shift>e")
        action("boolean", lambda: self.edit_dialog("boolean"), "<Control><Shift>b")
        action("delete", self.delete)
        action("handles", lambda: self.edit_vertices(True), "<Control><Alt>e")
        action("smart-snap", self.smart_snap, "<Control><Shift>g", state=True)
        action("enter-cell", self.enter_cell, "<Control>bracketright")
        action("back", self.back, "<Control>bracketleft")
        action(
            "edit-instance",
            lambda: workflow(self, "place", instance=self.instance_info),
            "<Control><Shift>p",
        )
        action(
            "edit-pcell",
            lambda: workflow(self, "ring_pcell", instance=self.instance_info),
            "<Control><Shift>c",
        )
        action("remove-instance", self.remove_instance)
        for op, _, accelerator in WORKFLOWS:
            action(op.replace("_", "-"), lambda op=op: workflow(self, op), accelerator)
        for op, _, accelerator in TRANSFORMS:
            action(
                op.replace("_", "-"),
                lambda op=op: workflow(self, "transform", op),
                *([accelerator] if accelerator else []),
            )
        action("fit", self.canvas.fit, "<Control>0")
        action("zoom-in", lambda: self.canvas.zoom(0.8), "<Control>plus", "<Control>equal")
        action("zoom-out", lambda: self.canvas.zoom(1.25), "<Control>minus")
        action("ruler", self.measure, "<Control>m", state=False)
        action("labels", self.show_labels, state=False)
        action("sidebar", self.nav.set_visible, "<Control>b", state=True)
        action("inspector", self.inspector.set_visible, "<Control>i", state=True)
        action("layer-search", lambda: self.search(True), "<Control><Shift>f")
        action("check-gds", lambda: self.check("gds"))
        action("check-oas", lambda: self.check("oas"))
        action("close", self.close, "<Control>w", "<Control>q")
        action("search", self.search, "<Control>f")

    def search(self, layer=False):
        self.lookup_action("sidebar").change_state(GLib.Variant("b", True))
        (self.nav.layer_search if layer else self.nav.search).grab_focus()

    def header(self):
        bar = Gtk.HeaderBar(title_widget=box(self.title_label, self.subtitle, vertical=True, gap=1))
        bar.pack_start(action_button("sidebar", "Toggle sidebar (Ctrl+B)", True, toggle=True))
        self.parent_button = action_button("back", "Back to parent cell (Ctrl+[)", True)
        self.parent_button.set_visible(False)
        bar.pack_start(self.parent_button)
        bar.pack_start(action_button("new", "New layout (Ctrl+N)", True))
        bar.pack_start(action_button("open", "Open layout (Ctrl+O)", True, "Open"))
        history = box(
            action_button("undo", "Undo (Ctrl+Z)", True),
            action_button("redo", "Redo (Ctrl+Shift+Z)", True),
            gap=0,
        )
        history.add_css_class("linked")
        bar.pack_start(history)
        bar.pack_start(self.spinner)
        menu = Gio.Menu()
        menu.append("Find Cell…", "win.search")
        menu.append("Find Layer…", "win.layer-search")
        menu.append("Save a Copy…", "win.save-as")
        menu.append("Compare with…", "win.compare")
        menu.append("Check GDSII export", "win.check-gds")
        menu.append("Check OASIS export", "win.check-oas")
        appearance = Gio.Menu()
        appearance.append("Follow System", "win.appearance::system")
        appearance.append("Light", "win.appearance::light")
        appearance.append("Dark", "win.appearance::dark")
        menu.append_submenu("Canvas Appearance", appearance)
        menu.append("Show Dense Labels", "win.labels")
        if EXAMPLE.is_file():
            menu.append("Open example", "win.example")
        bar.pack_end(
            Gtk.MenuButton(
                menu_model=menu, icon_name="open-menu-symbolic", tooltip_text="Layout actions"
            )
        )
        bar.pack_end(action_button("save-as", "Save a copy (Ctrl+Shift+S)", True))
        zoom = box(
            action_button("zoom-out", "Zoom out (Ctrl+−)", True),
            action_button("fit", "Fit cell (Ctrl+0)", True),
            action_button("zoom-in", "Zoom in (Ctrl++)", True),
            gap=0,
        )
        zoom.add_css_class("linked")
        bar.pack_end(zoom)
        return bar

    def welcome(self):
        artwork = Gtk.Image.new_from_file(str(Path(__file__).with_name("layouttk.png")))
        artwork.set_pixel_size(80)
        title = Gtk.Label(label="layouttk")
        title.add_css_class("title-1")
        actions = box(
            action_button("new", "New TOP cell · 1 nm per DBU", title="New Layout"),
            action_button("open", "Open layout", title="Open File…"),
            gap=10,
        )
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
        content.add_css_class("layouttk-welcome")
        return content

    def _busy(self, active):
        self.busy = active
        if active:
            self.epoch += 1
        self.spinner.set_spinning(active)
        self.nav.set_sensitive(not active)
        self.inspector.set_sensitive(not active)
        self.canvas.set_sensitive(not active)
        for name in (
            "new",
            "open",
            "example",
            "check-oas",
            "check-gds",
            "compare",
            "ruler",
            "tool",
            "smart-snap",
            "fit",
            "sidebar",
            "inspector",
            "layer-search",
            "search",
            "zoom-in",
            "zoom-out",
        ):
            self.lookup_action(name).set_enabled(
                not active and (name in ("new", "open", "example") or self.cell is not None)
            )

        self._edit_actions()

    def _inspect_instance(self, element):
        # A delayed reply must never qualify a newly picked record for editing.
        key = (self.cell, self.revision, element) if element is not None else None
        if self.instance_key == key:
            return
        self.instance_key = key
        self.instance_info = None
        token = self.instance_token = object()
        if key is None:
            return

        def received(result, error):
            if token is not self.instance_token:
                return
            if error:
                self._detail(error)
            else:
                self.instance_info = result
                self._edit_actions()

        self.engine.request("instance", received, cell=self.cell, element=element)

    def _edit_actions(self):
        item = self.canvas.selected or {}
        selection = self.canvas.selection
        single = len(selection) == 1
        self._inspect_instance(item.get("instance_element") if single else None)
        instance = self.instance_info
        movable = bool(instance and not instance["array"] and item["kind"] != "proxy")
        geometry = 0 < len(selection) <= 4096 and all(i.get("editable") for i in selection)
        combine = len(selection) == 2 and all(i.get("boolean_eligible") for i in selection)
        available = {
            "translate": geometry,
            "transform": geometry,
            "vertices": geometry and single,
            "boolean": combine,
            "duplicate": geometry,
            "relayer": geometry,
            "delete": geometry and not self.canvas.handles,
            "move": movable,
            "handles": geometry and single,
            "enter-cell": bool(instance),
            "edit-instance": movable,
            "edit-pcell": movable and bool(instance.get("pcell")),
            "remove-instance": movable,
            "set-text": single and item.get("kind") == "text",
        }
        self.inspector.update_selection(
            self.cell,
            self.canvas,
            available,
            instance,
            self.cell is not None and self.cell not in self.nav.roots,
        )
        for name, enabled in (
            ("save-as", self.cell is not None or self.path is not None),
            *((key, value) for key, value in available.items() if key != "transform"),
            *((op.replace("_", "-"), geometry) for op, _, _ in TRANSFORMS),
            ("layer-boolean", len(self.nav.layer_keys) >= 2),
            ("ring", self.cell is not None),
            ("ring-pcell", self.cell is not None),
            ("place", len(self.nav.cells) > 1),
            ("add-cell", self.cell is not None or self.path is not None),
            ("back", bool(self.parents)),
            ("drc", bool(self.nav.layer_keys)),
            ("inspect-rules", bool(self.nav.layer_keys)),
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
        title = (self.path.name if self.path else "Untitled") + (" •" if self.unsaved else "")
        self.title_label.set_text(title)
        self.title_label.set_tooltip_text(str(self.path) if self.path else "New layout")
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
        name = self.path.name if self.path else "Untitled"
        alert = Gtk.AlertDialog(
            message=f"Save a copy of {name} before continuing?",
            detail="Unsaved changes will be lost if discarded.",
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
                if self.cell:
                    self.refresh()
                return
            self.path = path.absolute() if path else None
            self.parents.clear()
            self.parent_button.set_visible(False)
            self.saved_revision = 0
            self._history(report)
            self.canvas.nm = report["dbu_nm"]
            self.grid.set_text(f"{self.canvas.nm:.6g} nm / DBU")
            self.canvas.colors = self.nav.populate(report)
            self.drawing.use_layer(self.nav.layer_keys[0] if self.nav.layer_keys else (1, 0))
            self.drawing.step.set_text("1")
            self.drawing.width.set_text("100")
            self.settings_changed()
            self.pages.set_visible_child_name("view")
            self.measure(False)
            if self.nav.roots:
                self.choose_cell(self.nav.roots[0])
            else:
                self.cell = None
                self.subtitle.set_text("No cells")
                self.reset_scene()
                self.summary.set_text("Empty layout")
            self._busy(False)
            self.canvas.grab_focus()
            self.refresh()

        if path is None:
            self.engine.request("new", opened, cell="TOP", dbu_nm=1.0)
        else:
            self.engine.request("open", opened, path=str(path.absolute()))

    def save_dialog(self, proceed=None):
        picker = Gtk.FileDialog(title="Save a copy to a new GDSII or OASIS file")
        if self.path:
            picker.set_initial_folder(Gio.File.new_for_path(str(self.path.parent)))
            picker.set_initial_name(self.path.stem + "-edited" + self.path.suffix)
        else:
            picker.set_initial_name("Untitled.gds")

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

    def settings_changed(self, *_):
        for entry, attr in ((self.drawing.step, "step"), (self.drawing.width, "path_width")):
            try:
                setattr(self.canvas, attr, unsigned(entry, positive=True))
            except ValueError:
                # Keep the last valid preview while typing. Always revalidate on submit.
                pass
        try:
            layer = self.drawing.target()
            self.canvas.draw_color = self.canvas.colors.get(
                layer, self.canvas.palette.layer(len(self.canvas.colors))
            )
        except ValueError:
            layer = None
            self.canvas.draw_color = None
        self.inspector.update_target(layer, self.canvas.draw_color)
        self.nav.highlight_target(layer)
        self.canvas.queue_draw()

    def draw(self, kind, points):
        try:
            layer = self.drawing.target()
            # Object snapping may intentionally land between grid lines.
            unsigned(self.drawing.step, positive=True)
            params = (
                {"width": unsigned(self.drawing.width, positive=True)} if kind == "path" else {}
            )
        except ValueError as exc:
            self.error(str(exc))
            return
        self.edit("draw", cell=self.cell, kind=kind, points=points, layer=layer, **params)

    def _canvas_key(self, _, key, keycode, modifiers):
        if (
            key in (Gdk.KEY_Delete, Gdk.KEY_KP_Delete)
            and not self.canvas.handles
            and self.lookup_action("delete").get_enabled()
        ):
            self.delete()
            return True
        return False

    def _elements(self):
        return [item["element"] for item in self.canvas.selection]

    def delete(self):
        self.edit("delete", cell=self.cell, elements=self._elements())

    def translate(self, dx, dy):
        try:
            unsigned(self.drawing.step, positive=True)
        except ValueError as exc:
            self.error(str(exc))
            return
        self.edit("translate", cell=self.cell, elements=self._elements(), dx=dx, dy=dy)

    def smart_snap(self, active):
        self.canvas.smart_snap = active
        self.canvas.queue_draw()
        self.canvas.grab_focus()
        self._detail(
            "Snap to vertices and midpoints · Alt for grid only" if active else "Grid snap only"
        )

    def reshape(self, element, points, width):
        try:
            unsigned(self.drawing.step, positive=True)
        except ValueError as exc:
            self.error(str(exc))
            return
        fields = {"width": width} if width is not None else {}
        self.edit("reshape", cell=self.cell, element=element, points=points, **fields)

    def edit_vertices(self, handles=False):
        if handles and self.canvas.handles:
            self.canvas.clear(keep_selection=True)
            self.canvas.grab_focus()
            return
        # Frame points can be simplified, transformed or a stroked outline.
        # Only edit the defining coordinates returned by the worker.
        cell, element = self.cell, self.canvas.selected["element"]
        self._busy(True)

        def received(report, error):
            self._busy(False)
            self.refresh()
            if error:
                self.error(error)
            elif handles:
                self.measure(False)
                self.canvas.start_handles(element, report)
                self.canvas.grab_focus()
            else:
                self.edit_dialog("reshape", report)

        self.engine.request("geometry", received, cell=cell, element=element)

    def edit_dialog(self, op, geometry=None):
        item = self.canvas.selected
        if self.busy or not item or item["kind"] == "proxy":
            return
        moving = op in ("move", "translate")
        if op == "reshape":
            cell, element = self.cell, item["element"]
            number, datatype = geometry["layer"]
            record = f"{geometry['kind'].title()}  #{element}  ·  Layer {number}/{datatype}"
            title, action = "Edit Vertices", "Apply"
            note = "One x,y pair per line in integer DBU. Applies to every instance of this cell."
            note += (
                " Edit the path centerline."
                if geometry["kind"] == "path"
                else " The last vertex connects to the first automatically."
            )
        elif op in ("translate", "boolean"):
            elements, cell = self._elements(), self.cell
            record = "    ".join(f"{letter}  #{index}" for letter, index in zip("AB", elements))
            if len(elements) > 2:
                record = f"{len(elements):,} selected shapes"
            title, action = ("Translate Geometry", "Translate") if moving else ("Boolean", "Apply")
            note = (
                "Applies to every instance of this cell."
                if moving
                else "Every instance of this cell changes. Inputs are replaced by default."
            )
        elif moving:
            cell, element = self.cell, item.get("instance_element")
            if element is None:
                return
            record = f"Reference #{element}"
            title, action = "Move Instance", "Move"
            note = (
                "Moves the direct instance in this cell, including its contents. "
                "Every use of the parent cell reflects this move."
            )
        else:
            if item["kind"] != "text":
                return
            cell, element = item["cell"], item["element"]
            record = f"Text #{element}"
            title, action = "Edit Label", "Apply"
            note = (
                "Changes this TEXT record in the definition and affects all instances of the cell."
            )
        dialog = Gtk.Window(
            title=title, transient_for=self, modal=True, default_width=440, resizable=False
        )
        scope = line(f"{cell}  ·  {record}")
        scope.set_tooltip_text(scope.get_text())
        scope.add_css_class("heading")
        content = box(
            scope,
            Gtk.Label(label=note, xalign=0, wrap=True, max_width_chars=48),
            vertical=True,
            margin=20,
            gap=12,
        )
        if op == "boolean":
            focus = Gtk.DropDown.new_from_strings([label for _, label in OPERATIONS])
            focus.set_hexpand(True)
            focus.update_property([Gtk.AccessibleProperty.LABEL], ["Operation"])
            content.append(box(Gtk.Label(label="Operation", xalign=0, width_chars=14), focus))
            layer = number_field("Output layer", self.drawing.layer.get_text())
            datatype = number_field("Output datatype", self.drawing.datatype.get_text())
            for entry in (layer, datatype):
                label = Gtk.Label(label=entry.get_tooltip_text(), xalign=0, width_chars=14)
                label.set_mnemonic_widget(entry)
                content.append(box(label, entry))
            keep = Gtk.CheckButton(label="Keep originals")
            content.append(keep)
        elif moving:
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
            buffer = focus.get_buffer()
            if op == "reshape":
                focus.update_property([Gtk.AccessibleProperty.LABEL], ["Vertex coordinates in DBU"])
                buffer.set_text("\n".join(f"{x}, {y}" for x, y in geometry["points"]))
                buffer.place_cursor(buffer.get_start_iter())
                if geometry["kind"] == "path":
                    width = number_field("Path width (DBU)", geometry["width"])
                    content.append(box(Gtk.Label(label="Path width (DBU)"), width))
            else:
                focus.update_property([Gtk.AccessibleProperty.LABEL], ["Label text"])
                buffer.set_text(item["text"].replace("\x00", "�"))
                buffer.select_range(*buffer.get_bounds())
            content.append(
                Gtk.ScrolledWindow(
                    child=focus, min_content_height=180 if op == "reshape" else 92, has_frame=True
                )
            )
        warning = Gtk.Label(xalign=0, wrap=True, max_width_chars=48, visible=False)
        warning.add_css_class("error")
        content.append(warning)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda *_: dialog.close())
        apply = Gtk.Button(label=action)
        apply.add_css_class("suggested-action")

        def submit(*_):
            try:
                if op == "boolean":
                    params = {
                        "layer": (unsigned(layer), unsigned(datatype)),
                        "operation": OPERATIONS[focus.get_selected()][0],
                        "keep_originals": keep.get_active(),
                    }
                elif moving:
                    dx, dy = (displacement(entry.get_text()) for entry in entries)
                    if not dx and not dy:
                        raise ValueError("Change at least one offset.")
                    params = {"dx": dx, "dy": dy}
                elif op == "reshape":
                    points = []
                    for i, row in enumerate(
                        buffer.get_text(*buffer.get_bounds(), True).splitlines(), 1
                    ):
                        try:
                            x, y = row.split(",")
                            points.append([displacement(x), displacement(y)])
                        except ValueError as exc:
                            raise ValueError(
                                f"Line {i} needs two signed 64-bit integers separated by a comma."
                            ) from exc
                    if len(points) < (2 if geometry["kind"] == "path" else 3):
                        raise ValueError(
                            "Enter at least two points for a path or three for a polygon."
                        )
                    params = {"points": points}
                    if geometry["kind"] == "path":
                        params["width"] = unsigned(width, positive=True)
                    if points == geometry["points"] and params.get("width") == geometry.get(
                        "width"
                    ):
                        raise ValueError("Change the coordinates or path width before applying.")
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
            if op in ("translate", "boolean"):
                self.edit(op, cell=cell, elements=elements, **params)
            else:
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

    def reset_scene(self):
        self.instance_key = self.instance_info = self.instance_token = None
        self.resume_handles = None
        self.overview.clear()
        self.close_issues()
        self.canvas.clear_scene()

    def close_issues(self):
        self.inspector.set_visible_child_name("inspector")
        self.canvas.marker = None
        self.canvas.queue_draw()

    def inspect_rules(self, op="inspect_rules", **fields):
        self._busy(True)

        def inspected(result, error):
            self._busy(False)
            self.refresh()
            if error:
                self.error(error)
                return
            self.canvas.clear()
            self.checked_layer = tuple(fields["layer"])
            self.lookup_action("inspector").change_state(GLib.Variant("b", True))
            self.inspector.show_report(result, self.checked_layer, op)
            self._detail(
                "Advisory checks for "
                + ("placed hierarchy" if op == "drc" else "direct shapes in this cell")
            )

        self.engine.request(op, inspected, **fields)

    def show_issue(self, issue):
        if self.checked_layer not in self.nav.visible_layers:
            self.nav.visible_layers.add(self.checked_layer)
            self.nav.filter_layers()
            self.overview.clear()
            self.canvas.clear_scene()
        focus = issue.get("focus") or issue["bounds"]
        left, bottom, right, top = focus
        scale = 1 if issue["rule"] == "area" else issue["required"]
        pad = max(1, max(right - left, top - bottom, scale) // 4)
        view = self.canvas.view.fit([left - pad, bottom - pad, right + pad, top + pad])
        self.canvas.marker = tuple(focus)
        self.canvas.move(view)
        units = "DBU²" if issue["rule"] == "area" else "DBU"
        scope = " · ".join(issue.get("sources", []))
        self._detail(
            f"{RULES[issue['rule']]}  ·  {issue['actual']} {units}  ·  {scope}".rstrip(" ·")
        )

    def edit(self, op, **fields):
        if self.busy:
            return
        self._busy(True)

        resume = fields["element"] if op == "reshape" and self.canvas.handles else None

        def edited(report, error):
            if not error:
                self._history(report)
                # Refresh the tree only when dependencies changed. PCell undo
                # can remove the definition currently open in the viewport.
                self.nav.update_hierarchy(report)
                self.parents = [entry for entry in self.parents if entry[0] in self.nav.cells]
                lost_definition = self.cell not in self.nav.cells
                if lost_definition:
                    self.cell = (
                        self.parents.pop()[0] if self.parents else next(iter(self.nav.roots), None)
                    )
                if op == "add_cell":
                    self.cell = fields["name"]
                    self.parents.clear()
                    self.nav.search.set_text("")
                    self.nav._filter()
                self.show_scope()
                self.canvas.colors = self.nav.set_layers(
                    report["layers"],
                    reveal=fields.get("layer", fields.get("parameters", {}).get("layer")),
                )
                self.settings_changed()
                self.canvas.bounds = self.nav.cells.get(self.cell, {}).get("bounds")
                self.reset_scene()
                self.resume_handles = resume
                if lost_definition or op in ("ring", "ring_pcell", "place", "add_cell"):
                    self.canvas.fit()
            self._busy(False)
            self.canvas.grab_focus()
            if error:
                self.error(error)
            else:
                self._detail(
                    {
                        "move": "Instance moved",
                        "translate": "Geometry translated",
                        "reshape": "Vertices updated",
                        "delete": "Geometry deleted",
                        "boolean": "Boolean operation applied",
                        "draw": "Shape added",
                        "ring": "Ring resonator inserted",
                        "ring_pcell": "Ring PCell updated"
                        if "element" in fields
                        else "Ring PCell inserted",
                        "place": "Placement updated" if "element" in fields else "Instance placed",
                        "remove_instance": "Placement removed · Definition retained",
                        "add_cell": "New cell created",
                        "transform": "Selection transformed",
                        "duplicate": "Copies added",
                        "relayer": "Layer changed",
                        "layer_boolean": "Layer Boolean applied",
                        "set_text": "Label changed",
                        "undo": "Change undone",
                        "redo": "Change redone",
                    }[op]
                )
            self.refresh()

        self.engine.request(op, edited, **fields)

    def remove_instance(self):
        self.edit(
            "remove_instance", cell=self.cell, element=self.canvas.selected["instance_element"]
        )

    def enter_cell(self):
        if self.nav.search.get_text():
            self.nav.search.set_text("")
            self.nav._filter()
        self.parents.append((self.cell, self.canvas.view))
        self.choose_cell(self.instance_info["target"], nested=True)

    def back(self):
        parent, view = self.parents.pop()
        self.choose_cell(parent, nested=True)
        current = self.canvas.view
        self.canvas.move(
            type(view)(current.width, current.height, view.center, view.scale, view.fraction)
        )

    def show_scope(self):
        self.parent_button.set_visible(bool(self.parents))
        if self.cell is None:
            self.subtitle.set_text("No cells")
            self.summary.set_text("Empty layout")
            return
        trail = [entry[0] for entry in self.parents] + [self.cell]
        self.nav.show_path(trail)
        path = "  ›  ".join(trail)
        self.subtitle.set_text(path)
        self.subtitle.set_tooltip_text(path)

    def choose_cell(self, name, nested=False):
        if name not in self.nav.cells:
            return
        self.cell = name
        if not nested:
            self.parents.clear()
        self.show_scope()
        self.canvas.bounds = self.nav.cells[name]["bounds"]
        self.reset_scene()
        self.canvas.fit()
        self.canvas.grab_focus()

    def layers_changed(self):
        self.reset_scene()
        self.refresh()

    def refresh(self):
        self.overview.update_view()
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
                self.reset_scene()
                self.summary.set_text("Frame failed")
                self.error(error)
                return
            items = report["items"]
            self.canvas.truncated = report["truncated"]
            self.canvas.set_snaps(
                report.get("snap_points", []), report.get("snap_truncated", False)
            )
            self.canvas.display(items)
            self.overview.frame()
            text = f"{len(items):,} objects"
            if report["truncated"]:
                text += " · Partial view. Zoom in or hide layers."
            if any(item["kind"] == "proxy" for item in items):
                text += " · Array preview"
            self.summary.set_text(text)
            # A successful reshape can normalize the vertex order. Recover the
            # direct record from the new frame, then reload exact coordinates.
            element, self.resume_handles = self.resume_handles, None
            if element is not None and self.canvas.tool == "inspect":
                for item in items:
                    if (
                        item["element"] == element
                        and item["cell"] == self.cell
                        and item.get("editable")
                    ):
                        self.canvas.selection = [item]
                        self.edit_vertices(True)
                        break

        fields = {"cell": self.cell, "window": view.window, "dbu_per_pixel": view.scale}
        if len(self.nav.visible_layers) < len(self.canvas.colors):
            fields["layers"] = sorted(self.nav.visible_layers)
        self.engine.request("frame", ready, **fields)

    def _detail(self, value):
        self._edit_actions()
        self.details.set_text(value)
        self.details.set_tooltip_text(value or None)

    def show_labels(self, active):
        self.canvas.expand_labels = active
        if self.canvas.scene:
            self.canvas.display(self.canvas.items)
            self.overview.frame()

    def measure(self, active):
        self.lookup_action("tool").change_state(
            GLib.Variant("s", "measure" if active else "inspect")
        )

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
                    f"{layer['number']}/{layer['datatype']}   ·   "
                    f"{diff['differing_contours']} differing contours"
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
