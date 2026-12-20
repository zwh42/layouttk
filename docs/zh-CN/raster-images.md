# 二值图像与版图窗口

`layouttk.raster` 可以将二维 NumPy 掩膜写入指定版图层，也可将 GDSII 或 OASIS 的局部窗口读成布尔数组或 PNG。调用方负责灰度转换与阈值。安装 `layouttk[numpy]` 可交换掩膜。安装 `layouttk[image]` 另带 Pillow，可写 PNG。示例需 layouttk 0.2.0 或更高版本。

## 写入掩膜并逐像素核对

这个例子生成带孔图案，写入 `67/20`，读回后比较裁剪窗口和原数组的对应切片。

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

例中像素边长为 10 nm。第 0 行位于图像顶部。`add_mask` 的 `origin` 是图像左下角，用单元局部 DBU 表达。数组中零值表示背景，非零值表示材料。`to_mask` 和 `write_png` 使用顶层坐标中的左下角和右上角，窗口的宽和高都必须是 `pixel_size` 的整数倍。

栅格化按像素中心和半开扫描线规则取样，重叠图形按填充材料求并。文字标签没有填充面积。路径和圆的轮廓受 `tolerance` 影响。PNG 中白色是材料，黑色是背景。一个像素的物理长度为 `pixel_size * layout.dbu_meters` 米。

## 把《蒙娜丽莎》变成 OASIS 版图

安装 `layouttk[image]`，把原图放在脚本旁边，运行 `python image_to_oasis.py`。脚本用 NumPy 将灰度值 ≥ 128 的像素写到 `TOP` 的 `67/20` 层，再读回 `mona-lisa.oas`，逐像素核对全部 330 × 492 个像素并保存二值 PNG。依赖安装后可断网运行。[Python 脚本、原图和输出](https://github.com/zwh42/layouttk/tree/main/.agents/skills/layouttk/assets/mona-lisa) · [下载离线实例包](https://raw.githubusercontent.com/zwh42/layouttk/main/docs/downloads/layouttk-agent-examples.zip)

矢量几何与数组之间的坐标、数据类型和所有权约定见 [Python API](python-api.md)。
