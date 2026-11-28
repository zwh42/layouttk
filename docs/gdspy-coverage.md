# gdspy 1.6.13 的功能核对表

这份清单用于评估现有 gdspy 工作流能否改用 layouttk。以 gdspy 1.6.13 的模块导出、公开类方法和文档为准，合并继承的方法，另含已弃用的入口。核对了上游提交 `5234778068e8d85dde955056517dd5f95379b6d4`。表中给出在 layouttk 中完成任务的入口和已知差异。两库的 Python 类型、参数和方法签名可以不同。[上游导出清单](https://github.com/heitzmann/gdspy/blob/5234778068e8d85dde955056517dd5f95379b6d4/gdspy/__init__.py) · [版本文档](https://gdspy.readthedocs.io/en/stable/reference.html)

### 核对范围和数量

使用 Python 的 `ast` 读取锁定提交的 `gdspy/__init__.py`，收集从本包导入的公开类与函数，并计入该文件自己声明的两个弃用函数。可选导入的 `LayoutViewer` 已计入。共 **18 个类、11 个顶层函数、126 个直接声明的公开类方法**。方法按 `类名.方法名` 计数，同一拼写出现在不同类时分别计数，共有 66 个不同拼写。继承得到的方法、以下划线开头的内部实现、第三方 Tk 基类的方法，以及没有在 gdspy 顶层公开的内部模块成员均不计入。构造器的业务能力在下表各类的条目中核对。顶层全局对象 `current_library` 和四个有业务含义的 Python 特殊方法另列。

| 类 | 直接声明的非私有方法数 |
| --- | ---: |
| Cell、CellReference、CellArray | 20、9、9 |
| GdsLibrary、GdsWriter、Label | 9、3、3 |
| Curve、FlexPath、RobustPath | 20、15、17 |
| PolygonSet、Path、L1Path | 10、10、1 |
| Polygon、Rectangle、Round、Text、PolyPath、LayoutViewer | 均为 0 |

`Cell.__iter__`、`GdsLibrary.__iter__` 可分别通过迭代 `Cell` 句柄与 `Layout` 遍历元素和 cell。`RobustPath.__len__` 对应路径段数，`RobustPath.__call__` 的逐轨查询见路径表。11 个顶层函数为 `slice`、`offset`、`boolean`、`inside`、`copy`、`get_gds_units`、`get_binary_cells`、`gdsii_hash`、`set_gdsii_timestamp`、`fast_boolean`、`write_gds`。迭代器和段数均有专项用例。[迭代器测例](../tests/test_public_api.py) · [逐段查询测例](../tests/test_paths.py)

在上述提交的 gdspy 仓库根目录运行以下代码，可得到每个类的方法名以及汇总数字，无需安装 gdspy、NumPy 或 Tk。

```python
import ast
from pathlib import Path

package = Path("gdspy")
module = ast.parse((package / "__init__.py").read_text())
functions = {n.name for n in module.body if isinstance(n, ast.FunctionDef)}
classes = {}
for item in ast.walk(module):
    if not isinstance(item, ast.ImportFrom) or not (item.module or "").startswith("gdspy."):
        continue
    path = package / (item.module.split(".")[-1] + ".py")
    exported = {n.name for n in item.names}
    for obj in ast.parse(path.read_text()).body:
        if isinstance(obj, ast.ClassDef) and obj.name in exported:
            classes[obj.name] = [
                m.name for m in obj.body
                if isinstance(m, ast.FunctionDef) and not m.name.startswith("_")
            ]
        if isinstance(obj, ast.FunctionDef) and obj.name in exported:
            functions.add(obj.name)
for name, methods in sorted(classes.items()):
    print(name, len(methods), *methods)
print(len(classes), len(functions), sum(map(len, classes.values())))
```

**坐标约定。** layouttk 文件和布局对象使用整数 DBU。面积以平方 DBU 表示。曲线构造接受浮点 DBU，采样和落盘量化各有自己的误差。层级和多边形的公开变换参数 `angle_deg` 用度，路径构造中的弧与转角用弧度。图形的层用 `(layer, datatype)`，标签用 `(layer, texttype)`。层级操作的详细定义可查 [Python 层级模块](../python/layouttk/hierarchy.py) 与 [Rust 实现](../src/hierarchy.rs)。

## 多边形与形状

| gdspy 对象或方法 | 预期用途 | layouttk 对应功能与核对边界 |
| --- | --- | --- |
| `PolygonSet`、`Polygon` | 将一个或多个独立轮廓与各自的 layer、datatype、属性一起保存 | `Polygon`、`PolygonSet` 保存独立、可拷贝的草图，每个成员保有层和属性；可在分数 DBU 坐标上连续变换，在 `add_to` 时量化。`Layout.add_polygon` 与 `Cell.add_polygon` 直接添加整数图形。用 `Region` 表示填充集合时会合并轮廓。 |
| `Rectangle`、`Round` | 两角矩形，圆、椭圆、扇形、环形、环形扇区，可细分满足 GDS 顶点预算 | `rectangle`、`ellipse`、`elliptic_sector`、`fracture`。完整圆还可用 `Layout.add_circle` 写 OASIS CIRCLE。离散化可用容差或 `elliptic_sector(..., vertices=N)` 明确采样数。环形的内外边界与切缝要区分存储点数和不同顶点数。要限制每个 GDS 输出片的顶点数，再做 fracture。 |
| `Text` | 用多边形绘制字符，支持尺寸、起点、方向 | `polygon_text`、`add_polygon_text` 生成普通图形，可参与布尔和文件输出。另有 TEXT 记录表达不参与区域运算的标签。 |
| `PolygonSet.get_bounding_box`、`area` | 单对象或多个多边形的外框和分层面积 | 草图可直接取 `.bounds`、`.area`、`.area_by_layer()`。层级里的独立图形使用 `hierarchy.bounds`、`area`、`area_by_layer`。重叠的两个图形分别计数。求净填充面积时用 `Region.area`。 |
| `rotate`、`scale`、`translate`、`mirror` | 绕中心旋转、分轴缩放、平移、按任意直线镜像 | `Polygon` 和 `PolygonSet` 提供连续仿射变换，保留格外坐标；`transform_points`、`scale_points`、`mirror_points` 直接返回整数点集。`hierarchy.transform_elements` 对存储元素做平移、旋转、统一缩放或 x 反射。 |
| `fillet`、`fracture` | 逐角倒圆和按最大顶点数拆分，覆盖凹轮廓及孔 | `fillet` 接受单值或逐顶点半径，`fracture` 输出可独立写入的填充片。采用逐层 XOR、面积和顶点上限验证。切割线和片段顺序允许不同。 |
| `to_gds`、`to_svg` | 元素级序列化，可分别保留层、类型、属性与图形结果 | 用 `hierarchy.extract_elements(layout, cell, [index])` 得到只含指定元素及其依赖的独立布局，用布局写出、流式 `GdsWriter` 或 `to_svg`。`gds_tools.element_bytes`、`cell_bytes` 直接产生裸元素记录和二进制结构；`svg_fragment(layout, cell, element=...)` 输出含依赖定义的可嵌入片段。 |
| `boolean`、`fast_boolean`、`offset`、`slice`、`inside`、`copy` | 并、交、差、异或，偏置，沿坐标轴切割，点包含，拷贝及平移 | 原生闭合轮廓运算和 `Region`。输出内外轮廓按绕向区分，写成独立 GDS 图形前可 fracture。`inside` 返回逐点结果，分组的 any/all 用 Python 聚合。`copy` 对应新建点集或 `copy_cell`、`transform_elements(copy_to=...)`。弃用别名 `fast_boolean` 对应同一个布尔能力。 |

`PolygonSet.offset(distance, join_first=False, precision=...)` 保持每个输入多边形独立，支持例如 ⅛ DBU 的临时运算网格。`join_first=True` 会分层合并后再偏置。这两种选择对相邻图形内缩的结果不同。`Region.sized` 用于已合并的填充区域，孔的内外轮廓一起传入。

已有测试对照草图连续变换后的量化结果、独立偏置与先合并后偏置的差异，以及布尔孔洞、退化输入、切片、1 DBU 三角形和高坐标场景。字体、环形、分轴缩放与任意轴镜像另有专例。[草图工作流](en/polygon-drafts.md) · [草图测例](../tests/test_polygons.py) · [几何测例](../tests/test_geometry.py) · [公开 API 测例](../tests/test_public_api.py) · [文字和显示测例](../tests/test_viewer_text.py)

## 曲线与路径

| gdspy 对象或方法 | 预期用途 | layouttk 对应功能与核对边界 |
| --- | --- | --- |
| `Curve.get_points`，`L/l`、`H/h`、`V/v` | 绝对或相对线段、横纵线段，并取输出点列 | `paths.Curve` 的 `segment`、`horizontal`、`vertical`，分别用 `points()` 与 `grid_points()` 取得连续及整数坐标。 |
| `Curve.C/c`、`S/s`、`Q/q`、`T/t`、`B/b`、`I/i`、`arc` | 三次、二次与相切延续的 Bézier，任意阶 Bézier、Hobby 平滑插值和椭圆弧 | `cubic`、`cubic_smooth`、`quadratic`、`quadratic_smooth`、`bezier`、`interpolation`、`arc`。各段的 `relative` 参数和命令大小写表达相对坐标。插值按容差采样，点序列受输入尺度和 DBU 量化影响。 |
| `Path.segment`、`arc`、`turn`、`parametric`、`bezier`、`smooth` | 以当前位置与方向画有宽度的直段、曲线和弯道，可并行多轨、改变线宽及间距 | `paths.Path`、`PathBuilder` 的段/转弯构造器、参数函数、宽度和偏移配置。输出轮廓可写入 cell。用采样容差和明确的网格控制最终边界。 |
| `Path` 的 `translate`、`rotate`、`scale`、`mirror`，`L1Path.rotate`，以及 PolygonSet 的其余继承方法 | 变换路径及轮廓，计算面积、边界，导出或进一步几何运算 | `Path.scale(sx, sy, center)` 支持非等比缩放后继续画线。`Path.length` 提供累计中心线长，直线和圆弧使用解析长度，参数曲线按采样折线累计。转成轮廓后可进一步调用闭合图形操作。 |
| `PolyPath`、`L1Path` | 由折线和接合/端点构造多轨轮廓，或按直角方向、长度与带符号转弯构造曼哈顿路径 | `paths.PolyPath` 与 `paths.L1Path`。其余多边形行为通过 `to_polygons` 及公共几何接口取得。 |
| `FlexPath` / `RobustPath` 的 `segment`、`arc`、`turn`、`parametric`、`bezier`、`smooth` | 多轨路径构造，不同的角点接合、端点、轨道偏移、宽度与插值。RobustPath 还允许不光滑段落交接 | `paths.FlexPath`、`paths.RobustPath` 与共享 `PathBuilder`。线宽与偏移支持逐段配置。需要按参数位置计算宽度或位置时使用 RobustPath 的查询接口。复杂曲线和自交结果应按网格与容差比较。 |
| 两种高级路径的 `get_polygons`、`to_polygonset`、`area`、`translate`、`rotate`、`scale`、`transform`、`to_gds`、`to_svg` | 转换为普通多边形、度量、变换或选择原生 PATH 输出 | `get_polygons`、`to_polygons`、`area`、路径变换、`add_to` 后再写 GDS/OAS/SVG。原生 PATH 需要可表达的宽度、接合与端点，其他构造应明确转轮廓。 |
| `RobustPath.__call__`、`grad`、`width` | 按分段参数和轨道求中心/边缘位置、切向、宽度。接合处可取一侧 | `position`、`gradient`、`widths_at`、`offsets_at` 提供构造器查询。各轨中心、左右边缘用 `track_positions(u, arm, from_below=...)`，切向用 `track_gradients`。轨道偏移和 `arm=+1` 都以行进方向左侧为正，与 gdspy 的边缘方向相反。数值梯度受取样步长影响。现有测试以两轨、变宽及不光滑节点的左右侧取值与 gdspy 对照。 |

布局中读到的 GDS PATH 是文件记录，不包含 Bézier 控制点、Python 回调或原始构造器历史。采样后的边界和可表达的原生参数可以进行互读比较。[路径与独立工具对照](../tests/test_paths.py) · [路径构造器](../python/layouttk/paths.py) · [路径内核](../src/paths.rs) · [上游高级路径实现](https://github.com/heitzmann/gdspy/blob/5234778068e8d85dde955056517dd5f95379b6d4/gdspy/path.py)

## Cell、引用、阵列与标签

| gdspy 对象或方法 | 预期用途 | layouttk 对应功能与核对边界 |
| --- | --- | --- |
| `Cell.add`、`copy`。`remove_polygons`、`remove_paths`、`remove_labels` | 新增、复制、按回调删除 cell 的元素，并选择是否变换副本 | `Layout.add_*`、`Cell` 句柄、`hierarchy.copy_cell`、`transform_elements`、`remove_elements`。复制产生独立存储的元素，嵌套引用继续指向同一目标定义。删除谓词接收快照。 |
| `Cell.get_layers`、`get_datatypes`、`get_texttypes`、`get_svg_classes` | 获取 cell 与后代实用的图形层/用途及标签层/文字用途 | `hierarchy.tags(..., text=False/True/None, depth=...)` 返回成对的数值。分别投影第一列和第二列即可得到旧查询。共享子树、重复图形和阵列无需展开。 |
| `Cell.area`、`get_bounding_box` | 合计递归面积、按层统计、求最小轴对齐外框 | `area_by_layer`、`area`、`bounds`。不计标签本身面积。独立图形可重叠计数。正交单位倍率层级在定义上汇总，数组用次数和步进极值计算。任意角变换按实物几何求外框。路径面积用其网格轮廓，原生圆用解析面积。 |
| `Cell.get_polygons`、`get_polygonsets`、`get_paths`、`get_labels` | 按层、类型、深度提取所放置的形状，选择展开路径或保留类别，保留标签变换 | `hierarchy.polygons`、`placed_elements`、`paths`、`labels`。在有限深度处，`placed_elements` 返回余下引用。`reference_boxes` 给出子 cell 外框在根坐标系的角点，可与该深度的轮廓组合绘图。`polygons` 输出采样圆及路径外轮廓。 |
| `Cell.get_dependencies`、`flatten` | 直接或传递依赖、层级展开、可统一重标元素层号 | `dependencies`、`flatten`、`remap_layers`。展开会合成父子镜像、转角、尺度和阵列偏移。被消去的实例若带独立属性，默认中止。允许舍弃该属性时须显式请求。 |
| `CellReference`、`CellArray` 的 `translate`、`area`、`get_bounding_box`、`get_polygons`、`get_polygonsets`、`get_paths`、`get_labels`、`to_gds`、`to_svg` | 放置单个或数组实例。只对该实例求变换后的位置、几何和度量 | `add_reference` 或 `set_repetition` 建立放置。`transform_elements` 可针对某个实例。`reference_layout` 提取指定放置及依赖，随后可使用相同的查询和输出入口。规则阵列的两条步进向量使用父 cell 的坐标系。 |
| `Label.translate`、`to_gds`、`to_svg`。`Cell.to_gds`、`to_svg`、`write_svg` | TEXT 保存字符串、位置、anchor、反射、转角与倍率。在 GDS 和 SVG 中输出 cell | `add_text`、`transform_elements`、`labels`、`extract`、布局写出、SVG 输出。GDS 表现参数可读写，目标格式无法表达时由编解码器报告。`labels(..., transform_style=False)` 只变换锚点；默认为样式也合成父引用的方向与倍率。 |

层级回归覆盖 2×10⁹ 个实例的面积与外框、不可见标签层区分、45° 旋转的三角形、镜像叠加、只在终点量化、超过 2⁵³ 的正交放置、同名导入、原子失败、深度边界盒及 KLayout 几何 XOR。[层级测例](../tests/test_hierarchy.py) · [文件互读测例](../tests/test_interop.py) · [元数据与重复测例](../tests/test_properties_repetitions.py)

## 文件、库与显示

| gdspy 对象或方法 | 预期用途 | layouttk 对应功能与核对边界 |
| --- | --- | --- |
| `GdsLibrary.new_cell`、`add`、`remove`、`top_level`、`rename_cell`、`replace_references`、`extract` | 管理库、复制引用闭包、维护名称和查找顶层 | `Layout.add_cell`、`top_cells`、`extract`，以及 `hierarchy.import_cells`、`extract_cells`、`remove_cell`、`rename_cell`、`replace_references`。导入可报错、稳定改名或显式覆盖同名定义。支持源名映射、图形层与独立的 `text_layers` 映射，共有子定义只复制一次。分片可用 `include_dependencies=False` 与目的库现有定义链接，或显式保留外部引用。`rename_cell(update_references=False)` 及 `remove_cell(allow_external_references=True)` 能保留旧目标名。默认要求相同 DBU，`rounding="exact"` 或 `"nearest"` 显式选择到目标库网格的重采样策略。 |
| `GdsLibrary.read_gds`、`write_gds`。顶层 `write_gds` 和 `current_library` | 文件、类文件对象、显式/全局库、选定 cell、名称/层/用途映射、单位换算或导入、时间戳及已有二进制 cell | `Layout.read/from_bytes/write/to_bytes`、`extract_cells`、`rename_cell`、`remap_layers`、`GdsWriter` 提供组合工作流。直接读布局保留源 DBU。`Layout.resample(target_dbu, rounding=...)` 或导入的 `rounding` 处理所选目标网格。gdspy `units="skip"` 会保留输入文件的用户坐标数字，即使目标库的用户单位不同。由 `get_gds_units` 得到 `src_unit, src_precision` 后，使用 `source.reinterpret_dbu(src_precision * (dst_unit / src_unit)).resample(dst_precision)` 复现这项语义；`import`、`convert`、`skip` 三种模式已有实测。 |
| `GdsWriter.write_cell`、`write_binary_cells`、`close` | 流式写库，能原样插入已有 cell 字节，封闭时写 ENDLIB | `layouttk.gds_tools.GdsWriter` 提供逐 cell、二进制 cell 和上下文管理器。原始 cell 的引用、名称和 DBU 要在同一库上下文解释。默认关闭流时检查缺失引用，也可用 `allow_external_references=True` 写分片文件。 |
| `get_binary_cells`、`get_gds_units`、`gdsii_hash`、`set_gdsii_timestamp` | 读取原始结构片段、提取单位、忽略时间戳比较内容、改写记录日期 | `layouttk.gds_tools` 的同名功能与真实 GDS 文件对照。其文件内容哈希与几何/层次等价性是不同的检查。 |
| `LayoutViewer` | 浏览 cell 和层、颜色/填充、层级深度、平移缩放、测距 | `write_viewer` 生成离线浏览器视图，`write_svg/to_svg` 生成静态图。交付物可在无桌面的计算节点创建。桌面 Tk 窗口子类、事件对象和控件接口不属于新的 API。 |

[二进制与分段写出测例](../tests/test_gds_tools.py) · [图形渲染与浏览测例](../tests/test_viewer_text.py) · [上游库及引用实现](https://github.com/heitzmann/gdspy/blob/5234778068e8d85dde955056517dd5f95379b6d4/gdspy/library.py)

## 工作流边界与验证证据

| 核对项目 | 已覆盖的例子 | 仍需单独核验的输出或条件 |
| --- | --- | --- |
| Polygon、Round、fillet、布尔与形状变换 | `test_integer_affine_transforms_and_graded_fillet`、`test_annulus_and_radial_elliptic_sector`、`test_concave_boolean_klayout_xor`、`test_one_dbu_triangle_and_high_origin`、`test_sector_vertex_budget_against_gdspy`、`test_exact_affine_chain_at_large_origin`。 [草图](../tests/test_polygons.py) · [公开 API](../tests/test_public_api.py) · [几何](../tests/test_geometry.py) | 环/扇区支持明确顶点数并与 gdspy 比较生成边界；`fracture` 保证上限。闭合点的重复表示、孔的切缝位置和各输出片顺序依赖算法，不是几何等价判据。 |
| Curve、Path、PolyPath、L1Path、FlexPath、RobustPath | `test_commands_beziers_and_rotated_ellipse`、`test_hobby_against_gdstk`、`test_legacy_constructed_shapes_and_parametric_profile`、`test_user_bend_fracture_and_callback_exception`、`test_track_arms_and_gradients_at_tapers_and_one_sided_joins`、`test_legacy_affine_scale_skew_and_continue`。 [路径](../tests/test_paths.py) | 参数曲线按容差采样，曲线长度和交会处边缘可与 gdspy 有数值差别。对于截短尖角的 natural 接合，原生 GDS PATH 无法编码真实轮廓，写出时应保留成多边形。 |
| 文件、逐对象输出、单位、外部引用 | `test_units_raw_hash_stream_and_timestamp`、`test_extended_polygon_paths_and_properties_against_gdspy`、`test_read_and_resolve_a_gds_fragment`、`test_gdspy_user_units_under_explicit_grid_policies`、`test_import_replace_mapping_grid_and_single_object_io`、`test_raw_element_and_cell_records_match_gdspy_and_reassemble`。 [GDS 工具](../tests/test_gds_tools.py) · [公开 API](../tests/test_public_api.py) · [层级](../tests/test_hierarchy.py) | BOUNDARY、PATH、TEXT、SREF、AREF 的裸记录和结构可与 gdspy 对照至字节级。原生 OASIS 圆和仅 OASIS 可表达的元数据需要显式转换；外部引用需要在组装最终库时解析。 |
| 层级、标签与大坐标 | `test_compact_metrics_for_huge_array`、`test_cardinal_precision_and_single_final_rounding`、`test_flatten_compared_to_independent_klayout`、`test_text_path_width_follows_parent_magnification`、`test_import_rebinds_table_ids_and_keeps_inline_and_nested_owners_separate`、`test_selective_import_links_against_destination_across_database_units`。 [层级](../tests/test_hierarchy.py) | 正交整格变换保留大整数；需要经过浮点的非正交放置在任一相关坐标绝对值达到 2⁵² DBU 时报告精度不足。需要延迟量化的轮廓可保留为 `Polygon` 草图。层级引用、文件和落入 cell 的元素仍使用整数 DBU。 |
| 字形、SVG、交互浏览 | `test_polygon_font_glyph_advance_and_rotation`、`test_svg_nested_shared_cells_xml_escaping_and_dimensions`、`test_styled_label_and_absolute_path_from_gds`、`test_viewer_contains_safe_cell_and_layer_controls`、`test_all_numbered_patterns_and_default_can_be_selected`、`test_svg_fragments_embed_selected_elements_with_isolated_references`。 [文字与浏览](../tests/test_viewer_text.py) | 离线浏览器可测距、双击检查图形、按层着色、选择 0–9 十种图案、切层级深度和框选缩放。SVG 字形的像素外观受本机字体与渲染器影响；要求固定的掩模轮廓时使用多边形字形。 |

## 如何判断一份脚本能否迁移

1. **读、查、写。** 先确认单位、顶层、图层选择和属性保留策略。将输入写回后，比较 cell 图、引用数组、标签与逐层 XOR。时间戳归零或固定再做二进制检查。
2. **曲线和布尔。** 记录构造容差、目标 DBU、端点、拐角与最大顶点数。容差允许的几何偏差、孔是否保留、每个输出片的顶点数比数组下标或点序更有意义。按组写入多边形时保留原来的层和用途。
3. **需要单独对照的情况。** 使用跨单位导入、超大坐标下的非正交变换、依赖旧版浮点舍入或标签朝向、严格要求输出字节或依靠共享可变对象的脚本，应保留小样本和独立结果。映射表覆盖公开方法族。列出的自动测试仅覆盖注明的场景，未逐排列验证所有可选参数组合。
