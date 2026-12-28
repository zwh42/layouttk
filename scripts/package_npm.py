"""Stage a self-contained npm CLI from a verified GitHub release directory."""

import argparse
import hashlib
import json
import shutil
import tarfile
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

TARGETS = {
    "aarch64-apple-darwin": "darwin-arm64",
    "x86_64-apple-darwin": "darwin-x64",
    "aarch64-unknown-linux-musl": "linux-arm64",
    "x86_64-unknown-linux-musl": "linux-x64",
    "x86_64-pc-windows-msvc": "win32-x64.exe",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "release", type=Path, help="CLI archives and trusted SHA256SUMS"
    )
    parser.add_argument("out", type=Path, help="New directory for npm pack")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    version = tomllib.loads((root / "Cargo.toml").read_text())["package"]["version"]
    sums = {
        name: sha
        for sha, name in (
            line.split()
            for line in (args.release / "SHA256SUMS").read_text().splitlines()
        )
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.out.exists():
        parser.error("Output directory already exists")
    with TemporaryDirectory(dir=args.out.parent) as temp:
        package = Path(temp) / "package"
        binaries = package / "bin"
        binaries.mkdir(parents=True)
        for target, filename in TARGETS.items():
            prefix = f"layouttk-{version}-{target}"
            windows = filename.endswith(".exe")
            archive = args.release / (prefix + (".zip" if windows else ".tar.gz"))
            with archive.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != sums.get(
                    archive.name
                ):
                    parser.error(f"Missing or invalid SHA-256 for {archive.name}")
                stream.seek(0)
                if windows:
                    with ZipFile(stream) as bundle:
                        data = bundle.read(f"{prefix}/layouttk.exe")
                else:
                    with tarfile.open(fileobj=stream, mode="r:gz") as bundle:
                        data = bundle.extractfile(f"{prefix}/layouttk").read()
            binary = binaries / filename
            binary.write_bytes(data)
            binary.chmod(0o755)

        for name in ("LICENSE", "NOTICE", "THIRD-PARTY-LICENSES.txt"):
            shutil.copy2(root / name, package)
        shutil.copytree(root / "licenses", package / "licenses")
        for name in ("layouttk.cjs", "README.md"):
            shutil.copy2(root / "npm" / name, package)
        manifest = json.loads((root / "npm/package.json").read_text())
        del manifest["private"]
        manifest["version"] = version
        (package / "package.json").write_text(json.dumps(manifest, indent=2) + "\n")
        package.rename(args.out)


if __name__ == "__main__":
    main()
