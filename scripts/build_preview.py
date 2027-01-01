"""Assemble the offline release catalogue from local, release-tested archives.

No network access, signing or publication. Use a separate staging directory
with desktop/, cli/, python/ and source/ populated for the five targets.
"""

import argparse
import base64
import hashlib
import json
import re
import shutil
import tomllib
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "Cargo.toml").read_text(encoding="utf-8"))["package"]["version"]
ASSETS = ROOT / "docs/downloads"
FIXTURES = ROOT / "tests/fixtures/public_layouts"
PORTS = "splitter/splitter.svg"


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def copy_assets(out, docs):
    """Copy the same examples, licenses, and screenshots as the bilingual guide."""
    for name in ("examples", "examples/licenses", "assets", "agent", "checks"):
        (out / name).mkdir(exist_ok=True, parents=True)
    if docs:
        dst = out / "docs"
        if dst.exists():
            raise ValueError(f"Use a fresh docs destination or omit --docs: {dst}")
        shutil.copytree(docs, dst, ignore=shutil.ignore_patterns(".doctrees", ".buildinfo"))
    for name in ("README.md", "sky130-inv.gds", "openebl-mzi.oas",
                 "licenses/SKY130-Apache-2.0.txt", "licenses/SiEPIC-MIT.txt"):
        shutil.copyfile(FIXTURES / name, out / "examples" / name)
    for name in ("splitter", "vertex", "instance"):
        for path in (ASSETS / name).iterdir():
            if path.is_file():
                dest = out / "examples" / name / path.name
                dest.parent.mkdir(exist_ok=True)
                shutil.copyfile(path, dest)
    for lang in ("", "-zh"):
        for image in ("svg-clip-desktop", "polygon-editor", "instance-editor"):
            shutil.copy(ROOT / f"docs/images/{image}{lang}.png", out / "assets")
    for name in ("favicon.png", "lockup-light.svg", "lockup-dark.svg"):
        shutil.copy(ROOT / "brand" / name, out / "assets")
    shutil.copy(ASSETS / "layouttk-agent-examples.zip", out / "agent")
    for name in ("benchmark.md", "benchmark-m4.json", "benchmark-layers-m4.jsonl", "benchmark-3d-m4.jsonl"):
        shutil.copy(ROOT / "desktop" / name, out / "checks")
    for name in ("LICENSE", "NOTICE", "THIRD-PARTY-LICENSES.txt"):
        shutil.copy(ROOT / name, out)
    shutil.copytree(ROOT / "licenses", out / "licenses", dirs_exist_ok=True)
    stylesheet = (ROOT / "docs/en/_static/layouttk.css").read_text(encoding="utf-8")
    css = stylesheet.split("\nbody, h1,", 1)[0] + "\n" + Path(__file__).with_name(
        "preview.css"
    ).read_text(encoding="utf-8")
    (out / "assets/preview.css").write_text(css, encoding="utf-8", newline="\n")


def sample_svg():
    """Embed only our verified exporter output. Never accept a user-provided SVG."""
    svg = ASSETS / PORTS
    report = json.loads((ASSETS / "splitter/review.json").read_bytes())
    if checksum(svg) != report["svg_sha256"]:
        raise ValueError("The SVG differs from the checked example")
    tree = ElementTree.parse(svg)
    allowed = {"svg", "title", "defs", "clipPath", "rect", "path", "g", "text"}
    for el in tree.iter():
        if el.tag.rsplit("}", 1)[-1] not in allowed:
            raise ValueError(f"Unexpected sample element {el.tag}")
        for attr in el.attrib:
            key = attr.rsplit("}", 1)[-1].casefold()
            if key.startswith("on") or key in {"href", "style"}:
                raise ValueError(f"Unexpected sample attribute {attr}")
    controls = []
    for layer, datatype in report["layers"]:
        name = f"layer-{layer}-{datatype}"
        node = tree.find(f".//*[@id='{name}']")
        color = node.get("fill", "") if node is not None else ""
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", color):
            raise ValueError(f"Missing color for {name}")
        controls.append(
            f'<label><input type="checkbox" checked aria-controls="{name}" '
            f'style="accent-color:{color}">{layer}/{datatype}</label>'
        )
    bounds = ",".join(map(str, report["window"]))
    if tree.getroot().get("data-window-dbu", "").split() != bounds.split(","):
        raise ValueError("SVG window differs from the example report")
    return svg.read_text(encoding="utf-8"), "".join(controls), bounds


class Links(HTMLParser):
    """Check local targets and anchors on both pages before computing digests."""

    def __init__(self, out):
        super().__init__()
        self.out = out
        self.ids = set()
        self.refs = set()

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key == "id":
                if value in self.ids:
                    raise ValueError(f"Duplicate HTML id {value}")
                self.ids.add(value)
            if key == "aria-controls":
                self.refs.add(value)
            if key in ("src", "href", "srcset"):
                u = urlsplit(value)
                path = (self.out / unquote(u.path)).resolve()
                if u.scheme or u.netloc or not path.is_relative_to(self.out):
                    raise ValueError(f"Unexpected external reference {value}")
                if u.path and u.path != "SHA256SUMS" and not path.is_file():
                    raise ValueError(f"Missing {value}")
                if not u.path:
                    self.refs.add(u.fragment)

    def close(self):
        super().close()
        if self.refs - self.ids:
            raise ValueError(f"Unknown anchors {self.refs - self.ids}")


def page(out, zh):
    def t(cn, en):
        return cn if zh else en

    def file(folder, pattern, label, size=True):
        paths = sorted((out / folder).glob(pattern))
        if len(paths) != 1 or not paths[0].is_file():
            raise ValueError(f"Expected one file for {folder}/{pattern}, got {paths}")
        path = paths[0]
        mib = path.stat().st_size / 2**20
        unit = f"{mib:.1f} MiB" if mib >= 1 else f"{max(1, round(mib * 1024))} KiB"
        info = f"<small>{unit}</small>" if size else ""
        return f'<a download href="{escape(path.relative_to(out).as_posix())}">{escape(label)}{info}</a>'

    def desktop(platform, arch, note, *files):
        links = "".join(file("desktop", pattern, label) for label, pattern in files)
        return (f'<div class="product"><div><strong>{platform}</strong><small>{arch}</small></div>'
                f'<p>{note}</p><div class="links">{links}</div></div>')

    def tools(label, cpu, target, wheel):
        cli = file("cli", f"layouttk-{VERSION}-{target}.*", "CLI")
        whl = file("python", f"layouttk-*-cp311-abi3-{wheel}.whl", "Wheel")
        return (f'<div class="product"><div><strong>{label}</strong><small>{cpu}</small></div>'
                f'<code>{target}</code><div class="links">{cli}{whl}</div></div>')

    mac = f"layouttk-{VERSION}-macos-universal"
    win = f"layouttk-{VERSION}-windows-x64"
    tar = "layouttk-desktop-linux-"
    render_desktop = "".join((
        desktop("macOS 15+", t("Apple 芯片与 Intel", "Apple silicon and Intel"),
                t("打开 DMG，将应用拖到“应用程序”。", "Open the DMG and drag layouttk to Applications."),
                ("DMG", mac + ".dmg"), ("PKG", mac + ".pkg"), ("ZIP", "layouttk-desktop-macos-universal.zip")),
        desktop("Windows", "x64",
                t("为当前用户安装，或解压 ZIP 后启动 Layouttk.exe。",
                  "Install for your user, or extract the ZIP and launch Layouttk.exe."),
                ("EXE", win + "-setup.exe"), ("ZIP", "layouttk-desktop-windows-x64.zip")),
        *[desktop("Ubuntu 24.04", arch + " · GTK 4", "<code>sudo apt install ./FILE.deb</code>",
                  ("DEB", f"*_{suffix}.deb"), ("TAR.GZ", tar + target + ".tar.gz"))
          for arch, suffix, target in (("x86_64", "amd64", "x86_64"), ("ARM64", "arm64", "aarch64"))],
        desktop("Enterprise Linux 8", "x86_64 · GTK 3", "<code>sudo dnf install ./FILE.rpm</code>",
                ("RPM", "*.el8.x86_64.rpm"), ("TAR.GZ", tar + "el8-x86_64.tar.gz")),
    ))
    render_tools = "".join((
        tools("macOS", "Apple silicon", "aarch64-apple-darwin", "macosx_*_arm64"),
        tools("macOS", "Intel", "x86_64-apple-darwin", "macosx_*_x86_64"),
        tools("Windows", "x64", "x86_64-pc-windows-*", "win_amd64").replace(
            "x86_64-pc-windows-*", "x86_64-pc-windows"),
        tools("Linux", "x86_64", "x86_64-unknown-linux-musl", "manylinux_2_28_x86_64"),
        tools("Linux", "ARM64", "aarch64-unknown-linux-musl", "manylinux_2_28_aarch64"),
    ))
    svg, controls, bounds = sample_svg()
    docs = t("docs/zh-CN", "docs")
    lang = t("zh-CN", "en")
    suffix = t("-zh", "")
    language = t('<a href="index-en.html" lang="en" hreflang="en">English</a>',
                 '<a href="index.html" lang="zh-CN" hreflang="zh-CN">简体中文</a>')
    title = t("查看与编辑 GDSII 和 OASIS 版图", "View and edit GDSII and OASIS layouts")
    intro = t("框选一块芯片区域，把可见图层存进同一张 SVG。选中多边形，按 Q 精确修改每个顶点的坐标。",
              "Drag a box to export visible layers in one SVG. Select a polygon and press Q to edit its vertex coordinates.")
    headline = t("GDSII 和 OASIS<br>版图查看与编辑", "View and edit<br>GDSII and OASIS")
    ink = t("选择安装包", "Choose an installer")
    open_help = t("查看操作手册", "Read the manual")
    view = t("SiEPIC 分光器", "SiEPIC splitter")
    layers = t("切换图层", "Toggle layers")
    clip_label = t("下载原始三层 SVG", "Download all three layers as SVG")
    selection = t("下载可见层 SVG", "Download visible layers as SVG")
    clip_description = t("选区坐标，可粘贴到桌面应用", "Bounds for the desktop app")
    clear = t("图层已全部隐藏", "All layers hidden")
    count = t("层可见", "layers visible")
    native = t("桌面安装包", "Desktop downloads")
    lab = t("用真实版图试一遍", "Try two public layouts")
    toolkit = t("命令行、Python 和 Agent", "Command line, Python and agents")
    source = file("source", f"layouttk-{VERSION}-source.zip", t("完整源码", "Full source"))
    crate = file("source", f"layouttk-{VERSION}.crate", "Rust crate")
    sdist = file("source", "layouttk-*.tar.gz", "Python sdist")
    skill = file("agent", "layouttk-agent-examples.zip", t("下载 Skill 和练习", "Download Skill and exercises"))
    mcp = file("agent", f"layouttk-{VERSION}.mcpb", "MCPB · uv")
    npm = file("agent", f"layouttk-{VERSION}.tgz", "npm · CLI")
    # A file:// tab may navigate to local XML instead of honoring a download.
    # Supply the exact source bytes for these small, text-based downloads.
    xml = {
        Path(p).name: base64.b64encode((ASSETS / p).read_bytes()).decode("ascii")
        for p in (PORTS, "splitter/ports.lyp", "vertex/change.lyrdb")
    }
    # Native controls also work with keyboards, screen readers and touch.
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="{intro}">
<meta name="color-scheme" content="light dark">
<title>layouttk · {title}</title>
<link rel="icon" href="assets/favicon.png">
<link rel="stylesheet" href="assets/preview.css">
</head>
<body>
<header>
<a class="brand" href="#main"><picture>
<source media="(prefers-color-scheme: dark)" srcset="assets/lockup-dark.svg">
<img src="assets/lockup-light.svg" width="164" height="37" alt="layouttk">
</picture></a>
<nav>
<a href="#install">{t("安装包", "Install")}</a>
<a href="#try">{t("实操示例", "Examples")}</a>
<a href="#tools">{t("开发工具", "Tools")}</a>
{language}
</nav>
</header>
<main id="main">
<section class="hero">
<div class="intro">
<span class="note">{t("离线发行包", "Offline release")} · {VERSION}</span>
<h1>{headline}</h1>
<p>{intro}</p>
<div class="actions">
<a class="primary" href="#install">{ink}</a><a href="{docs}/desktop.html">{open_help}</a>
</div>
</div>
<figure>
<div class="board">
<div class="row">{view}<span>55 × 30 µm</span></div>
<div role="img" aria-label="{view}">{svg}</div>
<div class="tools" role="group" aria-label="{layers}" hidden>
{controls}
<output aria-live="polite"></output>
</div>
</div>
<figcaption class="row">
<label class="bounds">DBU <input id="bounds" readonly value="{bounds}" size="{len(bounds)}"
  aria-label="{clip_description}" title="{clip_description}"></label>
<a id="original" download href="examples/{PORTS}">{clip_label}</a>
<button type="button" id="save" hidden>{selection}</button></figcaption>
</figure>
</section>
<section id="install">
<div class="row"><h2>{native}</h2><a href="SHA256SUMS">{t("核对 SHA-256", "Verify SHA-256")}</a></div>
<p class="lead">{t("桌面版自带引擎。安装包无发行者签名或 Apple 公证。打开大文件时可按 ⌘⇧L 或 Ctrl+Shift+L 选择部分图层，只读查看并导出 SVG。",
                    "The desktop app bundles its engine. Installers lack publisher signing and Apple notarization. For large files use ⌘⇧L or Ctrl+Shift+L to open selected layers for review and SVG export.")}</p>
<div class="samples">
<a href="docs/asap7-3d.html">{t("打开离线 ASAP7 3D 示例", "Open the offline ASAP7 3D example")}</a>
<a href="{docs}/viewer-3d.html">{t("原生 3D 视图与剖切（⌘4 或 Ctrl+4）", "Native 3D and cross sections (⌘4 or Ctrl+4)")}</a>
</div>
<div class="rows">{render_desktop}</div>
<p class="note">{t("Linux 命令中的 FILE 请换成软件包的文件名（去掉后缀）。安装后运行",
                  "On Linux replace FILE with the package name without its extension. Launch with")}
<code>layouttk-viewer</code>{t("。仅使用压缩包时，主机需要已有 GTK 和 Python 依赖。",
                               ". The TAR archives require GTK and Python dependencies on the host.")}</p>
</section>
<section id="try">
<div class="row"><h2>{lab}</h2><a href="{docs}/layout-exchange.html">{t("看步骤与脚本", "Steps and scripts")}</a></div>
<p class="lead">{t("启动页可以切换简体中文和英文。点缩略图打开示例。保存修改时请选择新文件名。",
    "Choose your language on the start screen. Open either sample from its thumbnail. Save changes under a new filename.")}</p>
<div class="guides">
<article>
<a href="assets/svg-clip-desktop{suffix}.png"><img loading="lazy" src="assets/svg-clip-desktop{suffix}.png" alt="{t("在分光器上拖出矩形", "A rectangle around the splitter")}"></a>
<h3>{t("把分光器的三层放进同一张图", "Clip three layers of a splitter")}</h3>
<p>{t("在图层栏输入 <code>1/0 1/10 1/99</code>，按回车。用 <kbd>⌘3</kbd> 或 <kbd>Ctrl+3</kbd> 拖框。也可以按 <kbd>⌘J</kbd> 或 <kbd>Ctrl+J</kbd> 输入 <code>53000,121000,108000,151000</code>，复现上方窗口。",
      "Type <code>1/0 1/10 1/99</code> in Layers and press Return. Use <kbd>⌘3</kbd> or <kbd>Ctrl+3</kbd> to draw a box. For the exact clip above use <kbd>⌘J</kbd> or <kbd>Ctrl+J</kbd> and enter <code>53000,121000,108000,151000</code>.")}</p>
<div class="samples">
<a download href="examples/openebl-mzi.oas">SiEPIC · OASIS</a>
<a download="ports.lyp" href="examples/splitter/ports.lyp">{t("图层表", "Layers")} · LYP</a>
<a href="assets/instance-editor{suffix}.png">{t("只改一个实例", "Edit one placement")}</a>
</div>
</article>
<article>
<a href="assets/polygon-editor{suffix}.png"><img loading="lazy" src="assets/polygon-editor{suffix}.png" alt="{t("带顶点编号的多边形坐标编辑器", "Numbered points and coordinate table")}"></a>
<h3>{t("把反相器的一个顶点向右移 10 nm", "Move an inverter vertex by 10 nm")}</h3>
<p>{t("点选 <code>65/20</code> 上方的矩形，按 <kbd>Q</kbd> 将第 3 个点的 X 从 1010 改为 1020 DBU。按空格可轮换重叠图形。用 <kbd>P</kbd> 逐点绘制，回车闭合，<kbd>Delete</kbd> 删除选中的多边形。",
      "Select the upper rectangle on <code>65/20</code>. Press <kbd>Q</kbd> and change X at point 3 from 1010 to 1020 DBU. Space cycles overlaps. Use <kbd>P</kbd> to draw, Return to close and <kbd>Delete</kbd> to remove a selected polygon.")}</p>
<div class="samples">
<a download href="examples/sky130-inv.gds">SKY130 · GDSII</a>
<a download="change.lyrdb" href="examples/vertex/change.lyrdb">{t("差异标记", "XOR marker")} · LYRDB</a>
<a href="examples/vertex/review.json">{t("核验记录", "Readback")} · JSON</a>
</div>
</article>
</div>
</section>
<section id="tools">
<h2>{toolkit}</h2>
<p class="lead">{t("命令行和 Python 库无需图形环境。Agent 可用同一组文件和坐标复现桌面操作。",
                    "The CLI and Python library run without a display. Agents can work from the same source files and coordinates.")}</p>
<details>
<summary>{t("选择 CLI 或 Python wheel", "Choose a CLI or Python wheel")}</summary>
<p>{t("解压 CLI 后阅读 START.md。静态 Linux CLI 使用 musl。Python 需要标准 CPython 3.11 或以上，Linux wheel 需要 glibc 2.28 或以上。请在虚拟环境中使用实际文件名。",
      "Extract the CLI and read START.md. Linux CLI binaries link musl statically. Wheels require standard CPython 3.11+ and, on Linux, glibc 2.28+. Use the actual filename in a virtual environment.")}</p>
<pre><code>python -m pip install ./FILE.whl
layouttk-flow describe</code></pre>
<div class="rows">{render_tools}</div>
<div class="samples">
<a href="{docs}/command-line.html">{t("命令参考", "CLI guide")}</a>
<a href="{docs}/python-api.html">Python API</a>
<a href="{docs}/interoperability.html">{t("EDA 互操作", "EDA interoperability")}</a>
</div>
</details>
<details>
<summary>Agent · MCP · Skill</summary>
<p>{t("解压后将 layouttk 文件夹放进 Agent 的技能目录。MCP 示例使用已有版图目录，只读。将 FILE 换为对应的 wheel 名称，额外依赖需从包源或本地镜像安装。",
      "Extract the layouttk folder into your agent’s skills directory. This read-only MCP example uses an existing layout directory. Replace FILE with the wheel name. Install extras from your package index or local mirror.")}</p>
<pre><code>python -m pip install "./FILE.whl[mcp]"
layouttk-skill install .agents/skills
layouttk-mcp --root /path/to/layouts --print-config</code></pre>
<p>{t("需要写新文件时显式传入独立的 <code>--output-root</code>。先用 <code>layouttk describe --json view svg</code> 核对本机能力。",
       "Set a separate <code>--output-root</code> to allow new exports. Check the local CLI with <code>layouttk describe --json view svg</code>.")}</p>
<div class="samples">{skill}{mcp}{npm}<a href="{docs}/agents.html">{t("配置和参数", "Setup and parameters")}</a></div>
</details>
<details>
<summary>{t("源码、验证与已知限制", "Source, checks and limitations")}</summary>
<p>{t("这些示例用于演示审图与几何编辑。写出 GDSII 或 OASIS 后，请在交付前按工艺要求独立核验。",
       "These examples exercise review and geometry editing. Independently verify GDSII and OASIS against your process requirements before handoff.")}</p>
<div class="samples">{source}{crate}{sdist}</div>
<p class="samples">
<a href="checks/benchmark-3d-m4.jsonl">{t("原生 3D 性能记录", "Native 3D measurements")}</a>
<a href="checks/benchmark-layers-m4.jsonl">{t("1 GiB 分层读取", "1 GiB layer filtering")}</a>
<a href="checks/benchmark-m4.json">{t("性能原始记录", "Benchmark data")}</a>
<a href="examples/instance/review.json">{t("单实例修改核验", "Single-instance readback")}</a>
<a href="{docs}/industry-workflows.html">{t("行业调研与边界", "Industry research and scope")}</a>
<a href="examples/README.md">{t("示例来源", "Sample provenance")}</a>
<a href="THIRD-PARTY-LICENSES.txt">{t("第三方许可", "Third-party licenses")}</a>
</p>
</details>
</section>
</main>
<footer>
<span>layouttk · {VERSION}</span>
<div class="samples"><a href="{docs}/index.html">{t("完整手册", "Manual")}</a><a href="LICENSE">MIT</a>{language}</div>
</footer>
<script>
const tools = document.querySelector('.tools');
const toggles = Array.from(tools.querySelectorAll('input'));
const switches = Array.from(document.querySelectorAll('a[hreflang]'));
const bits = new URLSearchParams(location.search).get('layers');
if (bits && bits.length === toggles.length && /^[01]+$/.test(bits)) {{
  toggles.forEach((item, i) => {{ item.checked = bits[i] === '1'; }});
}}
const bounds = document.getElementById('bounds');
// WebKit may place the caret after a click on a read-only input.
bounds.addEventListener('mousedown', event => {{
  if (event.button !== 0) return;
  event.preventDefault();
  bounds.focus();
  bounds.select();
}});
bounds.addEventListener('focus', () => bounds.select());
const xml = {json.dumps(xml)};
const save = document.getElementById('save');
const original = Uint8Array.from(atob(xml['splitter.svg']), c => c.charCodeAt(0));
for (const link of document.querySelectorAll('a[download]')) {{
  if (xml[link.download]) link.href = 'data:application/octet-stream;base64,' + xml[link.download];
}}
save.addEventListener('click', () => {{
  const hidden = toggles.filter(item => !item.checked);
  let bytes = original;
  if (hidden.length) {{
    const doc = new DOMParser().parseFromString(new TextDecoder().decode(original), 'image/svg+xml');
    for (const item of hidden) doc.getElementById(item.getAttribute('aria-controls')).remove();
    bytes = new XMLSerializer().serializeToString(doc);
  }}
  const link = document.createElement('a');
  link.download = hidden.length ? 'splitter-layers.svg' : 'splitter.svg';
  link.href = URL.createObjectURL(new Blob([bytes], {{type:'image/svg+xml'}}));
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 60000);
}});
function refresh() {{
  let count = 0;
  for (const item of toggles) {{
    document.getElementById(item.getAttribute('aria-controls')).style.display = item.checked ? '' : 'none';
    count += Number(item.checked);
  }}
  const flags = toggles.map(item => item.checked ? '1' : '0').join('');
  for (const link of switches) {{
    link.search = count === toggles.length ? '' : '?layers=' + flags;
  }}
  save.disabled = count === 0;
  tools.querySelector('output').textContent =
    count ? count + ' / ' + toggles.length + ' {count}' : '{clear}';
}}
tools.addEventListener('change', refresh);
document.getElementById('original').hidden = true;
save.hidden = false;
tools.hidden = false;
refresh();
</script>
</body>
</html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="A dedicated directory of staged builds")
    parser.add_argument("--docs", type=Path, help="Fresh bilingual Sphinx build to copy")
    parser.add_argument("--zip", action="store_true", help="Also create a portable ZIP beside the directory")
    args = parser.parse_args()
    out = args.out.resolve(strict=True)
    for part in ("desktop", "cli", "python", "source"):
        if not (out / part).is_dir():
            parser.error(f"Missing staging directory {part}")
    if out == ROOT or ROOT.is_relative_to(out):
        parser.error("Use a separate staging directory")
    copy_assets(out, args.docs)
    pages = {"index.html": page(out, True), "index-en.html": page(out, False)}
    for name, html in pages.items():
        (out / name).write_text(html, encoding="utf-8", newline="\n")
    for html in pages.values():
        checker = Links(out)
        checker.feed(html)
        checker.close()

    manifest = out / "SHA256SUMS"
    paths = []
    for path in sorted(out.rglob("*")):
        rel = path.relative_to(out)
        if path.is_symlink():
            raise ValueError(f"Unexpected staging link {rel}")
        if path != manifest and path.is_file() and not any(p.startswith(".") for p in rel.parts):
            paths.append(path)
    manifest.write_text("".join(
        f"{checksum(p)}  {p.relative_to(out).as_posix()}\n" for p in paths
    ), encoding="utf-8", newline="\n")
    print(f"Verified both catalogues and hashed {len(paths)} files")
    if args.zip:
        archive = out.parent / f"layouttk-{VERSION}-offline.zip"
        prefix = archive.stem
        store = {".whl", ".dmg", ".deb", ".pkg", ".rpm", ".zip", ".gz", ".crate", ".exe", ".tgz", ".mcpb"}
        with ZipFile(archive, "w") as bundle:
            for path in [*paths, manifest]:
                method = ZIP_STORED if path.suffix in store else ZIP_DEFLATED
                bundle.write(path, f"{prefix}/{path.relative_to(out).as_posix()}", compress_type=method)
        with ZipFile(archive) as bundle:
            if broken := bundle.testzip():
                raise ValueError(f"Damaged archive member {broken}")
        archive.with_suffix(".zip.sha256").write_text(
            f"{checksum(archive)}  {archive.name}\n", encoding="utf-8", newline="\n")
        print(archive)


if __name__ == "__main__":
    main()
