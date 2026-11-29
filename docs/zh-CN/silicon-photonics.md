# 硅光版图与交付需求

本轮按实际工作流核查 GDSFactory、KFactory、SiEPIC、KLayout、公开流片手册与 Tidy3D。选入有任务描述、具体差异或交换要求的材料，供确定 layouttk 的验证优先级。

## 端口信息决定版图能否继续使用

GDSFactory 用户询问导出的端口如何查看，也报告过任意角器件的端口缺失、锥形波导末端几何宽度与声明不符。SiEPIC 用 PinRec 路径和标签表示端口，用 DevRec 标注器件范围。两个工作流依赖不同的元数据约定。掩模 XOR 为空时，也要分别核对端口名称、位置、方向、宽度和层或截面标识。[端口元数据](https://github.com/gdsfactory/gdsfactory/discussions/3379) · [任意角端口](https://github.com/gdsfactory/gdsfactory/issues/4783) · [锥形波导宽度差异](https://github.com/gdsfactory/gdsfactory/issues/4899) · [SiEPIC 约定](https://github.com/SiEPIC/SiEPIC-Tools/wiki/Component-and-PCell-Layout)

先用保层级的提取同时保留掩模层、端口识别层以及可表示的文字和属性，避免只选芯层时丢失下游识别数据。未来适配器应声明识别约定并报告无法解析的端口。最小验收选一个镜像 taper 和非直角放置，独立核对放置后的端口中心、方向、端点宽度及各层 XOR。

## 弯曲几何和亚网格误差需要单独验收

GDSFactory 记录了任意角连接和虚拟单元的落格问题，SiEPIC 也有 S 弯的失败报告。曲线弦误差可改变局部线宽，落格可改变环形谐振腔或耦合器的窄缝，布尔或拆分可影响波导接缝。DBU、工艺网格和曲线离散容差分别记录。保持草稿精度完成变换，再在明确的网格边界量化。[Off-grid 说明](https://gdsfactory.com/plus/build-pdk/non_manhattan/) · [S 弯报告](https://github.com/SiEPIC/SiEPIC-Tools/issues/242) · [硅光设计方法综述](https://doi.org/10.1002/lpor.201700237)

整数掩模布尔继续使用现有 Clipper2 内核。验收样本覆盖有孔环、已知 DBU 间隙的耦合器、窄槽和非直角波导接缝。独立读回测间隙、线宽和连通的接缝，同时核对拆分及压缩后的分层材料。解析曲线按输入容差判断。[Clipper2](https://www.angusj.com/clipper2/Docs/Overview.htm)

## 从版图到仿真还需要工艺层叠

GDSFactory 将层表与层叠定义分开。Tidy3D 导入按 layer/datatype 选图形，还需要挤出上下界，并可指定侧壁角。最小交付件是带根、窗口、DBU、层映射的多层裁片，另由调用者提供工艺层叠。验收以双刻蚀层 taper 或环形器件为例，核对层映射、仿真单位、窗口原点和耦合接口。现有裁片返回填充材料，端口通过旁路元数据或保层级提取交付。[GDSFactory 层叠](https://gdsfactory.github.io/gdsfactory/notebooks/03_layer_stack/) · [Tidy3D 导入接口](https://docs.flexcompute.com/projects/tidy3d/en/stable/api/_autosummary/tidy3d.Geometry.from_gds.html)

## 流片与测试需要保留额外的定位数据

GDSFactory 的光纤阵列案例涉及自动插入 taper 后的连接冲突。SiEPIC 有用户需要同一器件的多个光纤目标。CORNERSTONE 的公开指南给出了某次 MPW 的边耦与送片约定。文件交付应区分 reticle 和 die 的坐标，按所选路线上保留测试标签、光纤目标及端口识别数据，工艺规则由对应的验证 deck 检查。[光纤阵列报告](https://github.com/gdsfactory/gdsfactory/issues/4066) · [多个光纤目标](https://github.com/SiEPIC/SiEPIC-Tools/issues/159) · [CORNERSTONE 指南](https://www.cornerstone.sotonfab.co.uk/wp-content/uploads/2025/07/CORNERSTONE-GeonSi-MPW-6-Design-Guidelines.pdf)

| 顺序 | layouttk 交付 | 独立验收 |
| --- | --- | --- |
| 首批 | 用同一网格对层级 taper 或测试 cell 做清单、筛层和核验 | 分别核对放置几何、单元依赖、文字方向与属性类型。 |
| 下一批 | 多层器件和密集光栅裁片，报告坐标系与物理网格 | 对照 KLayout，覆盖空窗、跨窗窄槽和耦合间隙。 |
| 有实际使用后 | 选定一种 PinRec 或端口元数据约定及工艺层叠旁路格式 | 用原工具读回端口名称、类型、宽度、方向与层标识。 |
| 待验证 | 专用连通性、工艺规则或原生曲线交换 | 取得版本明确的约定和可独立验证的真实样本。 |
