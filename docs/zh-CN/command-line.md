# GDSII 与 OASIS 命令行参考

用 `layouttk` 检查 GDSII 文件（`.gds`、`.gdsii`）和 OASIS 文件（`.oas`、`.oasis`），提取图层、转换格式或裁出窗口。可先用 `inventory` 确认顶层单元、图层号和物理网格间距。

下载独立 CLI 或按下文用 Homebrew 安装。公司内网也可以使用已导入的发行包。示例使用 layouttk 0.13.0。 [GitHub Releases](https://github.com/zwh42/layouttk/releases)

独立 CLI 和桌面 Rust 引擎在 Linux 上使用静态 musl，在 Windows 上静态链接 C 运行库，在 macOS 上仅依赖系统库。CLI 可离线从文字或图片生成版图，无需 Python、Node.js、KLayout 或外部图像解码库。图形应用另有各平台的运行要求。

## 打开本地 3D 视图

运行 `layouttk view 3d chip.oas stack.html --cell TOP --format json`。在本机打开新文件，按 **X** 查看截面。在 `report.view3d` 核对窗口、层号组合和网格计数。只有一个顶层单元时可省略 `--cell`。可用 `--window=0,0,2000,1500` 和可重复的 `--layer 7/0` 限制分享范围，加 `--read-layers` 在解码时筛层，或用 `--lyp colors.lyp` 读取名称、颜色和可见性。

未提供覆盖所有实体层的 `--stack stack.json` 时，层高仅作示意。JSON 格式、输入上限和 `layouttk-flow` 的单步 `view3d` 任务见 [3D 视图](viewer-3d.md)。原有的 `view html` 继续用于二维审图。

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

用独立 CLI 练习抽层交付、硅光裁片和交付差异核验。还可框选导出 SVG、定位标记、编辑单个放置、按层打开大文件和查看 3D 剖面。解压实例包后，打开 `layouttk/references/workflows.zh-CN.md`。每项都有可提交给内网 Agent 的任务说明、可复制的命令和可核对的结果。 [下载离线实例包](https://raw.githubusercontent.com/zwh42/layouttk/main/docs/downloads/layouttk-agent-examples.zip)

## 先扫描再选层读取

在桌面下载包中找到光子版图实例，在 `openebl-mzi.oas` 所在目录运行以下命令。第一条统计存储图形和文字，第二条在解码时只保留需要的图层。重复记录只计一次，SVG 使用 DBU 窗口内放置后的几何。

```sh
layouttk view scan openebl-mzi.oas --format json
layouttk view svg openebl-mzi.oas selected.svg --cell EBeam_LukasChrostowski_MZI --window=53000,121000,108000,151000 --layer 1/0 --layer 1/10 --layer 1/99 --read-layers --format json
```

使用 `--read-layers` 时同时指定数字层对 `--layer` 和窗口。默认仍完整读取。此模式下两种格式都可以通过 `--oas-budget-bytes` 设置保留数据预算，默认 512 MiB。统计表、缓冲和索引另占内存。需要编辑请打开完整文件。

`layouttk-flow` 的 `scan` 作为唯一操作，不指定单元和输出。导图时给 `svg` 指定层对和 `read_layers`。两者均支持 `budget_bytes`。用 `layouttk-flow plan job.json` 预演。写出时指定独立的输出路径。`layout_scan` 和 `layout_svg` 见 [Agent 接入](agents.md)。

```json
{"version":1,"input":"openebl-mzi.oas","operations":[{"op":"scan"}]}
```

```json
{"version":1,"input":"openebl-mzi.oas","cell":"EBeam_LukasChrostowski_MZI","operations":[{"op":"svg","layers":[[1,0],[1,10],[1,99]],"read_layers":true,"window":[[53000,121000],[108000,151000]]}]}
```

## 导出可见图层，定位标记并改一个点

用 `layouttk describe --json view svg` 核对是否列有 `window`。

用上节的样例生成 `chip.oas`，将 Skill 的 `edge.lyrdb` 和 `vertex.json` 放在同一目录。

```sh
layouttk view layers chip.oas ports.lyp --layer 67/20 --layer 67/21 --format json
layouttk view svg chip.oas port.svg --cell TOP --window=190,90,350,150 --lyp ports.lyp --format json
layouttk query markers chip.oas --lyrdb edge.lyrdb
layouttk query polygon chip.oas --cell WG --element 0
layouttk edit chip.oas vertex.json changed.oas
layouttk query polygon changed.oas --cell WG --element 0
```

窗口按 `x0,y0,x1,y1` 输入当前单元的整数 DBU。有负数时请使用等号写法。指定窗口会新建分层 SVG，省略则保留原有的整图适配行为。
多层可以重复 `--layer 图层号/数据类型`，也能通过 `--lyp` 读取 KLayout 数字图层颜色和可见性。显式点名的层覆盖表中可见性。
`--transparent` 导出透明背景，`--no-labels` 去掉文字。在 `report.svg` 中确认窗口、两个图层、一条路径和一个标签。SVG 用于审阅，交付几何请用 `clip`。

`query markers` 支持 `--offset 0 --limit 128`。本例标记属于 WG，请使用每条位置自己的单元和带边距窗口。
查看无法定位的条目，按 `next_offset` 翻页。`query polygon` 读取从零开始编号的存储记录。
该编辑将 67/20 上第 3 个点从 (200, 40) 改为 (210, 40)，坐标使用 WG 局部 DBU，所有放置均受影响。
`layouttk edit --help` 列出添加、替换、删除以及核对原值的 `replace_label` 改名参数。替换和删除都需带当前图层和原始有序点列 `expected`。

只改一处时，先用 `layouttk query select` 或 `layout_query` 在顶层定位，取 `records` 中对应的 `path`。`layouttk edit` 用 `op="edit_polygon_at"`，传入 `change` 和 `occurrence`。Flow 的 `convert`、MCP 的 `layout_check` 与 `layout_export` 使用 `polygon_edit` 和相同的 `occurrence`，不可同时设 `confirm_shared=true`。检查 `instance` 中的新单元和拆分组数，重新查询再改下一处。

### 给另一套系统交付副本

读取依据文件内容识别外层 gzip，写入用 `.gds.gz` 或 `.oas.gz` 后缀。解压输入上限 512 MiB。按字节偏移操作请使用未压缩 GDSII。先用 `layouttk check INPUT --to gds --format json` 或 `--to oas` 严格预检，查看编码器诊断。

- 输出 GDSII 时，只有接收方同意展开才在 check 和 convert 中都加入 `--expand-repetitions N`。预算数的是**替代记录条数**，包含文字和引用。可直接表达的紧凑阵列仍保留。
- 输出 OASIS 时，允许舍弃文字局部外观才能在 check 和 convert 中都加入 `--oas-text-anchors`。先看 `text_changes`，再写新文件。保留锚点、字符串和上层变换。上述两项转换选项默认均关闭。
- [三个复现实验](https://github.com/zwh42/layouttk/blob/main/docs/zh-CN/layout-exchange.md)给出 MZI 的 88 条记录预算、SKY130 文字变化、KLayout 独立验证以及 Python、Flow 和 MCP 实例。

### 使用 Flow 或 MCP

用 `python -m pip install "layouttk[mcp]==0.13.0"` 安装。`layouttk-flow describe` 列出 `scan`、`svg`、`layers`、`markers`、`polygon` 及 `convert`。
先 plan，固定 `sha256`，确认 `passes` 并检查输出。有图层表时再固定 `lyp_sha256`。Flow 使用两个 DBU 角点组成的 `window`。MCP 导图用 `svg_window`，版图裁片用 `windows`。

在服务输入根目录下用 `layout_layers`、`layout_markers`、`layout_svg`、`layout_polygon` 或 `layout_check` 预览。
指定独立的 `--output-root` 后，`layout_export` 才允许新建文件。重复提交预览参数及 `input_sha256`。有图层表时同时提供 `lyp_sha256`。
共享多边形需核对全部放置后才能明确设置 `confirm_shared=true`。翻页查看标记时可固定 `lyrdb_sha256`。

## 其他安装方式

使用 Node.js 18 及以上版本，下载[npm CLI](https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0.tgz) 后运行 `npm install -g ./layouttk-0.13.0.tgz`。包内附带五种原生程序，安装时无需额外下载。

可用 `cargo install layouttk --version 0.13.0 --locked` 安装，或在源码目录通过 `cargo run --locked -- <子命令>` 调用。

在 macOS 和 Linux（均支持 ARM64 和 x86_64）上，项目 Homebrew tap 会校验 SHA-256 摘要并安装预编译的 CLI。

```sh
brew tap zwh42/layouttk https://github.com/zwh42/layouttk
brew install zwh42/layouttk/layouttk
```

## Linux x86_64 baseline

较旧的 x86_64 Linux 系统可选择 `x86_64-unknown-linux-musl.tar.gz`。包内单个可执行文件采用原始 x86-64 指令基线（含 SSE2），静态链接 musl，无需 AVX、AVX2 或系统安装 glibc、musl。解压后可直接运行 `layouttk`。

Linux CLI 发布检查用 QEMU 启动 Debian Wheezy 的 Linux 3.2.0-4-amd64 内核，关闭较新的 CPU 指令特性，运行 GDSII 生成、筛层写出 OASIS、比较、裁片和清单。Python wheel 有独立的平台要求。[QEMU CPU 模型](https://www.qemu.org/docs/master/system/qemu-cpu-models.html)

## 用短句或设计对象生成 OASIS

使用 0.13.0 独立 CLI。可通过 `layouttk describe --json generate` 确认入口并查看 `report.cli.limits`。

```sh
layouttk generate --prompt '在 7/0 层生成 3 列 2 行矩形阵列，尺寸 80×40 nm，周期 200×120 nm，原点 (-20,10) nm'
layouttk generate --prompt '在 12/3 层生成 4×3 圆阵列，直径 7 nm，周期 0.01 微米，网格 0.5 nm' -o dots.oas
layouttk generate --image logo.png --prompt '在 67/20 层生成图片，像素 10 nm，灰度阈值 128，保留暗部' -o logo.oas
```

使用新文件名，第三条命令需自备 PNG。省略 `-o` 或 `--output` 时，在内存中编码、读回并核对各单元的存储记录。带版本的 JSON 报告包含 `audit`、顶层材料边界 `bounds`（DBU）、`size_bytes`、输出 `sha256` 和覆盖规范化设计及图片原始字节的 `input_sha256`。短句还会返回可重放的 `resolved_spec`。第一例边界应为 `[[-20,10],[460,170]]`。核对后重跑，加上 `--input-sha256 DIGEST -o pads.oas` 并将 DIGEST 换成预演的输入摘要。文件已存在或后缀不符时拒绝写入。出错时退出码非零。

离线短句支持矩形（尺寸或宽和高）、正方形（边长）、圆（半径或直径）和图片。指定层号/数据类型和带单位的尺寸，支持 nm、µm、纳米和微米。网格默认 1 nm，原点默认零。原点表示第一个矩形或图片的左下角，圆则为圆心。`3x2` 即 3 列 2 行，沿 +X 和 +Y 排列。周期表示相邻原点的距离，间隙表示相邻边缘的距离。图片阵列须写周期。单个周期值同时用于两个方向。也可分别写作“横向周期 200 nm，纵向周期 120 nm”或合写为“周期 200×120 nm”。间隙为零表示相邻图形接触。长度精确到整数皮米且须落在网格上，含义不明、冲突或未识别的字段会报错。

自定义单元用 `layouttk generate design.json` 或 `layouttk generate - -o contacts.oas < design.json`。采用下文 version 1 格式或[双层阵列示例](https://github.com/zwh42/layouttk/blob/main/.agents/skills/layouttk/assets/pattern-array.json)。子单元中只存一份图案，重复引用的步距向量使用父单元坐标，单次放置省略 `array`。传入 `--image` 时，设计中必须恰好有一个如下形式的元素。重复放置它所在的单元即可得到图片阵列。

```json
{"kind":"image","layer":[67,20],"origin":[0,0],"pixel_size":10,"channel":"luma","threshold":128,"foreground":"dark"}
```

短句至多 4,096 字节（UTF-8），JSON 至多 1 MiB。只允许单个顶层、单位倍率、90° 整数倍旋转，最多 256 个单元和 256 个层对。`--limit` 分别限制非根放置次数和放置后的图形与文字总数，默认各 100 万。`--oas-budget-bytes` 控制读回预算，默认 512 MiB。PNG/JPEG 至多 32 MiB，单边最多 65,536 像素，总计至多 16,777,216 像素，合并后最多 262,144 个矩形。详见[选取像素和方向](https://layouttk.readthedocs.io/en/latest/zh-CN/raster-images.html)。其他变换、多根或其他输出格式请使用下文的 `create`。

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

用 `python -m pip install "layouttk[mcp]==0.13.0"` 安装可选依赖，或在源码目录运行 `python -m pip install ".[mcp]"`。在 MCP 客户端注册本地 stdio 服务。在 Codex 中运行以下命令。

```sh
codex mcp add layouttk -- /path/to/venv/bin/layouttk-mcp --root /path/to/layouts
```

用 `{"path":"mask.oas"}` 调用 `layout_metadata`。返回的 `structuredContent` 与 `inventory --summary --format json` 字段一致。

### 通过 MCP 预检和核验版图

请先确认服务端列出的工具。0.7.0 新增查询、测量、规则检查、诊断、差异定位和可选导出，见[工程任务](engineering.md)。各工具均接受相对 `--root` 的路径或该目录内的绝对路径。解析符号链接后，每个输入都必须是目录内的普通文件。

| 工具 | 参数示例 | 如何读取 `structuredContent` |
| --- | --- | --- |
| `layout_clip`（0.9.0） | `{"path":"mask.oas","cell":"TOP","windows":[[[0,0],[40,100]]]}` | 核对 `report.windows` 和 `input_sha256`。导出时，向 `layout_export` 传相同参数、该指纹与新文件名 `filename`。 |
| `layout_audit` | `{"path":"mask.oas","cell":"TOP","required_layers":[[67,20]],"grid_dbu":5}` | 读取 `report.passes`、`report.missing_layers` 和 `report.grid`。 |
| `layout_check` | `{"path":"mask.gds","to":"oas","regrid_factor":2}` | 读 `report.can_write` 和逐字段的 `report.diagnostics`。目标格式无法表示时，返回 `status: "error"` 和 `can_write: false`。预检不写文件。 |
| `layout_verify` | `{"left":"mask.gds","right":"mask.oas","left_top":"TOP","right_top":"TOP","layers":[[67,20]]}` | 完成比较后，`status` 为 `equal` 或 `different`。分别读 `report.geometry_equal`、`report.stored_equal`、`report.cell_differences` 和 `report.layer_differences`。 |

`to` 可选 `gds` 或 `oas`，`regrid_factor` 默认为 1。核验要求两个输入的物理网格兼容。某个文件只有一个根时可省略它的顶层名。省略 `layers` 比较全部层。`tolerance_dbu` 默认为 0.25，控制路径和圆的轮廓采样。

服务对每个输入分别应用 `--max-file-bytes`（文件大小）和 `--oas-budget-bytes`（OASIS 解码器的保留数据预算），各默认 512 MiB。核验时两份版图可同时驻留内存。需要展开放置与图形时，`--placement-limit` 默认限制每个输入展开 1,000,000 项。展开前，MCP 还会按共享单元的最大放大倍率估算轮廓顶点数，每个输入固定上限为 1,000,000 个顶点。路径越界、参数错误、读取失败、网格不兼容或超预算时，MCP 返回 `isError`，原因见 `content`。已完成的预检或核验即使发现格式限制或版图差异，仍返回结构化报告。

## 统计晶圆上的器件并检查坐标

```sh
layouttk query audit mask.oas --cell TOP --require-layer 67/20 --grid-dbu 5 --format json
layouttk describe --json query audit
```

在 `report.result.cells` 按器件名找 `placements`。选中的根计一次，重复经过同一子单元的路径分别计数。不要把父单元和子单元加在一起。`reference_records` 是可达定义内指向该单元的引用记录条数，`direct_instances` 仅乘这些记录各自的阵列大小。若 TOP 放了两份 BLOCK，BLOCK 内有一个三列 DIE 阵列，则 DIE 的三个数依次为 6、1、3。

`empty_definition` 表示没有任何记录，`has_shapes` 和 `has_text` 包含后代。每层的 `direct_shapes`、`direct_texts` 只看所选单元，`placed_shapes`、`placed_texts` 包括全部后代。重叠照计。每层的 `placed_polygons`、`placed_paths` 和 `placed_circles` 之和为 `placed_shapes`，按解码类型统计，矩形计入多边形。可重复指定 `--require-layer`，只有文字的层也会列入 `missing_layers`。查询完成退出 0，自动化应检查 `report.result.passes`。计数超出 u64 或遍历超限会失败。

省略 `--grid-dbu` 时 `grid` 为 null，统计无需展开。指定后以原点为基准，检查变换并取整到 DBU 后的所有多边形顶点、路径中心线点、圆心和文字原点。未检查路径边缘、半径或工艺规则。`--limit`（MCP 为 `--placement-limit`，默认 1,000,000）分别限制展开次数、输出记录数和检查点数。`--max-examples`（MCP 为 `max_examples`，默认 20，范围 0 至 1000）只限制样例，不影响 `off_grid_points`。样例的 `xy` 是所选根的 DBU 坐标，`placed_index` 对应无筛选的 `query elements --placed`，`point_index` 从 0 开始。请勿把放置序号当成编辑索引。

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

**0.9.0** 可运行 `layouttk clip --help` 确认支持 `--index`。输出路径须与输入不同。对相同筛选层和 OASIS 预算的多次裁片，可指定一个新的本地索引路径。

```sh
layouttk clip mask.oas left.oas --top TOP --window=-5,0,25,100 --index mask.lti --format json
layouttk clip mask.oas right.oas --top TOP --window=45,0,75,100 --index mask.lti --format json
```

首次调用解码一次，创建压缩的材料快照。第二次读取源文件字节以核对指纹，只解码索引中可能命中的块。检查 `report.index.reused`、`blocks_read` 和 `blocks`。源内容、版本、筛选层或读取预算变化时请改用新路径。已有索引不会被覆盖。索引可能比输入大，输出失败时已建好的索引仍会保留。只使用可信的本地缓存。省略 `--index` 时沿用两遍裁片。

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
| 生成可在浏览器打开的预览 | `view svg`、`view html` 或 `view fragment`。HTML 可按 R 框选 DBU 区域。 |
| 观察 3D 截面 | `view 3d` 新建独立 HTML，按 X 剖切。 |
| 读取 GDSII 单位或核对文件内容 | `gds units`、`gds index`、`gds hash` 和 `gds timestamp`。用 `gds --help` 查看原始单元和记录操作。 |

### 从一层中挖去另一层

下面从 `a.oas` 的 `7/0` 层中减去 `b.oas` 的 `8/0` 层，结果写入 `result.gds` 的 `TOP` 单元和 `7/0` 层。把文件名、顶层单元名和图层号改成你的设置。两份文件要使用相同的网格，结果是放置后的多边形。

```sh
layouttk boolean a.oas b.oas result.gds --op difference --left-top TOP --right-top TOP --left-layer 7/0 --right-layer 8/0 --output-layer 7/0
layouttk inventory result.gds
layouttk view html result.gds result.html --cell TOP
```

用 KLayout 打开 `result.gds`，或在浏览器里打开 `result.html`。如果两层相减后没有图形，`TOP` 仍然存在，多边形数量为零。

### 在离线网页中框选区域

用浏览器打开 `result.html`。右上角可选跟随系统、简体中文或 English。CLI 输出指定单元中已经放置的图形。Python 的 `write_viewer` 还可以切换单元和层级。

1. 按 **/**，输入 `1/0 1/10` 等层号和类型，回车后只显示这些层。图形重叠时，调低填充不透明度或打开轮廓。按 **M** 测距，按住 Shift 拖动放大，按 **F** 显示整个单元。
2. 按 **R** 拖出矩形。点“复制坐标”得到从左下到右上的 `x0,y0,x1,y1`。边界向外取整到整数 DBU。在桌面端打开同一单元，按 Ctrl+J 或 ⌘J 粘贴。也可以把坐标填在 `view svg` 的 `--window=` 后面，每个可见层用一个 `--layer` 指定。要隐藏文字就加 `--no-labels`。
3. “复制 MCP 参数”可将选区[交给 Agent](agents.md)。实际裁图时要读回同一份原文件。隐藏的几何仍在 HTML 里。若对方只应看到选区，请分享导出的 SVG。

页面可断网使用。浏览器允许本地存储时会记住语言。若无法访问剪贴板，页面会选中待复制的内容，按 Ctrl+C 或 ⌘C 即可。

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

预览和图像命令的 `--limit` 控制展开规模。栅格化按像素中心采样，窗口宽高须能被 `--pixel-size` 整除。对于大文件，若只想查看一个小区域，可先用 `clip` 生成裁片。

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
