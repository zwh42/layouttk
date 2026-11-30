<h1 align="center">layouttk</h1>
<p align="center"><strong>用 Python、Rust 和 CLI 处理 GDSII / OASIS</strong><br>Layer extraction, layout verification, and window clipping</p>
<p align="center">
  <a href="https://pypi.org/project/layouttk/"><img alt="PyPI version" src="https://img.shields.io/pypi/v/layouttk?logo=pypi&amp;logoColor=white"></a>
  <a href="https://crates.io/crates/layouttk"><img alt="crates.io version" src="https://img.shields.io/crates/v/layouttk?logo=rust"></a>
  <a href="https://github.com/zwh42/layouttk/actions/workflows/ci.yml"><img alt="GitHub Actions CI matrix" src="https://img.shields.io/badge/GitHub_Actions-CI_matrix-24292f?logo=githubactions&amp;logoColor=white"></a>
  <a href="https://docs.rs/layouttk/latest/layouttk/guides/"><img alt="Documentation on docs.rs" src="https://docs.rs/layouttk/badge.svg"></a>
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-blue"></a>
</p>
<p align="center"><strong>简体中文</strong> · <a href="README.md">English</a> · <a href="https://zwh42.github.io/layouttk/">项目主页</a> · <a href="https://layouttk.readthedocs.io/en/latest/zh-CN/">中文文档</a> · <a href="https://layouttk.readthedocs.io/">English docs</a></p>

layouttk 用整数 DBU 生成、筛选和转换 GDSII / OASIS 版图。可直接从文件提取多个图层、核对交付版本，或从大文件裁出指定窗口。CLI 与 Python 共用 Rust 内核，适用于无显示环境。

[用公开标准单元生成 OASIS 和运行 Agent 实例](#公开版图与-agent-实例) · [看《蒙娜丽莎》如何从 NumPy 数组变成 OASIS 版图](#从-numpy-数组生成-oasis--mona-lisa)

## 快速上手 · Quick start

使用 CPython 3.11 或更新版本安装。

```sh
python -m pip install layouttk
```

把下面的代码保存为 `first_mask.py`，运行 `python first_mask.py`。脚本生成 `pad.gds` 和 `pad.oas`，再读回两个文件，核对 `7/0` 层上矩形的形状与放置位置。

```python
from layouttk import Layer, Layout, Region

layout = Layout("MASK", dbu_nm=1)
metal = Layer(7, 0)
pad = layout.add_cell("PAD")
pad.add_region(Region.box((0, 0), (1000, 500)), layer=metal)
layout.add_cell("TOP").add_reference(pad, (2000, 3000))

for filename in ("pad.gds", "pad.oas"):
    layout.write(filename)
    restored = Layout.read(filename)
    expected = Region.box((2000, 3000), (3000, 3500))
    assert not (restored.cell("TOP").region(metal) ^ expected)
```

将独立 CLI 加入 `PATH`，在同一目录运行以下命令。它们会列出版图内容、抽取 `7/0` 层、核对格式转换结果并裁出指定窗口。[下载 CLI](https://github.com/zwh42/layouttk/releases/latest)

```sh
layouttk inventory pad.oas
layouttk extract pad.oas metal.oas --top TOP --layer 7/0
layouttk check metal.oas --to gds --json
layouttk convert metal.oas metal.gds
layouttk verify pad.gds metal.gds
layouttk clip pad.oas roi.oas --top TOP --layer 7/0 --window 2100,3100,2600,3400
```

[中文入门](docs/quick-start.zh-CN.md) · [English tutorial](docs/en/getting-started.md)

## 常见任务 · Common tasks

| 任务 | 入口 |
| --- | --- |
| 看清文件中的单元、图层和阵列 | `layouttk inventory` |
| 按层提取，保留依赖 | `layouttk extract --layer …` |
| 核对放置几何、层级与属性 | `layouttk verify` |
| 从文件裁出指定窗口 | `layouttk clip` 或 `Layout.clip_file()` |
| 合并、相交或相减两层 | `layouttk boolean` |
| 改图层、单元、属性或重复 | `layouttk edit` |
| 生成 PNG、SVG 或离线 HTML | `layouttk raster` 或 `layouttk view` |
| 在 Python 中组合图层筛选条件 | `Layer`、`LayerSet` |
| 在 Python 中做几何布尔或数组分析 | `Region`、`PolygonBatch` 和 `raster` |

`Layer(67, 20) + Layer(68, 20)` 得到可以直接传给 `Layout.read(..., layers=...)` 的图层集合。对多边形填充区域做布尔运算时，用 `cell.region(layer)` 取几何后再使用 `+`、`|`、`&`、`-` 或 `^`。[Python API](docs/zh-CN/python-api.md)

## 安装 · Installation

| 使用方式 / Interface | 安装命令 / Command |
| --- | --- |
| Python 3.11+ | `python -m pip install layouttk` |
| NumPy | `python -m pip install "layouttk[numpy]"` |
| NumPy + PyTorch | `python -m pip install "layouttk[torch]"` |
| NumPy + PNG | `python -m pip install "layouttk[image]"` |
| Rust library | `cargo add layouttk` |
| Command-line tool | `cargo install layouttk --locked` |
| 独立 CLI / Standalone CLI | [下载并解压对应平台的发行包](https://github.com/zwh42/layouttk/releases/latest) |

Python 提供 Linux x86_64、macOS arm64 和 Windows x64 的 wheel。可从 GitHub Release 下载对应文件，用 `python -m pip install --no-index --no-deps PATH_TO_WHEEL.whl` 离线安装。核心版图读写和几何操作无需第三方 Python 包。Rust 源码构建需要 Rust 1.95 或更高版本。[下载 wheel](https://github.com/zwh42/layouttk/releases/latest)

独立 CLI 同样支持这三个平台，解压即可运行。包内包含简体中文、英文命令行指南和 Agent Skill。运行 `layouttk guide --lang zh-CN` 可直接读内置中文指南。内网 Agent 可运行 `layouttk describe --json query bounds` 读取单条命令的参数和示例。Linux x86_64 下载项是静态 musl baseline，兼容无 AVX/AVX2 的 CPU，已在 Linux 3.2 内核上验证。Apple Silicon macOS 和 Linux x86_64 用户可通过项目 Homebrew tap 安装。

从 0.4.1 起，CLI 支持用 `--format json` 取得统一报告，用 `layouttk batch` 按顺序运行 JSONL 请求。可在本机运行 `layouttk batch --help` 查看用法，或参照手册中的创建、抽层和核验示例。[中文命令行手册](docs/zh-CN/command-line.md)

```sh
brew tap zwh42/layouttk https://github.com/zwh42/layouttk
brew install zwh42/layouttk/layouttk
```

## 公开版图与 Agent 实例

用样本练习抽层交付、硅光裁片和差异核验。每个实例都包含一条可直接交给内网 Agent 的任务和可核对的结果。[中文实例](.agents/skills/layouttk/references/workflows.zh-CN.md) · [下载离线实例包](https://zwh42.github.io/assets/files/layouttk-agent-examples.zip)

在仓库根目录运行下列命令。预先安装 layouttk 的 Python 包和 CLI。

**生成 OASIS。** 从 ASU/Arm 的 ASAP7 7 nm 预测工艺单元库读取反相器的 `10/0` 层，创建包含四个实例的阵列。输出顶层为 `INV_ROW`，物理网格为 0.25 nm/DBU。[ASAP7 单元库](https://github.com/The-OpenROAD-Project/asap7sc7p5t_28)

```sh
mkdir -p work
gzip -dc tests/fixtures/public_layouts/asap7-stdcell.gds.gz > work/asap7.gds
python examples/public_layouts/asap7_row.py work/asap7.gds work/asap7-row.oas
layouttk inventory work/asap7-row.oas
```

**渲染 PNG 与生成包围盒。** 输入是 SiEPIC openEBL 的马赫–曾德尔干涉仪流片提交。PNG 第 0 行在顶部。用 Pi 把 `1/0` 层渲染成 1210 × 820 像素的 PNG，或让 OpenCode 把同一层的 108 个放置图形逐一圈成矩形，保存到新层 `900/0`。[原始 OASIS 提交](https://github.com/SiEPIC/openEBL-2024-10/blob/090cd97ceaf7805570ad756166686133b5eefe04/submissions/EBeam_LukasChrostowski_MZI.oas)

<img src="docs/images/openebl-mzi-1-0.png" width="605" alt="layouttk 从 SiEPIC openEBL MZI 的 OASIS 文件渲染的 1/0 层">

为 Agent 配置模型后，在仓库根目录运行对应命令。

```sh
pi --skill .agents/skills/layouttk/SKILL.md -p '/skill:layouttk 用 layouttk 将 tests/fixtures/public_layouts/openebl-mzi.oas 的 EBeam_LukasChrostowski_MZI 单元 1/0 层渲染成 work/mzi.png。窗口是 0,0,605000,410000 DBU，像素尺寸 500 DBU。按需创建 work 目录并确认图像尺寸。'
opencode run '加载 layouttk skill。用 examples/public_layouts/pattern_boxes.py 为 tests/fixtures/public_layouts/openebl-mzi.oas 的 EBeam_LukasChrostowski_MZI 单元 1/0 层生成逐图形包围盒，写到 work/mzi-boxes.oas 的 900/0 层。按需创建 work 目录，读回矩形并核验源层。'
```

[双语实例与预期结果](docs/zh-CN/public-layouts.md) · [English](docs/en/public-layouts.md) · [测试样本及许可](tests/fixtures/public_layouts/) · [KLayout Python 与 Ruby 接口对照](docs/zh-CN/python-api.md#从-klayout-python-或-ruby-迁移)

## 从 NumPy 数组生成 OASIS · Mona Lisa

| 《蒙娜丽莎》原图 | KLayout 打开的 OASIS 版图 |
| :---: | :---: |
| <img src="https://raw.githubusercontent.com/zwh42/layouttk/main/.agents/skills/layouttk/assets/mona-lisa/mona-lisa.jpg" width="220" alt="达·芬奇的《蒙娜丽莎》"> | <img src="https://raw.githubusercontent.com/zwh42/layouttk/main/.agents/skills/layouttk/assets/mona-lisa/mona-lisa-klayout.png" width="360" alt="KLayout 打开 mona-lisa.oas，显示 TOP 单元的 67/20 层"> |

在终端运行 `python -m pip install "layouttk[image]"`，把原图保存为 `mona-lisa.jpg`，然后在同一目录运行下面的 Python 代码。[下载原图](https://raw.githubusercontent.com/zwh42/layouttk/main/.agents/skills/layouttk/assets/mona-lisa/mona-lisa.jpg)

```python
import numpy as np
from PIL import Image

from layouttk import Layer, Layout, raster

with Image.open("mona-lisa.jpg") as image:
    mask = np.asarray(image.convert("L")) >= 128

layout = Layout("MONA_LISA", dbu_nm=1)
layout.add_cell("TOP")
raster.add_mask(layout, "TOP", Layer(67, 20), mask, pixel_size=10)
layout.write("mona-lisa.oas")
```

已有二维 NumPy 数组时，可直接把它作为 `mask` 传给 `raster.add_mask`。数组里 0 表示背景，非零表示填充。示例将灰度值 ≥ 128 的像素填到 `TOP` 的 `67/20` 层，每像素边长 10 nm。用 KLayout 打开 `mona-lisa.oas` 即可查看。

完整脚本会重新读取 OASIS，逐像素核对结果并保存二值 PNG。右侧是 KLayout 打开 `mona-lisa.oas` 的截图。[完整脚本与说明](https://github.com/zwh42/layouttk/tree/main/.agents/skills/layouttk/assets/mona-lisa) · [下载生成的 OASIS](https://raw.githubusercontent.com/zwh42/layouttk/main/.agents/skills/layouttk/assets/mona-lisa/mona-lisa.oas) · [下载离线实例包](https://zwh42.github.io/assets/files/layouttk-agent-examples.zip)

原图为达·芬奇作品的 C2RMF 摄影复制，属公有领域。[Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Mona_Lisa,_by_Leonardo_da_Vinci,_from_C2RMF_retouched.jpg)

## 文档 · Documentation

| 主题 / Topic | 简体中文 · 仓库文档 | English · Public guides |
| --- | --- | --- |
| 上手与单位 / First layout | [生成并检查第一份版图](docs/quick-start.zh-CN.md) | [Getting started](https://docs.rs/layouttk/latest/layouttk/guides/getting_started/) |
| 设计与路线图 / Design and roadmap | [上游调研与路线图](docs/upstream-research-and-roadmap.md) | [Upstream research and roadmap](https://docs.rs/layouttk/latest/layouttk/guides/upstream_research_and_roadmap/) |
| 用户需求 / Requirements | [社区案例与验收条件](docs/community-needs.md) | [Community requirements](https://docs.rs/layouttk/latest/layouttk/guides/community_needs/) |
| 脚本迁移 / Migration | [gdspy 功能对照](docs/gdspy-coverage.md) | [gdspy migration guide](https://docs.rs/layouttk/latest/layouttk/guides/gdspy_coverage/) |
| 硅光 / Silicon photonics | [端口、曲线与仿真交付](docs/zh-CN/silicon-photonics.md) | [Silicon photonics workflows](https://docs.rs/layouttk/latest/layouttk/guides/silicon_photonics/) |
| 性能 / Performance | [大文件筛层基准](docs/benchmarks.md) | [Benchmark results](https://docs.rs/layouttk/latest/layouttk/guides/benchmarks/) |
| 构建与发布 / Distribution | [三平台验证](docs/ci.md) · [发布流程](docs/releasing.md) | [Wheel verification](https://docs.rs/layouttk/latest/layouttk/guides/ci/) · [Release process](https://docs.rs/layouttk/latest/layouttk/guides/releasing/) |

接口和示例见[中文 Python API](docs/zh-CN/python-api.md)、[Python 工作流](docs/zh-CN/python-workflows.md)和[多边形草图与整数网格](docs/zh-CN/polygon-drafts.md)。

[Read the Docs](https://layouttk.readthedocs.io/) 提供可搜索的教程和 Python API 参考。[docs.rs](https://docs.rs/layouttk/latest/layouttk/) 提供与 crate 版本匹配的 Rust API。AI 和自动化工具可以从 [文档索引](https://zwh42.github.io/layouttk/llms.txt) 或仓库内的 [layouttk skill](.agents/skills/layouttk/SKILL.md) 开始。

## 许可证与致谢 · License and acknowledgments

项目使用 [MIT 许可证](LICENSE)。感谢 Lucas H. Gabrielli 及 gdspy、gdstk 贡献者，也感谢 Matthias Köfferlein 和 KLayout 社区。The vector font derives from gdspy.Text, the Hobby spline implementation adapts gdspy’s equations, and the layer and region interfaces draw on KLayout. [Attribution](NOTICE) · [Third-party licenses](THIRD-PARTY-LICENSES.txt)
