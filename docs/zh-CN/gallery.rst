GDSII 与 OASIS 版图示例集
================================================

从公开 CMOS、BiCMOS 或硅光版图开始。每个案例链接到可运行的命令或 Python 脚本，并给出读回时应核对的结果。
输入文件、固定的上游版本和许可见 `公开版图数据 <https://github.com/zwh42/layouttk/tree/main/tests/fixtures/public_layouts>`_

按模块查看 Python 操作与运行截图，请打开 :doc:`Python 真实版图示例 <python-visual-workflows>`。

.. container:: layout-gallery

   .. container:: layout-gallery-card

      .. image:: ../images/sky130-inverter-layer-extraction.png
         :alt: SKY130 高密度反相器版图，青色标出待提取的 68/20 金属层

      .. rubric:: SKY130 反相器图层提取

      从 Google/SkyWater 高密度反相器的 GDSII 提取 ``68/20`` 层并写成 OASIS。用 KLayout 验证边界尺寸为 1.38 × 3.20 µm。

      :ref:`运行 SKY130 图层提取 <gallery-layer-and-window-examples>`

   .. container:: layout-gallery-card

      .. image:: ../images/siepic-openebl-mzi-delay-lines.png
         :alt: SiEPIC openEBL 马赫–曾德尔干涉仪的折返延迟线局部，来自 OASIS 的 1/0 层

      .. rubric:: SiEPIC openEBL 硅光版图

      栅格化 openEBL 提交的马赫–曾德尔干涉仪。预览放大了波导局部。``1/0`` 层完整渲染的尺寸为 1210 × 820 像素，像素大小为 500 nm。

      :ref:`从 OASIS 渲染 MZI 为 PNG <gallery-mzi-raster-example>`

   .. container:: layout-gallery-card

      .. image:: ../images/asap7-inverter-array-oasis.png
         :alt: 四个 ASAP7 预测工艺反相器在 OASIS 的 10/0 层排成一行

      .. rubric:: ASAP7 标准单元阵列

      把 ASU/Arm 预测工艺库中的四个反相器放入一个紧凑的 OASIS 阵列。核对 728 DBU 的节距和 0.25 nm 的 DBU。

      :ref:`生成 ASAP7 OASIS 阵列 <gallery-asap7-array-example>`

   .. container:: layout-gallery-card

      .. image:: ../images/caravel-sky130-corner-window.png
         :alt: Caravel SKY130 用户项目外壳的 150 微米方形角窗，显示裁剪后的 71/20 金属层

      .. rubric:: Caravel 芯片外壳裁窗

      从 SKY130 流片模板裁取 150 × 150 µm 窗口，验证结果在 ``71/20`` 层上有 13 个多边形。

      :ref:`裁剪 Caravel GDSII 角窗 <gallery-layer-and-window-examples>`

   .. container:: layout-gallery-card

      .. image:: ../images/ihp-sg13g2-inverter.png
         :alt: IHP SG13G2 SiGe BiCMOS 反相器版图，橙色标出待提取的 8/0 层

      .. rubric:: IHP SG13G2 反相器

      将开放 130 nm SiGe BiCMOS 反相器的 ``8/0`` 层导出到 OASIS。用 KLayout 对比导出文件和 GDSII 源中的放置几何。

      :ref:`运行 SG13G2 图层提取 <gallery-layer-and-window-examples>`

   .. container:: layout-gallery-card

      .. image:: ../images/gdstk-oasis-layer-to-gdsii.png
         :alt: gdstk 双层 OASIS 输入和筛层后的 GDSII 输出，保留 7/0 层矩形及其位置

      .. rubric:: 将 gdstk OASIS 转为 GDSII

      读取时选择一个图层，输出的 GDSII 保留子单元和放置位置。用 KLayout 做几何异或验证。

      :ref:`运行 gdstk 与 KLayout 文件交换 <gallery-gdstk-exchange-example>`

从 gdspy、gdstk 或 KLayout 迁移
--------------------------------------

* **gdspy**。对照 ``GdsLibrary``、``CellReference`` 和布尔运算在 layouttk
  中的对应入口。`gdspy API 功能对照 <https://github.com/zwh42/layouttk/blob/main/docs/gdspy-coverage.md>`_
* **gdstk**。换算用户单位与整数 DBU，检查 GDSII 和 OASIS 互转时的可表示性。
  :doc:`gdstk 坐标单位与文件转换 <interoperability>`
* **KLayout Python / Ruby**。将图层索引和递归图形遍历映射为 ``Layer``
  与 ``Cell.region()``，用 ``klayout.db.Region`` 验证。
  :doc:`KLayout 数据库 API 对照 <python-api>`
