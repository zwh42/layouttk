"""End-to-end checks for a nonempty public layout, without a user's display."""

import sys
import time
import traceback
from pathlib import Path
from tempfile import TemporaryDirectory

import cairo
from canvas import DARK, LIGHT, Camera
from gi.repository import Gdk, GLib, Gtk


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


def activate(window, name, target=None):
    action = window.lookup_action(name)
    assert action.get_enabled(), name
    action.activate(GLib.Variant("s", target) if target else None)


def form(window, name):
    dialogs = []
    window._show_editor = dialogs.append
    try:
        activate(window, name)
        if name == "vertices":
            yield
    finally:
        del window._show_editor
    (dialog,) = dialogs
    inputs = []
    for row in dialog.get_child():
        if isinstance(row, Gtk.Box) and isinstance(row.get_last_child(), (Gtk.Entry, Gtk.DropDown)):
            inputs.append(row.get_last_child())
        if isinstance(row, Gtk.ScrolledWindow):
            inputs.append(row.get_child().get_buffer())
        if isinstance(row, Gtk.CheckButton):
            inputs.append(row)
    return inputs, dialog.get_default_widget()


def exercise_edits(window, path):
    """Operate the real GTK forms and worker without presenting modal dialogs."""
    from viewer import displacement

    assert displacement("+9007199254740993") == 9007199254740993
    assert displacement(str(-(2**63))) == -(2**63)
    for invalid in ("", "1.5", "1_0", str(2**63)):
        try:
            displacement(invalid)
        except ValueError:
            continue
        raise AssertionError(f"Unexpected accepted offset {invalid}")

    canvas = window.canvas
    assert not window.unsaved and not window.can_undo and not window.can_redo
    assert not window.lookup_action("move").get_enabled()
    assert not window.lookup_action("set-text").get_enabled()
    activate(window, "ruler")  # Back to selection.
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

    (buffer,), apply = yield from form(window, "set-text")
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

    activate(window, "undo")
    yield
    assert matches(selected["text"]) and window.can_redo and not window.unsaved
    activate(window, "redo")
    yield
    assert matches("QA_LABEL") and window.unsaved
    if any(i["instance_element"] is not None for i in canvas.items):
        anchor = next(i for i in reversed(canvas.items) if i["instance_element"] is not None)
        canvas.click(*view.screen(*anchor["points"][0]))
        start = canvas.selected
        yield
        assert start["instance_element"] is not None
        x, y = start["points"][0]
        (dx, dy), apply = yield from form(window, "move")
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
        activate(window, "undo")
        yield
        assert window.unsaved == window.dirty
        activate(window, "redo")
        yield
        assert not window.unsaved and window.dirty
        window.open(copy)
        yield
        assert not window.dirty and not window.can_undo and matches("QA_LABEL")


def exercise_drawing(window):
    """Build, edit and read back a drawing using real GTK actions and the shared worker."""
    canvas, settings = window.canvas, window.drawing

    def click(x, y, extend=False):
        canvas.click(*canvas.view.screen(x, y), extend)

    activate(window, "tool", "path")
    activate(window, "new")
    yield
    assert window.cell == "TOP" and window.path is None and not canvas.items
    assert canvas.nm == 1 and not window.dirty and canvas.tool == "inspect"
    assert settings.target() == (1, 0) and canvas.step == 1
    view = canvas.view
    settings.step.set_text("100")
    activate(window, "tool", "rectangle")
    assert canvas.tool == "rectangle" and canvas.step == 100
    drag = next(
        g
        for g in canvas.observe_controllers()
        if isinstance(g, Gtk.GestureDrag) and g.get_button() == Gdk.BUTTON_PRIMARY
    )
    x0, y0 = view.screen(-2010, -990)
    x1, y1 = view.screen(999, 1010)
    drag.emit("drag-begin", x0, y0)
    drag.emit("drag-end", x1 - x0, y1 - y0)
    yield
    assert window.unsaved and canvas.items[0]["local_bounds"] == [-2000, -1000, 1000, 1000]
    guarded = []
    window._confirm_discard = guarded.append
    try:
        activate(window, "new")
        assert len(guarded) == 1 and not window.busy
    finally:
        del window._confirm_discard

    settings.use_layer((5, 2))
    activate(window, "tool", "polygon")
    for point in [(0, -500), (2000, -500), (2000, 1500), (0, 1500)]:
        click(*point)
    canvas.finish()
    yield
    assert len(canvas.items) == 2 and window.nav.visible_layers == {(1, 0), (5, 2)}
    activate(window, "tool", "inspect")
    for operation in range(4):
        click(500, 0)
        click(500, 0, extend=True)
        assert window._elements() == [0, 1] and not window.lookup_action("vertices").get_enabled()
        (choice, layer, dtype, keep), apply = yield from form(window, "boolean")
        assert choice.get_selected() == 0 and not keep.get_active()
        assert layer.get_text() == "5" and dtype.get_text() == "2"
        choice.set_selected(operation)
        layer.set_text("8")
        keep.set_active(operation == 1)
        apply.emit("clicked")
        yield
        assert (8, 2) in window.nav.visible_layers and canvas.view == view
        if operation == 1:
            assert len(canvas.items) == 3
            result = next(i for i in canvas.items if i["layer"] == [8, 2])
            assert result["local_bounds"] == [0, -500, 1000, 1000]
        else:
            assert window.nav.visible_layers == {(8, 2)}
            if operation == 2:
                assert all(i["local_bounds"][2] <= 1000 for i in canvas.items)
        activate(window, "undo")
        yield
        assert len(canvas.items) == 2 and window.nav.visible_layers == {(1, 0), (5, 2)}

    click(-1000, 0)
    click(1500, 0, extend=True)
    (dx, dy), apply = yield from form(window, "translate")
    dx.set_text("7")
    dy.set_text("-3")
    apply.emit("clicked")
    yield
    assert sorted(i["local_bounds"][:2] for i in canvas.items) == [[-1993, -1003], [7, -503]]
    click(-1000, 0)
    click(1500, 0, extend=True)
    # Drag either selected shape to move both. A single click and Escape
    # must never mutate stored geometry. The translation snaps to a multiple
    # of the grid and preserves the off-grid origin set by the numeric form.
    revision = window.revision
    drag.emit("drag-begin", *view.screen(1500, 0))
    drag.emit("drag-end", 0, 0)
    assert window.revision == revision and not window.busy
    click(-1000, 0)
    click(1500, 0, extend=True)
    dx, dy = 212 / view.scale, 326 / view.scale
    drag.emit("drag-begin", *view.screen(1500, 0))
    drag.emit("drag-update", dx, dy)
    assert canvas.drag_delta == (200, -300) and canvas.view == view
    ghost = cairo.ImageSurface(cairo.FORMAT_ARGB32, view.width, view.height)
    canvas._draw(canvas, cairo.Context(ghost), view.width, view.height)
    assert canvas._key(None, Gdk.KEY_Escape, 0, 0)
    drag.emit("drag-end", dx, dy)
    assert not window.busy and window.revision == revision and canvas.drag_delta is None
    drag.emit("drag-begin", *view.screen(-1000, 0))
    drag.emit("drag-end", dx, dy)
    yield
    assert sorted(i["local_bounds"][:2] for i in canvas.items) == [[-1793, -1303], [207, -803]]
    activate(window, "undo")
    yield
    assert window.revision == revision and canvas.view == view
    click(-1000, 0)
    drag.emit("drag-begin", *view.screen(-2400, 2600))
    drag.emit("drag-end", dx, dy)
    yield
    assert window.revision == revision and canvas.view != view
    canvas.move(view)
    yield
    click(-1000, 0)
    click(1500, 0, extend=True)
    activate(window, "delete")
    yield
    assert not canvas.items and not window.nav.layer_keys
    activate(window, "undo")
    yield
    assert len(canvas.items) == 2
    activate(window, "redo")
    yield
    assert not canvas.items
    activate(window, "undo")
    yield

    window.nav.toggle_all(False)
    yield
    settings.use_layer((5, 2))
    settings.width.set_text("200")
    activate(window, "tool", "path")
    click(-1500, 2500)
    click(1500, 2500)
    canvas.finish()
    yield
    assert window.nav.visible_layers == {(5, 2)} and len(canvas.items) == 2
    activate(window, "tool", "inspect")
    click(0, 2500)
    assert canvas.selected["kind"] == "path" and not window.lookup_action("boolean").get_enabled()
    (width, vertices), apply = yield from form(window, "vertices")
    assert width.get_text() == "200"
    assert vertices.get_text(*vertices.get_bounds(), True) == "-1500, 2500\n1500, 2500"
    vertices.set_text("1.5, 0\n0, 5")
    apply.emit("clicked")
    assert not window.busy
    vertices.set_text("-1600, 2600\n1600, 2600")
    width.set_text("300")
    apply.emit("clicked")
    yield
    path = next(i for i in canvas.items if i["kind"] == "path")
    assert path["local_bounds"] == [-1600, 2450, 1600, 2750] and canvas.view == view
    with TemporaryDirectory() as directory:
        for extension in ("gds", "oas"):
            copy = Path(directory) / ("drawing." + extension)
            window.save_copy(copy)
            yield
            assert copy.exists() and not window.unsaved and window.path is None
        window.open(copy)
        yield
        assert window.cell == "TOP" and len(canvas.items) == 3 and not window.dirty


def submit(window, action_name, **fields):
    dialogs = []
    window._show_editor = dialogs.append
    try:
        activate(window, action_name)
    finally:
        del window._show_editor
    (dialog,) = dialogs
    for key, value in fields.items():
        widget = dialog.inputs[key]
        if isinstance(widget, Gtk.DropDown):
            widget.set_selected(value)
        elif isinstance(widget, Gtk.CheckButton):
            widget.set_active(value)
        else:
            widget.set_text(str(value))
    dialog.get_default_widget().emit("clicked")
    assert window.busy, dialog.warning.get_text()


def exercise_workbench(window):
    """Drive the inspector, layer list, batch tools and advisory markers."""
    canvas, nav = window.canvas, window.nav

    activate(window, "new")
    yield
    for layer, a, b in [
        (1, (-2000, -1000), (1000, 1000)),
        (2, (0, -500), (2000, 1500)),
        (10, (0, -3000), (80, -1500)),
        (10, (140, -3000), (1003, -1500)),
    ]:
        window.drawing.use_layer((layer, 0))
        window.draw("rectangle", [a, b])
        yield
    assert len(canvas.items) == 4
    nav.layer_search.set_text("10/")
    nav.filter_layers()
    assert nav.layer_indices == [2] and len(nav.visible_layers) == 3
    nav.isolate((10, 0))
    yield
    assert len(canvas.items) == 2
    nav.restore_layers()
    nav.layer_search.set_text("")
    nav.filter_layers()
    yield
    assert len(canvas.items) == 4

    activate(window, "tool", "marquee")
    canvas.truncated = True
    canvas.marquee((-3000, -3200), (3000, 2000))
    assert not canvas.selection and "Partial" in window.details.get_text()
    canvas.truncated = False
    canvas.marquee((-3000, -1100), (3000, 2000))
    assert window._elements() == [0, 1]
    canvas.marquee((-10, -3200), (90, -1300), True)
    assert window._elements() == [0, 1, 2] and not window.lookup_action("boolean").get_enabled()
    assert window.inspector.buttons["transform"].get_visible()
    activate(window, "tool", "inspect")
    canvas.click(*canvas.view.screen(40, -2200), extend=True)
    assert window._elements() == [0, 1]
    activate(window, "tool", "marquee")

    for name in ("rotate-ccw", "rotate-cw", "flip-x", "flip-y", "duplicate", "relayer"):
        canvas.marquee((-3000, -3200), (3000, 2000))
        assert window._elements() == [0, 1, 2, 3]
        revision = window.revision
        if name == "duplicate":
            submit(window, name, columns=2, rows=1, dx=-500)
        elif name == "relayer":
            submit(window, name, layer=21, datatype=5)
        elif name == "rotate-ccw":
            submit(window, name, x=-20, y=40)
        else:
            submit(window, name)
        yield
        assert window.revision != revision and not canvas.selection
        if name == "duplicate":
            assert len(canvas.items) == 8
        elif name == "relayer":
            assert nav.visible_layers == {(21, 5)}
        activate(window, "undo")
        yield
        assert window.revision == revision and len(canvas.items) == 4

    submit(window, "layer-boolean", left=0, right=1, operation=2, layer=3, datatype=0)
    yield
    assert nav.visible_layers == {(1, 0), (2, 0), (3, 0), (10, 0)} and len(canvas.items) > 4
    revision = window.revision
    submit(window, "inspect-rules", layer=10, datatype=0, grid=10, min_width=100, min_space=100)
    yield
    assert window.revision == revision and window.inspector.get_visible_child_name() == "issues"
    issues = window.inspector.issue_data
    assert {issue["rule"]: issue["actual"] for issue in issues} == {
        "width": 80,
        "space": 60,
        "off_grid": 3,
    }
    window.inspector.issues.emit("activate", 0)
    yield
    assert canvas.marker == tuple(issues[0].get("focus") or issues[0]["bounds"])
    # Newer workers may pinpoint a gap between much larger features.
    space = next(i for i in issues if i["rule"] == "space")
    window.show_issue(dict(space, focus=[80, -2000, 140, -2000]))
    yield
    assert canvas.marker == (80, -2000, 140, -2000) and canvas.view.center == (110, -2000)
    window.close_issues()
    assert not canvas.marker
    submit(window, "ring", layer=11, datatype=0)
    yield
    assert (11, 0) in nav.visible_layers and canvas.view == canvas.view.fit(canvas.bounds)
    assert len([i for i in canvas.items if i["layer"] == [11, 0]]) == 5
    assert window.overview.mask is not None
    canvas.zoom(0.25)
    yield
    assert window.overview.get_visible()
    view = canvas.view
    window.overview._center(None, 1, 28, 40)
    yield
    assert canvas.view.center != view.center and canvas.view.scale == view.scale
    nav.isolate((11, 0))
    yield
    assert window.overview.mask is None
    nav.restore_layers()
    activate(window, "undo")
    yield
    assert (11, 0) not in nav.visible_layers and window.revision == revision


def exercise_precision(window):
    """Exercise the same gestures and placement forms used by the main window."""
    canvas = window.canvas
    window._confirm_discard = lambda proceed: proceed()
    try:
        activate(window, "new")
    finally:
        del window._confirm_discard
    yield
    submit(window, "add-cell", name="PAD")
    yield
    assert window.cell == "PAD" and len(window.nav.cells) == 2
    activate(window, "undo")
    yield
    assert window.cell == "TOP" and "PAD" not in window.nav.cells
    activate(window, "redo")
    yield
    window.choose_cell("PAD")
    yield
    window.draw("rectangle", [[1003, 0], [2303, 1000]])
    yield
    window.drawing.width.set_text("200")
    window.draw("path", [[-2500, 500], [0, 500]])
    yield
    window.drawing.step.set_text("100")
    view = canvas.view
    canvas.click(*view.screen(-1800, 500))
    assert canvas.selected["kind"] == "path"
    activate(window, "handles")
    yield
    assert tuple(canvas.handles.points[-1]) == (0, 500) and canvas.handles.width == 200
    target = view.screen(1010, 500)
    assert canvas.snapped(*target) == (1003, 500)
    assert canvas.snapped(*target, alt=True) == (1000, 500)
    activate(window, "smart-snap")
    assert canvas.snapped(*target) == (1000, 500)
    activate(window, "smart-snap")
    drag = next(
        g
        for g in canvas.observe_controllers()
        if isinstance(g, Gtk.GestureDrag) and g.get_button() == Gdk.BUTTON_PRIMARY
    )
    start = view.screen(0, 500)
    delta = (target[0] - start[0], target[1] - start[1])
    revision = window.revision
    drag.emit("drag-begin", *start)
    drag.emit("drag-update", *delta)
    assert canvas.handles.target == (1003, 500)
    canvas._key(None, Gdk.KEY_Escape, 0, 0)
    drag.emit("drag-end", *delta)
    assert not window.busy and window.revision == revision
    if not canvas.handles:
        activate(window, "handles")
        yield
    drag.emit("drag-begin", *start)
    drag.emit("drag-end", *delta)
    yield
    assert canvas.handles.points[-1] == (1003, 500) and window.revision != revision
    assert next(i["local_bounds"] for i in canvas.items if i["kind"] == "path") == [
        -2500,
        400,
        1003,
        600,
    ]
    # Continue editing without picking the shape again. Each release creates
    # one revision. Midpoint insert and Delete preserve both mode and width.
    drag.emit("drag-begin", *view.screen(1003, 500))
    drag.emit("drag-end", -803 / view.scale, 0)
    yield
    assert canvas.handles.points[-1] == (200, 500) and canvas.handles.width == 200
    canvas.click(*view.screen(-1150, 500))
    yield
    assert len(canvas.handles.points) == 3
    canvas.click(*view.screen(-1150, 500))
    canvas._key(None, Gdk.KEY_Delete, 0, 0)
    yield
    assert len(canvas.handles.points) == 2
    canvas._key(None, Gdk.KEY_Escape, 0, 0)
    assert not canvas.handles
    for _ in range(4):
        activate(window, "undo")
        yield
    assert revision == window.revision
    window.choose_cell("TOP")
    yield
    submit(window, "place", target=0, x=2000, y=0, angle=0, mirror=False)
    yield
    assert window.nav.cells["TOP"]["dependencies"] == ["PAD"]
    canvas.click(*canvas.view.screen(3500, 500))
    yield
    assert window.instance_info["target"] == "PAD"
    parent_view = canvas.view
    activate(window, "enter-cell")
    yield
    assert window.cell == "PAD" and window.parents
    activate(window, "back")
    yield
    assert canvas.view == parent_view and window.cell == "TOP"
    canvas.click(*canvas.view.screen(3500, 500))
    yield
    submit(window, "edit-instance", x=100, y=200, angle=90, mirror=True)
    yield
    canvas.click(*canvas.view.screen(600, 1700))
    yield
    assert window.instance_info["mirror"] and window.instance_info["origin"] == [100, 200]
    activate(window, "remove-instance")
    yield
    assert not canvas.items and "PAD" in window.nav.cells
    activate(window, "undo")
    yield
    revision = window.revision
    submit(window, "drc", layer=1, datatype=0, grid=0, min_width=0, min_space=0, min_area=2000000)
    yield
    issues = window.inspector.issue_data
    area = next(i for i in issues if i["rule"] == "area")
    assert area["actual"] == 1300000 and any("PAD" in source for source in area["sources"])
    window.inspector.issues.emit("activate", issues.index(area))
    yield
    assert canvas.marker == tuple(area["bounds"]) and window.revision == revision
    window.close_issues()
    submit(window, "ring-pcell", layer=7, datatype=0, x=20000, y=0)
    yield
    canvas.click(*canvas.view.screen(20000, -5700))
    yield
    assert window.instance_info["pcell"]["radius"] == 5000
    original = window.instance_info["target"]
    submit(window, "edit-pcell", radius=4800, gap=400)
    yield
    canvas.click(*canvas.view.screen(20000, -5700))
    yield
    assert window.instance_info["pcell"]["radius"] == 4800
    activate(window, "undo")
    yield
    canvas.click(*canvas.view.screen(20000, -5700))
    yield
    assert window.instance_info["target"] == original
    activate(window, "enter-cell")
    yield
    assert window.cell == original
    activate(window, "undo")
    yield
    assert window.cell == "TOP" and original not in window.nav.cells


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
        yield from exercise_drawing(window)
        yield from exercise_workbench(window)
        yield from exercise_precision(window)
        print(f"GTK smoke passed · {root} · {size} objects", flush=True)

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
