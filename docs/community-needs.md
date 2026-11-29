# 谁在用版图数据，他们需要解决什么

> 这里保留 2026-11-28 的初轮调研。扩大到 KLayout GitHub 和论坛后的样本、0.1.2 能力核对及当前优先级见[社区需求调研与产品路线图](roadmap.zh-CN.md)。

调研日期为 2026-11-28。**首个值得交付的工作流，是从一份有层级的版图选出目标 cell 和图层，在指定网格上保存，再由另一套工具核验。** 光子器件设计者要拿它做器件截面，芯片集成团队要确认宏单元齐全，掩模数据工程师常常只需要一个区域。三者共用读取、引用解析和精度处理，对输出的要求各有不同。[Tidy3D 导入示例](https://docs.flexcompute.com/projects/tidy3d/en/v2.12.0/faq/docs/faq/how-do-i-import-a-structure-from-a-gdsii-file.html) · [芯片集成实录](https://github.com/iic-jku/IIC-OSIC-TOOLS/issues/80) · [多窗口切片需求](https://www.klayout.de/forum/discussion/2861/reading-huge-oasis-oom)

## 样本与判读方法

先用 GitHub 的 `state=all` 分页枚举两个归档仓库，按 `pull_request` 字段区分条目，得到 gdspy 的 199 个 issue 和 45 个 PR，以及 gdstk 的 255 个 issue 和 81 个 PR。第一轮按大文件、精度、层级、属性、几何、Python 与分发主题取得 40 个线程正文及 162 条普通评论，共 12 个 gdspy 线程、28 个 gdstk 线程。第二轮补查未入首轮的上游请求，并检索 gdsfactory、PHIDL、KLayout、OpenROAD-flow-scripts、IIC-OSIC-TOOLS、KLayout 论坛、Stack Overflow、仿真工具文档和 SEMI 的公开材料。[gdspy 条目索引](https://api.github.com/repos/heitzmann/gdspy/issues?state=all&per_page=100) · [gdstk 条目索引](https://api.github.com/repos/heitzmann/gdstk/issues?state=all&per_page=100)

检索词覆盖 `OASIS OOM`、`multi_clip`、`off-grid`、`odd path width`、`cell name collision`、`missing GDS cell`、`layer remap`、`GDS diff`、`BytesIO`、`property value` 和 `multigon`。以下记录引用可回看的用户原帖、维护者答复、合并记录或下游正在使用的接口。关闭状态只描述所引项目的工单。报告的输入体积、耗时和内存属于发帖者的环境。公开发帖是目的抽样，不能据此估计所有用户的需求比例。

## P0 · 首版必须守住的数据与行为

| 使用者与原始证据 | 建议能力 | 可直接写成测试的验收条件 |
| --- | --- | --- |
| **只想知道文件里有什么。** 2023 年 KLayout 论坛里，用户连查看大 OASIS 都遇到内存问题，维护者建议先只读层级。2025 年 gdstk 用户想得到某个 cell 的层与用途号，当前工单仍开放。[论坛讨论](https://www.klayout.de/forum/discussion/41/unable-to-open-a-huge-oasis-file) · [gdstk #312](https://github.com/heitzmann/gdstk/issues/312) | 提供摘要、顶层列表、cell 的直接及递归层清单。让用户区分存储的引用数、阵列条目数和展开后的实例数。 | 两个顶层共享一个含百万重复的子 cell。仅查一个顶层时，得到手算的层号集合与三种计数。仪表统计确认展开实例数为零，并报告 RSS。 |
| **只读指定图层。** 21 GB OASIS 用户只关心少数层。维护者建议先更新模态状态再分配选中的对象，用户报告其私有修改后 16 分钟完成。对应 PR 在归档前未合并。2026 年另有用户为切片需处理超过 500 GB 的 OASIS。[gdstk #280 维护者答复](https://github.com/heitzmann/gdstk/issues/280#issuecomment-2498940220) · [用户结果](https://github.com/heitzmann/gdstk/issues/280#issuecomment-2504446118) · [PR #286](https://github.com/heitzmann/gdstk/pull/286) · [KLayout 用户场景](https://www.klayout.de/forum/discussion/2861/reading-huge-oasis-oom) | GDSII/OASIS 顺序解码与层筛选，在 Rust 中处理不命中的记录。先交付按层扫描，层次窗口切片另行排期。 | 匹配层沿用被过滤图元设置的坐标、尺寸或 repetition。在允许的上下文中穿过 CBLOCK。与全读后筛选逐项对比几何、标签、属性和引用，记录选中比例及峰值 RSS。 |
| **同网格上写回，最小图形仍在。** PHIDL 用户给出了半格移动后连接两器件的复现。gdstk 中，平移后的一个 DBU 长路径仍可能被浮点容差删除。处理平移的 #337 已关闭且未合并。[PHIDL #162](https://github.com/amccaugh/phidl/issues/162) · [gdstk #277](https://github.com/heitzmann/gdstk/issues/277) · [PR #337](https://github.com/heitzmann/gdstk/pull/337) | DBU 表示落盘坐标。微米接口明确舍入规则，路径构造容差与文件读写分开。写文件不得改动原对象。 | 在 0.5 nm 和 1 nm 网格下，覆盖正负坐标、半格输入和移离原点的 1 DBU 段。连续写两次，独立读回路径与内存对象的顶点数、宽度及坐标。 |
| **提交掩模前查出有损转换。** KLayout #1095 的用户希望在设计过程中发现 OASIS 导出时遇到的奇数 DBU 全宽路径，以便提前处理交付警告。gdstk #336 的已合并修复则说明可表达的偶数全宽也可能因误写半宽而翻倍。[KLayout #1095](https://github.com/KLayout/klayout/issues/1095) · [gdstk #336](https://github.com/heitzmann/gdstk/pull/336) | 给定目标格式、目标 DBU 和转换策略即可预检。给诊断附上 cell、图层、元素与所涉字段。奇数宽度在同一网格的整数半宽字段无法精确表达，可显式选择更细网格等策略。 | 创建 2 DBU 与 3 DBU 全宽的 PATH。前者准确写回。后者在严格模式下于替换输出文件前报告原因。在用户指定半尺寸目标 DBU 后独立读回，验证物理宽度及端点。 |
| **集成多份 IP，不能错连同名 cell 或漏宏。** gdsfactory 用户给出两个不同器件使用相同顶层名和子 cell 名的例子。另一工单记录目标库已存在同名 cell 时冲突。OpenROAD 用户的日志能具体指出缺少哪个宏的 GDS/OAS 数据。[gdsfactory #2688](https://github.com/gdsfactory/gdsfactory/issues/2688) · [#4806](https://github.com/gdsfactory/gdsfactory/issues/4806) · [IIC-OSIC-TOOLS #80](https://github.com/iic-jku/IIC-OSIC-TOOLS/issues/80) | 明确库归属、导入重名策略、引用闭包及允许外部引用的条件。区分未解析引用、已定义空 cell，以及用户指定的外部黑盒。 | 导入两份都有 TOP/UNIT 但内容不同的文件。默认遇冲突可诊断，显式改名产生映射并更新全部引用。缺失宏能回溯到源文件和父实例。原库与两个子树不被意外覆盖。 |
| **保留属性的值及类型。** 版图用户曾在 OASIS 中读到带多余尾字符的 GDS 属性，发帖者确认 gdstk 0.9.59 修复其样例。KLayout #2507 则记录了 OASIS 写出时，相近的大整数或相同数值的整数与实数发生混用，工单于 2026-10 关闭。[gdstk #283](https://github.com/heitzmann/gdstk/issues/283#issuecomment-2653563936) · [KLayout #2507](https://github.com/KLayout/klayout/issues/2507) | 属性名称、值序列、字节及类型均进入比较。OASIS 的“沿用前值”编码须按所选格式语义判等。 | 相邻图元分别写入整数 5、浮点 5.0，以及相邻的大整数，另加带末尾字符的字符串。用独立读取器和记录级断言逐个验证，比较结果同时列出值和类型。 |
| **设计人员在 CI 节点处理文件。** ORFS 工单明确提出无 GUI 的最小依赖构建。受企业 IT 管理的 gdstk 用户不能安装 Qhull 开发包，只能等可装的发行包复核修复。[ORFS #3163](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/issues/3163) · [gdstk #283](https://github.com/heitzmann/gdstk/issues/283#issuecomment-2650422275) | Python 包与批处理 CLI 都可以无显示运行。安装矩阵区分可直接安装的 wheel 与需要本地构建的平台。 | 在声明支持的干净环境从 wheel 安装并读写相同样本，无需 GUI 或 Rust 编译器。格式错误在 CLI 返回非零码，在 Python 提供可捕获且含位置的异常。 |

## P1 · 有明确消费者的工作流

| 工作流 | 社区线索 | 建议范围与验收条件 |
| --- | --- | --- |
| **取截面、读坐标、传给仿真或分析程序** | Tidy3D 的例子按 cell 名和 `(layer, datatype)` 取截面，其当前文档的 `from_gds` 明确接收 `gdstk.Cell`。Stack Overflow 的用户想从 GDS 取点做表格分析。gdstk #265 提出把结果直接交给另一个 Python 包。[Tidy3D 参数](https://docs.flexcompute.com/projects/tidy3d/en/stable/api/_autosummary/tidy3d.Geometry.from_gds.html) · [实际提问](https://stackoverflow.com/questions/65565407/how-to-load-gds-file-into-pandas) · [gdstk #265](https://github.com/heitzmann/gdstk/issues/265) | 按 cell/层成批给出点数组和每个轮廓的起止位置，标明单位与坐标系。同时提供内存二进制流。用两个多边形、两层、多个顶层和嵌套引用构造样例：只返回所选顶层/层的顶点，轮廓边界可还原，`BytesIO` 和磁盘均可读回。Tidy3D 可先验证文件交换。原生类型直通需下游适配。 |
| **跨工艺层表重映射** | gdstk 用户提出在读入阶段映射图层，以减少 Python 对每个多边形重复操作。ORFS 讨论中的工艺文件还涉及 LEF/DEF 到 GDS 的层映射。[gdstk #175](https://github.com/heitzmann/gdstk/issues/175) · [ORFS 讨论 #3421](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/discussions/3421) | 先支持 GDS/OAS 间的层与用途号成对重映射。明确文字层、未命中层和多对一情形。用交换映射 A→B、B→A 防止重复映射，同层不同 datatype 只能命中指定者。提供一次 Rust 批处理调用。 |
| **比较两个版本的真实差异** | KLayout 论坛用户既要找掩模差异，也关注层级、名称与标签，还希望脚本化。gdspy 的已合并测试固定时间戳以稳定 GDS 哈希。[KLayout 论坛](https://klayout.de/forum/discussion/1910/can-klayout-do-layout-comparison-lvl) · [gdspy #180](https://github.com/heitzmann/gdspy/pull/180) | P0 测试即做逐层 XOR、结构和属性比较。面向用户的差异报告列入 P1。只改时间戳、只改标签、只移动一条边、仅改变层级组织，四个样本在对应模式下须给出可解释的结果。固定时间戳与相同写选项应产生可重复输出。 |
| **多窗口裁切与密集孔阵列布尔** | KLayout 用户的终端目标是把大 OASIS 切成多个小文件。PHIDL 已提供基于 KLayout tile processor 的布尔、offset 和 outline。gdstk 用户另报告了减法无法连孔的具体图形。[切片讨论](https://www.klayout.de/forum/discussion/2861/reading-huge-oasis-oom) · [PHIDL 项目](https://github.com/amccaugh/phidl) · [gdstk #254](https://github.com/heitzmann/gdstk/issues/254) | 先区分“与窗口相交的对象查询”和“实际切掉窗外部分”。在跨 tile 边界的孔、窄缝、反射阵列和嵌套旋转上，与小输入全量参考逐层 XOR。重复边和裂缝应为空。记录峰值 RSS、并发数及输出尺寸。分窗口偏置另测边缘影响范围。 |
| **保持压缩与重复的收益** | gdstk #281 附小样本，读写后即便提高压缩等级仍比原文件大。KLayout 文档说明寻找形状阵列会消耗写出时间与内存。[gdstk #281](https://github.com/heitzmann/gdstk/issues/281) · [KLayout 保存选项](https://www.klayout.de/doc/manual/save.html) | 编码已有 repetition 和从离散图形发现新 repetition 分别评测。用规则阵列、不可压缩的随机点及混合数据记录原/输出体积、压缩时间和内存。既存阵列经支持格式转存应保留结构。避免把某个压缩级别的体积当作通用目标。 |
| **高基数的属性与 Python 运行成本** | gdstk #315 用户给大量实例写不同名称时遇到性能问题。gdsfactory #4646 用户报告关闭写入元数据后仍付出 Python 端生成成本。工单于查询时开放。[gdstk #315](https://github.com/heitzmann/gdstk/issues/315) · [gdsfactory #4646](https://github.com/gdsfactory/gdsfactory/issues/4646) | 用同一套图形分别挂载共享属性和逐实例唯一属性，并分别计时。对于按用户指令关闭的**派生元数据**，用调用计数确认生成阶段被跳过。保存源文件已有属性继续遵循显式保留/丢弃策略。 |
| **稳定的 Python 数据所有权** | PHIDL #166 给出两个布尔结果共享同一个可变属性字典的例子。gdstk #332 用户发现类型声明与实际返回的 ndarray 不一致。[PHIDL #166](https://github.com/amccaugh/phidl/issues/166) · [gdstk #332](https://github.com/heitzmann/gdstk/issues/332) | 区分只读视图、独立副本和显式修改。修改一个结果的属性不影响另一个。静态签名和运行时的形状、dtype、可写性一致。对于借用数组，测试其持有者释放或原库编辑时已约定的行为。 |

## P2 · 需要额外证据的能力

**原生曲线与 MULTIGON。** 2022–2024 年的 KLayout 论坛讨论中，用户希望读取曲线版图，维护者提出公开实现条件及验证样本两个具体问题。SEMI 的工作组也将不同工具的解释差异列为挑战。这支持现在保留曲线表达和能力查询，后续按规范版本发布编解码器。验收应包含有来源的独立输入、曲线参数保真和下游互读。导出折线时记录最大偏差、顶点数和体积。论坛意见不能代替规范，也不能据此推断第三方工具当前支持程度。[KLayout 曲线讨论](https://www.klayout.de/forum/discussion/2193/curvilinear-oasis-format) · [SEMI 工作组公告](https://www.semi.org/en/standards-watch-2023-jun/new-preliminary-standard-for-curvilinear-approved)

**分布式处理、GPU 与极大规模目标。** gdstk #310 有 GPU 加速请求。500 GB 场景也说明了资源约束，尚缺可公开对照的输入、算法热点和同口径指标。先采集能区分解压、模态解码、实例展开、几何内核与 Python 调用的 profile。仅在代表性输入的主耗时、并行正确性和传输成本都有实测后选后端。现阶段能承诺的是提出可复现实验。[gdstk #310](https://github.com/heitzmann/gdstk/issues/310) · [大 OASIS 讨论](https://www.klayout.de/forum/discussion/2861/reading-huge-oasis-oom)

## 哪些已经有证据，哪些仍待开发

- **已经核查**的内容是上游源码和公开需求，以及上一轮在最后发行版独立复核的短 PATH、宽度和标签例。它们提供测试输入或参照结果，不能充当 layouttk 的测试通过记录。[上游实测与环境](upstream-research-and-roadmap.md)
- **建议列入首次发布验收**的是 P0 行为和一条端到端 Python 用例。先实现 GDSII 的读取、建库和写回，再以同一语义实现 OASIS 的筛层和转换。按输入规模公布测量数据后再设置吞吐与 RSS 门槛。P1 里的对照工具可先在测试中使用，待接口设计完成后再公开。
- **后续产品范围**由用户工作流决定。路由、光子 PDK、器件仿真、完整 DRC/LVS 由下游完成。本库交付可交换的文件、几何和诊断。新 Python API 可以直接用整数 DBU 和批处理表达意图。旧函数名、继承关系、全局库及其副作用均不作为验收条件。

## 首轮实现的验证结果

2026-11-28，在 macOS arm64 的 Rust release 构建上，对原报告固定的 SKY130 GDS 做同格式读写。437 个 cell、55,904 个元素（含 6,137 条 TEXT）逐一核对，通过 KLayout 的各 cell 包围盒、各层元素数量复核。提取 `sky130_fd_sc_hd__inv_1` 的 `68/20` 层得到 2 条路径。[输入文件与哈希](upstream-research-and-roadmap.md#整库读取的本机基线)

另用 gdstk 1.0.2 生成 64 个 cell，每个包含 4,000 个矩形。第 j 个矩形左下角为 (7j, −i)，宽 5、高 2 DBU；i 是从零开始的 cell 序号。每 100 个矩形取一个放在 1/3 层，其余在 2/3 层。DBU 为 1 nm，压缩 OASIS 输入为 440,590 B。Apple M4 上完整转存 256,000 个矩形的进程峰值 RSS 中位数为 **46.97 MiB**，读入时筛选 1/3 层并写出 2,560 个矩形为 **3.20 MiB**。用系统 time -l 记录，每组预热一次后取五次中位数。KLayout 在 64 个 cell 中逐个对所选层做零容差 XOR，全部为空。这项测量仅覆盖上述规则化输入。GB 级筛选和多窗口裁切仍需用独立数据评测。
