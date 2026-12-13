"""Contextual selection inspector and advisory markers for the GTK editor."""

from drawing import symbol
from gi.repository import Gio, Gtk, Pango

TRANSFORMS = (
    ("rotate_ccw", "Rotate 90° Left", "<Control>r"),
    ("rotate_cw", "Rotate 90° Right", "<Control><Shift>r"),
    ("flip_x", "Flip Left–Right", None),
    ("flip_y", "Flip Top–Bottom", None),
)
WORKFLOWS = (
    ("duplicate", "Duplicate", "<Control>d"),
    ("relayer", "Change Layer", "<Control>l"),
    ("layer_boolean", "Layer Boolean", "<Control><Alt>b"),
    ("ring", "Ring Resonator", "<Control><Alt>r"),
    ("inspect_rules", "Check Geometry", "<Control><Alt>i"),
)
RULES = {"off_grid": "Off grid", "space": "Spacing", "width": "Width"}


def transform_menu():
    menu = Gio.Menu()
    for op, title, _ in TRANSFORMS:
        menu.append(title + "…", "win." + op.replace("_", "-"))
    return menu


def tools_menu():
    menu = Gio.Menu()
    cell, selected = Gio.Menu(), Gio.Menu()
    for op, title, _ in WORKFLOWS:
        section = selected if op in ("duplicate", "relayer") else cell
        section.append(title + "…", "win." + op.replace("_", "-"))
    selected.append_submenu("Transform", transform_menu())
    for name, key in (
        ("Translate…", "translate"),
        ("Edit Vertices…", "vertices"),
        ("Boolean…", "boolean"),
        ("Move Instance…", "move"),
        ("Edit Label…", "set-text"),
        ("Delete", "delete"),
    ):
        selected.append(name, "win." + key)
    menu.append_section("Current cell", cell)
    menu.append_section("Selection", selected)
    return menu


def group(*children, gap=8, margin=0):
    widget = Gtk.Box(
        orientation=Gtk.Orientation.VERTICAL,
        spacing=gap,
        margin_start=margin,
        margin_end=margin,
        margin_top=margin,
        margin_bottom=margin,
    )
    for child in children:
        widget.append(child)
    return widget


def label(text="", style=None, wrap=False):
    widget = Gtk.Label(
        label=text,
        xalign=0,
        wrap=wrap,
        max_width_chars=25,
        ellipsize=Pango.EllipsizeMode.NONE if wrap else Pango.EllipsizeMode.MIDDLE,
    )
    if style:
        widget.add_css_class(style)
    return widget


def command(name, title, shortcut=None):
    row = Gtk.Box(spacing=10)
    row.append(symbol(name))
    title_label = label(title)
    title_label.set_hexpand(True)
    row.append(title_label)
    if shortcut:
        row.append(label(shortcut, "caption"))
    button = Gtk.Button(child=row, action_name="win." + name, tooltip_text=title)
    button.add_css_class("flat")
    button.add_css_class("inspector-link")
    button.update_property([Gtk.AccessibleProperty.LABEL], [title])
    return button


class Inspector(Gtk.Stack):
    """Show selection or cell actions, and drill into rule issues without modal stacks."""

    def __init__(self, drawing, show_issue, close_issues):
        super().__init__(width_request=248, hhomogeneous=False, vhomogeneous=False)
        self.add_css_class("layouttk-nav")
        self.add_css_class("layouttk-inspector")
        self.set_hexpand(False)
        self.set_hexpand_set(True)
        self.name = label(style="heading")
        self.source = label(style="caption")
        self.dimensions = label(style="caption")
        self.description = group(self.name, self.source, self.dimensions, gap=4)
        self.selection_actions = group(gap=2)
        self.buttons = {}
        for key, text, shortcut in (
            ("translate", "Translate…", "Ctrl+T"),
            ("duplicate", "Duplicate…", "Ctrl+D"),
            ("relayer", "Change Layer…", "Ctrl+L"),
            ("vertices", "Edit Vertices…", None),
            ("boolean", "Boolean…", None),
            ("move", "Move Instance…", None),
            ("set-text", "Edit Label…", "Ctrl+E"),
            ("delete", "Delete", "Del"),
        ):
            button = command(key, text, shortcut)
            self.buttons[key] = button
            self.selection_actions.append(button)
        transform = Gtk.MenuButton(
            label="Transform", menu_model=transform_menu(), always_show_arrow=True
        )
        self.buttons["transform"] = transform
        self.selection_actions.prepend(transform)
        self.hint = label(
            "Choose a tool to draw, or select a shape to edit its properties.", "caption", True
        )
        self.quick = group(
            label("Cell tools", "heading"),
            command("ring", "Ring Resonator…"),
            command("layer-boolean", "Layer Boolean…"),
            command("inspect-rules", "Check Geometry…"),
            gap=3,
        )
        self.swatch = Gtk.DrawingArea(content_width=12, content_height=12, valign=Gtk.Align.CENTER)
        self.target = label(style="caption")
        head = Gtk.Box(spacing=7)
        title = label("Drawing", "heading")
        title.set_hexpand(True)
        head.append(title)
        head.append(self.swatch)
        head.append(self.target)
        content = group(
            self.description,
            self.hint,
            self.selection_actions,
            Gtk.Separator(),
            group(head, drawing, gap=8),
            Gtk.Separator(),
            self.quick,
            gap=14,
            margin=16,
        )
        self.add_named(
            Gtk.ScrolledWindow(child=content, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER),
            "inspector",
        )
        self.report_title = label(style="heading")
        self.report_summary = label(style="caption", wrap=True)
        self.report_notice = label(style="caption", wrap=True)
        back = Gtk.Button(label="Back to Inspector")
        back.connect("clicked", lambda *_: close_issues())
        self.show_issue = show_issue
        self.issue_data = []
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", self._setup_issue)
        factory.connect("bind", self._bind_issue)
        self.issues = Gtk.ListView(factory=factory, single_click_activate=True)
        self.issues.add_css_class("navigation-sidebar")
        self.issues.connect("activate", lambda _, index: self.show_issue(self.issue_data[index]))
        self.add_named(
            group(
                back,
                self.report_title,
                self.report_summary,
                self.report_notice,
                Gtk.Separator(),
                Gtk.ScrolledWindow(
                    child=self.issues, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER
                ),
                command("inspect-rules", "Check Again…"),
                gap=10,
                margin=14,
            ),
            "issues",
        )

    def update_target(self, pair, color):
        self.target.set_text(f"{pair[0]}/{pair[1]}" if pair else "Invalid layer")
        self.swatch.set_visible(color is not None)
        if color:
            self.swatch.set_draw_func(self._paint, color)
            self.swatch.queue_draw()

    def _paint(self, _, ctx, width, height, color):
        ctx.set_source_rgb(*color)
        ctx.arc(width / 2, height / 2, min(width, height) / 2, 0, 6.284)
        ctx.fill()

    def update_selection(self, cell, canvas, enabled):
        selected = canvas.selection
        item = canvas.selected
        bounds = canvas.bounds
        if not selected:
            name, source = cell or "Layout", "Current cell"
        elif len(selected) == 1:
            name = f"{item['kind'].title()}  #{item['element']}"
            source = f"{item['cell']}   ·   Layer {item['layer'][0]}/{item['layer'][1]}"
            bounds = item["local_bounds"]
        else:
            name = f"{len(selected):,} selected"
            layers = {tuple(shape["layer"]) for shape in selected}
            source = f"{cell}   ·   {len(layers)} layer{'s' if len(layers) != 1 else ''}"
            if enabled["translate"]:
                boxes = [shape["local_bounds"] for shape in selected]
                bounds = [fn(b[i] for b in boxes) for i, fn in enumerate((min, min, max, max))]
            else:
                bounds = None
        self.name.set_text(name)
        self.name.set_tooltip_text(name)
        self.source.set_text(source)
        self.source.set_tooltip_text(source)
        self.dimensions.set_visible(bool(bounds))
        if bounds:
            x, y, r, t = bounds
            text = f"{r - x:,} × {t - y:,} DBU"
            if len(selected) == 1 and item["kind"] == "text":
                text = item.get("text", "").replace("\x00", "�")
            self.dimensions.set_text(text)
            self.dimensions.set_tooltip_text(f"{text}   ·   ({x}, {y}) – ({r}, {t})")
        self.hint.set_visible(not selected)
        self.selection_actions.set_visible(bool(selected))
        self.quick.set_visible(not selected)
        for key, button in self.buttons.items():
            button.set_visible(bool(enabled[key]))
        if selected:
            canvas.marker = None
            self.set_visible_child_name("inspector")

    def show_report(self, result, pair):
        self.issue_data = result["issues"]
        count = len(self.issue_data)
        self.report_title.set_text(f"Geometry   ·   {pair[0]}/{pair[1]}")
        self.report_summary.set_text(
            f"{count:,} marker{'s' if count != 1 else ''} · {result['checked']:,} checked"
            f" · {result['skipped']:,} skipped"
        )
        messages = []
        if result["truncated"]:
            messages.append("Results truncated.")
        if result["skipped"] or not result["checked"] or result["truncated"]:
            messages.append("Incomplete coverage.")
        messages.append(
            "Advisory, direct shapes only. Grid checks vertices and path joints. "
            "Width covers rectangles and paths. Spacing covers rectangles."
        )
        self.report_notice.set_text(" ".join(messages))
        model = Gtk.SingleSelection.new(
            Gtk.StringList.new(
                [RULES.get(issue["rule"], issue["rule"]) for issue in self.issue_data]
            )
        )
        model.set_autoselect(False)
        model.set_selected(Gtk.INVALID_LIST_POSITION)
        self.issues.set_model(model)
        self.set_visible_child_name("issues")

    def _setup_issue(self, _, row):
        row.set_child(group(label(style="heading"), label(), gap=3, margin=5))

    def _bind_issue(self, _, row):
        issue = self.issue_data[row.get_position()]
        name = row.get_item().get_string()
        records = ", ".join(f"#{i}" for i in issue["elements"])
        actual, required = issue["actual"], issue["required"]
        detail = (
            f"{actual} DBU off a {required} DBU grid"
            if issue["rule"] == "off_grid"
            else (f"{actual} DBU   ·   min {required} DBU")
        )
        box = row.get_child()
        box.get_first_child().set_text(f"{name}   ·   {records}")
        box.get_last_child().set_text(detail)
        box.set_tooltip_text(f"{name} {records}\n{detail}\nClick to zoom")
