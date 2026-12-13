# layouttk 上游调研与开发计划

2026-11-28 · 立项建议 · 基线为 gdspy 1.6.13、gdstk 1.0.2 和 KLayout 0.30.14

> 本文记录立项时的调研和估算。当前命令、格式覆盖与限制见[项目说明](../README.zh-CN.md)。另见[早期社区调研](roadmap.zh-CN.md)与[当前产品路线图及验收标准](zh-CN/roadmap.md)。

## 实施进度（2026-11-28）

GDSII 和 OASIS 已可在 Rust、Python、CLI 三个入口读写，支持用户属性、规则与不规则重复、命名图层、严格转换预检及显式网格换算。几何模块提供布尔、偏置、切片、点包含和轮廓拆分。路径构造、层级操作、离线查看、文件工具按 gdspy 1.6.13 的公开功能族逐项记录对照。CPU 数组接口支持 NumPy、PyTorch 和 DLPack。PyTorch 可以显式复制至加速设备，在本机 Apple MPS 已验证双向传输与整数坐标计算。准确范围、具体测试和实际规模见[项目说明](../README.zh-CN.md)、[gdspy 功能核对表](gdspy-coverage.md)、[可运行的 Python 工作流](en/python-workflows.md)及[筛层基准](benchmarks.md)。

KLayout 的 `klayout.db` 是本轮新增的接口参考和独立互读工具。层号/用途号使用可命名的值对象，递归查询显式选择根单元和深度，区域的并、交、差及异或使用运算符。测试分别核对 DBU、实例位置、各层填充区域和属性类型。[KLayout 数据库接口](https://www.klayout.de/doc/programming/database_api.html) · [Region](https://www.klayout.de/doc/code/class_Region.html) · [递归图形遍历](https://www.klayout.de/doc/code/class_RecursiveShapeIterator.html)

P49 的公开材料包括 SEMI P49-0823 Preliminary 的摘要、厂商查看器对 MULTIGON 的显示选项，以及 KLayout 社区的实现讨论。本轮未找到可公开使用的记录规范正文及可独立互验的样本，按项目决定跳过 M5 编解码器。下文 M0–M5 工期保留为立项时的估算。[SEMI P49 目录页](https://store-us.semi.org/products/p04900-semi-p49-specification-for-experimental-curvilinear-multigon-extension-to-semi-p39) · [厂商 OASIS.CL 文档](https://harbor.nippon-control-system.co.jp/ebv/en/docs/preference/format/oasiscl/) · [KLayout 讨论](https://www.klayout.de/forum/discussion/2193/curvilinear-oasis-format)

## 建议从哪项能力开始

**第一个可交付版本应让用户从 Python 或 Rust 打开一份层次版图，查看单位、层和顶层单元，按层或单元提取数据，写回 GDSII 或 OASIS，并知道转换改变了什么。** 首个性能场景选“大 OASIS 中只取少数层”。它对应真实请求，同时能检验解析器是否可以在构造几何对象之前完成筛选。全量读取、同格式写回和跨格式转换分别验收。[大文件用户与维护者的讨论](https://github.com/heitzmann/gdstk/issues/280)

仓库调研起点为 `3f1011b`，只有 README 和面向 Cargo 的忽略文件。下文的接口、阶段、人周和指标都是建议。项目采用面向整数 DBU 和显式所有权的新 API。上游仅作为工作流、文件互操作和性能参照。承诺逐个 API 兼容会产生冲突，同一矩形落在半个数据库单位（DBU）时，两代库写出的整数坐标都不同。

## 两个上游分别留下了什么

| 基线 | 值得继承的能力 | 对设计的影响 |
| --- | --- | --- |
| gdspy 1.6.13，发布于 2023-04-26，仓库于 2024-08-09 归档 | Python/NumPy 组织 Library、Cell、CellReference、CellArray。PolygonSet、FlexPath、RobustPath、布尔、offset 和 slice 构成绘图工作流。GdsWriter 支持逐 cell 写入，get_binary_cells 支持复用 GDS 二进制 cell。主要格式为 GDSII。 | 用教程和现有脚本定义用户迁移场景。区分绘图用 Path 与磁盘上可直接表示的 PATH，也要区分 Label 注记与用多边形绘制的文字。[项目与维护声明](https://github.com/heitzmann/gdspy) · [教程](https://gdspy.readthedocs.io/en/stable/gettingstarted.html) · [API](https://gdspy.readthedocs.io/en/stable/reference.html) |
| gdstk 1.0.2，发布并归档于 2026-10-19 | C++ 内核和手写 CPython/NumPy 绑定，覆盖 GDSII、OASIS、层次引用、几何重复、曲线路径和整数裁剪。RawCell 可以延后载入并复用 GDS cell。维护者明确列 1.0.2 为最后一版。 | 作为主要行为和性能基线。沿用其层次与批量操作方式，逐项核对读写器是否保留原始表示。RawCell 依赖源数据、单位和名称关系，重命名、换单位或换格式时要重编码。[归档说明](https://github.com/heitzmann/gdstk/blob/1099be134da34d4afd9e5fb1f4f0dbae9ef4c17a/README.md) · [文档](https://heitzmann.github.io/gdstk/) · [RawCell 源码](https://github.com/heitzmann/gdstk/blob/v1.0.2/include/gdstk/rawcell.hpp) |

**源码读法。** gdspy 的 `library.py` 将层次、二进制 I/O 与 Python 对象关联，`polygon.py` 负责离散化、量化和写出，裁剪调用原生扩展。gdstk 的 `include/gdstk` 定义对象，`src/library.cpp` 组织格式读写，`src/oasis.cpp` 处理基础编码及重复，`src/clipper_tools.cpp` 连接裁剪与孔洞表示，`python/` 定义对象生命周期与 Python 返回值。读格式、迁移 API 和选择几何算法可以沿这三条路径分别比对。两仓主体均采用 Boost Software License 1.0，复用代码和测试时需核对相应文件及第三方声明。[gdspy 源码](https://github.com/heitzmann/gdspy/tree/v1.6.13/gdspy) · [gdstk 内核](https://github.com/heitzmann/gdstk/tree/v1.0.2/src) · [Python 绑定](https://github.com/heitzmann/gdstk/tree/v1.0.2/python) · [gdspy 许可证](https://github.com/heitzmann/gdspy/blob/v1.6.13/LICENSE) · [gdstk 许可证](https://github.com/heitzmann/gdstk/blob/v1.0.2/LICENSE)

### Python 迁移中会改变结果的操作

| 操作 | gdspy 1.6.13 | gdstk 1.0.2 | layouttk 建议 |
| --- | --- | --- | --- |
| 构造引用和阵列 | CellReference、CellArray 的 rotation 用度。部分几何方法用弧度 | Reference 使用弧度，可附阵列或 Repetition | 参数标明角度单位，给 90°、镜像后旋转及非零原点阵列的迁移示例 |
| 新建或复制 cell | 构造 Cell 可隐式加入 current_library。Cell.copy 默认共享元素 | Library.new_cell 显式注册。Cell.copy 默认深拷贝。Library.add 不检查重名 | 每个库持有自己的名称索引。区分复制与实例化，重名、悬空引用返回具名诊断 |
| 取指定深度的多边形 | get_polygons 可按层返回数组字典，超过深度的引用可用 bbox 代替 | 返回 Polygon 副本，遍历到指定深度即止 | 把取几何、取包围盒、是否展开阵列写成不同的查询选项 |
| 空布尔结果 | 自身 XOR 自身可返回 None | 同例返回空列表 | 新接口统一返回可迭代的空结果 |
| 存取属性 | 通常面对 GDS 的数字属性号及值 | OASIS 可有重复属性名、多值、数值或字节串 | 保留类型、重复项、顺序和作用域，提供便捷查询。写 GDS 时显式映射可表示的值 |

上述差异可从两代 API 和实现追溯。gdsfactory 的一次实际迁移涉及 125 个文件，包含对类继承、标签位置和阵列创建方式的调整。建议迁移文档从三个完整脚本开始，分别覆盖参数化标准单元、带标签的光子器件和大版图提取。[gdspy API](https://gdspy.readthedocs.io/en/stable/reference.html) · [gdstk Cell](https://heitzmann.github.io/gdstk/library/gdstk.Cell.html) · [gdstk Reference](https://heitzmann.github.io/gdstk/library/gdstk.Reference.html) · [属性用例](https://github.com/heitzmann/gdstk/blob/v1.0.2/tests/property_test.py) · [gdsfactory 迁移 PR](https://github.com/gdsfactory/gdsfactory/pull/833)

## 社区遇到的问题怎样进入验收

按 GitHub API 的全部状态分页，按 `pull_request` 字段区分 issue 和 PR。gdspy 有 199 个 issue、45 个 PR，归档时分别有 15、0 个开放。gdstk 有 255 个 issue、81 个 PR，分别有 49、2 个开放。从这 580 条索引中按主题核读 40 个线程及 162 条普通评论，涵盖已修复、未合并和需求澄清。抽样用于挑选回归场景，不能据此估计需求占比。[gdspy 索引](https://api.github.com/repos/heitzmann/gdspy/issues?state=all&per_page=100) · [gdstk 索引](https://api.github.com/repos/heitzmann/gdstk/issues?state=all&per_page=100)

| 社区证据及状态 | layouttk 的验收用例 |
| --- | --- |
| 一位用户从 21 GB OASIS 中只取少数层，报告整库读取两天时已占 110 GB 内存。按维护者建议，更新解析状态后只构造选中图形，用户报告定制版本用时 16 分钟。文件未公开，两个任务的工作量不同。过滤 PR 在归档前仍开放。[用户原帖与回复](https://github.com/heitzmann/gdstk/issues/280) · [PR #286](https://github.com/heitzmann/gdstk/pull/286) | 在相同输入上，比对流式筛选与整库加载后筛选的输出，记录峰值 RSS。用前一条被过滤图形为后一条保留图形设定层、坐标或重复。 |
| CTRAPEZOID 解码一度遗漏更新后续图形复用的宽高，维护者已修复。非零原点 AREF 导致实例重叠、RobustPath 写 OASIS 时线宽翻倍也各有已合并修复。[模态状态 #266](https://github.com/heitzmann/gdstk/issues/266) · [AREF #334](https://github.com/heitzmann/gdstk/pull/334) · [PATH #336](https://github.com/heitzmann/gdstk/pull/336) | 连续两条记录单测。平移、斜列阵、单行、镜像与旋转组合。对 PATH 同时比较原始字段、物理宽度及独立读取器的结果。 |
| 1 DBU 长的路径平移后在浮点运算中变短。修正等号的 PR 已合并，后续 epsilon 方案关闭且未合并。[问题 #277](https://github.com/heitzmann/gdstk/issues/277) · [PR #278](https://github.com/heitzmann/gdstk/pull/278) · [PR #337](https://github.com/heitzmann/gdstk/pull/337) | 精确保存已落格的点。平移前后段数相同，序列化无副作用，连续写两次均可独立读取。见下节实测。 |
| gdspy 用户在独立库和 notebook 中遇到同名冲突。下游还用有方向的标签表示测试端口。gdstk 的维护者指出分文件引用也是有效工作流。[gdspy #114](https://github.com/heitzmann/gdspy/issues/114) · [标签方向 #208](https://github.com/heitzmann/gdspy/issues/208) · [gdstk #249](https://github.com/heitzmann/gdstk/issues/249) | 两库可各有 TOP。导出可选包含依赖或保留外部引用。嵌套镜像/旋转分别断言标签的文字、位置和方向，不能仅检查所在层。 |
| OASIS 中的 GDS 属性曾多出尾部字符，用户用商用工具确认修复。其 EDA 主机安装原生依赖受限，需要 wheel 才能验证。[问题 #283 及用户确认](https://github.com/heitzmann/gdstk/issues/283) | 按属性号、字节和长度比对。在没有 Rust/C++ 编译工具的干净环境安装 wheel，执行真实读写。 |
| 含 2713 个孔洞的布尔减法案例中，用户改成一次批量调用并修正操作数后，剩余耗时主要在写 GDS。切换 Clipper2 的 PR 未合并。[用户反馈 #248](https://github.com/heitzmann/gdstk/issues/248) · [PR #330](https://github.com/heitzmann/gdstk/pull/330) | 同时计时 Python 到内核的传参、布尔、孔洞处理、fracture 和输出。预检 offset 的 join、尖角和填充规则。 |

## 用最后版本做的实测

环境为 Apple M4、macOS arm64、CPython 3.11.15、NumPy 1.26.4、gdspy 1.6.13、gdstk 1.0.2、KLayout Python 0.30.14。以下几何及属性结论都有具体输入，可以直接改写成首批测试。

| 输入与操作 | 观察到的结果 | 对首版的约束 |
| --- | --- | --- |
| 两库均取 unit = precision = 1 nm，各写角点为 (−2.5, 0)、(2.5, 4) 的矩形。直接解析 GDS XY 整数 | gdspy 的 x 范围为 [−2, 2]，gdstk 为 [−3, 3]。两者的矩形宽度分别是 4、6 DBU。 | 提供整数 DBU 入口。如果增加浮点输入，其舍入规则须进入公开 API，并同时测正、负半格。[gdspy 写出](https://github.com/heitzmann/gdspy/blob/v1.6.13/gdspy/polygon.py#L193-L234) · [gdstk 写出](https://github.com/heitzmann/gdstk/blob/v1.0.2/src/polygon.cpp#L468-L482) |
| gdspy 生成 TOP → LEAF 的 3 × 2 阵列，DBU 为 1 nm，原点 (10, 20) µm、旋转 90°、间距 (2, 3) µm。LEAF 在 (7, 3) 上有 1.2 × 0.4 µm 矩形。gdstk 加入属性 DOSE = [17, 2.5] 与层名 METAL，写带 CRC32 的 OASIS，再读回并写 GDSII | KLayout 在原 GDS、中间 OAS、最终 GDS 各读出 2 个 cell、6 个实例位置。每份的总几何面积均为 2,880,000 DBU²，按层 XOR 均为空。用 gdstk 回读，中间文件保有 DOSE 与层名，最终 GDS 两项均缺失。 | 比较几何、层次、元数据三类结果。默认严格转换应报告具体字段。只有调用者明确选定降级策略才写有损结果。[gdstk 属性与层名](https://heitzmann.github.io/gdstk/library/gdstk.Library.html) |
| KLayout 建立 DBU = 1 nm、宽 2 DBU 的 PATH，从 (3279, 5584) 到 (3280, 5584)。用 gdstk 同格式读写 OASIS 和 GDSII，再交给 KLayout。另以 x = 0 对照 | 在 x = 3279 的 OASIS 例中，gdstk 写后内存里的 spine 从两点变一点，Python 未发 warning，KLayout 拒读输出，提示点列长度为零。两组 GDS 和 x = 0 的 OASIS 均通过。 | 用 1 DBU 合法线段测试写出前后的对象、输出可读性与平移不变性。上游的兼容基线还需配独立读取器。[相关 issue](https://github.com/heitzmann/gdstk/issues/277) |

另在隔离环境运行两个版本的上游测试，gdspy 为 99 通过，gdstk 为 355 通过、5 个 Windows 专用路径用例在 macOS 跳过。上表的短路径问题说明，即使通过原套件也有必要加入异构读写的测试。[gdspy 测试](https://github.com/heitzmann/gdspy/tree/v1.6.13/tests) · [gdstk 测试](https://github.com/heitzmann/gdstk/tree/v1.0.2/tests)

### 整库读取的本机基线

输入为公开 SKY130 高密度标准单元库，GDS 大小 4,182,250 B，SHA-256 为 `15240e34c50e42419336c0f3f498aaeac1e1e403c62134c0eee088225b69dc13`。又用 gdstk 读其 GDS、以压缩级别 6 和其他默认选项生成一份 442,947 B 的 OASIS。两组测试分别轮换工具，每轮新起 Python 进程，先导入包，再调用 gdspy.GdsLibrary(infile=...)、gdstk.read_gds/read_oas 或 KLayout Layout.read。每个工具预热一次，随后取 7 次中位数。计时范围为读取到完整内存对象，RSS 为读取结束时进程生命周期的峰值，含解释器及导入开销。所有支持该格式的工具均返回 437 个 cell。[固定版本的输入文件](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/blob/8ba54e723175036fbe1a3541c7a1141cfc4f83b9/flow/platforms/sky130hd/gds/sky130_fd_sc_hd.gds)

| 工具 | GDS 读取 / 峰值 RSS | OASIS 读取 / 峰值 RSS |
| --- | --- | --- |
| gdspy 1.6.13 | 616.25 ms / 83.16 MiB | 无 OASIS 入口 |
| gdstk 1.0.2 | 46.98 ms / 50.20 MiB | 13.70 ms / 49.44 MiB |
| KLayout 0.30.14 | 12.27 ms / 60.89 MiB | 23.26 ms / 61.22 MiB |

这是单机、小型标准单元库的热缓存整库读取，不能推出大文件吞吐或 Rust 的提速倍数。上游 README 的历史性能表对比的是 gdspy 1.6.13 与 gdstk **0.9.41**。其 GDS 读取用例输入约 90 KiB，对象内存表测量的是 VMS 增量。大 OASIS 筛选需要另建基准。[上游基准说明](https://github.com/heitzmann/gdstk/blob/v1.0.2/README.md#benchmarks) · [读取脚本](https://github.com/heitzmann/gdstk/blob/v1.0.2/benchmarks/read_gds.py) · [内存测量](https://github.com/heitzmann/gdstk/blob/v1.0.2/benchmarks/run.py)

## Rust 内核如何保存版图

建议先用一个 Rust 核心 crate 管理模型、格式模块和查询，一个 PyO3 扩展 crate 暴露 Python 接口。命令行工具只需把 inspect、extract、convert 三个操作映射到同一内核，便于用户在 EDA 批处理脚本中调用。等依赖或发布时间确实需要独立时再拆分。下列边界在第一版就有实际用途。

1. **文件记录 → 事件 → 可选的内存版图。** 扫描层、计数和按层导出共用解码器。调用者可以消费事件，也可以收集为 Library。GDS 支持顺序读写。可寻址的文件额外建 cell 偏移索引。OASIS 按顺序维护模态值、相对坐标、名字表与 CBLOCK 解压上下文。只在状态已还原后过滤对象。向前引用用符号或编号占位。按顶层提取依赖闭包时，对可寻址输入先建索引再读取所需 cell，对管道说明暂存或顺序模式的代价。普通文件偏移无法直接定位压缩块内的任意图元。[gdstk OASIS 解析](https://github.com/heitzmann/gdstk/blob/v1.0.2/src/library.cpp) · [过滤设计讨论](https://github.com/heitzmann/gdstk/issues/280#issuecomment-2498940220)
2. **磁盘网格与连续几何。** 已落格的坐标用有符号整数 DBU 保存，模型初选 i64。GDS 写出时检查 i32 范围，坐标差、叉积、面积与阵列乘法采用加宽及溢出检查。单位保留源编码或足够精度，旋转、倍率、曲线计算延迟到实际需要时。只在明确的网格转换边界量化一次。GDS 还需覆盖大端、REAL8 的十六进制指数、负 WIDTH 的绝对宽度语义、STRANS 标志和斜 AREF。AREF 两个端点对应整列数和整行数乘 pitch，末个实例的位置另算。[Calma Release 6.0 手册，第 3 章](https://bitsavers.trailing-edge.com/pdf/calma/GDS_II_Stream_Format_Manual_6.0_Feb87.pdf) · [gdstk AREF 修复](https://github.com/heitzmann/gdstk/pull/334)
3. **层次、形状和属性各自建模。** Library 持有稳定 CellId 与名称索引，Reference 保存目标、变换与重复。图元也可附 OASIS repetition。串行扫描、包围盒查询和写回默认保留紧凑阵列。展平是显式操作，有深度和实例数预算。保存 Polygon、Path、Text、原生圆和适用的紧凑形状，以及带作用域的有序属性。高层 FlexPath/RobustPath 生成器可稍后加入。精确 bbox 与快速外包框要分别命名，嵌套任意角旋转尤其需要这个区别。[gdstk Repetitions 教程](https://heitzmann.github.io/gdstk/how-tos.html#repetitions) · [gdspy 嵌套旋转反例](https://github.com/heitzmann/gdspy/pull/161#issuecomment-745400059)
4. **明确“保存”的级别。** 同格式无编辑的原样转交可以校验字节。正常重编码要求文档承诺的字段和几何等价，允许时间戳、压缩块布局变化。跨格式转换先检查可表示性。每条损失记录给出 cell、层/类型、源特征、目标格式、采用策略及数量。例如 OASIS 通用属性、层名、不规则重复，或带方向和锚点的 GDS TEXT。默认严格模式遇到无法表达的特征就报错。可选策略包括展开到给定预算、显式属性映射、按容差折线化。在临时输出完整通过检查后再替换目标文件。[gdstk Library](https://heitzmann.github.io/gdstk/library/gdstk.Library.html) · [上游 TEXT 说明](https://github.com/heitzmann/gdstk/blob/v1.0.2/python/docstrings.cpp#L2374-L2377)
5. **给今后的格式留下边界。** gdstk 读取 OASIS CIRCLE 时按容差生成 polygon，也会消费并报告忽略部分 X 记录。建议在源格式层保留可识别的参数及上下文。仅对边界和依赖已知的载荷提供透传。即使 XGEOMETRY 的载荷不解释，仍可能要更新坐标、层或重复。无法确定边界的新记录要停在可诊断的位置。编辑名称表、改变 DBU 或跨格式导出时重新验证透传是否成立。[CIRCLE 实现](https://github.com/heitzmann/gdstk/blob/v1.0.2/src/library.cpp#L2292-L2329) · [KLayout 对 XGEOMETRY 的处理](https://github.com/KLayout/klayout/blob/a3319d37ba8b169c68d96a1dbf062480e832b934/src/plugins/streamers/oasis/db_plugin/dbOASISReader.cc#L3540-L3606)

**首版的格式验收样例**

| 文件里的特征 | 输入、编辑和输出时应怎样处理 |
| --- | --- |
| GDS 长轮廓、BOX、NODE、STRANS | 原 Calma 手册对 BOUNDARY 给出含闭合点的 200 点约束，gdstk 默认以 199 个顶点为限进行 fracture。实际也有多段 XY 的方言。应单列传统兼容输出、扩展输入与分割后的属性归属。gdstk 把 BOX 读成 Polygon，对 NODE 和绝对角度/倍率有限制。注明每种记录能否原样保留、能否编辑、能否跨格式表达。[Calma 手册](https://bitsavers.trailing-edge.com/pdf/calma/GDS_II_Stream_Format_Manual_6.0_Feb87.pdf) · [gdstk 读入分支](https://github.com/heitzmann/gdstk/blob/v1.0.2/src/library.cpp#L1066-L1075) · [gdstk 写出选项](https://heitzmann.github.io/gdstk/library/gdstk.Library.html) · [多段 XY 的实现例](https://docs.rs/gdsii/0.3.0/gdsii/) |
| OASIS 整数、点列、紧凑形状与重复 | 逐项覆盖变长整数、有符号增量、曼哈顿/八方向/任意方向点列、矩形/梯形/圆和各种重复编码。保留形状类型与重复参数，确需展开时计算实例数与最大内存。用字段级断言检查半宽与模态继承。[gdstk 基础编解码](https://github.com/heitzmann/gdstk/blob/v1.0.2/src/oasis.cpp) · [KLayout OASIS 用例](https://github.com/KLayout/klayout/tree/a3319d37ba8b169c68d96a1dbf062480e832b934/testdata/oasis) |
| OASIS 中跨记录的依赖 | 写名字表前先分配稳定编号，选择与 seek 能力相容的偏移表布局，收尾时生成对应签名。在能够证明输入状态独立前按顺序解码压缩数据，只把已解码的独立 cell 交给后续并行任务。基准分别报告解压、解码和对象构造成本。[gdstk 库读写实现](https://github.com/heitzmann/gdstk/blob/v1.0.2/src/library.cpp) |

### Python 的第一条用例

下面是拟议接口，用于评审命名及错误语义。读入大文件时，让层筛选发生在 Rust 端。Python 用户也可以显式加载完整 Library，通过 cell 或批量点数组编辑。

```python
import layouttk as lt

with lt.open_layout("chip.oas") as source:
    print(source.units, source.top_cells())
    report = source.extract(
        "metal.gds",
        top="CHIP",
        layers=[(67, 20)],
        include_dependencies=True,
        on_loss="error",
    )
```

用 PyO3 包装同一套 Rust 操作及错误类型，maturin 构建 wheel。提供类型标注和批量 NumPy 整数点接口，明确 dtype、形状、非连续切片的复制成本，以及关闭文件后句柄是否仍有效。先用 Rust 所有的缓冲区或副本处理长任务，再允许 `Python::detach`。可写 NumPy 视图必须有独立的生命周期和同步约束。建议在干净的 Linux x86-64、macOS arm64、Windows x64 环境实装测试，再按用户部署环境确定支持的 Python/NumPy 和 ABI 矩阵。[PyO3 并行指南](https://pyo3.rs/main/parallelism) · [rust-numpy 借用约束](https://docs.rs/numpy/latest/numpy/borrow/) · [maturin 分发](https://www.maturin.rs/distribution.html)

### 哪些 Rust 组件先做对照

| 候选 | 值得验证的能力 | 采用前的判据 |
| --- | --- | --- |
| gdsii 0.3.0 / gds21 0.2.0 | 前者提供借用输入切片的 GDS 事件与 writer，后者提供面向格式的记录和内存树 | 用 multi-XY、非标准记录和单位测试决定复用范围。借用完整输入切片的性能与真正从有界缓冲区读取分别测量。[gdsii](https://docs.rs/gdsii/0.3.0/gdsii/) · [gds21](https://docs.rs/gds21/0.2.0/gds21/) |
| laykit 0.0.5 / libreda-oasis 0.0.5 | 前者已有双格式和流式 API，其统一 Library 会将 OASIS 归一到 GDSII。后者提供 OASIS reader/writer | 比较各自原生 reader 对属性、重复和 CBLOCK 的覆盖。规划中先将 libreda-oasis 用作独立测试工具，其发行元数据标为 AGPL-3.0-or-later，决定产品依赖前核对分发要求。[laykit 的模型说明](https://docs.rs/laykit/0.0.5/laykit/library/struct.Library.html) · [libreda-oasis 包与许可](https://crates.io/api/v1/crates/libreda-oasis/0.0.5) |
| i_overlay / Clipper2 | 前者提供 Rust 整数布尔内核与多种填充规则。clipper2 crate 封装原生 C++ | 用同一组孔洞、触边、自交、共线、负 offset 与大坐标用例比较。检查坐标范围、合并规则、桥接孔洞和跨平台 wheel 的代价，再确定布尔及 offset 的实现。[i_overlay 的范围约束](https://docs.rs/i_overlay/9.2.1/i_overlay/) · [clipper2 绑定](https://docs.rs/clipper2/0.6.1/clipper2/) · [gdstk 的孔洞处理](https://github.com/heitzmann/gdstk/blob/v1.0.2/src/clipper_tools.cpp) |

## MULTIGON 应在什么时候实现

**OASIS 基础格式与曲线扩展需要单独声明。** SEMI 商店列出的基础版本为 P39-0416。修订活动 7239 的目标包括减少实现歧义和规范自定义数据。立项表不能作为已发布的新规范。OASIS.MASK 又有面向掩模设备的 P44，应单独列入能力表。[SEMI P39](https://store-us.semi.org/products/p03900-semi-p39-specification-for-oasis%C2%AE-open-artwork-system-interchange-standard) · [修订活动 7239](https://downloads.semi.org/web/wstdsbal.nsf/18a679096dfd445188256d35007d447d/b3a5767168c3b86388258b080072b3d9!OpenDocument) · [SEMI P44](https://store-us.semi.org/products/p04400-semi-p44-specification-for-open-artwork-system-interchange-standard-oasis-%C2%AE-specific-to-mask-tools)

MULTIGON 已有实验性规范 **P49-0823**，用样条描述曲线图形。SEMI 于 2023 年宣布以 Preliminary Standard 批准。公开产品页同时列有 “Preliminary / Current” 和预计 2025 年 8 月撤下的原说明。本次未核实后续转正、延期或替代版本，亦未核对付费条文，因此无法据此确定当前规范效力或实现记录编码。现有 P39 读者没有读取含该扩展文件的保证。已有商业工具可用作互操作参照，例如 neoEBV 可显示控制点，并在 2026 年发布过 MULTIGON 显示修复。[SEMI 批准公告](https://www.semi.org/en/standards-watch-2023-jun/new-preliminary-standard-for-curvilinear-approved) · [P49 摘要与状态](https://store-us.semi.org/products/p04900-semi-p49-specification-for-experimental-curvilinear-multigon-extension-to-semi-p39) · [neoEBV 曲线视图](https://harbor.nippon-control-system.co.jp/ebv/en/docs/preference/format/oasiscl/) · [版本说明](https://harbor.nippon-control-system.co.jp/ebv/en/blog/2026/08/28/02.07.00-released/)

**现在做两件事。** 让形状类型和编解码能力可以随版本扩展，让“保存参数曲线”和“导出折线近似”成为独立操作。**启动 P49 编解码的条件**是核定版本及可用规范，取得来源与使用条件清楚的曲线文件，以及至少一种独立读取工具或供应商给出的预期解码结果。先验控制点、段连接与闭合，再验一次原生读写。导出 GDSII/基础 OASIS 时，按调用者给定的物理误差约束，在目标 DBU 上检验轮廓偏差、孔洞/连通性和顶点数。超出误差预算应返回诊断。商用查看器能显示曲线，只证明存在可用读者。

## 分阶段开发与发布条件

工期按 **1 位熟悉 Rust 和版图格式的全职工程师**估算，以能稳定复现的常用子集为首版，且假设能取得所用版本的格式资料。以下为工程人周，各阶段完成时按实测风险重估。P49 单独立项。

| 阶段 | 交付物 | 通过条件 | 估算 |
| --- | --- | --- | --- |
| M0　固定语义和样本 | 把上述实测变成可重跑样例。建“读、写、同格式保留、跨格式降级”能力表。试用 Rust 候选读器 | 两代上游和独立读取器的版本固定。每个样本标来源、哈希、DBU、预期结构和独立参考。至少一个反例能识别几何以外的损失 | 1–2 人周 |
| M1　GDSII 与首个 Python wheel | Rust 顺序扫描、内存 Library、读写 BOUNDARY/PATH/TEXT/SREF/AREF、属性和单位。Python 可读取、建 cell、写回。BOX、NODE 与扩展记录列出保真范围 | 双向互读覆盖非零原点阵列、REAL8、负线宽、长轮廓与标签。半格舍入及输出错误均有断言。干净环境可 pip 安装 | 3–5 人周 |
| M2　OASIS 常用记录与筛选 | 显式/隐式名称、引用、绝对/相对坐标、基本几何、PATH、TEXT、repetition、属性、层名、CBLOCK、END 与校验。顺序层筛选 | 严格/非严格名称表布局、前向引用、梯形模态、压缩块及重复类型有对照。对无签名、CRC32 和 checksum32 分别验证，后两种方式均覆盖签名不匹配。选层结果与完整读取后筛选相同 | 5–8 人周 |
| M3　端到端 v0.1 | Rust crate、Python wheel 和命令行工具的候选版本。按顶层提取依赖、双向转换、结构化损失报告、迁移示例和多平台安装矩阵 | 两套独立工具读回选定用例，上表三种正确性检查通过。大文件筛选实测达标。每个未覆盖记录能指出位置和处理结果 | 2–4 人周 |
| M4　几何构建与操作 | 分批加入 boolean、offset、slice、inside、fracture、精确层次查询，再补 FlexPath/RobustPath、参数曲线与下游脚本迁移 | 整数输入的可表达结果通过逐层 XOR。涉及逼近的操作满足公开容差。批量 Python 调用和纯 Rust 都有端到端数据 | 首批 5–9 人周，复杂路径另估 |
| M5　P49 实验支持 | 按核定版本提供显式启用的原生读写、参数检查和容差驱动的折线导出 | 有独立样本完成双向交叉验证，并报告误差和压缩/顶点代价后，再对外列出具体支持项 | 取得规范和样本后估算 |

### 性能与正确性如何判定

- **三种正确性分别比较。** 同一网格下逐层做零容差 XOR。按 cell 名、依赖、阵列向量、变换与元素类型比结构。单独检查单位、文本、层名、属性类型/字节和出现次数。对要求原样转交的片段再做字节校验。KLayout 的 Diff 默认会忽略部分属性，需要显式打开或自行断言。对于极大阵列，按单元或窗口验证并解析核对重复参数，避免测试器先把整库展平。[KLayout Diff](https://www.klayout.de/doc/manual/diff.html) · [KLayout XOR](https://www.klayout.de/doc/manual/xor.html)
- **语料按用途选取。** 小文件用手算坐标和上游回归。格式覆盖用 KLayout 的 OASIS 语料。标准单元和多层布局用 SKY130、Caravel。再用固定随机种子生成深层引用、巨型重复、密集平面几何、长属性、多个 CBLOCK 及可控选层比例。分发前逐份记录许可和来源，受限版图可在持有人环境运行相同指标。[KLayout OASIS 语料](https://github.com/KLayout/klayout/tree/a3319d37ba8b169c68d96a1dbf062480e832b934/testdata/oasis) · [Caravel 的两个约 53–55 MB 输入](https://github.com/efabless/caravel_user_project/tree/f534826abc72af4f9d467446b8b82c9471df68da/gds)
- **分开测扫描、整库、筛选、转换和几何操作。** 数据集至少含小文件、数十 MB 的公开版图，以及 1 GiB、10 GiB 两档合成文件。固定工具与编译版本、硬件、线程数、缓存状态、压缩和输出内容，报告耗时中位数、MiB/s、峰值 RSS、输出大小。完整物化只与完整物化比较。对重复多的芯片同时记录存储图元数和逻辑实例数。Rust 和 Python 批量入口分开计时。
- **首版性能验收建议。** 构造两份名称表规模、最大 CBLOCK 和命中输出均相同的输入，第二份只把未命中的几何扩大 10 倍。以流式输出运行，目标为峰值 RSS 至多升至 1.5 倍，且两份输出语义完全一致。另用所选层仅含 1% 图元的 1 GiB 样本，与本实现全量加载后再筛相比，暂定峰值 RSS 至少减半。M0 公布生成规则和基线后再锁定阈值。吞吐目标按读写模式和硬件制定。
- **异常输入与资源上限也要测试。** 对截断记录、长度溢出、非法引用、循环层次、丢失模态值、校验不符、过大解压块与阵列展开编写负例，并对底层解码器做模糊测试。报告文件位置。对 CBLOCK 内错误同时给出块位置与解压后偏移。限制可配置且可查询，超限后原目标文件应完整保留。

### 首轮两周的工作顺序

1. 固定上游与独立读取器版本，把半网格、短 PATH、旋转阵列和元数据降级四种现象写成独立输入与预期。确定 DBU、舍入、严格转换和未解析引用的公开约定。
2. 用同一批 GDS 输入评估现有 Rust reader，比较记录覆盖、借用边界、可寻址和不可寻址输入、依赖许可，决定直接复用或实现薄记录层。同时写出 OASIS 模态更新和前向引用的最小用例。
3. 让 Python 能打开 GDS、读取 TOP 及其依赖，并在原网格上写回。用 KLayout 核对结构和几何。以此校准 M1/M2 的估算，并选定第一份用于选层性能验收的大样本。
