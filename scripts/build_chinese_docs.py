"""Build the Chinese manual alongside the English HTML on Read the Docs."""

import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET


def main():
    root = Path(__file__).resolve().parents[1]
    html = Path(sys.argv[1]).resolve()
    chinese = html / "zh-CN"
    base = os.environ.get(
        "READTHEDOCS_CANONICAL_URL", "https://layouttk.readthedocs.io/en/latest/"
    ).rstrip("/")
    chinese_base = f"{base}/zh-CN/"
    with TemporaryDirectory() as doctrees:
        subprocess.run(
            [
                sys.executable, "-m", "sphinx", "-W", "-b", "html", "-d", doctrees,
                "-c", "docs/en", "-D", "language=zh_CN",
                "-D", f"html_baseurl={chinese_base}", "docs/zh-CN", str(chinese),
            ],
            cwd=root,
            check=True,
        )

    sitemap = ET.parse(html / "sitemap.xml")
    entries = sitemap.getroot()
    chinese_urls = ET.parse(chinese / "sitemap.xml").getroot()
    entries[:] = [entry for entry in entries if not entry.findtext("{*}loc", "").startswith(chinese_base)]
    entries.extend(chinese_urls)
    ET.register_namespace("", "http://www.sitemaps.org/schemas/sitemap/0.9")
    ET.register_namespace("xhtml", "http://www.w3.org/1999/xhtml")
    sitemap.write(html / "sitemap.xml", encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    main()
