"""Verify an installed CI wheel and run the Python interoperability suite against it."""

import argparse
import hashlib
import importlib
import json
import os
import platform
import subprocess
import sys
import tempfile
from collections import Counter
from importlib.metadata import distribution, version
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]


def verify_install(wheel):
    native = importlib.import_module("layouttk._native")
    installed = distribution("layouttk")
    if Path(native.__file__).resolve() not in {
        installed.locate_file(p).resolve() for p in installed.files or ()
    }:
        sys.exit(
            f"Imported extension is outside the installed distribution: {native.__file__}"
        )
    with wheel.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    origin = json.loads(installed.read_text("direct_url.json") or "{}")
    if origin.get("archive_info", {}).get("hashes", {}).get("sha256") != digest:
        sys.exit(
            f"Install the local wheel directly with pip before checking {wheel.name}"
        )
    return digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("--require-gdspy", action="store_true")
    args = parser.parse_args()
    digest = verify_install(args.wheel)
    packages = {
        "numpy": "numpy",
        "torch": "torch",
        "gdstk": "gdstk",
        "klayout": "klayout.db",
        "mcp": "mcp",
        "Pillow": "PIL.Image",
    }
    if args.require_gdspy:
        packages["gdspy"] = "gdspy"
    for module in packages.values():
        importlib.import_module(module)
    with tempfile.TemporaryDirectory() as directory:
        report = Path(directory) / "tests.xml"
        result = subprocess.run(
            [
                sys.executable,
                "-I",
                "-m",
                "pytest",
                "-q",
                "-rs",
                "--junitxml",
                str(report),
                str(ROOT / "tests"),
            ],
            cwd=directory,
        )
        if result.returncode:
            sys.exit(result.returncode)
        cases = ElementTree.parse(report).findall(".//testcase")
    totals = Counter()
    skips = Counter()
    for case in cases:
        name = case.get("name", "")
        group = case.get("classname", "").rsplit(".", 1)[-1]
        skipped = case.find("skipped")
        if skipped is None:
            totals[group] += 1
            continue
        reason = skipped.get("message", "")
        if (
            name == "test_torch_accelerator_roundtrip"
            and reason == "requires a CUDA or MPS device"
        ):
            skips["no CUDA/MPS device"] += 1
        elif not args.require_gdspy and "could not import 'gdspy'" in reason:
            skips["optional gdspy comparison"] += 1
        else:
            sys.exit(f"Required test skipped: {group}.{name}: {reason}")
    focus = (
        "test_interop",
        "test_mcp",
        "test_generation",
        "test_properties_repetitions",
        "test_arrays",
        "test_raster",
        "test_workflows",
    )
    if not all(totals[group] for group in focus):
        sys.exit(f"Missing interoperability test results: {totals}")
    lines = [
        f"### {platform.system()} {platform.machine()} · Python {platform.python_version()}",
        f"- Wheel: `{args.wheel.name}`",
        f"- SHA-256: `{digest}`",
        "- Dependencies: " + ", ".join(f"{name} {version(name)}" for name in packages),
        f"- {sum(totals.values())} passed, {sum(skips.values())} skipped",
        *[f"- {group}: {totals[group]} passed" for group in focus],
        *[f"- {reason}: {count} skipped" for reason, count in skips.items()],
    ]
    summary = "\n".join(lines) + "\n"
    print(summary)
    if output := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(output, "a", encoding="utf-8") as stream:
            stream.write(summary)


if __name__ == "__main__":
    main()
