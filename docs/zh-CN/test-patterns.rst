线宽与间距测试图形
==================

在 Python 3.11 或更高版本中运行 ``python -m pip install --find-links https://github.com/zwh42/layouttk/releases/expanded_assets/v0.12.0 "layouttk==0.12.0"``。
:download:`示例脚本 <../../examples/test_patterns/line_space.py>` 调用 ``layouttk.patterns.line_space_matrix()``。
在仓库根目录指定一个新输出目录运行以下示例。若单独下载了脚本，请将第一条命令中的路径换成本地脚本路径。

.. code-block:: sh

   python examples/test_patterns/line_space.py work/lines --variants
   layouttk verify work/lines/original.gds work/lines/original.oas --format json

脚本生成 GDSII 和 OASIS 两种格式的原件，在标准输出中报告 ``manifest.json`` 的路径。
清单记录原始设计。脚本拒绝使用已有目录，全部文件写入临时目录后再一起移到目标位置。
第二条命令使用单独安装的 CLI，预期比较结果为 ``equal``。

核对版图
--------

用桌面查看器或 KLayout 打开任一原件，选择 ``TOP``。网格为 1 nm。
``1/0`` 层有九组条纹，每组十条竖线。三列的线宽分别为 80、100、120 nm，
三行的相邻边间距分别为 100、150、200 nm。每条线长 10 µm，总面积为 90 µm²。
这些尺寸供回归测试使用，制造版图需另行核对所选工艺的规则。

* 中间组 ``W100_S150`` 的左边缘在 x = 10000，右边缘在 x = 12350 DBU。
  十条线和九个间隙合计 2350 nm。编号 TEXT 的锚点位于 ``10/0`` 层的 (10000, 32000)。
* 对准十字 ``ALIGN`` 位于 ``11/0`` 层，中心在 (0, −5000)。双层游标 ``VERNIER``
  的两排刻线分别位于 ``12/0`` 和 ``13/0``，组合中心在 (10000, −5000)，
  两排步距分别为 600 和 620 DBU。

``--variants`` 为每种格式额外生成两份带已知差异的副本。逐条运行以下命令，
预期均返回 ``different`` 并以 1 退出。比较范围要覆盖所有层，以免漏掉编号。

.. code-block:: sh

   layouttk verify work/lines/original.gds work/lines/text.gds --format json
   layouttk verify work/lines/original.oas work/lines/shift.oas --format json

第一份副本仅将中间组的编号改为 ``CHANGED``，``geometry_equal`` 为真，
``stored_equal`` 为假。第二份副本把中间组第三条线向右平移 1 DBU，两项都为假。
总面积保持不变，用独立工具对 ``1/0`` 层做 XOR 可见两条狭长区域，面积合计 20,000 DBU²。

自定义矩阵
----------

.. code-block:: python

   import json
   from layouttk import Layer, patterns

   layout, manifest = patterns.line_space_matrix(
       widths=[70, 90], gaps=[80, 100, 120], count=12, length=8_000,
       dbu_nm=0.5, line_layer=Layer(27, 3),
   )
   layout.write("custom.oas")
   print(json.dumps(manifest["groups"][0]))

所有长度和位置都是整数 DBU。上例的 70 DBU 对应 35 nm。
``widths`` 和 ``gaps`` 各自接收按放置顺序排列的正整数，同一组参数内不能重复。
每组条纹数 ``count`` 至少为 2，所有组的条纹总数受 ``limit=100_000`` 的默认上限约束。
组间步距默认自动计算，也可指定 ``pitch=(dx, dy)``。X 步距要大于最宽一组的跨度，
Y 步距要大于 ``length + 2000`` 以避开文字锚点。``line_layer``、``label_layer``、
``alignment_layer`` 以及 ``vernier_layers`` 中的两个层需要各不相同。

第二个返回值是可直接写成 JSON 的清单快照，格式版本为 1。
每组记录编号、单元名、条纹层、线宽、间隙、跨度以及顶层坐标中的原点和文字锚点。
后续修改版图不会更新这份快照。

`迁移测试 <https://github.com/zwh42/layouttk/blob/main/tests/test_patterns.py>`_
还将中间组放入旋转的 2 × 2 阵列。旋转 90° 后，gdspy 和 gdstk 的间距
(5000, 13000) 对应 layouttk 在父单元坐标中的步距向量 (0, 5000) 和 (−13000, 0)。
gdspy 和 layouttk 的引用旋转角以度表示，gdstk 使用弧度。
测试用 KLayout 核对放置几何与文字锚点，另见 :doc:`interoperability`。
