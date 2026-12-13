"""Native drawing controls. Geometry and edit validation live in the shared engine."""

import math
import re

from gi.repository import GLib, Gtk

TOOLS = (
    ("inspect", "Select", "Click to inspect. Shift+click another shape to select B."),
    ("pan", "Pan", "Drag to move the view."),
    ("rectangle", "Rectangle", "Drag or click two opposite corners."),
    ("polygon", "Polygon", "Click vertices. Double-click or press Return to close."),
    ("path", "Path", "Click centerline points. Double-click or press Return to finish."),
    ("measure", "Measure", "Click two points to measure the distance."),
    ("marquee", "Marquee", "Drag around complete shapes. Shift adds to the selection."),
)
OPERATIONS = (
    ("union", "Union  ·  A or B"),
    ("intersection", "Intersection  ·  A and B"),
    ("difference", "Difference  ·  A − B"),
    ("xor", "XOR  ·  A or B, excluding overlap"),
)


def number_field(title, initial):
    entry = Gtk.Entry(
        text=str(initial),
        input_purpose=Gtk.InputPurpose.DIGITS,
        width_chars=5,
        max_width_chars=8,
        hexpand=True,
    )
    entry.set_tooltip_text(title)
    entry.update_property([Gtk.AccessibleProperty.LABEL], [title])
    return entry


def unsigned(entry, *, positive=False):
    value = entry.get_text().strip()
    minimum, maximum = (1, 2**63 - 1) if positive else (0, 2**32 - 1)
    if re.fullmatch("[0-9]{1,19}", value) and minimum <= int(value) <= maximum:
        entry.remove_css_class("error")
        return int(value)
    entry.add_css_class("error")
    raise ValueError(f"{entry.get_tooltip_text()} must be an integer from {minimum} to {maximum}.")


class DrawingSettings(Gtk.Grid):
    def __init__(self, changed):
        super().__init__(column_spacing=8, row_spacing=5, column_homogeneous=True)
        self.layer = number_field("Layer", 1)
        self.datatype = number_field("Datatype", 0)
        self.step = number_field("Snap grid (DBU)", 1)
        self.width = number_field("Path width (DBU)", 100)
        for i, field in enumerate((self.layer, self.datatype, self.step, self.width)):
            label = Gtk.Label(label=field.get_tooltip_text(), xalign=0)
            label.add_css_class("caption")
            label.set_mnemonic_widget(field)
            self.attach(label, i % 2, 2 * (i // 2), 1, 1)
            self.attach(field, i % 2, 2 * (i // 2) + 1, 1, 1)
            field.connect("changed", changed)

    def target(self):
        return unsigned(self.layer), unsigned(self.datatype)

    def use_layer(self, pair):
        self.layer.set_text(str(pair[0]))
        self.datatype.set_text(str(pair[1]))


def tool_icon(area, ctx, w, h, name):
    """Small monochrome vector marks that follow the resolved button state."""
    fg = area.get_color()
    ctx.set_source_rgba(fg.red, fg.green, fg.blue, fg.alpha)
    ctx.translate((w - 18) / 2, (h - 18) / 2)
    ctx.set_line_join(1)
    ctx.set_line_cap(1)
    ctx.set_line_width(1.55)

    def line(*points):
        ctx.move_to(*points[0])
        for point in points[1:]:
            ctx.line_to(*point)
        ctx.stroke()

    if name == "inspect":
        line((3, 2), (15, 9), (9, 10), (6, 16), (3, 2))
    elif name == "marquee":
        ctx.set_dash([2.5, 2])
        ctx.rectangle(2, 3, 14, 12)
        ctx.stroke()
    elif name == "isolate":
        for _ in range(4):
            line((2, 5.5), (2, 2), (5.5, 2))
            ctx.translate(18, 0)
            ctx.rotate(math.pi / 2)
        ctx.arc(9, 9, 2.5, 0, math.tau)
        ctx.fill()
    elif name == "smart-snap":
        ctx.translate(9, 9)
        ctx.rotate(math.pi / 4)
        ctx.set_line_width(3)
        ctx.move_to(-5, -6)
        ctx.line_to(-5, 1)
        ctx.arc_negative(0, 1, 5, math.pi, 0)
        ctx.line_to(5, -6)
        ctx.stroke()
    elif name == "handles":
        line((2, 14), (7, 4), (15, 11))
        for x, y in ((2, 14), (7, 4), (15, 11)):
            ctx.rectangle(x - 2, y - 2, 4, 4)
            ctx.fill()
    elif name in ("ring-pcell", "edit-pcell"):
        ctx.arc(7, 8, 5.5, 0, math.tau)
        ctx.stroke()
        line((12, 13), (17, 13))
        line((14.5, 10.5), (14.5, 15.5))
    elif name in ("place", "edit-instance"):
        ctx.rectangle(2, 2, 11, 11)
        ctx.stroke()
        line((10, 16), (16, 16), (16, 10))
    elif name in ("back", "enter-cell"):
        if name == "back":
            ctx.translate(18, 0)
            ctx.scale(-1, 1)
        line((2, 9), (16, 9))
        line((10, 3), (16, 9), (10, 15))
    elif name == "drc":
        line((9, 1.5), (16, 5), (14.5, 12), (9, 16.5), (3.5, 12), (2, 5), (9, 1.5))
        line((6, 9), (8, 11), (12, 7))
    elif name == "ring":
        ctx.arc(9, 7, 5, 0, math.tau)
        ctx.stroke()
        line((1, 15.5), (17, 15.5))
    elif name in ("boolean", "layer-boolean"):
        for x in (6.5, 11.5):
            ctx.arc(x, 9, 5.5, 0, math.tau)
            ctx.stroke()
    elif name == "inspect-rules":
        ctx.arc(9, 9, 7, 0, math.tau)
        ctx.stroke()
        line((5.5, 9), (8, 11.5), (12.5, 6.5))
    elif name == "duplicate":
        ctx.rectangle(6, 6, 10, 10)
        ctx.stroke()
        line((2, 12), (2, 2), (12, 2))
    elif name == "relayer":
        line((1, 6), (9, 2), (17, 6), (9, 10), (1, 6))
        line((1, 9.5), (9, 13.5), (17, 9.5))
        line((1, 13), (9, 17), (17, 13))
    elif name in ("pan", "translate", "move"):
        line((1, 9), (17, 9))
        line((9, 1), (9, 17))
        for _ in range(4):
            line((6, 4), (9, 1), (12, 4))
            ctx.translate(18, 0)
            ctx.rotate(math.pi / 2)
    elif name == "rectangle":
        ctx.rectangle(2, 3.5, 14, 11)
        ctx.stroke()
    elif name == "polygon":
        line((9, 1.5), (16.5, 7), (14, 15.5), (4, 15.5), (1.5, 7), (9, 1.5))
    elif name == "path":
        line((2, 13), (8, 5), (12, 11), (16, 4))
        for x, y in ((2, 13), (8, 5), (12, 11), (16, 4)):
            ctx.arc(x, y, 1.9, 0, 2 * math.pi)
            ctx.fill()
    elif name in ("sidebar", "inspector"):
        if name == "inspector":
            ctx.translate(18, 0)
            ctx.scale(-1, 1)
        ctx.rectangle(1.5, 3, 15, 12)
        ctx.stroke()
        line((6.5, 3), (6.5, 15))
    elif name in ("new", "add-cell"):
        line((9, 2.5), (9, 15.5))
        line((2.5, 9), (15.5, 9))
    elif name == "open":
        line((1.5, 14.5), (1.5, 3.5), (7, 3.5), (9, 5.5), (15, 5.5), (15, 8))
        line((1.5, 14.5), (4, 8), (17, 8), (14.5, 14.5), (1.5, 14.5))
    elif name in ("undo", "redo"):
        if name == "redo":
            ctx.translate(18, 0)
            ctx.scale(-1, 1)
        line((6.5, 2.5), (2, 7), (6.5, 11.5))
        ctx.move_to(2, 7)
        ctx.line_to(10.5, 7)
        ctx.curve_to(14, 7, 16, 9, 16, 12)
        ctx.line_to(16, 15)
        ctx.stroke()
    elif name in ("zoom-in", "zoom-out"):
        ctx.arc(7.5, 7.5, 5.8, 0, 2 * math.pi)
        ctx.stroke()
        line((12, 12), (16.5, 16.5))
        line((5, 7.5), (10, 7.5))
        if name == "zoom-in":
            line((7.5, 5), (7.5, 10))
    elif name == "fit":
        for _ in range(4):
            line((2, 6), (2, 2), (6, 2))
            ctx.translate(18, 0)
            ctx.rotate(math.pi / 2)
    elif name in ("layer", "vertices", "set-text"):
        line((2.5, 15.5), (3.5, 11.5), (13.5, 1.5), (16.5, 4.5), (6.5, 14.5), (2.5, 15.5))
        line((11, 4), (14, 7))
    elif name in ("delete", "remove-instance"):
        line((2.5, 5), (15.5, 5))
        line((6.5, 5), (6.5, 2), (11.5, 2), (11.5, 5))
        line((4, 5), (5, 16), (13, 16), (14, 5))
        line((7.5, 8), (7.5, 13))
        line((10.5, 8), (10.5, 13))
    elif name == "save-as":
        line((9, 1.5), (9, 11.5))
        line((5, 7.5), (9, 11.5), (13, 7.5))
        line((2, 11), (2, 15.5), (16, 15.5), (16, 11))
    elif name == "measure":
        line((1, 12), (12, 1), (17, 6), (6, 17), (1, 12))
        for x in (4, 7, 10):
            line((x, 13 - x), (x + 2, 15 - x))


def symbol(name):
    icon = Gtk.DrawingArea(content_width=18, content_height=18)
    icon.set_draw_func(tool_icon, name)
    return icon


def tool_strip():
    strip = Gtk.Box(spacing=2, hexpand=True)
    for i in (1, 7, 2, 3, 4, 5, 6):
        name, label, hint = TOOLS[i - 1]
        if name in ("rectangle", "measure"):
            strip.append(
                Gtk.Separator(
                    orientation=Gtk.Orientation.VERTICAL,
                    margin_start=6,
                    margin_end=6,
                    margin_top=5,
                    margin_bottom=5,
                )
            )
        content = Gtk.Box(spacing=6)
        content.append(symbol(name))
        content.append(Gtk.Label(label=label))
        button = Gtk.ToggleButton(child=content, tooltip_text=f"{label} (Ctrl+{i})\n{hint}")
        button.set_action_target_value(GLib.Variant("s", name))
        button.set_action_name("win.tool")
        button.add_css_class("flat")
        button.update_property([Gtk.AccessibleProperty.LABEL], [label])
        strip.append(button)
    return strip


def install_style(display):
    css = Gtk.CssProvider()
    rules = """
    .layouttk-tools { padding: 7px 10px; }
    .layouttk-status { font-size: 0.92em; }
    .layouttk-light .layouttk-inspector { border-left: 1px solid #e6e1ee; }
    .layouttk-dark .layouttk-inspector { border-left: 1px solid #3b334d; }
    .layouttk-nav .inspector-link { padding: 6px 7px; border-radius: 7px; }
    .layouttk-nav .inspector-link:disabled { opacity: 0.48; }
    .layouttk-light .layouttk-nav .inspector-link:hover { background: #eee9f9; }
    .layouttk-dark .layouttk-nav .inspector-link:hover { background: #3b334d; }
    .layouttk-workflow button.suggested-action { background: #6d3de1; color: white; }
    .layouttk-tools button { padding: 5px 8px; border-radius: 8px; }
    .layouttk-nav entry, .layouttk-nav searchentry { border-radius: 8px; }
    .layouttk-nav .caption { font-size: 0.88em; }
    .layouttk-nav listview { background: transparent; }
    .layouttk-light .layouttk-nav, .layouttk-light .layouttk-tools,
    .layouttk-light .layouttk-status, .layouttk-light .layouttk-welcome {
        background: #faf9fc; color: #211d2b;
    }
    .layouttk-dark .layouttk-nav, .layouttk-dark .layouttk-tools,
    .layouttk-dark .layouttk-status, .layouttk-dark .layouttk-welcome {
        background: #211d2b; color: #f6f4fc;
    }
    .layouttk-light .layouttk-nav .caption { color: #655f73; }
    .layouttk-dark .layouttk-nav .caption { color: #d2cce0; }
    .layouttk-light .layouttk-tools button, .layouttk-light .layouttk-nav button.flat,
    .layouttk-light .layouttk-nav listview { color: #211d2b; }
    .layouttk-dark .layouttk-tools button, .layouttk-dark .layouttk-nav button.flat,
    .layouttk-dark .layouttk-nav listview { color: #f6f4fc; }
    .layouttk-light .layouttk-tools button:checked, .layouttk-light .layouttk-nav row:selected {
        background: #ebe4ff; color: #562ac4;
    }
    .layouttk-dark .layouttk-tools button:checked, .layouttk-dark .layouttk-nav row:selected {
        background: #392d55; color: #cebaff;
    }
    .layouttk-light .layouttk-nav entry, .layouttk-light .layouttk-nav searchentry {
        color: #211d2b; background: white; border-color: #dcd7e7;
    }
    .layouttk-dark .layouttk-nav entry, .layouttk-dark .layouttk-nav searchentry {
        color: #f6f4fc; background: #17141f; border-color: #474055;
    }
    .layouttk-nav .active-layer { border-radius: 7px; }
    .layouttk-light .layouttk-nav button.active-edit { background: #ebe4ff; color: #562ac4; }
    .layouttk-dark .layouttk-nav button.active-edit { background: #392d55; color: #cebaff; }
    .layouttk-light .layouttk-nav .active-layer { background: #ebe4ff; color: #562ac4; }
    .layouttk-dark .layouttk-nav .active-layer { background: #392d55; color: #cebaff; }
    .layouttk-light .layouttk-nav .active-layer button.flat:last-child { color: #6d3de1; }
    .layouttk-dark .layouttk-nav .active-layer button.flat:last-child { color: #b498ff; }
    .layouttk-nav button.flat:disabled { opacity: 0.48; }
    .layouttk-nav entry.error { border-color: #ca4258; }
    .layouttk-light .layouttk-nav check:checked { background: #6d3de1; color: #ffffff; }
    .layouttk-dark .layouttk-nav check:checked { background: #b498ff; color: #17141f; }
    .layouttk-light .layouttk-tools menubutton button { background: #ffffff; color: #211d2b; }
    .layouttk-dark .layouttk-tools menubutton button { background: #302b3c; color: #f6f4fc; }
    .layouttk-tools button:disabled { opacity: 0.48; }
    .layouttk-light .layouttk-tools button:hover:not(:checked) { background: #ece7f8; }
    .layouttk-dark .layouttk-tools button:hover:not(:checked) { background: #3b334d; }
    .layouttk-welcome button.suggested-action { background: #6d3de1; color: white; }
    """
    if hasattr(css, "load_from_string"):
        css.load_from_string(rules)
    else:
        css.load_from_data(rules.encode())
    Gtk.StyleContext.add_provider_for_display(display, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
