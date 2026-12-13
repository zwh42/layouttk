"""Small native forms for definition-local operations in the desktop engine."""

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
    "duplicate": ("Duplicate as Array", "Duplicate"),
    "relayer": ("Change Layer", "Move to Layer"),
    "layer_boolean": ("Layer Boolean", "Apply"),
    "ring": ("Ring Resonator", "Insert Ring"),
    "inspect_rules": ("Check Local Geometry", "Run Checks"),
}


def workflow(window, op, operation=None):
    """Capture the current cell and selection before showing a single modal form."""
    if window.busy or not window.cell:
        return
    dialog = WorkflowDialog(window, op, operation)
    window._show_editor(dialog)


class WorkflowDialog(Gtk.Window):
    def __init__(self, window, op, operation):
        if op == "transform":
            title, action = TRANSFORMS[operation], "Apply"
        else:
            title, action = COMMANDS[op]
        super().__init__(
            title=title, transient_for=window, modal=True, default_width=472, resizable=False
        )
        self.add_css_class("layouttk-workflow")
        self.op, self.operation = op, operation
        self.cell = window.cell
        self.inputs = {}
        self.layers = list(window.nav.layer_keys)
        self.elements = []
        scope = self.cell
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
        footer.append(cancel)
        footer.append(submit)
        content.append(footer)
        self.set_child(content)
        self.set_default_widget(submit)

        keys = Gtk.EventControllerKey.new()
        keys.connect("key-pressed", self._key)
        self.add_controller(keys)
        first = next(iter(self.inputs.values()))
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

    def _fields(self, canvas):
        if self.op == "transform":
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
        elif self.op == "ring":
            self.note.set_text(
                "Insert a ring and a straight bus below it as filled polygons. "
                "Both use the same width. All dimensions are in DBU."
            )
            self._numbers(("x", "Center X", 0), ("y", "Center Y", 0))
            self._numbers(("radius", "Centerline radius", 5000), ("width", "Width (even)", 500))
            self._numbers(("gap", "Edge-to-edge gap", 200), ("length", "Bus length (even)", 16000))
            self._layer("Output layer")
        elif self.op == "inspect_rules":
            self.note.set_text(
                "Advisory checks on direct shapes in this cell. Width covers rectangles "
                "and paths. Spacing covers rectangles only. Set a rule to zero to skip it."
            )
            self._layer("Layer")
            self._numbers(("grid", "Grid step (DBU)", canvas.step if canvas.step > 1 else 10))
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
        params = {"cell": self.cell}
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
        elif self.op == "ring":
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
        elif self.op == "inspect_rules":
            for key in ("grid", "min_width", "min_space"):
                params[key] = self._integer(key, 0)
            if not any(params[key] for key in ("grid", "min_width", "min_space")):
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
        if self.op == "inspect_rules":
            window.inspect_rules(**params)
        else:
            window.edit(self.op, **params)
