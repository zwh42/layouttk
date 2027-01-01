"""Reject non-system dynamic dependencies of the standalone CLI and Rust helpers."""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

# Imports used by the Rust standard library on the supported Windows targets.
# Keep this explicit: finding a DLL on the build runner does not make it a
# Windows component. In particular the MSVC redistributable must not leak in.
WINDOWS_DLLS = {
    "advapi32.dll", "bcrypt.dll", "bcryptprimitives.dll", "crypt32.dll", "dbghelp.dll",
    "gdi32.dll", "kernel32.dll", "kernelbase.dll", "msvcrt.dll", "ntdll.dll", "ole32.dll",
    "oleaut32.dll", "psapi.dll", "rpcrt4.dll", "secur32.dll", "shell32.dll", "shlwapi.dll",
    "user32.dll", "userenv.dll", "version.dll", "ws2_32.dll",
}


def imports(system, listing):
    if system == "linux":
        if "Program Headers:" not in listing or re.search(r"\(NEEDED\)|\bINTERP\b", listing):
            raise ValueError("Expected static musl with no interpreter or shared libraries")
        return []
    if system == "darwin":
        # otool -arch all lists each slice of a universal binary.
        names = {line.strip().split(" (compatibility version", 1)[0]
                 for line in listing.splitlines() if line.startswith(("\t", " "))}
        unexpected = {lib for lib in names if not lib.startswith(("/usr/lib/", "/System/Library/"))}
    elif system == "win32":
        names = {line.strip().lower() for line in listing.splitlines()
                 if line.strip().lower().endswith(".dll")}
        unexpected = {name for name in names if name not in WINDOWS_DLLS
                      and not re.fullmatch(r"api-ms-win-(?:core|security|crt)-[a-z0-9-]+\.dll", name)}
    else:
        raise ValueError(f"Unsupported native build host {system}")
    if not names:
        raise ValueError("The dependency inspector did not report any system imports")
    if unexpected:
        raise ValueError(f"Unexpected runtime dependencies: {sorted(unexpected)}")
    return sorted(names)


def dumpbin():
    executable = shutil.which("dumpbin.exe")
    if executable:
        return executable
    vswhere = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft Visual Studio/Installer/vswhere.exe"
    found = subprocess.check_output(
        [vswhere, "-latest", "-products", "*", "-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
         "-find", r"VC\Tools\MSVC\*\bin\Hostx64\x64\dumpbin.exe", "-utf8"],
        encoding="utf-8-sig",
    ).splitlines()
    if not found:
        raise ValueError("MSVC dumpbin not found")
    return sorted(found)[-1]


def check(binary):
    if sys.platform == "linux":
        command = ["readelf", "-W", "-l", "-d"]
    elif sys.platform == "darwin":
        command = ["otool", "-arch", "all", "-L"]
    elif sys.platform == "win32":
        command = [dumpbin(), "/nologo", "/dependents"]
    else:
        raise ValueError(f"Unsupported native build host {sys.platform}")
    listing = subprocess.check_output(
        [*command, Path(binary).resolve(strict=True)], env={**os.environ, "LC_ALL": "C"},
        encoding="utf-8", errors="replace",
    )
    names = imports(sys.platform, listing)
    print(f"{binary}: {', '.join(names) or 'static, no dynamic imports'}", flush=True)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("Supply a native CLI or Rust engine binary")
    for item in sys.argv[1:]:
        check(item)
