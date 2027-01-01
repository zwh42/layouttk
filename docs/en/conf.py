"""Sphinx configuration for the guides shared with rustdoc."""

import json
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
html_static_path = ["_static", "../../brand/banner.jpg", "../../brand/lockup-dark.svg"]
html_logo = "../../brand/lockup-light.svg"
html_favicon = "../../brand/favicon.png"
html_css_files = ["gallery.css", "layouttk.css"]
templates_path = ["_templates"]

RAW_BASE = "https://raw.githubusercontent.com/zwh42/layouttk/main/"
DEFAULT_OG_IMAGE = RAW_BASE + "brand/banner.jpg"
DEFAULT_OG_IMAGE_ALT_EN = "layouttk for GDSII and OASIS layout design and inspection"
DEFAULT_OG_IMAGE_ALT_ZH = "layouttk 芯片与光子版图设计和审图工具"

PAGE_OG_IMAGES = {
    "viewer-3d": (
        RAW_BASE + "docs/images/viewer-3d.png",
        "Nine layers of an ASAP7 flip-flop in the layouttk 3D viewer",
        "layouttk 3D 视图中的九层 ASAP7 触发器",
    ),
    "raster-images": (
        RAW_BASE + ".agents/skills/layouttk/assets/mona-lisa/mona-lisa-klayout.png",
        "Binary NumPy image converted to OASIS with layouttk and opened in KLayout",
        "使用 layouttk 将二值 NumPy 图像转为 OASIS 并在 KLayout 中打开的效果",
    ),
    "gallery": (
        RAW_BASE + "docs/images/sky130-inverter-layer-extraction.png",
        "SKY130 standard-cell GDSII layer extraction verified in KLayout",
        "使用 layouttk 提取 SKY130 标准单元 GDSII 图层并在 KLayout 中验证",
    ),
    "interoperability": (
        RAW_BASE + "docs/images/gdstk-oasis-layer-to-gdsii.png",
        "gdstk OASIS layer converted to GDSII with layouttk and verified in KLayout",
        "使用 layouttk 将 gdstk OASIS 图层转为 GDSII 并在 KLayout 中核对",
    ),
    "public-layouts": (
        RAW_BASE + "docs/images/asap7-inverter-array-oasis.png",
        "ASAP7 standard-cell array exported to OASIS with layouttk",
        "使用 layouttk 从 ASAP7 标准单元生成的 OASIS 阵列",
    ),
}

DESCRIPTIONS = {
    "viewer-3d": "Inspect GDSII or OASIS in native 3D, isolate layers, edit heights in nm and cut at an integer DBU coordinate. Export an offline HTML model to share.",
    "desktop": "Select layers, drag an SVG clip, edit polygon coordinates with Q and open KLayout markers on macOS, Windows and Linux.",
    "layout-exchange": "Clip a photonic splitter to SVG, isolate one placement, edit a SKY130 vertex and check both edits with KLayout. Follow the same samples through desktop, CLI, Python and MCP.",
    "industry-workflows": "Compare layout viewing, editing, conversion and handoff tasks using tool manuals, KLayout source code and practitioner reports.",
    "test-patterns": "Generate a line and space test matrix, alignment marks, overlay verniers and a parameter manifest in Python.",
    "photonics-design": "Place photonic components by port, check cross-sections and verify SiEPIC PinRec and DevRec information in GDSII and OASIS.",
    "handoff": "Prepare and check a SHA-256 layout manifest with process information and external verification results.",
    "index": "Design, inspect and verify GDSII and OASIS layouts with layouttk. Explore native desktop editors, Python, Rust, CLI and MCP tools for chip and photonic layouts.",
    "getting-started": "Create a hierarchical GDSII and OASIS file in Python, verify the placed geometry and check physical dimensions in KLayout.",
    "alternatives": "Compare layouttk with gdspy, gdstk, and KLayout for GDSII and OASIS processing, decode-time layer extraction, hierarchical clipping, and NumPy/PyTorch workflows.",
    "command-line": "Extract layers, clip windows and run offline JSONL batches with the CLI. Inspect GDSII and OASIS files, preflight conversions and compare layouts with MCP.",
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
    "roadmap": "Review layouttk milestones and acceptance criteria for native desktop editing, MCP, photonics, tapeout handoff and MULTIGON support.",
    "upstream-research-and-roadmap": "Read the initial layouttk milestones and the gdspy, gdstk, and KLayout evidence behind its file and geometry behavior.",
}
CHINESE_DESCRIPTIONS = {
    "viewer-3d": "在原生 3D 窗口中查看 GDSII 或 OASIS，隔离图层、调整纳米层高、在整数 DBU 坐标处剖切，也可导出离线网页。",
    "desktop": "用 macOS、Windows 和 Linux 原生桌面工具框选多层 SVG、用 Q 修改多边形坐标、定位 KLayout 标记并另存版图。",
    "layout-exchange": "用两份公开版图框选 SVG、单独修改一个分光器、编辑 SKY130 的顶点，并用 KLayout 逐层核对差异。",
    "industry-workflows": "对照产业软件、工程师论坛和 KLayout 源码，了解 GDSII、OASIS 审图、改点、转换和交付的风险与验收标准。",
    "test-patterns": "用 Python 构建线宽和间距矩阵、对准标记、套刻游标与参数清单。",
    "photonics-design": "按端口放置和连接光子器件，在 GDSII 与 OASIS 中核对截面、PinRec 和 DevRec。",
    "handoff": "为版图制作带 SHA-256 的工艺交付清单，核对外部验证记录。",
    "roadmap": "核对 layouttk 桌面编辑、MCP、硅光设计、流片交付和原生 MULTIGON 的开发顺序与验收方法。",
    "index": "使用 layouttk 生成、审阅和核验 GDSII 与 OASIS 版图。学习原生桌面审图、Python、Rust、命令行和 MCP 工作流，复现芯片和硅光版图实例。",
    "getting-started": "使用 Python 生成 GDSII 和 OASIS 版图，并在 KLayout 中核对单元放置和尺寸。",
    "alternatives": "对比 layouttk 与 gdspy、gdstk、KLayout 在 GDSII/OASIS 读写、解码期抽层、保层级裁片、命令行自动化及 NumPy/PyTorch 场景下的选型与迁移。",
    "command-line": "用 CLI 抽层、保留层级裁片并执行 JSONL 批处理。用 MCP 读取 GDSII 和 OASIS 的元数据、预检转换和比较版图。",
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

ALTERNATIVES_FAQS_EN = [
    (
        "What is the best maintained Python alternative to gdspy and gdstk?",
        "layouttk is an actively maintained, MIT-licensed Python and Rust toolkit for GDSII and OASIS layouts. It ships prebuilt CPython 3.11+ abi3 wheels with zero required Python dependencies, covers gdspy's core drawing, path, cell, Boolean, and GDSII inspection workflows, and adds native OASIS 1.0 support, exact integer DBU coordinates, and a standalone CLI.",
    ),
    (
        "How does layouttk differ from KLayout?",
        "Use layouttk for scripted generation, layer extraction, clipping and conversion preflight. Version 0.13.0 provides native 3D inspection, a bilingual desktop editor, multilayer SVG clips and offline HTML review. KLayout provides interactive editing, independent read-back and DRC/LVS engines.",
    ),
    (
        "How do I convert OASIS to GDSII without silent data loss?",
        "Run layouttk check input.oas --to gds --json (or layout.diagnostics('gds') in Python) before converting. layouttk inspects every cell, shape, text, repetition, and property against the GDSII encoder rules and reports exact locations for features that cannot encode directly. Once clean, run layouttk convert input.oas output.gds and verify with layouttk verify input.oas output.gds.",
    ),
    (
        "How do I extract one layer or clip a window from a huge GDSII or OASIS file?",
        "Use layouttk extract chip.oas metal.oas --top TOP --layer 67/20 to filter layers during decoding while keeping only the target cell's dependency tree. To cut regions of interest without expanding giant unrelated arrays, run layouttk clip chip.oas roi.oas --top TOP --layer 67/20 --window 0,0,100000,100000 --keep-hierarchy or Layout.clip_file(..., keep_hierarchy=True) in Python.",
    ),
    (
        "How do I convert a NumPy array or PNG image into a GDSII or OASIS mask?",
        "Install layouttk[image] (or layouttk[numpy]), pass a 2D boolean or numeric NumPy mask to raster.add_mask(layout, 'TOP', Layer(67, 20), mask, pixel_size=10), and save with layout.write('mask.oas') or layout.write('mask.gds'). Use raster.to_mask() or raster.write_png() to rasterize any layout window back onto an exact pixel grid.",
    ),
    (
        "Can AI coding agents run layouttk reliably in offline or CI environments?",
        "Yes. The standalone CLI supports machine-readable --format json envelopes, ordered JSONL layouttk batch execution, offline command schema discovery via layouttk describe --json, built-in bilingual manuals via layouttk guide, and a bundled Agent Skill (.agents/skills/layouttk/SKILL.md). The CLI runs on Linux (static musl builds for x86_64 and ARM64), macOS (Intel and Apple silicon) and Windows x64 without Python, Rust or network access.",
    ),
]

ALTERNATIVES_FAQS_ZH = [
    (
        "gdspy 停止维护后，Python 处理 GDSII 和 OASIS 版图应该用什么？",
        "推荐使用持续维护、采用 MIT 协议的 layouttk。它以 Rust 为内核，提供零核心依赖的 CPython 3.11+ 预编译 wheel，完整支持 GDSII 与 OASIS 1.0，采用精确整数 DBU 避免浮点半格漂移，并覆盖 gdspy 核心的绘图、路径、布尔、层级与 GDSII 底层工具流程。",
    ),
    (
        "layouttk 和 KLayout 有什么区别？可以一起用吗？",
        "可以用 layouttk 编写脚本生成版图、抽层、裁片和预检转换。0.13.0 提供双语桌面编辑器，支持原生 3D 审图、框选导出多层 SVG 和离线 HTML 审图。KLayout 支持交互编辑、独立读回和 DRC/LVS 检查。",
    ),
    (
        "如何把 OASIS 无损转换为 GDSII，避免静默丢数据？",
        "先运行 layouttk check input.oas --to gds --json（Python 中调用 layout.diagnostics('gds')）。layouttk 会按 GDSII 编码器规则逐项检查单元、图形、文本、重复与属性，精确定位原生圆、不规则重复、命名属性或奇数宽路径等不可直接表达的记录；处理完毕后执行 layouttk convert input.oas output.gds，并用 layouttk verify input.oas output.gds 分别核验放置几何与存储记录。",
    ),
    (
        "超大 GDSII / OASIS 文件怎么只提取一层或裁出局部窗口？",
        "提取单层并保留所需子单元依赖树可执行 layouttk extract chip.oas metal.oas --top TOP --layer 67/20（在解码阶段即丢弃无关图层，显著降低内存）。需要裁出局部窗口且避免展开窗外超大阵列时，执行 layouttk clip chip.oas roi.oas --top TOP --layer 67/20 --window 0,0,100000,100000 --keep-hierarchy（或在 Python 中调用 Layout.clip_file(..., keep_hierarchy=True)）。",
    ),
    (
        "如何把 NumPy 二维数组或 PNG 图片转换成 GDSII / OASIS 版图？",
        "安装 layouttk[image]（或 layouttk[numpy]），把二维布尔或数值 NumPy 掩膜传给 raster.add_mask(layout, 'TOP', Layer(67, 20), mask, pixel_size=10)，再调用 layout.write('mask.oas') 或 layout.write('mask.gds') 即可写出版图；反向可用 raster.to_mask() 或 raster.write_png() 将版图窗口栅格化到精确像素网格。",
    ),
    (
        "AI Coding Agent 如何在离线或内网环境中稳定调用 layouttk？",
        "独立 CLI 支持结构化 --format json 输出、JSONL 顺序批处理 layouttk batch、离线参数自省 layouttk describe --json、内置中英文手册 layouttk guide 以及随包附带的 Agent Skill（.agents/skills/layouttk/SKILL.md）。Linux（x86_64 和 ARM64，静态链接 musl）、macOS（Intel 和 Apple 芯片）与 Windows x64 发行包均无需 Python、Rust 或联网即可运行。",
    ),
]

GUIDE_LINK = re.compile(r"\]\(https://docs\.rs/layouttk/[\d.]+/layouttk/guides/([a-z_]+)/\)")
VISUAL_WORKFLOWS = "https://layouttk.readthedocs.io/en/latest/python-visual-workflows.html"
UTILITY_PAGES = {"search", "genindex"}


def use_local_guide_links(app, docname, source):
    """Keep links inside this version of the manual when Sphinx builds it."""
    source[0] = GUIDE_LINK.sub(lambda m: f"]({m[1].replace('_', '-')}.md)", source[0])
    source[0] = source[0].replace(f"]({VISUAL_WORKFLOWS})", "](python-visual-workflows.rst)")
    source[0] = source[0].replace("](https://layouttk.readthedocs.io/en/latest/agents.html)", "](agents.md)")
    source[0] = source[0].replace("](https://layouttk.readthedocs.io/en/latest/viewer-3d.html)", "](viewer-3d.md)")
    if docname == "viewer-3d":
        source[0] = source[0].replace(RAW_BASE + "docs/images/", "../images/")


def use_bundled_3d_demo(app, doctree, docname):
    """Both offline manuals share the HTML file copied from the English extras."""
    if docname != "viewer-3d" or app.builder.name != "html":
        return
    from docutils import nodes

    prefix = "../" if app.config.language == "zh_CN" else ""
    for link in doctree.findall(nodes.reference):
        if link.get("refuri") == "https://layouttk.readthedocs.io/en/latest/asap7-3d.html":
            link["refuri"] = prefix + "asap7-3d.html"


def _plain_title(context, pagename, chinese):
    raw = re.sub(r"<[^>]+>", "", context.get("title") or "").strip()
    if not raw:
        return "layouttk"
    if pagename == "index":
        return f"{raw} — layouttk"
    return f"{raw} — layouttk"


def _build_jsonld(pagename, pageurl, base, title, description, image_url, chinese):
    lang = "zh-CN" if chinese else "en"
    home_name = "layouttk 中文文档" if chinese else "layouttk Documentation"
    graph = []
    if pagename == "index":
        graph.append(
            {
                "@type": "SoftwareApplication",
                "@id": "https://layouttk.readthedocs.io/#software",
                "name": "layouttk",
                "alternateName": ["layouttk CLI", "layouttk Python"],
                "description": description,
                "url": pageurl,
                "softwareVersion": release,
                "applicationCategory": "DeveloperApplication",
                "applicationSubCategory": "Electronic Design Automation (EDA)",
                "operatingSystem": "Linux, macOS, Windows",
                "license": "https://spdx.org/licenses/MIT.html",
                "codeRepository": "https://github.com/zwh42/layouttk",
                "programmingLanguage": ["Python", "Rust"],
                "image": image_url,
                "keywords": (
                    "GDSII, OASIS, EDA, 芯片版图, 硅光版图, gdspy 替代, gdstk 替代, KLayout, Python, Rust, CLI"
                    if chinese
                    else "GDSII, OASIS, EDA, semiconductor layout, silicon photonics, gdspy alternative, gdstk alternative, KLayout, Python, Rust, CLI"
                ),
                "sameAs": [
                    "https://github.com/zwh42/layouttk",
                    "https://pypi.org/project/layouttk/",
                    "https://crates.io/crates/layouttk",
                    "https://layouttk.readthedocs.io/",
                ],
            }
        )
    else:
        graph.append(
            {
                "@type": "TechArticle",
                "headline": title,
                "description": description,
                "url": pageurl,
                "inLanguage": lang,
                "image": image_url,
                "isPartOf": {
                    "@type": "WebSite",
                    "name": home_name,
                    "url": base,
                },
                "about": [
                    {"@type": "Thing", "name": "GDSII"},
                    {"@type": "Thing", "name": "OASIS"},
                    {"@type": "Thing", "name": "Electronic design automation"},
                ],
            }
        )
        graph.append(
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {
                        "@type": "ListItem",
                        "position": 1,
                        "name": home_name,
                        "item": base,
                    },
                    {
                        "@type": "ListItem",
                        "position": 2,
                        "name": title,
                        "item": pageurl,
                    },
                ],
            }
        )
        if pagename == "alternatives":
            faqs = ALTERNATIVES_FAQS_ZH if chinese else ALTERNATIVES_FAQS_EN
            graph.append(
                {
                    "@type": "FAQPage",
                    "inLanguage": lang,
                    "mainEntity": [
                        {
                            "@type": "Question",
                            "name": question,
                            "acceptedAnswer": {
                                "@type": "Answer",
                                "text": answer,
                            },
                        }
                        for question, answer in faqs
                    ],
                }
            )
    payload = {"@context": "https://schema.org", "@graph": graph}
    return json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")


def page_metadata(app, pagename, templatename, context, doctree):
    chinese = app.config.language == "zh_CN"
    descriptions = CHINESE_DESCRIPTIONS if chinese else DESCRIPTIONS
    description = descriptions.get(pagename) or descriptions["index"]
    context["page_description"] = description
    context["page_noindex"] = pagename in UTILITY_PAGES
    if app.builder.name != "html":
        return
    base = app.config.html_baseurl
    target = "" if pagename == app.config.root_doc else app.builder.get_target_uri(pagename)
    pageurl = urljoin(base, target)
    context["pageurl"] = pageurl
    peer = target if pagename in CHINESE_DESCRIPTIONS and target else "index.html"
    context["language_switch"] = ("en", "English", "../" + peer) if chinese else (
        "zh-CN", "简体中文", "zh-CN/" + peer
    )
    has_peer = pagename in CHINESE_DESCRIPTIONS
    if has_peer:
        english = urljoin(base, "../") if chinese else base
        context["language_alternates"] = {
            "en": urljoin(english, target),
            "zh-CN": urljoin(english, "zh-CN/" + target),
            "x-default": urljoin(english, target),
        }

    og_entry = PAGE_OG_IMAGES.get(pagename)
    if og_entry:
        image_url = og_entry[0]
        image_alt = og_entry[2] if chinese else og_entry[1]
    else:
        image_url = DEFAULT_OG_IMAGE
        image_alt = DEFAULT_OG_IMAGE_ALT_ZH if chinese else DEFAULT_OG_IMAGE_ALT_EN

    og_title = _plain_title(context, pagename, chinese)
    context["og_type"] = "website" if pagename == "index" else "article"
    context["og_title"] = og_title
    context["og_image"] = image_url
    context["og_image_alt"] = image_alt
    context["og_locale"] = "zh_CN" if chinese else "en_US"
    context["og_locale_alternate"] = ("en_US" if chinese else "zh_CN") if has_peer else None
    if pagename not in UTILITY_PAGES:
        context["page_jsonld"] = _build_jsonld(
            pagename, pageurl, base, og_title, description, image_url, chinese
        )


def write_sitemap(app, exception):
    if exception is not None or app.builder.name != "html":
        return
    base = app.config.html_baseurl
    chinese = app.config.language == "zh_CN"
    english_base = urljoin(base, "../") if chinese else base
    ns_sitemap = "http://www.sitemaps.org/schemas/sitemap/0.9"
    ns_xhtml = "http://www.w3.org/1999/xhtml"
    ET.register_namespace("", ns_sitemap)
    ET.register_namespace("xhtml", ns_xhtml)
    sitemap = ET.Element(f"{{{ns_sitemap}}}urlset")
    for docname in sorted(app.env.found_docs):
        target = "" if docname == app.config.root_doc else app.builder.get_target_uri(docname)
        entry = ET.SubElement(sitemap, f"{{{ns_sitemap}}}url")
        ET.SubElement(entry, f"{{{ns_sitemap}}}loc").text = urljoin(base, target)
        if docname in CHINESE_DESCRIPTIONS:
            en_url = urljoin(english_base, target)
            zh_url = urljoin(english_base, "zh-CN/" + target)
            for lang, href in (("en", en_url), ("zh-CN", zh_url), ("x-default", en_url)):
                ET.SubElement(
                    entry,
                    f"{{{ns_xhtml}}}link",
                    rel="alternate",
                    hreflang=lang,
                    href=href,
                )
    ET.ElementTree(sitemap).write(
        Path(app.outdir) / "sitemap.xml", encoding="utf-8", xml_declaration=True
    )


def configure_extra_files(app, config):
    if config.language == "zh_CN":
        config.html_extra_path = []


def setup(app):
    app.connect("config-inited", configure_extra_files)
    app.connect("source-read", use_local_guide_links)
    app.connect("doctree-resolved", use_bundled_3d_demo)
    app.connect("html-page-context", page_metadata)
    app.connect("build-finished", write_sitemap)
