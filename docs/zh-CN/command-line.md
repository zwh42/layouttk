# GDSII 与 OASIS 命令行参考

从 GitHub Release 下载 Linux x86_64、macOS arm64 或 Windows x64 的独立发行包，解压后直接运行。也可用 `cargo install layouttk --locked` 安装，或在源码目录通过 `cargo run --locked -- <子命令>` 调用。用 `layouttk --help` 查看命令。以下示例使用 0.2.0。[下载发行包](https://github.com/zwh42/layouttk/releases/latest)

Apple Silicon macOS 和 Linux x86_64 上可通过项目 Homebrew tap 安装预编译 CLI。

```sh
brew tap zwh42/layouttk https://github.com/zwh42/layouttk
brew install zwh42/layouttk/layouttk
```

## Linux x86_64 baseline

较旧的 x86_64 Linux 系统可选择 `x86_64-unknown-linux-musl.tar.gz`。包内单个可执行文件采用原始 x86-64 指令基线（含 SSE2），静态链接 musl，无需 AVX、AVX2 或系统安装 glibc、musl。解压后可直接运行 `layouttk`。

Linux CLI 发布检查用 QEMU 启动 Debian Wheezy 的 Linux 3.2.0-4-amd64 内核，关闭较新的 CPU 指令特性，运行 GDSII 生成、筛层写出 OASIS、比较、裁片和清单。Python wheel 有独立的平台要求。[下载 Linux baseline](https://github.com/zwh42/layouttk/releases/latest) · [QEMU CPU 模型](https://www.qemu.org/docs/master/system/qemu-cpu-models.html)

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

规则阵列包含 `columns`、`rows`、`column_step` 和 `row_step`。两个步距向量均使用父单元坐标。CLI 生成的路径使用平齐端点。复杂端帽、文字样式和属性可通过 [Python API](python-api.md) 设置。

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

## 列出文件清单与核验交付

```sh
layouttk inventory mask.oas --top TOP --layer 67/20
layouttk verify mask.gds mask.oas --left-top TOP --right-top TOP --layer 67/20
```

`inventory` 在解码时统计形状和文字，只保留引用关系等必要数据。省略 `--top` 时列出全部定义和未解析名称。指定根时，列出它及其依赖。形状层与文字层分别报告，重复计数是每个单元定义的局部数量。

`verify` 在兼容的物理网格上比较两个根及其依赖。存储记录按单元名和类型匹配，并比较同类记录的顺序。放置后的材料另外做逐层 XOR。命名或记录表示改变时，存储结果可能不同，放置材料仍可相等。跨网格比较前需显式重采样。用 `--tolerance-dbu` 控制路径和圆的轮廓离散化，用 `--limit` 限制放置展开。

两个命令都输出包含 `schema_version`、`status` 和 `report` 的 JSON。核验相同时状态为 `equal`。发现差异为 `different`，执行出错为 `error`，后两种返回非零退出码。命令参数错误由 CLI 解析器报告。

## 从大文件裁出窗口

```sh
layouttk clip mask.oas clips.oas --top TOP --layer 67/20 \
  --window=300,-100,350,-60 --window=650,0,700,200
```

窗口按 `x0,y0,x1,y1` 指定，单位为根坐标中的整数 DBU。可寻址输入扫描两遍，首遍保留引用图，次遍仅累积裁剪输出。输出为原子写入的一份文件，每个窗口对应独立的平坦多边形单元 `WIN_1`、`WIN_2` 等。保持原坐标。空窗和重复窗按输入顺序写入 JSON 报告。输出表示填充材料，路径、圆转换为轮廓，阵列在 `--placement-limit` 范围内展开，省略文字与源属性。

用 `--output-vertex-limit` 限定所有窗口的顶点总数。输入仍需为引用图、名称表和解码缓冲留出内存。极大的紧凑阵列即使窗口很小也可能触发展开限制。已经在内存中的版图可使用 `analysis.clip_windows`，需要保留层级时可使用 `extract` 选择图层。
