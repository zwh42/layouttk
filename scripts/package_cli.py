"""Package the CLI, notices, and local usage references from one tag."""

import argparse
import gzip
import hashlib
import json
import shutil
import subprocess
import tarfile
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from check_native_deps import check as check_native_deps


def check_generation(root, exe):
    assets = Path("skills/layouttk/assets")
    if not (root / assets / "pattern-array.json").exists():
        return  # This script can also package older releases.
    for name, args in [
        ("prompt", ["--prompt", "在 7/0 层生成 3 列 2 行矩形阵列，尺寸 80×40 nm，周期 200×120 nm"]),
        ("pattern", [assets / "pattern-array.json"]),
        ("image", [assets / "image-array.json", "--image", assets / "mona-lisa/mona-lisa.jpg"]),
    ]:
        dest = root / f"{name}.oas"
        command = [exe, "generate", *args]
        report = json.loads(subprocess.check_output(command, cwd=root))["report"]
        if dest.exists() or not report["audit"]["passes"]:
            raise ValueError(f"Unexpected {name} preview")
        subprocess.run([*command, "-o", dest], cwd=root, check=True, stdout=subprocess.DEVNULL)
        if hashlib.sha256(dest.read_bytes()).hexdigest() != report["sha256"]:
            raise ValueError(f"Packaged {name} output differs from its preview")


def normalized_member(member):
    member.uid = member.gid = member.mtime = 0
    member.uname = member.gname = ""
    return member


def check_archive(path, target, version, binary, smoke):
    """Read back what users download. Run the bundled examples on native builds."""
    dirname = f"layouttk-{version}-{target}"
    suffix = ".zip" if "-windows-" in target else ".tar.gz"
    if path.name != dirname + suffix:
        raise ValueError(f"Unexpected CLI archive name: {path.name}")
    with TemporaryDirectory() as tmp:
        # Only unpack the new archive produced by this invocation.
        shutil.unpack_archive(path, tmp)
        root = Path(tmp) / dirname
        exe = root / binary.name
        for name in ("LICENSE", "NOTICE", "THIRD-PARTY-LICENSES.txt",
                     "docs/en/command-line.md", "docs/zh-CN/command-line.md",
                     "skills/layouttk/SKILL.md"):
            if not (root / name).is_file():
                raise ValueError(f"Missing CLI bundle file: {name}")
        if exe.read_bytes() != binary.read_bytes():
            raise ValueError("Packaged executable differs from the supplied build")
        if not smoke:
            return
        check_native_deps(exe)
        result = subprocess.check_output([exe, "--version"], cwd=root, text=True)
        if result.strip() != f"layouttk {version}":
            raise ValueError(f"CLI reports a different version: {result}")
        check_generation(root, exe)
        if not (root / "docs/en/layout-exchange.md").is_file():
            return
        samples = Path("docs/downloads")
        inputs = Path("tests/fixtures/public_layouts")
        mzi = inputs / "openebl-mzi.oas"
        inv = inputs / "sky130-inv.gds"
        if (root / "docs/en/viewer-3d.md").is_file():
            for name in ("docs/zh-CN/viewer-3d.md", "docs/en/_extra/asap7-3d.html"):
                if not (root / name).is_file():
                    raise ValueError(f"Missing 3D example or guide: {name}")
            preview = json.loads(subprocess.check_output(
                [exe, "view", "3d", inv, "inverter.html", "--format", "json"], cwd=root,
            ))["report"]["view3d"]
            html = (root / "inverter.html").read_bytes()
            if (len(preview["layers"]) != 17 or preview["shapes"] != 46
                    or preview["triangles"] != 544 or preview["size_bytes"] != len(html)
                    or b'id="model"' not in html):
                raise ValueError("Unexpected packaged 3D inverter view")
        report = json.loads((root / samples / "splitter/review.json").read_bytes())
        window = ",".join(map(str, report["window"]))
        subprocess.run([exe, "view", "svg", mzi, "test.svg", "--cell", report["cell"],
                        f"--window={window}", "--lyp", samples / "splitter/ports.lyp"],
                       cwd=root, check=True)
        if (root / "test.svg").read_bytes() != (root / samples / "splitter/splitter.svg").read_bytes():
            raise ValueError("Packaged CLI produced an unexpected SVG")
        for example, src, out in (("vertex", inv, "test.gds"), ("instance", mzi, "test.oas")):
            sample = samples / example
            subprocess.run([exe, "edit", src, sample / "edit.json", out], cwd=root, check=True)
            review = json.loads((root / sample / "review.json").read_bytes())
            if hashlib.sha256((root / out).read_bytes()).hexdigest() != review["cli"]["sha256"]:
                raise ValueError(f"Unexpected {example} edit from packaged CLI")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--smoke", action="store_true", help="Run the packaged binary on this host")
    args = parser.parse_args()

    manifest = tomllib.loads((args.source / "Cargo.toml").read_text())
    version = manifest["package"]["version"]
    name = f"layouttk-{version}-{args.target}"
    args.out.mkdir(parents=True, exist_ok=True)

    with TemporaryDirectory() as tmp:
        bundle = Path(tmp) / name
        bundle.mkdir()
        shutil.copy2(args.binary, bundle / args.binary.name)
        for filename in ("LICENSE", "NOTICE", "THIRD-PARTY-LICENSES.txt"):
            shutil.copy2(args.source / filename, bundle / filename)
        shutil.copytree(args.source / "licenses", bundle / "licenses")
        for lang in ("en", "zh-CN"):
            docs = bundle / "docs" / lang
            docs.mkdir(parents=True)
            for filename in (
                "command-line.md", "interoperability.md", "python-api.md",
                "python-workflows.md", "polygon-drafts.md", "raster-images.md",
            ):
                shutil.copy2(args.source / "docs" / lang / filename, docs / filename)
            # The manual workflow can also package tags before desktop editing.
            for filename in ("layout-exchange.md", "industry-workflows.md", "agents.md"):
                guide = args.source / "docs" / lang / filename
                if guide.is_file():
                    shutil.copy2(guide, docs / filename)
        shutil.copy2(args.source / "docs/en/getting-started.md", bundle / "docs/en")
        quick_start = (args.source / "docs/quick-start.zh-CN.md").read_text(encoding="utf-8")
        (bundle / "docs/zh-CN/getting-started.md").write_text(
            quick_start.replace("](zh-CN/", "]("), encoding="utf-8", newline="\n",
        )
        skill_zip = args.source / "docs/downloads/layouttk-agent-examples.zip"
        if skill_zip.is_file():
            with ZipFile(skill_zip) as skill:
                skill.extractall(bundle / "skills")
        else:
            shutil.copytree(args.source / ".agents/skills/layouttk", bundle / "skills/layouttk")
        if (bundle / "docs/en/layout-exchange.md").is_file():
            # Mirror the source-relative paths used by the walkthrough, so the
            # commands also work on an offline host without a git checkout.
            fixture = Path("tests/fixtures/public_layouts")
            (bundle / fixture / "licenses").mkdir(parents=True)
            for file in ("README.md", "sky130-inv.gds", "openebl-mzi.oas",
                         "licenses/SKY130-Apache-2.0.txt", "licenses/SiEPIC-MIT.txt"):
                shutil.copy2(args.source / fixture / file, bundle / fixture / file)
            for example in ("splitter", "vertex", "instance"):
                folder = Path("docs/downloads") / example
                if (args.source / folder).is_dir():
                    shutil.copytree(args.source / folder, bundle / folder)
            viewer = ""
            if (args.source / "docs/en/viewer-3d.md").is_file():
                # The manual packaging workflow also accepts tags before 3D review.
                demo = Path("docs/en/_extra/asap7-3d.html")
                (bundle / demo.parent).mkdir()
                shutil.copy2(args.source / demo, bundle / demo)
                (bundle / "docs/images").mkdir()
                for lang, suffix in (("en", ""), ("zh-CN", "-zh")):
                    guide = Path("docs") / lang / "viewer-3d.md"
                    content = (args.source / guide).read_text(encoding="utf-8")
                    content = content.replace(
                        "https://raw.githubusercontent.com/zwh42/layouttk/main/docs/images/",
                        "../images/",
                    ).replace("https://layouttk.readthedocs.io/en/latest/asap7-3d.html",
                              "../en/_extra/asap7-3d.html")
                    (bundle / guide).write_text(content, encoding="utf-8", newline="\n")
                    for stem in ("viewer-3d", "viewer-3d-section"):
                        image = Path(f"docs/images/{stem}{suffix}.png")
                        shutil.copy2(args.source / image, bundle / image)
                viewer = (
                    "\n## 3D\n\n"
                    "[Open the ASAP7 example](docs/en/_extra/asap7-3d.html) or run the "
                    "command below and open `inverter.html`. Press **X** for a cross section. "
                    "[3D guide](docs/en/viewer-3d.md)\n\n"
                    "[打开 ASAP7 示例](docs/en/_extra/asap7-3d.html)，或运行下方命令后打开 "
                    "`inverter.html`。按 **X** 剖切。[三维审图](docs/zh-CN/viewer-3d.md)\n\n"
                    "```sh\n"
                    "./layouttk view 3d tests/fixtures/public_layouts/sky130-inv.gds inverter.html\n"
                    "```\n"
                )
            generation = ""
            if (bundle / "skills/layouttk/assets/pattern-array.json").exists():
                generation = (
                    "\n## OASIS\n\n"
                    "Preview a pattern or write an image array with the standalone CLI. "
                    "See skills/layouttk/references/generation.en.md.\n\n"
                    "使用独立 CLI 预览图形或写入图片阵列，详见 skills/layouttk/references/generation.zh-CN.md。\n\n"
                    "```sh\n"
                    './layouttk generate --prompt "在 7/0 层生成 3 列 2 行矩形阵列，尺寸 80×40 nm，周期 200×120 nm"\n'
                    "./layouttk generate skills/layouttk/assets/image-array.json "
                    "--image skills/layouttk/assets/mona-lisa/mona-lisa.jpg -o portrait.oas\n"
                    "```\n"
                )
            (bundle / "START.md").write_text(
                "# layouttk CLI\n\n"
                "Run `./layouttk --version` here (PowerShell `.\\layouttk.exe --version`). "
                "Use this binary for the CLI commands in docs/en/layout-exchange.md. "
                "The two example layouts, layer profile, edit requests, reports and licenses are included. "
                "The desktop application and Python package install separately. "
                "Offline agent exercises are in skills/layouttk/references/workflows.en.md.\n\n"
                "在解压目录中运行 `./layouttk --version`，PowerShell 使用 `.\\layouttk.exe --version`。"
                "使用本目录的程序执行 docs/zh-CN/layout-exchange.md 中的 CLI 命令。"
                "包内含两份版图、图层表、改点请求、核验报告和许可。桌面应用和 Python 包单独安装。"
                "内网 Agent 练习见 skills/layouttk/references/workflows.zh-CN.md。\n" + viewer + generation,
                encoding="utf-8", newline="\n",
            )

        if "-windows-" in args.target:
            archive_path = args.out / f"{name}.zip"
            with ZipFile(archive_path, "w") as archive:
                for path in sorted(bundle.rglob("*")):
                    if path.is_file():
                        member = ZipInfo(path.relative_to(bundle.parent).as_posix())
                        archive.writestr(member, path.read_bytes(), compress_type=ZIP_DEFLATED)
        else:
            archive_path = args.out / f"{name}.tar.gz"
            with archive_path.open("wb") as stream:
                with gzip.GzipFile(fileobj=stream, filename="", mode="wb", mtime=0) as compressed:
                    with tarfile.open(fileobj=compressed, mode="w") as archive:
                        archive.add(bundle, arcname=name, filter=normalized_member)
        check_archive(archive_path, args.target, version, args.binary, args.smoke)
        print(archive_path)


if __name__ == "__main__":
    main()
