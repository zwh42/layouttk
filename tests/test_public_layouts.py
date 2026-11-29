"""Exercise the documented workflows on public PDK and tapeout layouts."""

import gzip
import json
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

import klayout.db as kdb
import pytest
from PIL import Image

from layouttk import Layer, Layout, raster

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "public_layouts"
EXAMPLES = ROOT / "examples" / "public_layouts"
MZI = FIXTURES / "openebl-mzi.oas"
MZI_CELL = "EBeam_LukasChrostowski_MZI"


def decompress(filename, tmp_path):
    source = tmp_path / filename.removesuffix(".gz")
    with gzip.open(FIXTURES / filename, "rb") as compressed, source.open("wb") as output:
        shutil.copyfileobj(compressed, output)
    return source


def read_klayout(path):
    layout = kdb.Layout()
    layout.read(str(path))
    return layout


def run_example(name, *args):
    return subprocess.run(
        [sys.executable, str(EXAMPLES / name), *map(str, args)],
        check=True, capture_output=True, text=True,
    ).stdout


def test_asap7_oasis_row(tmp_path):
    source = decompress("asap7-stdcell.gds.gz", tmp_path)
    output = tmp_path / "asap7-row.oas"
    run_example("asap7_row.py", source, output)

    original = read_klayout(source)
    generated = read_klayout(output)
    inverter = "INVx1_ASAP7_75t_R"
    assert generated.dbu == pytest.approx(0.00025)
    assert generated.layer_infos() == [kdb.LayerInfo(10, 0)]
    top = generated.top_cell()
    assert top.name == "INV_ROW"
    assert top.bbox() == kdb.Box(0, -88, 2832, 1168)
    instance, = top.each_inst()
    assert instance.cell.name == inverter
    assert sorted(transform.disp.x for transform in instance.cell_inst.each_trans()) == [0, 728, 1456, 2184]
    source_shapes = kdb.Region(original.cell(inverter).begin_shapes_rec(original.find_layer(10, 0)))
    placed = kdb.Region(top.begin_shapes_rec(generated.find_layer(10, 0)))
    expected = kdb.Region()
    for x in (0, 728, 1456, 2184):
        expected += source_shapes.moved(x, 0)
    assert (placed ^ expected).is_empty()


def test_openebl_png(tmp_path):
    path = tmp_path / "mzi.png"
    raster.write_png(
        Layout.read(MZI), MZI_CELL, Layer(1, 0), ((0, 0), (605000, 410000)), path,
        pixel_size=500,
    )
    with Image.open(path) as image:
        assert image.mode == "L"
        assert image.size == (1210, 820)
        assert image.histogram()[255] == 47161


def test_openebl_boxes_preserve_placed_shapes(tmp_path):
    output = tmp_path / "mzi-boxes.oas"
    report = run_example(
        "pattern_boxes.py", MZI, output, "--cell", MZI_CELL,
        "--source-layer", "1/0", "--target-layer", "900/0",
    )
    assert json.loads(report)["box_count"] == 108

    original = read_klayout(MZI)
    modified = read_klayout(output)
    top = modified.top_cell()
    assert top.name == MZI_CELL
    assert {c.name for c in original.each_cell()} == {c.name for c in modified.each_cell()}
    assert modified.dbu == pytest.approx(original.dbu, rel=1e-12)

    original_top = original.top_cell()
    placed = original_top.begin_shapes_rec(original.find_layer(1, 0))
    expected = Counter(
        str(item.shape().polygon.transformed(item.itrans()).bbox()) for item in placed.each()
    )
    shapes = list(top.shapes(modified.find_layer(900, 0)).each())
    assert len(shapes) == 108
    assert all(shape.is_box() for shape in shapes)
    assert Counter(str(shape.box) for shape in shapes) == expected
    for layer in original.layer_infos():
        before = kdb.Region(original_top.begin_shapes_rec(original.find_layer(layer)))
        after = kdb.Region(top.begin_shapes_rec(modified.find_layer(layer)))
        assert (before ^ after).is_empty()


@pytest.mark.parametrize(("filename", "cell", "layer", "bounds"), [
    ("sky130-inv.gds", "sky130_fd_sc_hd__inv_1", (68, 20), (0, -240, 1380, 2960)),
    ("ihp-stdcell.gds.gz", "sg13g2_inv_1", (8, 0), (0, -220, 1440, 4000)),
])
def test_standard_cell_layer_extraction(filename, cell, layer, bounds, tmp_path):
    source = decompress(filename, tmp_path) if filename.endswith(".gz") else FIXTURES / filename
    output = tmp_path / "metal.oas"
    Layout.read(source, top=cell, layers=[Layer(*layer)]).write(output)

    original = read_klayout(source)
    extracted = read_klayout(output)
    assert extracted.dbu == pytest.approx(0.001)
    assert extracted.top_cell().name == cell
    stored_layer = original.find_layer(*layer)
    exported_layer = extracted.find_layer(*layer)
    expected = kdb.Region(original.cell(cell).begin_shapes_rec(stored_layer))
    actual = kdb.Region(extracted.top_cell().begin_shapes_rec(exported_layer))
    assert actual.bbox() == kdb.Box(*bounds)
    assert (actual ^ expected).is_empty()


def test_caravel_wrapper_window(tmp_path):
    source = decompress("caravel-wrapper.gds.gz", tmp_path)
    output = tmp_path / "caravel-corner.oas"
    window = ((-50000, -50000), (100000, 100000))
    layer = (71, 20)
    Layout.clip_file(source, "user_project_wrapper", [window], layers=[Layer(*layer)]).write(output)

    original = read_klayout(source)
    clipped = read_klayout(output)
    assert clipped.dbu == pytest.approx(0.001)
    assert clipped.top_cell().name == "WIN_1"
    placed = kdb.Region(original.top_cell().begin_shapes_rec(original.find_layer(*layer)))
    expected = placed & kdb.Region(kdb.Box(*window[0], *window[1]))
    actual = kdb.Region(clipped.top_cell().begin_shapes_rec(clipped.find_layer(*layer)))
    assert actual.bbox() == kdb.Box(-43630, -38270, 100000, 100000)
    assert (actual ^ expected).is_empty()
