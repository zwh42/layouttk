# 与 gdspy、gdstk 和 KLayout 交换 GDSII 与 OASIS

现有 gdspy 和 gdstk 脚本可以通过版图文件接入 layouttk。迁移 Python 代码时，先核对用户单位、整数网格和层号，再区分单元定义中直接存储的图形与递归放置后的材料。

| 操作 | gdspy | gdstk | KLayout Python | layouttk |
| --- | --- | --- | --- | --- |
| 使用 1 nm 网格 | `GdsLibrary(unit=1e-6, precision=1e-9)` | `Library(unit=1e-6, precision=1e-9)` | `layout.dbu = 0.001` | `Layout(dbu_nm=1)` |
| 画 2 µm × 1 µm 矩形 | `Rectangle((0, 0), (2, 1), layer=7)` | `rectangle((0, 0), (2, 1), layer=7)` | `Box(0, 0, 2000, 1000)` | `Region.box((0, 0), (2000, 1000))` |
| 读取文件 | `GdsLibrary(infile=path)` | `read_gds(path)` 或 `read_oas(path)` | `layout.read(path)` | `Layout.read(path)` |
| 写入文件 | `lib.write_gds(path)` | `lib.write_gds(path)` 或 `lib.write_oas(path)` | `layout.write(path)` | `layout.write(path)` |

gdspy 和 gdstk 使用用户单位绘图。在表中的设置下，绘图坐标 2 对应 2000 DBU。KLayout 的 `Box` 用整数 DBU，`layout.dbu` 以 µm 表示一个 DBU；layouttk 的 `dbu_meters` 以 m 表示一个 DBU。layouttk 的 `Layer(7, 0)` 表示文件层号与 datatype，KLayout 通过 `layout.layer(7, 0)` 得到内部图层索引。[gdspy 参考](https://gdspy.readthedocs.io/en/stable/reference.html) · [gdstk 入门](https://heitzmann.github.io/gdstk/gettingstarted.html) · [KLayout 数据库 API](https://www.klayout.de/doc/programming/database_api.html)

## 迁移 gdspy 的 GDSII 脚本

用 gdspy 的 `write_gds()` 写出原版图，再用 `Layout.read()` 读入。通过 `dbu_meters` 查看文件携带的网格精度。迁移绘图代码时，用 `Polygon` 编辑多边形，用 `cell.add_reference()` 放置实例。原用户单位为 1 µm、DBU 为 1 nm 时，绘图坐标乘以 1,000 后再量化为整数 DBU。[gdspy 功能对照](https://github.com/zwh42/layouttk/blob/main/docs/gdspy-coverage.md)

(gallery-gdstk-exchange-example)=
## 从 gdstk 提取图层，用 KLayout 核对

在同一个 Python 环境安装 `layouttk`、`gdstk` 和 `klayout`，然后在空目录中运行。示例通过 gdstk 写入带子单元的 OASIS 文件，再用 layouttk 选择顶层和图层并输出 GDSII。最后由 KLayout 核对物理网格、单元放置以及选中图层的轮廓。

```python
import gdstk
import klayout.db as kdb
from layouttk import Layer, Layout

library = gdstk.Library(unit=1e-6, precision=1e-9)
pad = library.new_cell("PAD")
pad.add(gdstk.rectangle((0, 0), (2, 1), layer=7))
pad.add(gdstk.rectangle((0, 0), (1, 1), layer=8))
top = library.new_cell("TOP")
top.add(gdstk.Reference(pad, (3, 4)))
library.write_oas("input.oas")

selected = Layout.read("input.oas", top="TOP", layers=[Layer(7, 0)])
selected.check_write("gds")
selected.write("metal.gds")

verified = kdb.Layout()
verified.read("metal.gds")
assert abs(verified.dbu - 0.001) < 1e-12
assert set(verified.layer_infos()) == {kdb.LayerInfo(7, 0)}
root = verified.top_cell()
assert root.name == "TOP"
assert [inst.cell.name for inst in root.each_inst()] == ["PAD"]
placed = kdb.Region(root.begin_shapes_rec(verified.layer(7, 0)))
expected = kdb.Region(kdb.Box(3000, 4000, 5000, 5000))
assert (placed ^ expected).is_empty()
```

实际交付时还要分别核对文本、重复、单元依赖和属性。命名属性、原生圆和不规则重复等 OASIS 特性可能需要调整后才能写入 GDSII。先用 `layouttk check input.oas --to gds --json` 获取诊断。Python 中可以使用 `analysis.compare_layouts()`，在共同 DBU 上按层做几何异或，并查看独立的结构与元数据差异。

## 迁移 KLayout Python 和 Ruby 区域查询

在 layouttk 中用文件图层对 `Layer(7, 0)` 选层。KLayout 的 `begin_shapes_rec` 递归查询所得到的放置材料，若需要取并集，可用 `cell.region(Layer(7, 0))`。如果需要放置后的单个形状，则用 `hierarchy.polygons`。跨工具做几何异或时，先核对物理 DBU，再从同一个顶层单元取几何。[KLayout Python 和 Ruby API 对照](python-api.md)

[gdspy 功能对照](https://github.com/zwh42/layouttk/blob/main/docs/gdspy-coverage.md) · [命令行参考](command-line.md) · [Python 工作流](python-workflows.md)
