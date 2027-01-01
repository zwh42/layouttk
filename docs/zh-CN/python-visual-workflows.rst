Python 真实版图示例
========================

用这些案例对照每个 Python 操作读入、处理和写出的内容。输入来自公开的 ASAP7、SKY130、IHP SG13G2、Caravel 和 SiEPIC openEBL 项目。输出先通过读回校验，再用 KLayout 直接导出视口截图，或用 Chrome 截取 layouttk 生成的离线查看器。成对的 KLayout 截图使用相同坐标和比例。

在仓库根目录使用 Python 3.11 或更高版本运行下列命令，安装图像依赖并运行全部案例。

.. code-block:: sh

   python -m pip install --find-links https://github.com/zwh42/layouttk/releases/expanded_assets/v0.12.0 "layouttk[image]==0.12.0" klayout==0.30.14
   python examples/public_layouts/python_visual_workflows.py all work/python-layouts

将 ``all`` 换成各节所示的案例名，可以单独执行。每个案例在各自的输出目录写出版图及 ``report.json``。需要体验 CPU PyTorch 时，安装 ``torch`` 可选依赖，并在运行 ``arrays`` 或 ``all`` 时加上 ``--torch``。

:download:`下载示例脚本 <../../examples/public_layouts/python_visual_workflows.py>` · `输入文件与许可 <https://github.com/zwh42/layouttk/tree/main/tests/fixtures/public_layouts>`_

.. contents:: 案例
   :local:
   :depth: 1

.. _python-visual-cells:

读取 ASAP7 图层并放置单元阵列
------------------------------------------------

**入口** ``Layout``, ``LayerSet``, ``Cell.add_reference()``, ``hierarchy`` · **案例名** ``cells``

从 ASAP7 7.5 轨反相器读取 ``10/0`` 层，在父单元中加入一个规则阵列。DBU 为 0.25 nm，728 DBU（182 nm）的步距包含 20 nm 间距。KLayout 读出一个包含四次放置的阵列，并用几何异或验证分层结果。

.. code-block:: python

   layout = Layout.read(source, top=ASAP7_CELL, layers=LayerSet(metal))
   top = layout.add_cell("INV_ROW")
   top.add_reference(ASAP7_CELL, columns=4, column_step=(pitch, 0))

.. container:: layout-gallery

   .. figure:: ../images/python-workflows/cells-before.png
      :alt: KLayout 视口中单个 ASAP7 反相器的 10/0 层

      原始反相器位于左侧，显示 ``10/0`` 层。

   .. figure:: ../images/python-workflows/cells-after.png
      :alt: KLayout 在相同视野中显示四个 ASAP7 反相器实例

      同一视野，加入一个四列引用阵列。

.. _python-visual-polygons:

用 PolygonSet 和 Region 外扩 SKY130 图层
------------------------------------------------

**入口** ``Polygon``, ``PolygonSet.from_layout()``, ``offset()``, ``Cell.region()``, ``Region`` · **案例名** ``polygons``

SKY130 高密度反相器的 ``67/20`` 层有六个直接存储的多边形。草图外扩先在层内合并，再外扩 100 DBU（100 nm）。减去原始材料后，得到面积为 1,686,600 平方 DBU 的增量区域。KLayout 用自己的尺寸偏置结果做对照。

.. code-block:: python

   original = cell.region(metal)
   expanded = PolygonSet.from_layout(layout, cell.name).offset(100, join_first=True)
   for polygon in expanded:
       polygon.layer = added
   expanded.add_to(layout, cell.name)
   added_material = cell.region(added) - original

.. container:: layout-gallery

   .. figure:: ../images/python-workflows/polygons-before.png
      :alt: KLayout 中青色显示的原始 SKY130 67/20 层

      原始 ``67/20`` 层材料。

   .. figure:: ../images/python-workflows/polygons-after.png
      :alt: KLayout 显示青色原图形与橙色 100 纳米外扩带

      橙色的 ``900/0`` 层显示新增材料，青色仍为原图形。

.. _python-visual-windows:

查询、裁剪并比较 Caravel 局部窗口
------------------------------------------------

**入口** ``analysis.query_window()``, ``clip_windows()``, ``compare_layouts()``, ``hierarchy.remove_elements()`` · **案例名** ``windows``

在 Caravel 用户项目外壳的 ``71/20`` 层选取 150 × 150 µm 窗口。查询返回 13 个与窗口相交的完整轮廓，裁剪沿边界截断材料，仍得到 13 个轮廓。两份结果的几何异或非空。KLayout 对源图层与同一个矩形独立求交。

.. code-block:: python

   hits = analysis.query_window(original, name, window, layers=[metal])
   (clips,) = analysis.clip_windows(original, name, [window], layers=[metal])
   comparison = analysis.compare_layouts(Layout.read(query_path), Layout.read(clip_path), layers=[metal])

.. container:: layout-gallery

   .. figure:: ../images/python-workflows/windows-before.png
      :alt: KLayout 中 Caravel 导线延伸到橙色查询窗口之外

      查询结果保留伸出橙色窗口的完整图形。

   .. figure:: ../images/python-workflows/windows-after.png
      :alt: KLayout 中 Caravel 导线在橙色窗口边缘截断

      裁剪后的材料。橙色框是放在 ``900/0`` 的辅助边界。

.. _python-visual-paths-text:

在 SiEPIC 光端口旁添加路径与文字
------------------------------------------------

**入口** ``FlexPath``, ``quadratic()``, ``Layout.add_text()``, ``add_polygon_text()``, ``hierarchy.labels()`` · **案例名** ``paths-text``

从 SiEPIC openEBL 马赫–曾德尔干涉仪读取 ``opt1``，其坐标为 (60,000, 205,000) DBU。在 ``900/0`` 上画带二次曲线的审阅引线，在 ``901/0`` 上写入可印刷的多边形字形。另写入 ``REVIEW_NOTE`` 文件文本并读回验证。引线与字形用于审阅，KLayout 验证原波导 ``1/0`` 层的几何异或为空。

.. code-block:: python

   label = next(e for e in hierarchy.labels(layout, MZI_CELL, layer=ports) if e["text"] == "opt1")
   x, y = label["origin"]
   route = FlexPath([(x, y), (x + 46_000, y + 27_000)], 1_800, layer=guide.number)
   route.quadratic([(x + 66_000, y + 28_000), (x + 83_000, y + 47_000)])
   route.add_to(layout, MZI_CELL)
   layout.add_text(MZI_CELL, ports, position, "REVIEW_NOTE")
   add_polygon_text(layout, MZI_CELL, captions, "PORT REVIEW", 8_000, position)

.. container:: layout-gallery

   .. figure:: ../images/python-workflows/paths-text-before.png
      :alt: KLayout 视口中 SiEPIC 原版图的 opt1 端口附近

      光端口附近的原波导层。

   .. figure:: ../images/python-workflows/paths-text-after.png
      :alt: KLayout 显示青色波导和叠加的橙色曲线路径、白色多边形文字

      原版图上叠加橙色审阅引线及白色多边形文本。

.. _python-visual-arrays:

用 NumPy 或 PyTorch 编辑 IHP SG13G2 图层
------------------------------------------------

**入口** ``PolygonBatch.from_layout()``, ``to_numpy()``, ``to_torch()``, ``add_to()`` · **案例名** ``arrays``

从 SG13G2 反相器的 ``8/0`` 层导出四个局部多边形。``int64`` 顶点数组的形状为 ``(24, 2)``，``indptr`` 的形状为 ``(5,)``。X 坐标加 2,300 DBU，再插入 ``900/0`` 层。``to_numpy(copy=True)`` 返回独立副本，可选的 CPU Tensor 通过 ``copy=False`` 共享编辑缓冲区。KLayout 核对移动量和原图层。

.. code-block:: python

   vertices, indptr = batch.to_numpy(copy=True)
   moved = PolygonBatch.from_numpy(vertices, indptr, copy=False)
   if torch:
       xy, _ = moved.to_torch(copy=False)
       xy[:, 0].add_(2_300)
   else:
       vertices[:, 0] += 2_300
   moved.add_to(layout, IHP_CELL, translated)

.. figure:: ../images/python-workflows/arrays-after.png
   :alt: KLayout 同时显示青色 SG13G2 原金属与右侧橙色平移副本

   左侧青色为 ``8/0`` 层，右侧橙色为平移 2.3 µm 后的 ``900/0`` 层。

.. _python-visual-raster:

将 openEBL 波导栅格化并从掩膜重建
------------------------------------------------

**入口** ``raster.to_mask()``, ``write_png()``, ``add_mask()`` · **案例名** ``raster``

对 SiEPIC openEBL ``1/0`` 层按 500 nm 像素采样。完整掩膜为 820 行、1,210 列，有 47,161 个填充像素。窗口采样与整图切片逐像素相等。将像素写成 OASIS 多边形再采样，结果在同一像素网格上逐像素相等。截图放大了波导弯曲段，可见像素台阶。

.. code-block:: python

   mask = raster.to_mask(layout, MZI_CELL, core, full, pixel_size=500)
   raster.write_png(layout, MZI_CELL, core, full, output / "mzi-mask.png", pixel_size=500)
   raster.add_mask(rebuilt, "PIXELS", core, mask, pixel_size=500)

.. container:: layout-gallery

   .. figure:: ../images/python-workflows/raster-before.png
      :alt: KLayout 视口显示原始 SiEPIC 波导的平滑弯曲

      原始矢量波导的弯曲段。

   .. figure:: ../images/python-workflows/raster-after.png
      :alt: KLayout 在相同视野显示栅格往返后用台阶表示的波导弯曲

      相同视野下，从 500 nm 像素网格重建的 OASIS。

:download:`下载完整的栅格掩膜 PNG <../images/openebl-mzi-1-0.png>`

.. _python-visual-templates:

用真实 SKY130 图形填充圆形模板
------------------------------------------------

**入口** ``templates.add_wafer_grid()``, ``alignment_mark()``, ``shapes.arc()`` · **案例名** ``templates``

提取 SKY130 反相器的 ``68/20`` 层作为排布单元。圆形模板半径为 9 µm，边缘留白 0.5 µm。结果用三行紧凑阵列存储 23 个反相器。蓝环显示外边界，橙色十字是对准标记。KLayout 核对每次放置的包围盒四角是否都在有效半径内。

.. code-block:: python

   n = templates.add_wafer_grid(wafer, SKY130_CELL, (0, 0), 9_000,
                                gap=(450, 550), edge_clearance=500)
   wafer.add_region(shapes.arc((0, 0), 9_000, width=120, tolerance=12), layer=outline)
   marks.add_region(templates.alignment_mark((1_200, 1_200), width=240), layer=mark)

.. figure:: ../images/python-workflows/templates-after.png
   :alt: KLayout 显示蓝色圆形边界、23 个 SKY130 实例及橙色对准十字

   以真实 ``68/20`` 层图形为排布单元的圆形模板。

.. _python-visual-gds-metadata:

保留 GDSII 原始单元字节并添加 SKY130 属性
------------------------------------------------

**入口** ``Property.gds()``, ``Cell.set_properties()``, ``gds_tools``, ``GdsWriter`` · **案例名** ``gds-metadata``

使用相同精度复制 SKY130 GDSII 中的单元结构字节，忽略时间戳的摘要一致。在另一份输出的第 27 号存储多边形上写入 GDS 属性 ``42=REVIEW``。KLayout 读回属性，并确认 ``67/20`` 层几何异或为空。截图展示可见几何，属性和摘要结果见 ``report.json``。

.. code-block:: python

   unit, dbu = gds_tools.get_gds_units(SKY130)
   raw = gds_tools.get_binary_cells(SKY130)
   with gds_tools.GdsWriter(raw_copy, name=layout.name, unit=unit, precision=dbu) as writer:
       writer.write_binary_cells(raw.values())
   review = Property.gds(42, b"REVIEW")
   cell.set_properties([*cell.get_properties(element=element), review], element=element)

.. figure:: ../images/python-workflows/gds-metadata-after.png
   :alt: KLayout 显示添加 42 号属性后重新打开的真实 SKY130 GDSII 单元

   写入元素属性后，用 KLayout 打开的 SKY130 GDSII 文件。

.. _python-visual-viewer:

用离线查看器检查 SiEPIC 单元层级
------------------------------------------------

**入口** ``write_viewer()``, ``write_svg()``, ``svg_fragment()`` · **案例名** ``viewer``

打开输出的 ``viewer.html``。右上角可切换简体中文和英文。在“层级”中选择“全部”或“0”。可分别打开波导 ``1/0`` 层和端口 ``1/10`` 层。完整深度显示 SiEPIC 波导与端口文字，深度 0 显示顶层引用轮廓。脚本还写出独立 SVG 和一个存储引用的 SVG 分组。

按 **R** 拖动框住分光器。复制向外取整后的 DBU 坐标，粘贴到桌面端。显示全部层级且至少勾选一层后，点“复制 MCP 参数”可得到 ``layout_svg`` 的选区参数。原文件路径需另行指定。页面完全离线运行，隐藏的数据仍保留在 HTML 中。

显示远离原点的小单元时，浏览器先按局部坐标绘制。复制选区时，查看器会加回原点偏移。
把坐标传给其他程序时请保留整数 DBU。若局部范围过大，超出浏览器可精确表示的整数范围，
请直接在桌面端或命令行输入坐标。

.. code-block:: python

   write_viewer(layout, output / "viewer.html", cell=MZI_CELL, colors=colors, label_size=4200)
   write_viewer(layout, output / "depth-zero.html", cell=MZI_CELL, depth=0,
                colors=colors, label_size=4200)
   write_svg(layout, output / "mzi.svg", cell=MZI_CELL, label_size=4200, scaling=0.001)
   fragment = svg_fragment(layout, MZI_CELL, element=0, id_prefix="mzi-reference")

.. container:: layout-gallery

   .. figure:: ../images/python-workflows/viewer-full-zh-CN.png
      :alt: Chrome 中的 layouttk 离线查看器以完整层级显示 SiEPIC 波导及端口

      Chrome 打开脚本生成的完整层级查看器。

   .. figure:: ../images/python-workflows/viewer-depth-zero-zh-CN.png
      :alt: Chrome 中的 layouttk 离线查看器在深度 0 以虚线显示引用轮廓

      另一份 HTML 输出以深度 0 显示同一版图的引用轮廓。
