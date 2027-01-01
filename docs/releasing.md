# 发布 layouttk

Cargo 和 Python 的发布版本都取自 `Cargo.toml` 的 `package.version`。推送与该版本完全匹配的标签，例如 `v0.1.0`，会按发布说明中选定的渠道发布。Python 发行物包含一个 sdist，以及以下五个常规 CPython 3.11+ 的 `abi3` wheel。

推送标签前先运行 `python3 scripts/release.py tag v0.13.0 --targets`，把示例版本换成本次版本并核对目标。仅发布 GitHub 全套下载时，在 `docs/release-notes/v<版本>.md` 第一行写 `<!-- release-targets: github -->`。省略标记或写 `<!-- release-targets: all -->` 将同时发布到 crates.io、PyPI 和 MCP Registry。

仅发 GitHub 时仍运行所有平台的构建、测试、打包预演、本地 Rust 文档检查、线上首页和 SHA-256 核对，跳过注册表上传、注册表回查及 docs.rs 线上检查。版本化资料链接到对应 GitHub 标签。MCPB 附五个已验证的 wheel。uv 只从包内目录解析 layouttk，其他依赖仍使用已配置的软件包源。

在构建机上对解压的 CLI 和随附的 Rust 引擎运行 `python3 scripts/check_native_deps.py 可执行文件`。脚本检查 macOS 的每个架构、Windows 的 DLL 导入表，或 Linux 的程序头及动态段。可运行 `python3 scripts/test_native_deps.py` 回归验证。

| 平台 | 架构 | CI 安装测试 |
| --- | --- | --- |
| Linux，glibc 2.28 及以上 | x86_64 | CPython 3.11 |
| Linux，glibc 2.28 及以上 | arm64 | CPython 3.11 |
| macOS | x86_64 | CPython 3.11 |
| macOS | arm64 | CPython 3.13 |
| Windows | x64 | CPython 3.13 |

独立桌面查看器按平台构建。Desktop 工作流对共享引擎运行 Rust 测试，分别解压 macOS 通用与 arm64、Windows x64、Linux x86_64 与 arm64 归档，检查应用签名或运行示例。macOS 采用本地临时签名，Windows 包未签名。Linux 还需安装 GTK 4 和系统 Python 依赖。桌面产物与 CLI、Python 包各自分发。

每个平台都会执行 gdstk、KLayout、NumPy 和 PyTorch 测试。测试范围、运行摘要和下载步骤见[三平台 wheel 验证](ci.md)。

## 发布前验证

1. 更新 `Cargo.toml`、`Cargo.lock` 和英文文档中指向本版本的链接。运行 `cargo doc --locked --no-deps` 和 `python3 scripts/check_docs.py` 验证这些链接。依赖有变化时运行 `python scripts/license_notices.py`，将更新后的许可证汇编一起提交。
2. 在准备发布的提交上运行 GitHub Actions 的 **CI**。`main` 分支推送和拉取请求会自动运行，也可在 Actions 中点 **Run workflow**。CI 使用 Rust 1.100.1 构建发行包，并在最低支持版本 Rust 1.95 上独立运行测试。检查项还包括格式、Clippy、Rust 与 CLI 测试、RustSec 依赖公告、许可证汇编以及 `cargo publish --locked --dry-run`。它还会从 sdist 构建并导入扩展，在五个目标平台安装各自产出的 wheel，用 gdstk 和 KLayout 做双向互读，并检查 Python 元数据、平台标签及发行包内的许可证文件。运行产物可从 Actions 下载。[Cargo 发布检查](https://doc.rust-lang.org/cargo/commands/cargo-publish.html)
3. 本地可用 `python3 scripts/release.py tag v0.1.0` 核对标签。将示例版本替换为待发布版本。Python 需要 3.11 或以上。

打标签前核对中英文 README 和手册中受版本影响的接口、安装说明和示例。CI 会构建两种语言的 HTML 手册，并用构建出的 wheel 运行中英文 Python 入门示例。项目主页和 `llms.txt` 由独立的站点仓库部署，按版本更新两者的介绍和文档链接，首页的 Python 和 CLI 示例以[中文快速入门](quick-start.zh-CN.md)为准。[项目主页](https://zwh42.github.io/layouttk/) · [站点仓库](https://github.com/zwh42/zwh42.github.io)

Dependabot 每周检查 Cargo 依赖和已固定提交的 GitHub Actions。合入依赖更新前，按第一步刷新许可证汇编。RustSec 检查在每次 CI 运行时读取最新公告库；升级其 CLI 时，应同步更新工作流中的版本和官方 Linux 归档的 SHA-256。[Dependabot 配置](https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-options-reference) · [RustSec cargo-audit](https://github.com/rustsec/rustsec/releases/tag/cargo-audit%2Fv0.23.0)

只从 `zwh42/layouttk` 发布。推送新版本标签前，核对两个注册表的受信任发布者设置和目标提交。保留历次发布的原始标签。

## 两个注册表的首次设置

在 GitHub 仓库 Settings → Environments 创建 `pypi` 和 `crates-io`。为这两个环境选择允许部署的标签模式 `v*`。仓库规则集可以限制谁有权创建、修改及删除这些标签。[GitHub 环境设置](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments)

| 字段 | PyPI | crates.io |
| --- | --- | --- |
| 项目 | `layouttk` | `layouttk` |
| GitHub 仓库 | `zwh42/layouttk` | `zwh42/layouttk` |
| 工作流文件名 | `release.yml` | `release.yml` |
| GitHub 环境名 | `pypi` | `crates-io` |

**PyPI**　在账户的 Publishing 页面为新项目添加上表中的 pending publisher。首次通过 OIDC 上传后，PyPI 自动创建项目并启用后续发布。登记和首次上传之间，项目名仍可被他人注册。已有项目则从项目的 Publishing 页面添加发布者。[PyPI 首次发布](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/) · [已有项目的发布设置](https://docs.pypi.org/trusted-publishers/adding-a-publisher/)

**crates.io**　先验证维护者账户的邮箱。新 crate 的首次上传需要一次性使用账户 API token。在 CI 已通过的精确提交上，用干净检出和与 CI 相同的 Cargo 版本执行以下命令。运行 `cargo login` 时在交互提示中输入 token。正式上传前可将本机生成的 `.crate` 与该提交 CI 的 `rust-crate` 产物按 SHA-256 核对。[Cargo 首发说明](https://doc.rust-lang.org/cargo/reference/publishing.html) · [crates.io 官方首发要求](https://blog.rust-lang.org/2025/07/11/crates-io-development-update-2025-07/)

```sh
rustup toolchain install 1.100.1 --profile minimal
cargo +1.100.1 publish --locked --dry-run
cargo +1.100.1 package --locked --no-verify
cargo +1.100.1 login
cargo +1.100.1 publish --locked
cargo +1.100.1 logout
```

首次上传成功后，撤销这枚 token，进入该 crate 的 Trusted Publishing 设置，登记上表中的仓库、工作流和环境。可进一步启用仅允许 Trusted Publishing。之后所有版本都由发布任务换取短时凭据。[crates.io Trusted Publishing](https://blog.rust-lang.org/2025/07/11/crates-io-development-update-2025-07/) · [短时凭据 Action](https://github.com/rust-lang/crates-io-auth-action)

## 推送标签与恢复中断

确认上述发布条件就绪后，从通过 CI 的提交推送标签。以下命令会触发正式发布。

```sh
git tag -a v0.1.0 -m "layouttk 0.1.0"
git push origin v0.1.0
```

Release 工作流会在标签提交上重新运行完整 CI。全渠道发布时，独立 CLI 和桌面查看器在三个系统上通过打包检查后发布 Rust crate，检查 docs.rs 上对应版本的英文文档后再向 PyPI 上传。PyPI 直接使用该次 CI 测过的 wheel 和 sdist；crates.io 任务用同一工具链重新打包，逐字节比对 CI 的 `.crate` 后上传。两个发布任务分别在各自的 GitHub 环境中取得 OIDC 权限。[PyPI 发布 Action](https://github.com/pypa/gh-action-pypi-publish)

所选渠道的前置检查通过后，`audit-homepage` 会比较线上首页与发布标签的 Python 和 CLI 示例。本地可运行 `python3 scripts/check_docs.py --homepage`。若首页示例不一致，检查站点仓库的部署，部署完成后重跑该任务。发布收尾时，核对 Read the Docs 的发布版本、中英文入口，以及线上站点文案和 `llms.txt` 的链接。[Read the Docs](https://layouttk.readthedocs.io/)

某一端失败时，修复环境或注册表配置，然后在**原运行**选择 **Re-run failed jobs**。这样会使用同一标签提交和已成功构建的文件。crates.io 已有相同版本时，工作流要求已发布归档与本地 SHA-256 相同。PyPI 支持补传缺失文件，随后逐一比对发布件的 SHA-256。任何已撤回的同名文件或校验和冲突都会报错。调查确认需要更换公开内容时，递增版本并创建新标签。[GitHub 重跑语义](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs) · [PyPI 文件摘要 API](https://docs.pypi.org/api/json/)

GitHub Release 由 `github-release` 作业创建，并附上 Python wheel、Python 与 Rust 源码包、五个独立 CLI、桌面应用和安装包、离线包、Skill、MCPB、server.json、npm 压缩包和 SHA-256 校验清单。重跑时复用摘要相同的附件。若提供 `docs/release-notes/v<VERSION>.md`，则使用该文件中的双语更新说明。

独立 CLI 上线后，用已发布的归档摘要更新默认分支的 Homebrew formula，验证 tap 安装的版本。为现有 Release 补发独立 CLI 时，运行 **Attach CLI to an existing release** 并指定已发布的版本标签。

## 验证离线查看器

修改查看器后，在独立环境安装新构建的 wheel，构建 release 版 CLI。安装 Playwright 和测试用浏览器后，在仓库根目录运行 `node scripts/check_viewer.cjs target/release/layouttk`。再设置 `BROWSER=webkit`，运行一次。脚本打开本地 HTML，禁用剪贴板，核对中英文切换、远离原点的小单元（坐标超过 2⁵³ DBU）和框选结果，并用复制的图层和坐标实际导出 SVG。最终用户无需安装测试工具。

Windows 截图检查可在运行 `--smoke-test` 前把 `LAYOUTTK_UI_CAPTURE` 指向新建的空目录。截图包含当前版图。在 CI 中仅使用随附的公开样例。

## 校验离线包和 MCP 发布

用 `python scripts/package_skill.py --check` 检查 CLI 与 wheel 内置的 Skill。把 CI 通过的桌面、CLI、wheel、sdist 与 crate 产物下载到空的 dist 目录。安装对应 wheel 的 MCP 依赖以及 Git、npm 和 uv，构建双语手册后运行 `python scripts/stage_release.py dist --docs target/sphinx`。脚本核对文件集合，离线安装 npm 包，验证 CLI 内置的 Skill，启动只读 MCPB 并生成完整离线 ZIP。最终 30 份附件用 `python scripts/stage_release.py dist --check` 检查，另核对 `SHA256SUMS`。

GitHub Release 公开后，`mcp-registry` 作业先比对公开扩展的指纹，再通过 GitHub OIDC 注册 `io.github.zwh42/layouttk`。重试时只接受内容一致的已生效版本。PyPI 公开后再用 `python -I scripts/check_mcp.py dist/*.mcpb` 从空环境运行，不加 `--wheels`，核对服务发现、版本和权限。下节的 npm 仓库审批与提供下载的 tgz 是两个步骤。

## 发布 npm 命令行包

优先使用正式版的 `layouttk-<version>.tgz` 附件。用 `SHA256SUMS` 核对摘要，将 `archive` 设为下载的文件名，从下方的 `npm exec` 开始执行。批准前在空目录运行 `npm stage download STAGE_ID`，逐字节比对暂存包和已核验的附件。

若需重新打包，将 GitHub Release 的五个 CLI 压缩包和已核验的 `SHA256SUMS` 放在 `dist/cli`。从仓库根目录执行以下命令，输出目录须为新目录。版本号由脚本读取 Cargo.toml。

```sh
python3 scripts/package_npm.py dist/cli dist/npm
cd dist
archive=$(npm pack ./npm --ignore-scripts)
npm exec --yes --package="./$archive" -- layouttk --version
npm stage publish "./$archive" --access public
npm stage list
```

待 npm 校验结束后，用 `npm stage view STAGE_ID` 核对版本、标签和文件摘要，再运行 `npm stage approve STAGE_ID` 完成双重验证。将 `STAGE_ID` 替换成暂存 ID。使用 `npm view layouttk version dist.shasum` 核对公开结果，并在空目录中用 `npx layouttk --version` 验证安装。

## 核对上传结果并清理构建产物

1. 记录版本标签、提交和工作流编号。比对 GitHub Releases、crates.io、PyPI、npm 和 MCP Registry 公布的版本与摘要。核对 Homebrew 安装版本、Skill 压缩包、官网和稳定版中英文手册。任何必需的上传仍在进行、失败或结果未确认时，保留本地构建产物。
2. 全部核对通过后，根据构建配置和上传清单确认归属，先排除受版本控制或正在使用的文件。清理已替换的安装包、核验过的下载副本、中间产物和项目专属构建缓存。保留源码、签名材料、共享缓存、使用中的文件及回滚或排错仍需的归档和调试符号。
3. 复查可用空间，记录跳过的文件和原因。用户要求清理 GitHub Actions 时，逐项核对仓库、运行编号、产物名称和 ID，保留运行中任务的文件与每种目标的最新成功构建。保留工作流历史、标签和正式发布附件。
