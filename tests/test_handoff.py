"""Check the file receipt against independently generated layouts."""

import hashlib
import json
from dataclasses import replace

import klayout.db as kdb
import pytest
from layouttk import Layer, LayoutError, handoff


def write_chip(path, x=0):
    db = kdb.Layout()
    db.dbu = 0.0005  # µm
    top = db.create_cell("TOP")
    child = db.create_cell("CORE")
    child.shapes(db.layer(1, 0)).insert(kdb.Box(x, 0, x + 40, 40))
    top.insert(kdb.CellInstArray(child.cell_index(), kdb.Trans(10, 20)))
    top.shapes(db.layer(1, 10)).insert(kdb.Text("opt1", kdb.Trans()))
    db.write(str(path))


REQUIREMENTS = {
    "process": "Example",
    "pdk_revision": "A1",
    "top": "TOP",
    "dbu_nm": 0.5,
    "allowed_layers": Layer(1) + Layer(1, 10),
    "checks": {"DRC": "D1", "LVS": None, "ports": "P2"},
}


def evidence(path):
    return handoff.Evidence(
        top="TOP",
        layout_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        rule_revision="D1",
        status="passed",
        report_sha256=hashlib.sha256(b"sample report").hexdigest(),
    )


@pytest.mark.parametrize("extension", ["gds", "oas"])
def test_required_evidence_and_swapped_file(tmp_path, extension):
    path = tmp_path / f"chip.{extension}"
    write_chip(path)
    drc = evidence(path)
    ports = replace(drc, rule_revision="P2")
    reports = {"DRC": drc, "ports": ports}
    receipt = handoff.manifest(path, **REQUIREMENTS, evidence=reports)
    assert receipt["complete"]
    assert receipt["layout"] == {
        "format": extension,
        "dbu_nm": pytest.approx(0.5),
        "sha256": drc.layout_sha256,
        "size_bytes": path.stat().st_size,
        "top_cells": ["TOP"],
        "layers": [[1, 0], [1, 10]],
    }
    assert receipt["checks"] == {"DRC": "passed", "LVS": "not_applicable", "ports": "passed"}
    saved = json.loads(json.dumps(receipt, allow_nan=False))
    assert handoff.verify(path, saved)
    saved["layout"]["layers"] = [[1, 0]]
    assert not handoff.verify(path, saved)

    write_chip(path, x=1)  # Same grid, cell names, layers and area, different geometry.
    assert not handoff.verify(path, receipt)
    stale = handoff.manifest(path, **REQUIREMENTS, evidence=reports)
    assert stale["checks"]["DRC"] == stale["checks"]["ports"] == "stale"
    assert not stale["complete"]


def test_changed_during_inspection(tmp_path, monkeypatch):
    path = tmp_path / "chip.oas"
    write_chip(path)
    file_digest = hashlib.file_digest

    def change_after_hashing(source, algorithm):
        result = file_digest(source, algorithm)
        with path.open("ab") as target:
            target.write(b"changed")
        return result

    monkeypatch.setattr(hashlib, "file_digest", change_after_hashing)
    with pytest.raises(ValueError, match="layout changed during inspection"):
        handoff.manifest(path, **REQUIREMENTS)


def test_external_status_and_layer_policy(tmp_path):
    path = tmp_path / "chip.oas"
    write_chip(path)
    drc = evidence(path)
    ports = replace(drc, rule_revision="P2")
    missing = handoff.manifest(path, **REQUIREMENTS, evidence={"DRC": drc})
    assert missing["checks"]["ports"] == "missing"
    assert not missing["complete"]
    for report, expected in (
        (replace(drc, status="failed"), "failed"),
        (replace(drc, rule_revision="D0"), "stale"),
        (replace(drc, top="CORE"), "stale"),
    ):
        receipt = handoff.manifest(
            path, **REQUIREMENTS, evidence={"DRC": report, "ports": ports}
        )
        assert receipt["checks"] == {"DRC": expected, "LVS": "not_applicable", "ports": "passed"}
        assert not receipt["complete"]
        assert not handoff.verify(path, receipt)
    requirements = dict(
        REQUIREMENTS, top="CORE", dbu_nm=1, allowed_layers=Layer(1), checks={"LVS": None}
    )
    receipt = handoff.manifest(path, **requirements)
    assert not receipt["complete"]
    assert receipt["problems"] == ["top", "dbu_nm", "layers"]
    assert receipt["unexpected_layers"] == [[1, 10]]  # TEXT counts too.


def test_invalid_requirements_and_evidence(tmp_path):
    path = tmp_path / "chip.gds"
    write_chip(path)
    drc = evidence(path)
    for changes in (
        {"process": " "},
        {"pdk_revision": ""},
        {"dbu_nm": float("nan")},
        {"allowed_layers": [(1, 0), (True, 0)]},
        {"checks": {"DRC": ""}},
        {"evidence": {"LVS": drc}},
        {"evidence": {"unknown": drc}},
    ):
        with pytest.raises(ValueError):
            handoff.manifest(path, **(REQUIREMENTS | changes))
    with pytest.raises(ValueError, match="SHA-256"):
        replace(drc, layout_sha256="bad")
    with pytest.raises(ValueError, match="status"):
        replace(drc, status="ok")
    path.write_bytes(b"invalid")
    with pytest.raises(LayoutError):
        handoff.manifest(path, **REQUIREMENTS)


@pytest.mark.parametrize("extension", ["gds", "oas"])
def test_verify_actual_report_files_and_receiver_policy(tmp_path, extension):
    path = tmp_path / f"chip.{extension}"
    write_chip(path)
    drc = evidence(path)
    port_bytes = b"ports: opt1 -> opt2\n"
    ports = replace(drc, rule_revision="P2", report_sha256=hashlib.sha256(port_bytes).hexdigest())
    supplied = {"DRC": drc, "ports": ports}
    receipt = json.loads(json.dumps(handoff.manifest(path, **REQUIREMENTS, evidence=supplied)))
    reports = {"DRC": tmp_path / "drc.rpt", "ports": tmp_path / "ports.rpt"}
    reports["DRC"].write_bytes(b"sample report")
    reports["ports"].write_bytes(port_bytes)

    def check(attachments=reports, policy=REQUIREMENTS, original=receipt):
        return handoff.verify_delivery(path, original, reports=attachments, **policy)

    assert check() == {
        "complete": True, "receipt_matches": True, "policy_matches": True,
        "problems": [], "checks": receipt["checks"],
        "reports": {"DRC": "matched", "ports": "matched"},
    }
    assert check(attachments={})["reports"] == {"DRC": "missing", "ports": "missing"}
    assert not check(attachments={})["complete"]
    extra = check(attachments=reports | {"LVS": tmp_path / "absent"})
    assert not extra["complete"] and extra["reports"]["LVS"] == "unexpected"
    swapped = check(attachments={"DRC": reports["ports"], "ports": reports["DRC"]})
    assert not swapped["complete"] and swapped["receipt_matches"]
    assert swapped["reports"] == {"DRC": "mismatch", "ports": "mismatch"}
    for policy in (
        dict(REQUIREMENTS, process="Other"),
        dict(REQUIREMENTS, pdk_revision="A2"),
        dict(REQUIREMENTS, checks={"DRC": "D1", "ports": "P3"}),
        dict(REQUIREMENTS, checks={"DRC": "D1", "LVS": "L1", "ports": "P2"}),
    ):
        result = check(policy=policy)
        assert not result["complete"] and not result["policy_matches"]
    weaker = handoff.manifest(path, **dict(REQUIREMENTS, checks={"LVS": None}))
    assert weaker["complete"]
    result = check(original=weaker)
    assert not result["complete"] and result["reports"]["DRC"] == "no_digest"
    reports["DRC"].unlink()
    result = check()
    assert not result["complete"] and result["reports"]["DRC"] == "missing"
    reports["DRC"].write_bytes(b"sample report")
    failed = handoff.manifest(
        path, **REQUIREMENTS, evidence=dict(supplied, DRC=replace(drc, status="failed"))
    )
    assert not check(original=failed)["complete"]
    write_chip(path, x=1)
    result = check()
    assert not result["complete"] and not result["receipt_matches"]
    assert result["checks"]["ports"] == "stale"
