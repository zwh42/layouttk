# Python API 参考

从 `layouttk` 导入公开类型和 `analysis`、`hierarchy`、`raster` 等模块。下文用 `layout` 指代 `Layout` 实例，`cell` 指代 `Cell` 句柄。坐标、宽度、阵列步距和窗口默认以整数 DBU 表示。支持分数坐标的绘图接口会明确说明。完整脚本见 [Python 工作流](python-workflows.md)。

各 API 的输入、输出和可见差异可在 [Python 真实版图示例](python-visual-workflows.rst)中对照。示例可运行，并用 KLayout 独立读回。

## 生成并读回 OASIS

在 layouttk 0.13.0 中调用 `generation.generate(spec, *, image=None, output=None, input_sha256=None, limit=1_000_000, oas_budget_bytes=536870912)`。返回值是根据 OASIS 字节重新解码的独立 `Layout` 和可转为 JSON 的报告。修改返回的版图不会改变报告或文件。

```python
from layouttk import generation

spec = "在 7/0 层生成 3 列 2 行矩形阵列，尺寸 80×40 nm，周期 200×120 nm"
layout, preview = generation.generate(spec)
assert preview["bounds"] == [[0, 0], [480, 160]]
assert preview["audit"]["layers"][0]["placed_shapes"] == 6
_, saved = generation.generate(
    preview["resolved_spec"], output="pads.oas", input_sha256=preview["input_sha256"]
)
assert saved["sha256"] == preview["sha256"]
```

用 `generation.example("pattern-array")` 获取可编辑的双层图案，或用 `generation.example("image-array")` 获取图片阵列。每次调用都从内置 Skill 返回独立的设计字典，无需解压到磁盘。

`spec` 可以是中英文短句或 version 1 设计字典。短句尺寸使用物理单位，默认网格为 1 nm。字典中的坐标和步距向量使用整数 DBU。设计含一个 `image` 元素时，另用 `image` 参数传入 PNG/JPEG 路径或已编码的 `bytes`。读取图片之前，可调用 `generation.validate(spec, has_image=True)` 检查语法和图片绑定。纯几何设计省略 `has_image`。完整的层级、格式可表示性和读回检查在 `generate` 时执行。

省略 `output` 可预演。可选输入摘要覆盖规范化的设计与图片原始字节。只允许新建 `.oas` 或 `.oasis` 文件。`limit` 分别约束非根放置次数和放置后的图形与文字总数，`oas_budget_bytes` 约束读回时保留的数据量。可从 `generation.LIMITS` 读取默认值和输入上限。Rust 端启用 `generation` 特性后，使用 `layouttk::generation::Request` 的 `from_prompt` 或 `from_json`，调用 `generate` 后检查 `report()`，用 `save_new` 将同一份字节写入新文件。

## 用 Python 查看 3D 层叠

`write_viewer_3d(layout, path=None, *, cell=None, window=None, layers=None, stack=None, tolerance_dbu=0.25, limit=100_000, lyp=None, lyp_sha256=None)`

传入 `Layout` 或 `SvgClipIndex` 快照。省略 `path` 可预演，也可以提供新的 `.html` 路径。默认使用唯一的顶层单元和所选实体的紧包围盒。`window` 使用两个整数 DBU 角点，`layers` 使用数值层号组合。可选的 `stack` 列表中，每个字典有 `layer`、`bottom_nm` 和 `thickness_nm`。返回报告含 `cell`、`window`、`dbu_nm`、`layers`、`stack`、`shapes`、`vertices`、`triangles`、`size_bytes`，使用图层配置时也返回 `lyp_sha256`。层高仅作示意时 `stack` 为 `None`。详见[可运行示例](viewer-3d.md)。

## 按需读取 SVG 所用图层

`scan_layers(path, *, budget_bytes=536870912)` 返回字典，字段为 `format`、`dbu_nm`、`cells`、`top_cells`、`references` 和 `layers`。各行包含 `number`、`datatype`、`shapes`、`texts`。重复记录按一条计算。其他层同样经过解析校验。最多统计 100,000 个不同层对。

`SvgClipIndex.from_file(path, *, layers, budget_bytes=536870912)` 生成只读快照，保留指定层对和放置层级。传入非空整数层对，缺层会报错。索引和缓冲区额外占用内存。源文件变化后请重建。请用完整文件查询源记录序号或编辑。

```python
from layouttk import SvgClipIndex, scan_layers, write_svg_clip

path = "openebl-mzi.oas"
print(scan_layers(path)["layers"])
pairs = [[1, 0], [1, 10], [1, 99]]
index = SvgClipIndex.from_file(path, layers=pairs)
report = write_svg_clip(index, "selected.svg", cell="EBeam_LukasChrostowski_MZI",
                        layers=pairs, window=[[53000, 121000], [108000, 151000]])
assert (report["paths"], report["labels"], report["hidden_labels"]) == (32, 8, 4)
```

## 0.13.0 窗口导图和改点

[两份版图实例](https://github.com/zwh42/layouttk/blob/main/docs/zh-CN/layout-exchange.md)给出可运行代码和独立核验方法。

| API | 输入与结果 |
| --- | --- |
| `SvgClipIndex(layout)` | 拥有解码后的版图快照，改图后需重建。它用于内存导图，版图提取另用 `ClipIndex`。 |
| `write_svg_clip(layout, path, *, cell, window, layers=None, labels=True, transparent=False, tolerance_dbu=0.25, limit=100_000, lyp=None, lyp_sha256=None)` | 接受 Layout 或 SvgClipIndex。窗口用所选单元中的两个有序整数 DBU 角点。输出使用新的 SVG 路径，`None` 只预演。返回单元、窗口、比例、层对、路径数、含隐藏数的标签统计、顶点数和字节数。空选区或超限报错。 |
| `write_layer_view(layout, path=None, *, layers=None, lyp=None, lyp_sha256=None)` | 按 KLayout 数字图层解析名称、颜色与可见性。输入为路径或不超过 4 MiB 的 XML 字节。指定层对时覆盖表中可见性。传入输出路径才新建 .lyp。 |
| `review_markers(layout, lyrdb, *, offset=0, limit=128, lyrdb_sha256=None)` | 输入为路径或不超过 8 MiB 的 KLayout XML 字节。按 `next_offset` 翻页，核对无法定位的数量。每条位置给出源单元、边界和带边距窗口。用 `[box[:2], box[2:]]` 传给 `write_svg_clip`。提供配套文件时会返回相应摘要。 |
| `layout.polygon_info(cell, element)`、`layout.cell_is_referenced(cell)` | 从零编号读取存储记录。`points` 是局部点列的副本，另看 `layer`、`referenced`、`repeated` 和属性数量。 |
| `layout.edit_polygon(change)` | 原地修改一个定义，返回受影响的序号。必填 `action`、`cell`、`layer`。add 或 replace 传 `points`，replace 或 delete 传 `element` 和顺序一致的 `expected` 原始点列。3 至 8,190 个有符号整数 DBU 点，自动闭合，不可自交。替换保留重复和属性，删除则一并移除。全部放置都会变化。 |
| `layout.edit_polygon_at(change, occurrence)` | 原地替换或删除一个放置。沿用原始点列和局部 DBU。`occurrence` 来自 `spatial.select` 的记录路径，是从未被引用的顶层开始的 1 至 64 个 `[单元名, 记录序号, 重复项序号]`，序号从 0 开始。复制预算 16 MiB。返回 `cell`、`element`、`created_cells`、`split_groups`、`path`，删除时路径为 `None`。重新查询后再编辑。 |
| `layout.replace_label(cell, element, expected, text)` | 仅在原文字仍匹配时原地改名，影响所有共享放置。 |
| `layout.expand_for_gds(limit=100_000)` | 返回独立副本和报告，限制为不兼容重复生成的替代记录数。在副本上检查 `diagnostics("gds")`。 |
| `layout.oas_text_anchors()` | 返回独立副本及文字外观损失报告，保留内容、锚点、属性、重复和上层变换。仅在接收方同意忽略局部外观时使用。 |

`Layout.read` 识别外层 gzip。`layout.write` 支持 `.gds.gz`、`.oas.gz` 等复合后缀。解压流上限为 512 MiB。普通版图写入可替换已有文件，交付时请指定新路径。

## 测试图形、硅光器件与交付核对

使用 `from layouttk import patterns, photonics, handoff` 导入模块。0.9.0 的基础 Python 包已包含这三个模块。

| 任务 | API | 结果 |
| --- | --- | --- |
| [生成线宽与间距矩阵](test-patterns.rst) | `patterns.line_space_matrix(widths, gaps, count=10, length=10_000)` | 返回新版图和可写入 JSON 的清单，记录尺寸、编号和顶层 DBU 坐标。 |
| [连接光子器件](photonics-design.rst) | `photonics.straight`、`taper`、`bend`、`ring_bus`、`Component.place`、`Component.connect` | 放置器件后返回父单元坐标中的端口字典。用 `read_ports` 读取局部标记，用 `check_connection` 核对放置后的一对端口。 |
| [核对交付清单](handoff.rst) | `handoff.manifest(path, **policy)`、`handoff.Evidence`、`handoff.verify(path, receipt)` | 清单含文件摘要、检查项和外部报告状态。核对函数返回布尔值，代工厂签核仍需另行完成。 |

## 从 KLayout Python 或 Ruby 迁移

KLayout 用独立 Python 模块 `klayout.db` 和 Ruby 宏命名空间 `RBA` 访问同一版图数据库。可以按下表把常用文件和几何操作迁移到 layouttk Python，或在终端调用 CLI。[KLayout 脚本接口](https://www.klayout.de/doc-qt5/programming/index.html) · [KLayout 数据库模型](https://www.klayout.de/doc-qt5/programming/database_api.html)

| 操作 | KLayout Python | KLayout Ruby | layouttk Python |
| --- | --- | --- | --- |
| 创建版图数据库 | `kdb.Layout()` | `RBA::Layout.new` | `Layout()` |
| 设置 1 nm 的 DBU | `layout.dbu = 0.001` | `layout.dbu = 0.001` | `Layout(dbu_nm=1)` |
| 读取版图 | `layout.read(path)` | `layout.read(path)` | `Layout.read(path)` |
| 创建或获取单元 | `layout.create_cell("TOP")`、`layout.cell("TOP")` | `layout.create_cell("TOP")`、`layout.cell("TOP")` | `layout.add_cell("TOP")`、`layout.cell("TOP")` |
| 选择层号和用途号 | `layout.layer(7, 0)` | `layout.layer(7, 0)` | `Layer(7, 0)` |
| 递归取得放置后的填充几何 | `kdb.Region(cell.begin_shapes_rec(index))` | `RBA::Region.new(cell.begin_shapes_rec(index))` | `cell.region(Layer(7, 0))` |

KLayout 的 `layout.layer` 返回内部图层索引，`dbu` 用 µm 表示。layouttk 直接使用文件中的图层对，`dbu_nm` 用 nm 表示。两者都通过 `layout.write(path)` 写文件。交付时可用另一套读器核对物理网格和放置几何。[文件交换实例](interoperability.md) · [CLI 与 Agent 示例](public-layouts.md)

## 文件与坐标

| 调用 | 用途 |
| --- | --- |
| `Layout(name, dbu_nm=1)` | 用每个 DBU 的纳米数创建版图，默认是 1 nm。构造时可二选一输入 `dbu_nm` 或 `dbu_meters`，并通过同名只读属性查看两种单位。 |
| `Layout.read(path, layers=..., top=...)` | 检测格式，解码时筛选层号和用途号，读完后保留指定根单元及其依赖。省略两个选择参数可读取全部受支持的内容。 |
| `Layout.clip_file(path, top, windows, layers=..., keep_hierarchy=False)` | 对可寻址文件扫描两遍并递归剪枝紧凑阵列，返回根坐标下的 `WIN_1`、`WIN_2` 等窗口单元。设置 `keep_hierarchy=True` 可保留完全落在窗口内的子单元和紧凑规则子阵列。展开项数和输出顶点总数有显式上限。 |
| `ClipIndex(path, cache, layers=..., oas_budget_bytes=...)` | 0.9.0 新增。新建或打开可信本地 `.lti` 材料快照。重开时检查源文件内容、版本、筛选层和读取预算。用 `reused` 和 `blocks` 查看复用情况与总块数。 |
| `index.clip(top, windows, keep_hierarchy=False)` | 返回 `(layout, blocks_read)`。根 DBU、窗口顺序与 `Layout.clip_file` 一致，`placement_limit` 默认 100 万，`output_vertex_limit` 默认 400 万，`tolerance_dbu` 默认 0.25。各次结果互相独立，重开索引才会重新核对源文件。 |
| `Layout.from_bytes(data, layers=...)` / `layout.to_bytes("oas")` | 读写内存中的完整文件。需要选根时，解码后调用 `extract(name)`。 |
| `layout.write(path, regrid_factor=1)` | 按扩展名选择编码器，成功编码后替换目标文件。 |
| `layout.diagnostics("gds")` / `layout.check_write("gds")` | 前者列出转换诊断，后者运行目标编码器并在首个失败位置抛出异常。诊断可包含严重程度、单元、元素、图层和字段。 |
| `layout.resample(dbu_meters, rounding="exact")` | 按新的物理网格创建版图。精确模式拒绝无法表示的坐标。显式使用 `"nearest"` 时，半格向远离零的方向舍入。 |
| `layout.regrid(factor)` / `layout.reinterpret_dbu(dbu_meters)` | `regrid` 将网格加细整数倍并保留物理尺寸。`reinterpret_dbu` 保留坐标整数，改变对应的物理尺寸。 |

输入库有意保留外部引用时，可设置 `allow_external_references=True`。写入完整文件前，查看 `external_references` 并补齐目标单元。`oas_budget_bytes` 限定保留的 OASIS 数据，实际进程内存还包括解码缓冲和分配开销。`UnsupportedFeatureError` 表示格式特性无法表示，`LayoutError` 表示版图无效，文件系统错误使用 `OSError`。

## 单元、图层与放置

| 调用 | 用途 |
| --- | --- |
| `layout.add_cell(name)` / `layout.cell(name)` | 创建或获取单元定义的实时句柄。 |
| `layout.cell_names` / `layout.top_cells` / `layout.layers` | 列出单元定义、根单元或文件层号与用途号。`Layer(number, datatype=0)` 可按二元组使用。文字使用 texttype 作为第二项。 |
| `cell.elements()` / `cell.layers(recursive=False)` | 获取直接存储元素的快照或局部图层列表。`cell.layers()` 默认递归包含子单元图层。 |
| `cell.add_reference(target, origin, angle_deg=..., reflect_x=...)` | 放置同一版图中的单元。规则阵列还可指定 `columns`、`rows`、`column_step`、`row_step`。 |
| `layout.set_repetition(name, index, offsets)` | 给存储记录设置 OASIS 附加偏移，基准位置隐含在原记录中。相同偏移保留多次放置。省略重复参数可清除重复。 |
| `hierarchy.audit(layout, "TOP", required_layers=[(7, 0)], grid_dbu=5, limit=1_000_000, max_examples=20)` | 0.9.0 。只读字典快照，字段同 CLI 的 `report.result`。用 `cells` 查看各单元放置次数，`passes` 判断所需图形层和坐标检查是否通过。默认不要求任何层，也不展开检查网格。 |
| `hierarchy.dependencies(layout, name)` / `layout.extract(name)` | 查询引用依赖时无需展开阵列。`extract` 返回包含目标根及其依赖的独立版图。 |
| `hierarchy.import_cells(dst, src, roots, conflict="rename")` | 导入单元并返回源名称到目标名称的映射。默认冲突策略会报错。可通过 `names`、`layers` 和 `text_layers` 显式映射。 |
| `hierarchy.placed_elements`、`hierarchy.labels`、`hierarchy.paths`、`hierarchy.polygons` | 遍历放置后的数据，可限制遍历深度或展开数量。`hierarchy.tags` 无需逐实例展开即可列出图层。 |
| `hierarchy.copy_cell`、`rename_cell`、`remove_cell`、`replace_references`、`flatten` | 编辑引用图。重命名后须按新名称重新取得句柄。展开前确认实例属性的处理方式。 |

`Layer` 和 `LayerSet` 可直接参与图层集合运算。`+` 和 `|` 求并集，`&` 求交集，`-` 求差集，`^` 求对称差集。两边都可以是单个图层或图层集合，结果是按层号和用途号去重的不可变 `LayerSet`。结果可直接传给 `Layout.read`、`Layout.from_bytes`、`Layout.clip_file` 和 `analysis` 中支持的 `layers=` 参数。空集合 `LayerSet()` 选中零个图层，`layers=None` 选中所有图层。

```python
from layouttk import Layer, LayerSet, Layout

metal, via, dummy = Layer(67, 20), Layer(68, 20), Layer(67, 44)
selected = (metal + via + dummy) - dummy
chip = Layout.read("chip.oas", top="TOP", layers=selected)
other_layers = LayerSet(chip.cell("TOP").layers()) - metal
```

## 几何、路径和文字

| 目标 | 调用与结果 |
| --- | --- |
| 写入整格几何 | `cell.add_polygon(points, layer=...)`、`layout.add_path(name, layer, points, width)`、`layout.add_circle(name, layer, center, radius)` 直接编辑单元定义。原生圆是 OASIS 特性。 |
| 填充几何 | 用 `Region.box(p0, p1)` 构造几何或用 `cell.region(layer)` 取得放置后的几何。`+` 或 `\|` 求并集，`&` 求交集，`-` 求差集，`^` 求对称差集。`Region` 可保留孔洞、计算净填充面积、偏置和判断点包含。`polygons(max_points=...)` 可拆成独立填充的多边形，用 `cell.add_region(result, layer=...)` 写入目标层。 |
| 多边形草图 | `Polygon`、`PolygonSet` 可平移、旋转、镜像、缩放和偏置。插入时量化。详见[多边形草图](polygon-drafts.md)。 |
| 直接操作轮廓 | `rectangle`、`ellipse`、`elliptic_sector`、`regular_polygon`、`fillet`、`fracture`、`boolean`、`slice` 和 `inside`。近似曲线时可指定采样容差，或在支持的扇形操作中指定顶点数。 |
| 路径与中心线 | `Curve`、`FlexPath`、`RobustPath`、`Path`、`PolyPath`、`L1Path`、`PathBuilder` 构造路径、偏移轨道或可变宽度。插入时可选择多边形边界或目标格式可表达的原生 PATH。 |
| 标签与字形 | `layout.add_text(name, layer, origin, text, angle_deg=...)` 保存字符串及锚点。 `polygon_text` 或 `add_polygon_text` 生成参与布尔运算的填充字形。 |

## gdsCAD 掩模图形与模板

`shapes` 和 `templates` 沿用 layouttk 的整数 DBU、图层对和由版图库持有的单元。下表对应 [gdsCAD 用户指南](https://github.com/hohlraum/gdsCAD/blob/c9594b8b2a5697c5bb4e6eb9bd6127badf06ef29/doc/source/userguide.rst) 和[模板源码](https://github.com/hohlraum/gdsCAD/blob/c9594b8b2a5697c5bb4e6eb9bd6127badf06ef29/gdsCAD/templates.py)中的绘图、编辑和掩模组装工作流。

| gdsCAD 工作流 | layouttk API |
| --- | --- |
| Layout、Cell、CellReference、CellArray、GdsImport | `Layout.read`、`layout.add_cell`、`cell.add_reference`、`layout.write`、`hierarchy.import_cells`。目标版图库持有单元定义和物理 DBU。 |
| Boundary、Path、Elements | `Polygon`、`PathBuilder`、`PolygonSet` 支持链式草图变换。`Region` 表示可带孔的填充区域，支持布尔运算。 |
| Rectangle、Box、RegPolygon、RegPolyline | `Region.box`、`shapes.box(..., width=...)`、`regular_polygon`、`shapes.regular_outline(..., width=...)`。描边沿指定周长居中。矩形描边宽度为奇数时，中心线沿 X、Y 正方向各移半个 DBU。 |
| Disk、Circle、Ellipse | `shapes.disk`、`shapes.arc`、`shapes.ellipse`。角度以度表示，正扫角为逆时针，完整圆环保留中心孔。用 `tolerance` 指定 DBU 采样容差（默认 0.25），或用 `vertices` 指定采样顶点预算。用 `cell.add_region` 写入目标图层。 |
| Text、Label、LineLabel、show | `layout.add_text` 添加文件注释，`add_polygon_text` 使用 layouttk 的多边形字体生成可印刷字形，`write_viewer` 或 `write_svg` 生成可视化输出。 |
| StripArray、AlignmentMarks、Verniers | `templates.strip_array` 和 `templates.vernier` 返回可编辑的 `PolygonSet` 草图。构造时分别指定条带图层或游标两行的图层对，再调用 `add_to` 插入。`templates.alignment_mark` 返回十字形 `Region`，插入时选图层。 |
| Block、RangeBlock_1D、Wafer_GridStyle | `templates.add_block`、`templates.add_range_block`、`templates.add_wafer_grid` 向已有单元追加引用。可通过 `shapes.disk`、标记和文字在各工艺层构造外围图形。 |
| 变换、筛层、改层、切分和展开 | 草图变换、`Layout.read(..., layers=...)`、`hierarchy.remap_layers`、`slice` 和 `hierarchy.flatten`。 |

矩形窗口使用目标单元坐标，按左下角、右上角传入。普通阵列从左下边距开始排列一个目标。参数扫描阵列按传入顺序为每个目标排列一列。晶圆阵列将一个目标沿规则网格放到圆形边缘留白内。`gap=(x, y)` 指放置后几何边界之间的间距。计算占用范围时包含目标的下级单元。这些模板返回实例数，并保留共享定义。`limit` 限制占用范围查询的展开规模，以及参数扫描的列数或晶圆网格的候选行数。格式限制仍由现有编码器检查，包括 GDSII AREF 每轴最多 32,767 个实例。

迁移时，用原尺寸的物理长度除以 `layout.dbu_meters`，将放置坐标和尺寸量化为整数 DBU。顶层的 `ellipse` 和 `elliptic_sector` 继续返回点列表。带 `shapes.` 前缀的形状返回 `Region`，可通过布尔运算和多边形拆分保留孔洞。参见[带对准标记的掩模示例](python-workflows.md)。

## 属性、窗口与文件输出

- `cell.set_properties(properties, element=index)` 编辑有序元素属性，`get_properties(element=index)` 读回。省略 `element` 选单元主体。`layout.set_properties` 选文件作用域。OASIS 名称表条目可有各自的元数据。
- `Property.gds(attribute, payload_bytes)` 构造数值型 GDSII 元素属性，`Property.named(name, *values)` 构造 OASIS 属性。`PropertyValue` 和 `ValueType` 可保留带符号类型、精确有理数和字符串种类。`TableRef` 指向特定 OASIS 名称或字符串表项。
- `analysis.query_window(layout, name, ((xmin, ymin), (xmax, ymax)))` 返回与窗口有正面积相交的完整轮廓，使用根单元坐标。`analysis.clip_windows(layout, name, windows)` 按窗口返回各层裁剪后的 `Region`。
- `analysis.compare_layouts(left, right)` 分别报告库、单元定义和逐层几何异或。`geometry_equal` 只比较填充材料，`equal` 比较全部结果。物理网格不兼容时，查看 `geometry_error` 并显式换到共同网格。
- `write_viewer(layout, path, cell=...)` 输出离线 HTML。可切换中英文，按 M 测距，按 R 框选整数 DBU 区域。复制 [MCP 参数](agents.md)前将层级设为“全部”。隐藏的单元和图层仍在网页中。`write_svg` 输出静态图，`svg_fragment` 可嵌入单元或元素。`write_viewer` 和 `write_svg` 统一用 UTF-8 编码和 LF 换行。即使 Python 进程的哈希种子不同，单元定义的输出顺序也保持一致。`GdsWriter` 分段写入完整 GDSII 单元，`get_binary_cells` 读取原始单元结构，`gdsii_hash` 计算忽略时间戳的内容摘要。

## NumPy、PyTorch 与内存

`PolygonBatch` 用两个本机字节序的 `int64` 缓冲区保存一层多边形。`vertices` 的形状是 `(N, 2)`，`indptr` 是 `(P + 1,)`。多边形 `i` 使用 `vertices[indptr[i]:indptr[i+1]]`，闭合边隐含。缓冲区只携带坐标与轮廓边界。

| 调用 | 所有权与坐标 |
| --- | --- |
| `PolygonBatch.from_numpy(vertices, indptr, copy=False)` | 借用兼容的连续数组。请求 `copy=True` 可获得独立缓冲，或进行受支持的整数转换。 |
| `batch.to_numpy(copy=False)` / `batch.to_torch(copy=False)` | 返回缓冲区视图。兼容的可写 CPU 张量可共享同一存储，修改会体现到另一视图。 |
| `batch.to_torch(device="cuda", copy=True)` / `PolygonBatch.from_torch(points, starts, copy=True)` | 显式传输两个缓冲区。MPS 设备同样使用显式复制。插入几何时使用 CPU 坐标。 |
| `batch.add_to(layout, name, layer)` / `PolygonBatch.from_layout(layout, name, layer)` | 插入会复制坐标到 Rust。导出得到单元内直接存储多边形的可写快照，坐标仍是局部的。 |
| `PolygonBatch.from_region(cell.region(layer))` | 得到根坐标中的放置材料快照。孔洞通过拆分成独立填充多边形保留。也接收 `analysis.clip_windows()` 返回的区域。 |

## 二值掩膜与栅格

| 调用 | 结果 |
| --- | --- |
| `raster.add_mask(layout, cell, layer, mask, origin=(0, 0), pixel_size=1)` | 将二维布尔或整数掩膜写入图层。第 0 行在顶部。`origin` 是左下角的单元局部 DBU 坐标。 |
| `raster.to_mask(layout, cell, layer, window, pixel_size=1)` | 按像素中心取样返回 NumPy `bool` 数组，窗口用根坐标表示。长宽须为像素尺寸的整数倍。 |
| `raster.write_png(layout, cell, layer, window, path, pixel_size=1)` | 将同一窗口导出为白色材料、黑色背景的灰度 PNG。`layouttk[image]` 安装 NumPy 和 Pillow。 |

完整栅格示例见[二值图像与版图窗口](raster-images.md)。可在解释器里用 `help(Layout.read)` 或 `help(PolygonBatch.from_torch)` 查询完整签名，wheel 也提供 Python 类型提示。

## 在 KLayout 中定位网格问题

安装可选依赖 `python -m pip install klayout`。只做审计无需安装。把示例中的输入文件和单元名换为实际值。

```python
from layouttk import Layout, hierarchy

layout = Layout.read("mask.oas")
report = hierarchy.audit(layout, "TOP", required_layers=[(67, 20)], grid_dbu=5)
print(report["passes"], report["missing_layers"])
shown = hierarchy.write_grid_markers(report, "review.lyrdb")
print(shown, report["grid"]["off_grid_points"])
```

在 KLayout 打开同一文件并选中同一单元，在 Marker Browser 加载 `review.lyrdb`。按层查看偏网格样例，每个定位框从该点向四周延伸一个 DBU。返回值是导出的点数，默认最多 20 个。缺层不生成定位框。可直接传入 CLI JSON 的 `report.result` 或 MCP 的 `report`。必须已请求网格检查。输出成功后替换同名报告。
