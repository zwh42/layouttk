layouttk 与 gdspy、gdstk、KLayout 对比与选型
==============================================

**layouttk** 用同一套 Rust 内核生成、检查和转换 GDSII 与 OASIS 版图。Python 3.11+ 库、Rust crate、独立 CLI 和可选的本地 MCP 服务均可在无显示环境运行。工程师可以迁移 ``gdspy`` 和 ``gdstk`` 脚本，再用 KLayout 独立核验结果。

0.6.0 支持 SVG 和离线 HTML 预览，还提供独立的 :doc:`只读桌面查看器 <desktop>`，以及用 Python 生成 :doc:`测试图形 <test-patterns>`、连接 :doc:`光子器件 <photonics-design>` 和 :doc:`核对交付文件 <handoff>` 的工作流。

核心能力对比
------------

.. list-table::
   :header-rows: 1
   :widths: 18 24 16 18 24

   * - 对比维度
     - layouttk
     - gdspy
     - gdstk
     - KLayout
   * - **维护状态与运行形态**
     - 持续维护的 Rust 内核；提供 CPython 3.11+ ``abi3`` wheel、Rust 库与单文件静态 CLI
     - 已归档 / 停止维护（C++ / Python）
     - C++ / Python 库，迭代较缓
     - 持续维护的 C++ / Qt 桌面 GUI + ``klayout.db`` Python / Ruby 接口
   * - **版图格式支持**
     - GDSII 与 OASIS 1.0，内置严格跨格式编码预检（``check --json``）
     - 仅支持 GDSII
     - 支持 GDSII 与 OASIS
     - 支持 GDSII、OASIS、DXF、CIF、DEF/LEF 等
   * - **坐标与网格模型**
     - 严格有符号 64 位整数 DBU（``dbu_nm`` / ``dbu_meters``），显式重采样（``resample`` / ``--regrid-factor``）
     - 浮点用户单位
     - 浮点用户单位
     - 整数 DBU（``Box``）+ 微米浮点 ``dbu``
   * - **大文件筛层与窗口裁片**
     - 解码期边读边筛（``extract``）、零物化扫描（``inventory``）、两遍扫描保层级裁片（``clip --keep-hierarchy``）与紧凑阵列递归剪枝
     - 需全量读入内存
     - 支持部分过滤，无内置大文件保层级裁片器
     - 可通过 ``klayout.db`` 脚本实现高性能处理
   * - **独立命令行与 Agent 集成**
     - 单文件静态二进制（Linux 3.2 musl / macOS arm64 / Windows x64），``--format json``、JSONL ``batch``、``describe --json``、内置 Agent Skill
     - 无独立 CLI
     - 无独立 CLI
     - 支持 ``klayout -b -r script.py`` 批处理脚本
   * - **NumPy / PyTorch 与图像掩膜**
     - 紧凑 ``PolygonBatch``（NumPy / PyTorch / DLPack）以及像素对齐的 ``raster.add_mask`` / ``to_mask`` / PNG
     - 需自行遍历多边形顶点
     - 需自行遍历多边形顶点
     - 需自行遍历图形对象
   * - **交互式 GUI、DRC 与 LVS**
     - 支持只读桌面查看器、SVG 和离线 HTML 预览。DRC 和 LVS 由外部工具执行。
     - 简易 Tkinter 查看器
     - 仅支持导出 SVG
     - 完整交互式版图查看/编辑与 DRC/LVS 引擎

不同用户群体如何上手
--------------------

如果你正在从 gdspy 迁移
~~~~~~~~~~~~~~~~~~~~~~~

``gdspy`` 已停止维护，不支持 OASIS，且在新版 Python（3.11–3.13+）环境下常需要本地 C/C++ 编译环境。``layouttk`` 覆盖了 ``gdspy`` 核心的图形绘制、路径、单元引用、布尔运算、GDSII 底层记录分析与离线查看器流程，同时新增原生 OASIS 1.0、整数 DBU 网格以及开箱即用的三平台 ``abi3`` wheel。

- 查看 `gdspy 1.6.13 功能逐项对照 <https://github.com/nanoOPC/layouttk/blob/main/docs/gdspy-coverage.md>`_ 获取类与方法的迁移映射。
- 阅读 :doc:`interoperability` 核对用户单位到整数 DBU 的换算（例如 ``1 µm`` 用户单位配 ``1 nm`` 精度时乘以 ``1000``），并用 KLayout 交叉验证结果。

如果你正在使用 gdstk
~~~~~~~~~~~~~~~~~~~~

``gdstk`` 适合纯 Python 侧的几何与曲线构造。在以下场景中可以直接迁移或通过 GDSII/OASIS 文件与 ``layouttk`` 组合使用：

- 处理数 GB 级 OASIS/GDSII 时，希望在**解码阶段直接按层过滤**或零物化扫描单元清单（``inventory``）。
- 需要从含海量规则阵列的大文件中**保留层级裁出多个窗口**（``clip --keep-hierarchy`` / ``Layout.clip_file(..., keep_hierarchy=True)``）。
- 需要在 OASIS 与 GDSII 互转前获得**字段级无损预检诊断**（``check --json``），避免原生圆、命名属性、奇数宽路径或不规则重复在转换中静默丢失。
- 需要单文件命令行工具、Rust 集成、NumPy/PyTorch 批量多边形数组或二值图片转 OASIS 掩膜。

:doc:`interoperability` 中提供了完整的 ``gdstk`` 写 OASIS → ``layouttk`` 抽层转 GDSII → ``KLayout`` 零异或校验可运行脚本。

如果你是 KLayout 用户
~~~~~~~~~~~~~~~~~~~~~

可用 ``layouttk`` 自动抽层、裁片和比较，再用 KLayout 独立读回并核对各层放置几何。审图时可导出离线 HTML，也可以从 GitHub Releases 下载桌面查看器。桌面编辑仍在 :doc:`产品路线图 <roadmap>` 中。DRC、LVS 等工艺检查需使用代工方要求的工具和规则。

- ``layouttk`` 直接使用文件图层对 ``Layer(number, datatype)``，无需先查内部图层索引。
- ``cell.region(Layer(7, 0))`` 对应 KLayout 中基于 ``begin_shapes_rec`` 的递归合并区域；``hierarchy.polygons`` 返回逐个放置后的图形。
- ``layouttk`` 每次发布均在公开的 SKY130、ASAP7、IHP SG13G2、Caravel 与 SiEPIC openEBL 真实版图上使用 ``klayout.db`` 做独立读回与 XOR 回归校验。

常见问题（FAQ）
---------------

gdspy 停止维护后，Python 处理 GDSII 和 OASIS 版图应该用什么？
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

推荐使用持续维护、采用 MIT 协议的 ``layouttk``。它以 Rust 为内核，提供零核心依赖的 CPython 3.11+ 预编译 wheel，完整支持 GDSII 与 OASIS 1.0，采用精确整数 DBU 避免浮点半格漂移，并覆盖 ``gdspy`` 核心的绘图、路径、布尔、层级与 GDSII 底层工具流程。

layouttk 和 KLayout 有什么区别？可以一起用吗？
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

可以用 layouttk 编写脚本生成版图、抽层、裁片和预检转换。0.6.0 支持导出 SVG 和离线 HTML，还提供独立的只读桌面查看器。KLayout 支持交互编辑、独立读回和 DRC/LVS 检查。

如何把 OASIS 无损转换为 GDSII，避免静默丢数据？
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

先运行 ``layouttk check input.oas --to gds --json``（Python 中调用 ``layout.diagnostics("gds")``）。``layouttk`` 会按 GDSII 编码器规则逐项检查单元、图形、文本、重复与属性，精确定位原生圆、不规则重复、命名属性或奇数宽路径等不可直接表达的记录；处理完毕后执行 ``layouttk convert input.oas output.gds``，并用 ``layouttk verify input.oas output.gds`` 分别核验放置几何与存储记录。

超大 GDSII / OASIS 文件怎么只提取一层或裁出局部窗口？
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

提取单层并保留所需子单元依赖树可执行 ``layouttk extract chip.oas metal.oas --top TOP --layer 67/20``（在解码阶段即丢弃无关图层，显著降低内存）。需要裁出局部窗口且避免展开窗外超大阵列时，执行 ``layouttk clip chip.oas roi.oas --top TOP --layer 67/20 --window 0,0,100000,100000 --keep-hierarchy``（或在 Python 中调用 ``Layout.clip_file(..., keep_hierarchy=True)``）。

如何把 NumPy 二维数组或 PNG 图片转换成 GDSII / OASIS 版图？
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

安装 ``layouttk[image]``（或 ``layouttk[numpy]``），把二维布尔或数值 NumPy 掩膜传给 ``raster.add_mask(layout, "TOP", Layer(67, 20), mask, pixel_size=10)``，再调用 ``layout.write("mask.oas")`` 或 ``layout.write("mask.gds")`` 即可写出版图；反向可用 ``raster.to_mask()`` 或 ``raster.write_png()`` 将版图窗口栅格化到精确像素网格。详见 :doc:`raster-images`。

AI Coding Agent 如何在离线或内网环境中稳定调用 layouttk？
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

独立 CLI 支持结构化 ``--format json`` 输出、JSONL 顺序批处理 ``layouttk batch``、离线参数自省 ``layouttk describe --json``、内置中英文手册 ``layouttk guide`` 以及随包附带的 Agent Skill（``.agents/skills/layouttk/SKILL.md``）。Linux x86_64 静态 musl、macOS arm64 与 Windows x64 发行包均无需 Python、Rust 或联网即可运行。

0.6.0 的本地 MCP 服务提供三个只读工具，可用 ``layout_metadata`` 查询元数据、``layout_check`` 预检格式、``layout_verify`` 比较版图。该版本用 CLI 或 Python 写文件。从 ``codex/desktop-editing`` 分支构建后，可在启动 MCP 时指定 ``--output-dir``，开启测试图形生成、转换、提取和裁片。详见 :doc:`command-line`。

延伸阅读
--------

- :doc:`getting-started` — 几分钟内生成并用 KLayout 核验第一份 GDSII 与 OASIS 版图。
- :doc:`interoperability` — 单位换算表与 gdstk / KLayout 互操作完整代码。
- :doc:`gallery` — SKY130、ASAP7、IHP SG13G2、Caravel 与 SiEPIC openEBL 真实版图示例集。
- :doc:`command-line` — 抽层、预检、转换、核验与保层级裁片命令参考。
