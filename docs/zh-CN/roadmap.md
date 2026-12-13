# layouttk 产品定位与开发路线图

**layouttk 的目标是让工程师用同一套工具设计、审阅和交付 GDSII / OASIS 版图。** 以一次试流片为例，工程师先用 Python 扫描参数、生成测试图形或光子器件，在独立桌面应用中检查尺寸和层级，再用 CLI 或 MCP 重跑检查并准备交付包。各入口对同一份文件应给出一致的物理尺寸、实例位置和诊断。

## 0.6.0 交付范围

- [桌面审图](desktop.rst)已有 macOS SwiftUI、Windows WPF 和 Linux GTK4 三个只读界面。Rust 内核提供带索引的视口查询、版图比较和格式预检。在[一亿次放置的阵列基准](https://github.com/nanoOPC/layouttk/blob/main/desktop/benchmark.md)中，两种格式分别验证了 64 个小视窗。MCP 新增只读工具 `layout_check` 和 `layout_verify`。
- Python 的 `patterns` 可生成[线宽与间距测试版图](test-patterns.rst)和清单。`photonics` 支持[按端口连接器件](photonics-design.rst)，可写入和读回 PinRec 与 DevRec 标记。
- [交付核对](handoff.rst)模块 `handoff` 将人工提供的外部检查结果关联到版图文件摘要。工艺签核仍由外部完成。0.6.0 的 MCP 仅限只读。原生 MULTIGON 仍需对应规范、样本与独立读器。

## 开发分支的新增功能

从 `codex/desktop-editing` 分支构建[原生客户端与引擎](desktop.rst)，可新建空版图或编辑工作副本。在 DBU 网格上绘制矩形、多边形和路径。通过点选或框选成组操作图形，可拖动吸附、输入精确位移、旋转、翻转、复制、换层和删除，也可修改顶点或路径宽度。移动直接引用和修改共享标签有单独命令。编辑可撤销、重做，完整工作副本可另存为新文件。画布可跟随系统或选择深浅外观，放大后点缩略图可重新定位视图中心。0.6.0 桌面下载包仍为只读版本。

开发版压缩包的 `examples/workbench` 中有两份练习，可从一个微环重建六个器件的排布，计算整层差集，并定位局部网格、宽度和间距问题。双图形布尔运算的练习在 `examples/booleans` 中。工艺签核仍需外部验证。

同一分支的 Python 包需从源码安装。可按以下步骤复验。

1. 在 [MCP 操作示例](command-line.md)中显式指定输出目录。生成线宽矩阵、抽层、裁片、转换后独立读回，再用同名输出验证不会覆盖已有文件。
2. 用 [微环示例](photonics-design.rst)的 `--audit` 核对 15 对连接和 6 个外部端口。交换两条连接的标识，芯层轮廓不变，仍应检出两对缺失连接和两对意外连接。
3. 运行[交付附件核对](handoff.rst)，在版图不变时替换一份报告。该项应变为 `mismatch`，整体 `complete` 为假。实际工艺、签核规则与接收要求仍由接收方提供。

## 0.5.1 发布时的能力与差距

下表以 **0.5.1** 发布版为基线，核对日期为 2026-12-12。后文保留最初建议的开发顺序和验收条件。

| 现有工作流 | 0.5.1 可用能力 | 当时的缺口 |
| --- | --- | --- |
| 从 gdspy、gdstk 迁移生成脚本 | Python 的 `Layout`、`Cell`、`Region`、`FlexPath`、`RobustPath` 支持层级、布尔、偏置和变宽路径。可与 NumPy、PyTorch 交换轮廓。 | 按脚本验证单位、角度、舍入、阵列及属性。优先补可复用的参数扫描与器件构建示例。迁移需要调整 API。 |
| 用 KLayout 做抽层、裁片、比较和审图 | 支持解码时筛层、保层级裁片、逐层异或（XOR）、SVG 和离线交互 HTML。 | 桌面应用要能直接打开文件，连续浏览大版图，量测并追溯到源实例。保留 KLayout 作为独立读器。 |
| 生成掩模测试图形 | `shapes` 和 `templates` 有条纹、对准标记、双层游标、器件阵列和晶圆排布。 | 把编号、参数、放置位置和预期尺寸对应起来，让测试人员能从编号找到实物。 |
| 设计光子集成电路 | 已有镜像旋转锥形波导的 GDSII 标签示例和 SiEPIC openEBL 干涉仪的 OASIS 样本。 | 需要理解具体工艺的端口、截面和连通约定，支持器件放置、连接和读回检查。 |
| 处理曲线与跨格式交付 | 支持 OASIS 1.0 原生圆、重复、名称表和类型化属性。路径构造可按容差采样，目标编码器能诊断不可表示的字段。 | 原生 MULTIGON 需单独的模型和编解码。转成多边形时需要可量测的误差界限。 |
| 准备流片文件 | `check` 预检目标编码，`verify` 分开比较放置几何和存储记录。 | 需要按选定工艺核对层表、制造网格、顶层和交付清单，关联代工方要求的外部验证结果。 |

[gdspy 功能对照](https://github.com/nanoOPC/layouttk/blob/main/docs/gdspy-coverage.md) · [迁移与互操作](interoperability.md) · [Python 构建示例](python-workflows.md) · [硅光交付约定](silicon-photonics.md)

## 一个内核，四种使用方式

Rust 内核和公开 crate 负责文件、层级、几何、网格换算和目标格式校验。存储坐标使用有符号整数数据库单位（DBU）。每个结果都应能说明一个 DBU 的物理长度、选定的根单元和层，以及坐标属于单元定义还是放置后的实例。跨网格时显式选择精确换算或舍入。

- **PyPI 库**供工程师构建和编辑设计。`pip install layouttk` 提供 Python 3.11+ 库。NumPy、PyTorch、图像和 MCP 按需安装。
- **独立 CLI**供终端、CI 和离线服务器使用，单独分发。保留已有参数、退出码、`--format json` 与 JSONL `batch`。仓库 [Skill](https://github.com/nanoOPC/layouttk/blob/main/.agents/skills/layouttk/SKILL.md) 提供可重放的操作示例。
- **本地 MCP** 通过 `layouttk[mcp]` 安装。`layout_metadata` 与 `inventory --summary` 共用扫描逻辑，`layout_check` 预检格式转换，`layout_verify` 比较文件。这三项工具均为只读操作。源码版开启写入后返回相对根目录的产物路径和文件字节数。
- **独立桌面 GUI** 通过 GitHub Releases 单独分发。原生界面管理视口、图层样式和选择状态。编辑分支由共享引擎管理工作副本、历史记录和文件写出。Python、CLI 和 MCP 仍可在无显示环境中运行。

## 两个现在就能复验的案例

在仓库根目录使用 0.6.0 CLI，输出放在新的工作目录。样本来源、哈希和许可见[公开版图清单](https://github.com/nanoOPC/layouttk/tree/main/tests/fixtures/public_layouts)。

```sh
mkdir -p work
layouttk extract tests/fixtures/public_layouts/sky130-inv.gds work/sky130-metal.oas \
  --top sky130_fd_sc_hd__inv_1 --layer 68/20
layouttk query bounds work/sky130-metal.oas --cell sky130_fd_sc_hd__inv_1
layouttk verify tests/fixtures/public_layouts/sky130-inv.gds work/sky130-metal.oas --layer 68/20
```

在 1 nm 网格上，边界为 `[[0,-240],[1380,2960]]` DBU，`geometry_equal` 与 `stored_equal` 都为真。这个结论只覆盖选定的 `68/20` 层。

```sh
layouttk check tests/fixtures/public_layouts/openebl-mzi.oas --to gds --json
```

这条命令**预期退出码为 1**。完整文件中有 26 处图形重复和 3 处不规则放置偏移无法直接写成 GDSII，`can_write` 为假。若只需审阅，可在 OASIS 中[给 108 个放置图形加包围盒](public-layouts.md)，单独核对原 `1/0` 层。芯层一致仍需另查端口、文字与属性。

## 建议开发顺序与验收

先确定一份能手算尺寸的测试版图。它能检出两类容易漏掉的错误，即面积不变的图形位移和轮廓不变的编号错误。桌面审图、MCP 和光子设计随后可以并行开发，共用它做回归。流片试点依赖具体工艺资料，MULTIGON 由规范和独立样本决定进度。

### 1. 交付可复现的线宽与间距测试版图

用 Python 从一张参数表生成 3 × 3 矩阵。每组是一个子单元，在 `1/0` 层画 10 条平行竖线，线长 10 µm，线宽取 80、100、120 nm，相邻边间距取 100、150、200 nm。网格为 1 nm，各组互不重叠。在其他层放编号、对准标记和双层游标。这些数值只用于回归测试。[线宽与间距示例](test-patterns.rst)提供生成脚本，并可生成两份用于比较的修改副本。

- **产物**包括生成脚本、GDSII、OASIS 和清单。每行清单记录编号、子单元、顶层原点、线宽、间距和层。重跑时相同参数应得到同一组编号和几何。
- **独立读回**时，用 KLayout 从参数表构造参照，逐层 XOR 应为空。读回 9 组、90 条线，`1/0` 总面积为 90 µm²。100 nm 线宽、150 nm 间距的一组横跨 `10 × 100 + 9 × 150 = 2350` nm。逐个核对编号、位置和引用。
- **脚本迁移**用同一参数表对照 gdspy 的 GDSII 和 gdstk 的 GDSII、OASIS。固定物理网格，增加一组旋转阵列，分别核对步距、方向、标签和逐层几何。记录需要改写的 API 和无法保留的字段。
- **反例测试**将原件分别与两份修改过的副本做全层比较。只改一个 TEXT 编号时，`geometry_equal` 为真，`stored_equal` 为假，报告指出文字所在单元。把一条竖线水平移动 1 DBU 时，总面积不变，`1/0` 层的 XOR 面积应为 20,000 DBU²。参见[模板测试](https://github.com/nanoOPC/layouttk/blob/main/tests/test_mask_templates.py)。

### 2. 在独立桌面应用中审图和编辑

首版直接打开两种文件，提供单元树、图层开关、平移缩放、测距、点选和差异定位。复用文件清单和窗口查询，为连续浏览缓存层级边界与空间索引。点选结果保留实例路径、阵列下标、局部坐标和顶层坐标。

**验收**时无需先导出 HTML。打开第一步的两种格式，都能量出 2350 nm。分别与修改过的副本比较，跳到偏移的条纹和改名的标签。再用[一亿次宏单元放置的回归样本](https://github.com/nanoOPC/layouttk/blob/main/tests/test_file_workflows.py)连续查看相邻小窗，逐窗与参考裁片比较。记录首次显示时间、后续视口延迟、峰值内存和扫描次数。平移时不得逐帧重扫文件或展开全部实例，取消后旧视口结果不得覆盖新视口。

**绘图验收**时，在三个平台分别完成[桌面绘图练习](desktop.rst)。macOS、Windows 和 Linux 开发版压缩包均在 `examples/booleans` 目录中提供样例。两个 4 × 3 µm 的矩形重叠 2 × 2 µm。并集、交集、A 减 B、异或的面积应依次为 20、4、8、16 µm²。用 KLayout 独立读回 GDSII 和 OASIS，逐层核对轮廓，因为交换 A、B 后差集面积相同。分别验证替换和保留原图形，一次撤销应恢复全部原记录。再绘制、平移、删除多边形和路径。修改顶点和路径宽度后，核对层、属性及路径样式保持不变。取消草稿不应改变版图。

**拖动验收**时，选中两个顶点偏离网格线的图形，拖动其中一个。松开鼠标后，两者应按相同的吸附位移一起移动，撤销一次即恢复两条记录。松开前按 Esc，版图与历史记录均应保持不变。平移画布只能改变视图。在缩略图中点击远处器件，画布中心应移到该处，缩放比例、选择和几何保持不变。

**框选和微环验收**时，排除只被部分框住的图形和隐藏图形，视窗帧被截断时拒绝框选。选中微环和总线的五个图形，复制为三列两行。将上排绕 y = 16000 DBU 的水平线翻转。两种格式都要读回 30 个独立图形，逐个核对 200 nm 的耦合间隙。只给左下器件的五个图形换层，另外 25 个图形应保持原状。撤销一次复原。

**图层运算和标记验收**时，用掩模样例计算 `1/0` 减 `2/0`，写入空层。结果应为六个矩形，总面积 19.2 µm²，与 `3/0` 层异或为空。另测源记录和目标层已有内容保持不变。在 `10/0` 层应能定位 3 DBU 的网格偏差、80 DBU 的线宽和 60 DBU 的间距。若有跳过记录或结果截断，应能看出检查范围不完整。

**编辑验收**时，放置同一子单元两次，其中一个引用带旋转。移动一个直接引用，另一个应保持原位。修改共享标签，两个实例应同步更新，另一条同名标签保持不变。依次撤销两次，放置几何和存储记录均应恢复。重做后另存，用 KLayout 独立读回。拒绝移动阵列和覆盖已有文件。另存失败后，工作副本与历史记录仍可用，原件及已有目标文件的字节均应保持不变。

在编辑分支的仓库根目录运行引擎测试和 GDSII、OASIS 独立读回检查。

```sh
cargo test --locked --manifest-path desktop/engine/Cargo.toml
cargo build --release --locked --manifest-path desktop/engine/Cargo.toml
uv run --no-project --python 3.11 --with klayout==0.30.14 python desktop/engine/tests/interop.py
```

### 3. 让 Agent 复现同一份检查与交付

先扩展 MCP 的只读查询、格式预检和比较，再接入生成、抽层、裁片和转换。写操作指定输出目录、目标路径与覆盖策略，沿用输入大小、解码和展开预算。

**验收时**用真实 stdio 客户端与 CLI 对照上述文件。分别覆盖相等、发现差异、格式不可写和比较未完成。检查字段、单元、层和诊断一致。拒绝越界路径、未经允许的覆盖和超预算请求，失败后保留旧目标。参见[协议测试](https://github.com/nanoOPC/layouttk/blob/main/tests/test_mcp.py)。

### 4. 按端口连接光子器件

第一种交换约定建议采用 [SiEPIC 的 PinRec 和 DevRec](https://github.com/SiEPIC/SiEPIC-Tools/wiki/Component-and-PCell-Layout)。由选定的工艺设计套件（PDK）提供层表和截面。先按端口连接直波导、锥形过渡和弯道，再生成一组不同耦合间隙的环形谐振器。为每个端口保存名称、中心、方向、宽度和截面标识。

以[锥形波导示例](python-workflows.md)为验收起点。它仅用 TEXT 标端口，需要按 PDK 补齐 PinRec 路径、标签和 DevRec 边界，从工艺映射或配套清单读取截面标识。用 SiEPIC 读回 GDSII，检查镜像、旋转后的端口和连接。输入端应在 `(3000, 2000)` DBU、朝向 270°，输出端应在 `(3000, 12000)` DBU、朝向 90°。另测非正交接缝和环形间隙，分别记录采样容差、落格误差与最终尺寸。删掉一个识别标签或接错截面，即使芯层 XOR 为空也要报出问题端口。

### 5. 按一套工艺要求准备并验收流片包

先选定一套 PDK、规则文件版本和接收方提交要求。组装芯片时核对导入单元的命名冲突、缺失引用、层映射、制造网格及芯片到掩模版的坐标变换。交付目标格式版图、含 SHA-256 的清单、独立读回结果和外部检查报告。

**格式预检通过只说明目标编码器能写出文件。** 交付时请接收方按清单复核顶层、单位、层用途、尺寸、文字和属性。将适用的设计规则检查（DRC）、版图与原理图一致性检查（LVS）或光子连通检查绑定到同一份文件摘要。分别标明通过、失败、未运行和不适用。替换文件或遗漏必需检查后，交付包不得显示为通过。只有接收方确认的具体工艺和版本才记录为完成流片交付验证。

### 并行准备原生 MULTIGON

[SEMI P49 公开目录](https://store-us.semi.org/products/p04900-semi-p49-specification-for-experimental-curvilinear-multigon-extension-to-semi-p39)将 MULTIGON 描述为 OASIS 的实验性曲线扩展。先确认目标工具使用的规范修订版，收集可用于回归的独立样本和参考读器，再分步实现原生读取、保真写回和显式多边形化。

**原生往返**由支持该版本的另一工具读回，分别对照曲线段、控制点、连接、闭合、变换和属性。导出普通 OASIS 或 GDSII 时，由调用者指定近似容差，测量目标网格上的最大轮廓偏差和关键间隙。无法满足误差要求时报告位置并保留原目标。
