"""End-to-end checks for a nonempty public layout, without a user's display."""

import sys
import time
import traceback

import cairo
from canvas import Camera
from smoke_delivery import exercise_delivery
from gi.repository import GLib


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
    from engine import INVERTER
    inverter = path.resolve() == INVERTER.resolve()
    if inverter:
        window.lookup_action("inverter").activate(None)
    else:
        window.open(path)

    def steps():
        for x in (2**61, -(2**61)):
            camera = Camera(800, 600, (x, 0), 0.125)
            point = x + 7, 11
            pixel = camera.screen(*point)
            assert camera.zoom(0.5, pixel).world(*pixel) == point
            a, b = (391, 317), (417, 291)
            assert camera.clip_window(a, b) == camera.clip_window(b, a) == [x - 2, -3, x + 3, 2]
            assert camera.clip_window((0, 0), (2, 100)) is None
        assert window.cell and canvas.items and canvas.scene
        if inverter:
            assert canvas.selected["element"] == 13 and canvas.selected["layer"] == [65, 20]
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
        window.lookup_action("ruler").activate(None)
        canvas.click(200, 200)
        canvas.click(400, 200)
        assert canvas.start != canvas.end and "Δx" in window.details.get_text()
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
        window.lookup_action("svg").activate(None)
        assert canvas.clipping and not canvas.measure
        save = canvas.export_svg
        rectangles = []
        canvas.export_svg = rectangles.append
        canvas._begin(None, canvas.view.width, canvas.view.height)
        canvas._update(None, -canvas.view.width, -canvas.view.height)
        assert canvas.clip_box
        canvas._draw(canvas, cairo.Context(preview), canvas.view.width, canvas.view.height)
        canvas._end(None, -canvas.view.width, -canvas.view.height)
        canvas.export_svg = save
        window.cancel_svg()
        assert not canvas.clipping and len(rectangles) == 1
        yield from exercise_delivery(window, path, canvas.items, root, rectangles[0])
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
        for op in ("doctor", "repair", "optimize"):
            window.engine.request(op, lambda data, err: results.append(data))
            yield
            assert results[-1]["records_before"] >= results[-1]["records_after"]
        print(f"GTK smoke passed · {window.cell} · {size} objects", flush=True)

    run = steps()

    def check():
        try:
            if sys.platform == "darwin":
                window.allocate(1240, 800, -1, None)
            if getattr(window, "last_error", None):
                raise RuntimeError(window.last_error)
            if time.monotonic() > limit:
                raise TimeoutError(
                    f"GTK smoke timed out at request {window.engine.serial}, "
                    f"busy={window.busy}, running={window.engine.running}, "
                    f"cell={window.cell}, scene={bool(canvas.scene)}")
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
