"""Independently check desktop edits with KLayout, without a layouttk wheel.

From the repository root, in a Python environment with klayout installed:

    cargo build --locked --release --manifest-path desktop/engine/Cargo.toml
    python desktop/engine/tests/interop.py
"""

import json
import os
from pathlib import Path
from subprocess import PIPE, Popen
from tempfile import TemporaryDirectory

import klayout.db as kdb
from drawing_interop import (
    check_attributes,
    check_booleans,
    check_drawing,
    check_reshape,
)
from precision_interop import check_pcell, check_placements, check_snap
from workbench_interop import (
    check_layer_boolean,
    check_ring,
    check_rules,
    check_selection,
)

ENGINE = Path(__file__).resolve().parents[1] / "target/release/layouttk-engine"
if os.name == "nt":
    ENGINE = ENGINE.with_suffix(".exe")


def fixture(path, property_key):
    layout = kdb.Layout()
    layout.dbu = 0.002  # One DBU is 2 nm. Moves are always in the parent grid.
    top = layout.create_cell("TOP")
    pad = layout.create_cell("PAD")
    pad.shapes(layout.layer(7, 0)).insert(kdb.Box(0, 0, 30, 12))
    labels = layout.layer(7, 1)
    pin = pad.shapes(labels).insert(kdb.Text("IN", kdb.Trans(10, 5)))
    if property_key is not None:
        pin.set_property(property_key, "PIN")
    # The unrelated label with the same string must survive renaming PAD's label.
    top.shapes(labels).insert(kdb.Text("IN", kdb.Trans()))
    top.insert(kdb.CellInstArray(pad.cell_index(), kdb.Trans(-110, 20)))
    top.insert(kdb.CellInstArray(pad.cell_index(), kdb.Trans(kdb.Trans.R90, 100, -20)))
    options = kdb.SaveLayoutOptions()
    options.set_format_from_filename(str(path))
    options.oasis_write_std_properties = False
    layout.write(str(path), options)


def verify(path, second, label, property_key):
    layout = kdb.Layout()
    layout.read(str(path))
    assert abs(layout.dbu - 0.002) < 1e-12
    top = layout.top_cell()
    assert top.name == "TOP" and layout.cells() == 2
    refs = list(top.each_inst())
    assert len(refs) == 2 and all(i.cell.name == "PAD" for i in refs)
    x, y = second
    assert sorted((i.trans.disp.x, i.trans.disp.y, i.trans.rot) for i in refs) == [
        (-110, 20, 0),
        (x, y, 1),
    ]
    region = kdb.Region(top.begin_shapes_rec(layout.find_layer(7, 0)))
    expected = kdb.Region(kdb.Box(-110, 20, -80, 32))
    expected.insert(kdb.Box(x - 12, y, x, y + 30))
    assert (region ^ expected).is_empty(), path

    labels = layout.find_layer(7, 1)
    (pin,) = layout.cell("PAD").shapes(labels).each()
    assert pin.text.string == label and pin.text.trans.disp == kdb.Vector(10, 5)
    if property_key is not None:
        assert pin.property(property_key) == "PIN"
    placed = []
    for item in top.begin_shapes_rec(labels):
        text = item.shape().text.transformed(item.itrans())
        placed.append((text.x, text.y, text.string))
    assert sorted(placed) == [(-100, 25, label), (0, 0, "IN"), (x - 5, y + 10, label)]


def exercise(folder, worker):
    seq = 0

    def request(op, *, error=None, **fields):
        nonlocal seq
        seq += 1
        message = {"id": seq, "op": op, **fields}
        worker.stdin.write(json.dumps(message) + "\n")
        worker.stdin.flush()
        response = json.loads(worker.stdout.readline())
        assert response["id"] == seq and response["ok"] == (error is None), response
        if error:
            assert response["code"] == error, response
            return None
        return response["report"]

    # GDS attributes can travel to OASIS. A named OASIS property must block GDSII.
    for name, key in (("in.gds", 7), ("in.oas", None), ("named.oas", "role")):
        source = folder / name
        fixture(source, key)
        verify(source, (100, -20), "IN", key)
        original = source.read_bytes()
        start = request("open", path=str(source))
        assert not start["can_undo"] and not start["dirty"]
        frame = request(
            "frame", cell="TOP", window=[-150, -100, 150, 100], dbu_per_pixel=1
        )
        # The children can be moved as instances. Their contours and labels
        # cannot be selected as definition-local drawing geometry in TOP.
        assert not any(
            item["editable"] or item["boolean_eligible"] for item in frame["items"]
        )
        # OASIS writers may reorder references. Pick the rotated instance by anchor.
        (pin,) = (
            t
            for t in frame["items"]
            if t["text"] == "IN" and t["points"] == [[95, -10]]
        )
        moved = request(
            "move", cell="TOP", element=pin["instance_element"], dx=11, dy=-4
        )
        changed = request(
            "set_text", cell=pin["cell"], element=pin["element"], text="OUT"
        )
        request("save_as", path=str(source), error="target_exists")
        for action, second, text, revision in (
            (None, (111, -24), "OUT", changed),
            ("undo", (111, -24), "IN", moved),
            ("undo", (100, -20), "IN", start),
            ("redo", (111, -24), "IN", moved),
            ("redo", (111, -24), "OUT", changed),
        ):
            current = request(action) if action else changed
            assert current["revision"] == revision["revision"]
            assert current["dirty"] == revision["dirty"]
            for suffix in ("gds", "oas"):
                target = folder / f"copy {seq}.{suffix}"
                if key == "role" and suffix == "gds":
                    files = set(folder.iterdir())
                    request("save_as", path=str(target), error="unsupported")
                    assert set(folder.iterdir()) == files
                    continue
                saved = request("save_as", path=str(target))
                assert saved == current
                verify(target, second, text, key)
                before = target.read_bytes()
                request("save_as", path=str(target), error="target_exists")
                assert target.read_bytes() == before
            assert source.read_bytes() == original

    check_drawing(request)
    check_booleans(request)
    check_attributes(folder, request)
    check_reshape(folder / "extended.gds", request)
    check_reshape(folder / "round.gds", request, rounded=True)
    check_reshape(folder / "extended.oas", request)
    check_selection(folder, request)
    check_layer_boolean(folder, request)
    check_ring(request)
    check_rules(request)
    check_snap(request)
    check_placements(folder, request)
    check_pcell(folder, request)


if __name__ == "__main__":
    with (
        TemporaryDirectory() as directory,
        Popen([ENGINE], stdin=PIPE, stdout=PIPE, encoding="utf-8") as process,
    ):
        exercise(Path(directory).resolve(), process)
    assert process.returncode == 0
    print(
        "KLayout verified placements, shared labels, drawing, Booleans, vertex edits, properties, "
        "transforms, arrays, relayering, layer Booleans, rings, rule checks, "
        "snapping, hierarchy DRC, microring PCells, undo/redo and safe copies."
    )
