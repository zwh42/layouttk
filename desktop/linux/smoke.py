"""End-to-end checks for a nonempty public layout, without a user's display."""

import sys
import time
import traceback
from pathlib import Path
from tempfile import TemporaryDirectory

import cairo
from canvas import DARK, LIGHT, Camera
from gi.repository import GLib


def exercise_appearance(window):
    """Check palette changes against the actual Cairo scene and overlay."""
    canvas = window.canvas
    action = window.lookup_action("appearance")
    view, selected, ruler = canvas.view, canvas.selected, (canvas.start, canvas.end)
    system = canvas.palette
    visible = window.nav.visible_layers.copy()

    def pixel(rgb):
        value = bytes([255] + [round(c * 255) for c in rgb])
        return value[::-1] if sys.byteorder == "little" else value

    for mode, palette in (("dark", DARK), ("light", LIGHT), ("system", system)):
        action.activate(GLib.Variant("s", mode))
        assert canvas.palette is window.nav.palette is palette
        assert canvas.colors == window.nav.layer_colors()
        assert window.nav.visible_layers == visible and canvas.view == view
        assert canvas.selected is selected and (canvas.start, canvas.end) == ruler
        image = cairo.ImageSurface(cairo.FORMAT_ARGB32, view.width, view.height)
        canvas._draw(canvas, cairo.Context(image), view.width, view.height)
        pixels = bytes(image.get_data())
        assert pixel(palette.background) in pixels
        if canvas.end:
            assert pixel(palette.accent) in pixels
        if selected:
            assert pixel(palette.ink) in pixels
        swatch = cairo.ImageSurface(cairo.FORMAT_ARGB32, 14, 14)
        color = canvas.colors[window.nav.layer_keys[0]]
        window.nav._swatch(canvas, cairo.Context(swatch), 14, 14, color)
        assert pixel(palette.layer(0)) in bytes(swatch.get_data())


def exercise_edits(window, path):
    """Operate the real GTK forms and worker without presenting modal dialogs."""
    from gi.repository import Gtk

    from viewer import displacement

    assert displacement("+9007199254740993") == 9007199254740993
    assert displacement(str(-(2**63))) == -(2**63)
    for invalid in ("", "1.5", "1_0", str(2**63)):
        try:
            displacement(invalid)
        except ValueError:
            continue
        raise AssertionError(f"Unexpected accepted offset {invalid}")

    def activate(name):
        action = window.lookup_action(name)
        assert action.get_enabled(), name
        action.activate(None)

    def form(name):
        dialogs = []
        window._show_editor = dialogs.append
        try:
            activate(name)
        finally:
            del window._show_editor
        (dialog,) = dialogs
        inputs = []
        row = dialog.get_child().get_first_child()
        while row:
            if isinstance(row, Gtk.Box) and isinstance(row.get_last_child(), Gtk.Entry):
                inputs.append(row.get_last_child())
            if isinstance(row, Gtk.ScrolledWindow):
                inputs.append(row.get_child().get_buffer())
            row = row.get_next_sibling()
        return inputs, dialog.get_default_widget()

    canvas = window.canvas
    assert not window.unsaved and not window.can_undo and not window.can_redo
    assert not window.lookup_action("move").get_enabled()
    assert not window.lookup_action("set-text").get_enabled()
    activate("ruler")  # Back to selection.
    labels = [i for i in canvas.items if i["kind"] == "text"]
    if not labels:
        return
    original = path.read_bytes()
    text_layer = tuple(labels[0]["layer"])
    window.nav.visible_layers = {text_layer}
    window.layers_changed()
    yield
    view = canvas.view
    canvas.click(*view.screen(*labels[0]["points"][0]))
    selected = canvas.selected
    assert selected and selected["kind"] == "text"
    source = selected["cell"], selected["element"]

    def matches(text):
        changed = [i for i in canvas.items if (i["cell"], i["element"]) == source]
        return changed and all(i["text"] == text for i in changed)

    (buffer,), apply = form("set-text")
    assert buffer.get_text(*buffer.get_bounds(), True) == selected["text"]
    long_label = "X" * 70_000 + "\nEND"
    buffer.set_text(long_label)
    assert buffer.get_text(*buffer.get_bounds(), True) == long_label
    buffer.set_text("NON_ASCII_µ")
    apply.emit("clicked")
    assert not window.busy and not window.unsaved
    buffer.set_text("QA_LABEL")
    apply.emit("clicked")
    yield
    assert matches("QA_LABEL")
    assert window.unsaved and window.can_undo and not window.can_redo
    assert view == canvas.view and window.nav.visible_layers == {text_layer}

    # Cancelled Open and Close must not change the current snapshot.
    requests = []
    window._confirm_discard = requests.append
    try:
        window.open(path)
        assert window.emit("close-request")
        assert len(requests) == 2 and not window.busy and window.unsaved
    finally:
        del window._confirm_discard

    activate("undo")
    yield
    assert matches(selected["text"]) and window.can_redo and not window.unsaved
    activate("redo")
    yield
    assert matches("QA_LABEL") and window.unsaved
    if any(i["instance_element"] is not None for i in canvas.items):
        anchor = next(i for i in reversed(canvas.items) if i["instance_element"] is not None)
        canvas.click(*view.screen(*anchor["points"][0]))
        start = canvas.selected
        assert start["instance_element"] is not None
        x, y = start["points"][0]
        (dx, dy), apply = form("move")
        dx.set_text("1.5")
        apply.emit("clicked")
        assert not window.busy
        dx.set_text("17")
        dy.set_text("-23")
        apply.emit("clicked")
        yield
        assert any(
            item["instance_element"] == start["instance_element"]
            and item["points"][0] == [x + 17, y - 23]
            for item in canvas.items
        )
        assert view == canvas.view and window.nav.visible_layers == {text_layer}
    with TemporaryDirectory() as directory:
        copy = Path(directory) / ("edited" + path.suffix)
        copy.write_bytes(b"existing")
        window.save_copy(copy)
        assert window.last_error and copy.read_bytes() == b"existing" and window.unsaved
        window.last_error = None
        copy.unlink()
        if path.name == "openebl-mzi.oas":
            # The fixture contains records that cannot be represented in GDSII.
            incompatible = copy.with_suffix(".gds")
            failures = []
            revision = window.revision
            window.error = failures.append
            try:
                window.save_copy(incompatible)
                yield
            finally:
                del window.error
            assert failures and not incompatible.exists()
            assert window.unsaved and window.revision == revision
        window.save_copy(copy)
        yield
        assert copy.is_file() and not window.unsaved
        assert window.path == path.absolute() and path.read_bytes() == original
        results = []
        window.engine.request(
            "compare", lambda data, err: results.append(data), path=str(copy), cell=window.cell
        )
        yield
        assert results[0]["geometry_equal"] and results[0]["stored_equal"]
        activate("undo")
        yield
        assert window.unsaved == window.dirty
        activate("redo")
        yield
        assert not window.unsaved and window.dirty
        window.open(copy)
        yield
        assert not window.dirty and not window.can_undo and matches("QA_LABEL")


def exercise(window, path):
    app = window.get_application()
    limit = time.monotonic() + 40
    canvas = window.canvas
    if sys.platform == "darwin":
        # GTK's Quartz backend has no Xvfb. Allocate offscreen when testing there.
        window.realize()
        window.allocate(1240, 800, -1, None)
    else:
        window.present()
    window.open(path)

    def steps():
        for x in (2**61, -(2**61)):
            camera = Camera(800, 600, (x, 0), 0.125)
            point = x + 7, 11
            pixel = camera.screen(*point)
            assert camera.zoom(0.5, pixel).world(*pixel) == point
        assert window.cell and canvas.items and canvas.scene
        size = len(canvas.items)
        preview = cairo.ImageSurface(cairo.FORMAT_ARGB32, canvas.view.width, canvas.view.height)
        canvas._draw(canvas, cairo.Context(preview), canvas.view.width, canvas.view.height)
        root = window.cell
        model = window.nav.tree.get_model()
        if model.get_item(0).is_expandable():
            model.get_item(0).set_expanded(True)
            window.nav.tree.emit("activate", 1)
            yield
            assert window.cell in window.nav.cells[root]["dependencies"]
            window.nav.search.set_text(root)
            window.nav.search.emit("activate")
            yield
            assert window.cell == root
        # Inspect one vertex, then use the real two-point ruler and viewport actions.
        canvas.click(*canvas.view.screen(*canvas.items[0]["points"][0]))
        assert canvas.selected and window.details.get_text()
        exercise_appearance(window)
        window.lookup_action("ruler").activate(None)
        canvas.click(200, 200)
        canvas.click(400, 200)
        assert canvas.start != canvas.end and "Δx" in window.details.get_text()
        exercise_appearance(window)
        before = canvas.view
        canvas.zoom(0.6, (200, 200))
        canvas.zoom(0.5, (200, 200))
        assert canvas.view.scale < before.scale
        window.nav.toggle_all(False)
        yield
        assert not canvas.items
        window.nav.toggle_all(True)
        canvas.fit()
        yield
        assert len(canvas.items) == size
        results = []
        window.engine.request(
            "check",
            lambda data, err: results.append(data),
            to="gds" if path.suffix.lower() == ".gds" else "oas",
        )
        window.engine.request(
            "compare",
            lambda data, err: results.append(data),
            path=str(path.resolve()),
            cell=window.cell,
        )
        yield
        assert results[0]["can_write"]
        assert results[1]["geometry_equal"] and results[1]["stored_equal"]
        yield from exercise_edits(window, path)
        print(f"GTK smoke passed · {window.cell} · {size} objects", flush=True)

    run = steps()

    def check():
        try:
            if sys.platform == "darwin":
                window.allocate(1240, 800, -1, None)
            if getattr(window, "last_error", None):
                raise RuntimeError(window.last_error)
            if time.monotonic() > limit:
                raise TimeoutError("GTK smoke timed out")
            if not window.engine.running and not window.busy and canvas.scene:
                next(run)
            return True
        except StopIteration:
            app.result = 0
        except Exception:  # noqa: BLE001 - any failed callback must exit the GTK event loop
            traceback.print_exc()
        app.quit()
        return False

    GLib.timeout_add(100, check)
