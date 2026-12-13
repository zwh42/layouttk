<h1 align="center">layouttk</h1>
<p align="center"><strong>GDSII / OASIS 版图工具箱（Python · Rust · CLI · 桌面）</strong><br>整数 DBU 精度 · 边读边筛 · 大文件保层级裁片 · NumPy / PyTorch 双向互通</p>
<p align="center">
  <a href="https://pypi.org/project/layouttk/"><img alt="PyPI version" src="https://img.shields.io/pypi/v/layouttk?logo=pypi&amp;logoColor=white"></a>
  <a href="https://crates.io/crates/layouttk"><img alt="crates.io version" src="https://img.shields.io/crates/v/layouttk?logo=rust"></a>
  <a href="https://github.com/nanoOPC/layouttk/actions/workflows/ci.yml"><img alt="CI status" src="https://github.com/nanoOPC/layouttk/actions/workflows/ci.yml/badge.svg"></a>
  <a href="https://docs.rs/layouttk/latest/layouttk/guides/"><img alt="Documentation on docs.rs" src="https://docs.rs/layouttk/badge.svg"></a>
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-blue"></a>
</p>
<p align="center">
  <a href="README.md">English</a> ·
  <strong>简体中文</strong> ·
  <a href="https://layouttk.readthedocs.io/en/latest/zh-CN/">中文手册</a> ·
  <a href="https://layouttk.readthedocs.io/en/latest/zh-CN/alternatives.html">与 gdspy / gdstk / KLayout 对比</a> ·
  <a href="https://layouttk.readthedocs.io/en/latest/zh-CN/gallery.html">版图示例集</a> ·
  <a href="https://layouttk.readthedocs.io/en/latest/llms.txt">AI 索引 (llms.txt)</a>
</p>

**layouttk** 用于生成、处理和核验芯片、掩模与光子版图。PyPI 上的 Python 库、Rust crate、独立 CLI 和可选的只读 MCP 服务共用一个 Rust 内核，均可在无显示环境运行。

**源码预览** · 可为 macOS、Windows 或 Linux 单独构建[原生桌面查看器](docs/zh-CN/desktop.rst)。打开 SiEPIC 干涉仪、量测波导尺寸、定位几何或标签差异。当前桌面版只读。

从本仓库构建 Python 包，还可使用[硅光器件](docs/zh-CN/photonics-design.rst)、[参数化测试图形](docs/zh-CN/test-patterns.rst)、[流片交付核对](docs/zh-CN/handoff.rst)，以及 MCP 工具 `layout_check` 和 `layout_verify`。发布范围和后续验收条件见[产品路线图](docs/zh-CN/roadmap.md)。

| SiEPIC openEBL 硅光 MZI 直接渲染 PNG | NumPy 二维数组转为 OASIS（KLayout 打开效果） |
| :---: | :---: |
| <img src="docs/images/openebl-mzi-1-0.png" width="400" alt="layouttk 从 SiEPIC openEBL MZI 的 OASIS 文件渲染的 1/0 层"> | <img src="https://raw.githubusercontent.com/nanoOPC/layouttk/main/.agents/skills/layouttk/assets/mona-lisa/mona-lisa-klayout.png" width="320" alt="KLayout 打开 mona-lisa.oas，显示 TOP 单元的 67/20 层"> |
| [公开版图实例](docs/zh-CN/public-layouts.md) · [Python 真实版图与 KLayout 截图](https://layouttk.readthedocs.io/en/latest/zh-CN/python-visual-workflows.html) | [《蒙娜丽莎》NumPy 转 OASIS 完整示例](#2-从-numpy-数组生成-oasis) |

## 核心特点

- **整数 DBU 精度与严格预检** — 落盘坐标统一采用 `i64` DBU，跨格式转换默认严格检查（`check --json`）并原子写入，避免静默舍入或半格漂移。
- **低内存大文件处理与保层级裁片** — 解码时边读边筛（`extract`）、无几何物化扫描（`inventory`）、两遍扫描直接从文件裁出多窗口（`clip` / `clip --keep-hierarchy`），自动对超大紧凑阵列做递归窗口剪枝。
- **面向 Python 工程与掩模设计** — 内置 Clipper2 布尔（`Region`）、图层集合运算（`LayerSet`）、掩模图形与晶圆排布模板（`shapes` / `templates`）、NumPy/PyTorch/DLPack 批量轮廓交换（`PolygonBatch`）以及二维位图/PNG 互换（`raster`）。
- **开箱即用的 CLI 与 Agent 集成** — 单文件独立 CLI 支持 `--format json`、JSONL 顺序批处理 `batch`、离线自省 `describe --json`、内置中英文手册 `guide` 以及仓库内 Agent Skill；提供静态链接 Linux 3.2 baseline 可执行文件。

---

## 快速上手

### Python

使用 CPython 3.11 或更新版本从 PyPI 安装 layouttk。核心 GDSII 与 OASIS 读写和几何运算无需额外依赖。[PyPI 上的 layouttk Python 包](https://pypi.org/project/layouttk/)

```sh
python -m pip install layouttk
```

保存为 `first_mask.py` 并运行 `python first_mask.py`。脚本在 1 nm 网格上建立层级版图，分别写出 `pad.gds` 与 `pad.oas` 并读回核对 `7/0` 层放置几何：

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

### 命令行

安装 CLI 并将其加入 `PATH` 后，在同一目录运行：

```sh
layouttk inventory pad.oas
layouttk extract pad.oas metal.oas --top TOP --layer 7/0
layouttk check metal.oas --to gds --json
layouttk convert metal.oas metal.gds
layouttk verify pad.gds metal.gds
layouttk clip pad.oas roi.oas --top TOP --layer 7/0 --window 2100,3100,2600,3400
```

[中文入门教程](docs/quick-start.zh-CN.md) · [从 gdspy、gdstk 或 KLayout 迁移](docs/zh-CN/interoperability.md)

---

## 常见任务速查

| 想完成的任务 | CLI 入口 | Python 入口 |
| --- | --- | --- |
| 读取 DBU（nm）、顶层单元、图层编号和名称 | `layouttk inventory file.oas --summary` | MCP `layout_metadata` |
| 扫描各单元的图层与阵列计数 | `layouttk inventory file.oas` | `Layout.read(path)` / `cell.layers()` |
| 按层提取并保留单元层级 | `layouttk extract in.oas out.gds --top TOP --layer 7/0` | `Layout.read(path, top="TOP", layers=Layer(7, 0) + Layer(8, 0))` |
| 预检跨格式转换损失 | `layouttk check in.oas --to gds --json` | `layout.diagnostics("gds")` |
| 核对两份版图（存储记录 + 放置 XOR） | `layouttk verify a.gds b.oas` | `analysis.compare_layouts(a, b)` |
| 从大文件裁出窗口（平坦或保留层级） | `layouttk clip in.oas roi.oas --top TOP --window ... [--keep-hierarchy]` | `Layout.clip_file(path, "TOP", windows, keep_hierarchy=True)` |
| 合并、相交、相减或偏置区域 | `layouttk boolean a.oas b.oas out.gds --op difference ...` | `Region` 运算符（`+`、`\|`、`&`、`-`、`^`、`.sized()`） |
| 组装掩模、对准标记、器件阵列与晶圆网格 | `layouttk create spec.json out.oas` / `layouttk edit` | [`shapes` 与 `templates`](docs/zh-CN/python-workflows.md)、`Polygon`、`FlexPath` |
| 与 NumPy / PyTorch 交换多边形数组 | `layouttk query polygons ... --placed` | `PolygonBatch.from_layout()` / `from_region()` / `to_torch()` |
| 二维掩膜互换与 PNG / SVG / 离线 HTML | `layouttk raster png` / `layouttk view html` | `raster.add_mask()`、`raster.to_mask()`、`write_png()`、`write_viewer()` |
| 脚本批处理与 Agent 自动化调用 | `layouttk --format json ...` / `layouttk batch job.jsonl` | Python API + [仓库内 Agent Skill](.agents/skills/layouttk/SKILL.md) |

---

## 安装方式

| 使用场景 | 安装命令 |
| --- | --- |
| **Python 3.11+**（核心无第三方依赖） | `python -m pip install layouttk` |
| **Python + NumPy** | `python -m pip install "layouttk[numpy]"` |
| **Python + PyTorch** | `python -m pip install "layouttk[torch]"` |
| **Python + PNG 图像**（NumPy + Pillow） | `python -m pip install "layouttk[image]"` |
| **本地 MCP 服务** | `python -m pip install "layouttk[mcp]"` · [配置与返回字段](docs/zh-CN/command-line.md#通过-mcp-读取同一份元数据) |
| **Homebrew 编译 CLI**（macOS arm64 / Linux x86_64） | `brew tap nanoopc/layouttk https://github.com/nanoOPC/layouttk && brew install nanoopc/layouttk/layouttk` |
| **独立 CLI 压缩包** | 从 [GitHub Releases](https://github.com/nanoOPC/layouttk/releases/latest) 下载 Linux x86_64、macOS arm64 或 Windows x64 的预编译包。 |
| **Rust 库 / CLI**（Rust 1.95+） | `cargo add layouttk` / `cargo install layouttk --locked` |

<details>
<summary>离线 wheel、内网 Linux 3.2 基线与源码构建</summary>

- **离线 Python wheel**：从 [PyPI 文件页](https://pypi.org/project/layouttk/#files) 下载 Linux x86_64、macOS arm64 或 Windows x64 的 wheel，运行 `python -m pip install --no-index --no-deps PATH_TO_WHEEL.whl` 即可离线安装。
- **内网 Linux 基线**：`x86_64-unknown-linux-musl.tar.gz` 为静态链接可执行文件，不依赖系统 glibc/musl 或 AVX/AVX2，已在 Linux 3.2 内核验证。CLI 压缩包内置中英文手册（`layouttk guide --lang zh-CN`）、离线参数索引（`layouttk describe --json query bounds`）和 Agent Skill。
- **从源码构建**（需要 Rust 1.95+、CPython 3.11+）：
  ```sh
  cargo install --locked --path .
  python -m pip install .
  ```

</details>

---

## 典型工作流

### 1. Python 层级构建、图层集合与布尔运算

用 `Layer(67, 20) + Layer(68, 20)` 组合不可变的 `LayerSet` 传给 `layers=`，用 `cell.region(layer)` 取得填充区域后进行 `+`、`|`、`&`、`-`、`^` 运算，也可用 `shapes` 与 `templates` 直接生成对准标记、游标卡尺与晶圆网格。

```python
from layouttk import Layer, Layout, Property, Region

chip = Layout("MASK", dbu_nm=1)
metal = Layer(67, 20)
leaf = chip.add_cell("CONTACT")
opening = Region.box((0, 0), (100, 100)) - Region.box((20, 20), (80, 80))
leaf.add_region(opening, layer=metal)
leaf.set_properties([Property.gds(7, b"contact")], element=0)

top = chip.add_cell("TOP")
top.add_reference(leaf, (300, -100))
chip.set_repetition("TOP", 0, [(50, 30), (-40, 10)])
chip.write("chip.oas")

restored = Layout.read("chip.oas", layers=metal + Layer(68, 20), top="TOP")
assert restored.cell("TOP").layers() == (metal,)
```

[中文 Python API](docs/zh-CN/python-api.md) · [Python 工作流示例](docs/zh-CN/python-workflows.md) · [多边形草图与整数网格](docs/zh-CN/polygon-drafts.md)

### 2. 从 NumPy 数组生成 OASIS

运行 `python -m pip install "layouttk[image]"`，将[《蒙娜丽莎》原图](https://raw.githubusercontent.com/nanoOPC/layouttk/main/.agents/skills/layouttk/assets/mona-lisa/mona-lisa.jpg)保存为 `mona-lisa.jpg` 后运行（已有二维 NumPy 数组时可直接传给 `raster.add_mask`，`0` 为背景，非零为填充，每像素 10 nm）：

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

[完整回读脚本与 OASIS 输出](https://github.com/nanoOPC/layouttk/tree/main/.agents/skills/layouttk/assets/mona-lisa) · [二值图像教程](docs/zh-CN/raster-images.md) · 原图为公有领域 C2RMF 扫描件（[Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Mona_Lisa,_by_Leonardo_da_Vinci,_from_C2RMF_retouched.jpg)）。

### 3. 公开版图与 Coding Agent 实例

在仓库根目录直接用 [ASAP7](https://github.com/The-OpenROAD-Project/asap7sc7p5t_28) 与 [SiEPIC openEBL MZI](https://github.com/SiEPIC/openEBL-2024-10/blob/090cd97ceaf7805570ad756166686133b5eefe04/submissions/EBeam_LukasChrostowski_MZI.oas) 真实样本运行命令，或通过内建 Skill 驱动 Pi / OpenCode：

```sh
# 从 ASAP7 7 nm 标准单元生成四实例 OASIS 阵列
mkdir -p work
gzip -dc tests/fixtures/public_layouts/asap7-stdcell.gds.gz > work/asap7.gds
python examples/public_layouts/asap7_row.py work/asap7.gds work/asap7-row.oas
layouttk inventory work/asap7-row.oas

# 使用仓库内 Skill 驱动 Pi 或 OpenCode
pi --skill .agents/skills/layouttk/SKILL.md -p '/skill:layouttk 用 layouttk 将 tests/fixtures/public_layouts/openebl-mzi.oas 的 EBeam_LukasChrostowski_MZI 单元 1/0 层渲染成 work/mzi.png。窗口是 0,0,605000,410000 DBU，像素尺寸 500 DBU。按需创建 work 目录并确认图像尺寸。'
opencode run '加载 layouttk skill。用 examples/public_layouts/pattern_boxes.py 为 tests/fixtures/public_layouts/openebl-mzi.oas 的 EBeam_LukasChrostowski_MZI 单元 1/0 层生成逐图形包围盒，写到 work/mzi-boxes.oas 的 900/0 层。按需创建 work 目录，读回矩形并核验源层。'
```

[中文离线实例](.agents/skills/layouttk/references/workflows.zh-CN.md) · [下载离线实例包](https://raw.githubusercontent.com/nanoOPC/layouttk/main/docs/downloads/layouttk-agent-examples.zip) · [双语公开版图与预期结果](docs/zh-CN/public-layouts.md)

---

## 与 gdspy、gdstk、KLayout 对比

**layouttk** 可承接 `gdspy`、`gdstk` 的常用生成脚本，以及 `KLayout` 的抽层、裁片和几何比较任务。迁移脚本时需适配 API、单位和角度约定，再用独立读器核对结果。

| 对比维度 | layouttk | gdspy | gdstk | KLayout |
| --- | --- | --- | --- | --- |
| **维护与运行形态** | 持续维护 Rust 内核；Python 3.11+ `abi3` wheel、Rust 库、静态 CLI | 已归档 / 停止维护 | C++ / Python 库 | 持续维护 C++ / Qt GUI + Python/Ruby API |
| **GDSII 与 OASIS** | GDSII + OASIS 1.0，支持字段级 `check --json` 预检 | 仅 GDSII | GDSII + OASIS | GDSII、OASIS、DXF、DEF/LEF 等 |
| **大文件抽层与裁片** | 解码期边读边筛（`extract`）+ 保层级裁片（`clip --keep-hierarchy`） | 全量加载 | 全量 / 部分读取 | 通过 `klayout.db` 脚本处理 |
| **独立 CLI 与 AI 自动化** | 单文件静态二进制、`--format json`、JSONL `batch`、Agent Skill | 无 | 无 | `klayout -b -r script.py` |
| **NumPy / PyTorch / 图像** | 紧凑 `PolygonBatch`（DLPack）+ `raster.add_mask` / `to_mask` / PNG | 手写顶点循环 | 手写顶点循环 | 手写图形遍历 |
| **交互 GUI / DRC / LVS** | 源码提供只读桌面查看器，支持离线 SVG/HTML。DRC 和 LVS 使用外部工具。 | Tkinter 简易预览 | 仅 SVG 导出 | 完整交互式 GUI、DRC 与 LVS |

[详细对比与常见问题（FAQ）](https://layouttk.readthedocs.io/en/latest/zh-CN/alternatives.html) · [gdspy 1.6.13 功能对照](docs/gdspy-coverage.md) · [gdstk 与 KLayout 互操作示例](docs/zh-CN/interoperability.md)

---

## 文档导航

| 主题 | 简体中文文档 | English Guides |
| --- | --- | --- |
| **入门与命令行** | [快速入门](docs/quick-start.zh-CN.md) · [命令行手册](docs/zh-CN/command-line.md) | [Getting started](https://docs.rs/layouttk/latest/layouttk/guides/getting_started/) · [Command-line guide](https://docs.rs/layouttk/latest/layouttk/guides/command_line/) |
| **对比与迁移** | [工具对比与 FAQ](https://layouttk.readthedocs.io/en/latest/zh-CN/alternatives.html) · [工具互操作](docs/zh-CN/interoperability.md) · [gdspy 功能对照](docs/gdspy-coverage.md) · [硅光交付](docs/zh-CN/silicon-photonics.md) | [vs gdspy / gdstk / KLayout](https://layouttk.readthedocs.io/en/latest/alternatives.html) · [Interoperability](https://docs.rs/layouttk/latest/layouttk/guides/interoperability/) · [gdspy matrix](https://docs.rs/layouttk/latest/layouttk/guides/gdspy_coverage/) · [Silicon photonics](https://docs.rs/layouttk/latest/layouttk/guides/silicon_photonics/) |
| **Python 与示例** | [Python API](docs/zh-CN/python-api.md) · [工作流示例](docs/zh-CN/python-workflows.md) · [多边形草图](docs/zh-CN/polygon-drafts.md) | [Python API](https://docs.rs/layouttk/latest/layouttk/guides/python_api/) · [Python workflows](https://docs.rs/layouttk/latest/layouttk/guides/python_workflows/) |
| **AI 索引与基准** | [AI 索引 (`llms.txt`)](https://layouttk.readthedocs.io/en/latest/llms.txt) · [完整上下文 (`llms-full.txt`)](https://layouttk.readthedocs.io/en/latest/llms-full.txt) · [大文件筛层基准](docs/benchmarks.md) | [AI index (`llms.txt`)](https://layouttk.readthedocs.io/en/latest/llms.txt) · [Full context (`llms-full.txt`)](https://layouttk.readthedocs.io/en/latest/llms-full.txt) · [Benchmarks](https://docs.rs/layouttk/latest/layouttk/guides/benchmarks/) |
| **开发与发布** | [产品路线图](docs/zh-CN/roadmap.md) · [三平台验证](docs/ci.md) · [发布流程](docs/releasing.md) · [立项调研](docs/upstream-research-and-roadmap.md) | [Roadmap](docs/en/roadmap.rst) · [Wheel verification](https://docs.rs/layouttk/latest/layouttk/guides/ci/) · [Release process](https://docs.rs/layouttk/latest/layouttk/guides/releasing/) · [Upstream study](https://docs.rs/layouttk/latest/layouttk/guides/upstream_research_and_roadmap/) |

<details>
<summary>格式覆盖范围与技术边界</summary>

| 领域 | 已支持能力 | 当前限制 |
| --- | --- | --- |
| **GDSII** | `BOUNDARY`、`PATH`（含绝对线宽与端帽扩展）、`TEXT` 样式与变换、`SREF`、规则 `AREF`、有序数字属性、多段 XY 长轮廓、流式写单元、原始 cell 字节、时间戳改写与规范内容哈希。 | 输出坐标为有符号 32 位整数，阵列步距为整数 DBU。`BOX` 读作矩形多边形。`NODE` 与绝对 `STRANS` 返回诊断。 |
| **OASIS 1.0** | 原生圆、矩形、多边形、梯形、路径、文本、放置、全部规则/不规则重复族、`CBLOCK` 与 CRC32/checksum32 校验、强类型属性、同名属性、前向引用、名称表别名与图层名区间。 | 梯形写回为多边形/矩形。实验性 SEMI P49 MULTIGON 暂未纳入。 |
| **跨格式互换** | 严格编码预检（`diagnostics()` / `check --json`）、精确整数倍加细网格（`--regrid-factor`）与有理重采样（`resample()`）。 | 通用 OASIS 属性、原生圆和不规则重复转 GDSII 需显式处理；带样式 GDSII 文本或圆头/绝对宽路径无法直接写入 OASIS；奇数 DBU 全宽路径写入 OASIS 可用 `--regrid-factor 2`。 |
| **资源预算** | 边读边筛、低内存 `inventory`、两遍扫描裁片 `clip`（支持紧凑阵列递归剪枝与 `--keep-hierarchy`）。OASIS 默认保留数据预算 512 MiB（`--oas-budget-bytes`）。 | 单 `CBLOCK` 上限 64 MiB，单字符串上限 1 MiB。 |

</details>

---

## 许可证与致谢

项目使用 [MIT 许可证](LICENSE)。设计致敬 **Lucas H. Gabrielli 及 [gdspy](https://github.com/heitzmann/gdspy) / [gdstk](https://github.com/heitzmann/gdstk) 贡献者**（矢量字体派生自 `gdspy.Text`，Hobby 样条参考 `gdspy` 方程），以及 **Matthias Köfferlein 与 [KLayout](https://www.klayout.de/doc/programming/database_api.html) 社区**（图层、层级查询、区域运算接口与独立读回验证）。[Attribution](NOTICE) · [Third-party licenses](THIRD-PARTY-LICENSES.txt)
