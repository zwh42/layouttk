# GDSII 与 OASIS 命令行参考

运行 `cargo install layouttk --locked` 安装 CLI，或在源码目录通过 `cargo run --locked -- <子命令>` 调用。用 `layouttk --help` 查看命令，`layouttk create --help` 查看生成选项。这里的 JSON 生成命令自 0.1.2 起可用。

## 从 JSON 生成层级版图

把下列内容保存为 `mask.json`。父单元 `TOP` 在 1 nm 的数据库网格上放置 `PAD`。坐标是整数 DBU，图层用 `[layer, datatype]` 表示。

```json
{
  "version": 1,
  "name": "MASK",
  "dbu_meters": 1e-9,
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
