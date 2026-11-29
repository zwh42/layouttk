import klayout.db as kdb
import pytest

from layouttk import Layer, Layout, LayoutError, Region


@pytest.mark.parametrize("suffix", ["gds", "oas"])
def test_file_clip_on_nanometer_grid(tmp_path, suffix):
    source = Layout("DEVICE", dbu_nm=0.5)
    assert source.dbu_meters == 5e-10
    layer = Layer(7, 2)
    leaf = source.add_cell("BEND")
    ring = Region.box((0, 0), (40, 40)) - Region.box((10, 10), (30, 30))
    leaf.add_region(ring, layer=layer)
    leaf.add_region(Region.box((-50, -40), (60, 50)), layer=Layer(7, 3))
    top = source.add_cell("TOP")
    top.add_reference(
        leaf, (-15, 40), angle_deg=90, reflect_x=True,
        columns=2, rows=1, column_step=(55, 5), row_step=(0, 0),
    )
    input_file = tmp_path / f"device.{suffix}"
    source.write(input_file)
    windows = [((-20, 36), (65, 73)), ((-100, -100), (-90, -90)), ((-20, 36), (65, 73))]
    clip = Layout.clip_file(input_file, "TOP", windows, layers=[layer])
    output = tmp_path / f"clip.{suffix}"
    clip.write(output)

    original = kdb.Layout()
    original.read(str(input_file))
    cut = kdb.Layout()
    cut.read(str(output))
    assert cut.dbu == pytest.approx(0.0005)
    assert Layout.read(output).dbu_nm == pytest.approx(0.5)
    original_region = kdb.Region(original.cell("TOP").begin_shapes_rec(original.layer(7, 2)))
    for index, (lower, upper) in enumerate(windows, 1):
        expected = original_region & kdb.Region(kdb.Box(*lower, *upper))
        result = kdb.Region(cut.cell(f"WIN_{index}").begin_shapes_rec(cut.layer(7, 2)))
        assert (expected ^ result).is_empty()
    assert cut.find_layer(7, 3) is None

    with pytest.raises(LayoutError, match="vertex budget"):
        Layout.clip_file(input_file, "TOP", windows, layers=[layer], output_vertex_limit=3)


def test_dense_same_layer_can_be_clipped_below_read_budget(tmp_path):
    source = kdb.Layout()
    source.dbu = 0.001
    cell = source.create_cell("TOP")
    layers = [source.layer(number, 0) for number in (7, 8, 9)]
    for i in range(12_000):
        cell.shapes(layers[0]).insert(kdb.Box(i * 20, 0, i * 20 + 10, 10))
    cell.shapes(layers[1]).insert(kdb.Box(0, 0, 10, 10))
    cell.shapes(layers[2]).insert(kdb.Box(0, 0, 10, 10))
    path = tmp_path / "dense.oas"
    save = kdb.SaveLayoutOptions()
    save.set_format_from_filename(str(path))
    save.oasis_compression_level = 0
    source.write(str(path), save)

    chosen = [Layer(7, 0), Layer(8, 0)]
    assert set(Layout.read(path, layers=chosen).layers) == set(chosen)
    with pytest.raises(LayoutError, match="budget"):
        Layout.read(path, layers=chosen, oas_budget_bytes=4096)

    clipped = Layout.clip_file(
        path, "TOP", [((0, 0), (5, 12))], layers=chosen, oas_budget_bytes=4096,
    )
    assert set(clipped.layers) == set(chosen)
    assert all(clipped.cell("WIN_1").region(layer).area == 50 for layer in chosen)


def test_dbu_constructor_legacy_and_invalid_values():
    assert Layout().dbu_nm == 1
    assert Layout(dbu_meters=3e-9).dbu_nm == 3
    assert Layout(dbu_nm=3).dbu_meters == 3e-9
    with pytest.raises(ValueError, match="either dbu_nm or dbu_meters"):
        Layout(dbu_nm=1, dbu_meters=1e-9)
    for invalid in (0, -1, float("inf"), float("nan")):
        with pytest.raises(LayoutError, match="positive and finite"):
            Layout(dbu_nm=invalid)
