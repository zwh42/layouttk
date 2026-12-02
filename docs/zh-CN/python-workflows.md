# Python 版图工作流

每个例子可在空目录里独立执行，设备传输一节接续前一节的 CPU 数组示例。各例默认使用 1 nm 的 DBU。层级放置和标签角度以度表示，面积以平方 DBU 表示。文件示例会在当前目录写入结果。安装和 API 约定见[快速入门](getting-started.md)与 [Python API](python-api.md)。

想先看 API 跑出的结果，可以从 [Python 真实版图示例](python-visual-workflows.rst)入手。页面用公开 CMOS、SiGe BiCMOS 和硅光版图逐项展示操作，并配有 KLayout 截图。

## 生成参数化接触孔单元

用尺寸构造单元名，相同参数复用定义。金属在切孔四周各外扩 100 DBU。一个规则阵列描述六次放置，并将切孔宽度保存为 OASIS 单元属性。

```python
from layouttk import Layer, Layout, Property, Region

cut = Layer(5, 0)
metal = Layer(6, 0)


def contact(layout, width, enclosure):
    if width <= 0 or enclosure < 0:
        raise ValueError("invalid contact dimensions")
    name = f"CONTACT_{width}_{enclosure}"
    if name in layout.cell_names:
        return layout.cell(name)
    cell = layout.add_cell(name)
    cell.add_region(Region.box((0, 0), (width, width)), layer=cut)
    cell.add_region(Region.box((-enclosure, -enclosure),
                               (width + enclosure, width + enclosure)), layer=metal)
    cell.set_properties([Property.named("CUT_WIDTH_DBU", width)])
    return cell


layout = Layout("CONTACT_TEST", dbu_nm=1)
top = layout.add_cell("TOP")
tile = contact(layout, 200, 100)
top.add_reference(tile, (50, 80), columns=3, rows=2,
                  column_step=(700, 0), row_step=(0, 800))
assert contact(layout, 200, 100).name == tile.name
layout.write("contacts.oas")

restored = Layout.read("contacts.oas")
assert restored.cell(tile.name).get_properties() == [Property.named("CUT_WIDTH_DBU", 200)]
assert restored.cell("TOP").region(cut).area == 6 * 200**2
placement, = restored.cell("TOP").elements()
assert (placement["array"]["columns"], placement["array"]["rows"]) == (3, 2)
```

## 组装带对准标记的层级掩模

将圆环器件和十字对准标记定义为可复用单元。普通阵列模板会计入器件的局部负坐标，并用一个规则引用数组存储六个器件实例。两行游标采用不同节距和图层对。分别读回两种文件，检查依赖关系、边界、面积和中心孔。参见 [gdsCAD 工作流映射](python-api.md)。

```python
from layouttk import Layer, Layout, hierarchy, shapes, templates

device, lower, upper = Layer(7, 1), Layer(10), Layer(11)
layout = Layout("MASK", dbu_nm=1)
top = layout.add_cell("TOP")
die = layout.add_cell("DIE")
ring = shapes.disk((0, 0), 100, inner_radius=45, vertices=64)
die.add_region(ring, layer=device)

assert templates.add_block(top, die, ((0, 0), (840, 560)),
                           gap=(100, 100), margin=20) == 6
marks = layout.add_cell("ALIGN")
marks.add_region(templates.alignment_mark((80, 80), width=16), layer=lower)
top.add_reference(marks, (50, -100))
top.add_reference(marks, (770, -100))
templates.vernier((8, 40), pitches=(20, 22), layers=(lower, upper),
                  gap=8).translate(410, -100).add_to(layout, top.name)

for extension in ("gds", "oas"):
    path = f"mask.{extension}"
    layout.write(path)
    restored = Layout.read(path, top="TOP")
    assert set(hierarchy.dependencies(restored, "TOP")) == {"DIE", "ALIGN"}
    mask = restored.cell("TOP").region(device)
    assert mask.area == 6 * ring.area
    assert mask.bounds == ((20, 20), (820, 520))
    assert not mask.contains((120, 120))
```

## 镜像并旋转光子锥形器件

在两端写入表示端口方向的 GDSII TEXT。读回后检查镜像与旋转共同作用下的端口坐标、朝向和器件面积。生成的 HTML 可以离线查看。

```python
from layouttk import Layer, Layout, hierarchy, write_viewer

core = Layer(1, 0)
ports = Layer(66, 0)
layout = Layout("PHOTONICS", dbu_nm=1)
taper = layout.add_cell("TAPER")
taper.add_polygon([(0, -225), (10_000, -450), (10_000, 450), (0, 225)], layer=core)
layout.add_text(taper.name, ports, (0, 0), "IN", angle_deg=180)
layout.add_text(taper.name, ports, (10_000, 0), "OUT")
top = layout.add_cell("CHIP")
top.add_reference(taper, (3000, 2000), angle_deg=90, reflect_x=True)
layout.write("taper.gds")

device = Layout.read("taper.gds")
labels = hierarchy.labels(device, "CHIP", layer=ports)
pins = {e["text"]: (e["origin"], round(e["style"]["angle_deg"]) % 360)
        for e in labels}
assert pins == {"IN": ((3000, 2000), 270), "OUT": ((3000, 12_000), 90)}
assert device.cell("CHIP").region(core).area == 6_750_000
write_viewer(device, "taper.html", cell="CHIP", label_size=200)
```

## 提取一个图层并保留单元层级

按 `67/20` 选择图形并保留 `CHIP` 的引用依赖。被筛去全部图形的 `MARKS` 定义仍然保留。

```python
from layouttk import Layer, Layout, Region

metal = Layer(67, 20)
annotation = Layer(99, 7)
source = Layout("SOURCE", dbu_nm=1)
wire = source.add_cell("WIRE")
wire.add_region(Region.box((0, 0), (1000, 120)), layer=metal)
marks = source.add_cell("MARKS")
source.add_text(marks.name, annotation, (10, 15), "ALIGN")
chip = source.add_cell("CHIP")
chip.add_reference(wire, (100, 200))
chip.add_reference(marks, (0, 0))
source.add_cell("UNRELATED")
source.write("source.oas")

selected = Layout.read("source.oas", top="CHIP", layers=[metal])
selected.check_write("gds")
selected.write("metal.gds")
export = Layout.read("metal.gds")
assert set(export.cell_names) == {"CHIP", "WIRE", "MARKS"}
assert export.cell("MARKS").elements() == []
assert {e["target"] for e in export.cell("CHIP").elements()} == {"WIRE", "MARKS"}
expected = Region.box((100, 200), (1100, 320))
assert not (export.cell("CHIP").region(metal) ^ expected)
```

## 用 KLayout 对放置几何做异或验证

安装 `klayout`。两个重叠实例合计覆盖 35,000 平方 DBU。减去窗口后应剩余 29,000 平方 DBU。用 KLayout 递归读取并检查边界。

```python
import klayout.db as kdb
from layouttk import Layer, Layout, Region

metal, trimmed = Layer(7, 0), Layer(8, 0)
layout = Layout("REGION_TEST", dbu_nm=1)
leaf = layout.add_cell("RECT")
leaf.add_region(Region.box((0, 0), (200, 100)), layer=metal)
top = layout.add_cell("TOP")
top.add_reference(leaf, columns=2, column_step=(150, 0))
material = top.region(metal)
remaining = material - Region.box((125, 20), (225, 80))
assert (material.area, remaining.area) == (35_000, 29_000)
top.add_region(remaining, layer=trimmed)
layout.write("trimmed.gds")

other = kdb.Layout()
other.read("trimmed.gds")
assert abs(other.dbu - 0.001) < 1e-12  # KLayout's DBU is expressed in µm.
other_top = other.cell("TOP")
placed = kdb.Region(other_top.begin_shapes_rec(other.layer(*metal))).merged()
actual = kdb.Region(other_top.begin_shapes_rec(other.layer(*trimmed))).merged()
expected = placed - kdb.Region(kdb.Box(125, 20, 225, 80))
assert (placed.area(), actual.area()) == (35_000, 29_000)
assert (actual ^ expected).is_empty()
```

## 在 NumPy 与 PyTorch 之间传递多边形

安装 `layouttk[torch]`。两个连续的 CPU `int64` 缓冲区分别保存顶点和轮廓起始索引。数组与张量可以共享，插入 Rust 版图后拥有独立坐标。

```python
import numpy as np
import torch
from layouttk import Layer, Layout, PolygonBatch

vertices = np.array([(0, 0), (80, 0), (80, 40), (0, 40),
                     (100, 0), (140, 0), (110, 30)], dtype=np.int64)
indptr = np.array([0, 4, 7], dtype=np.int64)
batch = PolygonBatch.from_numpy(vertices, indptr)
points, starts = batch.to_torch()
assert points.device.type == "cpu" and points.dtype == torch.int64
points[starts[1]:starts[2]] += torch.tensor([10, -5])
assert vertices[4].tolist() == [110, -5]

layout = Layout(dbu_nm=1)
top = layout.add_cell("TOP")
layer = Layer(7, 3)
PolygonBatch.from_torch(points, starts).add_to(layout, top.name, layer)
points[4, 0] += 20
stored = PolygonBatch.from_layout(layout, top.name, layer)
coords, bounds = stored.to_numpy()
assert coords[4].tolist() == [110, -5]
assert bounds.tolist() == [0, 4, 7]
assert not np.shares_memory(coords, vertices)
```

## 显式在计算设备与 CPU 之间传递数组

下面代码接续上节的 `batch`。可用设备的 `int64` 支持取决于 PyTorch 后端。

```python
device = "cuda" if torch.cuda.is_available() else "mps"
if torch.cuda.is_available() or torch.backends.mps.is_available():
    points, starts = batch.to_torch(device=device, copy=True)
    points[:, 0] += 50
    translated = PolygonBatch.from_torch(points, starts, copy=True)
    assert np.array_equal(translated.vertices[:, 0], batch.vertices[:, 0] + 50)
```

## 保留不规则重复和属性

两组附加偏移与基准位置一起生成三个实例。命名属性属于父单元的放置记录，GDS 数值属性属于子单元的焊盘图形。

```python
from layouttk import Layer, Layout, Property, Region

cut = Layer(5, 0)
mask = Layout(dbu_nm=1)
pad = mask.add_cell("PAD")
pad.add_region(Region.box((0, 0), (10, 10)), layer=cut)
pad.set_properties([Property.gds(7, b"via")], element=0)
top = mask.add_cell("TOP")
top.add_reference(pad, (100, 200))
offsets = [(-30, 15), (80, 40)]
mask.set_repetition("TOP", 0, offsets)
top.set_properties([Property.named("PROCESS", 3, 2.5)], element=0)

loaded = Layout.from_bytes(mask.to_bytes("oas"))
record, = loaded.cell("TOP").elements()
assert record["array"]["offsets"] == offsets
assert loaded.cell("TOP").get_properties(element=0) == [Property.named("PROCESS", 3, 2.5)]
assert loaded.cell("PAD").get_properties(element=0) == [Property.gds(7, b"via")]
assert loaded.cell("TOP").region(cut).area == 300
```

## 诊断奇数 DBU 的路径宽度

在 1 nm 网格中，3 nm 路径需要 1.5 DBU 的 OASIS 半宽。写出时将网格加细两倍，物理宽度保持 3 nm。

```python
from math import isclose
from layouttk import Layout

mask = Layout(dbu_nm=1)
mask.add_cell("TOP")
mask.add_path("TOP", (7, 11), [(-5, 7), (9, 7)], 3)
errors = [d for d in mask.diagnostics("oas") if d["severity"] == "error"]
assert any(d["field"] == "path.width" and d["cell"] == "TOP" for d in errors)

mask.write("routed.oas", regrid_factor=2)
other = Layout.read("routed.oas")
path, = other.cell("TOP").elements()
assert path["width"] == 6
assert isclose(path["width"] * other.dbu_meters, 3e-9)
assert mask.cell("TOP").elements()[0]["width"] == 3
```

## 绘制双轨路径并裁剪测量窗口

为每条轨道指定图层和宽度。窗口查询返回完整的相交轮廓，窗口裁剪只返回框内材料。

```python
from layouttk import FlexPath, Layer, Layout, Region, analysis

mask = Layout(dbu_nm=1)
top = mask.add_cell("ROUTE")
route = FlexPath([(0, 0), (300, 0), (300, 300)], [40, 80], [-50, 80],
                 joins="miter", layer=[1, 7], datatype=[2, 3])
route.add_to(mask, top.name)
metal = Layer(1, 2)
assert top.region(metal).area == 28_000
window = ((50, -70), (150, -30))
hits = analysis.query_window(mask, top.name, window, layers=[metal])
assert len(hits) == 1
clipped, = analysis.clip_windows(mask, top.name, [window], layers=[metal])
assert not (clipped[metal] ^ Region.box(*window))
assert clipped[metal].area == 4_000
```

## 在相同物理网格上读取 gdspy 文件

安装 gdspy 1.6.13 和 gdstk。gdspy 用微米坐标写入带属性的矩形，layouttk 以 1 nm 的 DBU 读回。最后由 gdstk 独立核对物理面积与属性。

```python
from math import isclose
import gdspy
import gdstk
from layouttk import Layer, Layout, Property

legacy = gdspy.GdsLibrary(unit=1e-6, precision=1e-9)
cell = legacy.new_cell("LEGACY_PAD", overwrite_duplicate=True)
pad = gdspy.Rectangle((0, 0), (2, 1), layer=4, datatype=1)
pad.properties[7] = "padA"
cell.add(pad)
legacy.write_gds("legacy.gds")

mask = Layout.read("legacy.gds")
assert isclose(mask.dbu_meters, 1e-9)
pad_cell = mask.cell("LEGACY_PAD")
assert pad_cell.region(Layer(4, 1)).area == 2_000_000
assert pad_cell.get_properties(element=0) == [Property.gds(7, b"padA")]
mask.write("exchanged.gds")
foreign = gdstk.read_gds("exchanged.gds", unit=1e-6)
shape, = foreign["LEGACY_PAD"].polygons
assert isclose(shape.area(), 2.0)
assert shape.get_gds_property(7).rstrip("\0") == "padA"
```

gdstk 对文本形式的 GDSII 属性可能返回尾部 NUL，最后一例在比较前去掉该字符。
