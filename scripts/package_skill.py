"""Build or verify the offline layouttk Skill from the repository copy."""

import argparse
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".agents/skills/layouttk"
ARCHIVE = ROOT / "docs/downloads/layouttk-agent-examples.zip"


def members():
    files = {"layouttk/LICENSE": (ROOT / "LICENSE").read_bytes()}
    for path in sorted(SKILL.rglob("*")):
        rel = path.relative_to(SKILL)
        if path.is_symlink():
            raise ValueError(f"Unexpected link in Skill: {rel}")
        if path.is_file() and not any(part.startswith(".") or part == "__pycache__" for part in rel.parts):
            files["layouttk/" + rel.as_posix()] = path.read_bytes()
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    files = members()
    if args.check:
        with ZipFile(ARCHIVE) as archive:
            if sorted(archive.namelist()) != sorted(files):
                raise SystemExit("Offline Skill members differ. Run python scripts/package_skill.py")
            for name, data in files.items():
                if archive.read(name) != data:
                    raise SystemExit(f"Outdated {name}. Run python scripts/package_skill.py")
    else:
        buffer = BytesIO()
        with ZipFile(buffer, "w") as archive:
            for name, data in files.items():
                info = ZipInfo(name)
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info, data, compress_type=ZIP_DEFLATED)
        ARCHIVE.write_bytes(buffer.getvalue())
    print(f"{len(files)} Skill files · {ARCHIVE.name}")


if __name__ == "__main__":
    main()
