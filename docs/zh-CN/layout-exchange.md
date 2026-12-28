# 框出分光器，改动反相器的一个顶点

以下步骤使用 layouttk 0.10.0。全程在本机完成，请保留版图原件、配套图层表、报告和输入摘要，用空目录接收新文件。

| 想做的事 | 结果长什么样 |
| --- | --- |
| 发给同事一张分光器局部图 | [多层 SVG](https://github.com/zwh42/layouttk/blob/main/docs/downloads/splitter/splitter.svg)、[图层设置](https://github.com/zwh42/layouttk/blob/main/docs/downloads/splitter/ports.lyp)、[图形数量和摘要](https://github.com/zwh42/layouttk/blob/main/docs/downloads/splitter/review.json) |
| 把一个角向右移 10 nm | [改点请求](https://github.com/zwh42/layouttk/blob/main/docs/downloads/vertex/edit.json)、[KLayout 差异标记](https://github.com/zwh42/layouttk/blob/main/docs/downloads/vertex/change.lyrdb)、[五种入口的核验记录](https://github.com/zwh42/layouttk/blob/main/docs/downloads/vertex/review.json) |
| 只改第二个分光器 | [实例路径和坐标](https://github.com/zwh42/layouttk/blob/main/docs/downloads/instance/edit.json)、[改后视图](https://github.com/zwh42/layouttk/blob/main/docs/downloads/instance/placement.svg)、[逐层核验](https://github.com/zwh42/layouttk/blob/main/docs/downloads/instance/review.json) |
| 交给另一套版图系统 | 另存 GDSII 或 OASIS，核对清单、记录变化和文字语义 |

## 用两份公开版图跑三个例子

在项目根目录使用 Rust 1.95 或更高版本、Python 3.11 或更高版本。建议建独立环境，Windows 用 `.venv\Scripts\activate` 激活。可选的 drc 依赖提供 KLayout 独立读器，mcp 依赖提供本机标准输入输出服务。

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install ".[drc,mcp]"
cargo build --release --locked --bin layouttk
cargo build --release --locked --manifest-path desktop/engine/Cargo.toml
```

下面用 POSIX 路径，Windows 请用对应 `.exe`。将 `target/release` 放在 PATH 开头，或者直接指定二进制文件路径。桌面应用独立打包，仓库内可查[两份原始版图和许可](https://github.com/zwh42/layouttk/tree/main/tests/fixtures/public_layouts)。

```sh
python examples/public_layouts/svg_clip.py splitter \
  --cli target/release/layouttk --flow layouttk-flow \
  --engine desktop/engine/target/release/layouttk-engine
python examples/public_layouts/polygon_edit.py vertex \
  --cli target/release/layouttk --flow layouttk-flow \
  --engine desktop/engine/target/release/layouttk-engine --mcp
python examples/public_layouts/instance_edit.py instance \
  --cli target/release/layouttk --flow layouttk-flow \
  --engine desktop/engine/target/release/layouttk-engine --mcp
```

每次指定新目录。省略各个客户端参数，就可以仅用 Python 跑例子，改点样例仍会用 KLayout 复核。查看输出中的 `review.json`，保留源文件许可和修改说明。改过的反相器仅供学习，未经工艺验证和时序表征。

## 鼠标框选三层，导出一份 SVG

1. 打开 `openebl-mzi.oas`，选中 `EBeam_LukasChrostowski_MZI`。在图层搜索框粘贴 `1/0 1/10 1/99` 并按回车，核对这三个可见层。也可以加载 `ports.lyp`。斜线后表示数据类型或文字类型。
2. 放大输入端的分光器。选工具栏的**框选 SVG**，或按 macOS 的 ⌘3、Windows 和 Linux 的 Ctrl+3。按住鼠标左键沿任一对角线拖动。框上会显示物理尺寸，四条边向外取整到 DBU。按 Esc 取消。
3. 松开鼠标，选择新的 `.svg` 文件。默认带文字和深色背景。放进幻灯片可以使用透明底。需要去掉文字时请关闭标签导出，默认隐藏的重叠标签在文件里仍然可读，外发前请检查内容。

按 **⌘J 或 Ctrl+J**，粘贴 `--window=53000,121000,108000,151000`，选「缩放到选区」或「导出 SVG」。输入框也接受 SVG 的 `data-window-dbu` 中四个空格分隔的数值。顺序是当前单元左下角 X、Y，再到右上角 X、Y。数据库单位称为 DBU，这份文件中 1 DBU 为 1 nm。桌面端与下面的 CLI 都使用整数 DBU。

```sh
src=tests/fixtures/public_layouts/openebl-mzi.oas
cell=EBeam_LukasChrostowski_MZI
layouttk view layers "$src" review.lyp --layer 1/0 --layer 1/10 --layer 1/99
layouttk view svg "$src" review.svg --cell "$cell" \
  --window=53000,121000,108000,151000 --lyp review.lyp --format json
```

预期尺寸为 55 × 30 µm，保留框内空白，`viewBox="0 0 55000 30000"`。三个图层组中有 32 条路径、2,042 个顶点和 8 个标签，其中 4 个重叠标签放在初始隐藏的 **Dense labels** 子组。每个图层都有独立标识，例如 `layer-1-10`。根节点记录原始窗口和 DBU 比例。SVG 横坐标为 `x - x0`，纵坐标为 `y1 - y`。导出会查询层级索引，按窗口裁剪放置后的几何。屏幕网格、光标、抽稀预览和阵列外框都不写入。交付可加工的版图片段时请用 `layouttk clip`，需要保留合适的子树时加 `--keep-hierarchy`。

KLayout 的数字图层表 `.lyp` 可以带入名称、RGB 颜色及可见性，也会考虑父组是否隐藏。请核对匹配数量。未列入表内的版图层仍然可见，显式指定的图层列表会覆盖表中的可见性。支持上限 4 MiB、单视图、单来源的数字图层，例如 `1/0@1`、`1/0@*`。有歧义的重复项、通配图层号和 DTD 会被拒绝。填充图案、多标签页和工艺规则不会完整往返。图层显示设置不改变流文件的层号。

批量导图时可在 Python 中复用一次索引快照。修改源版图后需重建快照。把输出路径传成 `None` 可计算同一份报告而不写文件。

```python
from layouttk import Layout, SvgClipIndex, write_layer_view, write_svg_clip

db = Layout.read("tests/fixtures/public_layouts/openebl-mzi.oas")
view = write_layer_view(db, "repeat.lyp", layers=[(1, 0), (1, 10), (1, 99)])
index = SvgClipIndex(db)
options = dict(cell="EBeam_LukasChrostowski_MZI", lyp="repeat.lyp",
               window=((53000, 121000), (108000, 151000)))
plan = write_svg_clip(index, None, **options)
saved = write_svg_clip(index, "repeat.svg", lyp_sha256=plan["lyp_sha256"], **options)
assert plan == saved and saved["paths"] == 32
```

在 CLI 上加 `--transparent`、`--no-labels` 可只导出几何并使用透明背景。省略 `--window` 保留原有的自动适配整图模式。框选时曲线容差默认 0.25 DBU，每次最多处理 10 万个对象、50 万个顶点、4,096 层、2 MiB 文本和 100 万次遍历访问。未知层、空选层、窗口内没有可导出内容或超限都会报错。可以缩小窗口或少选几层，避免误用不完整图形。

## 画多边形，选中后用 Q 改点

打开 `sky130-inv.gds`，显示 `65/20`，选**检查**，点击上方的有源区矩形。如果有重叠就按空格轮换，直到检查器显示 `sky130_fd_sc_hd__inv_1` 和记录 13。记录序号从零开始，其他类型的记录也参与计数。版图有增删或经过重新编码后，请重新查询序号。

* 按 **Q** 打开源单元局部坐标。点击预览图的第 **3** 个点。把 X 从 `1010` 改为 `1020` DBU，Y 保持 `2485`，再点应用。这份文件中也可将单位切为 µm，把 `1.010` 改为 `1.020`。仅当网格可以精确表示为受支持的整数皮米时才提供 µm 输入。离网格的数值会提示修正。
* 按 **P** 在当前单元添加多边形。先核对图层，再逐点点击。按住 Shift 约束水平或竖直边，Backspace 撤掉上一个点。点击起点、双击或按回车完成，Esc 放弃草稿。
* 按 **Q** 也可插入或删除顶点。支持 3 至 8,190 个顶点的单一简单轮廓，程序自动闭合。请避免重复点、折返、自交和非相邻边接触。看到阵列外框时先放大。路径、阵列外框、孔洞和文字不作为普通多边形改点。
* 按 **Delete** 删除选中的多边形及附属属性。⌘/Ctrl+Z 撤销，⌘/Ctrl+Shift+Z 重做，⌘/Ctrl+S 另存副本。会话历史上限为 64 步和 16 MiB，长时间编辑请分阶段保存。

**改一个定义会影响所有引用。** 替换点坐标会保留原有图层、重复结构和附属属性。要保留其他放置，请选「仅此处」。选择「所有实例」后，屏幕外的放置也会改变。保存版图副本会包含隐藏图层，保留原文件。

```sh
inv=tests/fixtures/public_layouts/sky130-inv.gds
layouttk query polygon "$inv" --cell sky130_fd_sc_hd__inv_1 --element 13
layouttk edit "$inv" docs/downloads/vertex/edit.json changed.gds
layouttk query markers "$inv" --lyrdb docs/downloads/vertex/change.lyrdb
```

在 Python 里把原始有序点列保留为写入前的核对条件。编辑会直接修改 `db`。新增使用 `action="add"` 加单元、图层和点列，删除使用 `action="delete"` 加单元、记录序号、图层和预期原点列。

```python
from layouttk import Layout, review_markers, write_svg_clip

db = Layout.read("tests/fixtures/public_layouts/sky130-inv.gds")
cell = "sky130_fd_sc_hd__inv_1"
poly = db.polygon_info(cell, 13)
assert not poly["referenced"] and not poly["repeated"]
new = [p[:] for p in poly["points"]]
new[2][0] += 10
db.edit_polygon(dict(action="replace", cell=cell, element=13,
                     layer=poly["layer"], expected=poly["points"], points=new))
db.write("vertex-copy.gds")
page = review_markers(db, "docs/downloads/vertex/change.lyrdb")
hit = page["locations"][0]
box = hit["window"]
write_svg_clip(db, "location.svg", cell=hit["cell"], layers=[(65, 20)],
               window=[box[:2], box[2:]])
```

[改点样例](https://github.com/zwh42/layouttk/blob/main/examples/public_layouts/polygon_edit.py)用 KLayout 独立读取前后两份版图，逐层计算异或。只有 65/20 发生变化，三角形差异的面积是 5,000 DBU²，即 0.005 µm²。其余 21 个层和 8 个文字标签一致。生成的 `change.lyrdb` 可用 KLayout 打开，也可在 layouttk 里**加载标记**。使用报告前请核对版图版本。

## 只改第二个分光器

回到 SiEPIC 干涉仪顶层，只显示 `68/0`。按 ⌘J 或 Ctrl+J，缩放到 `75000,120000,100000,150000`，在 (87.4, 132) µm 附近选中矩形。按 **Q**，保留 **仅此处**，将第 3 个顶点的 Y 从 3500 改为 3600 DBU。选择 **所有实例** 则两个分光器都会改变。按 Delete 也能只删一处。若没有单独修改的选项，请取消并从未被引用的顶层单元重新点选真实轮廓。

同样的操作可以由程序执行。先从空间查询中选定放置路径，再读取原始有序点列。此例的路径是 `[["EBeam_LukasChrostowski_MZI",4,1],["ebeam_y_1550",5,0]]`。每一项依次是单元名、记录序号、重复项序号，序号从 0 开始。表格中的坐标在重复偏移和上层变换之前。

```sh
src=tests/fixtures/public_layouts/openebl-mzi.oas
layouttk query select "$src" --cell EBeam_LukasChrostowski_MZI \
  --kind polygon --source ebeam_y_1550 --layer 68/0 \
  --window=80000,128500,94800,135500
layouttk query polygon "$src" --cell ebeam_y_1550 --element 5
layouttk edit "$src" docs/downloads/instance/edit.json single.oas
```

```python
from layouttk import Layout, spatial

db = Layout.read("tests/fixtures/public_layouts/openebl-mzi.oas")
top, device = "EBeam_LukasChrostowski_MZI", "ebeam_y_1550"
hits = spatial.select(db, cell=top, source=device, kind="polygon", layers=[[68, 0]],
                      window=[[80000, 128500], [94800, 135500]])
assert hits["count"] == 1 and not hits["truncated"]
path = hits["records"][0]["path"]
src = db.polygon_info(device, 5)
points = [xy[:] for xy in src["points"]]
points[2][1] = 3600
change = dict(action="replace", cell=device, element=5,
              layer=[68, 0], expected=src["points"], points=points)
result = db.edit_polygon_at(change, path)
assert result["created_cells"] == ["ebeam_y_1550_U1"]
db.write("instance-copy.oas")
```

程序从第一个共享分支开始复制通向该图形的单元。规则阵列拆成被选项和最多四块剩余阵列。保留形状和引用属性。路径限 1 至 64 步，复制预算 16 MiB。替换返回新路径，删除返回空值。添加多边形仍针对整个定义。修改后重新查询，记录序号和单元名可能改变，旧标记也需要复核。

[完整核验记录](https://github.com/zwh42/layouttk/blob/main/docs/downloads/instance/review.json)中，五个入口写出的文件逐字节相同。KLayout 独立读回，单元从 20 个增到 21 个。8 层中仅 `68/0` 增加一块 0.74 µm² 的三角形，159 个文字及位置全部一致。单独分离并不会验证器件功能或工艺规则。

在 Flow 的 `convert` 操作中把这条路径作为 `occurrence` 与 `polygon_edit` 一起传入，任务的 `cell` 必须是路径起始单元。MCP 先取 `layout_query` 的记录路径，`layout_check` 和 `layout_export` 都要传同一条 `occurrence`、同一份 `polygon_edit`。检查 `instance` 返回的新单元和拆分组数。单实例操作不能同时设置 `confirm_shared=true`。

## 从验证标记定位回版图

接受不超过 8 MiB 的 KLayout UTF-8 XML 报告。从矩形、多边形、边和边对提取局部 µm 坐标，向外取整得到 DBU 边界。`window` 含边距，线和点也能显示。四个坐标都属于报告指定的单元，多次引用同一子单元时也回到相应定义。若报告声明的顶层在版图中不存在，导入会失败。无法匹配的单元、未支持的值和无法定位的条目分别计数。空白页不能证明 DRC 通过。

`offset` 从零开始数可定位条目。默认每页 128 项，最多 512 项。按 `next_offset` 翻页，直到返回空值。`item` 是原报告内从 1 开始的序号。Python、Flow 和 MCP 可用 `lyrdb_sha256` 固定跨页版本。定位时保留图层可见性，框图前请打开相关图层。

## 与其他 EDA 工具交换

* **OASIS 转 GDSII**。先用严格模式预检。公开 MZI 有 26 处图形重复、3 处引用重复无法直接表达。只有指定预算才会展开这些记录。上限 87 时拒绝，88 时成功，可直接表达的阵列仍然保留。预算约束新生成的替代记录总数，另有 128 MiB 展开保护。
* **GDSII 转 OASIS**。反相器的 8 个标签带局部变换，其中 7 个有非默认排版。严格预检会指出不兼容项。接收方仅需要字符串和锚点时才使用 `--oas-text-anchors`，并查看 `text_changes`。该选项去掉不支持的局部排版、变换、描边宽度和路径类型，保留锚点、字符串、重复、属性和上层放置。若交付要求文字外观一致，请保留原格式。
* **压缩流文件**。读取依文件头判断外层 gzip，写入按 `.gds.gz` 或 `.oas.gz` 后缀启用。解压输入上限 512 MiB。OASIS 内部压缩和 GDS 原始字节偏移另行处理，按字节定位请用未压缩文件。

```sh
layouttk check "$src" --to gds --expand-repetitions 88 --format json
layouttk convert "$src" mzi.gds.gz --expand-repetitions 88 --format json
layouttk check "$inv" --to oas --oas-text-anchors --format json
layouttk convert "$inv" pins.oas --oas-text-anchors --format json
```

在接收工具中核对单元、物理单位、引用、图层用途、文字和属性。MZI 实验中 `geometry_equal` 为真，`stored_equal` 为假。严格验证报错仍需人工检查，几何异或为空也不能证明连接关系正确、工艺规则通过或掩模可交付。

## 让 Agent 重复这次审阅

将以下作业保存为 `splitter.json`。先运行 `layouttk-flow plan splitter.json`，把返回的 `input_sha256` 写到作业顶层的 `sha256` 字段。再运行 `layouttk-flow run splitter.json`，使用新输出路径。若应用图层表，在操作内填写 `lyp` 并固定返回的 `lyp_sha256`。

```json
{
  "version": 1,
  "input": "tests/fixtures/public_layouts/openebl-mzi.oas",
  "cell": "EBeam_LukasChrostowski_MZI",
  "output": "flow.svg",
  "operations": [{
    "op": "svg",
    "window": [[53000, 121000], [108000, 151000]],
    "layers": [[1, 0], [1, 10], [1, 99]]
  }]
}
```

单独使用 `polygon` 和 `element` 查询点列，或用 `markers` 和 `lyrdb` 查询标记，两者均无需输出路径。`layers` 操作写出显示设置。单条 `convert` 可带一个 `polygon_edit` 或一个 `label_edit`，以及适用的格式转换选项。改名时填写 `cell`、`element`、`expected`、`text`，核对所有共享放置。

用 `layouttk-mcp --root /absolute/input` 启动只读工具。指定另一个已存在的目录 `--output-root /absolute/review` 后允许新建文件。输入路径限于输入根目录内，输出用不带目录的新文件名。

1. 调用 `layout_layers` 或 `layout_markers`，再用 `path`、`cell`、`svg_window`（两个角）及 `layers` 请求 `layout_svg`。核对两次 `input_sha256` 一致。预览只返回报告，无需向对话传输整个矢量文件。
2. 调用 `layout_export`，填入已核对的参数、`input_sha256` 和新 `.svg` 文件名。使用 `lyp` 时还需提供审核过的 `lyp_sha256`。文件发生变化就重新预览。
3. 改点时先用 `layout_polygon` 读取，带 `to` 和 `polygon_edit` 调用 `layout_check`。若 `shared_polygon` 为真，核对全部放置，明确允许后才在导出时设置 `confirm_shared=true`。用同一份编辑请求和输入摘要另存新文件，再独立读回。

[仓库 Skill](https://github.com/zwh42/layouttk/tree/main/.agents/skills/layouttk)提供 Agent 操作说明。[行业调研](https://github.com/zwh42/layouttk/blob/main/docs/zh-CN/industry-workflows.md)列出产品手册、源码和论坛讨论。
