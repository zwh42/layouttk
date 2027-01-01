"""Validate release artifacts and compare them with immutable registry uploads."""

import argparse
import hashlib
import json
import re
import shutil
import sys
import tarfile
import time
import tomllib
from email import message_from_bytes
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zipfile import ZipFile


def check_notices(path, files, prefix):
    rust_notices = sorted(Path("licenses").glob("RUST-STDLIB-*.html"))
    if not rust_notices:
        sys.exit("Rust standard library notice is missing from licenses/")
    expected = ["LICENSE", "NOTICE", "THIRD-PARTY-LICENSES.txt"]
    expected.append("licenses/BSL-1.0-gdspy.txt")
    expected.extend(p.as_posix() for p in rust_notices)
    for filename in expected:
        if f"{prefix}/{filename}" not in files:
            sys.exit(f"{path.name} is missing {filename}")


def check_distributions(directory, cargo):
    from packaging.utils import parse_sdist_filename, parse_wheel_filename
    from packaging.version import Version

    expected_tags = [
        "manylinux_2_28_x86_64",
        "manylinux_2_28_aarch64",
        r"macosx_\d+_\d+_x86_64",
        r"macosx_\d+_\d+_arm64",
        "win_amd64",
    ]
    platforms = []
    sdists = 0
    readme = Path(cargo["readme"]).read_text(encoding="utf-8").strip()
    for path in directory.iterdir():
        if path.name.endswith(".tar.gz"):
            name, version = parse_sdist_filename(path.name)
            with tarfile.open(path, "r:gz") as sdist:
                prefix = path.name.removesuffix(".tar.gz")
                check_notices(path, sdist.getnames(), prefix)
                metadata = sdist.extractfile(f"{prefix}/PKG-INFO").read()
            sdists += 1
        elif path.suffix == ".whl":
            name, version, _, tags = parse_wheel_filename(path.name)
            with ZipFile(path) as wheel:
                # Wheel metadata uses the distribution and version components from the filename.
                stem = "-".join(path.name.split("-")[:2])
                check_notices(path, wheel.namelist(), f"{stem}.dist-info/licenses")
                metadata = wheel.read(f"{stem}.dist-info/METADATA")
            if not all(t.interpreter == "cp311" and t.abi == "abi3" for t in tags):
                sys.exit(f"Expected a CPython 3.11+ abi3 wheel: {path.name}")
            matches = [p for p in expected_tags if any(re.fullmatch(p, t.platform) for t in tags)]
            if len(matches) != 1:
                sys.exit(f"Unexpected wheel platform: {path.name}")
            platforms.extend(matches)
        else:
            sys.exit(f"Unexpected file in distribution directory: {path.name}")
        if name != cargo["name"] or version != Version(cargo["version"]):
            sys.exit(f"Distribution name/version disagrees with Cargo.toml: {path.name}")
        message = message_from_bytes(metadata)
        if message["License-Expression"] != cargo["license"]:
            sys.exit(f"Distribution license disagrees with Cargo.toml: {path.name}")
        description = message.get_payload(decode=True).decode("utf-8")
        if description.replace("\r\n", "\n").strip() != readme:
            sys.exit(f"Packaged description differs from the public README: {path.name}")
    if sdists != 1 or sorted(platforms) != sorted(expected_tags):
        sys.exit(f"Expected one sdist and five distinct platform wheels; found {sorted(directory.iterdir())}")


def registry_json(url):
    request = Request(url, headers={"User-Agent": "layouttk release verification (github.com/zwh42/layouttk)"})
    try:
        with urlopen(request, timeout=30) as response:
            return json.load(response)
    except HTTPError as error:
        if error.code == 404:
            return None
        raise


def verify_digest(path, expected):
    with path.open("rb") as file:
        actual = hashlib.file_digest(file, "sha256").hexdigest()
    if actual != expected:
        sys.exit(f"Registry checksum mismatch for {path.name}: registry {expected}, local {actual}")


def check_crate(path, cargo):
    name, version = cargo["name"], cargo["version"]
    if path.name != f"{name}-{version}.crate":
        sys.exit(f"Unexpected Cargo archive: {path.name}")
    data = registry_json(f"https://crates.io/api/v1/crates/{name}/{version}")
    if data is None:
        print("exists=false")
        return
    release = data["version"]
    if release["yanked"]:
        sys.exit(f"{name} {version} was yanked from crates.io")
    verify_digest(path, release["checksum"])
    print("exists=true")


def check_pypi(directory, name, require_all):
    files = sorted(directory.iterdir())
    (sdist,) = directory.glob("*.tar.gz")
    version = sdist.name.removeprefix(name + "-").removesuffix(".tar.gz")
    # Allow the public JSON API to catch up with a completed upload.
    for attempt in range(7 if require_all else 1):
        if attempt:
            time.sleep(10)
        release = registry_json(f"https://pypi.org/pypi/{name}/{version}/json")
        public = {f["filename"]: f for f in release["urls"]} if release is not None else {}
        missing = []
        for path in files:
            entry = public.get(path.name)
            if entry is None:
                missing.append(path.name)
                continue
            if entry["yanked"]:
                sys.exit(f"{path.name} was yanked from PyPI")
            verify_digest(path, entry["digests"]["sha256"])
        if not require_all or not missing:
            return
    sys.exit(f"Files missing from PyPI: {', '.join(missing)}")


def stage_public(tag, directory, name):
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        sys.exit("Expected a stable release tag such as v0.2.0")
    version = tag[1:]
    release = registry_json(f"https://pypi.org/pypi/{name}/{version}/json")
    crate = registry_json(f"https://crates.io/api/v1/crates/{name}/{version}")
    if release is None or crate is None or crate["version"]["yanked"]:
        sys.exit(f"Publish {name} {version} on PyPI and crates.io before attaching its archives")

    artifacts = []
    for entry in release["urls"]:
        filename = entry["filename"]
        if entry["yanked"] or Path(filename).name != filename:
            sys.exit(f"Unexpected public archive: {filename}")
        artifacts.append((filename, entry["url"], entry["digests"]["sha256"]))
    filename = f"{name}-{version}.crate"
    artifacts.append((
        filename,
        f"https://static.crates.io/crates/{name}/{filename}",
        crate["version"]["checksum"],
    ))
    for filename, url, digest in artifacts:
        path = directory / filename
        request = Request(url, headers={"User-Agent": "layouttk release verification"})
        with urlopen(request, timeout=30) as response, path.open("wb") as file:
            shutil.copyfileobj(response, file)
        verify_digest(path, digest)
        print(f"Verified {filename}")


def release_targets(notes):
    """Keep the legacy full pipeline unless the version's notes select GitHub."""
    if not notes.exists():
        return "all"
    lines = notes.read_text(encoding="utf-8").splitlines()
    markers = [line for line in lines if re.match(r"\s*<!--\s*release-targets\b", line, re.I)]
    if not markers:
        return "all"
    if markers != [lines[0]] or lines[0] not in ("<!-- release-targets: github -->", "<!-- release-targets: all -->"):
        sys.exit("Expected one release-targets marker on the first line (github or all)")
    return lines[0].split()[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    tag = commands.add_parser("tag")
    tag.add_argument("tag")
    tag.add_argument("--targets", action="store_true", help="Print release scope for GitHub Actions")
    commands.add_parser("distributions").add_argument("directory", type=Path)
    commands.add_parser("crate").add_argument("archive", type=Path)
    commands.add_parser("check-pypi").add_argument("directory", type=Path)
    commands.add_parser("audit-pypi").add_argument("directory", type=Path)
    stage = commands.add_parser("stage-public")
    stage.add_argument("tag")
    stage.add_argument("directory", type=Path)
    args = parser.parse_args()
    with Path("Cargo.toml").open("rb") as file:
        cargo = tomllib.load(file)["package"]

    if args.command == "tag":
        expected = "v" + cargo["version"]
        if args.tag != expected:
            sys.exit(f"Expected tag {expected} from Cargo.toml, got {args.tag}")
        targets = release_targets(Path("docs/release-notes") / f"{expected}.md")
        if args.targets:
            print(f"targets={targets}")
    elif args.command == "distributions":
        check_distributions(args.directory, cargo)
    elif args.command == "crate":
        check_crate(args.archive, cargo)
    elif args.command == "stage-public":
        stage_public(args.tag, args.directory, cargo["name"])
    else:
        check_pypi(args.directory, cargo["name"], require_all=args.command == "audit-pypi")


if __name__ == "__main__":
    main()
