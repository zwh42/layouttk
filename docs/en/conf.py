"""Sphinx configuration for the guides shared with rustdoc."""

import re
import tomllib
from pathlib import Path

project = "layouttk"
author = "layouttk contributors"
release = tomllib.loads(
    (Path(__file__).resolve().parents[2] / "Cargo.toml").read_text(encoding="utf-8")
)["package"]["version"]
extensions = ["myst_parser"]
html_theme = "sphinx_rtd_theme"
html_theme_options = {"navigation_depth": 3}

GUIDE_LINK = re.compile(r"\]\(https://docs\.rs/layouttk/[\d.]+/layouttk/guides/([a-z_]+)/\)")


def use_local_guide_links(app, docname, source):
    """Keep links inside this version of the manual when Sphinx builds it."""
    source[0] = GUIDE_LINK.sub(lambda m: f"]({m[1].replace('_', '-')}.md)", source[0])


def setup(app):
    app.connect("source-read", use_local_guide_links)
