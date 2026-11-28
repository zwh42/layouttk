"""Collect verbatim notices from the registry archives selected by Cargo.lock."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "THIRD-PARTY-LICENSES.txt"
NOTICE_NAMES = ("license", "licence", "copying", "copyright", "notice", "unlicense", "authors")


def render() -> str:
    output = subprocess.check_output(
        ["cargo", "metadata", "--locked", "--all-features", "--format-version", "1"],
        cwd=ROOT,
    )
    packages = sorted(json.loads(output)["packages"], key=lambda p: (p["name"], p["version"]))
    # Several crates ship identical Apache/MIT texts. Keep each distinct text
    # verbatim and list every archive and original file to which it belongs.
    notices = defaultdict(list)
    index = ["Third-party Rust dependencies in the locked layouttk build", ""]
    for package in packages:
        if package["source"] is None:
            continue
        name = f"{package['name']} {package['version']}"
        index.append(f"{name}  |  {package['license']}  |  https://crates.io/crates/{package['name']}/{package['version']}")
        root = Path(package["manifest_path"]).parent
        files = sorted(
            p for p in root.rglob("*")
            if p.is_file() and p.name.lower().startswith(NOTICE_NAMES)
            and p.suffix.lower() not in (".rs", ".toml")
        )
        if not files:
            raise ValueError(f"no license or notice files found for {name}")
        for p in files:
            text = p.read_text(encoding="utf-8").rstrip()
            if not text:
                raise ValueError(f"empty notice at {p}")
            notices[text].append(f"{name} / {p.relative_to(root).as_posix()}")
    sections = ["\n".join(index)]
    for text, sources in notices.items():
        sections.append("\n".join(sources) + "\n\n" + text)
    return "\n\n".join(sections) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    content = render()
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != content:
            parser.exit(1, "Refresh THIRD-PARTY-LICENSES.txt with python scripts/license_notices.py\n")
    else:
        OUTPUT.write_text(content, encoding="utf-8")
