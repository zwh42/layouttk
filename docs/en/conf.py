"""Sphinx configuration for the guides shared with rustdoc."""

import os
import re
import tomllib
from pathlib import Path
from urllib.parse import urljoin
from xml.etree import ElementTree as ET

project = "layouttk"
author = "layouttk contributors"
release = tomllib.loads(
    (Path(__file__).resolve().parents[2] / "Cargo.toml").read_text(encoding="utf-8")
)["package"]["version"]
extensions = ["myst_parser"]
html_theme = "sphinx_rtd_theme"
html_theme_options = {"navigation_depth": 3}
html_title = project
html_baseurl = os.environ.get(
    "READTHEDOCS_CANONICAL_URL", "https://layouttk.readthedocs.io/en/latest/"
).rstrip("/") + "/"
html_extra_path = ["_extra"]
html_static_path = ["_static"]
html_css_files = ["gallery.css"]
templates_path = ["_templates"]

DESCRIPTIONS = {
    "index": "Generate, convert, and verify GDSII and OASIS with layouttk. Extract layers and clip hierarchical layouts in Python, Rust, or a standalone CLI.",
    "getting-started": "Create a hierarchical GDSII and OASIS file in Python, verify the placed geometry and check physical dimensions in KLayout.",
    "command-line": "Use the layouttk CLI to extract GDSII or OASIS layers, clip windows while retaining hierarchy, verify deliveries, and run offline JSONL batches.",
    "interoperability": "Migrate gdspy scripts and convert gdstk OASIS to GDSII. Compare database units, preserve cell references and verify per-layer geometry with KLayout Python.",
    "gallery": "Explore verified GDSII and OASIS examples with SKY130, ASAP7, IHP SG13G2, Caravel and SiEPIC openEBL silicon photonics. Try gdspy, gdstk and KLayout workflows.",
    "silicon-photonics": "Preserve optical ports, curved waveguides and process-layer context when extracting or verifying GDSII and OASIS silicon photonics layouts.",
    "gdspy-coverage": "Map gdspy geometry, paths, cells, references, GDSII I/O and viewer workflows to layouttk, with notes on units and API differences.",
    "public-layouts": "Generate OASIS from ASAP7 and run Pi or OpenCode on public OASIS and GDSII layouts with reproducible checks.",
    "python-api": "Read and write GDSII and OASIS in Python. Look up layouttk APIs for cell references, layer filters, geometry, mask templates, and NumPy arrays.",
    "python-workflows": "Build GDSII and OASIS masks with die arrays and alignment marks. Run Python examples for photonic ports, KLayout checks, and NumPy or PyTorch exchange.",
    "python-visual-workflows": "See actual KLayout screenshots and runnable GDSII and OASIS Python examples for ASAP7, SKY130, IHP SG13G2, Caravel and SiEPIC openEBL.",
    "raster-images": "Convert a binary NumPy image to GDSII or OASIS geometry and rasterize a layout window to a pixel-aligned NumPy mask or PNG.",
    "polygon-drafts": "Draft and offset polygons at fractional database-unit coordinates, then snap them to an integer grid when inserting into a layout.",
    "benchmarks": "Reproduce layouttk's GDSII and OASIS layer-filtering benchmarks and compare time and peak memory while holding the selected output fixed.",
    "ci": "Check layouttk's Linux, macOS, and Windows wheels with gdstk, KLayout, NumPy, and PyTorch using the release test matrix.",
    "releasing": "Build and verify layouttk distributions, publish to PyPI and crates.io, and recover an interrupted release.",
    "community-needs": "Review layouttk's user requirements for large layouts, exact coordinates, format interoperability, and reproducible geometry checks.",
    "upstream-research-and-roadmap": "Read the layouttk development roadmap and the gdspy, gdstk, and KLayout evidence behind its file and geometry behavior.",
}
CHINESE_DESCRIPTIONS = {
    "index": "用 layouttk 生成、提取、转换和核验 GDSII 与 OASIS 版图。提供 Python、Rust 与独立命令行的入门、接口和版图实例。",
    "getting-started": "使用 Python 生成 GDSII 和 OASIS 版图，并在 KLayout 中核对单元放置和尺寸。",
    "command-line": "用 layouttk 命令行处理 GDSII 与 OASIS 版图，提取图层、保留层级裁片、核对交付，并通过 JSONL 批量执行。",
    "interoperability": "迁移 gdspy 脚本、将 gdstk OASIS 转为 GDSII，换算 DBU 并用 KLayout Python 核对引用与分层几何。",
    "gallery": "浏览 SKY130、ASAP7、IHP SG13G2、Caravel 和 SiEPIC openEBL 硅光版图。复现 GDSII 与 OASIS 的提取、阵列、裁剪和栅格化。",
    "public-layouts": "用公开 ASAP7 单元生成 OASIS，用 Pi 或 OpenCode 导出 PNG 和包围盒。",
    "python-api": "查阅 layouttk Python API，读写 GDSII 与 OASIS，筛选图层、处理单元与阵列、组装掩模并交换 NumPy 多边形。",
    "python-workflows": "运行 layouttk Python 示例，搭建器件阵列与对准标记，用 KLayout 核对几何，并与 NumPy、PyTorch 交换轮廓。",
    "python-visual-workflows": "在 ASAP7、SKY130、IHP SG13G2、Caravel 和 SiEPIC 硅光真实版图上运行 Python，并通过 KLayout 截图对照结果。",
    "silicon-photonics": "核对硅光 GDSII 与 OASIS 版图中的端口、曲线、工艺层叠、仿真窗口与流片定位。",
    "polygon-drafts": "在 layouttk 中编辑分数 DBU 多边形，在插入版图时量化，并为偏置选择临时网格。",
    "raster-images": "在二值 NumPy 掩膜与 GDSII、OASIS 版图之间转换，并导出与像素网格对齐的 PNG。",
}

GUIDE_LINK = re.compile(r"\]\(https://docs\.rs/layouttk/[\d.]+/layouttk/guides/([a-z_]+)/\)")
VISUAL_WORKFLOWS = "https://layouttk.readthedocs.io/en/latest/python-visual-workflows.html"


def use_local_guide_links(app, docname, source):
    """Keep links inside this version of the manual when Sphinx builds it."""
    source[0] = GUIDE_LINK.sub(lambda m: f"]({m[1].replace('_', '-')}.md)", source[0])
    source[0] = source[0].replace(f"]({VISUAL_WORKFLOWS})", "](python-visual-workflows.rst)")


def page_metadata(app, pagename, templatename, context, doctree):
    chinese = app.config.language == "zh_CN"
    descriptions = CHINESE_DESCRIPTIONS if chinese else DESCRIPTIONS
    context["page_description"] = descriptions.get(pagename)
    if app.builder.name != "html":
        return
    base = app.config.html_baseurl
    target = "" if pagename == app.config.root_doc else app.builder.get_target_uri(pagename)
    context["pageurl"] = urljoin(base, target)
    peer = target if pagename in CHINESE_DESCRIPTIONS else ""
    context["language_switch"] = ("en", "English", "../" + peer) if chinese else (
        "zh-CN", "简体中文", "zh-CN/" + peer
    )
    if pagename in CHINESE_DESCRIPTIONS:
        english = urljoin(base, "../") if chinese else base
        context["language_alternates"] = {
            "en": urljoin(english, target),
            "zh-CN": urljoin(english, "zh-CN/" + target),
            "x-default": urljoin(english, target),
        }


def write_sitemap(app, exception):
    if exception is not None or app.builder.name != "html":
        return
    base = app.config.html_baseurl
    sitemap = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for docname in sorted(app.env.found_docs):
        target = "" if docname == app.config.root_doc else app.builder.get_target_uri(docname)
        ET.SubElement(ET.SubElement(sitemap, "url"), "loc").text = urljoin(base, target)
    ET.ElementTree(sitemap).write(
        Path(app.outdir) / "sitemap.xml", encoding="utf-8", xml_declaration=True
    )


def configure_extra_files(app, config):
    if config.language == "zh_CN":
        config.html_extra_path = []


def setup(app):
    app.connect("config-inited", configure_extra_files)
    app.connect("source-read", use_local_guide_links)
    app.connect("html-page-context", page_metadata)
    app.connect("build-finished", write_sitemap)
