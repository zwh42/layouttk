# GDSII 与 OASIS 工程工作流调研

调研日期为 2026 年 12 月 27 日。面向从版图设计、流片集成到掩模数据准备的交接点。下文的“本次实现”指layouttk 0.11.0，下载历史版本前请先查该版本的说明。

**先把一小块版图从问题现场带到下一位工程师手中。** 例如，审图人发现波导分叉处可疑，框选 55 × 30 µm 并发送一个能逐层开关的 SVG。接收人可以根据单元、窗口和图层复现视图，需要跑几何分析时再从同一版图裁出 GDSII 或 OASIS。两人还要能确认源文件版本、图层用途与坐标都相同。[操作与可运行示例](layout-exchange.md) · [桌面操作](desktop.rst)

## 证据如何取舍

按“打开慢、选层截图、按坐标裁剪、导入后缺失、编辑实例、文件体积、压缩、DBU、文字、掩模写入机和自动化”检索。优先查厂商资料和格式文档，再看 KLayout、Cadence、OpenROAD、GitHub 及 Reddit 上的具体问题。区分提问、回复中的排查建议、提问者确认的结果与本仓库复现。保留旧帖是为了寻找回归用例。帖子不能估算问题发生率，旧版故障也不能直接归于当前版本。商业功能取自公开资料，未取得商业许可开展同机对跑。本文不按宣传中的倍速或缺少输入条件的内存数字排名。

## 工程师实际上在用什么

| 工具或工作环节 | 值得借鉴的能力 | 对 layouttk 的含义 |
| --- | --- | --- |
| [KLayout 查看与编辑模式](https://www.klayout.de/doc/manual/edit_mode.html)、[层级操作](https://www.klayout.de/doc/manual/hier_ops.html)、[图层视图](https://www.klayout.de/doc/manual/layer_views.html) | 只读浏览控制资源占用，在层级中操作时能区分定义与实例，并可以复用图层视图。 | 打开文件后保持源快照。全库副本与局部图片有不同的作用域。修改标签前展示单元与元素序号。 |
| [Siemens Calibre DESIGNrev 产品资料](https://static.sw.cdn.siemens.com/siemens-disw-assets/public/3MRGFHzgrLJpIxXSAQ0ktt/en-US/82853_Siemens%20SW%20Calibre%20DESIGNrev%20FS%2082853%20F.pdf)、[Synopsys IC Validator WorkBench](https://www.synopsys.com/implementation-and-signoff/physical-verification/icv-workbench.html) | 增量加载、缓存、跨层级选取、叠图、不同 DBU 的合并以及和验证结果一起调试。DESIGNrev 还强调脚本与 Calibre 流程的衔接。 | 区分首次建索引、热窗口和交付数据。精确重网格需要显式参数。下一步优先让检查结果定位回原坐标。 |
| [TOOL LAVIS-plus](https://www.tool.co.jp/en/products/lavis-plus/)、[XYALIS GOTviewer](https://www.xyalis.com/products/gotviewer/) | 前者列出多代企业 Linux，支持交互式叠图布尔及导出。后者把量测、写入格式和 DRC 错误浏览放在一个流程里。 | 静态计算引擎和轻量桌面分开部署。对比时区分几何 XOR、存储和工艺验收。 |
| [LayoutEditor](https://layouteditor.com/viewer)、[GDSII 选项](https://layouteditor.org/layout/file-formats/gdsii) | 跨 OS 及多种 CAD 格式，细分不同 GDSII 接收端的记录约束。 | 不同机台对扩展记录、顶点数和层号的容忍度不同。不能用“能读 GDS”替代目标设备试读。 |
| [gdstk Cell](https://heitzmann.github.io/gdstk/library/gdstk.Cell.html)、[GdsWriter](https://heitzmann.github.io/gdstk/library/gdstk.GdsWriter.html)、[gdsfactory](https://github.com/gdsfactory/gdsfactory/blob/main/docs/guide/cells.md) | Python 生成、可重用参数单元、SVG、分单元写出和显式顶点限制。 | 保留脚本入口和层级，跨工具比较物理位置。不要把重命名、缓存键或分片策略隐含为等价。 |
| [OpenLane 流程步骤](https://openlane2.readthedocs.io/en/latest/reference/step_config_vars.html)与 [OpenROAD 集成讨论](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/discussions/3014) | PDK、宏单元 GDS、层表、stream-out 及独立结果的 XOR 需要配套。 | 对原始交付字节做摘要，核对依赖和选定顶层，保留外部检查记录。 |
| [GenISys BEAMER](https://genisysgmbh.de/beamer.html) 与 [TOOL MaskStudio](https://www.tool.co.jp/en/products/maskstudio/) | 前者涉及抽层、映射、电子束邻近效应校正与分片。后者把 GDSII、OASIS 等转成机台数据。 | SVG 交给审图人，流文件交给后续 EDA。设备分片、剂量、场拼接和写入验证仍走经过确认的掩模流程。 |
| [KlayoutClaw](https://github.com/caidish/KlayoutClaw/blob/main/README.md) 与 [KLayout Tools](https://github.com/jusjinuk/klayout-tools) | 前者让 Agent 接入 KLayout 会话，后者将 GDS 和规则知识组织为插件和技能。 | layouttk 在无显示器节点上使用本地 stdio、定义明确的工具和目录限制。工程师可以用脚本重跑 Agent 的输出。 |

## 从讨论到测试

| 现场信号 | 排查顺序与可验收结果 |
| --- | --- |
| [单层和整图截图](https://www.klayout.de/forum/discussion/1711/screenshot-with-all-the-layer-and-screenshot-only-one-layer)、[按物理位置渲染](https://www.klayout.de/forum/discussion/2622/use-the-python-script-to-render-the-specified-area-of-the-gds-file) | 窗口、层集、比例和分辨率分开控制。导出时重新遍历实际放置图形，不能把阵列外框或屏幕抽稀当成几何。反向框选与正向框选的 DBU 范围必须一致。 |
| [大量图层打开慢](https://www.klayout.de/forum/discussion/2057/slow-loading-on-large-gds2-files-with-many-layers)、[重复视窗](https://www.klayout.de/forum/discussion/comment/10895/)、[大文件筛层](https://github.com/heitzmann/gdstk/issues/280)、[Reddit 文件体积](https://www.reddit.com/r/chipdesign/comments/1deocut) | 分开记录解压、解析、排序或建索引、首屏、反复拖动和导出。分别测稠密平铺与紧凑阵列，记录峰值内存、冷暖状态和丢弃的图层。磁盘大小无法单独预测内存。 |
| [ICC 到 Custom Compiler 丢失焊盘](https://www.reddit.com/r/chipdesign/comments/1kewd8w) | 原作者确认读到了旧目录的文件。先对路径、摘要、顶层和边界，随后才查转换器。预演后换掉输入或图层文件，受限导出应拒绝。 |
| [Innovus 到 Virtuoso 的告警](https://www.reddit.com/r/chipdesign/comments/1pll4ym)、[Cadence 未映射层](https://community.cadence.com/cadence_technology_forums/f/custom-ic-design/57476/importing-layers-from-gds-inside-virtuoso-which-are-not-in-the-pdk-layermap-file/1391352) | 回复建议查标准单元库和金属栈，原帖未证实唯一原因。分别检查未解析引用、流文件中的数字层、目标 PDK 的 layer/purpose 和导入日志。显示配色只能辅助定位。 |
| [文字短路](https://www.reddit.com/r/chipdesign/comments/onvzek)、[stream-out 丢字](https://community.cadence.com/cadence_technology_forums/f/custom-ic-design/18237/stream-out---text-getting-dropped)、[OASIS 文字表示](https://www.klayout.de/forum/discussion/2197/klayout-oasis-output-for-text-properties) | 文字内容、锚点、texttype、变换及所属对象必须另查。修改子单元会作用于每次放置。金属轮廓 XOR 为空也可能有网络命名问题，需重跑外部提取与 LVS。 |
| [跨版图复制](https://www.reddit.com/r/chipdesign/comments/163fp24)、[Python 校验](https://www.reddit.com/r/chipdesign/comments/1srpfwf)、[重复单元名](https://github.com/gdsfactory/gdsfactory/issues/4603) | 合并前先判别同名同内容、同名异内容和跨网格。记录引用闭包、变换和属性，禁止静默覆盖。交互式跨库粘贴仍是缺口。 |
| [阵列行列规范化](https://klayout.de/forum/discussion/1652/dcellinstarray-qt5-array-instance-properties)、[更换 DBU](https://www.klayout.de/forum/discussion/2243/gds-oas-save-as-with-different-dbu-issue)、[旧设备顶点数](https://klayout.de/forum/discussion/54/max-vertices) | 分别查放置后的几何、重复次数和存储结构。先做精确网格检查，再按明确预算展开不能写成 GDS AREF 的重复。历史设备约束按接收方版本配置，不能全局硬编码某个顶点数。 |

### 从验证结果回到版图

[KLayout 论坛关于提取 DRC 结果的讨论](https://www.klayout.de/forum/discussion/1335/generating-a-list-of-drc-violations)说明了保留位置和单元的重要性。[报告格式](https://www.klayout.de/rdb_format.html)把几何、类别与单元关联起来，[标记浏览器](https://klayout.de/doc-qt5/manual/marker_browser.html)据此定位。layouttk 打开同一版图后可加载 .lyrdb，选择一项跳转到归属单元，检查当前图层再框出 SVG。找不到的单元和无法处理的值分别计数。单元名相同无法证明版图版本相同，仍需保留输入文件摘要和验证工具的运行记录。

## KLayout 怎样改一个点

1. **确定操作对象。** [绘制手册](https://www.klayout.de/doc/manual/create_polygon.html)要求先选图层，逐点创建轮廓。Shift 限制水平和垂直，Backspace 后退，双击或回车完成，Esc 取消。[绘制服务](https://github.com/KLayout/klayout/blob/368d88a928ee2188cd366245cd83250360f34e8a/src/edt/edt/edtPolygonService.cc#L57-L211)分开处理移动中的临时点、已落下的顶点、闭合和提交。layouttk 沿用这些手势，选择当前单元，按 `P`，在工具条核对 `layer/datatype`。网格显示间距会随缩放变化，落点取整数 DBU。
2. **在重叠图形中定位。** [选择手册](https://www.klayout.de/doc/manual/selecting.html)将对象选择和属性编辑分开。[重叠选择讨论](https://www.klayout.de/forum/discussion/2635/selecting-one-of-several-overlapping-shapes-pcells)和[手工改点示例](https://klayout.de/forum/discussion/598/cut-polygons)说明了空格与 Q 如何配合。layouttk 先按绘制顺序反向命中可见图形，空格切换，再按源单元名和存储序号取原始点。视窗里遇到阵列外框时需要放大。路径和文字保持自身类型。
3. **弄清在哪个坐标系下编辑。** KLayout 的[属性页](https://github.com/KLayout/klayout/blob/368d88a928ee2188cd366245cd83250360f34e8a/src/edt/edt/PolygonPropertiesPage.ui#L55-L126)能选择 DBU 及累计变换。[坐标读写实现](https://github.com/KLayout/klayout/blob/368d88a928ee2188cd366245cd83250360f34e8a/src/edt/edt/edtPropertiesPages.cc#L571-L690)分别显示外环和孔洞，写回前做逆变换。layouttk 的 Q 表格使用源单元局部坐标，默认填写整数 DBU。网格能精确表示为支持范围内的整数皮米时，也能切换为 µm。离开网格的输入会留在原表格中等待修正。左侧预览可点选顶点，右侧修改 X、Y 或增删点。它支持单个简单轮廓，不支持孔洞编辑、任意视图坐标反变换或[还可拖动边和顶点的 Partial 模式](https://www.klayout.de/doc/manual/partial.html)。
4. **核对影响范围。** [实例编辑讨论](https://www.klayout.de/forum/discussion/1501/fundamental-cell-instance-edit)中的关键问题是修改定义会波及哪些放置。KLayout 的[创建单元变体](https://www.klayout.de/doc/manual/create_variants.html)会为指定实例分离定义，必要时拆开阵列。layouttk 把选择放在 Q 和 Delete 内。从未被引用的顶层选中真实多边形，默认仅改此处。选择所有实例会修改定义，包括视野外的放置。单次最多处理 64 步，复制预算 16 MiB，规则阵列最多留下四块，不随放置数逐项展开。撤销和重做只作用于当前会话。另存新副本后，KLayout 按层核对顶层放置几何，另查属性与重复次数。

[SiEPIC 实证](https://github.com/zwh42/layouttk/blob/main/docs/downloads/instance/review.json)中，五个入口将第二个分光器 `68/0` 的一个角抬高 100 nm，只新增一个单元，8 层的放置几何仅多出 0.74 µm² 的三角形。159 个文字和锚点不变。另用带属性、重复多边形和三列阵列的样例测试两种格式。分离会改变部分单元名和索引，报告和下游脚本须核对层级。

## 交付边界和可重现实验

在本仓库的 [SiEPIC MZI 和 SKY130 夹具](https://github.com/zwh42/layouttk/tree/main/tests/fixtures/public_layouts)上复现。使用本次构建的接口，不能据此推断所有 PDK 都通过。

1. **复现一张图。** 在 MZI 顶层保留 `1/0`、`1/10` 和 `1/99`。从 `(53000,121000)` 到 `(108000,151000)` 得到同一坐标系下的 3 组、32 条路径、8 个文字锚点。其中 4 条密集文字默认隐藏。Python、CLI、JSON 任务和桌面引擎输出字节相同。隐藏图层、网格、标尺和选择框均不写入。见 [svg_clip.py](https://github.com/zwh42/layouttk/blob/main/examples/public_layouts/svg_clip.py)。
2. **交换图层。** 用 KLayout 保存 SKY130 的视图，用 layouttk 选择 `64/5` 和 `68/20`，再由 KLayout 读取名称、颜色和可见性。只交换[单视图数字图层子集](https://www.klayout.de/lyp_format.html)。没有匹配到的版图层保持可见，分享前应显式列出可见层。需要核对的仍有接收方工艺版本、金属层数和 stream map。
3. **交给旧 GDSII 系统。** 对 MZI 先做严格预检，得到 26 处图形重复和 3 处引用重复问题。显式上限为 87 时拒绝，88 时通过，生成 88 条替代记录。由 KLayout 独立读回，对各单元逐层 XOR，另查网格、单元、引用、文字和属性。此例 `geometry_equal=true` 且 `stored_equal=false`。调用方必须审核差异，不能仅把非零退出码改写成成功。[测试源码](https://github.com/zwh42/layouttk/blob/main/tests/test_exchange.py)
4. **评估有限资源。** [阵列基准](https://github.com/zwh42/layouttk/blob/main/desktop/benchmark.md)分别测冷打开、可交互首帧、热窗口、真实 SVG 和峰值内存。高重复阵列适合界定跳过无关放置的收益。扁平全芯片、深层次多边形和网络盘另测。旧内核静态 CLI、GTK 3、GTK 4 分开验收。仅在虚拟 CPU 上跑通不能证明产线机台兼容。另一项基准用实际存储的 262,144 个多边形，在扁平和分单元两种布局中各改一个点、再撤销。时间计入引擎回复，未计原生绘制。
5. **明确格式语义。** 常规 [SEMI P39 OASIS](https://store-us.semi.org/products/p03900-semi-p39-specification-for-oasis%C2%AE-open-artwork-system-interchange-standard)、[P44 掩模工具专用 OASIS](https://store-us.semi.org/products/p04400-semi-p44-specification-for-open-artwork-system-interchange-standard-oasis-%C2%AE-specific-to-mask-tools)和 [P49 实验性 MULTIGON](https://store-us.semi.org/products/p04900-semi-p49-specification-for-experimental-curvilinear-multigon-extension-to-semi-p39)需要分别定义覆盖。这里的 `.oas` 指支持的常规 OASIS 记录。`.oa` 常用于 OpenAccess 语境，`.oss` 不是本项目新增的文件类型。
6. **[独立对照 512 个 SVG 窗口](https://github.com/zwh42/layouttk/blob/v0.11.0/tests/test_svg_windows.py)。** 用 KLayout 生成含镜像、直角旋转、孔洞、路径和隐藏层的嵌套阵列。GDSII 和 OASIS 各有 209 个非空窗口和 47 个空窗口。完整读取和选层读取导出的 SVG 逐字节一致。反算回 DBU 后，1,254 次逐层 XOR 均为空。该测试针对所用网格上的正交几何。安装 wheel、pytest 和 KLayout 0.30.14 后运行 `python -I tests/test_svg_windows.py`。

## 仍要补齐的能力

按错误影响和复现价值排序。下列验收条件是建议，未开展的验证不能对外宣称通过。

| 优先级 | 仍有差距 | 下一项验收 |
| --- | --- | --- |
| P0 交付 | 真实 PDK 的工艺层用途、命名与制造栅格规则，外部 DRC/LVS 结果绑定 | 用接收方认可的层表、顶层和单位做正反例，故意错一个 texttype、换一个旧文件、删一个宏。每例都应指出具体原因且不放行。 |
| P0 容量 | 全芯片常驻内存、随机读取压缩库、持续交互和中断恢复 | 分独立工艺用 1、10、100 GB 流文件记录峰值 RSS、临时空间和冷暖延迟。100 GB 及以上仍待真实数据验收。 |
| P1 编辑 | 多图形实例编辑、含孔轮廓、路径改点和跨网格粘贴 | 多选后只分离一次，保留孔洞、端点和属性。粘贴到不同网格时报告无法精确表示的点。 |
| P1 互操作 | OpenAccess、LEF/DEF、DXF、商业验证库及机台交换 | 各自单列可表达字段、许可环境、测试读器和损失报告。当前可通过上下游工具交换受支持的 GDSII/OASIS。 |
| P2 制造与分发 | 曲线扩展、设备分片与剂量、可信签名和各平台原生安装 | 取得有权使用的参考数据与签名身份，比较设备读回或参考曝光结果，在干净目标机离线安装、升级、卸载。 |
