按端口连接硅光器件
====================

在 Python 3.11 或更高版本中运行 ``python -m pip install "layouttk==0.6.0"``。示例按
`SiEPIC 的 PinRec 与 DevRec 约定 <https://github.com/SiEPIC/SiEPIC-Tools/wiki/Component-and-PCell-Layout>`_
生成双端口器件。层号和尺寸仅用于演示，实际设计请换成所选工艺设计套件（PDK）的定义。

构建并连接锥形波导
--------------------

在空目录中运行。长度和坐标均为整数数据库单位（DBU），这里 1 DBU 为 1 nm。
角度从 X 轴正向起逆时针计算，单位为度。

.. code-block:: python

   from layouttk import Layer, Layout
   from layouttk import photonics as pic

   chip = Layout("CHIP", dbu_nm=1)
   top = chip.add_cell("TOP")
   layers = pic.Recognition(pin=Layer(1, 10), device=Layer(68),
                            pin_length=100, margin=500)
   strip = pic.CrossSection("strip", Layer(1), 450)
   wide = pic.CrossSection("wide", Layer(1), 900)
   taper = pic.taper(chip, "TAPER", strip, wide, 10_000, recognition=layers)
   bend = pic.bend(chip, "BEND", wide, 5000, recognition=layers)
   placed = taper.place(top, (3000, 2000), angle_deg=90, reflect_x=True)
   assert placed["opt2"].center == (3000, 12000)
   turn = bend.connect(top, placed["opt2"])
   pic.check_connection(placed["opt2"], turn["opt1"])
   chip.write("connected.gds")

   restored = Layout.read("connected.gds")
   local = pic.read_ports(restored.cell("TAPER"), layers,
                          {"opt1": strip, "opt2": wide})
   assert local["opt2"].center == (10000, 0)

各个构造函数会创建具名子单元。器件保存子单元和局部端口快照。
放置时先沿 X 轴镜像，再旋转，最后写入引用，返回父单元坐标中的端口字典。
对接时使用同一父坐标系。可传 ``port="opt2"`` 反向连接器件。
DBU、截面标识、图层、宽度或落格后的端面边缘不匹配时，连接会在写入引用前失败。
``check_connection`` 还会检查两端口中心重合、方向相反。

* ``straight`` 和 ``taper`` 的总长须大于端口标记长度。锥形波导两端各包含半个标记长的直线段。
* ``bend`` 生成 90° 左弯，放置时用 ``reflect_x=True`` 改成右弯。两个端口各带半个标记长的直线段。
* ``ring_bus`` 接收中心线半径、边到边间隙和总线长度。弯道和环形器件在落格前的默认采样容差为
  ``tolerance=0.25`` DBU，半径必须大于半线宽。

线宽和标记长度应为偶数 DBU，使中心与边缘同时落格。每个 PinRec 的 PATH 由 DevRec 内部指向外部，
文字标在路径中点。``margin`` 为器件框在非端口侧预留空间。
``read_ports`` 核对局部水平或垂直双点路径、标签、DevRec 边界和端口处的芯层宽度。
各标签的截面由调用方根据 PDK 或配套清单提供。仅凭几何无法区分不同工艺。
单元编辑后应重新读取端口。

已有器件可用局部单元及其核验过的端口构建 ``pic.Component(cell, local)``。
在 :doc:`公开样本 <public-layouts>` 的 openEBL MZI 回归测试中，程序从 17 个单元读出
35 个局部端口，包括以 OASIS 重复记录存储的端口路径。按 KLayout 读出的位置重放各实例后，
可核对 26 对中心重合、方向相反的端口。

复验环形谐振器的耦合间隙
--------------------------

下载 :download:`ring_sweep.py <../../examples/photonics/ring_sweep.py>`
和 :download:`verify_siepic.py <../../examples/photonics/verify_siepic.py>`，
或使用仓库中 ``examples/photonics/`` 下的脚本。若单独下载脚本，请按保存位置调整命令中的路径。
指定一个新输出目录，生成只需安装 layouttk 的 Python 包。第二条命令使用单独安装的 CLI。

.. code-block:: sh

   python examples/photonics/ring_sweep.py work/rings
   layouttk verify work/rings/ring-sweep.gds work/rings/ring-sweep.oas

打开 ``RING_SWEEP`` 单元，选择 ``1/0`` 层。从下到上的三组间隙应为 150、200 和 250 nm。
该层应有三条连续的接入波导和三个闭环，每个环的中心线半径为 5 µm，宽度为 450 nm。
预期两个核验标志均为真。配套文件 ``pins.json`` 以顶层坐标列出 18 次放置的 36 个端口。

``tests/test_photonics.py`` 用 KLayout 量测文件中的几何。在落格前采样容差为 0.25 DBU 时，
环外侧顶点的最大径向偏差小于 0.61 DBU，内侧小于 0.48 DBU，最近点的间隙与设定值相同。
另一个测试将两段长 10,000 DBU 的直波导沿 45° 对接。接缝中心落在 (7071, 7071)，
与理论中心相差不到 0.10 DBU，最终线宽约为 449.72 DBU。相同尺寸改为 35° 时，
落格后的端面边缘不重合，连接失败。

如需独立核对端口，可在单独的环境中安装 KLayout 和 SiEPIC-Tools。
下面的可选脚本分别对两种文件调用 ``find_pins()``，与清单逐一核对端口名称、中心、方向和宽度。

.. code-block:: sh

   python -m pip install "klayout==0.30.14" "SiEPIC==0.5.31"
   python examples/photonics/verify_siepic.py work/rings

以上步骤核验几何连接和识别数据。光学性能、工艺规则、模型库映射和流片签核仍需所选工艺与对应工具验证。
另见 :doc:`silicon-photonics`。

核对整条光路的端口连接（仅限源码构建）
----------------------------------------

在新环境中，从 ``codex/desktop-editing`` 分支的仓库根目录运行
``python -m pip install .``。0.6.0 尚未提供以下接口和示例的 ``--audit`` 选项。

先执行上面的锥形波导示例，再核对整条光路。即使多个实例有同名的局部端口，
每个放置后的端口也要有唯一的标识。两个放置结果须使用同一父坐标系和 DBU 网格。

.. code-block:: python

   terminals = {f"taper.{name}": p for name, p in placed.items()}
   terminals.update({f"bend.{name}": p for name, p in turn.items()})
   report = pic.audit_connections(
       terminals,
       external=["taper.opt1", "bend.opt2"],
       expected=[("taper.opt2", "bend.opt1")],
   )
   assert report["ok"], report["issues"]
   assert report["connections"] == [["bend.opt1", "taper.opt2"]]

列入 ``external`` 的外部端口应单独占用一个坐标。其余端口在同一整数 DBU 坐标上应恰有一个对端。
程序调用 ``check_connection`` 核对方向、截面和可用的落格端面。
如需核对设计意图，用 ``expected`` 列出全部预期连接。这样即使每处端面都吻合，
也能发现两条光路的端口标识接反。省略该参数时只识别实际连接，传入空列表则要求没有内部连接。

返回的报告可以写成 JSON，包含实际连接 ``connections``、声明的外部端口 ``external`` 和问题列表
``issues``。每项问题记录代码 ``code``、相关端口 ``ports`` 和说明 ``message``。
例如，两个应当对接的端口相差 1 DBU，会报两处悬空（``open``）和一处缺失连接（``missing_pair``）。
三个及以上端口重合时报告 ``multiple``。重复声明端口、混用网格或输入为空时抛出 ``ValueError``。

.. code-block:: sh

   python examples/photonics/ring_sweep.py --audit work/rings-audited

查看 ``pins.json`` 中的 ``connectivity``，应有 15 对连接和 6 个外部端口。
示例核对的是写出前的放置快照，编辑版图后需重新生成快照。
``tests/test_photonics_connectivity.py`` 另用 KLayout 从写出的 GDSII 和 OASIS
分别重建全部 36 个端口并核对连接。器件内部走线和光学耦合仍需单独验证。
