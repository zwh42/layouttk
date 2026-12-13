# layouttk 项目说明

## 产品定位

layouttk 面向芯片、掩模与光子版图的设计、审阅和交付。目标是承接 gdspy、gdstk 的常用生成脚本和 KLayout 的部分处理与审图工作，覆盖参数化测试图形、光子器件、流片文件准备和未来的 MULTIGON 交换。

Rust 内核共享文件读写、版图模型和校验逻辑。工程师从 PyPI 安装 Python 库，与 NumPy、PyTorch 等组合使用。Coding agent 可通过 CLI 和 skill 完成文件任务，MCP 默认提供只读元数据、格式预检和比较。开发分支仅在指定根目录内已有的输出目录后开放生成、转换、抽层和裁片，所有写操作都要限制输出大小并拒绝覆盖。0.6.0 桌面下载包为只读查看器，`codex/desktop-editing` 分支的原生客户端与本地引擎需从同一份源码构建。现有 SVG 和离线 HTML 可用于预览，库、CLI 和 MCP 保持无 GUI 依赖。

## 工作流与验收

- CLI 覆盖生成、检查、提取和转换。从文件或标准输入读取声明式生成请求，输出能被独立读器打开的版图。供自动化消费的报告使用 JSON，失败以非零退出码结束，失败的写入保留原目标文件。扩展已有命令时兼容其参数、输出和退出行为。
- Python 覆盖构建、分析、编辑和文件交付。数组工作流要能从指定单元和层获取多边形、进行数组运算、写回并重新读出验证。区分局部存储边界和顶层坐标中的放置几何，文档写清 DBU、形状、dtype、共享和拷贝语义。NumPy、PyTorch 保持可选依赖。
- 图像工作流覆盖二维二值数组到指定版图层、版图窗口到 NumPy 掩膜和 PNG。灰度化与阈值由调用方决定。保持图像第 0 行朝上，明确像素对应的 DBU 和边界采样规则。在同一像素网格上验证整图和裁剪窗口逐像素相等，并独立验证生成版图的几何。Pillow 仅用于 PNG 输出。
- 桌面端由 SwiftUI/AppKit、WPF、GTK4 分别负责原生交互与显示。读取、视窗查询、预检和比较走 [本地引擎协议](desktop/engine/README.md)。缩略图的视野框按实际画布范围计算，排除引擎额外读取的区域。预览用的抽稀轮廓或阵列外框不得用于文件核验。修改协议时同步测试三个客户端，参见[桌面审图](docs/zh-CN/desktop.rst)。
- 桌面绘图在当前显示单元的整数 DBU 网格上吸附，图层使用 `(layer, datatype)`。客户端只保留草稿和有序选择，绘制、平移、删除及布尔运算由引擎核对源记录。`editable` 标识可平移或删除的本地非重复矩形、多边形和路径。修改顶点先用 `geometry` 读取源顶点或路径中心线，再用 `reshape` 写回同一记录，保留层、属性及路径样式。原记录与新记录各限 4096 个顶点，排除零宽路径。
- 智能吸附只使用同一帧的 `snap_points`。在屏幕距离 9 像素内取最近的直接顶点或整数中点，等距时优先顶点，排除正在编辑的记录。无目标或按住 Option / Alt 时保留网格吸附。禁止从抽稀轮廓推算控制点。拖动预览和提交使用同一坐标，松开只提交一次 `reshape`，取消不改历史。
- 框选只接受完整视窗帧内可见且 `local_bounds` 整体落在框内的可编辑记录。帧被截断或选中超过 4096 条时拒绝框选。框选新增项按源记录编号排序，点选保留选择次序。文档、单元或图层显隐改变时清空选择和旧标记。变换中心由引擎根据顶点与路径中心线节点的联合包围盒确定。核对半 DBU 中心和连续四次 90° 旋转后原坐标完全恢复。复制的行列数包括原位，最多 4096 个位置、4096 条新增独立记录，保留属性与路径样式。
- 双图形布尔运算要求两条不同且 `boolean_eligible` 为真的本地记录，仅限无属性、无重复的矩形或简单多边形。差集按点选次序计算 A 减 B，明确输出层和是否保留原图形。`editable` 和 `boolean_eligible` 缺失均按假处理。一次编辑作为一步撤销，独立读回时同时核对面积、逐层异或和输入保留策略。
- 图层布尔运算直接读取当前定义内两个不同层的非重复多边形，忽略文字和引用，遇到其他源几何则整次拒绝。向第三层追加结果，保留源记录及目标层已有内容。微环与总线按中心线半径和边缘间隙独立读回核验。局部规则检查只覆盖指定单元和层，显示检查数、跳过数和截断状态。不得把检查结果当作工艺签核。
- `add_cell` 创建独立空定义，`place` 在父单元中放置现有定义，拒绝循环引用。修改放置时保留目标、倍率和属性，先沿局部 X 轴镜像再逆时针旋转。移除实例时保留定义。参数化微环须由 `instance` 确认标记与几何一致，`ring_pcell` 修改参数时只为选中引用分离共享定义。核对 GDSII 和 OASIS 读回参数、父子关系和逐层几何。
- `drc` 按指定层检查根单元及其子孙单元中的放置几何，包含重复。标记坐标属于根单元，记录序号属于来源单元。最小面积用 DBU²，其他阈值用 DBU。区分遍历超限失败、检查报告截断和部分规则不适用。使用 `examples/precision` 核对局部检查与层次检查的覆盖差异。
- 桌面实例移动使用当前显示单元和 `instance_element`，仅接受单个直接引用。改标签使用源 `cell` 和 `element`，影响该记录的所有放置与重复。编辑、撤销、重做后刷新索引和视图，清除旧选择与比较结果。另存只向新路径写出完整工作副本，禁止覆盖。失败后保留工作副本、历史和已有文件。用 `desktop/engine/tests/interop.py` 独立读回两种格式。
- Skill 给出可执行的入口、参数和验证方式。新增 MCP 工具时复用已验证的 CLI 或 Python 操作，使用有类型的输入和结构化结果，并为路径读写和资源限制定义明确语义。
- 互操作以独立工具读回为准。分别检查放置后的分层几何、单元依赖、文本、重复和属性。gdspy/gdstk 用于迁移与回归验证，KLayout 用于独立读回和几何对照。

## 内核约定

- 存储坐标是有符号整数 DBU，`dbu_meters` 是一个 DBU 的物理长度，图层由 `(layer, datatype)` 标识。跨 DBU 操作用现有精确重网格或显式舍入接口。
- 将单元定义与实例放置分开。保留紧凑数组、属性所有者、值类型和用得上的名称表标识。筛层发生在解码期间，按根选择在读完后保留依赖。展开操作应保留明确的规模限制。
- 用现有目标编码器检查格式可表示性。遇到无法表达的语义，报告具体位置和字段并保留目标文件。扩展格式、绑定或 CLI 时，共享模型校验和写入实现。
- Rust 文件入口在 `src/lib.rs`，格式实现位于 `src/gds.rs` 和 `src/oasis/`，转换与重网格位于 `src/conversion.rs` 和 `src/resample.rs`。CLI 在 `src/bin/layouttk.rs`，PyO3 入口在 `src/python.rs`，Python 工作流在 `python/layouttk/`。

## 开发验证

- 运行 `cargo fmt --all -- --check`、`cargo clippy --locked --all-targets --all-features -- -D warnings` 和 `cargo test --locked --all-features`。保持 Rust 1.95 和 Python 3.11 的最低支持版本。
- 用 `maturin build --release --locked` 构建当前源码的 wheel，在隔离环境安装后运行 `python -m pytest tests`。涉及文件语义时使用测试中的 KLayout、gdstk 或 gdspy 独立验证。涉及数组时用相应可选依赖检查快照、共享和读写行为。
- [产品路线图与验收](docs/zh-CN/roadmap.md) · [Agent 与 Python 工作流](docs/agent-workflows.zh-CN.md) · [Python API](docs/en/python-api.md) · [Python 实例](docs/en/python-workflows.md) · [仓库内 skill](.agents/skills/layouttk/SKILL.md)

## 发布与文档同步

- 打标签前，以待发布的代码和发行包为准，核对英文 `README.md`、中文 `README.zh-CN.md` 及对应语言的用户文档。安装方式、公开 API、CLI 参数、行为限制和示例有变化时，同一版本同步更新两种语言。版本号以 `Cargo.toml` 为准。
- 同步更新 [layouttk 项目主页](https://zwh42.github.io/layouttk/) 与[文档索引](https://zwh42.github.io/layouttk/llms.txt) 中受影响的介绍、示例和链接。站点源文件位于 [`zwh42/zwh42.github.io`](https://github.com/zwh42/zwh42.github.io) 的 `_pages/layouttk.md` 和 `_pages/layouttk-llms.txt`。首页的 Python 和 CLI 快速入门代码块以 [中文快速入门](docs/quick-start.zh-CN.md) 为准。
- CI 构建中英文 HTML 手册，并用本次构建的 wheel 运行中英文 Python 入门示例。发布工作流核对 docs.rs 的版本化英文文档，并在包上传后检查线上首页的两个示例代码块。发布收尾时确认 Read the Docs 的发布版本、中英文入口及站点实际部署的介绍和文档链接。详见[中文发布流程](docs/releasing.md)和[英文发布流程](docs/en/releasing.md)。
