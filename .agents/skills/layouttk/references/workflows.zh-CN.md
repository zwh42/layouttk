# 用 layouttk 在内网处理版图

前 3 个练习适用于 layouttk 0.3.1 及以上版本。用合成版图演示流程，尺寸和层号仅用于练习。自行操作时复制命令即可。也可以把每段引用中的任务交给能运行本机命令的内网 Agent。

## 准备练习文件

1. 确认终端里运行 `layouttk --version` 能看到版本号。
2. 新建一个练习文件夹，从实例包的 `assets` 文件夹复制 [sample.json](../assets/sample.json) 和 [shift.json](../assets/shift.json) 进去。
3. 在练习文件夹打开终端，运行下面两行。第一行生成 `chip.oas`，第二行读回并列出其中的单元和图层。

```sh
layouttk create sample.json chip.oas
layouttk inventory chip.oas
```

清单的 `top_cells` 中应有 `TOP`。图形层有 `20/0` 和 `67/20`，文字单独在 `67/21`。在这个文件中一个坐标格（DBU）是 1 nm。前四个练习从这个文件开始。也可以在 KLayout 中打开它，看看 `TOP` 如何放置子单元 `WG`。

## 1. 只交付波导层

> 从当前文件夹的 `chip.oas` 提取 `TOP` 下的 `67/20`，保留子单元，另存为 `waveguide.gds`。先用本机清单确认层号。请读回输出，再和源文件的同一层比较，最后告诉我输出文件、保留的单元和核验结果。

```sh
layouttk inventory chip.oas
layouttk extract chip.oas waveguide.gds --top TOP --layer 67/20
layouttk inventory waveguide.gds
layouttk verify chip.oas waveguide.gds --left-top TOP --right-top TOP --layer 67/20
```

**怎样确认成功。** `waveguide.gds` 只有图形层 `67/20`，清单仍列出 `TOP` 和 `WG`。限定在 `67/20` 后，`verify` 应返回 `status: equal`，且 `geometry_equal` 和 `stored_equal` 都是 `true`。比较范围写在交付说明里。

## 2. 裁出硅光仿真窗口

> 从 `chip.oas` 的 `TOP` 裁出波导层 `67/20` 的小窗口。窗口左下角为 (260, 80) nm，右上角为 (340, 150) nm。先查文件网格，再写出 `window.oas`。请核对裁片的单元名、实际范围和面积，并说明使用的单位。

```sh
layouttk inventory chip.oas
layouttk clip chip.oas window.oas --top TOP --layer 67/20 --window=260,80,340,150
layouttk query bounds window.oas --cell WIN_1
layouttk query area window.oas --cell WIN_1
```

**怎样确认成功。** 这个文件每格是 1 nm，因此窗口命令可直接使用上述数字。报告把窗口对应到 `WIN_1`，保留 `TOP` 坐标。实际波导占据 `[[260,100],[340,140]]`，面积是 3,200 nm²。在 KLayout 打开 `window.oas`，选择 `WIN_1` 和 `67/20`，应能看到这个矩形。

## 3. 核验交付文件并指出差异

> 检查两份候选交付 `delivery.oas` 和 `shifted.oas`，分别与参考文件 `chip.oas` 比较。请说明各自是否通过。若发现差异，请报告单元和图层，保留原文件供复核。

先生成两份练习候选。第一份复制版图，第二份把 `TOP` 中的波导向右移动 10 nm。

```sh
layouttk convert chip.oas delivery.oas
layouttk edit chip.oas shift.json shifted.oas
layouttk verify chip.oas delivery.oas --left-top TOP --right-top TOP
layouttk verify chip.oas shifted.oas --left-top TOP --right-top TOP
```

**怎样读结果。** 第一条核验的 `status` 为 `equal`，退出码为 0。第二条为 `different`，退出码为 1，`cell_differences` 报告 `TOP` 的放置变化，`layer_differences` 指向 `67/20`。如果收到 `status: error`，应报告核验未完成并查看错误，不能据此判断两份版图是否相同。

使用自己的文件时，先查清文件名、顶层、图层和网格。可用 `layouttk clip --help` 查看坐标顺序，用 `layouttk describe --json query bounds` 读取单条命令的说明。

## 4. 框选多层图，改一个局部顶点

本节使用 0.10.0 或更高版本。先在 `layouttk describe --json view svg` 中确认有 `window`，将 [vertex.json](../assets/vertex.json) 和 [edge.lyrdb](../assets/edge.lyrdb) 复制到练习文件夹。

> 只导出波导和文字两层的局部图。找到报告标出的角。另存一份 OASIS，将 WG 第 3 个点向右移 10 DBU。本练习允许改动 WG 的全部放置。

```sh
layouttk view layers chip.oas ports.lyp --layer 67/20 --layer 67/21 --format json
layouttk view svg chip.oas port.svg --cell TOP --window=190,90,350,150 --lyp ports.lyp --format json
layouttk query markers chip.oas --lyrdb edge.lyrdb
layouttk query polygon chip.oas --cell WG --element 0
layouttk edit chip.oas vertex.json changed.oas
layouttk query polygon changed.oas --cell WG --element 0
```

核对 `report.svg.layers`、`paths` 和 `labels`。选区是 160 × 60 DBU，有一条波导路径和一个标签，不含 20/0。KLayout 标记属于 WG，局部边界为 `[190,30,210,50]`。需要再框一张图时，用 WG 和标记的 `window`。`referenced` 为真。第 3 个点应该从 `[200,40]` 变为 `[210,40]`。在桌面端可以选中多边形按 Q 修改第 3 个点，再保存副本。若目标已存在或原始点序不同，请重新核对。

## 5. 只改右边的波导

使用 0.10.0 或更高版本，将 [pair.json](../assets/pair.json) 和 [instance.json](../assets/instance.json) 放到新目录。

> 左侧波导不变。仅将右侧波导第 3 个点的 X 增加 10 DBU。返回修改后的单元名、两边的局部坐标和本次使用的实例路径。

```sh
layouttk create pair.json pair.oas
layouttk query select pair.oas --cell TOP --source WG --kind polygon --layer 67/20 --window=590,90,820,150
layouttk query polygon pair.oas --cell WG --element 0
layouttk edit pair.oas instance.json separate.oas
layouttk query polygon separate.oas --cell WG --element 0
layouttk query polygon separate.oas --cell WG_U1 --element 0
```

选区应该只命中 `[["TOP",1,0],["WG",0,0]]`。先核对路径和有序点列，再执行修改。读回 `separate.oas`，WG 的第 3 点仍为 [200,40]，WG_U1 的第 3 点变成 [210,40]。顶层只有右侧波导的角从 [800,140] 移到 [810,140]。在桌面上点选右侧波导，按 **Q**，保留 **仅此处**。再次修改前重新查路径。

## 6. 仅加载指定层并导出局部视图

使用准备步骤的 `chip.oas` 原件和 0.10.0 或更高版本。

```sh
layouttk view scan chip.oas --format json
layouttk view svg chip.oas selected.svg --cell TOP --window=190,90,350,150 --layer 67/20 --layer 67/21 --read-layers --format json
```

应有两个单元、一个引用、两条图形记录和一条文字记录，共三组层号和类型。SVG 只含 67/20 的一条路径和 67/21 的一个标签，不含 20/0。在桌面端按 Ctrl/⌘+Shift+L 勾选这两层，按 Ctrl/⌘+J 输入相同窗口。MCP 先调用 `layout_scan`，再用 `read_layers=true`、`layers=[[67,20],[67,21]]` 和 `svg_window=[[190,90],[350,150]]` 调用 `layout_svg`。若输入摘要不一致就停止。只有启动时设置了输出目录的服务可以新建 SVG。

### 从离线网页复制选区

使用 layouttk 0.11.0 或更高版本运行 `layouttk view html chip.oas review.html --cell TOP`。在本地打开网页，在图层筛选框输入 `67/20 67/21` 并回车。按 R，拖动鼠标框住端口。点“复制坐标”得到四个 DBU 整数，可以粘贴到桌面端的同一单元。点“复制 MCP 参数”得到单元、两个角点和可见层。若隐藏了文字，还会带上 `labels=false`。核对获准读取的源文件及其摘要，补上 `path` 后调用 `layout_svg`。隐藏的数据仍在 HTML 中，只分享局部时请另存 SVG。

## 7. 查看 3D 截面

在桌面应用中打开 `chip.oas`，选择 20/0 和 67/20，按 ⌘4 或 Ctrl+4。原生窗口中选择 X，输入 300 DBU，确认切面穿过两层。要单独生成离线网页，请用下方 CLI 命令。

先检查当前版本能否运行 `layouttk view 3d --help`，再用第 1 步的完整练习文件生成视图。

```sh
layouttk view 3d chip.oas chip.html --cell TOP --format json
```

在本机打开新生成的 HTML，按 **X**，选择 X 轴，把剖切位置移到 300 DBU，可以看到两层的截面。`report.view3d` 应列出 20/0 和 67/20 两层、两个放置图形、24 个三角形，窗口为 `[180,60,400,180]`。文字没有体积。`stack` 为空表示层高仅作示意。要保存当前画面请点 **PNG**。下载 HTML 会保留导出时的全部几何。
