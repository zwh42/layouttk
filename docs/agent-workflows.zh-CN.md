# 面向 coding agent 与 Python 工作流的版图工具

layouttk 的核心交付是可从终端和 Python 完成的 GDSII/OASIS 工作流。gdspy 与 gdstk 的主仓库已归档，它们仍可作为迁移和回归参照。KLayout 提供独立的 `klayout.db` API，也适合继续用于文件读回与分层 XOR 对照。layouttk 自身的运行入口无需 GUI。[gdspy](https://github.com/heitzmann/gdspy) · [gdstk](https://github.com/heitzmann/gdstk) · [KLayout Python 文档](https://www.klayout.de/doc/programming/python.html)

## 现有实现能覆盖什么

| 工作流 | 已有能力 | 差距与影响 |
| --- | --- | --- |
| Python 生成及编辑 | `Layout`、`Cell`、`Region`、路径构建、层级编辑、属性、读写和重网格。PyO3 将文件操作转给 Rust 内核。 | 常用流程已经成立。两种格式各有可表示范围，交付前需要 `diagnostics()` 或实际读回。 |
| 按层和根提取 | CLI 和 Python 都能筛层，保留实例与引用的定义。OASIS 筛层仍解析模态、前向名称绑定和压缩块。 | 能降低保留内存。根单元选择发生在读完之后，局部窗口查询使用已解码模型，大文件的根或空间索引可另行评估。 |
| Python 数组集成 | `PolygonBatch.from_layout()` 读单元内局部存储的普通多边形，`add_to()` 将数组复制进 Rust。NumPy 和 CPU PyTorch 可共享兼容缓冲区，设备传输显式复制。 | 本轮加入 `from_region()`，可直接将放置材料或裁剪结果导出，带孔区域分解成独立填充多边形。几何类型、标签、属性和引用关系由 `Layout` 持有。 |
| 图像与版图互换 | `PolygonBatch` 的输入是多边形顶点和索引。现有 SVG/HTML 输出是矢量绘图。 | 本轮加入 `raster.add_mask()`、`raster.to_mask()` 和 `raster.write_png()`。二维位图用像素大小和原点定位，窗口输出按像素中心采样。灰度与阈值处理交给调用方。 |
| 无 GUI 的 CLI | `inspect` 写 JSON，`extract`、`convert` 原子写文件，`check --json` 给出转换诊断。 | 本轮加入 `create`，基础几何和层级可以仅用 CLI 构建。几何 XOR、窗口裁剪、复杂路径和属性编辑仍通过 Python 完成。`inspect` 和 `check` 当前各有结果形状，文件命令的错误多为 stderr 文本。 |
| Agent 集成 | CLI 可直接从 shell 调用，Python 有类型提示和可执行示例。 | 本轮加入仓库 skill。MCP 工具发现、输入 schema、结构化错误和端到端协议测试还有待实现。PyPI wheel 和 Cargo CLI 目前分别安装。 |

大文件筛层的性能主张以[仓库基准](en/benchmarks.md)的具体输入和输出为限。OASIS 的保留数据预算不等于进程 RSS 上限。将 `layouttk` 包装成 agent 工具时，返回摘要、诊断和输出文件路径即可，大块二进制版图与数组通过文件或 Python 缓冲区交接。

## 开发顺序与验收

1. **基础生成与数组往返，当前变更。** 为 CLI 增加版本化 JSON 输入，沿用 Rust 目标编码器和失败时保留原文件的行为。验证两种格式的分层几何和引用。为 Python 补上放置几何与顶点数组、版图窗口与像素掩膜两条工作流。分别以含孔区域的几何相等和同网格逐像素相等验收。提供仓库 skill 指向这些入口。
2. **稳定用于自动化的调用契约。** 为 CLI 定义按命令可验证的成功与错误结果，保留已有 `inspect` 和 `check --json` 调用。优先补脚本常用的放置几何摘要、分层比较及裁剪交付。比较结果保留几何、定义和属性各自的判定，验证大结果只返回摘要和文件路径。在同一测试中覆盖异常输入、单位不兼容、资源限制和目标文件保留。
3. **可选的本地 MCP 入口。** 首先暴露 `inspect`、`check`、`extract`、`convert`、`create`，直接复用已验证的操作。定义本地路径、覆盖语义和预算，返回机器可读的摘要与错误。用真实 MCP 客户端验证工具发现、生成、检查、抽取以及失败路径。MCP 依赖独立于基础 Python 安装。
4. **以实际工作量扩展能力。** 用真实版图评估按根或窗口访问、嵌套大数组，以及 CLI 大数据交换的需求。性能验证记录输入、保留对象、峰值内存与独立读回结果。按同样方式评估格式和几何特性的扩展。

## 从 JSON 生成版图

`create` 自 0.1.2 起可用。安装 CLI 用 `cargo install layouttk --locked`，也可从源码目录运行 `cargo run --locked -- create ...`。

```json
{
  "version": 1,
  "name": "MASK",
  "dbu_meters": 1e-9,
  "cells": [
    {"name": "TOP", "elements": [
      {"kind": "reference", "target": "CONTACT", "origin": [300, -100]}
    ]},
    {"name": "CONTACT", "elements": [
      {"kind": "rectangle", "layer": [67, 20], "corner1": [0, 0], "corner2": [100, 40]}
    ]}
  ]
}
```

```sh
layouttk create mask.json mask.gds
layouttk create - mask.oas < mask.json
layouttk inspect mask.oas
layouttk extract mask.oas metal.gds --top TOP --layer 67/20
layouttk check metal.gds --to oas --json
```

`version`、`name`、`dbu_meters`、`cells` 必填。单元的 `name` 必填，`elements` 默认空数组。引用可指向同一个请求中稍后定义的单元。所有坐标为 `[x, y]` 整数 DBU，`layer` 为 `[layer, datatype]`，文本使用 `texttype` 作为第二项。各元素除 `kind` 外接受以下字段。

| `kind` | 必填 | 可选 |
| --- | --- | --- |
| `rectangle` | `layer`、`corner1`、`corner2` | |
| `polygon` | `layer`、`points`，闭合边隐含 | |
| `path` | `layer`、`points`、`width`，平齐端点 | |
| `circle` | `layer`、`center`、`radius`，写入 OASIS | |
| `text` | `layer`、`origin`、`text` | |
| `reference` | `target`、`origin` | `angle_deg` 默认 `0`，`reflect_x` 默认 `false`，`magnification` 默认 `1`，可提供 `array` |

`array` 包含 `columns`、`rows`、`column_step`、`row_step`。两个步距都以父单元坐标表达。输出后缀选择格式。`name` 用作 GDSII 库名，OASIS 读回时使用 `LIBRARY`。奇数 DBU 的路径宽度写入 OASIS 时可显式指定 `--regrid-factor 2` 以保持物理尺寸。未知字段、错误的引用、目标格式约束或非法几何会让命令失败。复杂路径、文本样式、属性及更多重复类型可由 Python API 构建。

## 放置几何与 NumPy 往返

```python
import numpy as np
from layouttk import Layer, Layout, PolygonBatch

metal = Layer(67, 20)
source = Layout.read("mask.oas", layers=[metal], top="TOP")
region = source.cell("TOP").region(metal)
vertices, indptr = PolygonBatch.from_region(region).to_numpy()

result = Layout("SHIFTED", dbu_meters=source.dbu_meters)
result.add_cell("TOP")
shifted = vertices + np.array([10, 0], dtype=np.int64)
PolygonBatch.from_numpy(shifted, indptr).add_to(result, "TOP", metal)
result.write("shifted.oas")
assert Layout.read("shifted.oas").cell("TOP").region(metal).area == region.area
```

如果需要单元定义中直接存储的多边形，用 `PolygonBatch.from_layout(source, cell_name, metal)`，其结果保留局部坐标、顶点顺序和绕向。如果只处理放置几何的窗口，用 `analysis.clip_windows()` 获得 `Region` 后打包。`from_region` 导出的是填充材料快照，重叠形状按区域求并，孔洞通过多边形分解保留。写回会插入新的独立边界，匹配原始单元、实例和属性的编辑应对 `Layout` 进行。数组坐标运算应保证结果在 `int64` 范围内。

## 从二值图像生成 OASIS，再导出窗口

用 `python -m pip install 'layouttk[image]>=0.1.2'` 安装。以下示例可使用《蒙娜丽莎》的 330 × 492 像素缩略图，将下载的 JPEG 保存为 `mona-lisa.jpg`。[Wikimedia Commons 图像来源](https://commons.wikimedia.org/wiki/File:Mona_Lisa,_by_Leonardo_da_Vinci,_from_C2RMF_retouched.jpg)

```python
import numpy as np
from PIL import Image
from layouttk import Layer, Layout, raster

with Image.open("mona-lisa.jpg") as image:
    gray = np.asarray(image.convert("L"))
mask = gray < 128
height, width = mask.shape
layer = Layer(67, 20)
pitch = 10  # 10 DBU, or 10 nm on this grid

layout = Layout("MONA_LISA", dbu_meters=1e-9)
layout.add_cell("TOP")
raster.add_mask(layout, "TOP", layer, mask, pixel_size=pitch)
layout.write("mona-lisa.oas")

restored = Layout.read("mona-lisa.oas", layers=[layer], top="TOP")
full_window = ((0, 0), (width * pitch, height * pitch))
pixels = raster.to_mask(restored, "TOP", layer, full_window, pixel_size=pitch)
np.testing.assert_array_equal(pixels, mask)

row0, row1, col0, col1 = 80, 320, 45, 280
window = ((col0 * pitch, (height - row1) * pitch),
          (col1 * pitch, (height - row0) * pitch))
cropped = raster.to_mask(restored, "TOP", layer, window, pixel_size=pitch)
np.testing.assert_array_equal(cropped, mask[row0:row1, col0:col1])
raster.write_png(restored, "TOP", layer, window, "mona-lisa-roi.png", pixel_size=pitch)
```

`add_mask` 接受二维布尔数组或整数数组，非零表示填充。相邻的填充像素可合并为矩形。`origin` 是图像外框在单元局部坐标中的左下角，数组第 0 行对应图像顶部。`to_mask` 的窗口在根单元坐标中给出，宽和高都要是 `pixel_size` 的整数倍。栅格化采用半开扫描线规则对像素中心采样，边界沿扫描行取左闭右开，文本标签不产生像素。输出 PNG 的填充为白色，背景为黑色。版图比例由 `dbu_meters × pixel_size` 给出，可在报告中用它标注比例尺。
