# KLayout 用户怎样确认画对了、放全了、可以交付了

2026-12-13 · 对照 layouttk 0.6.0 工作树 · [设计与验收](klayout-design.zh-CN.md)

## 抽样与证据强度

从[手册](https://www.klayout.de/doc/)、[论坛](https://www.klayout.de/forum/)按 empty cell、flat count、begin_instances_rec、ongrid 和 offgrid 检索。阅读所列讨论及回复，对照[上游](https://github.com/KLayout/klayout)的数据库实现、下游的调用和验收项。用 yt-dlp 读取下列四集英文自动字幕和公开评论，每集上限 60，实际取到 77 条，含作者回复、致谢和追问。人工按任务归类，下表仅保留能影响设计的例子。字幕可能误识别快捷键，未逐帧核对。样本来自同一教程系列，不能推算市场占比，也不能把教程版本的操作困惑算作当前软件缺陷。

| 教程与评论入口 | 受欢迎的操作与卡点 | 可以验证的需求 |
| --- | --- | --- |
| [#1 Drawing Shapes，26 条](https://www.youtube.com/watch?v=BnQrU1bVC8o&lc=UgzXtPo4qmLzSV7t5JR4AaABAg) | 同一画笔能加、减、合并。有人确认误留在擦除模式，另有人双击矩形却进入多边形属性。还有同心圆、合并方框、对准标记问题。 | 把编辑模式、目前选中的层、对象实际类型和层级深度展示出来。读文件只能确认保存结果，不能反推当时的鼠标模式。 |
| [#3 Cell Hierarchy，28 条](https://www.youtube.com/watch?v=VaoRk8fuvKY&lc=UgxQsVz2zhIUcALX6Fx4AaABAg) | 复用单元和阵列节省重复绘制。找不到可引用的定义、坐标原点和属性面板造成困惑。 | 同一文件里区分定义、父级直接引用和从选中根可达的实例。 |
| [#5 PCells，13 条](https://www.youtube.com/watch?v=kwq98fq1OuI&lc=UgzOhtBqvVG5t4RxcnJ4AaABAg) | 修改圆的参数就能重新生成几何。观众追问如何进入下一层。 | 参数来源、层级导航、几何读回需要各自的入口。流文件不能保证恢复原始生成程序。 |
| [#7 Search and Replace，10 条](https://www.youtube.com/watch?v=yUOcy3kGxfk&lc=Ugzd2vLlgUxa54CQYl94AaABAg) | 搜索可以列出对象，用户仍想知道晶圆上一共放了多少个单元。 | 以指定器件名读取放置次数，不能相加所有层级充当 die 数。 |

## 交叉验证与差距

1. **计数有三种分母。** [论坛 188](https://klayout.de/forum/discussion/188/how-to-get-the-times-cell-shows-in-the-database)解释多条路径的 flat count，[2275](https://www.klayout.de/forum/discussion/2275/counting-number-of-cell-instantiations-using-begin-instances-rec)又有人尝试递归枚举。[Cell API](https://www.klayout.de/doc/code/class_Cell.html)提供依赖和遍历。[dbLayout.cc](https://github.com/KLayout/klayout/blob/ec5e3e21cfe716bdf0900e75b0f1ec3f7794c8d6/src/db/db/dbLayout.cc#L1595-L1632)先保证父单元已处理再处理子单元。[kfactory](https://github.com/gdsfactory/kfactory/blob/main/src/kfactory/kcell.py#L901-L903)直接包装 called_cells，另有[有副作用的 flatten](https://github.com/gdsfactory/kfactory/blob/main/src/kfactory/kcell.py#L1320-L1336)。layouttk 的 inventory 数存储记录，dependencies 去重，elements --placed 展开后引用消失。缺少不展开的选根统计。例子中两个父单元各放一个 3 列阵列，引用定义可能只有一条，实际有六个器件。
2. **看不见和没有图形要分开排查。** [论坛 2075](https://www.klayout.de/forum/discussion/2075/check-on-empty-cell-layers-in-gds)检查引用和各层内容，[2147](https://www.klayout.de/forum/discussion/2147/find-and-delete-the-empty-cells-in-the-gds)还要求清理。上游[递归迭代器](https://github.com/KLayout/klayout/blob/ec5e3e21cfe716bdf0900e75b0f1ec3f7794c8d6/src/db/db/dbRecursiveShapeIterator.cc#L752-L786)按查询层缓存空子树。layouttk 的 inventory --summary 覆盖全库，query layers 支持深度，但缺少同时解释本层、子树、仅文字和预期缺层的报告。空单元也可能是预留引用，自动删除会改变依赖。
3. **网格错误需要坐标和范围。** [论坛 1981](https://www.klayout.de/forum/discussion/1981/how-do-i-check-all-layers-on-grid-in-drc-runset)希望把单层规则推广到所有层。[KLayout DRC 层操作](https://www.klayout.de/doc/about/drc_ref_layer.html#ongrid)和 [MPW precheck](https://github.com/efabless/mpw_precheck/blob/main/README.md#L87-L94)显示工艺检查还有具体图层和规则例外。layouttk 的 regrid 改变表示精度，check 只验证编码，handoff 记录外部证据。这三者都不能回答哪个阵列副本偏离指定网格。先支持显式网格下的放置坐标筛查，明确路径中心线与实际边界的区别。
4. **可回放的编辑。** [gdsfactory 的端口可见性问题](https://github.com/gdsfactory/gdsfactory/discussions/3379)和 PCell 教程都指向设计意图。现有 photonics、patterns、Region、edit、verify 分别解决端口、生成、布尔和读回。下一步应验证跨工具保存后哪些信息还在，避免根据多边形外观推断参数。保留 Python 作为唯一脚本接口，CLI 提供声明式请求，MCP 读取结构化诊断。

## 排期和反证

优先交付前两项及网格筛查，依据是跨来源重复出现、有独立读器和手算真值、无需猜测 PDK。GUI 模式提示需要可编辑桌面端，先用同文件切换层级和显示模式做可用性试验，观察用户能否区分隐藏与空层。PCell 下一步用两个同形异参实例做往返试验，缺失参数应报告未知。工艺 DRC 需有版本化层表、豁免和金标报告，选带奇数宽路径、斜边、偏移阵列的反例逐项比对。没有这些材料时不能宣称等价或签核。大文件仍需测解码内存，紧凑计数只消除了实例展开成本。

## 从失败坐标回到版图

[KLayout Marker Browser](https://www.klayout.de/doc/manual/marker_browser.html)能按类别浏览并定位检查项，[ReportDatabase](https://www.klayout.de/doc/code/class_ReportDatabase.html)可独立保存。下游如 [LNDRC](https://github.com/Lijar8865/LNDRC-klayout)也将检查与报告分开。审阅者不必把 JSON 坐标抄进查看器。值得作为互操作入口，但教程评论没有直接要求某种报告格式，因此保留为可选功能。只导出实际返回的坐标样例，说明覆盖率。缺层无确定位置，不能在原点伪造标记。

## 用近期上游工单反查遗漏

补抽 [GitHub 按创建时间倒排的 100 项](https://api.github.com/repos/KLayout/klayout/issues?state=all&per_page=100&sort=created&direction=desc)，本次快照从 #2583 至 #2484，按 pull_request 字段排除 58 个 PR，筛读 42 个 issue 标题，重点检查以下正文。链接会滚动，以工单号为准。下列复现来自报告者，关闭工单也能提供回归用例，不能据此推断最新版仍有相同问题。

| 证据 | 对设计的影响与复验 |
| --- | --- |
| [#2523 只显示某类对象](https://github.com/KLayout/klayout/issues/2523) | 与 #1 教程中的属性困惑吻合。先按层报告多边形、路径、原生圆和文字的放置总数，再用 query elements --kind 查看具体记录。矩形解码成多边形时无法推断绘图手势。桌面过滤应单独保存视图状态。 |
| [#2551 Python 输出报告](https://github.com/KLayout/klayout/issues/2551) · [#2546 层级检查丢标记](https://github.com/KLayout/klayout/issues/2546) · [#2553 裁剪与检查顺序](https://github.com/KLayout/klayout/issues/2553) | 要实际调用绑定并重读报告。对照扁平坐标多重集，不能凭包围盒或少量示例判断完整性。检查裁剪结果时还要区分产生的新边和原始边。 |
| [#2492 重复阵列](https://github.com/KLayout/klayout/issues/2492) · [#2507 属性值精度](https://github.com/KLayout/klayout/issues/2507) | XOR 为空仍可能有重复或属性变化。统计按记录保留重合，结合 verify 的 stored_equal。后续回归加入同坐标双放置和超过双精度精确范围的相邻整数属性。 |
| [#2526 区域欧氏距离](https://github.com/KLayout/klayout/issues/2526) · [#2573 角到角间距](https://github.com/KLayout/klayout/issues/2573) | 最近距离与特定工艺角检查需要不同契约。另立几何项目，先返回最近点对，用交叠、接触、孔洞、斜边投影及空集合验证，再定义角度、遮挡和阈值。 |
