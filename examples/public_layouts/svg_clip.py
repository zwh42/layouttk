"""Reproduce a 55 x 30 um photonic review window without a display.

Source: SiEPIC openEBL 2024-10, Lukas Chrostowski (MIT).
Keep tests/fixtures/public_layouts/licenses/SiEPIC-MIT.txt with distributed results.
"""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from layouttk import Layout, SvgClipIndex, write_layer_view, write_svg_clip

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "public_layouts"
SOURCE = FIXTURES / "openebl-mzi.oas"
CELL = "EBeam_LukasChrostowski_MZI"
LAYERS = [[1, 0], [1, 10], [1, 99]]
WINDOW = [[53000, 121000], [108000, 151000]]


def check_clients(args, style, expected, report):
    """Optional byte comparison against layouttk, layouttk-flow and the native viewer worker."""
    with TemporaryDirectory() as temp:
        output = Path(temp).resolve() / "check.svg"
        box = WINDOW[0] + WINDOW[1]
        if args.cli:
            subprocess.run([args.cli, "view", "svg", SOURCE, output, "--cell", CELL,
                            "--window=" + ",".join(map(str, box)), "--lyp", style], check=True)
            assert output.read_bytes() == expected
            output.unlink()
        if args.flow:
            job = dict(version=1, input=str(SOURCE), output=str(output), cell=CELL,
                       sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
                       operations=[dict(op="svg", window=WINDOW, lyp=str(style),
                                        lyp_sha256=report["lyp_sha256"])])
            for action in ("plan", "run"):
                reply = subprocess.run([args.flow, action, "-"], input=json.dumps(job), text=True,
                                       check=True, stdout=subprocess.PIPE)
                assert json.loads(reply.stdout)["report"]["results"] == [report]
                assert output.exists() == (action == "run")
            assert output.read_bytes() == expected
            output.unlink()
        if args.engine:
            jobs = [
                dict(id=1, op="open", path=str(SOURCE)),
                dict(id=2, op="layer_view", path=str(style)),
                dict(id=3, op="export_svg", path=str(output), window=box, cell=CELL,
                     layers=LAYERS, labels=True, transparent=False),
            ]
            reply = subprocess.run([args.engine], input="".join(json.dumps(j) + "\n" for j in jobs),
                                   text=True, check=True, stdout=subprocess.PIPE)
            rows = [json.loads(line) for line in reply.stdout.splitlines()]
            assert len(rows) == 3 and all(row["ok"] for row in rows)
            assert rows[-1]["report"] | {"lyp_sha256": report["lyp_sha256"]} == report
            assert output.read_bytes() == expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory for the drawing and layer view")
    parser.add_argument("--cli", help="Optional path to the layouttk CLI")
    parser.add_argument("--flow", help="Optional path to layouttk-flow")
    parser.add_argument("--engine", help="Optional path to layouttk-engine")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True)
    layout = Layout.read(SOURCE)
    style = output / "ports.lyp"
    write_layer_view(layout, style, layers=LAYERS)
    options = dict(cell=CELL, window=WINDOW, lyp=style)
    index = SvgClipIndex(layout)
    plan = write_svg_clip(index, None, **options)
    drawing = output / "splitter.svg"
    report = write_svg_clip(index, drawing, **options, lyp_sha256=plan["lyp_sha256"])
    assert report == plan
    assert report["paths"] == 32 and report["labels"] == 8 and report["layers"] == LAYERS
    svg = ET.parse(drawing)
    assert svg.getroot().get("viewBox") == "0 0 55000 30000"
    assert {g.get("id") for g in svg.findall("{http://www.w3.org/2000/svg}g")} == {
        f"layer-{n}-{d}" for n, d in LAYERS
    }
    data = drawing.read_bytes()
    check_clients(args, style, data, report)
    shutil.copyfile(FIXTURES / "licenses/SiEPIC-MIT.txt", output / "SiEPIC-MIT.txt")
    report["input_sha256"] = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    report["svg_sha256"] = hashlib.sha256(data).hexdigest()
    summary = json.dumps(report, indent=2) + "\n"
    (output / "review.json").write_text(summary, encoding="utf-8")
    print(summary, end="")


if __name__ == "__main__":
    main()
