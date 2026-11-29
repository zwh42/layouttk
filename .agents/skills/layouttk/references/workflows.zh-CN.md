# 用 layouttk 在内网处理版图

这些练习适用于 layouttk 0.3.1 及以上版本。用合成版图演示流程，尺寸和层号仅用于练习。自行操作时复制命令即可。也可以把每段引用中的任务交给能运行本机命令的内网 Agent。

## 准备练习文件

1. 确认终端里运行 `layouttk --version` 能看到版本号。
2. 新建一个练习文件夹，从实例包的 `assets` 文件夹复制 [sample.json](../assets/sample.json) 和 [shift.json](../assets/shift.json) 进去。
3. 在练习文件夹打开终端，运行下面两行。第一行生成 `chip.oas`，第二行读回并列出其中的单元和图层。

```sh
layouttk create sample.json chip.oas
layouttk inventory chip.oas
```

清单的 `top_cells` 中应有 `TOP`。图形层有 `20/0` 和 `67/20`，文字单独在 `67/21`。在这个文件中一个坐标格（DBU）是 1 nm。三个练习都从这个文件开始。也可以在 KLayout 中打开它，看看 `TOP` 如何放置子单元 `WG`。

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
