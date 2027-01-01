"""Verify the exact release set, then assemble the offline kit from tested artifacts.

Only --docs produces additional files. --check validates an already assembled
release, for both the public origin and the independent mirror.
"""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path
from zipfile import ZipFile

from package_npm import TARGETS

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
VERSION = tomllib.loads((ROOT / "Cargo.toml").read_text(encoding="utf-8"))["package"]["version"]
STEM = f"layouttk-{VERSION}"
DESKTOP = [
    f"{STEM}-macos-universal.dmg", f"{STEM}-macos-universal.pkg",
    f"{STEM}-windows-x64-setup.exe", f"layouttk-desktop-{VERSION}-1.el8.x86_64.rpm",
    *(f"layouttk-desktop_{VERSION}-1_{arch}.deb" for arch in ("amd64", "arm64")),
    *(f"layouttk-desktop-linux-{arch}.tar.gz" for arch in ("x86_64", "el8-x86_64", "aarch64")),
    *(f"layouttk-desktop-{arch}.zip" for arch in ("macos-arm64", "macos-universal", "windows-x64")),
]
CLI = [
    f"{STEM}-{target}" + (".zip" if target.endswith("msvc") else ".tar.gz")
    for target in TARGETS
]
AGENT = [f"{STEM}.mcpb", "server.json", f"{STEM}.tgz", "layouttk-agent-examples.zip"]
SOURCE = [f"{STEM}.crate", f"{STEM}.tar.gz", f"{STEM}-source.zip"]
OFFLINE = f"{STEM}-offline.zip"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(dist, complete):
    platforms = (
        r"macosx_\d+_\d+_arm64", r"macosx_\d+_\d+_x86_64",
        "manylinux_2_28_x86_64", "manylinux_2_28_aarch64", "win_amd64",
    )
    wheels = []
    for platform in platforms:
        names = [p.name for p in dist.glob("*.whl")
                 if re.fullmatch(re.escape(STEM) + r"-cp311-abi3-" + platform + r"\.whl", p.name)]
        if len(names) != 1:
            raise ValueError(f"Expected one {platform} wheel, found {names}")
        wheels.extend(names)
    files = set(DESKTOP + CLI + wheels + SOURCE[:2])
    if complete:
        files.update([*AGENT, SOURCE[2], OFFLINE])
    actual = {p.name for p in dist.iterdir()}
    if complete:
        actual.discard("SHA256SUMS")
    if files != actual:
        raise ValueError(f"Missing {sorted(files - actual)}, unexpected {sorted(actual - files)}")
    for name in files:
        path = dist / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size == 0:
            raise ValueError(f"Invalid release artifact {name}")
    if complete:
        metadata = json.loads((dist / "server.json").read_bytes())
        package, = metadata["packages"]
        if (metadata["version"] != VERSION or metadata["name"] != "io.github.zwh42/layouttk"
                or package["fileSha256"] != digest(dist / AGENT[0])
                or package["identifier"] != f"https://github.com/zwh42/layouttk/releases/download/v{VERSION}/{AGENT[0]}"):
            raise ValueError("MCP Registry metadata differs from the extension")
        if digest(dist / AGENT[3]) != digest(ROOT / "docs/downloads" / AGENT[3]):
            raise ValueError("Skill differs from this release")
    print(f"Verified {len(files)} release files for {VERSION}", flush=True)
    return wheels


def run(*args, cwd=ROOT):
    subprocess.run(args, check=True, cwd=cwd)


def assemble(dist, docs):
    wheels = verify(dist, False)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        stage = work / "kit"
        cli = stage / "cli"
        cli.mkdir(parents=True)
        for name in CLI:
            shutil.copyfile(dist / name, cli / name)
        sums = cli / "SHA256SUMS"
        sums.write_text("".join(f"{digest(cli / name)}  {name}\n" for name in CLI), encoding="utf-8")
        run(sys.executable, SCRIPTS / "package_npm.py", cli, work / "package")
        sums.unlink()
        run("npm", "pack", "--ignore-scripts", "--pack-destination", dist, cwd=work / "package")
        run("npm", "install", "--offline", "--no-audit", "--no-fund", "--ignore-scripts",
            "--prefix", work / "installed", dist / AGENT[2], cwd=work)
        installed = work / "installed/node_modules/.bin/layouttk"
        if subprocess.check_output([installed, "--version"], text=True, cwd=work).strip() != f"layouttk {VERSION}":
            raise ValueError("Unexpected version in npm package")
        run(installed, "skill", work / "embedded.zip", cwd=work)
        if digest(work / "embedded.zip") != digest(ROOT / "docs/downloads" / AGENT[3]):
            raise ValueError("Embedded Skill differs from this release")
        run(sys.executable, "-I", SCRIPTS / "package_mcp.py", dist, "--wheels", dist)
        run(sys.executable, "-I", SCRIPTS / "check_mcp.py", dist / AGENT[0], "--wheels", dist, "--require-bundled")
        shutil.copyfile(ROOT / "docs/downloads" / AGENT[3], dist / AGENT[3])
        run("git", "archive", "--format=zip", f"--prefix={STEM}/", "-o", dist / SOURCE[2], "HEAD")
        with ZipFile(dist / SOURCE[2]) as archive:
            if archive.read(f"{STEM}/Cargo.toml") != (ROOT / "Cargo.toml").read_bytes():
                raise ValueError("Commit the release version before archiving")
        for folder, names in [("desktop", DESKTOP), ("source", SOURCE), ("python", wheels), ("agent", AGENT)]:
            (stage / folder).mkdir()
            for name in names:
                shutil.copyfile(dist / name, stage / folder / name)
        run(sys.executable, SCRIPTS / "build_preview.py", stage, "--docs", docs, "--zip")
        shutil.move(work / OFFLINE, dist / OFFLINE)
    verify(dist, True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dist", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--docs", type=Path, help="Merged bilingual Sphinx HTML for the offline ZIP")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.docs:
        assemble(args.dist.resolve(strict=True), args.docs.resolve(strict=True))
    else:
        verify(args.dist, True)


if __name__ == "__main__":
    main()
