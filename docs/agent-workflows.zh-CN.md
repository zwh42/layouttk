# 面向 coding agent 与 Python 工作流的版图工具

本页的 CLI 和 Python 示例可在 0.12.0 上运行，无需图形界面。迁移脚本时可参考[工具互操作](zh-CN/interoperability.md)，用 KLayout 的 `klayout.db` 独立读回并逐层核对。

**0.12.0** 可从 GitHub Releases 单独下载[桌面编辑器](zh-CN/desktop.rst)。从 PyPI 安装 Python 包后，可以[生成测试图形](zh-CN/test-patterns.rst)、[按端口连接光子器件](zh-CN/photonics-design.rst)和[核对交付清单](zh-CN/handoff.rst)。交付清单记录外部检查结果，工艺签核仍需由外部完成。后续目标和验收条件见[产品路线图](zh-CN/roadmap.md)。

## 从自然语言或图片开始

先查 `layouttk describe --json generate` 或 MCP 工具列表。可以说“在 7/0 层生成 3 列 2 行矩形阵列，尺寸 80×40 nm，周期 200×120 nm”。Agent 用 `layout_generate` 预演，核对一条引用、6 个实例及 480 × 160 nm 外框。需要写新文件时，启用输出目录后用 `layout_generate_export` 携带预演摘要。也可以直接用 `layouttk generate --prompt`，文件名另用 `-o` 传入。

[双层焊盘和图片阵列](../.agents/skills/layouttk/references/generation.zh-CN.md)展示如何把复合图案只存一份再放置。图片需要给定比例、通道、阈值、明暗方向和目标层。Python 和 `layouttk-flow` 用相同的输入和校验规则，详见[接入指南](zh-CN/agents.md)。

## 在 0.12.0 上审图与编辑

[MCP 和 Skill 接入指南](zh-CN/agents.md)覆盖只读扩展和独立服务配置。先用 `layout_scan` 统计存储记录，再用 `layout_svg` 预演所选层，检查两次 `input_sha256`。可通过 `layouttk-skill check .agents/skills` 核对安装内容。

[分光器与反相器实例](zh-CN/layout-exchange.md)可在仓库根目录复现。使用配套的二进制、wheel 与桌面引擎。

| 任务 | CLI 或 Python | Flow 或 MCP |
| --- | --- | --- |
| 确认图层名称和颜色 | `layouttk view layers`、`write_layer_view`。核对 .lyp 中匹配及缺失的图层。 | `layers`、`layout_layers` |
| 查看一个矩形窗口 | `layouttk view svg … --window=…`、`write_svg_clip`。多窗口可以复用当前快照 `SvgClipIndex`。 | `svg` 的 `window`、`layout_svg` 的 `svg_window` 都用两个有序 DBU 角点。 |
| 定位验证问题 | `layouttk query markers … --lyrdb …`、`review_markers`。核对顶层与所属单元、未定位项和报告版本。 | `markers`、`layout_markers`。按 `next_offset` 翻页。 |
| 查看将要改动的顶点 | `layouttk query polygon`、`layout.polygon_info`。保留图层和精确局部点序。 | `polygon`、`layout_polygon`。核对所有重复和放置。 |
| 判断能否交付 | `layouttk edit`、`check`、`convert`。Python 可以在内存中编辑定义或文字，转换时创建副本。 | `convert`、`layout_check`。二选一传 `polygon_edit` 或 `label_edit`，导出前核对 `shared_polygon`、`expansion` 和 `text_changes`。 |

只改一处时，先用 `layouttk query select` 或 `layout_query` 在顶层定位，取 `records` 中对应的 `path`。`layouttk edit` 用 `op="edit_polygon_at"`，传入 `change` 和 `occurrence`。Flow 的 `convert`、MCP 的 `layout_check` 与 `layout_export` 使用 `polygon_edit` 和相同的 `occurrence`，不可同时设 `confirm_shared=true`。检查 `instance` 中的新单元和拆分组数，重新查询再改下一处。

上表五个 Flow 操作各自单独运行。每步使用新输出路径。将 `sha256` 固定为计划阶段的输入摘要。MCP 的 `layout_export` 仅在启用的输出根目录中新建文件。提供 `input_sha256` 和相同选项，应用图层表时需传 `lyp_sha256`。核对影响范围后才可明确设置 `confirm_shared=true`。翻页查看 .lyrdb 时固定 `lyrdb_sha256`，并对照版图输入摘要。摘要能识别调用之间的变化，仍要单独确认外部报告来自这份版图。

用 `python examples/public_layouts/polygon_edit.py vertex --mcp` 在新目录执行一次真实 stdio 会话，需预装当前源码的 `.[drc,mcp]`。核对 `vertex/review.json` 中 `python` 和 `mcp` 的 SHA-256、22 个层对、8 个文字及 5,000 DBU² 异或面积。示例使用公开文件。生产数据应留在授权目录，避免将路径、原始文字和版图上传到外部服务。

## 现有实现能覆盖什么

| 工作流 | 已有能力 | 差距与影响 |
| --- | --- | --- |
| Python 生成及编辑 | `Layout`、`Cell`、`Region`、路径构建、层级编辑、属性、读写和重网格。PyO3 将文件操作转给 Rust 内核。 | 常用流程已经成立。两种格式各有可表示范围，交付前需要 `diagnostics()` 或实际读回。 |
| 按层、根和窗口提取 | 解码时筛层，读完后保留所选根及其依赖。`clip` 和 `Layout.clip_file()` 两遍扫描文件，可保留完整落在窗内的子单元和紧凑子阵列。 | 需要保留文字和属性时先查[裁片语义](zh-CN/command-line.md)，按需选用保留源记录的 `extract`。 |
| Python 数组集成 | `PolygonBatch.from_layout()` 读单元内局部存储的普通多边形，`from_region()` 导出填充材料，`add_to()` 将数组复制进 Rust。 | NumPy 和 CPU PyTorch 可共享兼容缓冲区，设备传输显式复制。标签、属性和引用关系由 `Layout` 持有。 |
| 图像与版图互换 | `raster.add_mask()`、`raster.to_mask()` 和 `raster.write_png()` 支持二值数组与窗口图像。 | 图像第 0 行在上方，按像素中心采样。灰度化与阈值由调用方决定。 |
| CLI 自动化 | `create`、`edit`、`boolean`、`verify`、`clip` 等命令支持 `--format json` 和 JSONL `batch`。 | `verify` 需要兼容的物理网格。区分 `different`（发现差异）与 `error`（比较未完成）。 |
| Agent 集成 | 本地 MCP 通过 `layout_metadata` 查询 DBU（nm）、顶层单元、图层编号和内嵌名称。另有格式预检 `layout_check` 和版图比较 `layout_verify`。 | [MCP 服务](zh-CN/command-line.md)默认只读，0.12.0 可显式启用[新文件导出](zh-CN/engineering.md)。开发版还可用 `layout_clip` 预演，核对指纹后用 `layout_export` 导出裁片。重复窗口可用本地 `clip --index` 或 Python `ClipIndex`。 |

大文件筛层的性能主张以[仓库基准](en/benchmarks.md)的具体输入和输出为限。OASIS 的保留数据预算不等于进程 RSS 上限。将 `layouttk` 包装成 agent 工具时，返回摘要、诊断和输出文件路径即可，大块二进制版图与数组通过文件或 Python 缓冲区交接。

## 如何核验自动化结果

1. 用 `inventory --summary` 或 MCP `layout_metadata` 确认 DBU、根和层。需要依赖与重复记录时读取完整 `inventory`。0.12.0 用 `query audit INPUT --cell TOP --format json` 或 MCP `layout_audit` 统计实际放置次数。检查指定层或网格时还要读取 `passes`。
2. 转换前读 `check --json` 的 `can_write` 和 `diagnostics`。使用统一的 `--format json` 时，这两个字段位于 `report`。
3. 写出后读回目标。按相同的根、层和网格比较，分别检查 `geometry_equal` 与 `stored_equal`。只选图形层会遗漏其他层上的文字变化。
4. 用独立读器核对预期尺寸与层级。对数组和图像另测孔洞及同网格的裁剪窗口。参见[批处理示例](../.agents/skills/layouttk/references/automation.md)和[真实版图回归](../tests/test_public_layouts.py)。

## 复验线宽与间距矩阵

下面的 0.5.1 最小样例覆盖条纹、编号和两种故意引入的差异。在空目录中运行，Python 环境需要 `layouttk` 和用于独立读回的 `klayout`。要同时生成对准标记、双层游标和参数清单，可运行 0.12.0 的[完整样例](zh-CN/test-patterns.rst)。

```python
import klayout.db as kdb
from layouttk import Layer, Layout, Region


def matrix(variant):
    layout = Layout("LINES", dbu_nm=1)
    top = layout.add_cell("TOP")
    for i, width in enumerate((80, 100, 120)):
        for j, gap in enumerate((100, 150, 200)):
            name = f"W{width}_S{gap}"
            group = layout.add_cell(name)
            middle = (i, j) == (1, 1)
            for k in range(10):
                x = k * (width + gap)
                if middle and variant == "shift" and k == 2:
                    x += 1
                line = Region.box((x, 0), (x + width, 10_000))
                group.add_region(line, layer=Layer(1, 0))
            label = "CHANGED" if middle and variant == "text" else name
            layout.add_text(name, Layer(10, 0), (0, 12_000), label)
            top.add_reference(group, (i * 10_000, j * 20_000))
    return layout


for variant in ("original", "text", "shift"):
    mask = matrix(variant)
    for suffix in ("gds", "oas"):
        mask.write(f"{variant}.{suffix}")


def read_lines(path):
    db = kdb.Layout()
    db.read(path)
    assert abs(db.dbu - 0.001) < 1e-12  # KLayout uses µm per DBU
    layer = db.find_layer(1, 0)
    assert db.cell("W100_S150").bbox_per_layer(layer).width() == 2350
    lines = kdb.Region(db.top_cell().begin_shapes_rec(layer)).flatten()
    assert lines.count() == 90 and lines.area() == 90_000_000
    return lines


for suffix in ("gds", "oas"):
    original = read_lines(f"original.{suffix}")
    assert (original ^ read_lines(f"text.{suffix}")).is_empty()
    assert (original ^ read_lines(f"shift.{suffix}")).area() == 20_000
```

在同一目录逐条运行以下命令。第一条预期返回 `equal`。后两条都应返回 `different` 并以 1 退出。改编号时 `W100_S150` 的 `texts` 为真，`geometry_equal` 仍为真。移动条纹时 `layer_differences` 包含 `1/0`，具体 XOR 面积由上面的 KLayout 代码核验。

```sh
layouttk verify original.gds original.oas --format json
layouttk verify original.gds text.gds --format json
layouttk verify original.oas shift.oas --format json
```

## 从 JSON 生成版图

将下列内容保存为 `mask.json`。安装 CLI 用 `cargo install --git https://github.com/zwh42/layouttk --tag v0.12.0 --locked layouttk`，也可从源码目录运行 `cargo run --locked -- create ...`。

```json
{
  "version": 1,
  "name": "MASK",
  "dbu_nm": 1,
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

`version`、`name`、`cells` 必填，网格间距必须在 `dbu_nm` 和 `dbu_meters` 中二选一。单元的 `name` 必填，`elements` 默认空数组。引用可指向同一个请求中稍后定义的单元。所有坐标为 `[x, y]` 整数 DBU，`layer` 为 `[layer, datatype]`，文本使用 `texttype` 作为第二项。各元素除 `kind` 外接受以下字段。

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

用 `python -m pip install --find-links https://github.com/zwh42/layouttk/releases/expanded_assets/v0.12.0 "layouttk[image]==0.12.0"` 安装。将实例包内的 330 × 492 像素《蒙娜丽莎》原图 `mona-lisa.jpg` 放到当前目录。下例在首页示例的基础上也核对并导出一个局部窗口。[原图与完整脚本](https://github.com/zwh42/layouttk/tree/main/.agents/skills/layouttk/assets/mona-lisa)

```python
import numpy as np
from PIL import Image
from layouttk import Layer, Layout, raster

with Image.open("mona-lisa.jpg") as image:
    gray = np.asarray(image.convert("L"))
mask = gray >= 128
height, width = mask.shape
layer = Layer(67, 20)
pitch = 10  # 10 DBU, or 10 nm on this grid

layout = Layout("MONA_LISA", dbu_nm=1)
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
