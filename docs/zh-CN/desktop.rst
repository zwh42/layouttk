原生桌面审图与多边形编辑
============================

直接在本机打开 GDSII、OASIS，也能打开 ``.gds.gz`` 和 ``.oas.gz``。
桌面版自带引擎，二维和三维审图都无需浏览器、网络服务或 MCP。Python、CLI 和 MCP 可以在无显示器的机器上运行。

请将 0.13.0 客户端和随附引擎放在一起。无图形环境也可按 :doc:`agents` 审阅版图。

查看当前窗口的 3D 截面
------------------------

在 layouttk 0.13.0 或更高版本中选择 **3D 视图**，
macOS 按 ⌘4，Windows 和 Linux 按 Ctrl+4。新窗口显示当前单元、
可见图层和视窗的独立快照，只读选层时也可用。macOS 用 Metal，
Windows 用 WPF Viewport3D，Linux 用 GTK OpenGL 3.3。
打开 3D 不会启动浏览器或生成临时 HTML。

.. image:: ../images/viewer-3d-zh.png
   :alt: macOS 原生窗口中的九层触发器、实际 XY 窗口尺寸和层高控件
   :width: 95%

拖动旋转，按住 Shift 拖动平移，滚轮缩放，点击图形定位图层。
按 **X** 剖切，输入整数 DBU 坐标定位。默认层高仅作示意，可按 nm 调整。
在二维窗口另选 **导出 3D HTML…** 可生成新的离线网页。操作方法、
限制及层高 JSON 见 :doc:`viewer-3d`。

切换语言与打开示例
--------------------

.. image:: ../images/desktop-launch-zh.png
   :alt: 左侧打开或新建版图，右侧可直接打开干涉仪或反相器示例
   :width: 90%

首次启动时跟随系统语言。启动页可选 **简体中文**、**English** 或 **跟随系统**。
打开版图后，Mac 在 **layouttk → 语言** 中切换，Windows 和企业版 Linux 8
使用右下角的语言菜单，GTK 4 使用右上角 **更多 → 语言**。

切换时会保留当前单元、所选多边形、图层可见性和撤销记录。程序会记住本机用户的选择。
版图只有一个单元时，侧栏会给图层列表留出更多空间。
版图中的单元名、层名、标注、DBU 数值和文件内容保持原样。
系统对话框沿用操作系统的语言，引擎诊断和 KLayout 报告可能保留原文。

选 **马赫–曾德尔干涉仪** 可以框选多层 SVG。选 **反相器** 后按 **Q** 即可改点。
示例随应用提供，点击缩略图会打开本地版图文件。

在内存较小的机器上选层打开
-------------------------------

Mac 按 **Cmd+Shift+L**，Windows 或 Linux 按 **Ctrl+Shift+L**，选择文件。
常规打开超过 512 MiB 的文件也会先扫描。表格列出各层存储的图形和文字数，阵列只计一次。
输入 ``1/0 1/10 1/99``，选择匹配项，检查勾选行，选 1 到 4096 个层对后只读打开。

第二次读取保留引用和所选层记录，维持与全图一致的颜色和放置坐标。
可以缩放、量测、定位报告标记、应用图层表、导出 SVG 窗口。
需要源文件的元素编号、编辑、核验或交付版图时，请打开完整文件。
文件大小或修改时间变化会要求重新扫描。操作过程中请使用不再修改的本地副本。

保留数据的预算为 512 MiB，索引和缓冲区另占内存。gzip 解压后仍限 512 MiB。
1 GiB 测试及限制见 `性能记录 <https://github.com/zwh42/layouttk/blob/v0.13.0/desktop/benchmark.md>`_。

一张 SVG 保留框内所有可见层
--------------------------------

打开光子版图示例，在图层搜索框输入 ``1/0 1/10 1/99``，按回车或点 **仅显示**。也可加载 :download:`ports.lyp <../downloads/splitter/ports.lyp>`。
输入层号 ``1`` 可选这一层的所有数据类型，输入名称可查找匹配的图层。可用空格或逗号分隔多个条件。
输入时只筛选列表，**隐藏** 关闭匹配项。清除搜索会保留当前可见层。导图前请确认可见层，部分条件可能没有匹配。

放大到分光器，选 **框选 SVG** 或按 ⌘3、Ctrl+3。沿任一对角线拖动，核对尺寸，松开鼠标后选择新文件。
按 Esc 取消。各层共用一个坐标系，在支持分层的 SVG 编辑器里可分别开关。

.. image:: ../images/svg-clip-desktop-zh.png
   :alt: 在 SiEPIC 分光器上框选 55 乘 30 微米的三层局部图
   :width: 100%

**用坐标复现同一个窗口。** 按 ⌘J 或 Ctrl+J 打开 **按坐标定位或导出 SVG**。
默认填入当前单元最近一次框选的窗口，首次使用时是当前可见范围。
在分光器样例里输入 ``53000,121000,108000,151000``，依次为左下角、右上角的整数 DBU 坐标。
也可直接粘贴 CLI 的 ``--window=…`` 参数或 SVG 中 ``data-window-dbu`` 的四个空格分隔数值。
选 **缩放到选区** 查看周边，选 **导出 SVG** 则使用精确边界。复现时要核对源文件、单元、图层、标签和背景。

:download:`多层 SVG <../downloads/splitter/splitter.svg>` ·
:download:`预期报告 <../downloads/splitter/review.json>` ·
:download:`SiEPIC 许可 <../downloads/splitter/SiEPIC-MIT.txt>`

关闭标签后才会省略文字。重叠标签可能保存在隐藏组内，对外分享前请确认名称是否敏感。
放进幻灯片时可选透明背景。导出遇到密集图形超限时请缩小选框或减少图层。
需要精确重现选框时，请参见 :doc:`layout-exchange`。

选中多边形按 Q 改点
------------------------

在启动页选择 **反相器**，也可以从示例菜单打开。
打开后，程序预选 65/20 上第 13 号记录。其他文件可用选择工具点选轮廓或内部。
按空格轮换重叠图形。若看到阵列概览框，先放大。

.. image:: ../images/polygon-selected-zh.png
   :alt: 重叠的 SKY130 图层上以白色边框和角点标出选中的有源区
   :width: 100%

按 **Q** 或点 **编辑顶点**。点击预览中的第 3 个点，将 X 从 1010 改为 1020 DBU，再点应用。
也可以用行内按钮增删顶点。表内为所属单元局部坐标，网格支持时可切换为 µm 精确输入。
离网格输入需修正。共享的多边形可指定修改范围，详见下方的分光器示例。

.. image:: ../images/polygon-editor-zh.png
   :alt: 65/20 上第 3 个顶点高亮，坐标已改为 1020、2485 DBU
   :width: 90%

* 按 **P**，填写图层和数据类型，再依次点击各个顶点。按住 Shift 约束水平或竖直方向。
  Backspace 撤掉最后一点。点击起点、双击或按回车闭合，Esc 取消。
* **Delete** 删除选中图形及属性。⌘/Ctrl+Z 撤销，⌘/Ctrl+Shift+Z 重做。
  ⌘/Ctrl+S **另存新版图副本**。保存前选中文字可修改副本中的字符串。
  版图副本包括所有单元和图层，隐藏层也会写出。
* Windows 和 Linux 按 Ctrl+N 会创建 1 nm/DBU 的空白 TOP 单元。
  macOS 按 ⌘N 开启独立设计工程，保存与导出方法见下文。

只改两个分光器中的一个
----------------------------

#. 打开 SiEPIC 干涉仪，停留在顶层。在图层栏输入 ``68/0`` 并按回车。
   放大到以 (87.4, 132) µm 为中心的矩形。选中它，按 **Q**。
#. 核对标题为 ``ebeam_y_1550`` 的第 5 号记录。保留 **仅此处**，
   将第 3 点的 Y 从 3500 改为 3600 DBU。表格里的坐标相对于原始单元，画布上是放置后的坐标。
#. 点击应用。此处的定义变为 ``ebeam_y_1550_U1``，另一个分光器沿用原单元。
   撤销可以恢复原阵列，重做后另存 OASIS。按 Delete 也可以只删选中位置的图形。

.. image:: ../images/instance-editor-zh.png
   :alt: 仅此处已选中，第三点的 Y 已改为 3600 DBU
   :width: 90%

**所有实例** 会修改共享定义，视野外或隐藏的实例同样受影响。
如果只看到全局确认框，请取消并从实际顶层重新点选，先放大到真实轮廓。
添加多边形始终针对当前单元定义。分离实例可能改变单元名称、记录序号和层级。
请在交付前复核依赖该层级的脚本和标记。

:download:`编辑请求 <../downloads/instance/edit.json>` ·
:download:`改后的局部图 <../downloads/instance/placement.svg>` ·
:download:`核验记录 <../downloads/instance/review.json>` ·
:download:`许可 <../downloads/instance/SiEPIC-MIT.txt>`

用 KLayout 核对改动
-----------------------

在 macOS 的选项菜单、Windows 检查栏或 Linux 操作菜单中选择 **加载标记**，EL8 用工具栏 Markers。
载入下面的差异报告。红色边框标出所属单元中的位置。框选前请核对图层可见性、版图版本和网格。
无法定位的条目单独计数。

.. image:: ../images/marker-review-zh.png
   :alt: 回到反相器源单元，红框标出 KLayout 找到的差异范围
   :width: 100%

:download:`改动前 <../downloads/vertex/before.svg>` ·
:download:`改动后 <../downloads/vertex/after.svg>` ·
:download:`KLayout 报告 <../downloads/vertex/change.lyrdb>` ·
:download:`核验记录 <../downloads/vertex/review.json>` ·
:download:`修改说明 <../downloads/vertex/CHANGES.txt>` ·
:download:`SKY130 许可 <../downloads/vertex/SKY130-Apache-2.0.txt>`

本例修改公开标准单元仅用于演示。请将结果与 PDK 和生产用库分开。

安装 layouttk 0.13.0
------------------------

选择对应系统的安装包，下载后核对 SHA-256。安装包没有发行者签名或 Apple 公证。
解压使用时请保留应用和随附的引擎。

* **macOS 15+ · Apple silicon / Intel** · `DMG <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-macos-universal.dmg>`_ · `PKG <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-macos-universal.pkg>`_ · `ZIP <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-macos-universal.zip>`_
* **Windows x64** · `安装程序 <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-windows-x64-setup.exe>`_ · `便携 ZIP <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-windows-x64.zip>`_
* **Ubuntu 24.04 · GTK 4** · `DEB x86_64 <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop_0.13.0-1_amd64.deb>`_ · `DEB ARM64 <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop_0.13.0-1_arm64.deb>`_ · `tar.gz x86_64 <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-linux-x86_64.tar.gz>`_ · `tar.gz ARM64 <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-linux-aarch64.tar.gz>`_
* **Enterprise Linux 8 · GTK 3** · `RPM x86_64 <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-0.13.0-1.el8.x86_64.rpm>`_ · `tar.gz EL8 <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-linux-el8-x86_64.tar.gz>`_
* `完整离线包 <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-0.13.0-offline.zip>`_ · `SHA256SUMS <https://github.com/zwh42/layouttk/releases/download/v0.13.0/SHA256SUMS>`_

macOS 可以把 DMG 中的应用拖到“应用程序”，也可以使用 PKG。
Windows 安装程序仅安装到当前用户。便携 ZIP 已包含 .NET 运行时，解压后启动 ``Layouttk.exe``。
Linux 使用实际包名执行 ``sudo apt install ./FILE.deb`` 或 ``sudo dnf install ./FILE.rpm``，
安装后运行 ``layouttk-viewer``。用 tar 压缩包时请先装好下文的 GTK 依赖。

从源码构建及操作方法
----------------------

从当前源码根目录使用 Rust 1.95 或更高版本运行对应系统的命令。已下载桌面版的用户可跳过编译步骤。

**macOS 15 及以上** 使用 Swift 6、SwiftUI、AppKit 和 Core Graphics。
安装含 Swift 6 的 Xcode 或命令行开发工具后运行以下命令。脚本为本机架构构建应用并做本地临时签名。

.. code-block:: sh

   bash desktop/macos/build.sh
   bash desktop/macos/test.sh
   bash desktop/macos/test-canvas.sh
   open target/desktop/layouttk.app

**从空白版图开始（macOS）**

以下步骤适用于 macOS 的独立设计工程。

#. 在启动页点「新建版图」或按 ⌘N。填写顶层单元、DBU（nm）和初始图层，例如 TOP、0.5 和 ``1/0 7/2``。每个 DBU 的物理长度在创建时设定。坐标和尺寸须为 DBU 的整数倍，吸附步长可另调。旧工程默认 1 nm。
#. 按 B 拖出矩形或依次点击两个对角，按住 Shift 可画正方形。要精确放置，可在右栏输入左下角坐标、宽高，点「添加矩形」或「应用」。按 P 逐点绘制多边形，点回起点或按回车闭合。
#. 按 ⇧P 画路径，以 nm 输入线宽（须为 DBU 的偶数倍），逐点点击后按回车完成。路径两端齐平。按 T 输入文本并点击放置。椭圆工具按住 Shift 可画圆，导出为最多 96 个顶点的多边形。
#. 按 S 选中图形，点「转为单元」。按 I 可在顶层多次放置该子单元。切换「编辑单元」可修改共享的子单元定义，所有引用同步变化。当前支持一层子单元。
#. ⌘S 保存可继续编辑的 ``.ltkdesign`` 工程，⌘O 重新打开。右上角「导出」写出 GDSII 或 OASIS，包括隐藏层上的图形。空层保存在工程中。请先完成当前绘制，尺标和未完成的顶点不会写入文件。

**选择、顶点与测量**

* 按 S，从空白处拖框完全包住要选的可见图形。拖动选中对象一起移动，⌘B 创建副本，Delete 删除。空格切换重叠对象。右键点图层可删除该层及所有单元中该层的图形。删除最后一层后自动提供一个空层。⌘Z 可撤销。
* 按 Q 逐个编辑选中对象。可切换 nm 和整数 DBU 坐标。多边形与路径用每行的加减按钮增删点。矩形默认编辑对角点，转为多边形后可增删点。画布实时预览，按「应用」一次提交全部修改，取消则还原。E 可直接拖动顶点。
* 按 R，点击两点或拖动测量。右栏可分别开关边缘与顶点吸附、网格吸附。绿色标记表示捕获几何。自由模式不限方向，HV 限水平或垂直，HVD 还允许 45° 对角线。临时按 Shift 用 HV、Control 用 HVD、同时按两者解除方向限制。⌘K 清除标尺。

画布获得焦点时，F3 打开工具选项。
G 和 ⇧G 调细或调粗吸附间距，F2 显示全图，⇧F2 显示选中对象。Esc 取消，Delete 删除，⌘B 创建副本，⌘Z 撤销，⌘Y 重做。
绘图模式键参考 `KLayout 社区键位表 <https://www.klayout.de/forum/uploads/editor/if/fm8o8g0y0apb.pdf>`_，不会读取个人键位配置。

**审阅已有版图** 在启动页打开随附的 SiEPIC 干涉仪示例，或按 ⌘O 打开 GDSII 或 OASIS。也可把文件拖到审图窗口。
左栏搜索单元，右键点图层可单独显示。拖动平移，滚轮或捏合缩放，⌘0 显示整个单元。
⌘1 点选图形，⌥⌘I 开关检查器。⌘2 后拖动或点两次测量，按住 Shift 沿水平或垂直方向量测。
画布获得焦点时可用方向键平移、回车选取中心点。Esc 清除选择，⇧⌘D 比较另一份文件。

在 ``.ltkdesign`` 工程中，先结束当前图形并设好可见层，再从导出工具或用 Cmd+3 拖框。
Cmd+J 可输入精确 DBU 范围。矢量图保留当前单元、下级放置和工程配色。
导出过程使用私有临时 OASIS 快照，结束后清理。另存 GDSII 或 OASIS 时仍包含隐藏层。

**Windows x64** 使用 WPF 与系统 Fluent 控件。安装 .NET 10 SDK、Rust MSVC 工具链和
Visual Studio C++ 构建工具，在 PowerShell 中运行。保留 ``target/windows`` 整个目录，
以后直接启动 ``Layouttk.exe``。

.. code-block:: powershell

   .\desktop\windows\build.ps1 -Run -Path tests\fixtures\public_layouts\openebl-mzi.oas

用 Ctrl+O 打开文件，滚轮缩放，在画布上按 F 显示整个单元，按 M 后点两个位置测量。
点 **比较** 核对两份版图。选择 GDSII 或 OASIS 后，点 **检查** 预检整个文件。

.. figure:: ../images/desktop-windows-vertices-zh.png
   :alt: Windows 顶点编辑器左侧为坐标，右侧为编号预览，下方可选修改范围
   :width: 90%

   Windows · 双击 X 或 Y 修改坐标。选 **仅此处** 会分离当前实例。
   选 **所有实例** 则修改共享单元。

**Linux** 使用系统 Python 3.11+、GTK 4.10+、PyGObject 和 Cairo。无需安装 layouttk wheel。
以 Ubuntu 24.04 为例。

.. code-block:: sh

   sudo apt-get install python3-gi python3-gi-cairo python3-cairo gir1.2-gtk-4.0
   cargo build --release --locked --manifest-path desktop/engine/Cargo.toml
   desktop/linux/layouttk-viewer tests/fixtures/public_layouts/openebl-mzi.oas

如果中文显示为方框，可运行 ``sudo apt install fonts-noto-cjk``，然后重新打开应用。
侧栏、缩放和适合窗口按钮使用文字，在没有 SVG 图标包的精简系统上也能操作。

在 Linux 上运行 ``bash desktop/linux/build.sh`` 可为本机架构打包。脚本会输出压缩包的路径。

用 Ctrl+O 打开文件，Ctrl+F 搜索单元，Ctrl+0 显示整个单元，Ctrl+M 切换标尺，
Ctrl+Shift+O 比较另一份文件。从 **更多** 菜单进行格式预检。

.. figure:: ../images/desktop-gtk-zh.png
   :alt: Ubuntu 中文界面左侧显示一个反相器单元和图层列表
   :width: 100%

   Ubuntu · 打开反相器示例时，程序会选中 65/20 上的一个多边形。
   点 **编辑顶点 (Q)** 查看四个角的坐标。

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

比较使用打开时的文件快照，包含所选单元、其依赖及隐藏层。对方文件优先选择同名单元，
否则使用唯一顶层。物理网格必须兼容。几何差异位置使用所选根的坐标，文字差异使用定义单元的坐标。
最多返回 128 个位置，属性等差异可能没有位置。请以两项比较结果和报告为准。

大文件边界
----------

引擎打开文件后保存完整模型和空间索引，平移时只查询视窗。每份输入上限 512 MiB，
另有 OASIS 解码预算。两者均不代表进程内存上限。单帧最多显示 25,000 项和 500,000 个顶点。
虚线框表示密集阵列的概览，标签可能缩短或避让。若有显示不完整的提示，请放大或筛层。
比较直接使用底层模型，每侧展开上限 250,000 项，轮廓顶点预算为每侧 1,000,000。
超限会报告错误。更大的输入可先用 :doc:`command-line` 中的 ``clip`` 或 ``extract`` 缩小范围。

Enterprise Linux 8
---------------------------

另有独立压缩包 `EL8 x86_64 <https://github.com/zwh42/layouttk/releases/download/v0.13.0/layouttk-desktop-linux-el8-x86_64.tar.gz>`_，
内含静态 musl 引擎。运行 ``sudo dnf install python3 python3-gobject python3-cairo gtk3 librsvg2``，
完整解压后在包目录内运行 ``./layouttk-viewer examples/sky130-inv.gds``。
支持选择单元、分层、平移、缩放、适配、预检和比较报告。GTK 3 版也可拾取、用 Q 改点、定位标记和框选 SVG。标尺和交互差异跳转请用 GTK 4 版。
EL8 界面可使用系统 Python 3.6，Python 库仍要求 3.11 以上。
参见 `构建方法 <https://github.com/zwh42/layouttk/blob/main/desktop/linux/README.md>`_。

检查存储记录
-------------------------

在桌面应用中用「检查存储记录」扫描全部单元。「预演修复」对应 ``layouttk repair mask.oas --simplify --deduplicate``，「预演优化」对应 ``layouttk optimize mask.oas``。两项预演均保留当前打开的版图快照。

macOS 使用「版图诊断」，Windows 在下拉框中选择操作后点击“检查”，GTK 4 使用“更多”菜单，EL8 使用“版图维护”菜单。报告最多列出 100 个示例，记录索引从 0 开始。
