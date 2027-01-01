"""Exercise the installed client, local worker and copy dialog on both GTK versions."""

import os
import struct
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree as ET

from ui_text import language, tr
from delivery import AreaDialog, CopyDialog, GTK4, MarkerDialog
from drawing import Camera, LayerFilter, parse_area


def check_section_edge(area):
    """Cut at the near edge of a triangular prism and pick its front face."""
    from native3d import Stack
    from stack_gl import Renderer
    area.make_current()
    area.attach_buffers()
    a, b, c = (0, 0), (1, 0), (.5, 1)
    data = struct.pack("<18f", *(a+b+c + a+b + b+c + c+a))
    layer = dict(boxes=0, caps=1, edges=3, color="#00ff00", bottom_nm=0, thickness_nm=10, opacity=1)
    state = Stack(dict(window=[0, 0, 100, 100], dbu_nm=1, explicit_heights=True, layers=[layer]))
    state.preset("front")
    gpu = Renderer(data)
    w, h = area.get_allocated_width(), area.get_allocated_height()
    try:
        def pick():
            return gpu.draw(state, w, h, area.get_scale_factor(), (w/2, h/2))
        assert pick() == 0
        state.axis, state.slice = 2, 0
        assert pick() == -1  # The plane touches the prism but removes all of it.
        state.flip = True
        assert pick() == 0
        assert gpu.gl.GetError() == 0
    finally:
        gpu.close()
        area.queue_render()


def exercise_delivery(window, path, items, cell, rectangle):
    """Advance only after GTK has processed each asynchronous engine reply."""
    results = []

    def collect(report, error):
        results.append(report or error)

    def visible():
        if GTK4:
            return sorted(window.nav.visible_layers)
        return sorted(b.pair for b in window.layers.get_children() if b.get_active())

    layers = visible()
    camera = Camera(240, 180, scale=2.5)
    assert camera.clip_window((50.2, 5.4), (200.8, 67.2)) == [-175, 57, 202, 212]
    assert camera.clip_window((200.8000001, 67.2000001), (50.2, 5.4)) == [-175, 56, 203, 212]
    assert LayerFilter("1").matches((1, 10), None)
    assert not LayerFilter("1").matches((10, 0), "metal1")
    assert LayerFilter("CORE").matches((1, 0), "Core pad")
    sidebar = window.nav if GTK4 else window
    sidebar.layer_search.set_text("4294967296/0")
    original = language()
    selected = window.editor.scene.selected
    for tag, title in (("zh-CN", "多边形"), ("en", "Polygon")):
        window.switch_language(tag, save=False)
        assert window.editor.toggle.get_label() == title
        if GTK4:
            assert window.options.get_label() == tr("More")
            controls = {key: button.get_label() for button, prop, key in window.labels.fields
                        if prop == "label" and key in ("Sidebar", "−", "Fit", "+")}
            assert controls == {key: tr(key) for key in ("Sidebar", "−", "Fit", "+")}
        assert sidebar.layer_search.get_text() == "4294967296/0"
        assert visible() == layers and window.editor.scene.selected == selected
    window.switch_language(original, save=False)
    sidebar.layer_search.emit("activate")
    assert visible() == layers
    chosen = layers[:3]
    sidebar.layer_search.set_text("， ".join("{}/{}".format(*pair) for pair in chosen))
    assert visible() == layers
    sidebar.layer_search.emit("activate")
    yield
    assert visible() == chosen
    sidebar.layer_search.set_text("")
    assert visible() == chosen
    sidebar.toggle_all(True)
    yield
    assert visible() == layers
    print("Layer search and isolation passed", flush=True)
    with TemporaryDirectory() as tmp:
        svg = Path(tmp) / "clip.svg"
        window.engine.request("export_svg", collect, path=str(svg), window=rectangle,
                              layers=layers, cell=cell, labels=False, transparent=True)
        yield
        report = results.pop()
        assert report["paths"] and not report["labels"] and report["window"] == rectangle
        assert ET.parse(str(svg)).find(".//*[@id='background']") is None

        html = Path(tmp) / "scene.html"
        window.engine.request("export_3d", collect, path=str(html), window=rectangle,
                              layers=layers, cell=cell)
        yield
        scene = results.pop()
        assert scene["triangles"] and scene["window"] == rectangle and scene["cell"] == cell
        assert scene["size_bytes"] == html.stat().st_size and 'id="model"' in html.read_text()
        window.engine.view_3d(cell, rectangle, layers, collect)
        yield
        mesh = results.pop()
        assert mesh["triangles"] == scene["triangles"] and mesh["window"] == rectangle
        assert mesh["byte_length"] == len(mesh["data"])
        assert [item["pair"] for item in mesh["layers"]] == scene["layers"]
        # Quartz runs the GTK smoke test offscreen. Linux exercises the actual
        # GLArea including hardware or Mesa software GL when available.
        def launch():
            if GTK4:
                window.lookup_action("view-3d").activate(None)
            else:
                window.view_3d()

        if sys.platform == "darwin":
            with patch("native3d.NativeView.present"):
                launch()
                yield
        else:
            launch()
            yield
        view = window.stack_preview
        assert view.source["cell"] == cell and view.stack.layers
        if sys.platform != "darwin":
            for _ in range(40):
                if view.frames or view.failure:
                    break
                yield
            assert view.frames or (view.failure and not os.getenv("LAYOUTTK_REQUIRE_GL")), view.failure
        gpu = view.renderer
        view.isolate(0)
        assert sum(layer["visible"] for layer in view.stack.layers) == 1
        view.select(0)
        view.bottom.set_text("-9")
        view.thickness.set_text("3.5")
        view.apply()
        assert view.stack.layers[0]["bottom_nm"] == -9
        view.thickness.set_text("-1")
        view.apply()
        assert view.stack.layers[0]["thickness_nm"] == 3.5
        view.axis.set_active(1)
        view.flip.set_active(True)
        assert view.stack.cut()[0] == -1
        view.view("top")
        view.zoom(1)
        assert view.stack.zoom > 1
        before = view.frames
        yield
        if gpu:
            for _ in range(20):
                if view.frames > before:
                    break
                yield
            view.area.make_current()
            assert view.renderer is gpu and view.frames > before and gpu.gl.GetError() == 0
            check_section_edge(view.area)
            # Hit a real box in top view using the actual ID shader and
            # framebuffer. Motion and zoom must not replace the VBO.
            boxes = []
            for layer in view.stack.layers:
                for i in range(layer["boxes"]):
                    a, b, x, y = struct.unpack_from("<4f", view.source["data"], layer["offset"] + i*16)
                    boxes.append(((x-a)*(y-b), (x+a)/2, (y+b)/2, layer["index"]))
            if boxes and len(view.rows) > 1:
                _, x, y, target = max(boxes)
                view.reset()
                view.view("top")
                view.isolate(target)
                view.select((target+1) % len(view.rows))
                w, h = view.area.get_allocated_width(), view.area.get_allocated_height()
                sx, sy = view.stack.size
                scale = min(.86*w/sx, .82*h/sy)
                view.start_drag(w/2+(x-sx/2)*scale, h/2-(y-sy/2)*scale, 1, 0)
                view.end_drag()
                for _ in range(20):
                    yield
                    if view.pick is None and view.index == target:
                        break
                assert view.index == target and view.renderer is gpu, (view.index, target)
                print("GPU pick verified", flush=True)
            print("Native 3D GLArea · " + gpu.name, flush=True)
        view.reset()
        assert view.stack.axis == 0 and all(item["visible"] for item in view.stack.layers)
        view.close()
        yield
        print("Native 3D viewport, mesh and layer controls passed", flush=True)

        # A layer sidecar has to work independently of the current layout basename.
        style = str(Path(tmp) / "review.lyp")
        window.engine.request("export_layers", collect, path=style, layers=layers[:1])
        yield
        assert isinstance(results.pop(), dict) and ET.parse(style).getroot().tag == "layer-properties"
        window.engine.request("layer_view", collect, path=style)
        yield
        window.apply_layer_view(results.pop())
        yield
        assert visible() == layers[:1]
        if GTK4:
            window.layer_view("reset")
        else:
            window.layer_view(None, "reset")
        yield
        assert visible() == layers

        selected = next((item for item in items if item["kind"] == "text"), None)
        dialog = CopyDialog(window, path, selected, results.append)
        dialog.gds.set_active(True)
        dialog.gzip.set_active(True)
        dialog.expand.set_active(True)
        if selected:
            dialog.edit.set_active(True)
            dialog.text.set_text("COPY_QA")
        dialog.next_step()
        yield
        assert dialog.ready, dialog.info.get_text()
        dialog.gzip.set_active(False)
        assert not dialog.ready
        dialog.gzip.set_active(True)
        dialog.next_step()
        yield
        assert dialog.ready, dialog.info.get_text()
        copy = Path(tmp) / "review.gds.gz"
        dialog.publish(str(copy))
        yield
        assert results and results.pop() == tr("Saved ") + str(copy), dialog.info.get_text()
        with copy.open("rb") as stream:
            assert stream.read(2) == b"\x1f\x8b"
        window.engine.request("compare", collect, path=str(copy), cell=cell)
        yield
        assert results.pop()["geometry_equal"]
        if Path(path).name == "sky130-inv.gds":
            projected = CopyDialog(window, path, None, results.append)
            projected.gds.set_active(False)
            projected.next_step()
            yield
            assert not projected.ready and "text." in projected.info.get_text()
            projected.anchors.set_active(True)
            projected.next_step()
            yield
            assert projected.ready and tr("Discarding styles on {:,} labels").format(8) in projected.info.get_text()
            destination = Path(tmp) / "sky.oas"
            projected.publish(str(destination))
            yield
            assert destination.is_file() and results.pop() == tr("Saved ") + str(destination)
    yield from exercise_polygons(window)
    if cell == "EBeam_LukasChrostowski_MZI":
        yield from exercise_instance(window)
    # Exercise the first visible layer on a clean in-memory document, then
    # restore the fixture before the final file-to-file comparison.
    window._load(None)
    yield
    editor = window.editor
    assert editor.active and editor.cell == "TOP" and editor.layer.get_text() == "1/0"
    assert editor.pm == 1000 and not editor.modified
    for x, y in [(80, 80), (230, 80), (160, 190)]:
        editor.clicked(x, y)
    editor.complete()
    yield
    assert editor.modified and editor.revision == 1 and editor.scene.selected["layer"] == [1, 0]
    with TemporaryDirectory() as folder:
        db = Path(folder) / "marker.lyrdb"
        db.write_text("<report-database><top-cell>TOP</top-cell><items><item><category>width</category>"
                      "<cell>TOP</cell><values><value>edge: (0,0;0.010,0)</value></values></item>"
                      "</items></report-database>")
        picker = MarkerDialog(window, db)
        yield
        assert picker.go.get_sensitive() and picker.locations[0]["bounds"] == [0, 0, 10, 0]
        picker.jump()
        yield
        assert tuple(editor.view.center) == (5, 0) and visible() == [(1, 0)]
    # Cancelling the scan must preserve the edited in-memory TOP and undo state.
    window._load(path, selected_layers=True)
    yield
    dialog = window.layer_choice
    assert not dialog.submit.get_sensitive()
    dialog.cancel()
    yield
    assert editor.modified and editor.cell == "TOP" and editor.revision == 1
    window.switch_language("zh-CN" if original == "en" else "en", save=False)
    assert editor.modified and editor.cell == "TOP" and editor.revision == 1 and editor.undo
    window.switch_language(original, save=False)
    window._load(path, selected_layers=True)
    yield
    dialog = window.layer_choice
    assert len(dialog.counts) == len(layers)
    if len(layers) > 8:
        dialog.page(1)
        dialog.rows[0][0].set_active(True)
        dialog.page(-1)
        assert len(dialog.selected) == 1
        dialog.clear()
    chosen = [(1, 0), (1, 10), (1, 99)] if cell == "EBeam_LukasChrostowski_MZI" else [(65, 20)]
    dialog.search.set_text(", ".join("{}/{}".format(*tag) for tag in chosen))
    dialog.search.emit("activate")
    assert sorted(dialog.selected) == chosen
    dialog.search.set_text("404/404")
    assert not dialog.mark.get_sensitive() and dialog.submit.get_sensitive()
    dialog.submit.emit("clicked")
    yield
    assert editor.read_only and not editor.toggle.get_sensitive() and visible() == chosen
    assert not editor.bar.get_visible()
    assert tr("Selected layers · Read-only · ") in window.get_title()
    from gi.repository import Gdk
    for key in (Gdk.KEY_p, Gdk.KEY_q, Gdk.KEY_Delete):
        assert not editor.key(key, 0)
    if GTK4:
        assert not window.lookup_action("copy").get_enabled()
        assert window.lookup_action("svg").get_enabled()
    else:
        assert not any(control.get_sensitive() for control in window.complete_controls)
    with TemporaryDirectory() as tmp:
        partial = Path(tmp) / "partial.svg"
        complete = Path(tmp) / "complete.svg"
        window.engine.request("export_svg", collect, path=str(partial), layers=chosen,
                              cell=cell, window=rectangle)
        yield
        assert results.pop()["paths"]
        window._load(path)
        yield
        assert not editor.read_only and editor.toggle.get_sensitive() and visible() == layers
        window.engine.request("export_svg", collect, path=str(complete), layers=chosen,
                              cell=cell, window=rectangle)
        yield
        assert results.pop()["paths"] and partial.read_bytes() == complete.read_bytes()
    print("Read-only selection, scan cancellation and full SVG equivalence passed", flush=True)

    window._load(path)
    yield
    assert not editor.modified and not editor.active
    print("New layout and first polygon passed", flush=True)


def exercise_polygons(window):
    from gi.repository import Gdk

    editor = window.editor
    assert editor.key(Gdk.KEY_p, 0) and editor.active
    editor.layer.set_text("1702/2")
    for x, y in [(80, 65), (190, 65), (190, 170), (80, 170)]:
        editor.clicked(x, y)
    points = [list(p) for p in editor.points]
    assert len(points) == 4
    assert editor.key(Gdk.KEY_Return, 0)
    yield
    assert editor.revision == 1 and editor.modified and not editor.active
    assert editor.scene.selected and editor.scene.selected["layer"] == [1702, 2]
    # Showing a contextual toolbar may trigger another size allocation and frame.
    window.refresh()
    yield
    assert editor.scene.selected and editor.scene.selected["layer"] == [1702, 2]
    editor.key(Gdk.KEY_q, 0)
    yield
    panel = editor.dialog
    assert panel.info["points"] == points and panel.info["layer"] == [1702, 2]
    panel.entries[0][1].set_text("777")
    assert panel.shortcut(Gdk.KEY_Escape)
    assert editor.dialog is None and editor.revision == 1
    editor.key(Gdk.KEY_q, 0)
    yield
    panel = editor.dialog
    assert panel.parsed() == points
    import cairo
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 250, 200)
    panel.draw(panel.drawing, cairo.Context(surface), 250, 200)
    panel.pick_vertex(*panel.projected[2])
    assert panel.focus == 2
    panel.insert(1)
    assert len(panel.rows) == 5
    panel.remove(2)
    panel.entries[1][1].set_text("1.1")
    panel.submit()
    assert panel.error.get_text() and not editor.pending
    panel.entries[1][1].set_text("9223372036854775808")
    panel.submit()
    assert panel.error.get_text() and not editor.pending
    from polygons import coordinate_value, coordinate_text
    for unit in [1, 250, 1000, 5000, 2**32-1]:
        for value in [-(2**63), -1, 0, 1, 2**63-1]:
            assert coordinate_value(coordinate_text(value, unit), unit) == value
    panel.entries[1][1].set_text(str(points[1][0]))
    panel.microns.set_active(True)
    assert panel.pm == 1000 and panel.parsed() == points
    panel.entries[1][1].set_text("0.0005")
    panel.submit()
    assert panel.error.get_text() and not editor.pending
    panel.microns.set_active(False)
    assert panel.microns.get_active() and panel.entries[1][1].get_text() == "0.0005"
    panel.entries[1][1].set_text(coordinate_text(points[1][0]+2, panel.pm))
    panel.entries[1][1].emit("activate")
    yield
    assert editor.revision == 2 and editor.dialog is None
    assert editor.scene.selected["points"][1][0] == points[1][0]+2
    with TemporaryDirectory() as tmp:
        saved = []
        dialog = CopyDialog(window, window.path, editor.scene.selected, saved.append)
        dialog.gzip.set_active(False)
        copy = Path(tmp) / ("after-q" + dialog.suffix)
        dialog.next_step()
        yield
        assert dialog.ready, dialog.info.get_text()
        dialog.publish(str(copy))
        yield
        assert copy.is_file() and saved and not editor.modified
        result = []
        window.engine.request("compare", lambda r, e: result.append(r or e),
                              path=str(copy), cell=editor.cell)
        yield
        assert result.pop()["geometry_equal"]
    editor.key(Gdk.KEY_Delete, 0)
    yield
    assert editor.revision == 3 and editor.scene.selected is None and editor.modified
    editor.key(Gdk.KEY_z, Gdk.ModifierType.CONTROL_MASK)
    yield
    assert editor.revision == 4 and editor.scene.selected["layer"] == [1702, 2] and not editor.modified
    editor.key(Gdk.KEY_y, Gdk.ModifierType.CONTROL_MASK)
    yield
    assert editor.revision == 5
    for _ in range(3):
        editor.key(Gdk.KEY_z, Gdk.ModifierType.CONTROL_MASK)
        yield
    assert editor.modified and not editor.undo and editor.redo
    # Returned to the original input for the subsequent self-comparison.
    # It differs from the last saved copy, so the dirty state is intentional.
    print("Polygon P / Q / Delete / Undo / Redo passed", flush=True)


def exercise_instance(window):
    from gi.repository import Gdk

    editor = window.editor
    for bad in ("0,0,0,1", "1 2 3", "1.5,1,3,4", "1,,2,3,4", "0 1 2 9223372036854775808"):
        assert parse_area(bad) is None
    assert parse_area("-9223372036854775808，-2，9223372036854775807，+3") == [-(2**63), -2, 2**63-1, 3]
    assert parse_area("53000 121000 108000 151000") == [53000, 121000, 108000, 151000]
    area = AreaDialog(window)
    area.entry.set_text("1 2 2 1")
    area.accept(False)
    assert area.error.get_text()
    area.entry.set_text("--window=75000,120000,100000,150000")
    area.accept(False)
    yield
    assert editor.view.center == (87500, 135000)
    area = AreaDialog(window)
    assert parse_area(area.entry.get_text()) == [75000, 120000, 100000, 150000]
    area.cancel()
    print("Exact area navigation passed", flush=True)
    target = next(i for i in editor.scene.items if i["cell"] == "ebeam_y_1550" and
                  i["element"] == 5 and i["occurrence"][0][2] == 1)
    zoomed = editor.view
    editor.select(target)
    editor.key(Gdk.KEY_q, 0)
    yield
    panel = editor.dialog
    assert panel.local.get_active() and not panel.confirmed.get_active()
    panel.entries[2][2].set_text("3600")
    panel.submit()
    yield
    assert editor.view.center == zoomed.center and editor.view.scale == zoomed.scale
    assert editor.scene.selected["cell"] == "ebeam_y_1550_U1"
    assert editor.scene.selected["points"][2] == [94800, 135600]
    assert "ebeam_y_1550_U1" in editor.references
    editor.key(Gdk.KEY_z, Gdk.ModifierType.CONTROL_MASK)
    yield
    assert "ebeam_y_1550_U1" not in editor.references
    assert editor.scene.selected["occurrence"] == target["occurrence"]
    assert editor.view.center == zoomed.center and editor.view.scale == zoomed.scale
    print("Q · Only here preserved the other splitter and undo restored the instance path", flush=True)
