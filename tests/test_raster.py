import runpy
from pathlib import Path

import pytest

from layouttk import Layer, Layout, raster

np = pytest.importorskip("numpy")


def test_mona_lisa_example_and_published_outputs(tmp_path, monkeypatch):
    import klayout.db as kdb
    from PIL import Image

    root = Path(__file__).resolve().parents[1]
    example = root / ".agents/skills/layouttk/assets/mona-lisa"
    monkeypatch.chdir(tmp_path)
    runpy.run_path(str(example / "image_to_oasis.py"), run_name="__main__")
    with Image.open(example / "mona-lisa.jpg") as image:
        mask = np.asarray(image.convert("L")) >= 128
    assert mask.shape == (492, 330)

    # Derive the reference from horizontal runs and verify it in a separate reader.
    expected = kdb.Region()
    for row, pixels in enumerate(mask):
        edges = np.flatnonzero(np.diff(np.r_[False, pixels, False]))
        y = (mask.shape[0] - 1 - row) * 10
        for left, right in edges.reshape(-1, 2):
            expected.insert(kdb.Box(int(left) * 10, y, int(right) * 10, y + 10))

    for folder in (tmp_path, example):
        independent = kdb.Layout()
        independent.read(str(folder / "mona-lisa.oas"))
        assert independent.dbu == pytest.approx(0.001)
        assert [cell.name for cell in independent.top_cells()] == ["TOP"]
        assert [(layer.layer, layer.datatype) for layer in independent.layer_infos()] == [
            (67, 20)
        ]
        layer = independent.find_layer(67, 20)
        actual = kdb.Region(independent.cell("TOP").begin_shapes_rec(layer))
        assert (actual ^ expected).is_empty()
        with Image.open(folder / "mona-lisa-mask.png") as image:
            np.testing.assert_array_equal(np.asarray(image), mask.astype(np.uint8) * 255)


def test_mask_oasis_window_and_independent_geometry(tmp_path):
    import klayout.db as kdb

    gray = np.array(
        [
            [128, 128, 128, 0, 0],
            [128, 0, 128, 0, 0],
            [128, 128, 128, 0, 0],
            [0, 0, 0, 0, 255],
        ],
        dtype=np.uint8,
    )
    mask = gray >= 128
    layer = Layer(67, 20)
    layout = Layout(dbu_meters=2e-9)
    leaf = layout.add_cell("IMAGE")
    raster.add_mask(layout, "IMAGE", layer, mask, origin=(-12, 20), pixel_size=3)
    assert len(leaf.elements()) == 5
    leaf.add_polygon([(-12, 20), (3, 20), (3, 32), (-12, 32)], layer=Layer(67, 21))
    layout.add_cell("TOP").add_reference(leaf, (-5, -15))
    path = tmp_path / "mask.oas"
    layout.write(path)
    restored = Layout.read(path, layers=[layer], top="TOP")

    full = raster.to_mask(restored, "TOP", layer, ((-17, 5), (-2, 17)), pixel_size=3)
    crop = raster.to_mask(restored, "TOP", layer, ((-14, 5), (-2, 14)), pixel_size=3)
    assert full.dtype == np.bool_ and full.flags.c_contiguous
    np.testing.assert_array_equal(full, mask)
    np.testing.assert_array_equal(crop, mask[1:, 1:])

    independent = kdb.Layout()
    independent.read(str(path))
    assert independent.dbu == pytest.approx(0.002)
    layer_index = independent.find_layer(*layer)
    actual = kdb.Region(independent.cell("TOP").begin_shapes_rec(layer_index))
    expected = kdb.Region()
    for row, column in np.argwhere(mask):
        x, y = -17 + 3 * int(column), 14 - 3 * int(row)
        expected.insert(kdb.Box(x, y, x + 3, y + 3))
    assert (actual ^ expected).is_empty()


def test_raster_uses_exact_pixel_centers_and_unions_opposite_windings():
    layout = Layout()
    cell = layout.add_cell("TOP")
    layer = Layer(1, 0)
    x, y = 2**53 + 1, -(2**53) - 3
    triangle = [(x, y), (x + 5, y), (x, y + 5)]
    cell.add_polygon(triangle, layer=layer)
    cell.add_polygon(triangle[::-1], layer=layer)
    layout.add_text("TOP", layer, (x + 4, y + 4), "NOT_MATERIAL")
    mask = raster.to_mask(layout, "TOP", layer, ((x, y), (x + 5, y + 5)))
    # Exactly-on-boundary diagonal centers are excluded at the right crossing.
    np.testing.assert_array_equal(mask, np.arange(5)[None, :] < np.arange(5)[:, None])


def test_png_decodes_to_the_same_pixels(tmp_path):
    from PIL import Image

    layout = Layout()
    layout.add_cell("TOP")
    values = np.array([[0, 255], [255, 255], [0, 0]], dtype=np.uint8)
    raster.add_mask(layout, "TOP", (1, 0), values[::-1])
    path = tmp_path / "mask.png"
    raster.write_png(layout, "TOP", (1, 0), ((0, 0), (2, 3)), path)
    with Image.open(path) as png:
        assert png.mode == "L" and png.size == (2, 3)
        np.testing.assert_array_equal(np.asarray(png), values[::-1])


def test_raster_validates_masks_and_output_grid():
    layout = Layout()
    cell = layout.add_cell("TOP")
    with pytest.raises(ValueError, match="shape"):
        raster.add_mask(layout, "TOP", (1, 0), np.zeros((2, 2, 3), dtype=np.uint8))
    with pytest.raises(TypeError, match="integer dtype"):
        raster.add_mask(layout, "TOP", (1, 0), np.ones((2, 2)))
    with pytest.raises(ValueError, match="ordered i64 corners"):
        raster.add_mask(
            layout, "TOP", (1, 0), np.ones((2, 2), dtype=bool), origin=(2**63 - 2, 0)
        )
    with pytest.raises(ValueError, match="multiples"):
        raster.to_mask(layout, "TOP", (1, 0), ((0, 0), (4, 5)), pixel_size=2)
    with pytest.raises(ValueError, match="positive integer"):
        raster.to_mask(layout, "TOP", (1, 0), ((0, 0), (4, 5)), pixel_size=0)
    raster.add_mask(layout, "TOP", (1, 0), np.zeros((2, 2), dtype=bool))
    assert cell.elements() == []
    assert not raster.to_mask(layout, "TOP", (1, 0), ((0, 0), (2, 2))).any()
