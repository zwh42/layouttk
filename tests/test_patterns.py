"""Measure generated masks and the two desktop comparison samples independently."""

import json
import subprocess
import sys
from math import pi
from pathlib import Path

import klayout.db as kdb
import pytest
from layouttk import Layer, Layout, analysis, patterns


def read(path):
    db = kdb.Layout()
    db.read(str(path))
    assert db.dbu == pytest.approx(0.001)
    assert db.top_cell().name == "TOP"
    return db


def placed(db, number):
    return kdb.Region(db.top_cell().begin_shapes_rec(db.find_layer(number, 0))).flatten()


def labels(db):
    result = []
    for record in db.top_cell().begin_shapes_rec(db.find_layer(10, 0)).each():
        text = record.shape().text
        position = record.itrans() * text.trans * kdb.Point()
        result.append((text.string, position.x, position.y))
    return sorted(result)


@pytest.mark.parametrize("suffix", ["gds", "oas"])
def test_matrix_manifest_and_independent_geometry(tmp_path, suffix):
    layout, manifest = patterns.line_space_matrix()
    path = tmp_path / f"matrix.{suffix}"
    layout.write(path)
    db = read(path)
    assert manifest["dbu_nm"] == 1 and manifest["top"] == "TOP"
    assert manifest == json.loads(json.dumps(manifest)) == patterns.line_space_matrix()[1]
    assert len(manifest["groups"]) == 9
    expected = kdb.Region()
    references = {"ALIGN": [0, -5000], "VERNIER": [10000, -5000]}
    ids = []
    for row in manifest["groups"]:
        w, gap = row["width"], row["gap"]
        x = (80, 100, 120).index(w) * 10_000
        y = (100, 150, 200).index(gap) * 20_000
        name = f"W{w}_S{gap}"
        assert row["id"] == row["cell"] == name
        assert row["origin"] == [x, y] and row["layer"] == [1, 0]
        assert row["label_origin"] == [x, y + 12_000]
        assert row["span"] == 10 * w + 9 * gap
        references[name] = row["origin"]
        ids.append((name, x, y + 12_000))
        for k in range(10):
            left = x + k * (w + gap)
            expected.insert(kdb.Box(left, y, left + w, y + 10_000))
    assert labels(db) == sorted(ids)
    actual = {
        ref.cell.name: [ref.trans.disp.x, ref.trans.disp.y] for ref in db.top_cell().each_inst()
    }
    assert len(actual) == 11 and actual == references
    stripes = placed(db, 1)
    assert stripes.count() == 90 and stripes.area() == 90_000_000
    assert (stripes ^ expected).is_empty()
    assert db.cell("W100_S150").bbox_per_layer(db.find_layer(1, 0)).width() == 2350

    cross = kdb.Region(kdb.Box(-1800, -5200, 1800, -4800))
    cross.insert(kdb.Box(-200, -6800, 200, -3200))
    assert (placed(db, 11) ^ cross).is_empty()
    for layer, pitch, bottom in ((12, 600, -6400), (13, 620, -4800)):
        ticks = kdb.Region()
        for k in range(-5, 6):
            x = 10_000 + k * pitch
            ticks.insert(kdb.Box(x - 100, bottom, x + 100, bottom + 1200))
        assert (placed(db, layer) ^ ticks).is_empty()


def test_custom_matrix_and_limits():
    layout, manifest = patterns.line_space_matrix(
        [71, 11],
        [41],
        count=3,
        length=20_001,
        dbu_nm=0.5,
        line_layer=Layer(27, 3),
        pitch=(500, 25_000),
    )
    assert manifest["dbu_nm"] == 0.5
    assert manifest["groups"][1]["origin"] == [500, 0]
    assert layout.cell("TOP").region(Layer(27, 3)).area == 3 * (71 + 11) * 20_001

    for args in [
        {"widths": []},
        {"gaps": [5, 5]},
        {"widths": [-4]},
        {"length": 0},
        {"pitch": (2500, 20_000)},
        {"pitch": (10_000, 12_000)},
        {"count": 1},
        {"limit": 89},
        {"line_layer": Layer(12)},
    ]:
        with pytest.raises(ValueError):
            patterns.line_space_matrix(**args)
    with pytest.raises(TypeError):
        patterns.line_space_matrix(widths=[1.5])
    with pytest.raises(OverflowError, match="placement"):
        patterns.line_space_matrix(pitch=(10_000, 2**63 - 1))


def test_example_variants(tmp_path):
    script = Path(__file__).resolve().parents[1] / "examples" / "test_patterns" / "line_space.py"
    output = tmp_path / "line space"
    command = [sys.executable, str(script), str(output), "--variants"]
    result = subprocess.run(command, capture_output=True, text=True, check=True)
    manifest = output / "manifest.json"
    assert json.loads(result.stdout)["manifest"] == str(manifest)
    assert json.loads(manifest.read_text()) == patterns.line_space_matrix()[1]
    for suffix in ("gds", "oas"):
        original, text, shift = [
            output / f"{stem}.{suffix}" for stem in ("original", "text", "shift")
        ]
        before = Layout.read(original)
        renamed = analysis.compare_layouts(before, Layout.read(text))
        assert renamed.geometry_equal and list(renamed.cells["W100_S150"]) == ["text"]
        assert ("CHANGED", 10_000, 32_000) in labels(read(text))
        shifted = analysis.compare_layouts(before, Layout.read(shift))
        assert shifted.xor["TOP"][Layer(1)].area == 20_000
        lines = placed(read(original), 1)
        assert (lines ^ placed(read(text), 1)).is_empty()
        assert (lines ^ placed(read(shift), 1)).area() == 20_000

    manifest.write_text("keep")
    assert subprocess.run(command, check=False, capture_output=True).returncode == 1
    assert manifest.read_text() == "keep"


@pytest.mark.parametrize("tool,suffix", [("gdspy", "gds"), ("gdstk", "gds"), ("gdstk", "oas")])
def test_migrate_rotated_group_array(tmp_path, tool, suffix):
    """Old APIs rotate the spacing, layouttk takes step vectors in TOP coordinates."""
    api = pytest.importorskip(tool)
    legacy = tool == "gdspy"
    library = (api.GdsLibrary if legacy else api.Library)(unit=1e-9, precision=1e-9)

    def new_cell(name):
        if legacy:
            cell = api.Cell(name, exclude_from_current=True)
            library.add(cell)
            return cell
        return library.new_cell(name)

    top = new_cell("TOP")
    instance = api.CellReference if legacy else api.Reference
    rectangle = api.Rectangle if legacy else api.rectangle
    cells = {}
    expected_labels = []
    for i, width in enumerate((80, 100, 120)):
        for j, gap in enumerate((100, 150, 200)):
            name = f"W{width}_S{gap}"
            child = cells[name] = new_cell(name)
            for n in range(10):
                x = (width + gap) * n
                child.add(rectangle((x, 0), (x + width, 10_000), layer=1))
            child.add(api.Label(name, (0, 12_000), layer=10, anchor="nw"))
            top.add(instance(child, (i * 10_000, j * 20_000)))
            expected_labels.append((name, i * 10_000, j * 20_000 + 12_000))
    array = api.CellArray if legacy else api.Reference
    top.add(
        array(
            cells["W100_S150"],
            columns=2,
            rows=2,
            spacing=(5000, 13_000),
            rotation=90 if legacy else pi / 2,
            origin=(50_000, 50_000),
        )
    )
    reference = tmp_path / f"reference.{suffix}"
    (library.write_gds if suffix == "gds" else library.write_oas)(str(reference))

    migrated, _ = patterns.line_space_matrix()
    migrated.cell("TOP").add_reference(
        "W100_S150",
        (50_000, 50_000),
        angle_deg=90,
        columns=2,
        rows=2,
        column_step=(0, 5000),
        row_step=(-13_000, 0),
    )
    path = tmp_path / f"migrated.{suffix}"
    migrated.write(path)
    source, result = read(reference), read(path)
    assert (placed(source, 1) ^ placed(result, 1)).is_empty()
    expected_labels.extend(("W100_S150", x, y) for x in (25_000, 38_000) for y in (50_000, 55_000))
    assert labels(source) == labels(result) == sorted(expected_labels)
