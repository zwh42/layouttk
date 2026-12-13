"""Native forms for geometry, placement, and hierarchy checks in the desktop engine."""

import math
import re

from drawing import OPERATIONS, number_field, unsigned
from gi.repository import Gdk, Gtk, Pango

TRANSFORMS = {
    "rotate_ccw": "Rotate 90° Counterclockwise",
    "rotate_cw": "Rotate 90° Clockwise",
    "flip_x": "Flip Left to Right",
    "flip_y": "Flip Top to Bottom",
}
COMMANDS = {
    "add_cell": ("New Cell", "Create Cell"),
    "duplicate": ("Duplicate as Array", "Duplicate"),
    "relayer": ("Change Layer", "Move to Layer"),
    "layer_boolean": ("Layer Boolean", "Apply"),
    "place": ("Place Instance", "Place"),
    "ring": ("Ring Resonator", "Insert Ring"),
    "ring_pcell": ("Ring PCell", "Insert PCell"),
    "inspect_rules": ("Check Local Geometry", "Run Checks"),
    "drc": ("Hierarchy DRC", "Run DRC"),
}


def workflow(window, op, operation=None, instance=None):
    """Capture the current cell and selection before showing a single modal form."""
    if window.busy or (not window.cell and op != "add_cell"):
        return
    if instance is not None:
        if instance["array"]:
            window.error("Choose a single placement. Array members cannot be edited individually.")
            return
        if (window.canvas.selected or {}).get("instance_element") is None:
            window.error("Select a direct instance in this parent cell.")
            return
        if op == "ring_pcell" and not instance.get("pcell"):
            window.error("This instance has no stored ring parameters.")
            return
    dialog = WorkflowDialog(window, op, operation, instance)
    window._show_editor(dialog)


class WorkflowDialog(Gtk.Window):
    def __init__(self, window, op, operation, instance=None):
        if op == "transform":
            title, action = TRANSFORMS[operation], "Apply"
        elif instance is not None:
            title = "Edit Ring PCell" if op == "ring_pcell" else "Edit Instance"
            action = "Apply"
        else:
            title, action = COMMANDS[op]
        super().__init__(
            title=title, transient_for=window, modal=True, default_width=472, resizable=False
        )
        self.add_css_class("layouttk-workflow")
        self.op, self.operation = op, operation
        self.instance = instance
        self.cell = window.cell
        self.inputs = {}
        self.layers = list(window.nav.layer_keys)
        self.elements = []
        scope = self.cell
        if op == "add_cell":
            scope = "New cell definition"
            self.cell_names = set(window.nav.cells)
        if op == "place":
            self.targets = (
                [instance["target"]]
                if instance is not None
                else [name for name in window.nav.cells if name != self.cell]
            )
        if op in ("place", "ring_pcell"):
            scope = f"Parent   ·   {self.cell}"
            if instance is not None:
                self.element = window.canvas.selected["instance_element"]
                scope += f"   ·   Placement #{self.element}"
        if op == "drc":
            scope += "   ·   Placed hierarchy"
        if op in ("transform", "duplicate", "relayer"):
            self.elements = window._elements()
            count = len(self.elements)
            scope += f"   ·   {count:,} selected   ·   All instances"
        try:
            self.target = window.drawing.target()
        except ValueError:
            self.target = self.layers[0] if self.layers else (1, 0)

        content = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=12,
            margin_start=22,
            margin_end=22,
            margin_top=18,
            margin_bottom=18,
        )
        heading = Gtk.Label(
            label=scope, xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE, tooltip_text=scope
        )
        heading.add_css_class("heading")
        content.append(heading)
        self.note = Gtk.Label(xalign=0, wrap=True, max_width_chars=52)
        self.note.add_css_class("dim-label")
        content.append(self.note)
        self.grid = Gtk.Grid(column_homogeneous=True, column_spacing=14, row_spacing=11)
        self.row = 0
        self._fields(window.canvas)
        content.append(self.grid)
        self.warning = Gtk.Label(xalign=0, wrap=True, max_width_chars=52, visible=False)
        self.warning.add_css_class("error")
        content.append(self.warning)

        footer = Gtk.Box(spacing=8)
        if op == "duplicate":
            self.summary = Gtk.Label(xalign=0, hexpand=True)
            self.summary.add_css_class("dim-label")
            footer.append(self.summary)
            for key in ("columns", "rows"):
                self.inputs[key].connect("changed", self._count)
            self._count()
        else:
            footer.set_halign(Gtk.Align.END)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda *_: self.close())
        submit = Gtk.Button(label=action)
        submit.add_css_class("suggested-action")
        submit.connect("clicked", self._submit)
        if op == "layer_boolean" and len(self.layers) < 2:
            submit.set_sensitive(False)
            self.note.set_text("Draw polygons on two separate layers before combining layers.")
        if op == "place" and not self.targets:
            submit.set_sensitive(False)
            self.note.set_text(
                "This layout needs a second cell definition before you can place it."
            )
        footer.append(cancel)
        footer.append(submit)
        content.append(footer)
        self.set_child(content)
        self.set_default_widget(submit)

        keys = Gtk.EventControllerKey.new()
        keys.connect("key-pressed", self._key)
        self.add_controller(keys)
        first = next(field for field in self.inputs.values() if field.get_sensitive())
        first.grab_focus()
        if isinstance(first, Gtk.Entry):
            first.select_region(0, -1)

    def _key(self, _, key, *_args):
        if key == Gdk.KEY_Escape:
            self.close()
            return True
        return False

    def _field(self, key, label, widget, column=0, span=1):
        self.inputs[key] = widget
        caption = Gtk.Label(label=label, xalign=0)
        caption.set_mnemonic_widget(widget)
        widget.update_property([Gtk.AccessibleProperty.LABEL], [label])
        field = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        field.append(caption)
        field.append(widget)
        self.grid.attach(field, column, self.row, span, 1)

    def _numbers(self, *fields):
        for i, (key, label, default) in enumerate(fields):
            entry = number_field(label, default)
            entry.set_activates_default(True)
            entry.set_max_width_chars(21)
            if key in ("x", "y", "dx", "dy"):
                entry.set_input_purpose(Gtk.InputPurpose.NUMBER)
            if default == "":
                entry.set_placeholder_text("Automatic")
            self._field(key, label, entry, i, 2 if len(fields) == 1 else 1)
        self.row += 1

    def _layer(self, label):
        self._numbers(("layer", label, self.target[0]), ("datatype", "Datatype", self.target[1]))

    def _placement(self):
        source = self.instance
        if source is None:
            hint = "Place an existing child cell. Every use of this parent will include it."
        else:
            hint = (
                "Edit this reference in every use of the parent. The child definition and "
                f"magnification ({source['magnification']}×) stay unchanged."
            )
        self.note.set_text(hint)
        choice = Gtk.DropDown.new_from_strings(self.targets)

        # A long definition name must not expand the dialog beyond the screen.
        def setup(_, row):
            row.set_child(
                Gtk.Label(
                    xalign=0,
                    ellipsize=Pango.EllipsizeMode.MIDDLE,
                    max_width_chars=36,
                    single_line_mode=True,
                )
            )

        def bind(_, row):
            name = row.get_item().get_string()
            row.get_child().set_text(name)
            row.get_child().set_tooltip_text(name)

        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", setup)
        factory.connect("bind", bind)
        choice.set_factory(factory)
        choice.set_enable_search(len(self.targets) > 8)
        choice.set_sensitive(source is None and bool(self.targets))
        self._field("target", "Child definition", choice, span=2)
        self.row += 1
        x, y = source["origin"] if source else (0, 0)
        self._numbers(("x", "Origin X (DBU)", x), ("y", "Origin Y (DBU)", y))
        angle = number_field("Counterclockwise angle in degrees", source["angle"] if source else 0)
        angle.set_input_purpose(Gtk.InputPurpose.NUMBER)
        angle.set_activates_default(True)
        self._field("angle", "Rotation (° CCW)", angle)
        mirror = Gtk.CheckButton(
            label="Across X axis", active=source["mirror"] if source else False
        )
        self._field("mirror", "Mirror before rotation", mirror, column=1)

    def _ring(self):
        # Parameter edits use the worker's stored values, never inferred contours.
        if self.instance is not None:
            self.note.set_text(
                "Update only this ring placement in the parent. Other references keep their "
                "original definition. Dimensions are in DBU."
            )
            x, y = self.instance["origin"]
            values = self.instance["pcell"]
            self.target = values["layer"]
        else:
            self.note.set_text(
                "Place a child cell with a ring and straight bus. Its parameters stay editable. "
                "All dimensions are in DBU."
                if self.op == "ring_pcell"
                else "Insert a ring and a straight bus below it as filled polygons. "
                "Both use the same width. All dimensions are in DBU."
            )
            x = y = 0
            values = {"radius": 5000, "width": 500, "gap": 200, "length": 16000}
        self._numbers(("x", "Center X", x), ("y", "Center Y", y))
        self._numbers(
            ("radius", "Centerline radius", values["radius"]),
            ("width", "Width (even)", values["width"]),
        )
        self._numbers(
            ("gap", "Edge-to-edge gap", values["gap"]),
            ("length", "Bus length (even)", values["length"]),
        )
        self._layer("Output layer")

    def _fields(self, canvas):
        if self.op == "add_cell":
            self.note.set_text(
                "Create an empty definition. Use Place Instance to add it to a parent cell."
            )
            name = Gtk.Entry(placeholder_text="PAD", activates_default=True, hexpand=True)
            self._field("name", "Cell name", name, span=2)
        elif self.op == "transform":
            hint = (
                "Leave both fields blank for the center of the selection bounds. "
                "Paths use their centerlines."
            )
            if self.operation in ("rotate_ccw", "rotate_cw"):
                hint += (
                    " If just one coordinate falls between DBU values, it rounds to the adjacent "
                    "integer with the same parity as the other coordinate."
                )
            else:
                hint += " Flips preserve the exact center, including half DBU."
            self.note.set_text(hint)
            self._numbers(("x", "Pivot X (DBU)", ""), ("y", "Pivot Y (DBU)", ""))
        elif self.op == "duplicate":
            self.note.set_text(
                "Counts include the original. Each copy is independent. Use negative pitches "
                "to place copies to the left or below."
            )
            self._numbers(("columns", "Columns", 2), ("rows", "Rows", 1))
            self._numbers(("dx", "Column pitch (DBU)", 5000), ("dy", "Row pitch (DBU)", 4000))
        elif self.op == "relayer":
            self.note.set_text(
                "Move the selection to an existing or new layer in every instance of this cell."
            )
            self._layer("Destination layer")
        elif self.op == "layer_boolean":
            self.note.set_text(
                "Use all direct polygons on A and B, including hidden layers. "
                "Append the result to a third layer and keep the originals."
            )
            names = [f"{layer} / {dtype}" for layer, dtype in self.layers]
            for i, key in enumerate(("left", "right")):
                choice = Gtk.DropDown.new_from_strings(names)
                choice.set_enable_search(len(names) > 10)
                if i < len(names):
                    choice.set_selected(i)
                self._field(key, f"Source {'AB'[i]}  ·  Layer / datatype", choice, i)
            self.row += 1
            choice = Gtk.DropDown.new_from_strings([title for _, title in OPERATIONS])
            self._field("operation", "Operation", choice, span=2)
            self.row += 1
            if self.target in self.layers[:2]:
                keys = set(self.layers)
                self.target = next((i, 0) for i in range(1, len(keys) + 2) if (i, 0) not in keys)
            self._layer("Output layer")
        elif self.op == "place":
            self._placement()
        elif self.op in ("ring", "ring_pcell"):
            self._ring()
        elif self.op in ("inspect_rules", "drc"):
            self.note.set_text(
                "Advisory checks on this cell and its placed descendants. Set a rule to zero "
                "to skip it. Review skipped shapes and incomplete results."
                if self.op == "drc"
                else "Advisory checks on direct shapes in this cell. Width covers rectangles "
                "and paths. Spacing covers rectangles only. Set a rule to zero to skip it."
            )
            self._layer("Layer")
            grid = ("grid", "Grid step (DBU)", canvas.step if canvas.step > 1 else 10)
            if self.op == "drc":
                self._numbers(grid, ("min_area", "Min. area (DBU²)", 500))
            else:
                self._numbers(grid)
            self._numbers(
                ("min_width", "Min. width (DBU)", canvas.path_width),
                ("min_space", "Min. spacing (DBU)", canvas.path_width),
            )

    def _count(self, *_):
        columns, rows = (self.inputs[key].get_text().strip() for key in ("columns", "rows"))
        if all(re.fullmatch("[0-9]{1,4}", n) for n in (columns, rows)):
            count = (int(columns) * int(rows) - 1) * len(self.elements)
            if 0 < count <= 4096:
                self.summary.set_text(f"{count:,} new shape{'s' if count != 1 else ''}")
                return
        self.summary.set_text("Up to 4,096 new shapes")

    def _reject(self, key, message):
        field = self.inputs[key]
        field.add_css_class("error")
        field.grab_focus()
        raise ValueError(message)

    def _integer(self, key, minimum=-(2**63)):
        field = self.inputs[key]
        value = field.get_text().strip()
        if re.fullmatch("[+-]?[0-9]{1,19}", value) and minimum <= int(value) < 2**63:
            return int(value)
        kind = {0: "a nonnegative", 1: "a positive"}.get(minimum, "a signed")
        self._reject(key, f"{field.get_tooltip_text()} needs {kind} 64-bit integer.")

    def _parameters(self):
        if self.op == "add_cell":
            name = self.inputs["name"].get_text()
            if not re.fullmatch("[!-~]+", name):
                self._reject("name", "Use printable ASCII characters without spaces.")
            if name in self.cell_names:
                self._reject("name", "A cell with this name already exists.")
            return {"name": name}
        params = {"cell": self.cell}
        if self.instance is not None:
            params["element"] = self.element
        if self.op in ("transform", "duplicate", "relayer"):
            if not 1 <= len(self.elements) <= 4096:
                raise ValueError("Select between 1 and 4,096 direct shapes.")
            params["elements"] = self.elements
        if "layer" in self.inputs:
            params["layer"] = (unsigned(self.inputs["layer"]), unsigned(self.inputs["datatype"]))
        if self.op == "transform":
            params["operation"] = self.operation
            if any(self.inputs[key].get_text().strip() for key in ("x", "y")):
                params["pivot"] = (self._integer("x"), self._integer("y"))
        elif self.op == "duplicate":
            cols, rows = self._integer("columns", 1), self._integer("rows", 1)
            dx, dy = self._integer("dx"), self._integer("dy")
            if not 2 <= cols * rows <= 4096:
                self._reject("columns", "Use 2 to 4,096 positions, including the original.")
            if (cols * rows - 1) * len(self.elements) > 4096:
                self._reject("columns", "Reduce the array to at most 4,096 new shapes.")
            if cols > 1 and not dx:
                self._reject("dx", "Repeated columns need a nonzero pitch.")
            if rows > 1 and not dy:
                self._reject("dy", "Repeated rows need a nonzero pitch.")
            params.update(columns=cols, rows=rows, dx=dx, dy=dy)
        elif self.op == "layer_boolean":
            for key in ("left", "right"):
                index = self.inputs[key].get_selected()
                if index >= len(self.layers):
                    self._reject(key, "Choose source layers A and B.")
                params[key] = self.layers[index]
            if params["left"] == params["right"]:
                self._reject("right", "Choose two distinct source layers.")
            if params["layer"] in (params["left"], params["right"]):
                self._reject("layer", "Choose an output layer and datatype distinct from A and B.")
            index = self.inputs["operation"].get_selected()
            if index >= len(OPERATIONS):
                self._reject("operation", "Choose a Boolean operation.")
            params["operation"] = OPERATIONS[index][0]
        elif self.op == "place":
            index = self.inputs["target"].get_selected()
            if index >= len(self.targets):
                self._reject("target", "Choose a child definition.")
            angle = self.inputs["angle"].get_text().strip()
            if not re.fullmatch(
                r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", angle
            ) or not math.isfinite(float(angle)):
                self._reject("angle", "Enter a finite rotation in degrees.")
            params.update(
                target=self.targets[index],
                origin=(self._integer("x"), self._integer("y")),
                angle=float(angle),
                mirror=self.inputs["mirror"].get_active(),
            )
        elif self.op in ("ring", "ring_pcell"):
            params["center"] = (self._integer("x"), self._integer("y"))
            for key in ("radius", "width", "gap", "length"):
                params[key] = self._integer(key, 1)
            for key in ("width", "length"):
                if params[key] % 2:
                    self._reject(key, "Width and bus length must both be even.")
            if 2 * params["radius"] <= params["width"]:
                self._reject("radius", "Radius must exceed half the width.")
            required = 2 * params["radius"] + params["width"]
            if params["length"] < required:
                self._reject("length", f"Bus length must be at least {required:,} DBU.")
            if self.op == "ring_pcell":
                params["parameters"] = {
                    key: params.pop(key) for key in ("layer", "radius", "width", "gap", "length")
                }
        elif self.op in ("inspect_rules", "drc"):
            rules = ("grid", "min_width", "min_space")
            if self.op == "drc":
                rules += ("min_area",)
            for key in rules:
                params[key] = self._integer(key, 0)
            if not any(params[key] for key in rules):
                self._reject("grid", "Enable at least one rule with a positive value.")
        return params

    def _submit(self, *_):
        for widget in self.inputs.values():
            widget.remove_css_class("error")
        try:
            params = self._parameters()
        except ValueError as error:
            self.warning.set_text(str(error))
            self.warning.set_visible(True)
            return
        window = self.get_transient_for()
        self.close()
        if self.op == "drc":
            window.inspect_rules(op="drc", **params)
        elif self.op == "inspect_rules":
            window.inspect_rules(**params)
        else:
            window.edit(self.op, **params)
