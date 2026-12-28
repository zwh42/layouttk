"""The launcher is shared with GTK 3. Keep the controls native on both shells."""

from gi.repository import GdkPixbuf, Gtk

from delivery import GTK4
from engine import EXAMPLE, INVERTER, companion


def _box(*children, vertical=False, gap=8):
    group = Gtk.Box(spacing=gap, orientation=Gtk.Orientation.VERTICAL if vertical
                    else Gtk.Orientation.HORIZONTAL)
    for child in children:
        if GTK4:
            group.append(child)
        else:
            group.pack_start(child, False, False, 0)
    return group


def _image(asset, width):
    if asset.startswith("lockup"):
        path = companion("artwork/" + asset, "../brand/" + asset)
    else:
        path = companion("artwork/" + asset, "artwork/" + asset)
    image = Gtk.Image()
    if path.is_file():
        pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), width, -1, True)
        if GTK4:
            return Gtk.Picture.new_for_pixbuf(pixbuf)
        image.set_from_pixbuf(pixbuf)
    return image


def _label(labels, source, dim=False, bold=False):
    label = labels.bind(Gtk.Label(xalign=0), label=source)
    if dim:
        label.set_opacity(0.78)
    if bold:
        if GTK4:
            label.add_css_class("heading")
        else:
            # EL8's Pango bindings predate attr_weight_new.
            style = Gtk.CssProvider()
            style.load_from_data(b"label { font-weight: bold; }")
            label.get_style_context().add_provider(style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    return label


def _logo():
    logos = Gtk.Stack(halign=Gtk.Align.START)
    for style in ("light", "dark"):
        logos.add_named(_image("lockup-" + style + ".png", 226), style)

    def update(*_):
        context = logos.get_style_context()
        fg = context.get_color() if GTK4 else context.get_color(Gtk.StateFlags.NORMAL)
        logos.set_visible_child_name("dark" if fg.green > 0.55 else "light")

    logos.connect("map", update)
    # Toolkit settings own their signal handlers for the entire process.
    settings = logos.get_settings()
    settings.connect("notify::gtk-theme-name", update)
    settings.connect("notify::gtk-application-prefer-dark-theme", update)
    return logos


def welcome(labels, commands):
    """Route all launcher operations through the normal open/new actions."""
    def action(title, key, shortcut, primary=False):
        button = labels.bind(Gtk.Button(), label=title, tooltip_text=shortcut)
        button.set_size_request(232, 40)
        button.connect("clicked", lambda *_: commands(key))
        if primary:
            if GTK4:
                button.add_css_class("suggested-action")
            else:
                button.get_style_context().add_class("suggested-action")
        return button

    def example(key, image, title, origin, hint):
        button = Gtk.Button()
        text = _box(_label(labels, title, bold=True), _label(labels, origin, dim=True),
                    _label(labels, hint), vertical=True)
        row = _box(_image(image + ".png", 124), text, gap=16)
        if GTK4:
            button.set_child(row)
            button.add_css_class("flat")
        else:
            button.add(row)
            button.set_relief(Gtk.ReliefStyle.NONE)
        button.connect("clicked", lambda *_: commands(key))
        return button

    files = _box(_box(_logo(), _label(labels, "Drop a GDSII or OASIS file here", dim=True),
                      vertical=True, gap=12),
                 _box(action("Open File…", "open", "Ctrl+O", True),
                      action("New Layout", "new", "Ctrl+N"),
                      action("Open selected layers…", "open-layers", "Ctrl+Shift+L"), vertical=True),
                 vertical=True, gap=24)
    files.set_valign(Gtk.Align.CENTER)
    samples = []
    if EXAMPLE.is_file():
        samples.append(example("example", "photonic", "Mach–Zehnder interferometer",
                               "SiEPIC   /   OASIS", "Ctrl+3   Drag to export SVG"))
    if INVERTER.is_file():
        samples.append(example("inverter", "inverter", "Inverter",
                               "SKY130   /   GDSII", "Q   Edit vertices"))
    parts = [files]
    if samples:
        parts.extend([Gtk.Separator(orientation=Gtk.Orientation.VERTICAL),
                      _box(_label(labels, "Example layouts", bold=True), *samples, vertical=True, gap=16)])
    content = _box(*parts, gap=36)
    content.set_halign(Gtk.Align.CENTER)
    content.set_valign(Gtk.Align.CENTER)
    return content
