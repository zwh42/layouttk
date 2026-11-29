<h1 align="center">layouttk</h1>
<p align="center"><strong>GDSII 与 OASIS 版图处理工具</strong><br>Hierarchical layout processing for Rust and Python</p>
<p align="center">
  <a href="https://pypi.org/project/layouttk/"><img alt="PyPI version" src="https://img.shields.io/pypi/v/layouttk?logo=pypi&amp;logoColor=white"></a>
  <a href="https://crates.io/crates/layouttk"><img alt="crates.io version" src="https://img.shields.io/crates/v/layouttk?logo=rust"></a>
  <a href="https://github.com/zwh42/layouttk/actions/workflows/ci.yml"><img alt="GitHub Actions CI matrix" src="https://img.shields.io/badge/GitHub_Actions-CI_matrix-24292f?logo=githubactions&amp;logoColor=white"></a>
  <a href="https://docs.rs/layouttk/latest/layouttk/guides/"><img alt="Documentation on docs.rs" src="https://docs.rs/layouttk/badge.svg"></a>
  <a href="LICENSE"><img alt="Boost Software License 1.0" src="https://img.shields.io/crates/l/layouttk"></a>
</p>
<p align="center"><strong>简体中文</strong> · <a href="README.en.md">English</a> · <a href="https://zwh42.github.io/layouttk/">项目主页</a> · <a href="https://layouttk.readthedocs.io/en/latest/zh-CN/">中文文档</a> · <a href="https://layouttk.readthedocs.io/">English docs</a></p>

layouttk 在整数数据库网格（DBU）上读写 GDSII 和 OASIS。提取一个宏单元时，可以保留它引用的子单元，只读取需要的图层。工具由同一个 Rust 内核提供，可从 Python、Rust 或命令行调用。

Use layouttk to extract a cell and its dependencies, preserve layout properties and arrays, or compare geometry layer by layer. The Python interface also exchanges packed polygon coordinates with NumPy and PyTorch.

从 gdspy 或 gdstk 接入时，可以通过 GDSII 或 OASIS 交换版图，再用 KLayout 独立核对尺寸和放置后的分层几何。[gdspy、gdstk 与 KLayout 互操作指南](docs/zh-CN/interoperability.md)

## 安装 · Installation

| 使用方式 / Interface | 安装命令 / Command |
| --- | --- |
| Python 3.11+ | `python -m pip install layouttk` |
| NumPy | `python -m pip install "layouttk[numpy]"` |
| NumPy + PyTorch | `python -m pip install "layouttk[torch]"` |
| NumPy + PNG | `python -m pip install "layouttk[image]"` |
| Rust library | `cargo add layouttk` |
| Command-line tool | `cargo install layouttk --locked` |

Python 提供 Linux x86_64、macOS arm64 和 Windows x64 的 wheel。Rust 源码构建需要 Rust 1.95 或更高版本。

## 快速上手 · Quick start

第一次使用可从[中文入门](docs/quick-start.zh-CN.md)开始，一步步生成版图并在 KLayout 中核对尺寸。[English tutorial](docs/en/getting-started.md)

查看一个 OASIS 文件，从 `CHIP` 提取 `67/20` 层及所需层级，再检查目标格式能否保留数据。

```sh
layouttk inspect chip.oas
layouttk extract chip.oas metal.oas --top CHIP --layer 67/20
layouttk check metal.oas --to gds
```

The Python example creates a 100 × 40 DBU rectangle, places it in a parent cell, and checks its placed area after an OASIS round trip.

```python
from layouttk import Layer, Layout, Region

metal = Layer(67, 20)
chip = Layout("MASK", dbu_meters=1e-9)
contact = chip.add_cell("CONTACT")
contact.add_region(Region.box((0, 0), (100, 40)), layer=metal)
chip.add_cell("TOP").add_reference(contact, (300, -100))
chip.write("chip.oas")

restored = Layout.read("chip.oas")
assert restored.cell("TOP").region(metal).area == 4000
```

## 文档 · Documentation

| 主题 / Topic | 简体中文 · 仓库文档 | English · Public guides |
| --- | --- | --- |
| 上手与单位 / First layout | [生成并检查第一份版图](docs/quick-start.zh-CN.md) | [Getting started](https://docs.rs/layouttk/latest/layouttk/guides/getting_started/) |
| 设计与路线图 / Design and roadmap | [上游调研与路线图](docs/upstream-research-and-roadmap.md) | [Upstream research and roadmap](https://docs.rs/layouttk/latest/layouttk/guides/upstream_research_and_roadmap/) |
| 用户需求 / Requirements | [社区案例与验收条件](docs/community-needs.md) | [Community requirements](https://docs.rs/layouttk/latest/layouttk/guides/community_needs/) |
| 脚本迁移 / Migration | [gdspy 功能对照](docs/gdspy-coverage.md) | [gdspy migration guide](https://docs.rs/layouttk/latest/layouttk/guides/gdspy_coverage/) |
| 性能 / Performance | [大文件筛层基准](docs/benchmarks.md) | [Benchmark results](https://docs.rs/layouttk/latest/layouttk/guides/benchmarks/) |
| 构建与发布 / Distribution | [三平台验证](docs/ci.md) · [发布流程](docs/releasing.md) | [Wheel verification](https://docs.rs/layouttk/latest/layouttk/guides/ci/) · [Release process](https://docs.rs/layouttk/latest/layouttk/guides/releasing/) |

接口和示例见[中文 Python API](docs/zh-CN/python-api.md)、[Python 工作流](docs/zh-CN/python-workflows.md)和[多边形草图与整数网格](docs/zh-CN/polygon-drafts.md)。

[Read the Docs](https://layouttk.readthedocs.io/) 提供可搜索的教程和 Python API 参考。[docs.rs](https://docs.rs/layouttk/latest/layouttk/) 提供与 crate 版本匹配的 Rust API。中文的 [JSON 生成与图像工作流](docs/agent-workflows.zh-CN.md) 包含《蒙娜丽莎》示例。AI 和自动化工具可以从 [文档索引](https://zwh42.github.io/layouttk/llms.txt) 或仓库内的 [layouttk skill](.agents/skills/layouttk/SKILL.md) 开始。

## 许可证与致谢 · License and acknowledgments

项目使用 [Boost Software License 1.0](LICENSE)。感谢 Lucas H. Gabrielli 及 gdspy、gdstk 贡献者，也感谢 Matthias Köfferlein 和 KLayout 社区。The vector font derives from gdspy.Text, the Hobby spline implementation adapts gdspy’s equations, and the layer and region interfaces draw on KLayout. [Attribution](NOTICE) · [Third-party licenses](THIRD-PARTY-LICENSES.txt)
