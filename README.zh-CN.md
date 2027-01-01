<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/zwh42/layouttk/v0.13.0/brand/lockup-dark.png">
    <img src="https://raw.githubusercontent.com/zwh42/layouttk/v0.13.0/brand/lockup-light.png" width="250" alt="layouttk">
  </picture>
</h1>
<p align="center">
  <strong>芯片、掩模与光子器件的 GDSII / OASIS 版图工具</strong><br>
  <a href="README.md">English</a> ·
  <a href="https://layouttk.readthedocs.io/en/latest/zh-CN/">中文手册</a> ·
  <a href="https://layouttk.readthedocs.io/en/latest/zh-CN/gallery.html">示例集</a> ·
  <a href="https://github.com/zwh42/layouttk/releases/tag/v0.13.0">下载</a>
</p>
<p align="center">
  <a href="https://pypi.org/project/layouttk/"><img alt="PyPI version" src="https://img.shields.io/pypi/v/layouttk?logo=pypi&amp;logoColor=white"></a>
  <a href="https://crates.io/crates/layouttk"><img alt="crates.io version" src="https://img.shields.io/crates/v/layouttk?logo=rust"></a>
  <a href="https://github.com/zwh42/layouttk/actions/workflows/ci.yml"><img alt="CI status" src="https://github.com/zwh42/layouttk/actions/workflows/ci.yml/badge.svg"></a>
</p>

<p align="center">
  <a href="https://layouttk.readthedocs.io/en/latest/asap7-3d.html"><img src="docs/images/viewer-3d-zh.png" alt="macOS 原生 Metal 视图中的 ASAP7 触发器，九层图形展开显示，右侧可逐层调整高度" width="100%"></a>
  <br>
  <a href="https://layouttk.readthedocs.io/en/latest/asap7-3d.html"><strong>打开网页版交互示例</strong></a> · <sub>上图为 macOS 原生窗口 · ASAP7 触发器 · 9 层 · 185 个图形 · 示意层高</sub>
</p>

<p align="center">
  <a href="#viewer-3d">3D 视图</a> · <a href="#gui">桌面应用</a> · <a href="#installation">安装</a> · <a href="#first-layout">快速入门</a> · <a href="#automation">自动化</a>
</p>

构建层级版图，量测放置后的图形，核对两版文件的差异。桌面应用、Python、命令行和 MCP 共用 Rust 内核，以整数数据库单位（DBU）保存坐标。

<a name="viewer-3d"></a>

## 查看 3D 版图

**原生桌面。** 打开版图，选好可见图层。macOS 按 **⌘4**，Windows 和 Linux 按 **Ctrl+4**。拖动旋转，点选图形定位图层，按 **X** 剖切。三端分别用 Metal、WPF 3D 和 GTK OpenGL 渲染当前窗口，无需 WebView，也不生成临时 HTML。[操作及限制](docs/zh-CN/viewer-3d.md) · [性能实测](desktop/benchmark.md#native-3d)

**离线网页。** 在主窗口选择**导出 3D HTML…**，或在仓库根目录使用[独立 CLI](#installation) 运行下方命令。用浏览器打开 `inverter.html`，可画斜线剖切、导入层高表或保存 PNG。

```sh
layouttk view 3d tests/fixtures/public_layouts/sky130-inv.gds inverter.html
```

换成自己的文件时，用 `layouttk view 3d chip.oas chip.html --cell TOP`。默认高度仅作示意，可[指定以纳米为单位的层高](docs/zh-CN/viewer-3d.md)。仓库中的[交互示例](docs/en/_extra/asap7-3d.html)也可离线打开。

<details>
<summary>复现九层触发器视图，查看剖面</summary>

```sh
layouttk view 3d tests/fixtures/public_layouts/asap7-stdcell.gds.gz asap7.html \
  --cell DFFHQNx3_ASAP7_75t_R --layer 2/0 --layer 7/0 --layer 10/0 --layer 16/0 \
  --layer 17/0 --layer 18/0 --layer 19/0 --layer 20/0 --layer 21/0
```

![在 Y = 540 DBU 处剖切触发器](docs/images/viewer-3d-section-zh.png)

选择 **剖切 → Y**，将位置设为 `540` DBU。**PNG** 保存当前画面，**HTML** 保存导出时的所有图层，包含后来在网页里隐藏的层。[ASAP7 来源和 BSD 许可证](https://github.com/zwh42/layouttk/blob/main/tests/fixtures/public_layouts/README.md)。

</details>

<a name="gui"></a>

## 在桌面上审图、改点

在启动页选择简体中文或英文。两个内置示例可以直接上手。

| 想做什么 | 如何操作 |
| --- | --- |
| 分享局部图形 | 打开 SiEPIC 干涉仪，筛选 `1/0 1/10 1/99`，用**框选 SVG** 拖出选区。 |
| 修改顶点 | 打开 SKY130 反相器，选中多边形，按 **Q** 修改坐标并另存副本。 |
| 打开大文件 | 按 **⌘⇧L** 或 **Ctrl+Shift+L** 扫描文件，只读打开选定图层。 |

**layouttk 0.13.0** · [安装与使用](https://github.com/zwh42/layouttk/blob/main/docs/zh-CN/desktop.rst) · [复现三个操作](https://github.com/zwh42/layouttk/blob/main/docs/zh-CN/layout-exchange.md)

| 系统 | 桌面下载 |
| --- | --- |
| macOS 15+ · Apple silicon / Intel | [DMG](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-macos-universal.dmg) · [PKG](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-macos-universal.pkg) · [ZIP](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-macos-universal.zip) |
| Windows x64 | [安装程序](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-windows-x64-setup.exe) · [便携 ZIP](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-windows-x64.zip) |
| Ubuntu 24.04 · GTK 4 | [DEB x86_64](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop_0.13.0-1_amd64.deb) · [DEB ARM64](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop_0.13.0-1_arm64.deb) · [tar.gz x86_64](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-linux-x86_64.tar.gz) · [tar.gz ARM64](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-linux-aarch64.tar.gz) |
| Enterprise Linux 8 · GTK 3 | [RPM x86_64](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-0.13.0-1.el8.x86_64.rpm) · [tar.gz EL8](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-linux-el8-x86_64.tar.gz) |

[完整离线包](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-offline.zip) · [SHA256SUMS](https://github.com/zwh42/layouttk/releases/download/v0.13.0/SHA256SUMS) · 安装包没有发行者签名或 Apple 公证。请核对摘要，并按所在组织的安装要求操作。

<details>
<summary>桌面截图、离线二维审图与修改核验</summary>

![打开三个图层，在硅光分光器上框选 55 乘 30 微米的 SVG](https://raw.githubusercontent.com/zwh42/layouttk/v0.13.0/docs/images/svg-clip-desktop-zh.png)

**给同事看一个局部。** 打开 SiEPIC 干涉仪，在图层搜索框输入 `1/0 1/10 1/99` 并按回车。选 **框选 SVG**，拖出一个矩形。也可按 ⌘J 或 Ctrl+J 粘贴精确窗口坐标。[导出的 SVG](https://github.com/zwh42/layouttk/blob/main/docs/downloads/splitter/splitter.svg) 在同一坐标系下保留分层。附上 [KLayout 图层表](https://github.com/zwh42/layouttk/blob/main/docs/downloads/splitter/ports.lyp) 和 [DBU 窗口](https://github.com/zwh42/layouttk/blob/main/docs/downloads/splitter/review.json)，接收方就能复现这张图。

**只改一个顶点。** 打开反相器示例，按 **Q**，点击带编号的点，修改 X 或 Y，再保存副本。**P** 逐点绘制，**空格** 轮换重叠图形，**Delete** 删除选中记录。选择「所有实例」会同时改动共享定义的每个放置。查看[坐标编辑器](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/images/polygon-editor-zh.png)和[移动 10 nm 后的核验记录](https://github.com/zwh42/layouttk/blob/main/docs/downloads/vertex/review.json)。

**同一个器件放了两次，只改其中一个。** 从顶层点选要改的多边形，按 **Q**，保留[仅此处](https://github.com/zwh42/layouttk/blob/v0.13.0/docs/images/instance-editor-zh.png)。在 SiEPIC 样例里，程序只复制一个分光器单元。用 KLayout [逐层核对结果](https://github.com/zwh42/layouttk/blob/main/docs/downloads/instance/review.json)，另一个分光器保持不变。

**大文件先选层。** 按 **Cmd+Shift+L** 或 **Ctrl+Shift+L** 统计存储的图形和文字，选中所需层对后只读打开。在 M4 上测试一份 1 GiB 的合成 GDSII 文件，扫描和打开 67/0 层的中位时间各为 1.54 秒，三轮测得的引擎峰值内存均低于 20 MiB。 [方法与记录](https://github.com/zwh42/layouttk/blob/v0.13.0/desktop/benchmark.md)

**离线审图。** 运行 `layouttk view html chip.oas review.html --cell TOP`，在浏览器中打开网页。按 **R** 框选后可复制 DBU 坐标或 [MCP 参数](docs/zh-CN/agents.md)。隐藏的图层仍保留在 HTML 中。若只想分享选区，请发送裁好的 SVG。

![macOS 上的 layouttk 显示 SiEPIC 干涉仪，左右分别是单元与图层列表和选中波导的实例信息](https://raw.githubusercontent.com/zwh42/layouttk/v0.13.0/docs/images/desktop-macos-zh.png)

**试着追溯一条波导。** 打开随附的 `openebl-mzi.oas`，只显示 `1/0` 层，点选上方折返的波导。右侧面板列出单元名、实例路径，以及图形在单元内和放置后的两组坐标范围。切换到量尺工具即可测量间距。

**在 macOS 上绘图。** 按 ⌘N 新建工程，按 B 画矩形、P 画多边形、I 放置实例。保存为可继续编辑的 `.ltkdesign`，再导出 GDSII 或 OASIS。在工程窗口中按 ⌘3 可将可见层框入同一张 SVG。

请完整解压桌面包，保留随附的本地引擎，无需另装 CLI。常规 Linux 包使用 GTK 4.10+，EL8 包使用 GTK 3。[安装依赖、快捷键与版本比较](https://layouttk.readthedocs.io/en/latest/zh-CN/desktop.html)

[行业调研与设计取舍](docs/zh-CN/industry-workflows.md)

</details>

<a name="installation"></a>

## 安装 Python 库、CLI、Rust 库或 MCP

从 [GitHub Release](https://github.com/zwh42/layouttk/releases/tag/v0.13.0) 获取 **0.13.0**。独立 CLI 无需安装 Python、Node.js、KLayout 或 Homebrew 库。Linux 使用静态 musl，Windows 静态链接 C 运行库，macOS 使用系统库。

<details>
<summary>按平台选择 0.13.0 安装包与安装命令</summary>

| 用途 | 安装命令或下载链接 |
| --- | --- |
| [Python 库](https://pypi.org/project/layouttk/0.13.0/) | `python -m pip install "layouttk==0.13.0"`，支持 CPython 3.11 及以上版本。核心几何运算与文件读写无需第三方 Python 依赖。 |
| [独立命令行工具](https://layouttk.readthedocs.io/en/latest/zh-CN/command-line.html) | [macOS arm64](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-aarch64-apple-darwin.tar.gz) · [macOS Intel](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-x86_64-apple-darwin.tar.gz) · [Windows x64](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-x86_64-pc-windows-msvc.zip) · [Linux x86_64](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-x86_64-unknown-linux-musl.tar.gz) · [Linux ARM64](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-aarch64-unknown-linux-musl.tar.gz) |
| [npm CLI](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0.tgz) | Node.js 18+ · `npm install -g ./layouttk-0.13.0.tgz` |
| [Rust 库](https://crates.io/crates/layouttk/0.13.0) | 用 `cargo add layouttk@0.13.0` 添加依赖，或用 `cargo install layouttk --version 0.13.0 --locked` 安装 CLI。需要 Rust 1.95 及以上版本。 |
| [MCP & Skill](https://layouttk.readthedocs.io/en/latest/zh-CN/agents.html) | `python -m pip install "layouttk[mcp]==0.13.0"` · [MCPB](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0.mcpb) · [Skill ZIP](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-agent-examples.zip) |

</details>

<details>
<summary>Python 可选依赖、Homebrew、离线安装与源码构建</summary>

- 数组运算可安装 `layouttk[numpy]`，张量运算可安装 `layouttk[torch]`。图像工作流用 `python -m pip install "layouttk[image]==0.13.0"` 安装 NumPy 和 Pillow。
- 在 macOS 或 Linux（x86_64 和 ARM64）上使用 Homebrew 时，先运行 `brew tap zwh42/layouttk https://github.com/zwh42/layouttk`，再运行 `brew install zwh42/layouttk/layouttk`。
- 从 [GitHub Release](https://github.com/zwh42/layouttk/releases/tag/v0.13.0) 下载 macOS（ARM64 或 x86_64）、Linux（ARM64 或 x86_64，glibc 2.28+）或 Windows x64 的 wheel。用 `python -m pip install --no-index --no-deps PATH_TO_WHEEL.whl` 离线安装。
- Linux x86_64 静态 CLI 面向 Linux 3.2 及以上版本，无需 AVX 或 AVX2。CLI 压缩包内含中英文指南、命令参数说明和 Agent Skill。

</details>

<a name="first-layout"></a>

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
| 查看层高与截面 | `view 3d` | `write_viewer_3d()` |

处理大文件时，`inventory` 直接扫描记录，无需构造全部几何对象。`clip` 通过两遍扫描跳过窗口外的阵列区块。参见[筛层基准](docs/benchmarks.md)和[一亿次放置的视窗测试](desktop/benchmark.md)。

支持对同一文件反复裁片时复用磁盘索引。可用 `clip --index mask.lti`、Python `ClipIndex` 或 `TileStore(..., index="mask.lti")`。指纹核对、预算与磁盘开销见[索引裁片与 MCP 预演](docs/zh-CN/engineering.md)。

| SiEPIC openEBL 硅光 MZI 直接渲染 PNG | NumPy 二维数组转为 OASIS（KLayout 打开效果） |
| :---: | :---: |
| <img src="docs/images/openebl-mzi-1-0.png" width="400" alt="layouttk 从 SiEPIC openEBL MZI 的 OASIS 文件渲染的 1/0 层"> | <img src="https://raw.githubusercontent.com/zwh42/layouttk/main/.agents/skills/layouttk/assets/mona-lisa/mona-lisa-klayout.png" width="320" alt="KLayout 打开 mona-lisa.oas，显示 TOP 单元的 67/20 层"> |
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

安装 `layouttk[image]` 并下载 [mona-lisa.jpg](https://raw.githubusercontent.com/zwh42/layouttk/main/.agents/skills/layouttk/assets/mona-lisa/mona-lisa.jpg)。本例自行选取阈值，每个非零像素填充一个边长 10 nm 的正方形，图像第 0 行位于顶部。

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

`layouttk::file_workflows::{inventory, verify, clip_file}` 提供文件扫描、交付核验和两遍扫描裁片功能。[Rust API](https://docs.rs/layouttk/0.13.0/layouttk/)

</details>

<a name="automation"></a>

## 用文字或图片生成 OASIS 阵列

使用 0.13.0 发行包中的独立 CLI。第一条命令预演 6 个矩形，第二条将一条紧凑阵列引用写入新文件，第三条预演自己提供的 PNG。

```sh
layouttk generate --prompt '在 7/0 层生成 3 列 2 行矩形阵列，尺寸 80×40 nm，周期 200×120 nm'
layouttk generate --prompt '在 7/0 层生成 3 列 2 行矩形阵列，尺寸 80×40 nm，周期 200×120 nm' -o pads.oas
layouttk generate --image logo.png --prompt '在 67/20 层生成图片，像素 10 nm，灰度阈值 128，保留暗部'
```

写入前核对层号、网格、放置数量和边界。要锁定预演结果，可在第二条命令加 `--input-sha256` 并传入首次返回的 `report.input_sha256`。复合图案由宿主 Agent 根据自然语言整理成 [v1 设计对象](https://github.com/zwh42/layouttk/blob/main/.agents/skills/layouttk/assets/pattern-array.json)。[生成指南](https://github.com/zwh42/layouttk/blob/main/.agents/skills/layouttk/references/generation.zh-CN.md)也给出 Python `generation.generate`、Flow `generate`、MCP `layout_generate` 与按需启用的 `layout_generate_export` 用法。使用已安装的软件包时先确认有相应入口。

## 自动化

运行 `layouttk-skill install .agents/skills` 安装新项目的 Skill。装好 MCP 依赖后，用 `layouttk-mcp --root review --print-config` 为已有目录生成只读客户端配置。先读 `layouttk://session`。处理已有版图时先用 `layout_scan` 扫描。使用 `layout_svg` 预演导图，`layout_clip` 预演版图裁片，`layout_markers` 定位 KLayout 标记，`layout_polygon` 读取改动前的顶点。导出编辑副本需启用输出目录，向 `layout_export` 提供核对过的输入摘要和新文件名。[仓库 Skill](https://github.com/zwh42/layouttk/tree/main/.agents/skills/layouttk) · [带独立读回的 MCP 示例](https://github.com/zwh42/layouttk/blob/main/examples/public_layouts/polygon_edit.py)

需要用 `layout_drc` 检查几何规则时，在服务所在环境运行 `python -m pip install "layouttk[mcp,drc]==0.13.0"`，再重启 Python 服务。[MCPB 0.13.0 扩展](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0.mcpb)使用基础 MCP 依赖，预演裁图与读取 KLayout 标记均可直接使用。

用 `--format json` 获取结构化 CLI 结果，或用 `layouttk batch job.jsonl` 按顺序执行多个任务。运行 `layouttk describe --json query bounds` 和 `layouttk guide --lang zh-CN` 离线查看参数和指南。

在 MCP 客户端中将 `layouttk-mcp --root /path/to/layouts` 注册为本地 stdio 服务。用 `layout_audit` 检查必需图层和网格。也可用 `layouttk query audit mask.oas --cell TOP --require-layer 7/0 --format json` 或 `hierarchy.audit(layout, "TOP", required_layers=[(7, 0)])` 统计器件和检查缺层。预检后读取 `report.can_write`，比较后分别读取 `geometry_equal` 和 `stored_equal`。可用 `layout_doctor` 或三平台桌面应用预演修复和优化。设置 `--output-root` 后，才可用 `layout_export` [导出新文件](https://layouttk.readthedocs.io/en/latest/zh-CN/engineering.html)。`layout_query` 默认展开上限现为 10 万。

**工程工作流** · [空间查询、修复、优化、DRC、分块、布线、曲线和 JSON 任务](https://github.com/zwh42/layouttk/blob/main/docs/zh-CN/engineering.md) · [开发计划](https://github.com/zwh42/layouttk/blob/main/docs/development-plan.zh-CN.md)。

[Agent Skill](.agents/skills/layouttk/SKILL.md) · [ASAP7 与 SiEPIC 示例](docs/zh-CN/public-layouts.md) · [离线练习](.agents/skills/layouttk/references/workflows.zh-CN.md) · [实例包](https://raw.githubusercontent.com/zwh42/layouttk/main/docs/downloads/layouttk-agent-examples.zip) · [llms.txt](https://layouttk.readthedocs.io/en/latest/llms.txt) · [完整索引](https://layouttk.readthedocs.io/en/latest/llms-full.txt)

## 格式边界与迁移

迁移 gdspy 或 gdstk 脚本时，请核对单位、角度约定和取整规则。用 KLayout 独立读回输出文件，分别检查标签、属性、实例位置和填充几何。

[工具对比](https://layouttk.readthedocs.io/en/latest/zh-CN/alternatives.html) · [gdspy 功能对照](docs/gdspy-coverage.md) · [硅光交付](docs/zh-CN/silicon-photonics.md) · [三平台验证](docs/ci.md) · [发布流程](docs/releasing.md) · [路线图](https://layouttk.readthedocs.io/en/latest/zh-CN/roadmap.html)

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

3D 视图的图层控制和剖切交互参考了 [LithoView](https://github.com/AuroralDiffraction/LithoView-GDS-Renderer)。网格由 layouttk 的 Rust 几何内核生成。

项目使用 [MIT 许可证](LICENSE)。设计致敬 **Lucas H. Gabrielli 及 [gdspy](https://github.com/heitzmann/gdspy) / [gdstk](https://github.com/heitzmann/gdstk) 贡献者**（矢量字体派生自 `gdspy.Text`，Hobby 样条参考 `gdspy` 方程），以及 **Matthias Köfferlein 与 [KLayout](https://www.klayout.de/doc/programming/database_api.html) 社区**（图层、层级查询、区域运算接口与独立读回验证）。[Attribution](NOTICE) · [Third-party licenses](THIRD-PARTY-LICENSES.txt)
