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
    "index": "Process GDSII and OASIS with layouttk. Extract layers, verify hierarchical layouts, and clip windows using Python, Rust, or a headless CLI.",
    "getting-started": "Create a hierarchical GDSII and OASIS file in Python, verify the placed geometry and check physical dimensions in KLayout.",
    "command-line": "Inventory GDSII and OASIS files, extract layers, verify handoffs, and clip windows with the layouttk command-line tool.",
    "interoperability": "Migrate gdspy scripts and convert gdstk OASIS to GDSII. Compare database units, preserve cell references and verify per-layer geometry with KLayout Python.",
    "gallery": "Explore verified GDSII and OASIS examples with SKY130, ASAP7, IHP SG13G2, Caravel and SiEPIC openEBL silicon photonics. Try gdspy, gdstk and KLayout workflows.",
    "silicon-photonics": "Preserve optical ports, curved waveguides and process-layer context when extracting or verifying GDSII and OASIS silicon photonics layouts.",
    "gdspy-coverage": "Map gdspy geometry, paths, cells, references, GDSII I/O and viewer workflows to layouttk, with notes on units and API differences.",
    "public-layouts": "Generate OASIS from ASAP7 and run Pi or OpenCode on public OASIS and GDSII layouts with reproducible checks.",
    "python-api": "Look up layouttk Python APIs for layout I/O, cells, regions, paths, properties, and packed NumPy and PyTorch polygon arrays.",
    "python-workflows": "Run Python examples for photonic ports, hierarchical layer extraction, KLayout geometry comparison, and NumPy or PyTorch polygon exchange.",
    "python-visual-workflows": "See actual KLayout screenshots and runnable GDSII and OASIS Python examples for ASAP7, SKY130, IHP SG13G2, Caravel and SiEPIC openEBL.",
    "raster-images": "Convert a binary NumPy image to GDSII or OASIS geometry and rasterize a layout window to a pixel-aligned NumPy mask or PNG.",
}
CHINESE_DESCRIPTIONS = {
    "index": "layouttk 简体中文手册，包含 GDSII 与 OASIS 版图的 Python、Rust 和命令行入门。",
    "getting-started": "使用 Python 生成 GDSII 和 OASIS 版图，并在 KLayout 中核对单元放置和尺寸。",
    "command-line": "使用 layouttk CLI 生成、筛选和转换 GDSII 与 OASIS 版图，扫描文件清单、核对交付和裁出窗口。",
    "interoperability": "迁移 gdspy 脚本、将 gdstk OASIS 转为 GDSII，换算 DBU 并用 KLayout Python 核对引用与分层几何。",
    "gallery": "浏览 SKY130、ASAP7、IHP SG13G2、Caravel 和 SiEPIC openEBL 硅光版图。复现 GDSII 与 OASIS 的提取、阵列、裁剪和栅格化。",
    "public-layouts": "用公开 ASAP7 单元生成 OASIS，用 Pi 或 OpenCode 导出 PNG 和包围盒。",
    "python-api": "按任务查阅 layouttk Python API，包括读写、层级、几何、属性、阵列与栅格操作。",
    "python-workflows": "可运行的 layouttk Python 示例，涵盖参数化单元、层级提取、几何验证与 NumPy/PyTorch。",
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


def setup(app):
    app.connect("source-read", use_local_guide_links)
    app.connect("html-page-context", page_metadata)
    app.connect("build-finished", write_sitemap)
