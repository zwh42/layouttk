"""Package GTK archives as Ubuntu DEBs and an EL8 RPM.

Run after build.sh --musl-x64 and build-el8.sh. Requires Python 3.11+
and nFPM on PATH. No system installation or packaging scripts are run.
"""

import argparse
import json
import subprocess
import tarfile
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXED = "/usr/lib/layouttk"
VERSION = tomllib.loads((ROOT / "Cargo.toml").read_text(encoding="utf-8"))["package"]["version"]


def package(archive, output, kind, preview, arch="amd64"):
    deb = kind == "deb"
    # Both dpkg and EL8 rpm compare a tilde suffix before the final release.
    version = VERSION.replace("-", "~", 1)
    release = "0.preview" if preview else "1"
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        with tarfile.open(archive) as bundle:
            bundle.extractall(tmp, filter="data")
        tree = tmp / archive.name.removesuffix(".tar.gz")
        binary = tree / "layouttk-engine"
        with binary.open("rb") as stream:
            header = stream.read(20)
        if header[:6] != b"\x7fELF\x02\x01" or header[18:20] != {"amd64": b"\x3e\0", "arm64": b"\xb7\0"}[arch]:
            raise ValueError(f"Expected a Linux {arch} engine")
        for name in ["layouttk-viewer", "engine.py", "native3d.py", "stack_gl.py", "delivery.py", "drawing.py", "polygons.py", "layouttk.png",
                     "ui_text.py", "start.py", "zh-CN.json", "examples/sky130-inv.gds",
                     "artwork/inverter.png", "artwork/photonic.png", "artwork/lockup-light.png",
                     "artwork/lockup-dark.png", "LICENSE", "THIRD-PARTY-LICENSES.txt", "examples/openebl-mzi.oas"]:
            if not (tree / name).is_file():
                raise ValueError(f"Missing {name}")
        # RPM owns only the directories explicitly included in the manifest.
        contents = [dict(dst=FIXED, type="dir")] if not deb else []
        for file in sorted(tree.rglob("*")):
            if not deb and file.is_dir():
                contents.append(dict(dst=f"{FIXED}/{file.relative_to(tree)}", type="dir"))
            if file.is_file():
                contents.append(dict(src=str(file), dst=f"{FIXED}/{file.relative_to(tree)}",
                                     file_info={"mode": 0o755 if file.name in
                                                ("layouttk-engine", "layouttk-viewer") else 0o644}))
        contents.extend([
            dict(src=f"{FIXED}/layouttk-viewer", dst="/usr/bin/layouttk-viewer", type="symlink"),
            dict(src=str(Path(__file__).with_name("layouttk.desktop").resolve()),
                 dst="/usr/share/applications/layouttk.desktop"),
            dict(src=str(tree / "layouttk.png"), dst="/usr/share/pixmaps/layouttk.png"),
        ])
        config = dict(
            name="layouttk-desktop", arch=arch, platform="linux", version=version,
            version_schema="none",
            release=release, license="MIT", maintainer="layouttk contributors",
            homepage="https://github.com/zwh42/layouttk",
            description="Review GDSII and OASIS in 2D and 3D, export SVG clips and save layout copies.",
            depends=(["python3 (>= 3.11)", "python3-gi", "python3-gi-cairo", "python3-cairo",
                      "gir1.2-gtk-4.0 (>= 4.10)", "libepoxy0"] if deb else
                     ["python3", "python3-gobject", "python3-cairo", "gtk3", "librsvg2", "libepoxy"]),
            contents=contents,
        )
        if preview and deb:
            config["version"] = version + "~preview"
            config["release"] = "1"
        manifest = tmp / "nfpm.yaml"
        manifest.write_text(json.dumps(config), encoding="utf-8")
        filename = (f"layouttk-desktop_{config['version']}-{config['release']}_{arch}.deb" if deb else
                    f"layouttk-desktop-{version}-{release}.el8.x86_64.rpm")
        subprocess.run(["nfpm", "package", "--config", str(manifest), "--packager", kind,
                        "--target", str(output / filename)], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "target/desktop")
    parser.add_argument("--preview", action="store_true", help="Mark unreleased builds as previews")
    parser.add_argument("--arm64", action="store_true", help="Also build the aarch64 DEB")
    parser.add_argument("--only", choices=("amd64", "arm64", "el8"),
                        help="Package a single archive on its native build host")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for fmt, suffix in [("deb", "x86_64"), ("rpm", "el8-x86_64")]:
        if args.only and args.only != ("amd64" if fmt == "deb" else "el8"):
            continue
        archive = ROOT / f"target/desktop/layouttk-desktop-linux-{suffix}.tar.gz"
        package(archive, args.out, fmt, args.preview)
    if args.only == "arm64" or (not args.only and args.arm64):
        package(ROOT / "target/desktop/layouttk-desktop-linux-aarch64.tar.gz",
                args.out, "deb", args.preview, arch="arm64")


if __name__ == "__main__":
    main()
