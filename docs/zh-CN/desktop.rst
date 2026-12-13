原生桌面审图与编辑
==================

0.6.0 只读查看器能直接打开 GDSII 和 OASIS，浏览单元、量测、追溯实例并定位两个版本之间的差异。
桌面版无需启动浏览器、网络服务或 MCP。Python 包和 CLI 仍可在没有显示器的机器上运行。

桌面编辑需要从 ``codex/desktop-editing`` 分支构建。下方 0.6.0 下载包仅支持审图。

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

如需编辑，请切换到 ``codex/desktop-editing`` 分支，从同一份源码构建客户端和配套引擎。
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

切换画布外观（仅限源码构建）
------------------------------

在 macOS 的“显示”菜单、Windows 检查器的 **Canvas** 下拉框或 Linux 标题栏菜单的
**Canvas Appearance** 中选择跟随系统、浅色或深色。图层色块、标尺和差异轮廓会同步换色。
切换时保留当前视窗、显隐设置和选择。图层编号、版图数据和导出文件不受影响。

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

编辑工作副本（仅限源码构建）
------------------------------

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
不支持移动当前单元直接存储的图形、阵列引用、单个阵列成员或预览外框。

**修改会影响哪些标签？** 修改对象是定义单元中的一条 TEXT 记录。
它的所有放置和重复都会一起变化，其他同名标签保持原样。
文字限 ASCII，不能包含 NUL。锚点、样式、重复和属性保持不变。

**另存（Save As）** 将包含隐藏层的完整工作副本写入已有目录下的新文件，例如 ``moved.oas``。
扩展名决定输出格式，可选 GDSII（``.gds``、``.gdsii``、``.gds2``）或 OASIS（``.oas``、``.oasis``）。
建议先预检目标格式。每次另存都需选用新文件名，不能覆盖原件或任何已有文件。
另存后仍在原文档中继续编辑，历史记录保留。编辑或另存失败后，之前的工作副本和历史记录仍然可用。

撤销与重做共用历史记录，最多保留 100 次编辑，新旧标签文字合计不超过 8 MiB。
超限时先移除最早的记录。撤销后再编辑会清空重做记录。

大文件边界
----------

引擎打开文件后保存完整模型和空间索引，平移时只查询视窗。每份输入和另存的文件上限均为 512 MiB，
另有 OASIS 解码预算。两者均不代表进程内存上限。编辑、撤销和重做会暂时保留两份模型及各自的索引。
单帧最多显示 25,000 项和 500,000 个顶点。
虚线框表示密集阵列的概览，标签可能缩短或避让。若有显示不完整的提示，请放大或筛层。
比较直接使用底层模型，每侧展开上限 250,000 项，轮廓顶点预算为每侧 1,000,000。
超限会报告错误。更大的输入可先用 :doc:`command-line` 中的 ``clip`` 或 ``extract`` 缩小范围。
