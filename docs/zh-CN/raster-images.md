# 二值图像与版图窗口

`layouttk.raster` 可以将二维 NumPy 掩膜写入指定版图层，也可将 GDSII 或 OASIS 的局部窗口读成布尔数组或 PNG。调用方负责灰度转换与阈值。安装 `layouttk[numpy]` 可交换掩膜。安装 `layouttk[image]` 另带 Pillow，可写 PNG。示例需 layouttk 0.2.0 或更高版本。

## 直接读取 PNG 或 JPEG

图片和短句分开传入。生成操作无需安装 Python 可选图像依赖。下面从内置 Skill 解出[示例 JPEG](https://github.com/zwh42/layouttk/blob/main/.agents/skills/layouttk/assets/mona-lisa/mona-lisa.jpg) 到临时目录。使用自己的图片时，将路径传给 `image` 即可。

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from layouttk import generation, skill

spec = "在 67/20 层生成 2 列 1 行图片阵列，像素 10 nm，灰度阈值 128，保留亮部，周期 3.5 微米"
with TemporaryDirectory() as folder:
    sample = Path(skill.install(folder)["directory"]) / "assets/mona-lisa/mona-lisa.jpg"
    layout, preview = generation.generate(spec, image=sample)
assert preview["image"]["filled_pixels"] == 29_714
assert preview["image"]["rectangles"] == 2_667
assert preview["audit"]["layers"][0]["placed_polygons"] == 5_334
```

传入一张静态 PNG 或 JPEG，按存储顺序读像素，不做 EXIF 旋转。第 0 行在上方，局部原点是含空白边缘的完整图片左下角，每个像素占边长为 `pixel_size` DBU 的正方形。上例第一份图片的完整窗口是 `((0, 0), (3300, 4920))`，每像素 10 DBU。读回比对时使用该窗口，材料边界可能更小。

通道为解码后的 8 位 `red`、`green`、`blue`、`alpha` 或 `luma`。灰度取 `(299*R + 587*G + 114*B + 500) // 1000`。颜色和灰度通道忽略全透明像素，其余像素不与背景混色。选择 alpha 时原图必须带透明通道。阈值范围 0 到 255，亮部 `light` 取大于等于阈值的像素，暗部 `dark` 取低于阈值的像素。短句可以直接写“灰度值 ≥ 128”“红色通道 > 127”“蓝色通道 < 64”或“透明度 ≤ 63”。等效阈值与明暗方向见 `preview["image"]`。相邻行中起止位置相同的水平连续段合并为矩形，结果为空时报错。原文件至多 32 MiB，单边至多 65,536 像素，总计至多 16,777,216 像素，重复放置前至多 262,144 个合并矩形。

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
