"""Run the standalone Linux CLI in a minimal old-kernel x86-64 guest."""

import argparse
import gzip
import hashlib
import io
import stat
import subprocess
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen


DEBIAN = "https://archive.debian.org/debian/"
KERNEL = (
    "dists/wheezy/main/installer-amd64/current/images/netboot/debian-installer/amd64/linux",
    "02a2bfa08a4d80e793e78c96b8a4076fa58da430d0c309b83e7f9837d4e096eb",
)
BUSYBOX = (
    "pool/main/b/busybox/busybox-static_1.20.0-7_amd64.deb",
    "444b40eb42384b413160615c023a2536c6002c853db1159ac1c8c44a7eb584f1",
)
CPU = (
    "qemu64-v1,pni=off,ssse3=off,sse4.1=off,sse4.2=off,popcnt=off,cx16=off,"
    "lahf-lm=off,avx=off,avx2=off,fma=off,bmi1=off,bmi2=off"
)
INIT = b"""#!/bin/sh
set -eu
export PATH=/bin
mount -t proc proc /proc
printf 'Kernel: '
uname -r
flags=$(grep -m 1 '^flags' /proc/cpuinfo)
printf '%s\\n' "$flags"
for flag in pni ssse3 sse4_1 sse4_2 popcnt cx16 lahf_lm avx avx2 fma bmi1 bmi2; do
    case " $flags " in
        *" $flag "*) echo "Unexpected CPU feature: $flag"; exit 1 ;;
    esac
done
/layouttk --version
/layouttk create /mask.json /source.gds
/layouttk extract /source.gds /selected.oas --top TOP --layer 7/0
/layouttk verify /source.gds /selected.oas --layer 7/0 > /verification.json
grep -F '"geometry_equal": true' /verification.json
/layouttk clip /selected.oas /clip.gds --top TOP --layer 7/0 --window=2,0,5,10 > /clip.json
grep -F '"polygons": 1' /clip.json
/layouttk inventory /clip.gds --top WIN_1 > /inventory.json
grep -F '"stored_shapes": 1' /inventory.json
if /layouttk convert --help | grep -F -- '--expand-repetitions'; then
    /layouttk convert /selected.oas /copy.gds.gz --expand-repetitions 16 --format json
    /layouttk view svg /copy.gds.gz /clip.svg --cell TOP --layer 7/0 --window=2,0,5,10 --format json
    grep -F 'viewBox="0 0 3 10"' /clip.svg
    grep -F 'id="layer-7-0"' /clip.svg
fi
if /layouttk --help | grep -F '  describe '; then
    /layouttk describe --json > /commands.json
    grep -F '"name": "geometry"' /commands.json
    /layouttk boolean /selected.oas /clip.gds /boolean.gds --op difference --left-top TOP --right-top WIN_1 --left-layer 7/0 --right-layer 7/0 --output-layer 7/0
    /layouttk query bounds /boolean.gds --cell TOP > /bounds.json
    grep -F '"status": "ok"' /bounds.json
    /layouttk raster png /boolean.gds /preview.png --cell TOP --layer 7/0 --window=0,0,10,10
    test -s /preview.png
fi
if /layouttk --help | grep -F '  guide '; then
    /layouttk create --help > /create-help.txt
    grep -F 'dbu_nm' /create-help.txt
    /layouttk guide --lang zh-CN > /cli-guide.md
    grep -F 'layouttk describe --json query bounds' /cli-guide.md
    /layouttk describe --json geometry offset > /method.json
    grep -F '"name": "offset"' /method.json
fi
echo LAYOUTTK_BASELINE_OK
poweroff -f
"""
MASK = b"""{"version":1,"name":"BASELINE","dbu_nm":1,"cells":[
{"name":"TOP","elements":[
{"kind":"rectangle","layer":[7,0],"corner1":[0,0],"corner2":[10,10]},
{"kind":"rectangle","layer":[7,1],"corner1":[2,2],"corner2":[5,5]}
]}]}"""


def fetch(fixture, directory):
    relative, expected = fixture
    path = directory / Path(relative).name
    request = Request(DEBIAN + relative, headers={"User-Agent": "layouttk Linux baseline smoke test"})
    with urlopen(request, timeout=45) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != expected:
        raise SystemExit(f"Unexpected SHA-256 for Debian fixture {relative}")
    path.write_bytes(data)
    return path


def unpack_busybox(package):
    members = subprocess.check_output(["ar", "t", str(package)], text=True).splitlines()
    (payload,) = [name for name in members if name.startswith("data.tar")]
    data = subprocess.check_output(["ar", "p", str(package), payload])
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as archive:
        return archive.extractfile("./bin/busybox").read()


def write_initramfs(output, executable, busybox):
    # Linux initramfs expects the newc cpio format. Include device nodes without root.
    entries = [
        ("bin", stat.S_IFDIR | 0o755, b"", 0, 0),
        ("dev", stat.S_IFDIR | 0o755, b"", 0, 0),
        ("proc", stat.S_IFDIR | 0o755, b"", 0, 0),
        ("dev/console", stat.S_IFCHR | 0o600, b"", 5, 1),
        ("dev/null", stat.S_IFCHR | 0o666, b"", 1, 3),
        ("dev/urandom", stat.S_IFCHR | 0o666, b"", 1, 9),
        ("bin/busybox", stat.S_IFREG | 0o755, busybox, 0, 0),
        ("init", stat.S_IFREG | 0o755, INIT, 0, 0),
        ("layouttk", stat.S_IFREG | 0o755, executable.read_bytes(), 0, 0),
        ("mask.json", stat.S_IFREG | 0o644, MASK, 0, 0),
    ]
    entries.extend(
        (f"bin/{command}", stat.S_IFLNK | 0o777, b"busybox", 0, 0)
        for command in ("sh", "mount", "uname", "grep", "poweroff")
    )
    entries.append(("TRAILER!!!", 0, b"", 0, 0))

    cpio = bytearray()
    for inode, (name, mode, data, major, minor) in enumerate(entries, 1):
        path = name.encode("ascii") + b"\0"
        fields = (inode, mode, 0, 0, 1, 0, len(data), 0, 0, major, minor, len(path), 0)
        cpio += b"070701" + "".join(f"{value:08x}" for value in fields).encode("ascii") + path
        cpio += b"\0" * (-len(cpio) % 4)
        cpio += data + b"\0" * (-len(data) % 4)
    output.write_bytes(gzip.compress(cpio, mtime=0))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    args = parser.parse_args()
    if not args.binary.is_file():
        parser.error(f"Missing Linux executable: {args.binary}")

    with TemporaryDirectory() as tmp:
        directory = Path(tmp)
        kernel = fetch(KERNEL, directory)
        initrd = directory / "initramfs.cpio.gz"
        write_initramfs(initrd, args.binary, unpack_busybox(fetch(BUSYBOX, directory)))
        result = subprocess.run(
            [
                "qemu-system-x86_64", "-accel", "tcg", "-cpu", CPU, "-smp", "1",
                "-m", "256", "-display", "none", "-serial", "stdio", "-monitor", "none",
                "-nic", "none", "-no-reboot", "-kernel", str(kernel), "-initrd", str(initrd),
                "-append", "console=ttyS0 rdinit=/init panic=1 quiet",
            ],
            capture_output=True, text=True, timeout=120, check=False,
        )
    print(result.stdout, end="")
    print(result.stderr, end="")
    if result.returncode or "LAYOUTTK_BASELINE_OK" not in result.stdout:
        raise SystemExit("The standalone CLI did not pass the Linux baseline smoke test")


if __name__ == "__main__":
    main()
