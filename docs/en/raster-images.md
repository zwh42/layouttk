# Convert binary images and layout windows

Use `layouttk.raster` to write a binary NumPy image to a layer, sample part of a GDSII or OASIS layout as a NumPy array, or save that window as a PNG. Choose the grayscale conversion and threshold in your own code. Install `layouttk[numpy]` for mask exchange, or `layouttk[image]` for NumPy and Pillow.

## Write a mask and read a window back

This example creates a pattern with a hole, writes layer `67/20` to OASIS, checks a window pixel for pixel, and saves it as a PNG.

```python
import numpy as np
from layouttk import Layer, Layout, raster

gray = np.array([[40, 40, 40, 220], [40, 220, 40, 220], [40, 40, 40, 220]])
mask = gray < 128
layer = Layer(67, 20)
pitch = 10
layout = Layout("MASK", dbu_nm=1)
layout.add_cell("TOP")
raster.add_mask(layout, "TOP", layer, mask, pixel_size=pitch)
layout.write("mask.oas")

restored = Layout.read("mask.oas", layers=[layer], top="TOP")
window = ((0, 0), (30, 30))
pixels = raster.to_mask(restored, "TOP", layer, window, pixel_size=pitch)
np.testing.assert_array_equal(pixels, mask[:, :3])
raster.write_png(restored, "TOP", layer, window, "mask-window.png", pixel_size=pitch)
```

Each pixel in this example is 10 nm square. The mask's row zero is at the top of the image. `add_mask` takes the lower-left corner as `origin` in cell-local DBU. It uses zero for background and any nonzero integer for material. Contiguous runs can share a rectangle. `to_mask` and `write_png` take ordered lower-left and upper-right corners in root DBU. The window's width and height must be exact multiples of `pixel_size`.

Rasterization tests the center of each pixel with a half-open scanline rule. It evaluates placed material and combines filled shapes by union. Text labels do not contribute material. Path and circle outlines use the specified `tolerance`. PNG output uses white for material and black for background. A scale bar uses `pixel_size * layout.dbu_meters` metres per pixel.

## Turn the Mona Lisa into an OASIS layout

Install `layouttk[image]` and run `python image_to_oasis.py` with the source JPEG beside the script. It fills pixels at grayscale 128 or higher and writes `mona-lisa.oas` to layer `67/20` of `TOP`. It then verifies all 330 × 492 pixels and saves a binary PNG from the OASIS file. All steps run offline after installation. [Python script, source image and outputs](https://github.com/nanoOPC/layouttk/tree/main/.agents/skills/layouttk/assets/mona-lisa) · [Offline examples ZIP](https://raw.githubusercontent.com/nanoOPC/layouttk/main/docs/downloads/layouttk-agent-examples.zip)

Use `PolygonBatch.from_layout()` when you need stored local vertices. Use `PolygonBatch.from_region()` for vector geometry from placed or clipped material. See signatures and ownership details in the [Python API reference](https://docs.rs/layouttk/0.9.0/layouttk/guides/python_api/).
