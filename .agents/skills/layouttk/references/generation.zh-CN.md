# 用文字或图片生成 OASIS

先用 `layouttk describe --json generate`、`layouttk-flow describe` 或 MCP 工具列表确认本机支持生成。自由表达由宿主 Agent 理解。下面的短句也可以直接交给离线解析器。命令在新的工作目录运行，复制 [pattern-array.json](../assets/pattern-array.json)、[image-array.json](../assets/image-array.json) 和 [mona-lisa.jpg](../assets/mona-lisa/mona-lisa.jpg) 到该目录。

仅有 MCP 时，读取 `layouttk://generation/assets/pattern-array.json` 或 `layouttk://generation/assets/image-array.json`，将修改后的 JSON 对象作为 `spec` 传入。Python 可直接用 `generation.example("pattern-array")` 和 `generation.example("image-array")` 取得相同的设计。实际图片需另传。

## 从一句话开始

> 在 7/0 层生成 3 列 2 行的矩形阵列，尺寸 80×40 nm，周期 200×120 nm，原点 (-20,10) nm。请另存为 pads.oas。

文件名另传。先检查几何，再用预演返回的 `report.input_sha256` 替换下方的 `DIGEST`。可将 `report.resolved_spec` 单独保存为 JSON 重放。

```sh
layouttk generate --prompt '在 7/0 层生成 3 列 2 行的矩形阵列，尺寸 80×40 nm，周期 200×120 nm，原点 (-20,10) nm'
layouttk generate --prompt '在 7/0 层生成 3 列 2 行的矩形阵列，尺寸 80×40 nm，周期 200×120 nm，原点 (-20,10) nm' --input-sha256 DIGEST -o pads.oas
layouttk inventory pads.oas --format json
layouttk query audit pads.oas --cell TOP --require-layer 7/0 --format json
layouttk query bounds pads.oas --cell TOP --format json
```

`TOP` 中只有一条阵列引用，`PATTERN` 放置 6 次。核对 `report.audit.cells` 中的 `placements`。宽为 2 × 200 + 80 = 480 nm，高为 120 + 40 = 160 nm。边界是 `[[-20,10],[460,170]]` DBU。若用户说“间距”，先区分中心周期和边缘间隙。这里的间隙是 120 × 80 nm。同样的周期也可写成“横向周期 200 nm，纵向周期 120 nm”。方块阵列可用 `在 7/0 层生成 3×2 正方形阵列，边长为 40 nm，周期为 100 nm`。

- 短句默认网格 1 nm、原点 (0,0)，沿 +X 排列各列、沿 +Y 排列各行。`3x2` 表示 3 列 2 行。矩形原点是左下角，圆的原点是圆心。例如 `在 12/3 层生成 4×3 圆阵列，直径 7 nm，周期 0.01 µm，网格 0.5 nm`。尺寸用 nm 或 µm，无法精确落格时先核对网格。
- 复杂请求用 `create --help` 中的 version 1 对象。图案中的矩形、多边形、圆、路径或文字使用局部整数 DBU。把多层图案放到同一个子单元。顶层用 `reference` 指向它，`origin` 是首个放置位置，`array` 的 `column_step` 与 `row_step` 是父单元中的步距向量。单次放置省略 `array`。有真实物理尺寸的草图可按已知尺寸重建几何，无法从示意图确定的尺寸需澄清。

## 复合图案和图片阵列

> 每个焊盘再加一个居中的 20 nm 方块，放在 8/1 层。每组图形共用一个 PAD 单元。

```sh
layouttk generate pattern-array.json
layouttk generate - --output contacts.oas < pattern-array.json
layouttk query audit contacts.oas --cell TOP --require-layer 7/0 --require-layer 8/1 --format json
```

两层应各有 6 个图形，局部方块从 (30,10) 到 (50,30)。上面展示了本地单次写入语法。自动化复用预演时带上对应的 `--input-sha256`。

> 把这张 JPEG 的灰度值 ≥128 的区域放到 67/20，每像素 10 nm。沿 X 放两份，周期 3.5 µm。

```sh
layouttk generate image-array.json --image mona-lisa.jpg
layouttk generate image-array.json --image mona-lisa.jpg -o prints.oas
layouttk raster png prints.oas check.png --cell TOP --layer 67/20 --window=0,0,3300,4920 --pixel-size 10
```

也可以直接预演单张图片，运行 `layouttk generate --image mona-lisa.jpg --prompt '在 67/20 层生成图片，像素 10 nm，灰度阈值 128，保留亮部'`。图像按原始像素行读取，第 0 行在上方，`origin` 是完整图片的左下角。`light` 选择 ≥ 阈值，`dark` 选择 < 阈值。也可直接写“灰度值 ≥ 128”或“透明度 < 128”，核对 `report.image` 中的等效阈值和明暗方向。灰度和颜色通道忽略全透明像素。阈值、通道和比例由调用者选择。只给了总宽度时，用宽度除以列数，核对方形像素能否精确落格。

这张原图每份为 330 × 492 像素、29,714 个填充像素、2,667 个合并矩形。两份共 5,334 个放置多边形。取样窗口使用整张图片的外框，材料边界会排除空白。检查导出的第一份与 [参考掩膜](../assets/mona-lisa/mona-lisa-mask.png) 逐像素一致。用 KLayout 独立读回，提取 67/20，与两个已知掩膜的矩形并集逐层异或。

## MCP、Flow 和 Python

- MCP 先读 `layouttk://session`。用 `layout_generate` 预演，例如 `{"spec":"在 7/0 层生成 3 列 2 行圆阵列，直径 80 nm，周期 200 nm"}`。也能将 `spec` 设为上述 JSON 对象。图像参数 `image` 是读取根目录内的文件名，不能藏在 spec 里。仅在用户要求写文件并启用输出目录时，用 `layout_generate_export` 重复原参数并增加 `input_sha256` 和新文件名 `filename`。核对 `report.sha256`。只读模式交付预演结果与可重放的参数。
- Flow 示例为 `{"version":1,"operations":[{"op":"generate","spec":"在 7/0 层生成 3 列 2 行圆阵列，直径 80 nm，周期 200 nm"}],"output":"dots.oas"}`。保存为 job.json。依次运行 `layouttk-flow validate job.json`、`layouttk-flow plan job.json`，将计划的 `report.input_sha256` 填入任务顶层 `sha256`，再运行 `layouttk-flow run job.json`。图片路径放在任务顶层 `input`。仅一个操作，不填 `cell`，不允许 `--replace`。
- Python 用 `from layouttk import generation`，再调用 `layout, report = generation.generate(spec, image="mona-lisa.jpg")`。写出时传入 `output="new.oas", input_sha256=report["input_sha256"]`。几何生成省略 `image`。

仅新建 .oas 或 .oasis。单根、单位倍率、90° 整数倍旋转，最多 256 个单元和 256 个层对。默认各允许 100 万次非根放置和 100 万条放置后的图形及文字。输入上限为 1 MiB JSON 或 4096 字节短句，最多一张 32 MiB PNG/JPEG，单边最多 65,536 像素，总计 16,777,216 像素，合并后最多 262,144 个矩形。MCP 还受会话上限约束。不要把读回成功表述为通过工艺检查。
