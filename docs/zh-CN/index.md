# GDSII 与 OASIS 版图工具

layouttk 是用于处理 GDSII 和 OASIS 版图的开源工具，提供 Python 库、Rust 库和命令行。它能生成层级版图，按层筛选几何，提取顶层单元及其依赖，并预检格式转换。版图坐标以整数数据库单位（DBU）保存。

可从 GitHub Releases 单独下载[原生桌面查看器](desktop.rst)预览版。试着生成一组[环形谐振器](photonics-design.rst)或[线宽与间距测试图形](test-patterns.rst)，在查看器中量测并比较，再按[交付清单](handoff.rst)核对结果。

在 [GDSII 与 OASIS 版图示例集](gallery.rst)查看 SKY130、ASAP7 和硅光版图。从[快速入门](getting-started.md)生成一份可在 KLayout 中打开的版图。处理现有文件时，可先用[命令行](command-line.md)查看顶层单元、图层和精度。从 gdspy、gdstk 或 KLayout 迁移时，先查看[工具对比与选型](alternatives.rst)和[坐标单位与互操作示例](interoperability.md)。

[项目主页](https://layouttk.readthedocs.io/) · [GitHub](https://github.com/nanoOPC/layouttk) · [PyPI 上的 layouttk Python 包](https://pypi.org/project/layouttk/) · [crates.io](https://crates.io/crates/layouttk) · [AI 文档索引](https://layouttk.readthedocs.io/en/latest/llms.txt) · [AI 完整参考 (llms-full.txt)](https://layouttk.readthedocs.io/en/latest/llms-full.txt)

交付窗口版图时，可用 `clip --keep-hierarchy` 保留完全落在窗口内部的子单元和紧凑规则子阵列。构建掩模时，可用 Python 放置器件阵列、对准标记和游标。[命令行指南](command-line.md) · [Python 工作流](python-workflows.md) · [真实版图图解](python-visual-workflows.rst)

```{toctree}
:maxdepth: 2
:caption: 入门与参考

getting-started
alternatives
gallery
command-line
desktop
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
gdspy 功能对照 <https://github.com/nanoOPC/layouttk/blob/main/docs/gdspy-coverage.md>
```

```{toctree}
:maxdepth: 1
:caption: 开发与验证

roadmap
筛层基准 <https://github.com/nanoOPC/layouttk/blob/main/docs/benchmarks.md>
三平台验证 <https://github.com/nanoOPC/layouttk/blob/main/docs/ci.md>
发布指南 <https://github.com/nanoOPC/layouttk/blob/main/docs/releasing.md>
社区需求 <https://github.com/nanoOPC/layouttk/blob/main/docs/community-needs.md>
立项调研 <https://github.com/nanoOPC/layouttk/blob/main/docs/upstream-research-and-roadmap.md>
```
