"""Circuit-level port checks against independent GDSII and OASIS readers."""

import json
import subprocess
import sys
from dataclasses import replace
from math import atan2, degrees
from pathlib import Path

import klayout.db as kdb
import pytest
from layouttk import Layer, Layout
from layouttk import photonics as pic

STRIP = pic.CrossSection("strip", Layer(1), 450)
WIDE = pic.CrossSection("wide", Layer(1), 900)
OUT = pic.Port("opt2", (-8, 2), 0, STRIP, 1)
IN = pic.Port("opt1", (-8, 2), 180, STRIP, 1)


def test_terminal_roles_and_ambiguity():
    ports = {"B.in": IN, "A.out": OUT}
    report = pic.audit_connections(ports)
    assert report == {
        "ok": True,
        "connections": [["A.out", "B.in"]],
        "external": [],
        "issues": [],
    }
    assert pic.audit_connections(ports, expected=[("B.in", "A.out")]) == report
    unexpected = pic.audit_connections(ports, expected=[])
    assert not unexpected["ok"]
    assert unexpected["issues"][0]["code"] == "unexpected_pair"
    connected = pic.audit_connections(ports, external=["B.in"])
    assert connected["issues"][0]["code"] == "external_connected"
    ambiguous = pic.audit_connections(ports | {"C.in": IN})
    assert not ambiguous["ok"] and not ambiguous["connections"]
    assert ambiguous["issues"][0]["code"] == "multiple"
    assert ambiguous["issues"][0]["ports"] == ["A.out", "B.in", "C.in"]
    gap = pic.audit_connections(
        {"A.out": OUT, "B.in": replace(IN, center=(-7, 2))},
        expected=[("A.out", "B.in")],
    )
    assert [(i["code"], i["ports"]) for i in gap["issues"]] == [
        ("open", ["A.out"]),
        ("open", ["B.in"]),
        ("missing_pair", ["A.out", "B.in"]),
    ]
    missing = pic.audit_connections({"A.out": OUT}, external=["A.out", "missing"])
    assert missing["issues"][0]["code"] == "missing_port"


@pytest.mark.parametrize(
    ("peer", "reason"),
    [
        (replace(IN, angle_deg=0), "opposite"),
        (replace(IN, section=replace(STRIP, name="rib")), "cross-section"),
        (replace(IN, section=replace(STRIP, layer=Layer(2))), "layer"),
        (replace(IN, section=WIDE), "width"),
    ],
)
def test_incompatible_pair(peer, reason):
    report = pic.audit_connections({"A": OUT, "B": peer})
    assert not report["ok"] and not report["connections"]
    (issue,) = report["issues"]
    assert issue["ports"] == ["A", "B"] and issue["code"] == "incompatible"
    assert reason in issue["message"]


@pytest.mark.parametrize("angle, matches", [(35, False), (45, True)])
def test_audit_snapped_seams(angle, matches):
    layout = Layout(dbu_nm=1)
    top = layout.add_cell("TOP")
    marks = pic.Recognition(Layer(1, 10), Layer(68), margin=500)
    guide = pic.straight(layout, "GUIDE", STRIP, 10_000, recognition=marks)
    a = guide.place(top, angle_deg=angle)
    b = guide.place(top, a["opt2"].center, angle_deg=angle)
    report = pic.audit_connections(
        {"A.in": a["opt1"], "A.out": a["opt2"], "B.in": b["opt1"], "B.out": b["opt2"]},
        external=["A.in", "B.out"],
        expected=[("A.out", "B.in")],
    )
    assert report["ok"] is matches
    if not matches:
        assert report["issues"][0]["code"] == "incompatible"
        assert "grid snapping" in report["issues"][0]["message"]


def test_reject_invalid_circuits():
    for kwargs in (
        {"expected": [("A", "A")]},
        {"expected": [("A", "B"), ("B", "C")]},
        {"expected": [("A", "B")], "external": ["B"]},
        {"expected": ["AB"]},
        {"external": ["A", "A"]},
        {"external": "AB"},
        {"external": [" "]},
    ):
        with pytest.raises(ValueError):
            pic.audit_connections({"A": OUT, "B": IN}, **kwargs)
    with pytest.raises(ValueError, match="at least one"):
        pic.audit_connections({})
    with pytest.raises(ValueError, match="nonempty"):
        pic.audit_connections({"": OUT})
    with pytest.raises(TypeError, match="Port"):
        pic.audit_connections({"A": None})
    with pytest.raises(ValueError, match="DBU"):
        pic.audit_connections({"A": OUT, "B": replace(IN, dbu_nm=0.5)})
    with pytest.raises(ValueError, match="DBU"):
        pic.audit_connections(
            {"A": OUT, "B": replace(IN, dbu_nm=2, center=(100, 0))},
            external=["A", "B"],
        )
    for value in [float("nan"), float("inf")]:
        with pytest.raises(ValueError, match="finite"):
            replace(OUT, angle_deg=value)
        with pytest.raises(ValueError, match="finite"):
            replace(OUT, dbu_nm=value)


def read_terminals(path):
    """Decode PinRec with KLayout. Identify the six roles by design X position."""
    db = kdb.Layout()
    db.read(str(path))
    pins = db.find_layer(1, 10)
    roles = {
        0: "input",
        10000: "lead",
        15000: "ring",
        35000: "rise",
        40050: "exit",
        55100: "output",
    }
    terminals = {}
    for instance in db.top_cell().each_inst():
        for transform in instance.cell_inst.each_trans():
            gap = (150, 200, 250)[transform.disp.y // 16000]
            role = roles[transform.disp.x]
            shapes = instance.cell.shapes(pins)
            labels = {}
            for shape in shapes.each():
                if shape.is_text():
                    label = shape.text.transformed(transform)
                    labels[label.x, label.y] = label.string
            for shape in shapes.each():
                if not shape.is_path():
                    continue
                marker = shape.path.transformed(transform)
                start, end = marker.each_point()
                center = ((start.x + end.x) // 2, (start.y + end.y) // 2)
                angle = degrees(atan2(end.y - start.y, end.x - start.x)) % 360
                name = labels.pop(center)
                section = (
                    WIDE if role in ("input", "output") and name == "opt1" else STRIP
                )
                assert marker.width == section.width
                terminals[f"g{gap}.{role}.{name}"] = pic.Port(
                    name, center, angle, section, db.dbu * 1000
                )
            assert not labels
    assert len(terminals) == 36
    return terminals


def test_sweep_audit_from_both_streams(tmp_path):
    script = Path(__file__).resolve().parents[1] / "examples/photonics/ring_sweep.py"
    output = tmp_path / "rings"
    subprocess.run([sys.executable, str(script), "--audit", str(output)], check=True)
    manifest = json.loads((output / "pins.json").read_text(encoding="utf-8"))
    report = manifest["connectivity"]
    assert report["ok"] and len(report["connections"]) == 15
    assert len(report["external"]) == 6
    for ext in ("gds", "oas"):
        terminals = read_terminals(output / f"ring-sweep.{ext}")
        assert set(terminals) == {
            f"{instance['id']}.{p['name']}"
            for instance in manifest["instances"]
            for p in instance["ports"]
        }
        kwargs = {"external": report["external"], "expected": report["connections"]}
        assert pic.audit_connections(terminals, **kwargs) == report
        reverse = dict(reversed(terminals.items()))
        assert pic.audit_connections(reverse, **kwargs) == report
        # Swap two logical terminals. Every shape and compatible seam remains.
        a, b = "g150.lead.opt1", "g200.lead.opt1"
        terminals[a], terminals[b] = terminals[b], terminals[a]
        assert pic.audit_connections(terminals, external=report["external"])["ok"]
        wrong = pic.audit_connections(terminals, **kwargs)
        assert not wrong["ok"] and len(wrong["connections"]) == 15
        assert [(i["code"], i["ports"]) for i in wrong["issues"]] == [
            ("missing_pair", ["g150.input.opt2", a]),
            ("missing_pair", ["g200.input.opt2", b]),
            ("unexpected_pair", ["g150.input.opt2", b]),
            ("unexpected_pair", [a, "g200.input.opt2"]),
        ]
