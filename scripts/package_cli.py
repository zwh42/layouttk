"""Package the CLI, notices, and local usage references from one tag."""

import argparse
import gzip
import shutil
import tarfile
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


def normalized_member(member):
    member.uid = member.gid = member.mtime = 0
    member.uname = member.gname = ""
    return member


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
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
        shutil.copy2(args.source / "docs/en/getting-started.md", bundle / "docs/en")
        quick_start = (args.source / "docs/quick-start.zh-CN.md").read_text(encoding="utf-8")
        (bundle / "docs/zh-CN/getting-started.md").write_text(
            quick_start.replace("](zh-CN/", "]("), encoding="utf-8", newline="\n",
        )
        skill = bundle / "skills" / "layouttk"
        skill.mkdir(parents=True)
        shutil.copy2(args.source / ".agents/skills/layouttk/SKILL.md", skill / "SKILL.md")

        if args.target.endswith("windows-msvc"):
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
        print(archive_path)


if __name__ == "__main__":
    main()
