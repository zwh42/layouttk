#!/usr/bin/python3
"""GTK 3 shell for Enterprise Linux 8's system Python. No wheel required."""

import argparse
import json
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_foreign("cairo")
from gi.repository import Gdk, GLib, Gtk

from drawing import Camera, PALETTE, draw_grid, draw_items
from engine import Engine


class Viewer(Gtk.Window):
    def __init__(self, smoke):
        super().__init__(title="layouttk · EL8")
        self.set_icon_from_file(str(Path(__file__).with_name("layouttk.png")))
        self.set_default_size(1050, 720)
        self.smoke = smoke
        self.result = 1 if smoke else 0
        self.engine = Engine()
        self.connect("destroy", self.shutdown)
        self.camera = Camera(1, 1)
        self.items, self.bounds, self.colors = [], {}, {}
        self.generation = 0
        self.nm, self.drag = 1, None
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        self.add(box)
        toolbar = Gtk.Box(spacing=5, margin=6)
        box.pack_start(toolbar, False, False, 0)
        for title, callback in (
            ("Open", self.choose),
            ("Fit", self.fit),
            ("Doctor", lambda _: self.engine.request("doctor", self.report)),
            ("Preview repair", lambda _: self.engine.request("repair", self.report)),
            ("Preview optimization", lambda _: self.engine.request("optimize", self.report)),
            ("Check GDS", lambda _: self.check("gds")),
            ("Check OASIS", lambda _: self.check("oas")),
            ("Compare", lambda _: self.choose(compare=True)),
        ):
            button = Gtk.Button(label=title)
            button.connect("clicked", callback)
            toolbar.pack_start(button, False, False, 0)
        self.cells = Gtk.ComboBoxText()
        self.cells.connect("changed", self.fit)
        toolbar.pack_start(self.cells, True, True, 0)
        body = Gtk.Box()
        box.pack_start(body, True, True, 0)
        scroll = Gtk.ScrolledWindow()
        scroll.set_size_request(180, -1)
        self.layers = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        scroll.add(self.layers)
        body.pack_start(scroll, False, False, 0)
        self.canvas = Gtk.DrawingArea()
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
        self.status = Gtk.Label(
            label="Open GDSII or OASIS · drag to pan · scroll to zoom", xalign=0
        )
        self.status.set_selectable(True)
        self.status.set_ellipsize(3)
        box.pack_start(self.status, False, False, 6)

    def shutdown(self, *_):
        self.engine.close()
        Gtk.main_quit()

    def choose(self, button=None, compare=False):
        dialog = Gtk.FileChooserDialog(
            title="Choose layout", transient_for=self, action=Gtk.FileChooserAction.OPEN
        )
        dialog.add_buttons(
            "Cancel", Gtk.ResponseType.CANCEL, "Open", Gtk.ResponseType.OK
        )
        if dialog.run() == Gtk.ResponseType.OK:
            path = dialog.get_filename()
            if compare:
                self.engine.request(
                    "compare", self.report, path=path, cell=self.cells.get_active_text()
                )
            else:
                self.load(path)
        dialog.destroy()

    def check(self, target):
        self.engine.request("check", self.report, to=target)

    def report(self, data, error):
        text = error or json.dumps(data, indent=2, ensure_ascii=False)
        dialog = Gtk.Dialog(title="layouttk report", transient_for=self)
        dialog.add_button("Close", Gtk.ResponseType.CLOSE)
        view = Gtk.TextView(editable=False, monospace=True)
        view.get_buffer().set_text(text)
        scroll = Gtk.ScrolledWindow()
        scroll.add(view)
        dialog.get_content_area().add(scroll)
        dialog.set_default_size(720, 480)
        dialog.show_all()
        dialog.run()
        dialog.destroy()

    def load(self, path):
        self.status.set_text("Opening…")
        self.engine.request("open", self.opened, path=str(Path(path).resolve()))

    def opened(self, data, error):
        if error or not data["top_cells"]:
            self.status.set_text(error or "No top cells")
            return
        self.cells.remove_all()
        self.nm = data["dbu_nm"]
        self.bounds = {c["name"]: c["bounds"] for c in data["cells"]}
        for name in sorted(self.bounds):
            self.cells.append_text(name)
        for child in self.layers.get_children():
            self.layers.remove(child)
        self.colors = {}
        for i, row in enumerate(data["layers"]):
            pair = row["number"], row["datatype"]
            self.colors[pair] = PALETTE[i % len(PALETTE)]
            toggle = Gtk.CheckButton(label="{}/{} {}".format(*pair, row["name"] or ""))
            toggle.pair = pair
            toggle.set_active(True)
            toggle.connect("toggled", self.refresh)
            self.layers.pack_start(toggle, False, False, 0)
        self.layers.show_all()
        self.cells.set_active(sorted(self.bounds).index(data["top_cells"][0]))

    def fit(self, *_):
        name = self.cells.get_active_text()
        if name is not None:
            self.camera = self.camera.fit(self.bounds[name])
            self.refresh()

    def resize(self, widget, rect):
        self.camera = self.camera._replace(
            width=max(1, rect.width), height=max(1, rect.height)
        )
        self.refresh()

    def start(self, widget, event):
        self.drag = event.x, event.y

    def stop(self, *_):
        self.drag = None

    def pan(self, widget, event):
        if self.drag:
            x, y = self.drag
            scale = self.camera.scale
            self.camera = self.camera.moved(
                (x - event.x) * scale, (event.y - y) * scale
            )
            self.start(widget, event)
            self.refresh()

    def zoom(self, widget, event):
        factor = 0.75 if event.direction == Gdk.ScrollDirection.UP else 4 / 3
        self.camera = self.camera.zoom(factor, (event.x, event.y))
        self.refresh()
        return True

    def refresh(self, *_):
        cell = self.cells.get_active_text()
        if cell is None:
            return
        self.generation += 1
        token = self.generation
        view = self.camera

        def display(data, error):
            if token != self.generation:
                return
            self.items = [] if error else data["items"]
            self.status.set_text(
                error
                or (
                    "Partial preview · zoom in"
                    if data["truncated"]
                    else "{} items · {} nm/DBU".format(len(self.items), self.nm)
                )
            )
            self.canvas.queue_draw()

        self.engine.request(
            "frame",
            display,
            cell=cell,
            window=view.window,
            dbu_per_pixel=view.scale,
            layers=[b.pair for b in self.layers.get_children() if b.get_active()],
        )

    def draw(self, widget, ctx):
        draw_grid(ctx, self.camera, self.nm)
        draw_items(ctx, self.camera, self.items, self.colors)
        if self.smoke and self.items:
            print("GTK3 smoke passed", len(self.items), flush=True)
            self.result = 0
            GLib.idle_add(self.destroy)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", nargs="?")
    parser.add_argument("--smoke-test", action="store_true")
    args = parser.parse_args()
    window = Viewer(args.smoke_test)
    window.show_all()
    if args.path:
        window.load(args.path)
    if args.smoke_test:
        GLib.timeout_add_seconds(45, window.destroy)
    Gtk.main()
    sys.exit(window.result)
