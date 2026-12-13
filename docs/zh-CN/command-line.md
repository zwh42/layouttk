# GDSII 与 OASIS 命令行参考

用 `layouttk` 检查 GDSII 文件（`.gds`、`.gdsii`）和 OASIS 文件（`.oas`、`.oasis`），提取图层、转换格式或裁出窗口。可先用 `inventory` 确认顶层单元、图层号和物理网格间距。

按下文用 Cargo 或 Homebrew 安装命令行工具。公司内网也可以使用已导入的发行包。示例使用 layouttk 0.6.0。 [GitHub Releases](https://github.com/nanoOPC/layouttk/releases)

## 从已有版图提取一层

1. 如果管理员已安装 `layouttk`，就在保存版图的文件夹里打开终端，直接使用下面的命令。自行解压时，可把版图文件的副本放进解压后的文件夹并在那里打开终端。此时每条命令开头用 `./layouttk`（Linux 或 macOS）或 `.\layouttk.exe`（Windows PowerShell）。
2. 运行 `layouttk --version`，确认显示版本号。运行 `layouttk inventory chip.oas` 查看版图，把 `chip.oas` 换成你的文件名。文件名有空格时用双引号括起来。结果中的 `top_cells` 列出顶层单元，`shape_layers` 列出有图形的层。`number` 为层号，`datatype` 为用途号。
3. 运行下面的命令。把 `TOP` 和 `7/0` 换成你要的顶层单元和层号组合。`metal.gds` 是新文件，请选一个尚未使用的文件名。

   ```sh
   layouttk extract chip.oas metal.gds --top TOP --layer 7/0
   ```

4. 在同一文件夹找到 `metal.gds`。用 `layouttk inventory metal.gds` 核对层号，或用 KLayout 打开确认保留了所需图形。如果找不到输出，先检查文件名、顶层单元和层号是否与文件清单一致。

用 `layouttk --help` 查看其他命令，或用 `layouttk extract --help` 查看本命令的选项。

## 跟着样例练习

用独立 CLI 练习抽层交付、硅光裁片和交付差异核验。解压实例包后，打开 `layouttk/references/workflows.zh-CN.md`。每项都有可提交给内网 Agent 的任务说明、可复制的命令和可核对的结果。 [下载离线实例包](https://raw.githubusercontent.com/nanoOPC/layouttk/main/docs/downloads/layouttk-agent-examples.zip)

## 其他安装方式

可用 `cargo install layouttk --locked` 安装，或在源码目录通过 `cargo run --locked -- <子命令>` 调用。

在 Apple Silicon macOS 和 Linux x86_64 上，项目 Homebrew tap 会校验 SHA-256 摘要并安装预编译的 CLI。

```sh
brew tap nanoopc/layouttk https://github.com/nanoOPC/layouttk
brew install nanoopc/layouttk/layouttk
```

## Linux x86_64 baseline

较旧的 x86_64 Linux 系统可选择 `x86_64-unknown-linux-musl.tar.gz`。包内单个可执行文件采用原始 x86-64 指令基线（含 SSE2），静态链接 musl，无需 AVX、AVX2 或系统安装 glibc、musl。解压后可直接运行 `layouttk`。

Linux CLI 发布检查用 QEMU 启动 Debian Wheezy 的 Linux 3.2.0-4-amd64 内核，关闭较新的 CPU 指令特性，运行 GDSII 生成、筛层写出 OASIS、比较、裁片和清单。Python wheel 有独立的平台要求。[QEMU CPU 模型](https://www.qemu.org/docs/master/system/qemu-cpu-models.html)

## 从 JSON 生成层级版图

把下列内容保存为 `mask.json`。父单元 `TOP` 在 1 nm 的数据库网格上放置 `PAD`。坐标是整数 DBU，图层用 `[layer, datatype]` 表示。

```json
{
  "version": 1,
  "name": "MASK",
  "dbu_nm": 1,
  "cells": [
    {"name": "TOP", "elements": [
      {"kind": "reference", "target": "PAD", "origin": [300, -100]}
    ]},
    {"name": "PAD", "elements": [
      {"kind": "rectangle", "layer": [67, 20], "corner1": [0, 0], "corner2": [100, 40]}
    ]}
  ]
}
```

```sh
layouttk create mask.json mask.oas
layouttk create - mask.gds < mask.json
layouttk inspect mask.oas
```

`create` 可读取文件，也可用 `-` 从标准输入读取。输出文件的扩展名决定格式。引用可以指向同一请求中稍后定义的单元。省略 `elements` 会创建空单元。GDSII 用 `name` 存库名，OASIS 读回时使用 `LIBRARY`。

网格间距必须为正。用 `dbu_nm` 指定每个 DBU 的纳米数。版本 1 的 `dbu_meters` 写法仍可使用，两个字段只能填一个。

| 元素 `kind` | 必填字段 | 可选字段 |
| --- | --- | --- |
| `rectangle` | `layer`、`corner1`、`corner2` | |
| `polygon` | `layer`、`points`，闭合边隐含 | |
| `path` | `layer`、`points`、非负整数 DBU 的 `width` | |
| `circle` | `layer`、`center`、以 DBU 表示的 `radius`，输出为 OASIS | |
| `text` | `layer`（第二项为 texttype）、`origin`、`text` | |
| `reference` | `target`、`origin` | `angle_deg` 默认 0，`reflect_x` 默认 false，`magnification` 默认 1，可提供 `array` |

规则阵列包含 `columns`、`rows`、`column_step` 和 `row_step`。两个步距向量均使用父单元坐标。这种简写生成的路径使用平齐端点。用 `model export` 可查看完整记录格式，包括端帽、文字样式、属性和不规则重复。

## 查看、提取与转换

```sh
layouttk inspect mask.oas
layouttk extract mask.oas metal.gds --top TOP --layer 67/20
layouttk check metal.gds --to oas --json
layouttk convert metal.gds metal.oas
```

- `inspect` 向标准输出写入 JSON，其中包括 `dbu_meters`、`top_cells`、`layers` 和存储记录数。紧凑阵列计为一条记录。
- `extract` 在解码时按图层筛选，读完后保留指定根单元和依赖。重复传入 `--layer` 可选择多个层号和用途号组合。
- `check --json` 输出 `can_write` 和逐字段诊断。失败返回非零退出码，进程错误写到标准错误。
- `create`、`extract` 和 `convert` 在成功编码后替换目标文件。将奇数 DBU 全宽的平齐路径写入 OASIS 时，可用 `--regrid-factor 2` 加细网格并保留物理宽度。

`--oas-budget-bytes` 设置 OASIS 读入时的保留数据预算。交付前可用 [KLayout 独立读回](interoperability.md)，同时核对图层、尺寸、层级和属性。

### OASIS 转 GDSII

可以用[快速入门](getting-started.md)生成的 `pad.oas` 试跑，也可换成自己的 OASIS 文件。预检会调用 GDSII 编码器，确认 `can_write` 为真后再继续转换。

```sh
layouttk check pad.oas --to gds --json
layouttk convert pad.oas converted.gds
layouttk verify pad.oas converted.gds
```

入门样本的 `geometry_equal` 和 `stored_equal` 都应为真。处理自己的文件时，若目标格式无法表达某个字段，查看预检诊断。存储记录出现差异时，放置几何仍可能相等。将 GDSII 转为 OASIS 时，预检用 `--to oas`，输出文件扩展名用 `.oas`。

## 列出文件清单与核验交付

```sh
layouttk inventory mask.oas --summary --format json
```

`report.dbu_nm` 是每个 DBU 的纳米数，`report.top_cells` 列出所有顶层单元名。`report.layers` 按 `number` 和 `datatype` 排序，每行对应文件中实际出现的一组二元编号。文字记录的 `datatype` 字段存放 texttype。同一组编号可以同时有图形和文字。

```json
{"number":67,"datatype":20,"has_shapes":true,"has_text":true,"shape_names":["WG"],"text_names":["PORT"]}
```

名称数组收录匹配的 OASIS 内嵌名称，去重后排序。GDSII 文件和没有内嵌名称的图层返回空名称数组。扫描只读取版图文件本身的名称。`report.layer_names` 另列出文件级的全部名称声明，包括尚未使用的名称和范围。`layers` 和 `datatypes` 格式为含端点的 `[下限, 上限]`，`null` 表示该端无界。`text` 标记文字层名称声明。

```sh
layouttk inventory mask.oas --top TOP --layer 67/20
layouttk verify mask.gds mask.oas --left-top TOP --right-top TOP --layer 67/20
```

`inventory` 在解码时统计形状和文字，只保留引用关系等必要数据。`--top` 将实际出现的图层限定在该单元及其依赖中，`--layer` 按编号筛选。`top_cells` 和 `layer_names` 始终覆盖整个文件。完整报告还包含所选范围内的单元定义、未解析的引用和每个单元的局部重复计数。

`verify` 在兼容的物理网格上比较两个根及其依赖。存储记录按单元名和类型匹配，并比较同类记录的顺序。放置后的材料另外做逐层 XOR。命名或记录表示改变时，存储结果可能不同，放置材料仍可相等。跨网格比较前需显式重采样。用 `--tolerance-dbu` 控制路径和圆的轮廓离散化，用 `--limit` 限制放置展开。

两个命令都输出包含 `schema_version`、`status` 和 `report` 的 JSON。核验相同时状态为 `equal`。发现差异为 `different`，执行出错为 `error`，后两种返回非零退出码。命令参数错误由 CLI 解析器报告。

### 通过 MCP 读取同一份元数据

用 `python -m pip install "layouttk[mcp]"` 安装可选依赖，或在源码目录运行 `python -m pip install ".[mcp]"`。在 MCP 客户端注册本地 stdio 服务。在 Codex 中运行以下命令。

```sh
codex mcp add layouttk -- /path/to/venv/bin/layouttk-mcp --root /path/to/layouts
```

用 `{"path":"mask.oas"}` 调用 `layout_metadata`。返回的 `structuredContent` 与 `inventory --summary --format json` 字段一致。

### 通过 MCP 预检和核验版图

0.6.0 的 MCP 服务提供三个只读工具。调用前先确认服务端列出的工具。三个工具都接受相对 `--root` 的路径或该目录内的绝对路径。解析符号链接后，每个输入都必须是目录内的普通文件。

| 工具 | 参数示例 | 如何读取 `structuredContent` |
| --- | --- | --- |
| `layout_check` | `{"path":"mask.gds","to":"oas","regrid_factor":2}` | 读 `report.can_write` 和逐字段的 `report.diagnostics`。目标格式无法表示时，返回 `status: "error"` 和 `can_write: false`。预检不写文件。 |
| `layout_verify` | `{"left":"mask.gds","right":"mask.oas","left_top":"TOP","right_top":"TOP","layers":[[67,20]]}` | 完成比较后，`status` 为 `equal` 或 `different`。分别读 `report.geometry_equal`、`report.stored_equal`、`report.cell_differences` 和 `report.layer_differences`。 |

`to` 可选 `gds` 或 `oas`，`regrid_factor` 默认为 1。核验要求两个输入的物理网格兼容。某个文件只有一个根时可省略它的顶层名。省略 `layers` 比较全部层。`tolerance_dbu` 默认为 0.25，控制路径和圆的轮廓采样。

服务对每个输入分别应用 `--max-file-bytes`（文件大小）和 `--oas-budget-bytes`（OASIS 解码器的保留数据预算），各默认 512 MiB。核验时两份版图可同时驻留内存。需要展开放置与图形时，`--placement-limit` 默认限制每个输入展开 1,000,000 项。展开前，MCP 还会按共享单元的最大放大倍率估算轮廓顶点数，每个输入固定上限为 1,000,000 个顶点。路径越界、参数错误、读取失败、网格不兼容或超预算时，MCP 返回 `isError`，原因见 `content`。已完成的预检或核验即使发现格式限制或版图差异，仍返回结构化报告。

### 通过 MCP 写出新文件（仅限开发分支源码）

`codex/desktop-editing` 分支的 MCP 默认只读。如需开启四个写出工具，请在装有 Rust 1.95 或更高版本的环境中，从该分支的源码根目录安装到新的 Python 3.11+ 虚拟环境。先在 `/path/to/layouts` 下创建空目录 `results`，再向 stdio 客户端注册同一环境中的可执行文件。

```sh
python -m pip install ".[mcp]"
codex mcp add layouttk-output -- /path/to/venv/bin/layouttk-mcp --root /path/to/layouts --output-dir results
```

`--output-dir` 必须解析为 `--root` 内已有的目录，相对路径以 `--root` 为基准。`output` 只接受未使用的单个文件名，扩展名决定输出格式，可选 GDSII（`.gds`、`.gdsii`、`.gds2`）或 OASIS（`.oas`、`.oasis`）。禁止夹带子目录、使用以点开头的文件名或 Windows 设备名，也不能覆盖已有文件。`--max-output-bytes` 默认限制每份输出为 512 MiB。读回结果时仍受输入预算约束。

按顺序调用下表中的工具，每次检查返回值再继续。后续读取时，输入 `path` 相对于 `--root`，因此要带上 `results/`。

| 工具 | 参数 |
| --- | --- |
| `layout_line_space` | `{"output":"lines.oas","widths":[100],"gaps":[150]}` |
| `layout_convert` | `{"path":"results/lines.oas","output":"lines.gds"}` |
| `layout_extract` | `{"path":"results/lines.oas","output":"group.oas","top":"W100_S150","layers":[[1,0]]}` |
| `layout_clip` | `{"path":"results/lines.oas","output":"roi.oas","top":"TOP","window":[[0,0],[100,10000]],"layers":[[1,0]]}` |

- `layout_line_space` 为每种线宽和间距组合生成一组条纹。每个轴分别接受 1 至 32 个互不重复的正整数，单位为 DBU。每组默认 `count=10` 条线（至少 2 条），线长 `length=10000` DBU，网格 `dbu_nm=1.0`。总线数不能超过 100,000 和 `--placement-limit` 中较小的值。
- `layout_convert` 转换整份文件。`layout_extract` 至少要指定 `top` 或非空 `layers`，也可同时指定。两者均可用 `regrid_factor`（默认 1）精确细化网格，保持物理尺寸不变。
- `layout_clip` 需指定 `top` 和一个 `window`，窗口格式为 `[[xmin,ymin],[xmax,ymax]]`，使用该单元坐标系的整数 DBU。省略 `layers` 表示选择全部层。结果单元为 `WIN_1`，沿用原坐标。默认 `tolerance_dbu=0.25`、`keep_hierarchy=false`。将 `keep_hierarchy` 设为 `true` 可保留完全落在窗口内的合适引用。裁片省略标签和源属性，受 `--placement-limit` 及 4,000,000 个输出顶点上限约束。

成功时，`structuredContent` 包含 `schema_version: 1`、`status: "ok"` 和 `report`。报告包含 `file`（相对于 `--root`）、`target_format`、`size_bytes`、`dbu_nm` 和 `diagnostics`。目标编码预检未通过时，返回 `status: "error"` 和诊断，无 `report.file` 字段。其他失败会设置 `isError`，原因见 `content`。

将 `report.file` 传给 `layout_metadata` 读回。用 `{"left":"results/lines.oas","right":"results/lines.gds"}` 调用 `layout_verify`，预期 `geometry_equal` 和 `stored_equal` 均为真。生成 `lines.oas` 时出现 `library.name` 警告是预期行为，OASIS 没有库名字段。安装独立 CLI 后，在 `--root` 目录执行以下检查。十条线的边界应为 `[[0,0],[2350,10000]]` DBU，裁出的第一条线边界应为 `[[0,0],[100,10000]]` DBU。

```sh
layouttk query bounds results/group.oas --cell W100_S150
layouttk query bounds results/roi.oas --cell WIN_1
```

## 从大文件裁出窗口

```sh
layouttk clip mask.oas clips.oas --top TOP --layer 67/20 \
  --window=300,-100,350,-60 --window=650,0,700,200
layouttk clip mask.oas clips-hier.oas --top TOP --layer 67/20 \
  --window=0,0,1000,1000 --keep-hierarchy
```

窗口按 `x0,y0,x1,y1` 指定，单位为根坐标中的整数 DBU。可寻址输入扫描两遍，首遍保留引用图与保守单元包围盒，次遍跳过与窗口不相交的单元，仅处理命中窗口的图形。规则紧凑阵列（单元引用阵列与 OASIS 图形重复）会在展开前按窗口递归剪枝。命中窗口且需要展开的放置仍受 `--placement-limit` 限制。

输出为原子写入的一份文件，每个窗口对应 `WIN_1`、`WIN_2` 等单元并保持原根坐标。空窗和重复窗按输入顺序写入 JSON 报告。默认输出平坦多边形（`output_kind: "flat_polygons"`）。加上 `--keep-hierarchy` 后，完全落在窗口内部的子单元及其紧凑规则子阵列会原样保留为引用（`output_kind: "hierarchical"`），仅跨窗口边界的图形会被裁剪。

用 `--output-vertex-limit` 限定输出单元的顶点总数。跨边界的路径和圆按 `--tolerance-dbu` 轮廓化，省略文字与源属性。已在内存中的版图可使用 `analysis.clip_windows`，需要完整保留标签和属性时请使用 `extract`。

用[快速入门](getting-started.md)生成的 `pad.oas` 试一次。`7/0` 层上放置后的 `PAD` 完全落在这个窗口内部。

```sh
layouttk clip pad.oas roi-hier.oas --top TOP --layer 7/0 --window=1900,2900,3100,3600 --keep-hierarchy --format json
layouttk inventory roi-hier.oas --top WIN_1 --format json
```

裁片报告应显示 `output_kind: "hierarchical"`，且 `WIN_1` 有一条引用。读回文件后，清单中 `WIN_1` 的依赖应包含 `PAD`。

运行 `layouttk query bounds roi-hier.oas --cell WIN_1` 查看放置范围，应得到原根坐标下的 `[[2000,3000],[3000,3500]]` DBU。对同一窗口执行默认平坦裁片，会得到相同的放置几何和平坦存储记录。用 `verify` 比较两个文件时，分别读取 `geometry_equal` 和 `stored_equal`。

## 按任务查命令

运行 `layouttk --help` 查看本机版本支持的命令。选定一个命令后，加 `--help` 查看要填写的字段、可复制的例子和结果说明。例如，`layouttk geometry offset --help` 会给出扩张或收缩图形所需的 JSON。只想快速回忆用法，可运行 `layouttk create -h` 或 `layouttk edit -h`。

在内网运行 `layouttk guide --lang zh-CN` 可直接读本指南，英文版用 `layouttk guide --lang en`。Agent 可用 `layouttk describe --json` 读取本机命令目录，也可运行 `layouttk describe --json query bounds` 只取一条命令的参数和示例。

| 你想做什么 | 用哪个命令 |
| --- | --- |
| 合并两层、找出交集、挖去一层或计算差异 | 用 `boolean` 处理两份版图。通过 `--op` 选择 `union`、`intersection`、`difference` 或 `xor`。 |
| 用坐标绘制多边形、生成曲线或构造多轨路径 | 用 `geometry` 加方法名和 JSON 文件。文件名可用 `-`，从终端标准输入读取。 |
| 看单元的范围、面积、图层、引用或标签 | 用 `query bounds`、`area`、`layers`、`dependencies`、`reference-boxes` 或 `elements --kind label`。 |
| 找到碰到窗口的整块图形，或导出多边形数组 | `query window` 保留完整轮廓，`query polygons` 返回顶点数组。要把窗口外的部分裁掉，用 `clip`。 |
| 重命名、导入或展平单元，调整层号、属性或重复 | `edit` 按顺序执行一组编辑。运行 `layouttk edit --help` 查看操作名和填写方法。 |
| 导出或恢复完整的存储记录 | `model export` 和 `model import` 用带版本号的 JSON 交换数据，包括属性类型和紧凑重复。 |
| 改变坐标网格 | `resample` 保持实际尺寸，`reinterpret-dbu` 保持坐标数字并改变实际尺寸。两者都用 `--dbu-nm`。 |
| 把黑白图变成版图，或把版图窗口变成图片 | `raster add-mask`、`raster to-mask` 或 `raster png`。图片第 0 行在最上面。 |
| 分享版图预览 | `view html` 生成离线交互预览，`view svg` 生成静态图，`view fragment` 生成可嵌入其他 SVG 的图形组。 |
| 读取 GDSII 单位或核对文件内容 | `gds units`、`gds index`、`gds hash` 和 `gds timestamp`。用 `gds --help` 查看原始单元和记录操作。 |

### 从一层中挖去另一层

下面从 `a.oas` 的 `7/0` 层中减去 `b.oas` 的 `8/0` 层，结果写入 `result.gds` 的 `TOP` 单元和 `7/0` 层。把文件名、顶层单元名和图层号改成你的设置。两份文件要使用相同的网格，结果是放置后的多边形。

```sh
layouttk boolean a.oas b.oas result.gds --op difference --left-top TOP --right-top TOP --left-layer 7/0 --right-layer 8/0 --output-layer 7/0
layouttk inventory result.gds
layouttk view html result.gds result.html --cell TOP
```

用 KLayout 打开 `result.gds`，或在浏览器里打开 `result.html`。如果两层相减后没有图形，`TOP` 仍然存在，多边形数量为零。

### 分享单个单元的离线预览

```sh
layouttk view html chip.oas chip.html --cell TOP --layer 7/0 --layer 8/0
```

只需发送 `chip.html`。文件包含 `TOP` 中指定两层放置后的轮廓和标签，也包含来自子单元的图形。省略 `--layer` 会导出所有层。侧栏可切换已导出图层的可见性。要在浏览器中切换单元或调整层级深度，可改用 Python 的 `write_viewer` 导出。

用启用了 JavaScript 的浏览器在本地打开文件。源码版可选择跟随系统（**System**）、浅色（**Light**）或深色（**Dark**）。拖动平移，滚轮缩放，按 **F** 显示整个单元。按 **G** 开关网格，按 **L** 开关文字标签。按 **M** 后依次点击两点，可估算实际距离。光标坐标以 DBU 显示。按 **P** 回到平移模式。

三种 `view` 命令都需要指定 `--cell`。默认的 `--limit 1000000` 限制展开后的放置和记录总数，超限时命令失败。若只关心大版图的一小块区域，可先用 `clip` 生成裁片。曲线轮廓的默认容差为 `--tolerance-dbu 0.25`。关键尺寸应在原始版图中核对。

### 自动化参考

在子命令前后均可加 `--format json`，让标准输出返回一份 JSON。例如，`layouttk --format json extract chip.oas metal.gds --top TOP --layer 7/0` 将写出的路径放在 `report.file`。读取结果放在 `report` 中。`check` 的该字段包含 `can_write` 和 `diagnostics`。`model export` 省略 `--output` 时，该字段包含完整的模型文档。诊断也会写到标准错误。

| `status` | 退出码 | 含义 |
| --- | --- | --- |
| `ok` | 0 | 命令执行成功。 |
| `equal` | 0 | `verify` 确认存储记录和放置后的几何均匹配。 |
| `different` | 1 | `verify` 已完成比较并发现差异。 |
| `error` | 1 或 2 | 处理失败（1）或参数无效（2）。查看 `report.code` 和 `report.message`。 |

报告的 `schema_version` 为 1。直接使用 `--help` 和 `--version` 时输出文本。省略 `--format json` 时，命令沿用原有格式。例如，`check --json` 直接返回预检对象，`model export` 可通过管道将文档传给 `model import -`，`extract` 成功时标准输出为空。命令索引在 `report.cli.stdin` 和 `report.cli.stdout` 中列出各命令的输入和输出约定。

多数坐标用 `[x,y]` 表示。`model` 和 `query elements` 返回完整记录，坐标用含 `x`、`y` 的对象表示，属性包含值类型。`query polygons --placed` 把放置后合并的材料拆成独立填充的多边形。`edit` 的 `add_packed_polygons` 可用 `vertices` 和 `indptr` 写回。`indptr` 记录每个轮廓的起始位置，第一项为 0，最后一项为顶点总数。NumPy、PyTorch、DLPack 的内存共享及用户函数回调属于 Python 或 Rust 进程内接口。采样后的坐标和宽度可传给命令行几何方法。

图像命令的 `--limit` 控制展开规模。栅格化按像素中心采样，窗口宽高须能被 `--pixel-size` 整除。对于大文件，若只想查看一个小区域，可先用 `clip` 生成裁片。

### 按顺序运行多条命令

将下面三行保存为 `job.jsonl`。每行的 `args` 数组从子命令写起。带空格的文件名写成一个字符串，数组里省略可执行文件名。

```json
{"id":"create","args":["create","-","chip.oas"],"input":{"version":1,"name":"MASK","dbu_nm":1,"cells":[{"name":"TOP","elements":[{"kind":"rectangle","layer":[7,0],"corner1":[0,0],"corner2":[100,40]}]}]}}
{"id":"extract","args":["extract","chip.oas","metal.gds","--top","TOP","--layer","7/0"]}
{"id":"verify","args":["verify","chip.oas","metal.gds"]}
```

```sh
layouttk batch job.jsonl > results.jsonl
```

逐行读取 `results.jsonl`。本例的状态依次是 `ok`、`ok`、`equal`。每条结果附带从 1 开始的请求行号 `line`，以及请求中可选的 `id`。子命令的输入参数用 `-` 时，从该请求的可选 JSON 字段 `input` 读取。省略批处理文件名或使用 `batch -` 可从标准输入接收请求。相对路径基于当前工作目录。子命令沿用批处理的 `--oas-budget-bytes`，也可以在 `args` 中单独设定。

任一请求失败或报告 `different` 时，最终退出码为 1。默认在首个此类结果处停止。加 `--keep-going` 可继续执行。此前成功写出的文件可供后续命令使用。空白行会被跳过。每行最多 1 MiB，包含换行符。较大的输入请通过文件传递。批处理不可嵌套。请求流无法打开或读取时，批处理向标准错误写入诊断并以退出码 1 结束。
