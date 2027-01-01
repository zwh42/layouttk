# GDSII 与 OASIS 版图工具

打开芯片、掩模或光子版图，查看图层、修改多边形顶点，或将局部区域导出为 SVG。桌面应用、Python、命令行和 MCP 共用 Rust 引擎。版图坐标以整数数据库单位（DBU）保存。

```{container} quicklinks
[桌面应用](desktop.rst)
[3D 视图](viewer-3d.md)
[Python](getting-started.md)
[命令行](command-line.md)
[Agent 与 MCP](agents.md)
```

[![在硅光分光器上框选 55 × 30 微米的三层区域](../images/svg-clip-desktop-zh.png)](desktop.rst)

## 用示例版图试一遍

- **查看 3D 截面。** 打开 [ASAP7 示例](viewer-3d.md)，选中图层后按 **X** 剖切。桌面应用按 ⌘4 或 Ctrl+4 打开原生窗口。
- **导出三层 SVG。** 打开干涉仪，在图层搜索框输入 `1/0 1/10 1/99` 并回车，选“框选 SVG”，拖出矩形。
- **修改一个顶点。** 打开反相器，按 **Q**，选择顶点，输入新坐标，保存副本。[实操指南](layout-exchange.md)用 Python、命令行和 MCP 重复这两个操作，再用 KLayout 读回核对。
- **查看大文件。** 按 ⌘⇧L 或 Ctrl+Shift+L，只读打开所选图层。[行业调研](industry-workflows.md)说明适用范围和限制。

[桌面手册](desktop.rst)介绍各平台的安装和语言设置。

## 设计与交付

试着生成一组[环形谐振器](photonics-design.rst)或[线宽与间距测试图形](test-patterns.rst)，在查看器中量测并比较，再按[交付清单](handoff.rst)核对结果。

在 [GDSII 与 OASIS 版图示例集](gallery.rst)查看 SKY130、ASAP7 和硅光版图。从[快速入门](getting-started.md)生成一份可在 KLayout 中打开的版图。处理现有文件时，可先用[命令行](command-line.md)查看顶层单元、图层和精度。从 gdspy、gdstk 或 KLayout 迁移时，先查看[工具对比与选型](alternatives.rst)和[坐标单位与互操作示例](interoperability.md)。

[项目主页](https://zwh42.github.io/layouttk/) · [GitHub](https://github.com/zwh42/layouttk) · [PyPI 上的 layouttk Python 包](https://pypi.org/project/layouttk/) · [crates.io](https://crates.io/crates/layouttk) · [AI 文档索引](https://layouttk.readthedocs.io/en/latest/llms.txt) · [AI 完整参考 (llms-full.txt)](https://layouttk.readthedocs.io/en/latest/llms-full.txt)

交付窗口版图时，可用 `clip --keep-hierarchy` 保留完全落在窗口内部的子单元和紧凑规则子阵列。构建掩模时，可用 Python 放置器件阵列、对准标记和游标。[命令行指南](command-line.md) · [Python 工作流](python-workflows.md) · [真实版图图解](python-visual-workflows.rst)

```{toctree}
:maxdepth: 2
:caption: 入门与参考

getting-started
alternatives
gallery
command-line
agents
desktop
viewer-3d
layout-exchange
python-api
Rust API <https://docs.rs/layouttk/latest/layouttk/>
```

```{toctree}
:maxdepth: 2
:caption: 工作流

engineering
public-layouts
python-visual-workflows
python-workflows
test-patterns
photonics-design
handoff
interoperability
silicon-photonics
polygon-drafts
raster-images
gdspy 功能对照 <https://github.com/zwh42/layouttk/blob/main/docs/gdspy-coverage.md>
```

```{toctree}
:maxdepth: 1
:caption: 开发与验证

roadmap
industry-workflows
筛层基准 <https://github.com/zwh42/layouttk/blob/main/docs/benchmarks.md>
三平台验证 <https://github.com/zwh42/layouttk/blob/main/docs/ci.md>
发布指南 <https://github.com/zwh42/layouttk/blob/main/docs/releasing.md>
社区需求 <https://github.com/zwh42/layouttk/blob/main/docs/community-needs.md>
立项调研 <https://github.com/zwh42/layouttk/blob/main/docs/upstream-research-and-roadmap.md>
```
