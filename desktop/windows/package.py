"""Build an unsigned, per-user installer and matching portable ZIP.

Requires Python 3.11+ and NSIS 3. Start with a fresh self-contained win-x64
publish directory. Run from a trusted checkout, as for build.ps1.
"""

import argparse
import itertools
import os
import shutil
import subprocess
import tempfile
import tomllib
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[2]
VERSION = tomllib.loads((ROOT / "Cargo.toml").read_text(encoding="utf-8"))["package"]["version"]
NAME = f"layouttk-{VERSION}-windows-x64"
PORTABLE = "layouttk-desktop-windows-x64"


def prepare(source, engine, app):
    shutil.copytree(source, app, ignore=shutil.ignore_patterns("*.pdb"))
    if engine:
        shutil.copyfile(engine, app / "layouttk-engine.exe")
    for file in ("Layouttk.exe", "layouttk-engine.exe", "coreclr.dll"):
        with (app / file).open("rb") as stream:
            if stream.read(2) != b"MZ":
                raise ValueError(f"Missing Windows executable header in {file}")
            stream.seek(0x3C)
            offset = int.from_bytes(stream.read(4), "little")
            stream.seek(offset)
            if stream.read(6) != b"PE\0\0\x64\x86":
                raise ValueError(f"Expected an x64 executable in {file}")
    for license_path in ("Microsoft.NETCore.App/LICENSE.TXT",
                         "Microsoft.NETCore.App/THIRD-PARTY-NOTICES.TXT",
                         "Microsoft.WindowsDesktop.App/LICENSE"):
        if not (app / "licenses" / license_path).is_file():
            raise ValueError(f"Missing runtime notice {license_path}")
    for filename in ("LICENSE", "NOTICE", "THIRD-PARTY-LICENSES.txt"):
        shutil.copyfile(ROOT / filename, app / filename)
    shutil.copytree(ROOT / "licenses", app / "licenses", dirs_exist_ok=True)
    fixtures = ROOT / "tests/fixtures/public_layouts"
    (app / "examples/licenses").mkdir(parents=True, exist_ok=True)
    for filename in ("sky130-inv.gds", "openebl-mzi.oas", "README.md",
                     "licenses/SKY130-Apache-2.0.txt", "licenses/SiEPIC-MIT.txt"):
        shutil.copyfile(fixtures / filename, app / "examples" / filename)
    shutil.copyfile(ROOT / "desktop/windows/README.md", app / "README.md")
    for file in ("vertex/change.lyrdb", "vertex/CHANGES.txt", "splitter/ports.lyp"):
        shutil.copy2(ROOT / "docs/downloads" / file, app / "examples")
    shutil.copyfile(ROOT / "desktop/engine/README.md", app / "ENGINE.md")
    for lang in ("en", "zh-CN"):
        shutil.copyfile(ROOT / "docs" / lang / "layout-exchange.md", app / f"layout-exchange.{lang}.md")
        shutil.copyfile(ROOT / "docs" / lang / "desktop.rst", app / f"desktop.{lang}.rst")
    files = sorted(p.relative_to(app) for p in app.rglob("*") if p.is_file())
    for p in files:
        if any(c in p.as_posix() for c in '$"\n\r!*?<>:|\\') or p.name.lower() == "uninstall.exe":
            raise ValueError(f"Invalid payload name: {p}")
    return files


def installer(files):
    label = f"layouttk {VERSION}"
    key = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{NAME}"
    yield rf'''
Unicode true
Name "{label}"
OutFile "{NAME}-setup.exe"
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\Programs\{NAME}"
Icon "layouttk.ico"
UninstallIcon "layouttk.ico"
XPStyle on
LoadLanguageFile "${{NSISDIR}}\Contrib\Language files\English.nlf"
LoadLanguageFile "${{NSISDIR}}\Contrib\Language files\SimpChinese.nlf"
LangString Existing ${{LANG_ENGLISH}} "Choose an empty directory or uninstall {label} first."
LangString Existing ${{LANG_SIMPCHINESE}} "请选择空目录或先卸载 {label}。"
SetCompressor /SOLID zlib
Page instfiles
UninstPage uninstConfirm
UninstPage instfiles
Section
  SetShellVarContext current
  IfFileExists "$INSTDIR\*.*" 0 +3
  MessageBox MB_ICONSTOP|MB_OK "$(Existing)" /SD IDOK
  Abort
  SetOverwrite off'''
    for parent, paths in itertools.groupby(sorted(files, key=lambda p: p.parent), lambda p: p.parent):
        suffix = "" if str(parent) == "." else "\\" + str(parent.as_posix()).replace("/", "\\")
        yield f'  SetOutPath "$INSTDIR{suffix}"'
        for path in paths:
            # File reads a build-host path. Windows makensis treats a forward
            # slash in the filespec as part of the file name.
            source = Path("payload") / path
            yield f'  File "{source}"'
    yield rf'''  SetOutPath "$INSTDIR"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortCut "$SMPROGRAMS\{label}.lnk" "$INSTDIR\Layouttk.exe"
  WriteRegStr HKCU "{key}" "DisplayName" "{label}"
  WriteRegStr HKCU "{key}" "DisplayVersion" "{VERSION}"
  WriteRegStr HKCU "{key}" "DisplayIcon" "$INSTDIR\Layouttk.exe"
  WriteRegStr HKCU "{key}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
SectionEnd
Section "Uninstall"
  SetShellVarContext current
  Delete "$SMPROGRAMS\{label}.lnk"
  DeleteRegKey HKCU "{key}"
  Delete "$INSTDIR\Uninstall.exe"'''
    # Only remove shipped files. Any user-created files keep their parent directory.
    for path in files:
        yield '  Delete "$INSTDIR\\' + path.as_posix().replace("/", "\\") + '"'
    for directory in sorted({d for p in files for d in p.parents if d.parts}, reverse=True):
        yield '  RMDir "$INSTDIR\\' + directory.as_posix().replace("/", "\\") + '"'
    yield '  RMDir "$INSTDIR"\nSectionEnd'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "target/windows")
    parser.add_argument("--engine", type=Path, help="Optional separately built win-x64 engine")
    parser.add_argument("--out", type=Path, default=ROOT / "target/desktop")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        app = tmp / "payload"
        files = prepare(args.source, args.engine, app)
        shutil.copyfile(Path(__file__).with_name("layouttk.ico"), tmp / "layouttk.ico")
        script = tmp / "layouttk.nsi"
        script.write_text("\n".join(installer(files)) + "\n", encoding="utf-8-sig")
        prefix = "/" if os.name == "nt" else "-"
        subprocess.run(["makensis", prefix + "V2", prefix + "WX", script.name], cwd=tmp, check=True)
        archive = tmp / f"{PORTABLE}.zip"
        with ZipFile(archive, "w") as bundle:
            for file in files:
                bundle.writestr(ZipInfo(f"{PORTABLE}/{file.as_posix()}"), (app / file).read_bytes(),
                                compress_type=ZIP_DEFLATED)
        with ZipFile(archive) as bundle:
            if bundle.testzip() or len(bundle.namelist()) != len(files):
                raise ValueError("ZIP contents did not verify")
        for path in (archive, tmp / f"{NAME}-setup.exe"):
            shutil.copyfile(path, args.out / path.name)
            print(args.out / path.name)


if __name__ == "__main__":
    main()
