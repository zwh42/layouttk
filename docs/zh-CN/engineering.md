# 查询、修改和验证版图

安装 `layouttk==0.12.0` 可使用 Python 库和 `layouttk-flow`。轻量 DRC 请安装 `layouttk[drc]==0.12.0`。独立 CLI 从 [GitHub Releases](https://github.com/zwh42/layouttk/releases/tag/v0.12.0) 下载。以下示例共用同一目录，首次运行请先执行“测量和检查”中的 Python 代码生成 mask.oas。

## 在 0.12.0 上审图与编辑

[分光器与反相器实例](https://github.com/zwh42/layouttk/blob/main/docs/zh-CN/layout-exchange.md)可在仓库根目录复现。使用配套的二进制、wheel 与桌面引擎。

先用 `layouttk view scan INPUT --format json` 决定要读的数字层对。Rust 先执行 `LayerScan::read_from(reader, budget)`，再从新流执行 `SceneIndex::read_layers(reader, &pairs, budget)`。`layer_scan()` 返回 Some 表示部分场景。改图和源序号需用完整文件。Python 使用 `scan_layers` 和 `SvgClipIndex.from_file`。Flow 使用 `scan` 和带 `read_layers` 的 `svg`。[Agent 接入](agents.md)说明 MCP 和 Skill 的用法。

| 任务 | CLI 或 Python | Flow 或 MCP |
| --- | --- | --- |
| 确认图层名称和颜色 | `layouttk view layers`、`write_layer_view`。核对 .lyp 中匹配及缺失的图层。 | `layers`、`layout_layers` |
| 查看一个矩形窗口 | `layouttk view svg … --window=…`、`write_svg_clip`。多窗口可以复用当前快照 `SvgClipIndex`。 | `svg` 的 `window`、`layout_svg` 的 `svg_window` 都用两个有序 DBU 角点。 |
| 定位验证问题 | `layouttk query markers … --lyrdb …`、`review_markers`。核对顶层与所属单元、未定位项和报告版本。 | `markers`、`layout_markers`。按 `next_offset` 翻页。 |
| 查看将要改动的顶点 | `layouttk query polygon`、`layout.polygon_info`。保留图层和精确局部点序。 | `polygon`、`layout_polygon`。核对所有重复和放置。 |
| 判断能否交付 | `layouttk edit`、`check`、`convert`。Python 可以在内存中编辑定义或文字，转换时创建副本。 | `convert`、`layout_check`。二选一传 `polygon_edit` 或 `label_edit`，导出前核对 `shared_polygon`、`expansion` 和 `text_changes`。 |

只改一处时，先用 `layouttk query select` 或 `layout_query` 在顶层定位，取 `records` 中对应的 `path`。`layouttk edit` 用 `op="edit_polygon_at"`，传入 `change` 和 `occurrence`。Flow 的 `convert`、MCP 的 `layout_check` 与 `layout_export` 使用 `polygon_edit` 和相同的 `occurrence`，不可同时设 `confirm_shared=true`。检查 `instance` 中的新单元和拆分组数，重新查询再改下一处。

上表五个 Flow 操作各自单独运行。每步使用新输出路径。将 `sha256` 固定为计划阶段的输入摘要。MCP 的 `layout_export` 仅在启用的输出根目录中新建文件。提供 `input_sha256` 和相同选项，应用图层表时需传 `lyp_sha256`。核对影响范围后才可明确设置 `confirm_shared=true`。翻页查看 .lyrdb 时固定 `lyrdb_sha256`，并对照版图输入摘要。摘要能识别调用之间的变化，仍要单独确认外部报告来自这份版图。

## 定位图形并检查存储记录

```sh
layouttk query select mask.oas --cell TOP --kind polygon --layer 1/0 --window=0,0,200,200 --min-area 20 --format json
layouttk doctor mask.oas --format json
layouttk repair mask.oas --simplify --deduplicate --format json
layouttk repair mask.oas clean.oas --simplify --format json
layouttk optimize clean.oas packed.oas --format json
layouttk verify clean.oas packed.oas --format json
```

`report.result.count` 是匹配总数，`truncated` 表示是否截断样例。每个 `records` 条目的 path 是从根到叶的三元组序列，每级列出单元定义名、从 0 开始的存储索引、从 0 开始的重复序号。编辑定义会影响所有引用，修改后应重新查询。可用 `--source` 精确匹配所在单元，`--text` 选文字子串，重复 `--layer` 选多层。文字锚点按左闭右开窗口判断，图形需要正面积相交。面积范围使用整个轮廓，单位 DBU²，曲线容差为 0.25 DBU。默认最多展开十万项，轮廓顶点上限四百万，默认返回一百条样例。超大阵列的局部查询优先用裁片。

doctor 扫描所有解码后的定义，报告重复记录、冗余点、退化多边形、边的严格自交、零宽路径、零长度路径边和空单元。自交候选比较超过一千万次时会标出 `crossing_check_incomplete`。接触点和共线重叠不属于严格自交。repair 和 optimize 省略输出时只预演，指定不同目标后原子替换。simplify 删除多边形冗余共线点。deduplicate 也会移除完全重复的引用和文字，须先判断重复是否有意。两者均跳过带属性的记录，不自动改写自交边。

optimize 将连续、规则平移的至少三个引用、多边形或原生圆压成行或二维阵列，并对 OASIS 压缩块使用最高 DEFLATE 等级。`--fold-cells` 会合并无属性的等价非根定义，丢弃别名。用 `cell_aliases` 追踪名称变化。比较输出字节数和 `geometry_equal`，文件不保证缩小。存储表示变更可能导致 `stored_equal` 为假和 verify 非零退出。

## 测量和检查

```python
from layouttk import Layout, Layer, Region, drc, spatial, flow

layout = Layout(dbu_nm=1)
cell = layout.add_cell("TOP")
for x in (0, 50):
    cell.add_region(Region.box((x, 0), (x+20, 100)), layer=Layer(1))
layout.write("mask.oas")
assert spatial.measure(layout, "TOP", [1, 0])["area_dbu2"] == 4000
assert spatial.select(layout, "TOP", kind="polygon")["count"] == 2
clean, findings = flow.maintain(layout, simplify=True)
rules = [{"op": "space", "layer": [1, 0], "minimum": 31}]
report = drc.run(layout, "TOP", rules)
assert report["counts"] == [1]
drc.write_markers(report, "review.lyrdb")
```

`Region.distance(other)` 返回填充区域的欧氏距离、精确的距离平方和有理数最近点。相交或包含时为零。空集合、边对数量超限会报错。`spatial.measure` 对合并后的材料计面积，周长包含孔边界。传入 `other` 可同时获得距离和交叠面积。JSON 输出为近似数。`spatial.differences(a,b,cell)` 返回分层增减面积、边界和 DIFF 版图。每个有变化的层和方向对应一个输出层，见 `changes`。文字、属性和层级另用 verify。不同 DBU 应显式重采样。

规则使用 Rust 的放置轮廓与 KLayout Region 边对运算，路径和圆使用采样轮廓。单层规则为 width、space、notch、area、hole_area、grid。双层 enclosure、separation、overlap 还需 `other`。enclosure 检查第一层对第二层的包围量并报告未覆盖区域，overlap 检查已有的重叠。minimum 必须是正整数，面积类单位为 DBU²，其余为 DBU。grid 检查合并后的顶点，audit 检查放置控制点。空层可以没有线宽违规，必需材料层应另用 audit 声明。一个图形可能对应多个边对。工艺签核仍需外部流程。

测量、差异和 DRC 对所选根的预计放置轮廓设置一百万顶点上限。DRC 的坐标绝对值须小于 2³⁰ DBU。每次最多 100 条规则，默认返回前 100 个问题，最多 1000 个。标记文件只包含这些样例。

## 大文件与可恢复分块

```python
from layouttk.tiles import TileStore

store = TileStore("mask.oas", "TOP", "windows.sqlite", size=50, halo=5)
for index, core, tile in store.scan(((0, 0), (100, 100)), workers=2):
    print(index, core, tile.cell_names)
```

默认对每批缺失块执行 Rust 两遍裁剪，将顶层坐标中的材料存成扁平的 OASIS 单元 WIN_1。SQLite 索引包含原文件 SHA-256、版本、过滤层、块大小、外扩量和预算。重开相同缓存可续跑，`fetch(i,j)` 可随机读取。scan 返回所有与窗口相交的完整网格块。汇总前要按核心区和请求边界裁剪，外扩量应覆盖操作的影响半径。并行处理时每个工作线程各用一份预算。缓存只保存材料，不保留文字或层级。尚无源文件记录偏移索引，冷缓存每批缺失块共用一次两遍扫描和一组裁剪预算。`batch_size` 可取 1 到 64，默认 8。

### 不同窗口复用同一份源索引（0.12.0）

使用 0.12.0 的 CLI 和 wheel，输入沿用“测量和检查”中的 mask.oas。SQLite 复用已经完成的网格块。另加一个 `.lti` 文件后，新窗口也能复用源文件的解码结果。

```python
from layouttk import ClipIndex
from layouttk.tiles import TileStore

idx = ClipIndex("mask.oas", "mask.lti")
roi, read = idx.clip("TOP", [((-5, 0), (25, 100)), ((45, 0), (75, 100))])
print(idx.reused, read, idx.blocks)
assert roi.cell_names == ["WIN_1", "WIN_2"]
store = TileStore("mask.oas", "TOP", "windows.sqlite", size=50, halo=5, index="mask.lti")
for key, core, tile in store.scan(((0, 0), (100, 100)), workers=2, batch_size=1):
    print(key, core, tile.cell_names)
```

首次打开解码一遍。重开时核对源文件全部字节、软件版本、筛选层与 OASIS 读取预算。不匹配或目录损坏时会报错并保留索引。源文件改变后请另选路径。打开的句柄读取固定快照，多个线程可以共用。每次读取都会校验命中块。仅使用可信本地文件，操作期间应保持文件稳定。校验和用于发现损坏，无法鉴别伪造的缓存。

索引按源顺序保存压缩材料块、引用图和紧凑重复。每块最多保存 4 个局部包围盒。偏移指向缓存内部。图形交错排列时，单个窗口可能命中大多数块。索引可能比压缩输入更大。内存还需容纳引用图、块目录、每个线程的解码缓冲和输出。编码后的目录上限 512 MiB，单块解压上限 256 MiB，两者与 OASIS 读取预算分开计算。Rust 开启 `maintenance` 特性后可用 `file_workflows::ClipIndex::open`，将 `index.read_options()` 传给 `ClipOptions.read`。两种裁片路径均已修正缩小实例时绝对线宽 GDSII 路径的边界判断。

将下面的单步任务保存为 clip.json，依次运行 `layouttk-flow validate clip.json`、`layouttk-flow plan clip.json`、`layouttk-flow run clip.json`。plan 只查清单和指纹，不创建文件。run 无需将源版图整体载入内存。显式指定 `index` 时，即使省略版图输出也会建索引。检查 `report.results[0].windows` 与可选的 `index` 统计。

```json
{"version":1,"input":"mask.oas","cell":"TOP","operations":[{"op":"clip","windows":[[[-5,0],[25,100]],[[45,0],[75,100]]],"index":"mask.lti"}],"output":"pair.oas"}
```

每次提供 1 至 64 个窗口，依次填写根 DBU 中的左下角和右上角。可选字段包括 `layers`、`keep_hierarchy`、`output_vertex_limit`（默认 400 万）、`tolerance_dbu`（默认 0.25）和 `oas_budget_bytes`（默认 512 MiB）。任务的放置上限 `limit` 默认 10 万。输出省略文字与源属性。窗口报告只统计直接记录，保层级时另列引用数。

用 `{"path":"mask.oas","cell":"TOP","windows":[[[-5,0],[25,100]],[[45,0],[75,100]]]}` 调用 MCP 的 `layout_clip` 预演。启用输出根后，向 `layout_export` 传入相同参数，另附返回的 `input_sha256` 和新文件名 `filename`。核对 `report.clip` 与预演报告。MCP 始终执行两遍裁片，不接受缓存路径或修复优化参数，容差固定为 0.25 DBU，输出最多 400 万顶点。请求默认放置上限 10 万，还受服务端读取与放置预算限制。

## 参数化设计与曲线

```python
from layouttk import Layout, Layer, Region, design
from layouttk.curves import CurveMask

chip = Layout()
top = chip.add_cell("TOP")
library = design.Library(chip)

@library.component(revision="A")
def pad(cell, width=20):
    cell.add_region(Region.box((0, 0), (width, 40)), layer=Layer(1))

for i, w in enumerate((20, 30, 20)):
    top.add_reference(pad(w).cell, (i*100, 0))
assert len(library.manifest()) == 2
points = design.manhattan((0, 80), (200, 80), width=4,
                          obstacles=[((70, 60), (110, 100))], clearance=5)
chip.add_path("TOP", (2, 0), points, 4)
curve = CurveMask(([(0, 0), (0, 50), (50, 50), (50, 0)], [(50, 0), (0, 0)]))
print(curve.add_polygon(top, Layer(3), tolerance=1))
chip.write("design.oas")
```

参数应能序列化为 JSON，工厂逻辑改变时更新 revision。装饰器会在独立版图构建单元，函数可返回端口映射。缓存的定义应视为不可变。`design.connect(cell, left, right)` 可在截面与 DBU 一致的正交端口之间插入 PATH。需显式传入矩形障碍物。有限网格上以曼哈顿长度加每个拐角的 `bend_cost` 为代价，未检查光学最小弯曲半径。

CurveMask 支持相连的直线、二次与三次 Bézier 段、均匀非夹持三次 B 样条 `spline` 以及带符号曲率。`sample` 递归细分，将取整后的弦升到同阶，比较对应控制点的距离，直到满足 DBU 容差。此值在实数算术下界定同参数点的偏差，不能保证拓扑不变。用 `dumps` 和 `loads` 保留带版本的控制网，版图写出为多边形。尚不支持 SEMI P49 原生 MULTIGON 读写。

## Agent 任务

### 从空白生成 OASIS

将下列内容保存为 `design-job.json`，用 `layouttk-flow describe` 确认有 `generate` 操作。

```json
{"version":1,"operations":[{"op":"generate","spec":"在 7/0 层生成 3 列 2 行圆阵列，直径 80 nm，周期 200 nm"}],"output":"dots.oas"}
```

用 `layouttk-flow validate design-job.json` 检查字段，再运行 `layouttk-flow plan design-job.json` 在内存中编码并检查。核对 `report.results[0]`，将 `report.input_sha256` 填入任务顶层 `sha256`，再执行 `layouttk-flow run design-job.json`。摘要覆盖规范化的设计和图片字节。省略 `output` 时，run 也不会写文件。

任务只能有一个操作，不填 `cell`。生成任务拒绝重复的 JSON 字段。可以用 version 1 设计对象代替短句。仅在设计包含一个图片元素时，才用任务顶层的 `input` 指定 PNG/JPEG 文件，路径相对当前工作目录。非根放置次数和放置后的图形与文字总数默认上限各为 100 万。生成操作始终拒绝 `--replace`。MCP 下对应只读的 `layout_generate` 和按需启用的 `layout_generate_export`。

### 处理已有版图

将下列内容保存为 job.json。

```json
{"version":1,"input":"mask.oas","cell":"TOP","operations":[{"op":"optimize"},{"op":"audit","required_layers":[[1,0]]},{"op":"drc","rules":[{"op":"space","layer":[1,0],"minimum":30}]}],"output":"checked.oas"}
```

```sh
layouttk-flow describe
layouttk-flow validate job.json
layouttk-flow plan job.json
layouttk-flow run job.json
```

validate 检查结构和操作字段。plan 读取文件，估算放置记录数并返回 `input_sha256`。把摘要传入任务的 `sha256` 可拒绝过期输入。run 按顺序在内存中执行，路径相对当前工作目录。每个任务最多 100 步，默认 `limit` 为十万。省略输出可预演。写出前会重新打开临时文件，核对单元名和层对。目标已存在时需要 `--replace`，禁止覆盖输入。退出码 0 表示完成，1 表示错误，2 表示 audit、snap 或 DRC 未通过且未发布输出。请读取 `results`，doctor 和 diff 只报告观察结果。应把检查放在编辑之后。

repair、snap 和 optimize 作用于全库。所选 cell 决定查询与吸附前后比较的范围。snap 将存储坐标及重复步距吸附到 `grid_dbu` 的整数倍，半格远离零，保留线宽和半径。交付前复核差异。diff 必须独立运行，可传 `right` 和 `right_cell` 生成差异层。curve 的 `control` 为控制网对象。route 的矩形障碍物格式同上。

MCP 默认只读。除了元数据、审计、预检和比较，可调用 `layout_query`、`layout_measure`、`layout_drc`、`layout_doctor` 和 `layout_diff`，这五个工具会返回 `input_sha256`。只有显式设置 `--output-root DIR` 才启用 `layout_export`，参数为 `path`、`filename`、`input_sha256`，另可选 `cell` 和 `optimize`。输出须为该现有目录中的新文件名，不能覆盖文件或执行脚本。请使用操作期间保持稳定的可信本地目录。


## 预演与导出

在桌面应用中用「检查存储记录」扫描全部单元。「预演修复」对应 `layouttk repair mask.oas --simplify --deduplicate`，「预演优化」对应 `layouttk optimize mask.oas`。两项预演均保留当前打开的版图快照。

用 `{"path":"mask.oas","simplify":true,"deduplicate":true}` 调用 `layout_doctor`。检查 `report.examples` 和 `removed_duplicates`，确认重复引用是否有意保留。需要实际修复时，用 `--output-root DIR` 启动服务，将相同参数传给 `layout_export`，另附预演返回的 `input_sha256` 和新文件名 `filename`（如 `clean.oas`）。核对 `report.maintenance` 与预演报告。可选的 `cell` 会先提取指定单元及依赖。启用 `optimize:true` 时输出须为 OASIS。仅在启用优化且允许丢失别名时使用 `fold_cells:true`。

从 0.8.0 起，`layout_query` 的默认展开上限由服务端上限（通常为 100 万）调整为 10 万，与 Python 和 CLI 一致。可传入 `limit` 修改，实际生效值不超过服务端的 `--placement-limit`。
