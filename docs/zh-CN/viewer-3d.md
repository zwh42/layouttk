# 查看 GDSII 和 OASIS 的 3D 版图

## 在原生窗口中审图

安装适合你系统的[桌面应用](https://github.com/zwh42/layouttk/releases/tag/v0.13.0)。打开版图，在二维窗口选好单元和可见图层，缩放到要检查的区域。选择 **3D 视图**。macOS 按 **⌘4**，Windows 和 Linux 按 **Ctrl+4**。

![macOS 原生 Metal 窗口中的 ASAP7 触发器，可查看窗口实际尺寸、坐标轴和图层控制](../images/viewer-3d-zh.png)

新窗口显示当前 DBU 范围内可见图层的独立快照，包含已应用的编辑。只读选层模式和 macOS 设计工程也支持此操作。要查看后续修改，请重新打开 3D。工具栏显示窗口的 XY 实际尺寸，默认层高和层间距仅作示意。仅凭层号无法确定制造工艺和电气连通性。

| 操作 | 原生窗口 |
| --- | --- |
| 切换视角 | 拖动旋转，按住 Shift 或鼠标右键拖动平移，滚轮缩放。画布获得焦点后，按 **1** 立体、**2** 俯视、**3** 正视、**F** 适应窗口。 |
| 定位图层 | 点击图形，或在**图层**中搜索。选择**隔离**、**全部显示**，也可逐层勾选。 |
| 调整高度 | 修改底面高度和厚度，单位为 nm，点**应用**。允许负底面高度，厚度必须为正。层间距设为零、Z 缩放设为 1× 时，按输入的比例显示。 |
| 查看剖面 | **X** 开关剖切。选择 X 或 Y 轴，拖动滑块，或输入绝对整数 DBU 坐标并按回车。点**反向**切换保留的一侧。 |
| 查看内部 | 调整单层不透明度。**T** 切换半透明，**G** 切换网格。**重置**恢复初始快照。 |

原生视图不依赖 WebView 或浏览器，也不生成临时 HTML。Rust 按实际放置位置裁剪图形，合并同层重叠区域并保留孔洞。macOS 用 Metal，Linux 用 GTK GLArea 和 OpenGL 3.3，均一次上传几何数据，在 GPU 上剖切。Windows 用 WPF Viewport3D，切换视角复用已有网格，改变剖切位置时在后台计算新切面。实际速度取决于图形驱动。参见[可复现的性能测试](https://github.com/zwh42/layouttk/blob/main/desktop/benchmark.md#native-3d)。

## 分享离线 HTML

在二维主窗口选择**导出 3D HTML…**。macOS 位于**工具**菜单，Windows 和 GTK 4 位于**更多**，GTK 3 位于**文件**。使用新的文件名。导出内容取自当前二维窗口的可见几何。独立 3D 窗口内的视角、剖切、显隐和层高修改只在该窗口生效。缺少原生图形驱动时仍可导出。

[打开 ASAP7 交互示例](https://layouttk.readthedocs.io/en/latest/asap7-3d.html)，也可以直接双击独立 CLI 解压目录或仓库中的 `docs/en/_extra/asap7-3d.html`。点击图形即可定位图层。按 **X** 打开剖切，选择 **Y**，点击坐标并输入 `540`。橙色轮廓标出剖切面。点击下方截面中的任一色条，可选中对应的图层。

![在 Y 等于 540 DBU 处剖切 ASAP7 触发器，下方沿 X 轴显示截面](../images/viewer-3d-section-zh.png)

示例选取了 [ASAP7 标准单元库](https://github.com/zwh42/layouttk/blob/main/tests/fixtures/public_layouts/README.md)中的九组层号和类型。**层高仅作示意。** GDSII 和 OASIS 提供 XY 平面边界。仅凭层号无法确定制造工艺、介质厚度或电气连通性。

请使用 0.13.0 或更高版本的[独立 CLI](https://github.com/zwh42/layouttk/releases/tag/v0.13.0)，在 CLI 解压目录或仓库根目录运行示例。每个输出文件都需要使用新文件名。

```sh
layouttk view 3d tests/fixtures/public_layouts/sky130-inv.gds inverter.html --format json
```

用现代浏览器打开 `inverter.html`。几何、控件和渲染代码都在文件中，无需网络、服务器或扩展。优先用 WebGL 2 加速绘制。浏览器不支持 WebGL 2，或打开大模型时检测到已知的软件模拟驱动，内置软件渲染器会绘制相同的三角形。

### 网页操作

| 操作 | 方法 |
| --- | --- |
| 旋转、平移、缩放 | 拖动旋转，按住 Shift 或鼠标右键拖动平移，滚轮缩放。触摸屏上用单指旋转，双指平移或缩放。 |
| 切换视角 | **1** 立体、**2** 俯视、**3** 正视、**F** 适应窗口。方向键旋转，按住 Shift 加方向键平移。 |
| 查找和单独查看某层 | 按层号和类型或别名搜索，按回车只显示匹配层。点眼睛切换可见性，点色块改颜色，点图层行编辑参数。 |
| 分开相邻图层 | 增大**展开**或 **Z 缩放**。按 **T** 切换半透明，按 **G** 切换网格。 |
| 检查剖面 | 按 **X** 打开或关闭剖切。选择 X 或 Y 轴，拖动滑块，或输入整数 DBU 绝对坐标。双向箭头切换保留的一侧。 |
| 斜向剖切 | 点击 **Y** 旁的斜线图标，在俯视图上拖出直线，松手返回 3D。剖切线沿拖动方向延伸到窗口边界，起点为 A，终点为 B。拖动滑块或点击偏移量输入带符号的整数 DBU，可平移剖切线。从 A 朝 B 看，正值向左移动。 |
| 读取截面尺寸 | 沿坐标轴剖切时，横坐标从窗口下限算起。自画剖切线从 A 点算起。悬停在色条上可读沿剖切方向的宽度和未缩放的 Z 范围。 |
| 保存结果 | **PNG** 保存当前画面及已打开的截面。**HTML** 保存原始模型和初始设置。点**层叠设置**旁的下载箭头，将当前层高保存为 JSON。 |

**分享前检查范围。** 在网页中隐藏图层后，数据仍保留在 HTML 中。请在导出时用 `--cell`、可重复的 `--layer` 和 `--window` 限制内容。只需要图片时可分享 PNG。文件等价性、器件性能与设计规则需另行核验。

## 使用已知层高

默认按层号和类型的数值排序。上方的大面积遮挡层初始为半透明，便于观察下层细节。未指定窗口时，视图取所选几何的紧包围盒，示意层高随范围变化。要按实测尺寸查看，可提供以纳米为单位的高度数组。将下列**练习数据**保存为 `stack.json`。

```json
[
  {"layer": [65, 20], "bottom_nm": -20, "thickness_nm": 20},
  {"layer": [66, 20], "bottom_nm":   0, "thickness_nm": 60}
]
```

```sh
layouttk view 3d tests/fixtures/public_layouts/sky130-inv.gds pair.html \
  --layer 65/20 --layer 66/20 --read-layers --stack stack.json --format json
```

`report.view3d` 应有 3 个放置图形、16 个轮廓顶点、52 个三角形，窗口为 `[320,105,1010,2615]`。第一层底面为 −20 nm，顶面在 0 nm 处与第二层相接。要查看原始比例，请将**展开**设为零、**Z 缩放**设为 1×。

- 每个有实体的图层都要有一条记录，可额外列出其他层以便跨单元复用。层号和类型为两个无符号 32 位整数。高度须为有限数，厚度须为正，顶面与底面在数值上须可区分。允许 Z 区间重叠，各层之间不做相减。
- CLI 和网页接受最大 1 MiB 的层高文件。点**层叠设置**旁的上传箭头，读取本地 JSON。输入无效时保留当前层高。下载的 JSON 包含全部已载入的图层，省略显示用的间距、颜色与透明度。**重置**恢复 HTML 内嵌的默认值。
- `--lyp colors.lyp` 读取 KLayout 数值图层的名称、颜色和可见性。显式选层优先于配置中的可见性。`--read-layers` 需要显式层号组合，解码时就会筛层。大文件可先运行 `layouttk view scan INPUT`。

## Python 与 Rust

在 Python 3.11+ 环境中安装 `python -m pip install layouttk==0.13.0`。可以直接传入 `Layout`，也可以为多个窗口复用 `SvgClipIndex` 快照。编辑后需重建索引。省略路径时只返回报告。

```python
import json
from pathlib import Path
from layouttk import Layout, SvgClipIndex, write_viewer_3d

index = SvgClipIndex(Layout.read("tests/fixtures/public_layouts/sky130-inv.gds"))
stack = json.loads(Path("stack.json").read_text(encoding="utf-8"))
options = dict(layers=[(65, 20), (66, 20)], stack=stack)
preview = write_viewer_3d(index, **options)
assert preview["triangles"] == 52
assert write_viewer_3d(index, "pair-python.html", **options) == preview
```

Rust 需要启用 `viewer` 特性。`cli` 和 `python` 已包含它。报告和 `as_bytes()` 对应同一份 HTML。调用 `view.save_new("inverter-rust.html")?` 可以新建文件。

```rust
use layouttk::hierarchy::scene::{SceneIndex, Viewer3dOptions};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let layout = layouttk::read("tests/fixtures/public_layouts/sky130-inv.gds", None)?;
    let index = SceneIndex::new(layout)?;
    let solids = index.solids_3d(None, None, Viewer3dOptions::default())?;
    assert!(solids.layers[0].twice_area() > 0);
    let view = index.viewer_3d(None, None, Viewer3dOptions::default())?;
    assert_eq!(view.report.layers.len(), 17);
    assert_eq!(view.as_bytes().len(), view.report.size_bytes);
    Ok(())
}
```

原生渲染可调用 `SceneIndex::solids_3d`，获取合并后的各层几何，坐标为绝对整数 DBU。每个 `SolidLayer3d` 提供有向轮廓 `contours()`、两倍面积 `twice_area()` 和逆时针顶面三角形 `triangles()`。只有 `only_boxes()` 返回真时，整层才可用独立长方体绘制。带矩形孔的图层仍需保留孔洞。HTML 使用同一组掩膜。

## Flow 与 MCP

把下面的任务保存为 `view.json`，运行 `layouttk-flow plan view.json` 预览，运行 `layouttk-flow run view.json` 写文件。在 `report.results[0]` 核对网格计数。若需锁定预览输入，将返回的 `input_sha256` 填入任务的 `sha256`。任务只含 `view3d` 一个操作。可选的 `cell`、`limit` 写在任务顶层，`window`、`layers`、`stack`、`lyp`、`lyp_sha256`、`tolerance_dbu` 和 `read_layers` 写在操作内。操作参数 `budget_bytes` 只在启用 `read_layers` 时生效。

```json
{
  "version": 1,
  "input": "tests/fixtures/public_layouts/sky130-inv.gds",
  "output": "pair-flow.html",
  "operations": [{"op": "view3d", "layers": [[65,20],[66,20]], "read_layers": true}]
}
```

MCP 以示例目录为审阅根目录，用 `{"path":"sky130-inv.gds","layers":[[65,20],[66,20]],"read_layers":true}` 调用 `layout_view3d`。它只返回报告和输入摘要，不写文件，也不传输网格。只有显式指定 `--output-root` 的服务才提供 `layout_view3d_export`。重复预览参数，补上新的纯文件名 `filename`（以 `.html` 结尾）、返回的 `input_sha256`，如有 `report.lyp_sha256` 则填入 `lyp_sha256`。只读扩展不提供导出工具。调用前先检查工具列表。

## 几何与限制

- 只有一个顶层单元时可以省略单元名。窗口用该单元坐标系内按顺序排列的两个整数 DBU 角点表示。CLI 用 `--window=320,105,1010,2615`，Python、Flow 和 MCP 用 `[[320,105],[1010,2615]]`。报告中窗口为四个值。Rust 先用整数 DBU 减去窗口左下角的坐标。桌面渲染时，XY 坐标除以窗口长边，存入 32 位浮点缓冲区。若细节远小于窗口尺寸，相邻顶点可能舍入到同一位置。请先在二维窗口放大该区域，再重新打开 3D 视图。
- 引擎遍历实际放置与重复，路径和曲线默认以 0.25 DBU 容差取轮廓，吸附到网格后裁剪，同一层号和类型内合并填充区域。孔洞保留内壁。报告统计并集前的放置图形数、合并后的轮廓顶点数、上下表面和侧壁的三角形数。文字和其他零面积内容不生成实体。
- `limit` 默认值和上限为 100,000 个放置图形。轮廓顶点最多 500,000 个，有实体的层号组合最多 4,096 组，每轴跨度最多 2^41 DBU。服务端可设置更低的预算。若选区为空或超限，操作报错且不会生成残缺的模型。请减少图层或缩小选区。即使 Flow 开启替换选项，也只能新建 `.html`。
- 半透明效果按图层顺序合成。实体相交或细节小于一个像素时，可单独查看图层或缩小窗口。正式核验请使用版图几何和独立读器。
