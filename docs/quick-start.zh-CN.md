# 第一次用 layouttk 处理版图

你只需要 Python 3.11 或更高版本。下面的脚本自己创建输入文件，运行后可以直接用 KLayout 打开输出。在空目录中执行 `python -m pip install layouttk`，然后将示例保存为 `first_mask.py`，运行 `python first_mask.py`。

```python
from layouttk import Layer, Layout, Region

layout = Layout("MASK", dbu_nm=1)
metal = Layer(7, 0)
pad = layout.add_cell("PAD")
pad.add_region(Region.box((0, 0), (1000, 500)), layer=metal)
layout.add_cell("TOP").add_reference(pad, (2000, 3000))

for filename in ("pad.gds", "pad.oas"):
    layout.write(filename)
    restored = Layout.read(filename)
    expected = Region.box((2000, 3000), (3000, 3500))
    assert not (restored.cell("TOP").region(metal) ^ expected)
```

打开 `pad.gds` 或 `pad.oas`，选择顶层 `TOP` 和层 `7/0`。你应该看到一个宽 1 µm、高 0.5 µm 的矩形，左下角在 (2, 3) µm。`PAD` 定义形状，`TOP` 存储一次放置。脚本最后验证对称差为空，同时核对形状和位置。

安装命令行工具 `cargo install layouttk --locked` 后，在同一目录查看、提取和转换刚生成的版图。

```sh
layouttk inventory pad.oas
layouttk extract pad.oas metal.oas --top TOP --layer 7/0
layouttk check metal.oas --to gds --json
layouttk convert metal.oas metal.gds
layouttk verify pad.gds metal.gds
layouttk clip pad.oas roi.oas --top TOP --layer 7/0 --window 2100,3100,2600,3400
```

## 从已有脚本迁移

| 你想做什么 | 在 layouttk 中怎么做 |
| --- | --- |
| 读现有文件，找到顶层与图层 | `chip = Layout.read("pad.gds")`，再查看 `chip.top_cells` 和 `chip.layers`。 |
| 只读某一层及某个顶层的依赖 | `chip = Layout.read("pad.oas", top="TOP", layers=[Layer(7, 0)])`。没有选中图形的子单元仍可能保留。 |
| 从 KLayout 转来，核对尺寸 | KLayout 的 `Layout.dbu` 单位是 µm，layouttk 的 `dbu_nm` 单位是 nm。1 nm 对应前者 0.001、后者 1。用 `Layer(7, 0)` 指定文件中的层号和用途号。 |
| 从 gdspy 转来，放置器件 | 当 gdspy 的 `unit=1e-6`、`precision=1e-9` 时，1 个用户单位对应这里的 1000 个整数 DBU。`top.add_reference(pad, (x, y))` 的位置也用 DBU。 |
| 对材料做布尔运算 | `a - b` 可挖去窗口，`a ^ b` 可比对两份区域。`cell.region(layer).area` 是合并后的净面积，单位为平方 DBU。 |
| 保留工艺属性和不规则阵列 | 用 `Property.named` 写 OASIS 属性，`Property.gds` 写可交换的数值属性。`set_repetition` 接受额外的偏移列表，基准位置隐含在记录中。 |
| 查找转换问题 | `chip.diagnostics("oas")` 返回涉及的单元、元素与字段。GDSII 奇数 DBU 全宽路径可以通过 `write("out.oas", regrid_factor=2)` 加细网格来保留物理宽度。 |
| 做数值分析 | 用 `PolygonBatch` 交换顶点数组和轮廓边界。插入布局会复制坐标，CPU 数组与张量之间可按约定共享缓冲区。 |

继续阅读[中文命令行参考](zh-CN/command-line.md)、[可运行的 Python 工作流](zh-CN/python-workflows.md)、[gdspy、gdstk 与 KLayout 互操作](zh-CN/interoperability.md)或 [Rust API](https://docs.rs/layouttk/latest/layouttk/)。
