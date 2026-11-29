# 主流 CLI 的发布方式与 Coding Agent 离线调用

2026-11-29 · layouttk 实测版本为 0.2.0

**按内网长期使用设计。** 用户下载或导入发行包后，在内网运行 Coding Agent，并由 Agent 宿主连接组织部署的模型。Agent 从本机发现 `layouttk`，读取随包文档和 Skill，通过命令行处理本地或内网挂载的版图文件。

## 内网部署与首次运行

1. **导入。** 在可访问发布渠道的机器上按固定版本下载目标平台归档和 `SHA256SUMS`，校验后导入内网制品库或离线介质。将可执行文件、简体中文和英文文档、样例、Skill 按同一版本交付。升级时一起替换，可用上一版归档回滚。Python 用户可另导入适配平台的 wheel 和所需的可选依赖，CLI 用户直接解包运行。
2. **部署。** 把 `layouttk` 安装在 Agent 能解析的 `PATH` 上，或在宿主配置中使用绝对路径。按宿主规则把随包的 Skill 放到本机发现目录。安装目录可设为只读，版图产物写到 Agent 的可写工作目录。
3. **调用。** 模型地址、凭据和推理由 Agent 宿主管理。`layouttk` 从 stdin 或文件读入，用 stdout 返回结构化报告，用 stderr 给出诊断，并通过退出码标明结果。CLI 的帮助、示例、参数契约和文件处理以纯本机执行为目标，适用于禁止版图处理进程联网的环境。
4. **发现。** 内网 Agent 的首轮上下文只需要简短 Skill 和 `layouttk --help`。按需读取子命令示例、报告字段和单位。固定版本的包内路径是离线入口，所需命令、示例和参考资料都能从本机取到。部署时关闭公网出口和包管理器访问，冷启动也应完成工作流。

入门文档面向日常处理版图的工程师。先展示一个任务，说明文件放在哪里、命令里哪几处要替换、会生成什么，以及怎样在 KLayout 中检查。初次出现时用「一个坐标格」解释 DBU。中英文都提供一致的步骤。JSON 字段、完整参数表和自动化约定放在详细参考中，供 Agent 和脚本按需读取。

## 主流工具怎么做

样本覆盖本地文件工具、云服务客户端和 Coding Agent。核对了官方文档、发布资产及三个实际压缩包，并在禁止进程联网的 macOS 沙箱中测试本地入口。表中标记为文档核对的操作未执行。版本对应具体观测，样本用于比较交付方式。

| CLI | 文件如何交付 | 断网时 Agent 能得到什么 |
| --- | --- | --- |
| **curl** | 官网按平台列出二进制和包管理器渠道。 | 本机 8.7.1 实测 `curl --help category` 可查主题，`curl --manual` 直接输出约 267 KiB 的手册。帮助按需读取，完整手册取决于构建选项。[下载](https://curl.se/download.html) · [命令参考](https://curl.se/docs/manpage.html) |
| **GitHub CLI** | 2.106.0 实际检查的 Linux x86-64 tar.gz 带 `share/man/man1/`。同版还有 `.deb`、`.rpm` 和校验文件。 | 实测 `gh help formatting` 可读格式化例子，`gh repo view --json` 以退出码 1 列出该命令可选字段。`gh` 内置 `--jq` 过滤，并提供独立退出码帮助。实际查询远端仓库仍需联网。[发布包](https://github.com/cli/cli/releases/tag/v2.106.0) · [输出格式](https://cli.github.com/manual/gh_help_formatting) · [退出码](https://cli.github.com/manual/gh_help_exit-codes) |
| **ripgrep** | 16.0.0 实际检查的 Linux musl 包带 `doc/GUIDE.md`、`doc/rg.1` 和主要 shell 的补全文件。 | 本机 15.2.0 实测 `rg --generate man` 直接输出手册源文件，并能用 `rg --json` 搜索本地文件、得到逐行 JSON 事件。输出可用普通重定向保存。[发布包](https://github.com/BurntSushi/ripgrep/releases/tag/16.0.0) · [手册获取方式](https://github.com/BurntSushi/ripgrep/blob/master/FAQ.md) |
| **uv** | 可用原生归档、安装脚本、包管理器和容器。0.13.10 实际检查的 Linux musl 包只有 `uv` 和 `uvx` 两个文件。 | 本机 0.12.15 实测 `uv help run` 能提供详细帮助。官方 `--offline` 说明明确依赖本地可用的数据和缓存。离线启动成功之后，安装任务仍取决于所需包是否已准备好。[安装方式](https://docs.astral.sh/uv/getting-started/installation/) · [发布包](https://github.com/astral-sh/uv/releases/tag/0.13.10) · [命令参考](https://docs.astral.sh/uv/reference/cli/) |
| **OpenCode** | v2 官方下载页按架构、glibc/musl 和 x64 baseline 提供原生二进制，另提供安装脚本和包管理器入口。 | 本机 2.4.1 实测 `opencode run --help` 断网可读。官方把非交互调用和 JSON 事件输出写进命令参考。模型请求取决于对应提供方。旧 CPU 兼容性需要实测，已有用户报告 v2 baseline 在部分 x86-64-v1 CPU 上触发 `SIGILL`。[v2 下载](https://opencode.ai/docs/#cli) · [命令参考](https://opencode.ai/docs/cli/commands) · [用户报告](https://github.com/anomalyco/opencode/issues/60017) |
| **AWS CLI v2** | 官方提供预构建安装包，Linux 文档列出 glibc、groff 和 less 等使用条件。 | 文档核对显示 `--generate-cli-skeleton input` 可直接写出样例 JSON，无需发 API 请求。官方明确生成的 skeleton 随 CLI 版本变化。适合借鉴本地生成样例的交互方式。[安装说明](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) · [样例生成选项](https://docs.aws.amazon.com/cli/latest/reference/s3api/list-buckets.html) |
| **Google Workspace CLI** | 官方 `gwscli` 提供预构建二进制、安装脚本、独立文档资产和内嵌 Skill。 | 实测 `gwscli` 1.0.6.1026726559 的根帮助、`skills list` 和 `skills install --dir <临时目录>` 断网可用。干净目录下 `gwscli drive search_files --schema` 由于无法连接后端，以退出码 1 结束。Google 官方 `gwscli` 与社区的 `gws` 是两个项目。[官方安装和调用指南](https://developers.google.com/workspace/guides/workspace-cli) · [社区 CLI](https://github.com/googleworkspace/cli) |

另一个可复用的安装方式是 GitHub CLI 的预览功能 `gh skill install --from-local`。它从已经准备好的目录安装 Skill，支持 Codex 等宿主，适合作为用户可选的安装说明。Skill 的详细参考和模板可以跟随 `SKILL.md` 进入同一个目录，Agent 按任务读取。[GitHub CLI Skill 安装](https://cli.github.com/manual/gh_skill_install) · [Agent Skills 规范](https://agentskills.io/specification)

## 实例采用哪些 Agent 实践

- **按任务读取。** Agent Skills 将简短的使用条件放在 `SKILL.md`，把可按需读取的步骤和样例放在 `references/`、`assets/`。layouttk 实例包也用这种目录结构。抽层、裁片和核验共用一份合成版图。阅读所需任务即可开始。 [Agent Skills 规范](https://agentskills.io/specification) · [OpenAI 的 Skill 构建指南](https://developers.openai.com/plugins/build/skills)
- **给出可核验的完成条件。** Claude Code 建议给 Agent 一个能返回通过或失败的检查。layouttk 把验收条件写进每段任务，包括输出文件、单元和图层，或者窗口的实际尺寸和面积。核验示例同时演练相同和不同的交付。CI 执行指南原样列出的命令，断言 JSON 字段和退出码。 [Claude Code 的核验建议](https://code.claude.com/docs/en/best-practices#give-claude-a-check-to-run) · [OpenAI 的 Skill 评估实践](https://developers.openai.com/blog/eval-skills)
- **让实例与工具一起交付。** Google Workspace CLI 将 Skill 随工具交付，方便部署时取得一致版本。layouttk 用户可下载独立实例包，搭配 0.3.1 CLI，在内网使用同一批文件、提示词和命令。`inventory`、`query` 和 `verify` 的结构化结果让 Agent 可以引用证据。 [Google Workspace CLI](https://developers.google.com/workspace/guides/workspace-cli#install-packaged-agent-skills) · [GitHub CLI 的 JSON 示例](https://cli.github.com/manual/gh_help_formatting) · [下载 layouttk 实例包](https://zwh42.github.io/assets/files/layouttk-agent-examples.zip)

## layouttk 0.2.0 的断网审计

从 GitHub Release 的 macOS arm64 tar.gz 解包，在源码树外运行。档案包含程序和许可证。`--version`、根帮助和子命令帮助都能在网络被阻断时运行。现有 Linux 发布门禁另外在 Debian Wheezy 的 Linux 3.2.0-4-amd64 内核上限制 CPU 指令特性并执行版图工作流。[0.2.0 发行包](https://github.com/zwh42/layouttk/releases/tag/v0.2.0) · [打包脚本](../scripts/package_cli.py) · [Linux 发布门禁](../scripts/check_linux_baseline.py)

| 实测结果 | 对 Agent 的影响 |
| --- | --- |
| `create --help` 有 `<SPEC.json\|->` 和重网格参数，`clip --help` 有窗口参数，`verify --help` 有根选择和容差参数。 | 语法可发现。`create` 的必需键、版号、层对和值的单位要靠现有仓库 Skill 或手册找到。 |
| 给定示例后，`create`、`inventory`、`extract`、`verify` 和 `clip` 成功。 | `inventory`、`verify`、`clip` 有 `schema_version: 1` 报告。成功的 `create` 和 `extract` 没有 stdout，需要读回产物确认。 |
| `verify` 对相同版图返回退出码 0 和 `status: equal`，对裁去部分材料的版图返回退出码 1 和 `status: different`。空 stdin 的 `create` 也返回退出码 1，写诊断到 stderr，已有目标文件的字节保持一致。 | 调用方要同时读退出码和命令约定的输出。应在本机说明中列出各命令的输出和退出语义。 |

以下是可在 0.2.0 已有入口运行的最小实例。在空目录中运行，把解包得到的可执行文件放到 `PATH`。示例的层号与 datatype 为 `67/20`，窗口坐标用顶层整数 DBU。

```sh
layouttk create - chip.oas <<'JSON'
{"version":1,"name":"MASK","dbu_nm":1,"cells":[{"name":"TOP","elements":[{"kind":"rectangle","layer":[67,20],"corner1":[0,0],"corner2":[100,40]}]}]}
JSON
layouttk inventory chip.oas --top TOP --layer 67/20
layouttk extract chip.oas metal.gds --top TOP --layer 67/20
layouttk verify chip.oas metal.gds --left-top TOP --right-top TOP
layouttk clip chip.oas roi.oas --top TOP --layer 67/20 --window=0,0,80,35
```

[中文命令行手册](zh-CN/command-line.md) · [英文命令行手册](en/command-line.md) · [仓库 Skill](../.agents/skills/layouttk/SKILL.md) · [CLI 实现](../src/bin/layouttk.rs)

## 建议的发布顺序

| 顺序 | 交付项 | 可验收结果 |
| --- | --- | --- |
| **P0 · 裸二进制可用** | 在 `--help` 里提供任务入口。`create --help` 附最小有效 JSON，`inventory`、`extract`、`clip`、`verify` 各附一条局部示例。说明哪些坐标用 DBU、窗口属于哪个坐标空间、`--layer` 如何重复。 | 只给可执行文件和任务，Agent 看完本机帮助后可自行构造输入，在空目录生成、筛层、裁片和核验。保留已有参数、stdout、stderr 和退出行为。 |
| **P0 · 归档可导入内网** | 平台归档带许可证、简体中文和英文的离线快速入门、示例 `rectangle.json`、`skills/layouttk/SKILL.md` 及其本地引用。Release 用固定版本下载地址和 `SHA256SUMS` 标识可预取的文件，正文给出解包和首个命令。借鉴 ripgrep 的包内使用手册，详细 man page 可随需求增加。 | 归档可预先下载、校验并导入内网。从内网制品库取得归档后，只要解包即可操作。复制 Skill 目录到支持的宿主后，相关资料可从本机读取。只复制二进制时使用 P0 本机帮助。 |
| **P1 · 本地机器可读契约** | 候选命令 `layouttk schema create` 输出当前 `create` 输入的 JSON Schema，候选 `layouttk describe --json` 输出当前二进制的命令、参数、默认值、单位、输出类型与退出约定。优先解决 `create`，按实际消费需求增补报告 schema。 | 在无网、无缓存环境返回静态 JSON。命令定义从现有 Clap 配置构建，输入契约与实现同版并用正反例核对。工具版本、`create` 的输入 `version` 和 JSON 报告的 `schema_version` 各自有清晰含义。已有 `check --json` 等接口保持兼容。正数 DBU、窗口方向、引用解析和 GDSII/OASIS 可表示性等跨字段约束由现有执行校验决定。 |
| **P2 · 按需安装 Skill** | 如果只部署一个文件的用户仍需要宿主自动发现，再考虑仿照 `gwscli` 从二进制导出同版本 Skill。归档版先提供目录复制或 `gh skill install --from-local` 的说明。 | 安装由用户显式触发，只写指定目录。Skill 从 `layouttk --version` 和本地帮助开始，覆盖抽层、裁片、核验，并说明何时使用 Python。 |

**发布渠道的取舍。** GitHub Release 的独立归档覆盖无网搬运与旧 Linux。Homebrew 适合联网安装。PyPI 和 Release wheel 服务 Python 调用者，离线安装说明可用 `pip install --no-index --no-deps /path/to/wheel` 并注明 Python 与平台要求。`.deb`、`.rpm`、WinGet 或 OCI 镜像可以服务已有这些部署渠道的组织，排在可迁移归档之后。旧 Linux 的 CLI 资产继续用 CPU 指令集、内核实测和链接方式描述兼容范围。[现有 CLI 安装说明](zh-CN/command-line.md) · [现有发行资产](https://github.com/zwh42/layouttk/releases/tag/v0.2.0)

## 发布回归如何验收

1. **测试实际归档。** CI 从待发布归档解包，在源码树外、无网络且无预热缓存的环境运行。安装目录只读，产物写到独立目录。调用 PATH 只暴露 CLI 和必要系统命令，收集测试结果的程序放在测试驱动侧。至少覆盖 Linux baseline、macOS 和 Windows 的各自归档。记录版本、SHA-256 与二进制、归档大小。
2. **测试发现到执行。** 从 `--help` 找到 `create`，用帮助中提供的 JSON 经 stdin 生成 OASIS，清点目标层，抽层写出 GDSII，比较两文件，再裁出目标窗口并读回。用 CI 的独立读器核对图层与几何。测试驱动可读取报告并断言状态。
3. **测试错误和契约。** 覆盖无效 JSON、文件不存在、网格或几何不同与写入失败。检查退出码、stdout、stderr 和原目标文件。若增加 schema 入口，自动验证示例符合发布的 schema，并运行能穿透 schema 检查、由内核拒绝的反例。
4. **测试 Skill 和版本同步。** 在只具备发行目录的环境检查 Skill 中的相对链接，运行归档内两种语言的示例。以同一标签生成资产和网页示例。GitHub Pages、Release 正文和 `llms.txt` 给出在线入口，离线环境通过发行包取得同版本说明。
5. **在内网做一次 Agent 试用。** 关闭公网出口，仅给 Agent 宿主开放内网模型端点。使用本地 Skill 或 `--help`，让 Agent 从自然语言任务出发，抽取指定层、裁片并交付核验报告。用固定的版图样本和预期结果判断是否完成。CLI 的全断网回归作为确定性门禁，内网试用另外记录宿主、模型、工具版本和失败步骤。
6. **请版图工程师试用入门。** 给一份样本和解包后的中英文指南，请平时较少写脚本的工程师独立提取指定层，在 KLayout 中核对输出。记录无法判断该替换什么、文件生成在哪里或如何确认结果的步骤，并修订说明。
