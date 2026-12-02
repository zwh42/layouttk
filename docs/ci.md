# 三个平台的 Python wheel 验证

推送到 `main`、提交拉取请求，或在 GitHub Actions 手动运行 **CI**，都会在三台 GitHub 托管的机器上分别构建和安装 wheel。普通分支推送不会向注册表上传文件。点开某次运行的 **Summary**，可以看到各平台的 wheel 文件名、SHA-256、实际依赖版本、测试通过数和跳过原因。[CI 运行记录](https://github.com/zwh42/layouttk/actions/workflows/ci.yml)

| 平台和架构 | 安装测试解释器 | NumPy | PyTorch 2.15.0 来源 |
| --- | --- | --- | --- |
| Ubuntu 24.04 x86_64，manylinux_2_28 | CPython 3.11 | 1.26.4 | PyTorch CPU wheel 索引 |
| macOS 15 arm64 | CPython 3.13 | 2.4.6 | PyPI |
| Windows Server 2025 x64 | CPython 3.13 | 2.4.6 | PyTorch CPU wheel 索引 |

## 首次通过记录

2026 年 11 月 28 日，提交 [`ecc0b59`](https://github.com/zwh42/layouttk/commit/ecc0b59b9d70be2f85e02bcc8dafb836917102e6) 在三台托管运行器上完成了 wheel 构建、安装及互操作测试。三项作业均通过，运行产物中的三个 wheel 与一个 sdist 也通过了汇总检查。[本次完整运行与产物](https://github.com/zwh42/layouttk/actions/runs/46154546262)

| 托管运行器 | 安装、GDSII/OASIS 互读、NumPy/PyTorch 测试 |
| --- | --- |
| Linux x86_64 | [通过，查看 Linux 日志](https://github.com/zwh42/layouttk/actions/runs/46154546262/job/141008190427) |
| macOS arm64 | [通过，查看 macOS 日志](https://github.com/zwh42/layouttk/actions/runs/46154546262/job/141008190486) |
| Windows x64 | [通过，查看 Windows 日志](https://github.com/zwh42/layouttk/actions/runs/46154546262/job/141008190484) |

## 测试如何判定通过

每个平台从当前提交构建一个 `cp311-abi3` wheel，直接从本地文件安装。检查脚本核对 pip 记录的归档摘要和实际加载的扩展模块，然后从临时目录用隔离模式运行仓库的完整 Python 测试。当前测试依赖 gdstk、KLayout、NumPy、PyTorch 和用于 PNG 验证的 Pillow。缺少任一依赖或跳过任一必需测试，作业都会失败。[工作流](../.github/workflows/ci.yml) · [检查脚本](../scripts/check_wheel.py)

- **GDSII 和 OASIS**。用 gdstk、KLayout 写入，layouttk 读取并写回，再由独立读取器核对几何、单位、层级、属性和阵列。也覆盖 layouttk 主动建库后由两种工具读取。[互读测试](../tests/test_interop.py) · [属性和阵列往返](../tests/test_properties_repetitions.py)
- **NumPy 和 PyTorch**。验证整数顶点与索引、CPU 缓冲区共享与显式复制、对象释放后的所有权、DLPack 和实际几何运算。三平台均执行 CPU 测试。若运行器有可用的 CUDA 或 MPS 设备，还会测试显式设备往返。[数组测试](../tests/test_arrays.py) · [Python 工作流](en/python-workflows.md)
- **gdspy 兼容性对照**。Linux 另安装 gdspy 1.6.13，执行依赖它的历史行为对照。macOS、Windows 上这些测试可因缺少 gdspy 跳过。每个平台均在摘要中列出实际跳过数。
- 三个平台全部通过后，`distributions` 作业检查最终集合，要求三个不同平台的 wheel 和一个 sdist，并核对包名、版本、ABI、许可证文件及元数据。[发行件检查](../scripts/release.py)

## 下载并复现

从通过的运行页面下方的 **Artifacts** 下载本机平台对应的 `py-<target>` 压缩包，解压可获得 wheel。核对文件摘要后，在干净的环境中用 pip 直接安装文件。要重跑完整核验，请检出该运行的提交，在仓库根目录按上表安装 Python 和依赖。以下以 macOS 为例，将路径换成实际下载的文件。

```sh
python -m venv .venv
. .venv/bin/activate
wheel=/path/to/layouttk-0.1.0-cp311-abi3-macosx_11_0_arm64.whl
python -m pip install --no-index --no-deps "$wheel"
python -m pip install pytest gdstk==1.0.2 klayout==0.30.14 numpy==2.4.6 torch==2.15.0 Pillow==13.0.0
python -I scripts/check_wheel.py "$wheel"
```

Linux 和 Windows 的 PyTorch 从官方 CPU 索引安装。Linux 上另安装 gdspy 并向脚本传入 `--require-gdspy`。命令和工具链版本以该提交的工作流为准。PyPI、crates.io 的首次设置和发布标签规则见[发布指南](releasing.md)。

## 提交代码前核对文档

在每个克隆中运行一次 `git config --local core.hooksPath .githooks`，启用仓库里的 `commit-msg` 钩子。它用 Python 3.11 或更新版本检查已暂存的代码和打包改动，列出中英文手册与 README 的变化，核对两个 README 中的快速入门代码，并检查线上中英文首页和 `llms.txt`。

检查是否影响公开 API、CLI 参数、安装或示例后，在提交说明的空行后添加一行核对记录。

```text
Docs-Review: manuals=updated readmes=updated site=release 中英文已补充掩模 API。站点发布时补上示例集入口。
```

暂存了对应手册或 README 改动时填 `updated`。代码改动对该部分没有影响时填 `unchanged`。线上内容可以沿用时填 `site=unchanged`。站点要等发布同步或当时无法联网核验时，填 `site=release` 并记录需要补查的内容。发布前核对站点仓库的 `_pages/layouttk.md`、`_pages/layouttk-en.md` 和 `_pages/layouttk-llms.txt`。[发布验证](releasing.md)
