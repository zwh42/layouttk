<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/nanoOPC/layouttk/9f6f8d709863fa04585fc468abec30a508003ecf/brand/lockup-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/nanoOPC/layouttk/9f6f8d709863fa04585fc468abec30a508003ecf/brand/lockup-light.png">
    <img src="https://raw.githubusercontent.com/nanoOPC/layouttk/9f6f8d709863fa04585fc468abec30a508003ecf/brand/lockup.png" width="340" alt="layouttk">
  </picture>
</h1>
<p align="center"><strong>生成、审阅和核验 GDSII 与 OASIS 版图</strong></p>
<p align="center">
  <a href="README.md">English</a> · <strong>简体中文</strong> ·
  <a href="https://layouttk.readthedocs.io/en/latest/zh-CN/">中文手册</a> ·
  <a href="https://github.com/nanoOPC/layouttk/releases/tag/v0.6.0">下载</a> ·
  <a href="https://layouttk.readthedocs.io/en/latest/zh-CN/gallery.html">示例集</a> ·
  <a href="https://layouttk.readthedocs.io/en/latest/zh-CN/roadmap.html">路线图</a>
</p>
<p align="center">
  <a href="https://pypi.org/project/layouttk/"><img alt="PyPI version" src="https://img.shields.io/pypi/v/layouttk?logo=pypi&amp;logoColor=white"></a>
  <a href="https://crates.io/crates/layouttk"><img alt="crates.io version" src="https://img.shields.io/crates/v/layouttk?logo=rust"></a>
  <a href="https://github.com/nanoOPC/layouttk/actions/workflows/ci.yml"><img alt="CI status" src="https://github.com/nanoOPC/layouttk/actions/workflows/ci.yml/badge.svg"></a>
</p>

**layouttk** 用同一套 Rust 内核处理芯片、掩模和光子版图。你可以用 Python 生成设计，在原生桌面查看器中审图，再用命令行比较导出的文件。Python 库、CLI 和 MCP 服务都能在无显示环境中运行。

**原生编辑器 · [开发分支](docs/zh-CN/desktop.rst)。** 在 macOS、Windows 和 Linux 上绘制矩形、多边形及路径。直接拖动顶点或路径节点，吸附到顶点、整数中点，也可精确输入坐标。新建单元后，可以放置和变换实例、进入共享定义，再返回父单元视图。支持撤销、重做和另存为新的 GDSII 或 OASIS 文件。下方 0.6.0 正式版下载包仍为只读。

**试用开发包内的样例**

- 打开 `examples/precision/ring_bank.oas`，选中左下角的微环，将半径改为 4800 DBU、间隙改为 400 DBU。只有这个引用会使用新定义。另存后重新打开，仍能编辑参数。编辑器只识别参数标记和几何均完整的 layouttk 微环 PCell。
- 在 `examples/precision/alignment.gds` 里，将左侧路径的端点拖到相邻矩形的边中点。对 `10/0` 层运行层级 DRC，最小间距设为 100 DBU、最小面积设为 200000 DBU²。点选标记定位 60 DBU 的间隙和面积不足的方块。使用结果前请核对检查覆盖范围，曲线间距和工艺签核需另行验证。
- 在 `examples/workbench/rings.oas` 里框选独立图形，试用旋转、镜像、阵列复制和换层。在 `masks.gds` 中用 `1/0` 层减去 `2/0` 层，将结果放到 `4/0` 层，与 `3/0` 层的 19.2 µm² 图形比对。整层运算处理当前单元内直接存储且不带重复的多边形，保留两个输入层。也可打开 `examples/booleans/inputs.oas`，按住 Shift 加选第二个矩形，练习双图形布尔运算。

**同一开发分支的 Python 功能。** 在装有 Rust 1.95+ 和 Python 3.11+ 的独立环境中，从仓库根目录执行 `python -m pip install ".[mcp]"`。用 `photonics.audit_connections()` 核对放置后的端口与预期接线，用 `handoff.verify_delivery()` 按接收方要求核对实际报告附件。0.6.0 发行包不包含这两项功能。

## 安装与下载

| 用途 | 安装命令或下载链接 |
| --- | --- |
| [Python 库](https://pypi.org/project/layouttk/) | `python -m pip install layouttk`，支持 CPython 3.11 及以上版本。核心几何运算与文件读写无需第三方 Python 依赖。 |
| [独立命令行工具](https://layouttk.readthedocs.io/en/latest/zh-CN/command-line.html) | [macOS arm64](https://github.com/nanoOPC/layouttk/releases/download/v0.6.0/layouttk-0.6.0-aarch64-apple-darwin.tar.gz) · [Windows x64](https://github.com/nanoOPC/layouttk/releases/download/v0.6.0/layouttk-0.6.0-x86_64-pc-windows-msvc.zip) · [Linux x86_64](https://github.com/nanoOPC/layouttk/releases/download/v0.6.0/layouttk-0.6.0-x86_64-unknown-linux-musl.tar.gz) |
| [桌面查看器](https://layouttk.readthedocs.io/en/latest/zh-CN/desktop.html) · 只读预览版 | [macOS 15+ arm64](https://github.com/nanoOPC/layouttk/releases/download/v0.6.0/layouttk-desktop-macos-arm64.zip) · [Windows x64](https://github.com/nanoOPC/layouttk/releases/download/v0.6.0/layouttk-desktop-windows-x64.zip) · [Linux x86_64](https://github.com/nanoOPC/layouttk/releases/download/v0.6.0/layouttk-desktop-linux-x86_64.tar.gz) |
| [Rust 库](https://crates.io/crates/layouttk) | 用 `cargo add layouttk` 添加依赖，或用 `cargo install layouttk --locked` 安装 CLI。需要 Rust 1.95 及以上版本。 |
| [MCP 服务](https://layouttk.readthedocs.io/en/latest/zh-CN/command-line.html) | `python -m pip install "layouttk[mcp]"` |

命令行工具和桌面查看器分别下载。请完整解压查看器，保留应用与随附引擎的相对路径。Linux 桌面版需要 GTK 4.10+、PyGObject 和 Cairo。初次使用时，可以打开随附的 SiEPIC 干涉仪，只显示 `1/0` 层，点选一段波导查看其所在的实例路径。

<details>
<summary>Python 可选依赖、Homebrew、离线安装与源码构建</summary>

- 数组运算可安装 `layouttk[numpy]`，张量运算可安装 `layouttk[torch]`。图像工作流用 `python -m pip install "layouttk[image]"` 安装 NumPy 和 Pillow。
- 在 Apple Silicon 或 Linux x86_64 上使用 Homebrew 时，先运行 `brew tap nanoopc/layouttk https://github.com/nanoOPC/layouttk`，再运行 `brew install nanoopc/layouttk/layouttk`。
- 从 [PyPI](https://pypi.org/project/layouttk/0.6.0/#files) 下载 macOS arm64、Windows x64 或 Linux x86_64（glibc 2.28+）的 wheel。用 `python -m pip install --no-index --no-deps PATH_TO_WHEEL.whl` 离线安装。
- Linux x86_64 静态 CLI 面向 Linux 3.2 及以上版本，无需 AVX 或 AVX2。CLI 压缩包内含中英文指南、命令参数说明和 Agent Skill。
- 在仓库根目录运行 `cargo install --locked --path .` 构建 CLI，运行 `python -m pip install .` 构建 Python 库。

</details>

## 生成一份版图并读回核验

将以下代码保存为 `first_mask.py`，在空目录中执行 `python first_mask.py`。这里每个数据库单位（DBU）为 1 nm。`PAD` 单元在 `7/0` 层定义宽 1 µm、高 0.5 µm 的矩形，`TOP` 将其左下角放在 (2, 3) µm 处。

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

脚本读回两份文件，检查放置后的图形与预期矩形的异或（XOR）结果是否为空。将 CLI 加入 `PATH` 后，在同一目录中运行以下命令，查看文件内容、提取图层并裁出指定窗口。

```sh
layouttk inventory pad.oas
layouttk extract pad.oas metal.oas --top TOP --layer 7/0
layouttk check metal.oas --to gds --json
layouttk convert metal.oas metal.gds
layouttk verify pad.gds metal.gds
layouttk clip pad.oas roi.oas --top TOP --layer 7/0 --window 2100,3100,2600,3400
```

`check` 预检目标格式能否表达原有数据。`verify` 分别核对放置几何和存储记录。即使掩模几何完全一致，标签改名也会产生记录差异。

[快速入门](docs/quick-start.zh-CN.md) · [命令行指南](docs/zh-CN/command-line.md) · [从 gdspy、gdstk 或 KLayout 迁移](docs/zh-CN/interoperability.md)

## 硅光器件与测试图形

安装 Python 库和 CLI 后，在仓库根目录运行[微环耦合间隙扫描](examples/photonics/ring_sweep.py)与[线宽间距矩阵](examples/test_patterns/line_space.py)示例。请使用尚不存在的输出目录。

```sh
python examples/photonics/ring_sweep.py work/rings
layouttk verify work/rings/ring-sweep.gds work/rings/ring-sweep.oas
python examples/test_patterns/line_space.py work/lines --variants
```

- **[硅光设计](https://layouttk.readthedocs.io/en/latest/zh-CN/photonics-design.html)** · 在 `RING_SWEEP` 中，波导与微环的耦合间隙从下到上依次为 150、200 和 250 nm。[KLayout 回归测试](tests/test_photonics.py)量测写出后的轮廓，[SiEPIC 检查脚本](examples/photonics/verify_siepic.py)将放置后的 36 个端口逐一与 `pins.json` 核对。实际设计应按工艺设计套件（PDK）替换示例中的图层和截面。
- **[测试图形](https://layouttk.readthedocs.io/en/latest/zh-CN/test-patterns.html)** · 在查看器中打开 `work/lines/original.gds`，选择 `TOP`。中间组 `W100_S150` 的总宽为 2350 nm。与 `text.oas` 比较可找到变更的标签，与 `shift.oas` 比较可定位平移了 1 nm 的条纹。位移前后总面积保持不变。
- **[流片交付核对](https://layouttk.readthedocs.io/en/latest/zh-CN/handoff.html)** · `handoff.manifest()` 记录文件摘要、网格、顶层单元、图层与用途编号以及外部检查结果。`handoff.verify()` 可发现文件已变更或检查项未完成。DRC、LVS 和工艺签核仍需使用代工厂要求的工具和规则。

## 处理已有版图

| 任务 | CLI | Python |
| --- | --- | --- |
| 查看单元、图层和重复记录 | `inventory`、`inventory --summary` | `Layout.read()`、`cell.layers()` |
| 边读边筛层并保留顶层单元的依赖 | `extract --layer 7/0 --top TOP` | `Layout.read(path, layers=[Layer(7, 0)], top="TOP")` |
| 批量裁片，保留窗口内的单元阵列 | `clip --keep-hierarchy` | `Layout.clip_file(path, "TOP", windows, keep_hierarchy=True)` |
| 预检格式转换或比较两份文件 | `check --json`、`verify` | `layout.diagnostics("gds")`、`analysis.compare_layouts(a, b)` |
| 创建图形与组合图层 | `create`、`edit`、`boolean` | `shapes`、`templates`、`FlexPath`、`RobustPath`、`Region` |
| 与数值计算程序交换多边形 | `query polygons --placed` | `PolygonBatch.from_layout()`、`PolygonBatch.from_region()` |
| 渲染窗口或导出预览 | `raster png`、`view html` | `raster.to_mask()`、`raster.write_png()`、`to_svg()`、`write_viewer()` |

处理大文件时，`inventory` 直接扫描记录，无需构造全部几何对象。`clip` 通过两遍扫描跳过窗口外的阵列区块。参见[筛层基准](docs/benchmarks.md)和[一亿次放置的视窗测试](desktop/benchmark.md)。

| SiEPIC openEBL 硅光 MZI 直接渲染 PNG | NumPy 二维数组转为 OASIS（KLayout 打开效果） |
| :---: | :---: |
| <img src="docs/images/openebl-mzi-1-0.png" width="400" alt="layouttk 从 SiEPIC openEBL MZI 的 OASIS 文件渲染的 1/0 层"> | <img src="https://raw.githubusercontent.com/nanoOPC/layouttk/main/.agents/skills/layouttk/assets/mona-lisa/mona-lisa-klayout.png" width="320" alt="KLayout 打开 mona-lisa.oas，显示 TOP 单元的 67/20 层"> |
| [公开版图实例](docs/zh-CN/public-layouts.md) · [Python 真实版图与 KLayout 截图](https://layouttk.readthedocs.io/en/latest/zh-CN/python-visual-workflows.html) | [《蒙娜丽莎》NumPy 转 OASIS 完整示例](https://layouttk.readthedocs.io/en/latest/zh-CN/raster-images.html) |

<details>
<summary>构建含孔洞、属性和重复放置的掩模</summary>

用 `Region` 做布尔运算，组合多个 `Layer` 得到不可变的 `LayerSet` 作为筛选条件。下例在源几何上添加类型化属性，并将重复放置的实例写入文件。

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

[Python 工作流](docs/zh-CN/python-workflows.md) · [多边形草图与取整](docs/zh-CN/polygon-drafts.md)

</details>

<details>
<summary>用 NumPy、PyTorch 和 DLPack 交换多边形整数坐标</summary>

`PolygonBatch.from_layout()` 为指定单元的局部多边形创建独立快照。用 `PolygonBatch.from_region(cell.region(layer))` 获取放置后的填充区域。兼容的 CPU 数组可通过 `copy=False` 共享紧凑的 `int64` 缓冲区。写入版图时会复制坐标，传输到 GPU 则需显式指定复制。

```python
import numpy as np
from layouttk import Layout, PolygonBatch

xy = np.array([[0, 0], [20, 0], [0, 20]], dtype=np.int64)
indptr = np.array([0, 3], dtype=np.int64)
batch = PolygonBatch.from_numpy(xy, indptr, copy=False)

mask = Layout()
mask.add_cell("TOP")
batch.add_to(mask, "TOP", (1, 0))

snapshot = PolygonBatch.from_layout(mask, "TOP", (1, 0))
vertices, boundaries = snapshot.to_numpy(copy=False)
assert vertices.shape == (3, 2) and boundaries.tolist() == [0, 3]
```

[Python API 与内存共享](docs/zh-CN/python-api.md)

</details>

<details>
<summary>从二值图像生成 OASIS</summary>

安装 `layouttk[image]` 并下载 [mona-lisa.jpg](https://raw.githubusercontent.com/nanoOPC/layouttk/main/.agents/skills/layouttk/assets/mona-lisa/mona-lisa.jpg)。本例自行选取阈值，每个非零像素填充一个边长 10 nm 的正方形，图像第 0 行位于顶部。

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

[完整回读脚本与 OASIS 输出](.agents/skills/layouttk/assets/mona-lisa) · [二值图像指南](docs/zh-CN/raster-images.md) · [公有领域 C2RMF 扫描件](https://commons.wikimedia.org/wiki/File:Mona_Lisa,_by_Leonardo_da_Vinci,_from_C2RMF_retouched.jpg)

</details>

<details>
<summary>用 Rust 提取指定图层</summary>

```rust
use std::collections::BTreeSet;
use layouttk::{Format, Layer};

fn extract() -> layouttk::Result<()> {
    let layers = BTreeSet::from([Layer { number: 67, datatype: 20 }]);
    let mut chip = layouttk::read("chip.gds", Some(&layers))?;
    chip.retain_tree("TOP")?;
    layouttk::check_write(&chip, Format::Oasis)?;
    layouttk::write(&chip, "metal.oas")
}
```

`layouttk::file_workflows::{inventory, verify, clip_file}` 提供文件扫描、交付核验和两遍扫描裁片功能。[Rust API](https://docs.rs/layouttk/0.6.0/layouttk/)

</details>

## 自动化

用 `--format json` 获取结构化 CLI 结果，或用 `layouttk batch job.jsonl` 按顺序执行多个任务。运行 `layouttk describe --json query bounds` 和 `layouttk guide --lang zh-CN` 离线查看参数和指南。

在 MCP 客户端中将 `layouttk-mcp --root /path/to/layouts` 注册为本地 stdio 服务。`layout_metadata`、`layout_check` 和 `layout_verify` 三个只读工具可检查指定目录下的文件。预检后读取 `report.can_write`，比较后分别读取 `geometry_equal` 和 `stored_equal`。0.6.0 的写操作使用 CLI 或 Python。开发分支可先在根目录下建好 `out` 目录，启动时加 `--output-dir out` 即可使用 `layout_convert`、`layout_extract`、`layout_clip` 和 `layout_line_space`。输出必须使用新文件名，单个文件默认上限为 512 MiB。

[Agent Skill](.agents/skills/layouttk/SKILL.md) · [ASAP7 与 SiEPIC 示例](docs/zh-CN/public-layouts.md) · [离线练习](.agents/skills/layouttk/references/workflows.zh-CN.md) · [实例包](https://raw.githubusercontent.com/nanoOPC/layouttk/main/docs/downloads/layouttk-agent-examples.zip) · [llms.txt](https://layouttk.readthedocs.io/en/latest/llms.txt) · [完整索引](https://layouttk.readthedocs.io/en/latest/llms-full.txt)

## 格式边界与迁移

迁移 gdspy 或 gdstk 脚本时，请核对单位、角度约定和取整规则。用 KLayout 独立读回输出文件，分别检查标签、属性、实例位置和填充几何。

[工具对比](https://layouttk.readthedocs.io/en/latest/zh-CN/alternatives.html) · [gdspy 功能对照](docs/gdspy-coverage.md) · [硅光交付](docs/zh-CN/silicon-photonics.md) · [三平台验证](docs/ci.md) · [发布流程](docs/releasing.md)

<details>
<summary>格式覆盖范围与技术边界</summary>

| 领域 | 已支持能力 | 当前限制 |
| --- | --- | --- |
| **GDSII** | `BOUNDARY`、`PATH`（含绝对线宽与端帽扩展）、`TEXT` 样式与变换、`SREF`、规则 `AREF`、有序数字属性、多段 XY 长轮廓、流式写单元、原始 cell 字节、时间戳改写与规范内容哈希。 | 输出坐标为有符号 32 位整数，阵列步距为整数 DBU。`BOX` 读作矩形多边形。`NODE` 与绝对 `STRANS` 返回诊断。 |
| **OASIS 1.0** | 原生圆、矩形、多边形、梯形、路径、文本、放置、全部规则/不规则重复族、`CBLOCK` 与 CRC32/checksum32 校验、强类型属性、同名属性、前向引用、名称表别名与图层名区间。 | 梯形写回为多边形/矩形。实验性 SEMI P49 MULTIGON 暂未纳入。 |
| **跨格式互换** | 严格编码预检（`diagnostics()` / `check --json`）、精确整数倍加细网格（`--regrid-factor`）与有理重采样（`resample()`）。 | 通用 OASIS 属性、原生圆和不规则重复转 GDSII 需显式处理。带样式 GDSII 文本或圆头/绝对宽路径无法直接写入 OASIS。奇数 DBU 全宽路径写入 OASIS 可用 `--regrid-factor 2`。 |
| **资源预算** | 边读边筛、低内存 `inventory`、两遍扫描裁片 `clip`（支持紧凑阵列递归剪枝与 `--keep-hierarchy`）。OASIS 默认保留数据预算 512 MiB（`--oas-budget-bytes`）。 | 单 `CBLOCK` 上限 64 MiB，单字符串上限 1 MiB。 |

</details>

## 许可证与致谢

项目使用 [MIT 许可证](LICENSE)。设计致敬 **Lucas H. Gabrielli 及 [gdspy](https://github.com/heitzmann/gdspy) / [gdstk](https://github.com/heitzmann/gdstk) 贡献者**（矢量字体派生自 `gdspy.Text`，Hobby 样条参考 `gdspy` 方程），以及 **Matthias Köfferlein 与 [KLayout](https://www.klayout.de/doc/programming/database_api.html) 社区**（图层、层级查询、区域运算接口与独立读回验证）。[Attribution](NOTICE) · [Third-party licenses](THIRD-PARTY-LICENSES.txt)
