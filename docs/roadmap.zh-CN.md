# layouttk 早期社区需求调研与路线图（0.1.2）

> 当前的[产品定位、能力差距与验收顺序](zh-CN/roadmap.md)以 0.5.1 为基线。下文保留早期调研和当时的计划。0.6.0 已提供独立的只读桌面查看器、测试图形、硅光器件和交付清单，并为 MCP 增加了格式预检和版图比较。

2026-11-29 · 基线为 layouttk 0.1.2，源码核对基点为 `82770d8`

CLI 以下载后在内网长期运行、由 Agent 宿主连接内部模型为主要部署场景。优先补齐可导入内网的版本化归档、本机帮助、双语示例和 Skill，并把公网出口关闭后的工作流纳入发行验收。详见[主流 CLI 的发布方式与离线调用](offline-cli-research.zh-CN.md)，实测基于 layouttk 0.2.0 的公开发行包。

简体中文和英文入门以版图工程师手头的任务为起点。先写清要准备哪些文件、复制哪条命令、要替换哪些值，以及怎样核对结果。抽层、裁片与核验的首个示例应能直接跟做。术语在首次用到时解释，参数和 API 细节留在参考手册。

**先让脚本查清版图内容、转换损失和版本差异，再让用户从内存装不下的版图中导出指定窗口。** 现有筛层已能显著降低保留少数图层的内存开销。同一密集层内取少量窗口依然需要改变文件处理方式。首批用户选掩模数据、芯片集成和仿真分析工程师，以裁片交付、版本核验和 ROI 数组作为任务完成的标志。[21 GB 筛层原帖](https://github.com/heitzmann/gdstk/issues/280) · [500 GB 裁片原帖](https://www.klayout.de/forum/discussion/2861/reading-huge-oasis-oom) · [命令行比较需求](https://www.klayout.de/forum/discussion/2274/how-to-use-klayout-command-line-to-compare-two-gds) · [物理像素窗口需求](https://www.klayout.de/forum/discussion/2625/how-can-i-convert-pix-buffer-into-a-numpy-array-format)

## 检索范围与证据用法

本轮读取三家上游公开 GitHub issue 和 PR 的索引及可用正文，覆盖开放和关闭状态。gdspy、gdstk 另取到索引所列的全部普通评论。KLayout GitHub 和论坛针对命中的工作流调取评论。版本基线为 gdspy 1.6.13、gdstk 1.0.2 和 KLayout 0.30.14。gdspy、gdstk 主仓库已归档，KLayout 仍有近期发布。[上一轮社区调研](community-needs.md) · [gdspy 仓库](https://github.com/heitzmann/gdspy) · [gdstk 仓库](https://github.com/heitzmann/gdstk) · [KLayout 发布记录](https://www.klayout.de/development.html) · [layouttk 0.1.2](https://pypi.org/project/layouttk/0.1.2/)

| 来源 | 公开索引与正文 | 调取的普通评论 | 围绕场景取回讨论 |
| --- | ---: | ---: | ---: |
| [gdspy GitHub](https://api.github.com/repos/heitzmann/gdspy/issues?state=all&per_page=100) | 199 issue、45 PR | 741，逐线程与索引计数一致 | 26 线程、108 评论 |
| [gdstk GitHub](https://api.github.com/repos/heitzmann/gdstk/issues?state=all&per_page=100) | 255 issue、81 PR | 941，逐线程与索引计数一致 | 54 线程、235 评论 |
| [KLayout GitHub](https://api.github.com/repos/KLayout/klayout/issues?state=all&per_page=100) | 1,487 issue、1,079 PR | 131，来自右列所选讨论 | 50 线程、131 评论 |
| [KLayout 论坛](https://www.klayout.de/forum/api/v2/discussions?limit=100&page=1) | 2,834 帖，2009-07 至 2026-11 | 332，来自右列所选讨论 | 56 帖、332 评论 |
| 合计 | **5,980 条索引，5,449 条有正文** | **2,145 条** | **186 个讨论、806 条评论** |

- GitHub 按分页链接读取，用 `pull_request` 字段区分条目，以项目和编号去重。KLayout 前 24 页用列表 API，触达速率上限后用 GitHub Search 查询 `repo:KLayout/klayout created:<=2018-09-17T19:20:59Z`，补齐最早区间共 167 条，和列表交叠一条。KLayout 论坛读取公开 API 的 29 页，用 `discussionID` 去重，选中讨论按 `/api/v2/comments?discussionID=…` 取回。论坛评论数以端点实际返回为准。
- 按标题、正文和可得评论检索。检索词包括 `OOM`、`layer filter`、`partial OASIS`、`multi_clip`、`DBU`、`off-grid`、`S_CELL_OFFSET`、`duplicate cell`、`layer mapping`、`XOR`、`BytesIO`、`NumPy`、`rasterize`、`wheel` 和 `property`。再查 Stack Overflow、gdsfactory、PHIDL、OpenROAD 和仿真工具的实际用法。[按层提取到表格](https://stackoverflow.com/questions/65565407/how-to-load-gds-file-into-pandas) · [gdsfactory 迁移 PR](https://github.com/gdsfactory/gdsfactory/pull/833) · [PHIDL 半格复现](https://github.com/amccaugh/phidl/issues/162) · [宏单元缺失报告](https://github.com/iic-jku/IIC-OSIC-TOOLS/issues/80) · [Tidy3D 导入 API](https://docs.flexcompute.com/projects/tidy3d/en/stable/api/_autosummary/tidy3d.Geometry.from_gds.html)
- 优先看说明任务、输入、失败步骤或变通方案的帖子。以用户报告建立场景，以维护者回复和已合并修复校准边界。同一现象的 issue、修复 PR 和论坛转述作为一项证据。选样用于发现约束和验收场景。KLayout 的其余评论、PR 行内评审、删除内容、私有支持记录和站外长尾超出覆盖范围。样本无法估算用户需求比例，发帖者自报资源数据仅适用于各自输入。本报告使用 AI 辅助检索与归纳。

<details>
<summary>重点讨论编号</summary>

- **gdspy** 6、13、36、42、43、78、106、107、114、128、134、137、145、153、156、161、163、169、180、194、195、208、224、232、233、238。
- **gdstk** 9、10、13、17、23、28、29、33、55、59、81、84、104、106、124、143、145、146、152、159、175、188、195、215、217、220、222、224、247、248、249、254、256、261、265、266、269、277、278、280、281、283、286、310、312、313、315、322、330、332、334、335、336、337。
- **KLayout GitHub** 370、527、540、586、592、738、1013、1030、1036、1095、1097、1189、1200、1281、1327、1415、1449、1472、1482、1636、1668、1707、1734、1743、1810、1853、1863、1864、1920、1952、1966、1983、2007、2066、2073、2077、2227、2320、2336、2337、2350、2384、2387、2468、2492、2506、2507、2508、2524、2554。
- **KLayout 论坛** 28、38、41、50、100、103、146、202、224、261、571、623、661、697、706、715、735、739、846、847、881、898、916、931、1014、1175、1307、1639、1727、1910、2057、2063、2072、2090、2146、2152、2193、2197、2205、2243、2246、2274、2311、2401、2408、2476、2526、2555、2563、2622、2625、2630、2694、2696、2799、2861。

</details>

## 用户实际要完成的工作

| 工作与优先级 | 公开证据与判断 | 0.1.2 的起点及缺口 |
| --- | --- | --- |
| **P0 · 看清现有版图，再选择读入范围** | gdspy 用户为避免对所有路径做轮廓化，只求一个 `(layer, datatype)`。gdstk 用户有 21 GB 筛层需求，也有人只想列出某个 cell 使用的层。KLayout 论坛用户希望只加载大 OASIS 的一个子单元。筛层、查层清单和按根解码各有不同成本。[gdspy #128](https://github.com/heitzmann/gdspy/issues/128) · [gdstk #280](https://github.com/heitzmann/gdstk/issues/280) · [#312](https://github.com/heitzmann/gdstk/issues/312) · [KLayout 论坛 #2146](https://www.klayout.de/forum/discussion/2146/loading-a-partial-oasis-file) | `inspect` 先完整读入再生成摘要。`extract`、`Layout.read` 在解码时筛层，根依赖闭包在读完后保留。先做按单元查直接层、递归层和紧凑重复计数的低内存文件摘要。 |
| **P0 · 查出导出损失，确认两个文件的差异** | 奇数 DBU 路径宽度的报告要提早发现 OASIS 交付问题。另一份样本用 `strmxor` 和 GUI XOR 得到不同结果，维护者指出两个入口的网格策略不同。用户还要求以不同的层映射比较两个文件。[KLayout #1095](https://github.com/KLayout/klayout/issues/1095) · [#1743](https://github.com/KLayout/klayout/issues/1743) · [论坛 #2476](https://www.klayout.de/forum/discussion/2476/xor-between-2-gds-using-python-with-different-layer-mapping-for-gds-files) · [XOR 与 Diff](https://www.klayout.de/forum/discussion/100/xor-vs-diff-tool) | `check --json` 有字段级预检，`analysis.compare_layouts()` 可比定义、放置材料及元数据。CLI 缺少文件级比较入口。先做根、层和网格口径明确的结构化报告。 |
| **P0 · 保住回读语义与安装路径** | 短 PATH、模态复用、引用阵列和相邻属性值都曾造成读写差异。KLayout 有相邻大整数以及相同数值的整数和实数被合并为同一个重复值的案例。另有 KFactory 用户因长属性字符串无法回读。gdstk 用户因构建依赖受限需要 wheel。[gdstk #266](https://github.com/heitzmann/gdstk/issues/266) · [#277](https://github.com/heitzmann/gdstk/issues/277) · [#283](https://github.com/heitzmann/gdstk/issues/283) · [AREF #334](https://github.com/heitzmann/gdstk/pull/334) · [KLayout #2320](https://github.com/KLayout/klayout/issues/2320) · [#2507](https://github.com/KLayout/klayout/issues/2507) | Rust、Python、CLI 共享编解码与严格检查，已有独立读回和三平台 wheel。将新增可共享输入持续纳入格式测试语料，核对相邻属性类型、长载荷、前向名字和写失败时目标文件保留。 |
| **P1 · 按窗口交付装不下的版图** | 大于 500 GB 的发帖者最终要用 `multi_clip` 生成小 OASIS。维护者指出密集单层需要不同于逐层读的办法。较早的 `multi_clip` 讨论说明空窗、重复窗和输出顺序会影响下游。40 GB 峰值的 XOR 案例后来有显著改善，显示内核也可能是主要成本。[论坛 #2861](https://www.klayout.de/forum/discussion/2861/reading-huge-oasis-oom) · [#898](https://www.klayout.de/forum/discussion/898/huge-oasis-processing) · [#916](https://www.klayout.de/forum/discussion/916/wrong-order-of-multi-clip) · [KLayout #1636](https://github.com/KLayout/klayout/issues/1636) | `query_window`、`clip_windows` 在已解码的 `Layout` 上工作，并裁减部分阵列候选。缺口是按窗口规划读入和附带资源预算的文件到文件裁片。 |
| **P1 · 把坐标或物理尺寸确定的 ROI 交给 Python** | gdspy 与 KLayout 都有用户询问如何提取指定层坐标到数组。KLayout 的像素讨论进一步要求指定版图区域和物理像素间距，输出直接交给下游函数。无显示节点转 PNG 和像素面积覆盖率也有具体用户。[gdspy #42](https://github.com/heitzmann/gdspy/issues/42) · [KLayout 论坛 #2694](https://www.klayout.de/forum/discussion/2694/how-to-read-polygons-from-gds-into-numpy-arrays) · [#2625](https://www.klayout.de/forum/discussion/2625/how-can-i-convert-pix-buffer-into-a-numpy-array-format) · [#2563](https://www.klayout.de/forum/discussion/2563/converting-oasis-file-to-png-image-file) · [#2630](https://www.klayout.de/forum/discussion/2630/how-to-use-the-rasterize-function-to-render-a-specified-area-of-a-gds-file) | `PolygonBatch`、`raster.to_mask`、`write_png` 和内存文件读写已可用。先把真实 ROI、单位、坐标系和产物验证写进示例。像素面积覆盖率需要独立的采样契约。Tidy3D 现有直接导入使用 gdstk 类型，可先用文件交换。 |
| **P2 · 合并多份 IP，处理冲突与层表** | 同名不同定义和缺失宏会影响整合。KLayout 有用户合并约 30 GB OASIS 时遇到 OOM，也有人依维护者指导保留压缩阵列，缩小了 `copy_tree` 的成本。gdstk 另有读入时映射图层的请求。[gdsfactory #2688](https://github.com/gdsfactory/gdsfactory/issues/2688) · [IIC-OSIC-TOOLS #80](https://github.com/iic-jku/IIC-OSIC-TOOLS/issues/80) · [KLayout 论坛 #1727](https://www.klayout.de/forum/discussion/1727/merge-gds-oasis-files-using-copy-tree-is-very-slow) · [#2408](https://www.klayout.de/forum/discussion/2408/run-out-of-memory-while-merging-multiple-oasis-files) · [gdstk #175](https://github.com/heitzmann/gdstk/issues/175) | Python、Rust 已有依赖导入、冲突策略、重网格和同步层映射。先验证两份 IP 的小样本和改名结果，再决定是否将读取期层映射或多文件预检暴露给 CLI。 |
| **P2 · 降低压缩、布尔和分段写出的成本** | 用户希望保住原 OASIS 体积，也希望释放每个已写完的大单元。gdspy 的衍射光栅案例把瓶颈定位到查看器，并找到了无需展开的紧凑阵列构造方式。gdstk 密集孔案例的耗时会随调用方式和输出改变。[gdstk #248](https://github.com/heitzmann/gdstk/issues/248) · [#281](https://github.com/heitzmann/gdstk/issues/281) · [KLayout 论坛 #2555](https://www.klayout.de/forum/discussion/2555/multi-step-oasis-stream-file-writer) · [gdspy #153](https://github.com/heitzmann/gdspy/issues/153) | 已有紧凑重复及 GDS 逐单元写入入口。先量化解压、复制、展平、布尔、轮廓合并和编码的各阶段成本。用可复现样本决定是否引入重复发现、OASIS 分段输出或更改几何内核。 |

### 竞品已有能力

KLayout 提供无 GUI 的 `klayout.db`、读入筛层、层映射、内存窗口裁切和批处理比较。测试 0.30.14 时应使用适合文件任务的入口和选项，例如 `Layout(False)`、`LoadLayoutOptions.set_layer_map()` 和 `strmxor`。gdstk 也提供 GDS 读时筛层及原始单元写入。layouttk 的机会是把**显式 DBU、结构化交付报告和可预算的文件级局部处理**组合成可独立核验的脚本。用户也提出过嵌入式或无图形解析库的需求，相关帖子中的 DXF 转换超出当前布局格式范围。[KLayout Python 包](https://www.klayout.org/klayout-pypi/) · [读入选项](https://www.klayout.de/doc/code/class_LoadLayoutOptions.html) · [Layout API](https://www.klayout.de/doc/code/class_Layout.html) · [独立解析库请求 #1983](https://github.com/KLayout/klayout/issues/1983) · [gdstk GDS reader](https://heitzmann.github.io/gdstk/library/gdstk.read_gds.html) · [嵌入应用与筛层讨论](https://github.com/heitzmann/gdstk/issues/280)

## 路线图

0.2.0 已交付 `dbu_nm`、文件清单、同网格交付核验和有预算的平坦裁片。支持多个窗口以及多层解码筛选。下一步优先评估紧凑阵列的窗口剪枝、保层级裁片与显式层映射，并以硅光器件的端口、窄缝和多层交付样本验收。[命令行说明](zh-CN/command-line.md) · [硅光专项调研](zh-CN/silicon-photonics.md)

按交付错误的后果、已有代码复用程度和独立验收成本确定顺序。下表保留各阶段的工作范围和目标。更大输入的性能线仍待实测。已有接口见[命令行参考](en/command-line.md)和[Python API](en/python-api.md)。

| 里程碑 | 交付 | 退出条件 |
| --- | --- | --- |
| **0.2 · 文件清单与交付核验** | 增加按根和层查询的轻量清单入口，扫描时累计形状层、文字层、引用与重复计数。在现有预检旁提供命令行比较，复用 Python 的比较语义，评估把共享计算放入 Rust。 | 原 `inspect` 和 `check --json` 的参数、输出及退出行为兼容。双根共享子单元、斜阵列、空定义和缺失引用的结果对得上手算与独立读回。比较覆盖时间戳、标签、属性类型、层级、几何改变和不兼容网格。自动化能区分相同、存在差异与无法完成比较。 |
| **下一里程碑 · 从大文件生成裁片** | 先在 GDSII 和平坦单层 OASIS 验证，再覆盖复杂层级。起步输出根坐标中的填充材料，按窗口 ID 报告空窗和重复窗。保层级模式单独验证落窗内的子树复用、跨边界裁剪以及文字与属性语义。 | 与小样本参考结果逐层零容差 XOR。覆盖跨窗孔洞、镜像/旋转、斜阵列、仅边界接触、空窗和输入顺序。固定命中输出，测量不同规模输入的 RSS、磁盘临时空间、扫描次数和耗时；超预算给出结构化诊断。 |
| **随后 · 根选择与多文件集成** | 比较顺序重扫、临时索引和可验证偏移的成本，依据裁片原型选择可复用的处理方式。给 `import_cells`、`remap_layers` 补两份文件的预检、映射和集成示例，再评估 CLI 需求。 | 根选择与全读后提取一致，并给出排除大型无关子树前后的分配或 RSS。验证同名不同定义、二级共享子树、未解引用、层互换、文字、不同 DBU。清单记录来源和最终名称，写出失败保留旧目标。 |
| **贯穿各阶段 · Python 与 agent 工作流** | 先交付三条可运行示例。gdspy/gdstk 指定层提取与迁移、KLayout 对照交付，以及 ROI → NumPy 掩膜 → OASIS/PNG。skill 复用成熟入口。MCP 暴露具备类型、结构化结果和路径预算的操作。 | 干净环境可完成安装、读取、导出和独立核验。数组的形状、dtype、共享及孔洞语义得到验证。ROI 与整图在同一像素网格上逐像素相等。agent 任务核对输入、返回码、结构化结果与产物。 |

### 下一次迭代的三个工作包

1. **轻量清单。** 在现有解码路径上做扫描原型。更新 OASIS 模态、名称表和校验状态后累计所需字段。沿引用图聚合递归层集合，分别输出直接层与递归层。给出存储记录数、逻辑实例数和发现的外部引用，计数遇溢出时明确报告。以双根阵列、IHP GDS 及现有 1/10 GiB 生成器作对照。[层级测试](../tests/test_hierarchy.py) · [基准脚本](../scripts/benchmark_layouts.py)
2. **文件级比较。** 先支持同 DBU 的两个文件、明确的两个根和可选层。分别列出放置几何差异面积和结构、属性差异。跨网格时由调用者选择目标 DBU 和舍入策略，报告记录这些选项，便于重放。通过标签、属性和紧凑重复的诊断用例，再评估差异版图输出与层映射参数。[现有比较测试](../tests/test_analysis.py) · [DBU 比较反例](https://github.com/KLayout/klayout/issues/1743)
3. **裁片基准和原型。** 用两组规模阶梯，一组是平坦密集单层 CBLOCK，一组是紧凑重复加少量跨窗子树。各组固定窗口与命中输出，加入分散窗口和密集重叠窗口。比较全读加 `clip_windows`、KLayout 对应方式和候选原型。量化解码、窗口候选、展开、裁剪和写出成本后确定实现。平坦文件先测顺序消费。层级文件先测首遍建索引和窗口计划、次遍按需读取。普通文件偏移无法直达 CBLOCK 内部记录，严格模式偏移须验证。复杂输入可回退到顺序扫描或有预算的暂存。[OASIS 严格偏移修复](https://github.com/KLayout/klayout/issues/1482) · [Windows 大偏移 #2073](https://github.com/KLayout/klayout/issues/2073) · [CBLOCK 解压讨论](https://github.com/KLayout/klayout/pull/2468)

### 可量化的验收

- **正确性。** 在固定网格上用 KLayout 独立读回并逐层 XOR，再核对 cell 图、TEXT、紧凑重复和保留的属性类型、顺序及字节。允许折线化或舍入的步骤报告容差、目标网格与受影响字段。检查失败后原目标文件字节不变。裁片清单至少有窗口 ID、根、请求窗口、DBU、输出路径、状态及写出时舍弃的语义。每份输出独立原子写入，报告标识部分完成和超预算。
- **性能。** 既有 1 GiB 与 10 GiB OASIS 基准固定命中 10,364 条 PATH，边读边筛的峰值 RSS 分别为 51.3 与 50.4 MiB，属于单 cell 合成输入。新原型的测量目标是命中输出固定、输入增大十倍时 RSS 不超过小档 1.5 倍。另统计索引、窗口重叠、输出和临时空间。索引或输出增长的场景记录其成本。公开输入 SHA-256、DBU、存储及逻辑规模、压缩分布、选择率、环境和多次运行数据。[现有基准与复现](benchmarks.md)
- **采用。** 记录三次从干净环境完成的运行、两次由他人复现的提取和一份外部可验证样本。记录哪一步仍需要复制脚本、改层表或人工查看。实际完成次数衡量采用，下载量作为传播数据。[首批用户试用方案](adoption-plan.md)

## 待取得进一步证据

- **GPU 几何和分布式处理。** 先获得可公开复现的热点、CPU 基线和包含传输及写出的端到端成本。用 500 GB 自报场景设计裁片方案，支持规模以实际测试过的输入、压缩和输出条件表述。[GPU 请求](https://github.com/heitzmann/gdstk/issues/310) · [超大 OASIS 场景](https://www.klayout.de/forum/discussion/2861/reading-huge-oasis-oom)
- **OASIS.CL / MULTIGON。** 延续项目原决定，取得可获取的具体 SEMI P49 版本和可独立读回的样本后安排。每类曲线验证控制点、闭合和折线误差。[SEMI P49](https://store-us.semi.org/products/p04900-semi-p49-specification-for-experimental-curvilinear-multigon-extension-to-semi-p39) · [社区讨论](https://www.klayout.de/forum/discussion/2193/curvilinear-oasis-format)
- **更多格式、完整 GUI、DRC/LVS 和 PDK 工作流。** 文件交付和 Python 几何分析继续作为产品范围。通过 KLayout、仿真器和 PDK 工具消费 GDSII/OASIS 成果。用可运行示例观察轻量解析、光子 PCell 和缓存工作流的采用，再判断是否扩展格式或对象接口。[KLayout 独立解析请求](https://github.com/KLayout/klayout/issues/1983) · [光子参数缓存场景](https://github.com/KLayout/klayout/issues/2337) · [Tidy3D 导入示例](https://docs.flexcompute.com/projects/tidy3d/en/v2.12.0/faq/docs/faq/how-do-i-import-a-structure-from-a-gdsii-file.html)
