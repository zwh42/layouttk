"""Whole-layout copy options shared by GTK 3 (Python 3.6+) and GTK 4."""

from pathlib import Path

from ui_text import tr
from gi.repository import Gdk, Gtk

from drawing import LayerFilter, parse_area

GTK4 = Gtk.get_major_version() >= 4


def open_document(owner, path, selected_layers, opened, busy, notice):
    """Keep the previous scene on cancel, invalid layers and stale scans."""
    if path is None:
        owner.engine.request("new_layout", opened, discard_changes=True)
        return
    try:
        path = Path(path).resolve()
        if not selected_layers and path.stat().st_size <= 512 * 1024 * 1024:
            owner.engine.request("open", opened, path=str(path), discard_changes=True)
            return
    except (OSError, RuntimeError) as exc:
        opened(None, str(exc))
        return

    def scanned(report, error):
        if error or not report["layers"]:
            opened(None, error or tr("No layers to load."))
            return
        busy(False)
        notice("")

        def finish(pairs):
            owner.layer_choice = None
            if not pairs:
                if owner.path:
                    owner.refresh()
                return
            busy(True)
            notice(tr("Opening selected layers…"))
            owner.engine.request("open_layers", opened, path=str(path), layers=pairs,
                                 stamp=report["stamp"], discard_changes=True)

        owner.layer_choice = LayerChoiceDialog(owner, path.name, report, finish)
        owner.layer_choice.present()

    notice(tr("Scanning layers…"))
    owner.engine.request("scan_layers", scanned, path=str(path))


class LayerChoiceDialog(Gtk.Window):
    """Use a fixed set of native widgets even for files with thousands of pairs."""

    def __init__(self, owner, filename, scan, finish):
        super().__init__(title=tr("Open selected layers"), transient_for=owner, modal=True)
        self.set_destroy_with_parent(True)
        self.finish = finish
        self.selected = set()
        self.counts = {(r["number"], r["datatype"]): (r["shapes"], r["texts"]) for r in scan["layers"]}
        self.rows = []
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
        for side in ("start", "end", "top", "bottom"):
            getattr(body, "set_margin_" + side)(16)

        def add(box, widget):
            if GTK4:
                box.append(widget)
            else:
                box.pack_start(widget, False, False, 0)
            return widget

        def button(box, label, callback):
            item = add(box, Gtk.Button(label=label))
            item.connect("clicked", callback)
            return item

        title = tr("{}  ·  {} cells  ·  {:.6g} nm/DBU").format(filename, scan["cells"], scan["dbu_nm"])
        add(body, Gtk.Label(label=title, xalign=0, ellipsize=3, max_width_chars=65))
        add(body, Gtk.Label(label=tr("Inspect and export SVG only. Each array counts as one record."), xalign=0))
        actions = add(body, Gtk.Box(spacing=6))
        self.search = add(actions, Gtk.Entry())
        self.search.set_placeholder_text(tr("e.g. 1/0 1/10 1/99"))
        self.search.set_tooltip_text(tr("Filter by layer or layer/type"))
        self.search.set_width_chars(24)
        self.search.set_hexpand(True)
        self.search.connect("changed", self.filter_rows)
        self.search.connect("activate", self.add_matches)
        self.mark = button(actions, tr("Select matches"), self.add_matches)
        button(actions, tr("Clear"), self.clear)
        grid = add(body, Gtk.Grid(column_spacing=20, row_spacing=3))
        for i, title in enumerate((tr("Layer / Type"), tr("Shapes"), tr("Texts"))):
            label = Gtk.Label(label=title, xalign=1 if i else 0)
            label.set_hexpand(True)
            grid.attach(label, i, 0, 1, 1)
        for i in range(8):
            check = Gtk.CheckButton()
            shapes, texts = Gtk.Label(xalign=1), Gtk.Label(xalign=1)
            check.connect("toggled", self.toggle)
            self.rows.append((check, shapes, texts))
            for c, item in enumerate(self.rows[-1]):
                grid.attach(item, c, i + 1, 1, 1)
        pages = add(body, Gtk.Box(spacing=6))
        self.range_label = add(pages, Gtk.Label(xalign=0))
        self.range_label.set_hexpand(True)
        self.back = button(pages, tr("Previous"), lambda *_: self.page(-1))
        self.next = button(pages, tr("Next"), lambda *_: self.page(1))
        add(body, Gtk.Separator())
        footer = add(body, Gtk.Box(spacing=8))
        self.summary = add(footer, Gtk.Label(xalign=0))
        self.summary.set_hexpand(True)
        button(footer, tr("Cancel"), self.cancel)
        self.submit = button(footer, tr("Open read-only"), self.accept)
        if GTK4:
            self.set_child(body)
            self.connect("close-request", self.cancel)
            keys = Gtk.EventControllerKey.new()
            keys.connect("key-pressed", lambda _, key, *_args: self.cancel() if key == Gdk.KEY_Escape else False)
            self.add_controller(keys)
            self.submit.add_css_class("suggested-action")
        else:
            self.add(body)
            self.connect("delete-event", self.cancel)
            self.connect("key-press-event", lambda _, e: self.cancel() if e.keyval == Gdk.KEY_Escape else False)
            self.show_all()
        self.filter_rows()
        self.search.grab_focus()

    def filter_rows(self, *_):
        query = LayerFilter(self.search.get_text())
        self.matches = [pair for pair in self.counts if query.matches(pair, None)]
        self.start = 0
        self.page(0)

    def page(self, delta):
        length = len(self.rows)
        count = len(self.matches)
        self.start += delta * length
        end = min(count, self.start + length)
        self.range_label.set_text(tr("{}–{} of {}").format(self.start + 1, end, count)
                                  if count else tr("No matching layers"))
        self.back.set_sensitive(self.start > 0)
        self.next.set_sensitive(end < count)
        self.mark.set_sensitive(0 < count <= 4096)
        for i, (check, shapes, texts) in enumerate(self.rows, self.start):
            pair = self.matches[i] if i < count else None
            check.pair = None  # Do not change the selection while rebinding rows.
            check.set_sensitive(pair is not None)
            check.set_active(pair in self.selected)
            check.set_label("{}/{}".format(*pair) if pair else "")
            check.pair = pair
            shapes.set_text("{:,}".format(self.counts[pair][0]) if pair else "")
            texts.set_text("{:,}".format(self.counts[pair][1]) if pair else "")
        self.update_summary()

    def update_summary(self):
        count = len(self.selected)
        self.summary.set_text(tr("{} of {} selected").format(count, len(self.counts))
                              if count <= 4096 else tr("Select up to 4,096 layers"))
        self.submit.set_sensitive(0 < count <= 4096)

    def toggle(self, check):
        if check.pair is not None:
            if check.get_active():
                self.selected.add(check.pair)
            else:
                self.selected.discard(check.pair)
            self.update_summary()

    def add_matches(self, *_):
        if self.mark.get_sensitive():
            self.selected.update(self.matches)
            self.page(0)

    def clear(self, *_):
        self.selected.clear()
        self.page(0)

    def cancel(self, *_):
        self.set_focus(None)
        self.destroy()
        self.finish(None)
        return True

    def accept(self, *_):
        if self.submit.get_sensitive():
            self.set_focus(None)
            self.destroy()
            self.finish(sorted(self.selected))

class AreaDialog(Gtk.Window):
    """Jump to a coordinate window or export the exact bounds with current layers."""

    def __init__(self, owner):
        super().__init__(title=tr("Go to area or export SVG"), transient_for=owner, modal=True)
        self.owner = owner
        self.set_destroy_with_parent(True)
        self.cell = owner.editor.cell
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for side in ("start", "end", "top", "bottom"):
            getattr(body, "set_margin_" + side)(18)
        if GTK4:
            self.set_child(body)
        else:
            self.add(body)

        def add(box, widget):
            if GTK4:
                box.append(widget)
            else:
                box.pack_start(widget, False, False, 0)

        label = "{}  ·  1 DBU = {} nm".format(self.cell, owner.editor.nm)
        add(body, Gtk.Label(label=label, xalign=0, ellipsize=3, max_width_chars=58))
        add(body, Gtk.Label(label=tr("Lower-left and upper-right in DBU (x₀, y₀, x₁, y₁)"), xalign=0))
        previous = owner.last_area
        view = owner.editor.view
        area = previous[1] if previous and previous[0] == self.cell else view.clip_window(
            (0, 0), (view.width, view.height))
        self.entry = Gtk.Entry()
        self.entry.set_width_chars(46)
        self.entry.set_text(", ".join(map(str, area or [])))
        self.entry.connect("activate", lambda *_: self.accept(False))
        add(body, self.entry)
        self.error = Gtk.Label(xalign=0)
        add(body, self.error)
        actions = Gtk.Box(spacing=10, halign=Gtk.Align.END)
        for title, callback in ((tr("Cancel"), self.cancel), (tr("Export SVG…"), lambda *_: self.accept(True)),
                                (tr("Zoom to area"), lambda *_: self.accept(False))):
            button = Gtk.Button(label=title)
            button.connect("clicked", callback)
            add(actions, button)
        add(body, actions)
        if GTK4:
            keys = Gtk.EventControllerKey.new()
            keys.connect("key-pressed", lambda _, key, *_args: self.cancel() if key == Gdk.KEY_Escape else False)
            self.add_controller(keys)
        else:
            self.connect("key-press-event", lambda _, event: self.cancel() if event.keyval == Gdk.KEY_Escape else False)
            self.show_all()
        self.entry.grab_focus()
        self.entry.select_region(0, -1)

    def cancel(self, *_):
        self.set_focus(None)
        self.destroy()
        self.owner.canvas.grab_focus()
        return True

    def accept(self, export):
        area = parse_area(self.entry.get_text())
        if not area:
            self.error.set_text(tr("Enter four integers with x₀ < x₁ and y₀ < y₁."))
            return
        owner = self.owner
        self.cancel()
        if owner.editor.cell != self.cell:
            return
        owner.last_area = self.cell, area
        if export:
            owner.export_svg(area)
            return
        owner.editor.cancel()
        if GTK4:
            owner.cancel_svg()
            owner.canvas.move(owner.canvas.view.fit(area))
        else:
            owner.clip.set_active(False)
            owner.camera = owner.camera.fit(area)
            owner.selected = None
            owner.refresh()


class CopyDialog(Gtk.Window):
    """Keep an immutable source and invalidate the preflight on every edit."""

    def __init__(self, owner, source, selected, saved):
        super().__init__(title=tr("Save layout copy"), transient_for=owner, modal=True)
        self.set_destroy_with_parent(True)
        self.engine, self.saved, self.source = owner.engine, saved, Path(source)
        self.editor = owner.editor
        self.pin = selected if selected and selected["kind"] == "text" else None
        self.set_default_size(450, -1)
        self.set_resizable(False)
        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for edge in ("top", "bottom", "start", "end"):
            getattr(self.body, "set_margin_" + edge)(20)
        if GTK4:
            self.set_child(self.body)
        else:
            self.add(self.body)
        self.add_row(Gtk.Label(label=tr("All cells and layers, including hidden layers."), xalign=0))
        self.add_row(Gtk.Label(label=tr("The open layout stays unchanged."), xalign=0))
        if self.pin:
            title = tr("{}  ·  #{}  ·  All instances of this label").format(
                self.pin["cell"], self.pin["element"])
            self.edit = Gtk.CheckButton(label=title[:72])
            self.text = Gtk.Entry()
            self.text.set_text(self.pin["text"])
            self.text.set_sensitive(False)
            self.add_row(self.edit)
            self.add_row(self.text)
            self.edit.connect("toggled", self.reset)
            self.text.connect("changed", self.reset)
        self.gds = Gtk.CheckButton(label=tr("Write GDSII instead of OASIS"))
        self.gzip = Gtk.CheckButton(label=tr("Gzip (.gz)"))
        self.anchors = Gtk.CheckButton(label=tr("Keep text and anchors only (drop GDSII styles and transforms)"))
        self.expand = Gtk.CheckButton(label=tr("Expand unsupported repetitions (max 100,000 records)"))
        self.gzip.set_active(self.source.suffix.lower() == ".gz")
        self.bare = self.source.with_suffix("") if self.gzip.get_active() else self.source
        self.gds.set_active(self.bare.suffix.lower() in (".gds", ".gdsii", ".gds2"))
        for field in (self.gds, self.expand, self.anchors, self.gzip):
            self.add_row(field)
            field.connect("toggled", self.reset)
        self.info = Gtk.Label(xalign=0, wrap=True, max_width_chars=52, selectable=True)
        self.add_row(self.info)
        self.action = Gtk.Button(label=tr("Preflight"))
        self.action.connect("clicked", self.next_step)
        self.add_row(self.action)
        if not GTK4:
            self.show_all()
        self.reset()

    def add_row(self, widget):
        if GTK4:
            self.body.append(widget)
        else:
            self.body.pack_start(widget, False, False, 0)

    def reset(self, *_):
        self.ready = False
        self.expand.set_visible(self.gds.get_active())
        self.anchors.set_visible(not self.gds.get_active())
        if self.pin:
            self.text.set_sensitive(self.edit.get_active())
        self.ext = "gds" if self.gds.get_active() else "oas"
        self.suffix = "." + self.ext + (".gz" if self.gzip.get_active() else "")
        self.info.set_text(tr("New file · ") + self.suffix)
        self.action.set_label(tr("Preflight"))

    def options(self):
        fields = {}
        if self.gds.get_active() and self.expand.get_active():
            fields["expand_repetitions"] = 100000
        if not self.gds.get_active() and self.anchors.get_active():
            fields["oas_text_anchors"] = True
        if self.pin and self.edit.get_active():
            fields["label_edit"] = dict(cell=self.pin["cell"], element=self.pin["element"],
                                        expected=self.pin["text"], text=self.text.get_text())
        return fields

    def next_step(self, *_):
        if not self.ready:
            self.body.set_sensitive(False)
            self.engine.request("check", self.checked, to=self.ext, **self.options())
            return
        name = self.bare.stem + "-copy" + self.suffix
        if GTK4:
            dialog = Gtk.FileDialog(title=tr("Choose a new filename"))
            dialog.set_initial_name(name)
            dialog.save(self, None, self.chosen)
        else:
            dialog = Gtk.FileChooserDialog(title=tr("Choose a new filename"), transient_for=self,
                                           action=Gtk.FileChooserAction.SAVE)
            dialog.add_buttons(tr("Cancel"), Gtk.ResponseType.CANCEL, tr("Save"), Gtk.ResponseType.OK)
            dialog.set_current_name(name)
            if dialog.run() == Gtk.ResponseType.OK:
                self.publish(dialog.get_filename())
            dialog.destroy()

    def checked(self, report, error):
        self.body.set_sensitive(True)
        if error:
            self.info.set_text(error)
            return
        rows = [tr("Can encode") if report["can_write"] else tr("Conversion blocked")]
        if "expansion" in report:
            stats = report["expansion"]
            rows.append(tr("{:,} replacement records · {:,} arrays kept").format(
                stats["emitted_records"], stats["preserved_arrays"]))
        if report.get("text_changes", {}).get("changed_labels"):
            rows.append(tr("Discarding styles on {:,} labels").format(report["text_changes"]["changed_labels"]))
        for issue in sorted(report["diagnostics"], key=lambda d: d["severity"] != "error")[:3]:
            rows.append("{} · {}".format(issue["field"], issue["reason"]))
        self.info.set_text("\n".join(rows))
        if report["can_write"]:
            self.ready = True
            self.action.set_label(tr("Save new copy…"))

    def chosen(self, dialog, result):
        from gi.repository import GLib
        try:
            file = dialog.save_finish(result)
        except GLib.Error as exc:
            if not exc.matches(Gtk.dialog_error_quark(), Gtk.DialogError.DISMISSED):
                self.info.set_text(str(exc))
            return
        self.publish(file.get_path())

    def publish(self, path):
        if not path or not path.lower().endswith(self.suffix):
            self.info.set_text(tr("Choose a new local file ending in ") + self.suffix)
            return
        self.body.set_sensitive(False)
        options = self.options()

        def done(report, error):
            self.body.set_sensitive(True)
            if error:
                self.info.set_text(error)
            else:
                if "label_edit" not in options:
                    self.editor.modified = False
                    self.editor.update()
                self.saved(tr("Saved ") + path)
                self.destroy()

        self.engine.request("export_copy", done, path=path, **options)


def layer_dialog(owner, action, visible, apply, notice, busy):
    """Select the sidecar without reopening or mutating the document."""
    save = action == "save"
    title = tr("Save new layer view") if save else tr("Load KLayout layer view")

    def done(report, error):
        busy(False)
        if error:
            notice(error)
        elif save:
            notice(tr("Layer view saved"))
        else:
            apply(report)
            if action != "reset":
                notice(tr("{} of {} layers matched · {} unused").format(
                    report["matched"], len(report["layers"]), report["unused"]))

    def send(path):
        if not path and action != "reset":
            notice(tr("Choose a local .lyp file."))
            return
        busy(True)
        if save:
            owner.engine.request("export_layers", done, path=path, layers=visible)
        else:
            owner.engine.request("layer_view", done, path=path)

    if action == "reset":
        send(None)
        return
    choose_sidecar(owner, title, "lyp", save, send, notice)


def choose_sidecar(owner, title, suffix, save, send, notice):

    if GTK4:
        from gi.repository import Gio, GLib

        def finish(dialog, result):
            try:
                file = dialog.save_finish(result) if save else dialog.open_finish(result)
            except GLib.Error as exc:
                if not exc.matches(Gtk.dialog_error_quark(), Gtk.DialogError.DISMISSED):
                    notice(str(exc))
                return
            send(file.get_path())

        dialog = Gtk.FileDialog(title=title)
        layer_filter = Gtk.FileFilter(name="KLayout (." + suffix + ")")
        layer_filter.add_suffix(suffix)
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(layer_filter)
        dialog.set_filters(filters)
        if save:
            dialog.set_initial_name("review.lyp")
            dialog.save(owner, None, finish)
        else:
            dialog.open(owner, None, finish)
    else:
        mode = Gtk.FileChooserAction.SAVE if save else Gtk.FileChooserAction.OPEN
        dialog = Gtk.FileChooserDialog(title=title, transient_for=owner, action=mode)
        dialog.add_buttons(tr("Cancel"), Gtk.ResponseType.CANCEL, tr("Save") if save else tr("Open"),
                           Gtk.ResponseType.OK)
        files = Gtk.FileFilter()
        files.set_name("KLayout (." + suffix + ")")
        files.add_pattern("*." + suffix)
        dialog.add_filter(files)
        if save:
            dialog.set_current_name("review.lyp")
        if dialog.run() == Gtk.ResponseType.OK:
            send(dialog.get_filename())
        dialog.destroy()
class MarkerDialog(Gtk.Window):
    """One page of a KLayout report. Do not change the active layer profile."""

    def __init__(self, owner, path):
        super().__init__(title=tr("KLayout markers"), transient_for=owner, modal=True)
        self.set_destroy_with_parent(True)
        self.owner, self.path = owner, str(path)
        self.locations = []
        self.offset, self.next_offset = 0, None
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for edge in ("top", "bottom", "start", "end"):
            getattr(body, "set_margin_" + edge)(18)
        if GTK4:
            self.set_child(body)
        else:
            self.add(body)

        self.status = Gtk.Label(xalign=0, wrap=True, max_width_chars=60)
        self.status.set_text(tr("Reading ") + Path(path).name)
        self.listing = (Gtk.DropDown.new_from_strings([]) if GTK4 else Gtk.ComboBoxText())
        self.listing.set_size_request(380, -1)
        self.listing.set_sensitive(False)
        if GTK4:
            self.listing.set_enable_search(True)
        self.detail = Gtk.Label(label=tr("Check the report revision. Locations are cell-local.\n"
                                "Current layer visibility is preserved."), xalign=0)
        actions = Gtk.Box(spacing=6)
        self.prev = Gtk.Button(label=tr("Previous"))
        self.next = Gtk.Button(label=tr("Next"))
        self.prev.connect("clicked", lambda *_: self.page(max(0, self.offset - 128)))
        self.next.connect("clicked", lambda *_: self.page(self.next_offset))
        close = Gtk.Button(label=tr("Close"))
        close.connect("clicked", lambda *_: self.destroy())
        self.go = Gtk.Button(label=tr("Show marker"))
        self.go.connect("clicked", self.jump)
        for parent, parts in [(body, (self.status, self.listing, self.detail, actions)),
                              (actions, (self.prev, self.next, Gtk.Label(hexpand=True), close, self.go))]:
            for widget in parts:
                if GTK4:
                    parent.append(widget)
                else:
                    parent.pack_start(widget, False, False, 0)
        if not GTK4:
            self.show_all()
        self.page(0)

    def page(self, start):
        for widget in (self.go, self.prev, self.next, self.listing):
            widget.set_sensitive(False)

        def loaded(report, error):
            if error:
                self.status.set_text(error)
                return
            self.locations = report["locations"]
            self.offset, self.next_offset = start, report["next_offset"]
            self.status.set_text(tr("{located} located · {unlocated} not located\n"
                                 "{unmatched_cells} unmatched · {unsupported_values} unsupported values").format(**report))
            labels = [m["description"][:70] for m in self.locations]
            if GTK4:
                self.listing.set_model(Gtk.StringList.new(labels))
                if labels:
                    self.listing.set_selected(0)
            else:
                self.listing.remove_all()
                for label in labels:
                    self.listing.append_text(label)
                self.listing.set_active(0 if labels else -1)
            self.listing.set_sensitive(bool(labels))
            self.go.set_sensitive(bool(labels))
            self.prev.set_sensitive(start > 0)
            self.next.set_sensitive(self.next_offset is not None)

        self.owner.engine.request("markers", loaded, path=self.path, offset=start)

    def jump(self, *_):
        index = self.listing.get_selected() if GTK4 else self.listing.get_active()
        if not 0 <= index < len(self.locations):
            return
        mark = self.locations[index]
        self.destroy()
        if GTK4:
            self.owner.choose_cell(mark["cell"])
            self.owner.canvas.move(self.owner.canvas.view.fit(mark["window"]))
            self.owner._detail(mark["description"])
        else:
            self.owner.cells.set_active(sorted(self.owner.bounds).index(mark["cell"]))
            self.owner.camera = self.owner.camera.fit(mark["window"])
            self.owner.refresh()
            self.owner.status.set_text(mark["description"])
        self.owner.editor.marker = (mark["cell"], mark["bounds"])
        self.owner.canvas.queue_draw()


def marker_dialog(owner, notice):
    if not owner.path or owner.engine.running or not owner.editor.can_switch():
        return

    def open_file(path):
        if not path:
            notice(tr("Choose a local .lyrdb file."))
            return
        MarkerDialog(owner, path).present()

    choose_sidecar(owner, tr("Load KLayout markers"), "lyrdb", False, open_file, notice)
