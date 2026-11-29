"""Turn the bundled Mona Lisa JPEG into OASIS and verify its mask."""

from pathlib import Path

import numpy as np
from PIL import Image

from layouttk import Layer, Layout, raster


def main():
    source = Path(__file__).with_name("mona-lisa.jpg")
    with Image.open(source) as image:
        mask = np.asarray(image.convert("L")) >= 128

    layer = Layer(67, 20)
    pitch = 10
    layout = Layout("MONA_LISA", dbu_nm=1)
    layout.add_cell("TOP")
    raster.add_mask(layout, "TOP", layer, mask, pixel_size=pitch)
    layout.write("mona-lisa.oas")

    rows, columns = mask.shape
    window = ((0, 0), (columns * pitch, rows * pitch))
    restored = Layout.read("mona-lisa.oas", layers=[layer], top="TOP")
    pixels = raster.to_mask(restored, "TOP", layer, window, pixel_size=pitch)
    np.testing.assert_array_equal(pixels, mask)
    raster.write_png(
        restored, "TOP", layer, window, "mona-lisa-mask.png", pixel_size=pitch
    )
    print(f"Verified {columns} x {rows} pixels in mona-lisa.oas (TOP, layer 67/20)")


if __name__ == "__main__":
    main()
