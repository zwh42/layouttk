"""Cross-reader checks of optical terminals, snapped connections and ring gaps."""

import json
import subprocess
import sys
from collections import defaultdict
from dataclasses import replace
from math import hypot
from pathlib import Path

import klayout.db as kdb
import pytest
from layouttk import Layer, Layout, Region, hierarchy
from layouttk import photonics as pic

STRIP = pic.CrossSection("strip", Layer(1), 450)
WIDE = pic.CrossSection("wide", Layer(1), 900)
REC = pic.Recognition(Layer(1, 10), Layer(68), margin=500)


def test_openebl_mzi_repeated_pins_and_connections():
    source = Path(__file__).parent / "fixtures/public_layouts/openebl-mzi.oas"
    layout = Layout.read(source)
    db = kdb.Layout()
    db.read(str(source))
    # Get the labels and instance transforms independently. The OASIS file
    # stores several PinRec paths and placements as compact repetitions.
    section = pic.CrossSection("Strip TE 1550 nm", Layer(1), 500)
    replay = layout.add_cell("PIN_REPLAY")
    components = {}
    connections = defaultdict(list)
    for instance in db.top_cell().each_inst():
        name = instance.cell.name
        if name == "FloorPlan":
            continue
        markers = instance.cell.shapes(db.find_layer(*REC.pin))
        sections = {s.text.string: section for s in markers.each() if s.is_text()}
        rec = replace(REC, pin_length=100 if name == "ebeam_y_1550" else 20)
        cell = layout.cell(name)
        device = pic.Component(cell, pic.read_ports(cell, rec, sections))
        components[name] = device
        for transform in instance.cell_inst.each_trans():
            pins = device.place(
                replay,
                (transform.disp.x, transform.disp.y),
                angle_deg=transform.angle * 90,
                reflect_x=transform.is_mirror(),
            )
            for pin in pins.values():
                connections[pin.center].append(pin)
    assert len(components) == 17
    assert sum(len(device.ports) for device in components.values()) == 35
    assert len(connections) == 26
    for left, right in connections.values():
        pic.check_connection(left, right)


@pytest.mark.parametrize("ext", ["gds", "oas"])
def test_taper_recognition_and_rotated_pins(tmp_path, ext):
    layout = Layout(dbu_nm=1)
    top = layout.add_cell("CHIP")
    taper = pic.taper(layout, "TAPER", STRIP, WIDE, 10_000, recognition=REC)
    pins = taper.place(top, (3000, 2000), angle_deg=90, reflect_x=True)
    assert pins["opt1"].center == (3000, 2000) and pins["opt1"].angle_deg == 270
    assert pins["opt2"].center == (3000, 12000) and pins["opt2"].angle_deg == 90
    target = tmp_path / f"taper.{ext}"
    layout.write(target)
    restored = Layout.read(target)
    ports = pic.read_ports(restored.cell("TAPER"), REC, {"opt1": STRIP, "opt2": WIDE})
    assert ports == taper.ports
    foreign = kdb.Layout()
    foreign.read(str(target))
    assert foreign.dbu == pytest.approx(0.001)
    root = foreign.top_cell()
    core = kdb.Region(root.begin_shapes_rec(foreign.find_layer(*STRIP.layer)))
    assert core.area() == 6_750_000
    assert core.bbox() == kdb.Box(2550, 2000, 3450, 12000)
    markers = root.begin_shapes_rec(foreign.find_layer(*REC.pin))
    labels, paths = {}, {}
    for item in markers.each():
        shape = item.shape()
        if shape.is_text():
            label = shape.text.transformed(item.itrans())
            labels[label.string] = (label.x, label.y)
        else:
            assert shape.is_path()
            pin = shape.path.transformed(item.itrans())
            paths[pin.width] = [(point.x, point.y) for point in pin.each_point()]
    assert labels == {"opt1": (3000, 2000), "opt2": (3000, 12000)}
    assert paths == {
        450: [(3000, 2050), (3000, 1950)],
        900: [(3000, 11950), (3000, 12050)],
    }
    device = kdb.Region(root.begin_shapes_rec(foreign.find_layer(*REC.device)))
    assert device.bbox() == kdb.Box(2050, 2000, 3950, 12000)


def test_connections_are_checked_before_mutation():
    layout = Layout()
    top = layout.add_cell("TOP")
    guide = pic.straight(layout, "WG", STRIP, 10_000, recognition=REC)
    end = guide.place(top)["opt2"]
    snapshot = top.elements()
    for wrong in (WIDE, replace(STRIP, name="rib"), replace(STRIP, layer=Layer(2))):
        with pytest.raises(ValueError, match="opt2.*opt1.*cross-section"):
            guide.connect(top, replace(end, section=wrong))
    with pytest.raises(ValueError, match="DBU"):
        guide.connect(top, replace(end, dbu_nm=0.5))
    with pytest.raises(ValueError, match="disconnected"):
        pic.check_connection(end, replace(end, center=(9999, 0), angle_deg=180))
    with pytest.raises(ValueError, match="opposite"):
        pic.check_connection(end, end)
    with pytest.raises(ValueError, match="cycle"):
        guide.place(guide.cell)
    assert top.elements() == snapshot
    reverse = guide.connect(top, end, port="opt2")
    assert reverse["opt1"].center == (20_000, 0)
    pic.check_connection(end, reverse["opt2"])


def test_angled_seams_and_snap_mismatch(tmp_path):
    layout = Layout()
    top = layout.add_cell("TOP")
    guide = pic.straight(layout, "WG", STRIP, 10_000, recognition=REC)
    first = guide.place(top, angle_deg=45)
    second = guide.connect(top, first["opt2"])
    assert second["opt1"].center == (7071, 7071)
    assert abs(hypot(*second["opt1"].center) - 10_000) < 0.10
    path = tmp_path / "angled.gds"
    layout.write(path)
    db = kdb.Layout()
    db.read(str(path))
    material = kdb.Region(db.top_cell().begin_shapes_rec(db.find_layer(1, 0)))
    # Two collinear strips must have a common edge and no missing sliver.
    assert material.merged().count() == 1
    assert material.area() == 2 * 7071 * 2 * 318
    assert material.area() / hypot(*second["opt2"].center) == pytest.approx(
        449.72, abs=0.01
    )
    unsafe = guide.place(top, angle_deg=35)
    snapshot = top.elements()
    with pytest.raises(ValueError, match="grid snapping"):
        guide.connect(top, unsafe["opt2"])
    assert top.elements() == snapshot


def test_half_grid_negative_origin_matches_reference_labels():
    layout = Layout()
    top = layout.add_cell("TOP")
    guide = pic.straight(layout, "WG", STRIP, 101, recognition=REC)
    pins = guide.place(top, (-10_000, -10_000), angle_deg=60)
    labels = {e["text"]: e["origin"] for e in hierarchy.labels(layout, top.name)}
    assert {name: p.center for name, p in pins.items()} == labels


@pytest.mark.parametrize(
    "defect", ["label", "path", "duplicate", "core", "wide", "device", "reversed"]
)
def test_local_pin_damage(defect):
    layout = Layout()
    cell = pic.straight(layout, "CELL", STRIP, 10_000, recognition=REC).cell
    before = cell.region(STRIP.layer)
    if defect == "label":
        hierarchy.remove_elements(layout, cell.name, lambda e: e.get("text") == "opt1")
    elif defect == "duplicate":
        layout.add_text(cell.name, REC.pin, (0, 0), "bad")
    elif defect in ("reversed", "path"):
        hierarchy.remove_elements(layout, cell.name, lambda e: e["kind"] == "path")
        if defect == "reversed":
            layout.add_path(cell.name, REC.pin, [(-50, 0), (50, 0)], 450)
    elif defect == "wide":
        cell.add_region(Region.box((0, 225), (50, 226)), layer=STRIP.layer)
    else:
        layer = REC.device if defect == "device" else STRIP.layer
        hierarchy.remove_elements(layout, cell.name, lambda e: e["layer"] == layer)
    if defect not in ("core", "wide"):
        assert not (before ^ cell.region(STRIP.layer))
    with pytest.raises(ValueError, match="CELL"):
        pic.read_ports(cell, REC, {"opt1": STRIP, "opt2": STRIP})


def test_invalid_parameters_preserve_definitions():
    layout = Layout()
    with pytest.raises(ValueError, match="even"):
        replace(STRIP, width=451)
    with pytest.raises(ValueError, match="even"):
        replace(REC, pin_length=101)
    with pytest.raises(ValueError, match="pin_length"):
        pic.straight(layout, "SHORT", STRIP, 100, recognition=REC)
    with pytest.raises(ValueError, match="distinct"):
        pic.straight(
            layout, "BAD", STRIP, 500, recognition=replace(REC, pin=STRIP.layer)
        )
    with pytest.raises(ValueError, match="radius"):
        pic.bend(layout, "BAD", STRIP, 225, recognition=REC)
    with pytest.raises(ValueError, match="gap"):
        pic.ring_bus(layout, "BAD", STRIP, 5000, 0, length=20000, recognition=REC)
    with pytest.raises(ValueError, match="length"):
        pic.ring_bus(layout, "BAD", STRIP, 5000, 100, length=2000, recognition=REC)
    assert layout.cell_names == []


def test_ring_sweep_independent_dimensions(tmp_path):
    script = (
        Path(__file__).resolve().parents[1] / "examples" / "photonics" / "ring_sweep.py"
    )
    output = tmp_path / "rings"
    cmd = [sys.executable, str(script), str(output)]
    run = subprocess.run(cmd, check=True, capture_output=True, text=True)
    manifest = output / "pins.json"
    assert Path(json.loads(run.stdout)["manifest"]) == manifest
    data = json.loads(manifest.read_text(encoding="utf-8"))
    assert len(data["instances"]) == 18
    assert sum(len(d["ports"]) for d in data["instances"]) == 36
    material = []
    for extension in ("gds", "oas"):
        db = kdb.Layout()
        db.read(str(output / f"ring-sweep.{extension}"))
        top = db.top_cell()
        assert top.name == data["top"] == "RING_SWEEP"
        assert len(list(top.each_inst())) == 18
        layer = db.find_layer(*STRIP.layer)
        for gap in (150, 200, 250):
            device = db.cell(f"RING_{gap}")
            core = kdb.Region(device.begin_shapes_rec(layer)).merged()
            bus, ring = sorted(core.each(), key=lambda p: p.bbox().bottom)
            assert bus.bbox() == kdb.Box(0, -225, 20_000, 225)
            assert ring.holes() == 1
            assert ring.bbox().bottom - bus.bbox().top == gap
            assert ring.bbox().width() == 10_450
            assert ring.bbox().height() == 10_450
            for points, radius, bound in (
                (ring.each_point_hull(), 5225, 0.61),
                (ring.each_point_hole(0), 4775, 0.48),
            ):
                errors = [
                    abs(hypot(p.x - 10_000, p.y - (5450 + gap)) - radius)
                    for p in points
                ]
                assert max(errors) < bound
        all_lines = kdb.Region(top.begin_shapes_rec(layer)).merged().flatten()
        assert all_lines.count() == 6  # Three unbroken buses plus three closed rings.
        assert sum(shape.holes() for shape in all_lines.each()) == 3
        material.append(all_lines)
    assert (material[0] ^ material[1]).is_empty()
    manifest.write_bytes(b"previous result")
    assert subprocess.run(cmd, check=False, capture_output=True).returncode == 1
    assert manifest.read_bytes() == b"previous result"
