"""Verify the installed wheel in a fresh client folder, without a git checkout."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from layouttk import __version__, skill


def launch(module, *args, cwd=None, check=True):
    return subprocess.run([sys.executable, "-I", "-m", f"layouttk.{module}", *args],
                          cwd=cwd, check=check, text=True, capture_output=True, encoding="utf-8")


def test_install_skill_once_and_compare_bundled_guides(tmp_path):
    parent = tmp_path / "test user" / "skills"
    report = json.loads(launch("skill", "install", parent, cwd=tmp_path).stdout)
    assert report["version"] == __version__ and len(report["archive_sha256"]) == 64
    assert report == skill.install(parent, check=True)
    assert str(parent / "layouttk") == report["directory"]
    root = parent / "layouttk"
    assert (root / "assets/pair.json").is_file() and (root / "assets/instance.json").is_file()
    assert (root / "assets/edge.lyrdb").is_file() and (root / "LICENSE").is_file()
    for lang in ("en", "zh-CN"):
        guide = f"references/workflows.{lang}.md"
        assert (root / guide).read_text(encoding="utf-8") == skill.guide(guide)
        assert "view scan" in skill.guide(guide)
    assert "layouttk://session" in skill.guide()
    with pytest.raises(ValueError):
        skill.guide("../../NOTES.md")
    changed = root / "SKILL.md"
    changed.write_text("local changes", encoding="utf-8")
    assert launch("skill", "install", parent, check=False).returncode != 0
    assert launch("skill", "check", parent, check=False).returncode != 0
    assert changed.read_text(encoding="utf-8") == "local changes"


def test_versioned_agent_config_resolves_existing_directories(tmp_path):
    pytest.importorskip("mcp")
    for name in ("skill", "flow", "mcp"):
        assert launch(name, "--version").stdout.strip() == f"layouttk-{name} {__version__}"
    root = tmp_path / "mask review"
    root.mkdir()
    cmd = ["--root", root.name, "--print-config", "--placement-limit", "123"]
    for extra in ([], ["--output-root", "."]):
        data = json.loads(launch("mcp", *cmd, *extra, cwd=tmp_path).stdout)
        params = data["mcpServers"]["layouttk"]
        assert Path(params["command"]).samefile(sys.executable)
        args = params["args"]
        assert args[:5] == ["-I", "-m", "layouttk.mcp", "--root", str(root.resolve())]
        assert args[args.index("--placement-limit") + 1] == "123"
        assert ("--output-root" in args) == bool(extra)
        if extra:
            assert args[-1] == str(tmp_path.resolve())
    assert launch("mcp", *cmd, "--output-root", "absent", cwd=tmp_path, check=False).returncode != 0
