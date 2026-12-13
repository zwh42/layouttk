# 选根审计设计

[调研依据](klayout-research.zh-CN.md) · 新增只读 query audit、hierarchy.audit、layout_audit，共用 Rust 实现。保留 inventory、check、verify 的原有语义。只分析指定 cell 可达的内容，允许选子单元。完整模型仍须通过校验。

## 两种成本

- 常规统计复用校验的拓扑顺序。根权重 1，其余 0。每条引用向目标累加父权重乘阵列大小。另记来自可达定义的引用记录数和只乘自身阵列的实例数。逆序传播是否有图形、文字。区分无记录、只有引用、递归为空。每层统计根直接和全部放置的图形、文字。重复图元乘自身重复数，重叠照计。计数用受检 u64，越界失败。无按实例分配。按名字和层对稳定排序。
- 可选 required_layers 要求放置图形，文字不算。可选 grid_dbu 是以原点为基准的正整数。复用放置遍历流式检查变换后整数 DBU 的多边形顶点、路径中心线、圆心和文字原点。逐点计次，限制样例数，给出层、放置序号、点序号和坐标。沿用展开上限，超限整次失败。不能据此推断路径外缘、半径、未取整坐标或工艺 DRC 通过。

## 接口和验收

CLI report.result 对应 Python 返回值和 MCP report。查询完成 status=ok，是否符合请求看 passes，未请求网格时 grid=null。保留 batch、describe 自动发现。MCP 只读，沿用根目录、普通文件、大小、解压和展开限制。无写入，无脚本求值。

用 KLayout 生成双根共享定义及嵌套阵列，对照独立递归遍历。验证仅文字、空引用、偏移、负数、样例截断、计数溢出、超限和缺失根。大阵列统计在小展开预算下成功，启用坐标检查后失败。用同一文件比对 CLI JSON、Python 及 MCP stdio。后续编辑模式、PCell 和工艺验证的验收见调研末节。

## 可选的 KLayout 定位桥接

Python 的 hierarchy.write_grid_markers 接收上面三个入口产生的同构审计结果，按需加载 klayout.db 和 klayout.rdb。使用根坐标和 dbu_nm 换算为微米，每点画半宽一个 DBU 的定位框，按层分类，记录总数与样例数。返回导出的样例数。临时文件写完才替换 .lyrdb 目标。无网格结果则拒绝，不改变输入版图。CLI JSON 可经 Python 转换，MCP 继续只读。用独立的 ReportDatabase.load 核验层、数量、负坐标与 0.5 nm 网格。

## 对象类型细分

按工单 #2523 增加各层 placed_polygons、placed_paths、placed_circles，三者之和必须等于 placed_shapes。路径包括自定义端点，圆只数模型原生圆。按解码后的实际对象分类，不做轮廓识别。模型中的矩形按多边形计。CLI、Python 和 MCP 共用字段，不修改存储记录或视图。

## 2026-12-13 实测

在仓库根目录使用当前源码构建的 CLI，样本及来源见 [fixtures](../tests/fixtures/public_layouts/README.md)。

```sh
layouttk query audit tests/fixtures/public_layouts/sky130-inv.gds --cell sky130_fd_sc_hd__inv_1 --require-layer 68/20 --grid-dbu 5 --format json
layouttk query audit tests/fixtures/public_layouts/openebl-mzi.oas --cell EBeam_LukasChrostowski_MZI --require-layer 1/0 --grid-dbu 5 --format json
```

| 样本 | 层对 | 检查点 | 偏离示例网格 | KLayout 读回标记 |
| --- | ---: | ---: | ---: | ---: |
| SKY130 INV | 22 | 196 | 0 | 0 |
| openEBL MZI | 8 | 46,471 | 41,555 | 20 |

两份文件的 CLI、JSONL batch、Python 3.11 wheel 和 MCP stdio 的审计结果逐字段相同。5 DBU 仅用于同时覆盖通过和发现问题的分支，并非两家工艺的规则。标记由 KLayout 0.30.14 的 ReportDatabase 加载验证，未人工检查 GUI。另见 [KLayout 独立构造的双顶层样本](../tests/test_hierarchy_audit.py)、[CLI 退出行为](../tests/cli.rs)和 [MCP 权限及预算测试](../tests/test_mcp.py)。
