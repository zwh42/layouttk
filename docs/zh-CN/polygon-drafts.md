# 多边形草图与整数网格

`Polygon` 保存轮廓、图层和有序属性。构造 `PolygonSet` 时会复制传入的多边形。草图坐标和距离使用 DBU，可以保留分数坐标到插入版图时。

```python
from fractions import Fraction
from layouttk import Layer, Layout, Polygon, PolygonSet, Property

device = Polygon.rectangle(
    (Fraction(1, 8), 0), (20, 12),
    layer=Layer(4, 1), properties=[Property.gds(7, b"device")],
)
pair = PolygonSet([device, device.copy().translate(18, 0)])
pair.scale(1, Fraction(3, 2)).mirror((0, 0), (3, 4)).rotate(15)
layout = Layout(dbu_meters=1e-9)
layout.add_cell("TOP")
pair.add_to(layout, "TOP")
```

变换方法原地修改草图，返回自身供链式调用。需要保留原草图时先调用 `.copy()`。`.area` 与 `.area_by_layer()` 分别累计各个多边形的面积，重叠部分会重复计入。`.bounds` 给出量化前的包围盒。插入时顶点舍入到最近的整数 DBU，半格取偶。某个多边形量化后退化成线时，整批插入失败。

平移、分轴缩放、任意直线镜像和直角旋转可保持整数与 `Fraction` 精确。其他旋转使用双精度三角函数系数。对离原点很远的图形，可选用靠近图形的旋转中心。

## 偏置操作的临时网格

`draft.offset(distance, precision=q)` 将输入量化到间距为 `q` DBU 的工作网格，并在该网格上返回新草图。偏移距离和圆角采样容差仍用草图 DBU。若文件 DBU 为 1 nm，`precision=Fraction(1, 8)` 表示 0.125 nm 的工作格点。网格越细，工作坐标跨度越大，每一组的跨度最多为 2^41 个格点。写回 1 nm 的版图仍需按 1 nm 量化。

默认独立偏置各多边形。`join_first=True` 会先合并同层图形再偏置。合并图形的属性存在差异时，显式指定输出属性，例如通过 `properties=[]` 清除这些边界的属性。

底层 `boolean`、`slice` 和 `fracture` 把一个整数坐标步长当作一个工作单位。在更细网格上计算时，所有输入和切割位置都要使用同一个网格，再将结果转换到目标 DBU。`tolerance` 控制曲线近似。
