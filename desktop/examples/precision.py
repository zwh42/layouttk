"""Generate the native hierarchy, snap and placed rule exercises via layouttk-engine."""

import argparse
import hashlib
import json
import math
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

ENGINE = Path(__file__).resolve().parents[1] / "engine" / "target" / "release"
BINARY = "layouttk-engine.exe" if os.name == "nt" else "layouttk-engine"
CHILD = "LTK_RING_1"
RING = {"radius": 5000, "width": 500, "gap": 200, "length": 16000}
BANK = [(x, y) for y in (0, 16000) for x in (0, 20000, 40000)]
PATH = [(-15000, -5700), (-11000, -5700)]
SNAP = (-10000, -5700)
DRC = {
    "layer": [10, 0],
    "grid": 0,
    "min_width": 0,
    "min_space": 100,
    "min_area": 200000,
}
ISSUES = {"area": 160000, "space": 60}

README = """# Precision editing · 精细编辑

Open either .gds or .oas. Work in TOP. All coordinates are absolute DBU
(1 nm each). Save copies under new names. These are synthetic training layouts.
They carry no process qualification or optical performance claims.

任选 .gds 或 .oas，在 TOP 中操作。下列坐标均为绝对 DBU，每个 DBU 为 1 nm。
修改后请另存新文件。练习版图未经工艺或光学性能验证。

## ring_bank · 六个微环共用一个定义

Select the lower-left bus at (0, -5700) on 1/0. Six individual references share
LTK_RING_1. Edit the selected ring parameters, keeping the center at (0, 0).
Set radius to 4800 and gap to 400. Leave width 500 and length 16000 unchanged.
The bus stays connected and the other five rings keep radius 5000 and gap 200.
Undo to restore the shared definition.

在 1/0 层的 (0, -5700) 处选择左下方的总线波导。六个独立引用共用 LTK_RING_1。
编辑所选微环的参数，环心保持 (0, 0)，将半径改为 4800、间隙改为 400。
宽度保持 500、长度保持 16000。总线仍然连通，其余五个环的半径和间隙仍为
5000 和 200。撤销后恢复共享。

## alignment · 端点吸附与层级检查

1. Zoom in on the left feed. Select the 500-wide path at (-13000, -5700) on 1/0.
   Drag its right endpoint from (-11000, -5700) to the adjacent rectangle's
   left-edge midpoint (-10000, -5700). Release on the midpoint snap.
2. Run placed DRC on 10/0 with minimum area 200000 DBU² and minimum spacing
   100 DBU. Set grid and minimum width to 0. The small square at X = 8060
   has area 160000 DBU² and sits 60 DBU from the bus in the child cell.
   All six shapes count for area. The four curved quadrants skip spacing.
   These advisory checks do not replace foundry signoff.

1. 放大左侧引线，在 1/0 层的 (-13000, -5700) 处选择宽度为 500 的路径。
   将右端点从 (-11000, -5700) 拖到相邻矩形左边的中点 (-10000, -5700)，
   出现中点吸附提示后松开。
2. 对 10/0 层运行层级 DRC，最小面积设为 200000 DBU²，最小间距设为 100 DBU，
   网格和最小宽度设为 0。左边界位于 X = 8060 的小方块面积为 160000 DBU²，
   它与子单元中总线的间距为 60 DBU。六个图形均检查面积，四段曲线跳过间距
   检查。这些提示不能替代晶圆厂签核。
"""


def draw(points, *, layer=1, kind="polygon", **options):
    return {
        "op": "draw",
        "cell": "TOP",
        "layer": [layer, 0],
        "kind": kind,
        "points": points,
        **options,
    }


def arc(radius, angles):
    for degree in angles:
        theta = math.radians(degree)
        yield round(radius * math.cos(theta)), round(radius * math.sin(theta))


def grating(x, y, dx, dy):
    """A flared taper and ten concentric teeth facing the given cardinal axis."""
    angles = range(-24, 25, 2)

    def project(points):
        return [(x + dx * u - dy * v, y + dy * u + dx * v) for u, v in points]

    yield draw(project([(0, -250), *arc(6000, angles), (0, 250)]))
    for i in range(10):
        r = 6400 + 640 * i
        yield draw(project([*arc(r, angles), *arc(r + 300, reversed(angles))]), layer=2)


def ring_bank():
    yield {
        "op": "ring_pcell",
        "cell": "TOP",
        "center": BANK[0],
        "parameters": {"layer": [1, 0], **RING},
    }
    for x, y in BANK[1:]:
        yield {
            "op": "place",
            "cell": "TOP",
            "target": CHILD,
            "origin": (x, y),
            "angle": 0,
            "mirror": y != 0,
        }
    for y in (-5700, 21700):
        for x in (8000, 28000):
            yield draw([(x, y - 250), (x + 4000, y + 250)], kind="rectangle")
        yield from grating(-8000, y, -1, 0)
        yield from grating(48000, y, 1, 0)


def alignment():
    yield {
        "op": "ring_pcell",
        "cell": "TOP",
        "center": (0, 0),
        "parameters": {"layer": DRC["layer"], **RING},
    }
    yield draw(PATH, kind="path", width=500)
    yield draw([(-10000, -5950), (-8000, -5450)], kind="rectangle")
    yield draw([(8060, -5900), (8460, -5500)], layer=10, kind="rectangle")
    yield draw([(8460, -5950), (15000, -5450)], kind="rectangle")
    angles = range(-90, 1, 2)
    bend = [*arc(2750, angles), *arc(3250, reversed(angles))]
    for side in (-1, 1):
        yield draw([(side * (15000 + x), y - 2700) for x, y in bend])
        yield from grating(side * 18000, -2700, 0, 1)


def generate(engine, stage):
    requests = []
    for name, shapes in (("ring_bank", ring_bank()), ("alignment", alignment())):
        requests.append({"op": "new", "cell": "TOP", "dbu_nm": 1.0})
        requests.extend(shapes)
        files = [str(stage / f"{name}.{ext}") for ext in ("gds", "oas")]
        for path in files:
            requests.append({"op": "save_as", "path": path})
        for path in files:
            requests.append({"op": "open", "path": path})
            if name == "ring_bank":
                for i in range(len(BANK)):
                    requests.append({"op": "instance", "cell": "TOP", "element": i})
            else:
                requests.append({"op": "drc", "cell": "TOP", **DRC})
    run = subprocess.run(
        [engine.resolve()],
        input="".join(
            json.dumps({"id": i, **cmd}) + "\n" for i, cmd in enumerate(requests)
        ),
        stdout=subprocess.PIPE,
        encoding="utf-8",
        check=True,
        timeout=30,
    )
    for i, (cmd, line) in enumerate(
        zip(requests, run.stdout.splitlines(), strict=True)
    ):
        result = json.loads(line)
        if result.get("id") != i or not result.get("ok"):
            raise ValueError(f"{cmd['op']} failed: {result}")
        report = result["report"]
        if cmd["op"] == "instance" and (
            report["target"] != CHILD
            or report["array"]
            or report["pcell"] != {"layer": [1, 0], **RING}
        ):
            raise ValueError(
                f"Expected individual references to a shared ring: {report}"
            )
        if cmd["op"] == "drc":
            actual = sorted((i["rule"], i["actual"]) for i in report["issues"])
            if report["truncated"] or actual != sorted(ISSUES.items()):
                raise ValueError(f"Unexpected placed DRC results: {report}")


def create(engine: Path, output: Path) -> None:
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Choose a new directory: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp).resolve()
        generate(engine, stage)
        manifest = {
            "top": "TOP",
            "dbu_nm": 1.0,
            "child": CHILD,
            "ring": RING,
            "ring_bank": {"layer": [1, 0], "centers": BANK, "mirror_row_y": 16000},
            "alignment": {
                "path": PATH,
                "snap_midpoint": SNAP,
                "drc": DRC,
                "expected_actual": ISSUES,
            },
            "sha256": {
                p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(stage.iterdir())
            },
        }
        (stage / "manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
        (stage / "README.md").write_text(README, encoding="utf-8", newline="\n")
        output.mkdir()
        for source in stage.iterdir():
            source.chmod(0o644)
            source.rename(output / source.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New precision example directory")
    parser.add_argument("--engine", type=Path, default=ENGINE / BINARY)
    args = parser.parse_args()
    create(args.engine, args.output)
