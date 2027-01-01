# 公开版图与 Agent 工作流

用公开标准单元生成 OASIS、检查硅光流片提交，或裁剪芯片封装框架。仓库内置五份有明确许可的版图输入，并记录上游提交和 SHA-256。测试使用 KLayout 独立读回。以下命令在 layouttk 仓库根目录运行。Python 示例需要 `python -m pip install --find-links https://github.com/zwh42/layouttk/releases/expanded_assets/v0.12.0 "layouttk==0.12.0"`。CLI 可下载独立包，或执行 `cargo install --git https://github.com/zwh42/layouttk --tag v0.12.0 --locked layouttk`。[样本来源与许可](https://github.com/zwh42/layouttk/tree/main/tests/fixtures/public_layouts) · [CLI 安装说明](command-line.md)

```sh
mkdir -p work
layouttk --version
```

## 选择接口

| 任务 | Python | 终端与编码 Agent |
| --- | --- | --- |
| 读取文件，查看 DBU、单元和图层 | `Layout.read()`、`dbu_nm`、`top_cells`、`layers` | `layouttk inventory INPUT` |
| 查看单元定义或展开后的图形 | `Cell.elements()`、`hierarchy.polygons()` | `layouttk query elements INPUT --cell TOP [--placed]` |
| 写入或核验交付文件 | `Layout.write()`、`analysis.compare_layouts()` | `layouttk check`、`layouttk extract`、`layouttk verify` |
| 将窗口导出成图像 | `raster.write_png()`，安装 `image` 扩展 | `layouttk raster png` |

`Layout` 管理具名的单元定义和物理网格。`Layer(number, datatype)` 选择文件中的层号和用途号。存储图形使用单元局部坐标，放置查询则把引用和重复展开到指定单元的坐标系中。下文的窗口和尺寸均以整数 DBU 表示。KLayout 的 Python 和 Ruby 接口对照见 [Python API 参考](python-api.md)。

Agent 可以运行 `layouttk describe --json raster png` 获取单条命令的参数。成功的 `inventory` 和 `query` 响应包含 `schema_version`、`status` 和 `report`。先看退出码。若 `verify` 返回 `status: "different"`，退出码也为非零。分别读取 `report.geometry_equal` 和 `report.stored_equal`，核对放置几何和存储记录。对 `extract` 这样的静默版图写入命令，用 `inventory` 检查输出。对 `raster png`，打开生成的图片并核对尺寸。

(gallery-asap7-array-example)=
## 从 7 nm 预测工艺单元库生成 OASIS

输入来自亚利桑那州立大学和 Arm 的 ASAP7 7.5 轨常规阈值标准单元库。示例读取反相器 `INVx1_ASAP7_75t_R` 的 `10/0` 层，用 Python 创建新顶层 `INV_ROW`，并放置包含四个实例的紧凑阵列。脚本根据该层图形宽度和 20 nm 间隔算出 728 DBU 的步距。[ASAP7 标准单元发布仓库](https://github.com/The-OpenROAD-Project/asap7sc7p5t_28) · [ASU 预测工艺说明](https://asap.asu.edu/)

```sh
gzip -dc tests/fixtures/public_layouts/asap7-stdcell.gds.gz > work/asap7.gds
python examples/public_layouts/asap7_row.py work/asap7.gds work/asap7-row.oas
layouttk inventory work/asap7-row.oas
layouttk query bounds work/asap7-row.oas --cell INV_ROW
```

预期只有一个顶层、一条阵列记录、四次放置，且只有 `10/0` 图形层。网格为 0.25 nm/DBU，整行边界为 `[[0,-88],[2832,1168]]`。回归测试用 KLayout 读取两种格式，再用几何异或核对四个实例。

(gallery-mzi-raster-example)=
## 将 OASIS 图层渲染成 PNG

这是 Lukas Chrostowski 提交到 SiEPIC openEBL 2024 年 10 月硅光加工批次的马赫–曾德尔干涉仪。以 500 DBU 的像素尺寸渲染 `1/0` 层。输入网格为 1 nm/DBU，605 µm × 410 µm 的窗口会生成 1210 × 820 像素的灰度 PNG。白色表示填充材料，第 0 行在顶部。[openEBL 原始提交](https://github.com/SiEPIC/openEBL-2024-10/blob/090cd97ceaf7805570ad756166686133b5eefe04/submissions/EBeam_LukasChrostowski_MZI.oas)

```sh
layouttk inventory tests/fixtures/public_layouts/openebl-mzi.oas
layouttk raster png tests/fixtures/public_layouts/openebl-mzi.oas work/mzi.png \
  --cell EBeam_LukasChrostowski_MZI --layer 1/0 \
  --window=0,0,605000,410000 --pixel-size 500
```

CLI 成功时静默写入 `work/mzi.png`。[从版图生成的预览](https://github.com/zwh42/layouttk/blob/main/docs/images/openebl-mzi-1-0.png)含 47,161 个白色像素。

### 用 Pi 执行 PNG 任务

为 [Pi](https://docs.pi.dev/latest/cli) 配置模型后，在仓库根目录执行。命令显式加载仓库中的 skill。

```sh
pi --skill .agents/skills/layouttk/SKILL.md -p '/skill:layouttk 用 layouttk 检查 tests/fixtures/public_layouts/openebl-mzi.oas。把 EBeam_LukasChrostowski_MZI 的 1/0 层导出到 work/mzi.png，按需创建 work 目录。窗口是 0,0,605000,410000 DBU，像素尺寸为 500 DBU。读回 PNG 文件并返回路径和图像尺寸。'
```

## 为每个图形生成包围盒并写入另一个层

本例把源层上每个放置后的图形视为一个 pattern。脚本用 `hierarchy.polygons()` 取得逐个轮廓，在顶层坐标系中展开单元引用和重复。每个轮廓的轴对齐填充矩形写到顶层的 `900/0`。重叠的源图形各自生成一个矩形。路径与圆按几何采样得到轮廓。需要连通区域的包围盒时，可从 `Cell.region()` 得到合并材料，再按连通分量计算。

```sh
python examples/public_layouts/pattern_boxes.py \
  tests/fixtures/public_layouts/openebl-mzi.oas work/mzi-boxes.oas \
  --cell EBeam_LukasChrostowski_MZI --source-layer 1/0 --target-layer 900/0
layouttk query elements work/mzi-boxes.oas \
  --cell EBeam_LukasChrostowski_MZI --kind polygon --layer 900/0
layouttk verify tests/fixtures/public_layouts/openebl-mzi.oas work/mzi-boxes.oas --layer 1/0
```

脚本返回 `box_count: 108`，图层查询读回 108 条矩形记录。源层核验预期得到 `geometry_equal: true` 和 `stored_equal: true`。测试还用 KLayout 按放置后的轮廓逐个核对矩形坐标。

### 用 OpenCode 执行包围盒任务

为 [OpenCode](https://opencode.ai/docs/cli/) 配置模型后，在仓库根目录运行。项目的 [skill](https://opencode.ai/docs/skills/) 位于 `.agents/skills/layouttk/SKILL.md`。

```sh
opencode run '加载 layouttk skill。处理 tests/fixtures/public_layouts/openebl-mzi.oas，调用 examples/public_layouts/pattern_boxes.py，为 EBeam_LukasChrostowski_MZI 中 1/0 层的每个放置图形生成一个包围盒，写入新的 900/0 层。按需创建 work 目录，输出 work/mzi-boxes.oas。用 layouttk 读回矩形并核验源图层。报告输出路径、矩形数量、geometry_equal 和 stored_equal。'
```

(gallery-layer-and-window-examples)=
## 更多可运行的版图案例

| 数据来源与本地文件 | 可复现任务 | 读回结果 |
| --- | --- | --- |
| Google/SkyWater SKY130 开放高密度标准单元库，`sky130-inv.gds` | 提取 `sky130_fd_sc_hd__inv_1` 的 `68/20`，输出 OASIS。 | 1 nm/DBU，边界为 `[[0,-240],[1380,2960]]`。 |
| IHP SG13G2 开放 130 nm SiGe BiCMOS 单元库，`ihp-stdcell.gds.gz` | 解压并提取 `sg13g2_inv_1` 的 `8/0` 层。 | 1 nm/DBU，边界为 `[[0,-220],[1440,4000]]`。 |
| Efabless Caravel SKY130 开放流片框架，`caravel-wrapper.gds.gz` | 对 `user_project_wrapper` 的 `71/20` 层裁剪下述 150 µm × 150 µm 的角部窗口。 | `WIN_1` 的 `71/20` 层含 13 个输出多边形。 |

```sh
layouttk extract tests/fixtures/public_layouts/sky130-inv.gds work/sky130-metal.oas \
  --top sky130_fd_sc_hd__inv_1 --layer 68/20
gzip -dc tests/fixtures/public_layouts/ihp-stdcell.gds.gz > work/ihp.gds
layouttk extract work/ihp.gds work/ihp-metal.oas --top sg13g2_inv_1 --layer 8/0
gzip -dc tests/fixtures/public_layouts/caravel-wrapper.gds.gz > work/caravel.gds
layouttk clip work/caravel.gds work/caravel-corner.oas --top user_project_wrapper \
  --layer 71/20 --window=-50000,-50000,100000,100000
```

### 先进节点研究样本

ICCAD 2016 N7M2EUV 基准包含四份 OASIS 版图。作者将竞赛几何缩放到 16 nm 临界尺寸，用于 EUV 仿真。数据仓库没有列出明确许可，请从作者发布处下载。下例渲染设计层。独立的 `10000/0` 层标记裁片位置。[作者的数据仓库](https://github.com/phdyang007/ICCAD16-N7M2EUV/tree/66e100385b1becde060723ac857481e526ced40f)

```sh
curl -fL https://raw.githubusercontent.com/phdyang007/ICCAD16-N7M2EUV/66e100385b1becde060723ac857481e526ced40f/testcase1.oas \
  -o work/iccad16-testcase1.oas
layouttk raster png work/iccad16-testcase1.oas work/iccad16-testcase1.png \
  --cell TOPCELL --layer 1000/0 --window=-66628,-134500,-64748,-132988 --pixel-size 4
```

预期得到 470 × 378 像素的图像，像素尺寸为 4 nm。ASAP5 是 5 nm 预测工艺 PDK，公开仓库提供工艺和器件资源。在下方固定提交中未找到可纳入本指南的 GDSII 或 OASIS 输入。[ASAP5 仓库](https://github.com/The-OpenROAD-Project/asap5/tree/97962f34ae9754fabd119cfbb88137f9779acbfb)

## 复验本地示例

在同一 Python 环境中安装 `pytest`、`klayout` 和 `layouttk[image]`，在仓库根目录运行 `python -m pytest tests/test_public_layouts.py`。测试直接读取仓库样本，可离线运行。

[KLayout 脚本手册](https://www.klayout.de/doc-qt5/programming/index.html) · [klayout-tools 真实单元与 Agent 示例](https://klayout-tools.org/#quick-start) · [layouttk skill](https://github.com/zwh42/layouttk/blob/main/.agents/skills/layouttk/SKILL.md)
