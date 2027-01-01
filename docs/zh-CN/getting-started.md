```{include} ../quick-start.zh-CN.md
:end-before: 继续阅读
:relative-docs: zh-CN/
```

用 0.13.0 [编辑顶点和框选多层 SVG](layout-exchange.md)，或按[接入指南](agents.md)配置 MCP 和 Skill。

交互审图时，单独下载 macOS、Windows 或 Linux 版[桌面查看器](desktop.rst)。直接打开 GDSII 或 OASIS 文件，选择单元和图层后量测。CLI 和 Python 库可独立运行。

GitHub Release 提供 Linux（x86_64 和 ARM64，glibc 2.28+）、macOS（Intel 和 Apple 芯片）和 Windows x64 的预编译 wheel。

NumPy、PyTorch 和 PNG 输出是可选依赖，分别通过 `layouttk[numpy]`、`layouttk[torch]` 和 `layouttk[image]` 安装。

继续阅读[命令行参考](command-line.md)或 [Python 工作流](python-workflows.md)。[公开版图与 Agent 工作流](public-layouts.md)提供可复现的 OASIS 生成、PNG 和包围盒案例。坐标和读回对照见[互操作指南](interoperability.md)。
