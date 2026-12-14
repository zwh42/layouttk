原生桌面审图
==============

桌面查看器能直接打开 GDSII 和 OASIS，浏览单元、量测、追溯实例并定位两个版本之间的差异。
桌面版无需启动浏览器、网络服务或 MCP。Python 包和 CLI 仍可在没有显示器的机器上运行。

.. image:: ../images/desktop-macos-zh.png
   :alt: 选中 SiEPIC 干涉仪波导后查看实例路径和坐标范围
   :width: 100%

下载 0.9.0 预览版
---------------------

桌面查看器与 Python 包、CLI 分开发行。在
`GitHub 发布页 <https://github.com/nanoOPC/layouttk/releases/tag/v0.9.0>`_
下载对应平台的压缩包，对照 ``SHA256SUMS`` 核验摘要后解压。
保留完整目录，以便查看器找到配套的 ``layouttk-engine``。

* `macOS arm64 ZIP <https://github.com/nanoOPC/layouttk/releases/download/v0.9.0/layouttk-desktop-macos-arm64.zip>`_。
  在装有 macOS 15 或更高版本的 Apple 芯片 Mac 上打开 ``layouttk.app``。预览版仅作本地临时签名，未经 Apple 公证。
* `Windows x64 ZIP <https://github.com/nanoOPC/layouttk/releases/download/v0.9.0/layouttk-desktop-windows-x64.zip>`_。
  在解压目录中运行 ``Layouttk.exe``。预览包未签名，已包含 .NET 运行时。
* `Linux x86_64 tar.gz <https://github.com/nanoOPC/layouttk/releases/download/v0.9.0/layouttk-desktop-linux-x86_64.tar.gz>`_。
  按下文安装 GTK 依赖，再到解压目录中运行 ``./layouttk-viewer``。压缩包已包含编译好的引擎。

从源码构建及操作方法
----------------------

如需自行构建，解压
`0.9.0 源码包 <https://github.com/nanoOPC/layouttk/archive/refs/tags/v0.9.0.tar.gz>`_，
在根目录使用 Rust 1.95 或更高版本运行对应系统的命令。已下载桌面版的用户可跳过编译步骤。

**macOS 15 及以上** 使用 Swift 6、SwiftUI、AppKit 和 Core Graphics。
安装含 Swift 6 的 Xcode 或命令行开发工具后运行以下命令。脚本为本机架构构建应用并做本地临时签名。

.. code-block:: sh

   bash desktop/macos/build.sh
   bash desktop/macos/test.sh
   open target/desktop/layouttk.app

**从空白版图开始（macOS）**

可直接使用上面的 macOS 发布包，也可从 0.9.0 源码构建。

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

Enterprise Linux 8 预览
---------------------------

0.9.0 提供独立压缩包 `EL8 x86_64 <https://github.com/nanoOPC/layouttk/releases/download/v0.9.0/layouttk-desktop-linux-el8-x86_64.tar.gz>`_，
内含静态 musl 引擎。运行 ``sudo dnf install python3 python3-gobject python3-cairo gtk3``，
完整解压后在包目录内运行 ``./layouttk-viewer examples/sky130-inv.gds``。
支持选择单元、分层、平移、缩放、适配、预检和比较报告。拾取、标尺和交互差异跳转请用新版客户端。
EL8 界面可使用系统 Python 3.6，Python 库仍要求 3.11 以上。
参见 `构建方法 <https://github.com/nanoOPC/layouttk/blob/main/desktop/linux/README.md>`_。

检查存储记录
-------------------------

在桌面应用中用「检查存储记录」扫描全部单元。「预演修复」对应 ``layouttk repair mask.oas --simplify --deduplicate``，「预演优化」对应 ``layouttk optimize mask.oas``。两项预演均保留当前打开的版图快照。

macOS 使用「版图诊断」，Windows 在下拉框中选择操作后点击 Check，Linux 使用版图操作菜单，EL8 使用工具栏。报告最多列出 100 个示例，记录索引从 0 开始。
