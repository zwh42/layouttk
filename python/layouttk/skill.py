"""Install or verify the layouttk Agent Skill shipped in this wheel."""

import argparse
import hashlib
import json
from io import BytesIO
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

from ._native import __version__, _skill_archive


def _files():
    # The archive is compiled into the extension. Never extract a caller-supplied ZIP.
    with ZipFile(BytesIO(_skill_archive())) as archive:
        for name in archive.namelist():
            path = PurePosixPath(name)
            if (len(path.parts) < 2 or path.parts[0] != "layouttk" or ".." in path.parts
                    or "\\" in name or ":" in name):
                raise ValueError(f"Invalid Skill member {name}")
            yield Path(*path.parts[1:]), archive.read(name)


def guide(name="SKILL.md"):
    """Read a Markdown document from the installed archive without disk access."""
    for path, data in _files():
        if path.as_posix() == name and path.suffix == ".md":
            return data.decode("utf-8")
    raise ValueError(f"Unknown guide: {name}")


def install(parent, *, check=False):
    """Create parent/layouttk once, or verify its bundled files without writing."""
    dest = Path(parent).expanduser() / "layouttk"
    if not check:
        dest.mkdir(parents=True, exist_ok=False)
    count = 0
    for rel, data in _files():
        path = dest / rel
        if check:
            if not path.is_file() or path.read_bytes() != data:
                raise ValueError(f"Missing or different Skill file: {path}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(data)
        count += 1
    return dict(version=__version__, directory=str(dest), files=count,
                archive_sha256=hashlib.sha256(_skill_archive()).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"layouttk-skill {__version__}")
    parser.add_argument("action", choices=["install", "check"])
    parser.add_argument("parent", type=Path, help="Parent of the layouttk Skill, e.g. ~/.agents/skills")
    args = parser.parse_args()
    try:
        result = install(args.parent, check=args.action == "check")
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
