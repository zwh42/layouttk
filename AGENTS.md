# layouttk 项目说明

## 产品定位

layouttk 是无 GUI 依赖的 GDSII/OASIS 版图生成与处理工具。面向两类用户。Coding agent 通过 CLI、skill 或 MCP 完成文件任务。工程师在 Python 工作流中直接 `import layouttk`，与 NumPy、PyTorch 及其他库组合。Rust 内核为这些入口提供同一套文件读写、版图模型和校验逻辑。SVG 和独立 HTML 是可选输出，命令执行和库调用无需启动查看器。

## 工作流与验收

- CLI 覆盖生成、检查、提取和转换。从文件或标准输入读取声明式生成请求，输出能被独立读器打开的版图。供自动化消费的报告使用 JSON，失败以非零退出码结束，失败的写入保留原目标文件。扩展已有命令时兼容其参数、输出和退出行为。
- Python 覆盖构建、分析、编辑和文件交付。数组工作流要能从指定单元和层获取多边形、进行数组运算、写回并重新读出验证。区分局部存储边界和顶层坐标中的放置几何，文档写清 DBU、形状、dtype、共享和拷贝语义。NumPy、PyTorch 保持可选依赖。
- 图像工作流覆盖二维二值数组到指定版图层、版图窗口到 NumPy 掩膜和 PNG。灰度化与阈值由调用方决定。保持图像第 0 行朝上，明确像素对应的 DBU 和边界采样规则。在同一像素网格上验证整图和裁剪窗口逐像素相等，并独立验证生成版图的几何。Pillow 仅用于 PNG 输出。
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
- [项目能力评估与后续顺序](docs/agent-workflows.zh-CN.md) · [Python API](docs/en/python-api.md) · [Python 实例](docs/en/python-workflows.md) · [仓库内 skill](.agents/skills/layouttk/SKILL.md)
