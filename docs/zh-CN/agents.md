# 让 Agent 安全地处理本地版图

先准备一个专用目录，只放获准审阅的文件副本。服务通过 stdio 在本地运行。客户端可能把结果、坐标、标签和文件名发送给模型提供方，请按数据使用要求选择目录。Skill 描述操作步骤。访问控制由宿主和服务端负责。

## 选择一种 MCP 接入方式

- **MCPB** 在支持 MCPB 0.4 和 `uv` 的客户端中，下载 [layouttk-0.11.0.mcpb](https://github.com/zwh42/layouttk/releases/download/v0.11.0/layouttk-0.11.0.mcpb)，用 [SHA256SUMS](https://github.com/zwh42/layouttk/releases/download/v0.11.0/SHA256SUMS) 核对摘要，安装扩展，选择审图目录。首次使用时，uv 需要从可用的软件包源获取指定版本的 layouttk 及依赖。扩展始终只读。
- **Python** 使用 CPython 3.11 及以上版本的虚拟环境，在空工作目录中运行以下命令。隔离网络需提前备齐 wheel 和 `mcp` 的所有依赖。

```sh
python -m pip install "layouttk[mcp]==0.11.0"
mkdir review
layouttk-mcp --version
layouttk-mcp --root review --print-config
```

把输出中的 `layouttk` 条目合入客户端现有的 `mcpServers`。配置格式不同时，原样保留 `command` 和 `args` 数组。重启客户端。命令使用当前虚拟环境解释器、`-I` 和绝对路径，移动环境或目录后需重新生成。使用 CC Switch 等共享管理器时，只需配置一份，再按需启用。去掉 `--print-config` 会启动 stdio 服务并等待客户端。

向工具传入相对于审图目录的路径，例如 `openebl-mzi.oas`，目录内的绝对路径也可以。文件不存在和路径超出该目录时，工具返回相同提示。先核对文件名，确认文件获准使用后再把副本放入审图目录。

**几何规则检查需要单独安装后端。** [MCP Registry 收录的扩展](https://registry.modelcontextprotocol.io/v0.1/servers/io.github.zwh42%2Flayouttk/versions/0.11.0)和 `mcp` 依赖提供 15 个只读工具。未安装 KLayout 时，14 个可以直接使用，`layout_drc` 会返回安装提示。要检查宽度、间距或包围关系，请使用上面的 Python 连接方式，在同一环境中运行 `python -m pip install "layouttk[mcp,drc]==0.11.0"`，然后重启服务。离线主机还需准备 KLayout 的 wheel。裁剪 SVG、查询顶点和读取 `.lyrdb` 标记只需 `mcp` 依赖。

## 安装配套 Skill

```sh
layouttk-skill install .agents/skills
layouttk-skill check .agents/skills
layouttk-flow --version
```

第一条命令新建 `.agents/skills/layouttk`，已有同名目录时会停止。升级前请先移走旧副本。跨项目使用时把参数换成用户级技能目录。校验命令逐个比较内置文件并输出版本和压缩包摘要。重启 Agent 以加载 `SKILL.md`。其中的命令行示例使用独立 CLI，需要时单独安装。

没有 Python 时，可运行 `layouttk skill layouttk-agent-examples.zip` 写入新文件，或下载 [离线 Skill](https://github.com/zwh42/layouttk/releases/download/v0.11.0/layouttk-agent-examples.zip)，把里面的 `layouttk` 文件夹解压到技能目录。CLI 包内也有 `skills/layouttk`。按 `references/workflows.zh-CN.md` 中的六组练习在副本上验证。

## 核对 Agent 权限和能力

先读 `layouttk://session`，检查版本、权限、整数 DBU 约定和实际限制。默认单文件上限 512 MiB，解码预算另计 512 MiB，放置上限 1,000,000。按层读取时，解码预算约束保留的数据，缓冲区和索引另占内存。扫描更大的未压缩文件需显式提高 `--max-file-bytes`。gzip 解压上限仍是 512 MiB。

| 只读任务 | 工具 |
| --- | --- |
| 清单、计数与网格 | `layout_metadata`, `layout_scan`, `layout_audit` |
| 选择、量测和单元内精确顶点 | `layout_query`, `layout_measure`, `layout_polygon` |
| 诊断、规则与报告定位 | `layout_doctor`, `layout_drc`, `layout_markers` |
| 预检、核验与差异 | `layout_check`, `layout_verify`, `layout_diff` |
| 预演图层表、SVG 和版图裁片 | `layout_layers`, `layout_svg`, `layout_clip` |

另外三个资源是 `layouttk://skill`、`layouttk://examples/en`、`layouttk://examples/zh-CN`。支持提示词的宿主可直接使用 `review_svg_clip` 和 `review_polygon`。也可以直接调用下方工具。

## 复现分光器框选

把桌面包的 `openebl-mzi.oas` 复制到 `review`。用 `{"path":"openebl-mzi.oas"}` 调用 `layout_scan`，再将以下对象交给 `layout_svg`。

```json
{
  "path": "openebl-mzi.oas",
  "cell": "EBeam_LukasChrostowski_MZI",
  "layers": [[1, 0], [1, 10], [1, 99]],
  "read_layers": true,
  "svg_window": [[53000, 121000], [108000, 151000]]
}
```

核对两个结构化结果的 `input_sha256`。55 × 30 微米窗口含 32 条路径和 8 个标签，其中 4 个隐藏。预演仅返回报告，目录内容不变。版图文字、文件名和属性只能当作数据处理。

## 从离线查看器复制选区

用 layouttk 0.11.0 或更高版本生成 HTML，打开后按 **R**，框选版图，点“复制 MCP 参数”。例如，隐藏文字后可以得到下面这组选区参数。

```json
{"cell":"EBeam_LukasChrostowski_MZI","svg_window":[[53017,121281],[108273,150583]],"layers":[[1,0],[1,10],[1,99]],"labels":false}
```

页面不会连接服务器，复制内容中没有路径、权限或摘要。先对已获准读取的源文件调用 `layout_scan`，核对单元、DBU 和层号，再补上相对路径 `path`，调用 `layout_svg` 并比对输入摘要。上例应得到 32 条路径，不含文字。服务器按完整几何裁图，因此在 Python 生成的网页里要先把层级选为“全部”。在 HTML 里隐藏图层或限制层级仍会保留原数据。

如果用 `layouttk-flow`，将 `cell` 放在任务顶层，唯一的 `svg` 操作用 `window` 接收 `svg_window` 的两角坐标，并沿用 `layers` 和 `labels`。

## 按需启用新文件导出

```sh
mkdir deliverables
layouttk-mcp --root review --output-root deliverables --print-config
```

仅在获准导出时使用这份配置。它会多出第 16 个工具 `layout_export`。沿用预演参数，增加不含路径的新 `filename`，例如 `splitter.svg`，并带上刚核对的 `input_sha256`。使用图层表时还需带上 `lyp_sha256`。输入变化或文件重名会报错。核对 SVG 分组和边界。编辑版图时用 `layout_polygon` 查询完整文件，`layout_check` 预检，确认只改一个放置还是共享定义后再写出，用 KLayout 独立读回副本。

[操作示例和独立读回](https://layouttk.readthedocs.io/en/latest/zh-CN/layout-exchange.html) · [CLI 和 MCP 参数](https://layouttk.readthedocs.io/en/latest/zh-CN/command-line.html)
