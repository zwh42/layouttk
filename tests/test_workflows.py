"""Run the published, self-contained Python workflows against the installed wheel."""

import re
from pathlib import Path

import pytest

GUIDE = Path(__file__).resolve().parents[1] / "docs" / "python-workflows.md"
CASES = [
    ("Build a parametric contact cell", None),
    ("Place a photonic taper with directional ports", None),
    ("Extract one layer and its hierarchy", None),
    ("Check placed geometry against KLayout", "klayout.db"),
    ("Move packed polygons with NumPy and PyTorch", "torch"),
]


@pytest.mark.parametrize(
    ("title", "dependency"), CASES, ids=[title for title, _ in CASES]
)
def test_documented_workflow(title, dependency, monkeypatch, tmp_path):
    if dependency is not None:
        pytest.importorskip(dependency)
    guide = GUIDE.read_text(encoding="utf-8")
    section = guide.split(f"\n## {title}\n", 1)[1].split("\n## ", 1)[0]
    blocks = re.findall(
        r"^```python\n(.*?)^```$", section, flags=re.MULTILINE | re.DOTALL
    )
    monkeypatch.chdir(tmp_path)
    assert blocks, f"no Python example in {title}"
    namespace = {"__name__": "__main__"}
    for code in blocks:
        exec(compile(code, str(GUIDE), "exec"), namespace)
