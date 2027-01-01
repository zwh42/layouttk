"""Execute complete examples from the published guides against the installed wheel."""

import re
from pathlib import Path

import pytest

DOCS = Path(__file__).resolve().parents[1] / "docs"


def documented_examples():
    for filename in (
        "en/getting-started.md",
        "en/python-workflows.md",
        "en/polygon-drafts.md",
        "en/raster-images.md",
        "zh-CN/raster-images.md",
        "quick-start.zh-CN.md",
    ):
        path = DOCS / filename
        sections = re.split(r"(?m)^#{1,2} (.+)\n", path.read_text(encoding="utf-8"))
        for title, body in zip(sections[1::2], sections[2::2]):
            blocks = re.findall(r"^```python\n(.*?)^```$", body, re.MULTILINE | re.DOTALL)
            if blocks:
                yield pytest.param(path, "\n".join(blocks), id=title)


@pytest.mark.parametrize(("guide", "code"), list(documented_examples()))
def test_documented_workflow(guide, code, monkeypatch, tmp_path):
    if "import gdspy" in code:
        pytest.importorskip("gdspy")
    monkeypatch.chdir(tmp_path)
    exec(compile(code, str(guide), "exec"), {"__name__": "__main__"})
