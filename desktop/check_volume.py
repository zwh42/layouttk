"""Check a local or mounted output directory with the release desktop engine.

Only a fresh temporary subdirectory is used and removed. The test never
mounts, partitions or formats storage. Run under a regular user account.
"""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

SAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/public_layouts/sky130-inv.gds"


def exercise(process, out, sample):
    def request(op, ok=True, **fields):
        args = dict(id=1, op=op, **fields)
        process.stdin.write(json.dumps(args) + "\n")
        process.stdin.flush()
        reply = json.loads(process.stdout.readline())
        if reply["id"] != 1 or reply["ok"] is not ok:
            raise RuntimeError(reply)
        return reply.get("report", {})

    cell = request("open", path=str(sample))["top_cells"][0]
    saved = out / "Review copy.GDS.GZ"
    request("export_copy", path=str(saved))
    data = saved.read_bytes()
    request("export_copy", path=str(saved), ok=False)
    if not data.startswith(b"\x1f\x8b") or saved.read_bytes() != data:
        raise RuntimeError("Compressed layout or no-overwrite check failed")
    comparison = request("compare", cell=cell, path=str(saved))
    if not comparison["geometry_equal"] or not comparison["stored_equal"]:
        raise RuntimeError("Reopened layout differs")
    visible = [[65, 20]]
    svg, lyp = out / "active layer.svg", out / "active.lyp"
    args = dict(cell=cell, window=[0, 0, 3000, 3000], layers=visible, path=str(svg))
    summary = request("export_svg", **args)
    request("export_svg", ok=False, **args)
    if not any(e.get("id") == "layer-65-20" for e in ET.parse(svg).iter()):
        raise RuntimeError("Missing layer in SVG")
    request("export_layers", path=str(lyp), layers=visible)
    request("layer_view", path=str(lyp))
    if set(out.iterdir()) != {svg, lyp, saved}:
        raise RuntimeError("Unexpected files after export")
    return dict(cell=cell, sha256=hashlib.sha256(data).hexdigest(),
                no_overwrite=True, stored_equal=True, geometry_equal=True,
                svg_paths=summary["paths"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", type=Path)
    parser.add_argument("--sample", type=Path, default=SAMPLE, help="Path to the SKY130 inverter fixture")
    parser.add_argument("--directory", type=Path, help="Existing writable folder on the target volume")
    args = parser.parse_args()
    with TemporaryDirectory(dir=args.directory, prefix="layouttk-test-") as folder:
        with subprocess.Popen([str(args.engine.resolve())], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, text=True, encoding="utf-8") as child:
            try:
                result = exercise(child, Path(folder).resolve(), args.sample.resolve())
            finally:
                child.stdin.close()
            if child.wait(timeout=15):
                raise RuntimeError("Engine returned a nonzero status")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
