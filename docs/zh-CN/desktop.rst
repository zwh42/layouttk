原生桌面审图与编辑
==================

0.6.0 只读查看器能直接打开 GDSII 和 OASIS，浏览单元、量测、追溯实例并定位两个版本之间的差异。
桌面版无需启动浏览器、网络服务或 MCP。Python 包和 CLI 仍可在没有显示器的机器上运行。

如需绘图和编辑，请使用 ``codex/desktop-editing`` 分支的开发版压缩包或从该分支自行构建。下方 0.6.0 下载包仅支持审图。

下载 0.6.0 预览版
---------------------

桌面查看器与 Python 包、CLI 分开发行。在
`GitHub 发布页 <https://github.com/nanoOPC/layouttk/releases/tag/v0.6.0>`_
下载对应平台的压缩包，对照 ``SHA256SUMS`` 核验摘要后解压。
保留完整目录，以便查看器找到配套的 ``layouttk-engine``。

* `macOS arm64 ZIP <https://github.com/nanoOPC/layouttk/releases/download/v0.6.0/layouttk-desktop-macos-arm64.zip>`_。
  在装有 macOS 15 或更高版本的 Apple 芯片 Mac 上打开 ``layouttk.app``。预览版仅作本地临时签名，未经 Apple 公证。
* `Windows x64 ZIP <https://github.com/nanoOPC/layouttk/releases/download/v0.6.0/layouttk-desktop-windows-x64.zip>`_。
  在解压目录中运行 ``Layouttk.exe``。预览包未签名，已包含 .NET 运行时。
* `Linux x86_64 tar.gz <https://github.com/nanoOPC/layouttk/releases/download/v0.6.0/layouttk-desktop-linux-x86_64.tar.gz>`_。
  按下文安装 GTK 依赖，再到解压目录中运行 ``./layouttk-viewer``。压缩包已包含编译好的引擎。

从源码构建及操作方法
----------------------

如需自行构建编辑器，请切换到 ``codex/desktop-editing`` 分支，从同一份源码构建客户端和配套引擎。
如需复现只读查看器，请解压
`0.6.0 源码包 <https://github.com/nanoOPC/layouttk/archive/refs/tags/v0.6.0.tar.gz>`_。
在源码根目录使用 Rust 1.95 或更高版本运行对应系统的命令。已下载桌面版的用户可跳过编译步骤。

**macOS 15 及以上** 使用 Swift 6、SwiftUI、AppKit 和 Core Graphics。
安装含 Swift 6 的 Xcode 或命令行开发工具后运行以下命令。脚本为本机架构构建应用并做本地临时签名。

.. code-block:: sh

   bash desktop/macos/build.sh
   bash desktop/macos/test.sh
   open target/desktop/layouttk.app

启动后自动打开随附的 SiEPIC 干涉仪示例。按 ⌘O 或拖入另一个文件。
左栏搜索单元，右键点图层可单独显示。拖动画布空白处平移，滚轮或捏合缩放，⌘0 显示整个单元。
⌘1 点选图形，⌥⌘I 开关检查器。⌘2 后拖动或点两次测量，按住 Shift 沿水平或垂直方向量测。
画布获得焦点时可用方向键平移、回车选取中心点。Esc 清除选择，⇧⌘D 比较另一份文件。

**Windows x64** 使用 WPF 与系统 Fluent 控件。安装 .NET 10 SDK、Rust MSVC 工具链和
Visual Studio C++ 构建工具，在 PowerShell 中运行。保留 ``target/windows`` 整个目录，
以后直接启动 ``Layouttk.exe``。

.. code-block:: powershell

   .\desktop\windows\build.ps1 -Run -Path tests\fixtures\public_layouts\openebl-mzi.oas

用 Ctrl+O 打开文件，滚轮缩放，在画布上按 F 显示整个单元，按 M 后点两个位置测量。
用 **Compare** 比较，**Preflight** 预检。

**Linux** 使用系统 Python 3.11+、GTK 4.10+、PyGObject 和 Cairo。无需安装 layouttk wheel。
以 Ubuntu 24.04 为例。

.. code-block:: sh

   sudo apt-get install python3-gi python3-gi-cairo python3-cairo gir1.2-gtk-4.0
   cargo build --release --locked --manifest-path desktop/engine/Cargo.toml
   desktop/linux/layouttk-viewer tests/fixtures/public_layouts/openebl-mzi.oas

在 Linux 上运行 ``bash desktop/linux/build.sh`` 可为本机架构打包。脚本会输出压缩包的路径。

用 Ctrl+O 打开文件，Ctrl+F 搜索单元，Ctrl+0 显示整个单元，Ctrl+M 切换标尺，
Ctrl+Shift+O 比较另一份文件。标题栏菜单提供格式预检。

切换画布外观（开发版）
----------------------

在 macOS 的“显示”菜单、Windows 检查器的 **Canvas** 下拉框或 Linux 标题栏菜单的
**Canvas Appearance** 中选择跟随系统、浅色或深色。图层色块、标尺和差异轮廓会同步换色。
切换时保留当前视窗、显隐设置和选择。图层编号、版图数据和导出文件不受影响。

在单元中绘图（开发版）
----------------------

在 macOS 上按 ⌘N，Windows 和 Linux 上按 Ctrl+N，新建空的 ``TOP`` 单元，1 DBU 对应 1 nm。
新图形存入当前显示的单元。若编辑的是复用单元，所有引用它的地方都会反映改动。
设置层号和数据类型，例如 ``1/0``，也可输入新组合。吸附步长默认为 1 DBU。
调整步长会改变绘图时的落点，每 DBU 对应的物理长度保持不变。

* **macOS** 用 ⌘1 检查、⌘2 测量、⌘3 平移画布、⌘4 画矩形、⌘5 画多边形、⌘6 画路径。
  在绘图工具旁的设置中指定层号、数据类型、吸附步长和路径宽度。
* **Windows** 在画布获得焦点时用 V 选择、H 平移画布、R 画矩形、P 画多边形、L 画路径、M 测量。
  在工具栏设置层号、数据类型、网格和路径宽度。
* **Linux** 用 Ctrl+1 至 Ctrl+6 依次切换至选择、平移画布、矩形、多边形、路径和测量工具。
  在侧栏设置层号、数据类型、网格和路径宽度。

画矩形时从一个角拖到对角。画多边形时至少点三个顶点，最后一条边由编辑器闭合，
避免重复顶点、交叉或自接触。画路径时先将宽度设为正整数 DBU，再沿中心线至少点两个点。
线段长度不能为零，相邻线段不能原路折返。双击最后一个点，或点完后按回车完成绘制。
Esc 取消草稿。

平移或删除本地图形
~~~~~~~~~~~~~~~~~~

切回检查或选择工具，点选一个图形。需要同时移动两个图形时，按住 Shift 点选第二个。
松开 Shift，拖动任一已选图形即可预览位移。松开鼠标后整组图形一起移动，撤销一次即可恢复。
拖动途中按 Esc 取消。若要平移视图，拖动画布空白处或使用平移画布工具。

网格吸附作用于位移量，所有选中顶点的移动距离和方向相同，原先偏离网格线的距离也会保留。
例如，吸附步长为 100 DBU 时，拖动 ``(120, -80)`` DBU 会使顶点从 ``(25, -10)`` 移到
``(125, -110)``。Y 轴向上为正。

如需精确输入 X 和 Y 位移，macOS 用 **Move**，Windows 用 **Translate**，Linux 按 Ctrl+T。
画布获得焦点时按 Delete 删除选中图形。平移和删除仅适用于当前单元直接存储的、
没有重复的矩形、多边形和路径。移动实例或修改共享标签请用下文的专用命令。

精确修改顶点
~~~~~~~~~~~~~~

只选中一个本地矩形、多边形或正宽度路径。macOS 和 Windows 在检查器中打开
**Edit Vertices**，Linux 按 Ctrl+Shift+E。编辑器读取记录中的多边形顶点或路径中心线，
使用当前单元的整数 DBU 坐标。macOS 可在对应行修改 X、Y，也可拖动编辑器预览区的控制点，
吸附到网格。Windows 和 Linux 每行输入一对 ``x,y``。手动输入的坐标和位移可精确到 1 DBU，
不受吸附步长限制。多边形末尾无需重复首点。路径还可以修改宽度。

例如，画一条宽 100 DBU、依次经过 ``(0, 0)``、``(2000, 0)`` 和 ``(2000, 1000)`` 的路径。
把终点改为 ``(2000, 1500)``，宽度改为 200 DBU。应用后重新选中路径并打开顶点编辑器核对终点和宽度。
撤销一次即可恢复原坐标和宽度。修改保留层、属性和路径样式。
原记录和新记录各限 4096 个点。旧文件中的零宽路径不支持修改顶点。

对两个矩形做布尔运算并核验
----------------------------

macOS、Windows 和 Linux 开发版压缩包均在 ``examples/booleans`` 目录中提供练习文件。
打开其中的 ``inputs.oas`` 或 ``inputs.gds`` 可直接从第 3 步开始。
该目录还包含保留原图形的四种运算结果和 ``manifest.json``。请将练习结果另存到其他目录。
如需手绘输入图形，从第 1 步开始。

#. 在开发版中新建版图，吸附步长设为 1000 DBU（1 µm）。平移画布或缩小视图，确保能看到两个矩形的对角。
#. 在 ``1/0`` 层从 ``(0, 0)`` 到 ``(4000, 3000)`` 画矩形 **A**。
   在 ``2/0`` 层从 ``(2000, 1000)`` 到 ``(6000, 4000)`` 画矩形 **B**。坐标单位为 DBU。
#. 将当前层设为 ``3/0``，切回检查或选择工具。在 ``(1000, 1000)`` 附近点选 A，
   按住 Shift 在 ``(5000, 3000)`` 附近点选 B，避开重叠区。
   macOS 和 Windows 在检查器中选择布尔运算。Linux 按 Ctrl+Shift+B，在对话框中确认结果层。
#. 选 **Difference** （A 减 B），勾选 **Keep originals** 保留原图形并应用。
   单独显示 ``3/0`` 层，应看到 L 形结果。先后另存为 ``difference.gds`` 和 ``difference.oas``。
   两份文件均包含隐藏层。
#. 重新显示两个输入层，撤销一次，回到只有两个矩形的状态。重新点选 A、B 可试其他运算。
   两个矩形的面积各为 4 × 3 = 12 µm²，重叠面积为 2 × 2 = 4 µm²。只统计结果层时，面积如下。

.. list-table::
   :header-rows: 1

   * - 运算
     - ``3/0`` 层面积
   * - 并集
     - 12 + 12 − 4 = 20 µm²
   * - 交集
     - 4 µm²
   * - 差集（A 减 B）
     - 12 − 4 = 8 µm²
   * - 异或
     - 12 + 12 − 2 × 4 = 16 µm²

布尔运算只接受当前单元直接存储的两条不同记录，限不带重复或附加属性的矩形和简单多边形。
路径、圆、实例和预览外框不能作为输入。运算结果可以是多个多边形，也可以为空。
不保留原图形时，即使结果为空也会删除两个输入，撤销一次即可恢复。
保留原图形且结果为空时，版图保持不变。

从源码生成相同样例
~~~~~~~~~~~~~~~~~~~~

如需直接使用两个输入矩形或核对四种运算的结果，可在开发分支的仓库根目录运行以下命令，
使用新的输出路径。脚本依赖 Python 3.11+ 和本地引擎。Windows 上可用 ``py -3.11`` 代替 ``python3``。

.. code-block:: sh

   cargo build --release --locked --manifest-path desktop/engine/Cargo.toml
   python3 desktop/examples/boolean_shapes.py work/booleans

打开 ``work/booleans/inputs.oas`` 可从上面的点选步骤开始。目录中包含两种格式的输入版图、
四种运算结果和记录预期面积及文件摘要的 ``manifest.json``。自行操作后请另选目录保存副本。

用 KLayout 核对另存的差集
~~~~~~~~~~~~~~~~~~~~~~~~~~~

本例中 A 减 B 和 B 减 A 的面积相同，保留的区域却不同。要同时验证位置和面积，可在 Python 环境中安装
``klayout==0.30.14``，在两份另存文件所在的目录运行以下独立检查。KLayout 用微米表示 DBU 的物理长度。
用两个矩形直接构造预期的 L 形，逐层与读回结果做异或。

.. code-block:: python

   import klayout.db as kdb

   a = kdb.Region(kdb.Box(0, 0, 4000, 3000))
   b = kdb.Region(kdb.Box(2000, 1000, 6000, 4000))
   expected = kdb.Region(kdb.Box(0, 0, 4000, 1000))
   expected.insert(kdb.Box(0, 1000, 2000, 3000))

   for filename in ("difference.gds", "difference.oas"):
       layout = kdb.Layout()
       layout.read(filename)
       assert abs(layout.dbu - 0.001) < 1e-12
       top = layout.top_cell()
       assert top.name == "TOP"
       for layer, reference, area in ((1, a, 12), (2, b, 12), (3, expected, 8)):
           index = layout.find_layer(layer, 0)
           actual = kdb.Region(top.begin_shapes_rec(index))
           assert (actual ^ reference).is_empty(), (filename, layer)
           assert actual.area() == area * 1_000_000

从一份硅光版图开始
------------------

#. 打开 ``openebl-mzi.oas``，查看顶层 ``EBeam_LukasChrostowski_MZI``。单独显示
   ``1/0`` 层以检查波导，再显示 ``1/10`` 层的端口标记。放大查看标签，点选波导，
   沿实例路径回到定义它的单元。单元树中的子单元使用局部坐标，顶层中的实例已经过放置变换。
#. 选择 GDSII 转换预检。该样本有 29 条诊断。隐藏图层不会消除诊断。
   预检按目标编码器规则检查整份文件，工艺验证仍需另行完成。
#. 按 :doc:`photonics-design` 生成环形谐振器扫描版图。放大芯层，
   对照参数清单查看 150、200、250 nm 三种间隙。标尺取整到最近的 DBU，
   读数受光标位置影响。定量验收使用实际写出后读回的轮廓。

复验两种差异
------------

按 :doc:`test-patterns` 用 ``--variants`` 生成样本。打开 ``original.gds``，
选择 ``TOP``，中间条纹组两端相距 2350 nm。比较前回到 ``TOP``。

* 对照 ``text.oas``，放置几何一致，存储记录不同。选择文字差异可跳到改名处。
* 对照 ``shift.oas``，几何和记录都有差异。选择 ``1/0`` 层的异或轮廓，放大查看平移 1 DBU 的第三条线。

比较使用当前工作副本，包含所选单元、其依赖及隐藏层。对方文件优先选择同名单元，
否则使用唯一顶层。物理网格必须兼容。几何差异位置使用所选根的坐标，文字差异使用定义单元的坐标。
最多返回 128 个位置，属性等差异可能没有位置。请以两项比较结果和报告为准。

编辑工作副本（开发版）
----------------------

打开 :doc:`test-patterns` 生成的 ``original.gds``，显示 ``TOP``，点选中间一组
``W100_S150`` 中的任意一条线。选择 **Move Instance**，输入 ΔX = 25、ΔY = -10。
在此样本的 1 nm 网格上，引用内的十条线一起右移 25 nm、下移 10 nm。
试着撤销、重做，再与 ``original.gds`` 比较，检查位移。点选 ``10/0`` 层上的标签锚点，
选择 **Edit Label** 修改文字。

* **macOS** 用 ⇧⌘M 移动实例，⇧⌘L 修改标签，⌘Z 撤销，⇧⌘Z 重做，⇧⌘S 另存。
* **Windows** 在检查器中移动实例或修改标签，用 Ctrl+Z 撤销，Ctrl+Y 重做，Ctrl+Shift+S 另存。
* **Linux** 用 Ctrl+Shift+M 移动实例，Ctrl+E 修改标签，Ctrl+Z 撤销，Ctrl+Shift+Z 重做，Ctrl+Shift+S 另存。

**移动的是哪个实例？** 在 ``TOP`` 中点选路径为 ``TOP/DEVICE/PIN`` 的图形时，
移动的是 ``TOP`` 对 ``DEVICE`` 的这条直接引用，其他引用保持原位。
要移动定义中的引脚，先切换到 ``DEVICE`` 单元。此时所有使用该定义的地方都会反映这次修改。
位移使用当前单元坐标系的有符号整数 DBU，Y 轴向上为正。
移动实例命令不适用于当前单元直接存储的图形、阵列引用、单个阵列成员或预览外框。

**修改会影响哪些标签？** 修改对象是定义单元中的一条 TEXT 记录。
它的所有放置和重复都会一起变化，其他同名标签保持原样。
文字限 ASCII，不能包含 NUL。锚点、样式、重复和属性保持不变。

**另存（Save As）** 将包含隐藏层的完整工作副本写入已有目录下的新文件，例如 ``moved.oas``。
扩展名决定输出格式，可选 GDSII（``.gds``、``.gdsii``、``.gds2``）或 OASIS（``.oas``、``.oasis``）。
建议先预检目标格式。每次另存都需选用新文件名，不能覆盖原件或任何已有文件。
另存后仍在当前工作副本中继续编辑，历史记录保留。编辑或另存失败后，之前的工作副本和历史记录仍然可用。

撤销与重做共用历史记录，最多保留 100 次编辑，按估算的改动大小限制在 8 MiB 内。
超限时先移除最早的记录。若单次编辑已超出预算，引擎会拒绝此次修改。撤销后再编辑会清空重做记录。

每个绘制图形或布尔输入最多 4096 个顶点。引擎单次平移或删除最多处理 4096 条记录。
绘制图形或两个布尔输入合计的横、纵跨度均不得超过 2^41 DBU。两个输入的边数乘积不得超过
1,048,576。布尔运算结果在拆分为多边形前后均不得超过 100,000 个顶点。

大文件边界
----------

引擎打开文件后保存完整模型和空间索引，平移时只查询视窗。每份输入和另存的文件上限均为 512 MiB，
另有 OASIS 解码预算。两者均不代表进程内存上限。编辑、撤销和重做会暂时保留两份模型及各自的索引。
单帧最多显示 25,000 项和 500,000 个顶点。
虚线框表示密集阵列的概览，标签可能缩短或避让。若有显示不完整的提示，请放大或筛层。
比较直接使用底层模型，每侧展开上限 250,000 项，轮廓顶点预算为每侧 1,000,000。
超限会报告错误。更大的输入可先用 :doc:`command-line` 中的 ``clip`` 或 ``extract`` 缩小范围。
