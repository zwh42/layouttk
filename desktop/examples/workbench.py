"""Build the native desktop workbench exercises using the packaged engine."""

import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

ENGINE = Path(__file__).resolve().parents[1] / "engine" / "target" / "release"
BINARY = "layouttk-engine.exe" if os.name == "nt" else "layouttk-engine"
RING = {
    "layer": [1, 0],
    "center": [0, 0],
    "radius": 5000,
    "width": 500,
    "gap": 200,
    "length": 16000,
}
ARRAY = {"columns": 3, "rows": 2, "dx": 20000, "dy": 16000}
FLIP = {"operation": "flip_y", "pivot": [20000, 16000]}
MASK = {"left": [1, 0], "right": [2, 0], "operation": "difference", "layer": [3, 0]}
RULES = {"layer": [10, 0], "grid": 10, "min_width": 100, "min_space": 100}
ISSUES = {"width": 80, "space": 60, "off_grid": 3}

README = """# Desktop workbench · 桌面练习

Choose GDSII (.gds) or OASIS (.oas). Both use TOP and 1 nm per DBU.
Coordinates are absolute DBU, with positive Y up. Save edits to a new file.
These are teaching examples. The local checks do not establish foundry compliance.

任选 GDSII（.gds）或 OASIS（.oas）文件。顶层为 TOP，每个 DBU 为 1 nm。
以下均为绝对 DBU 坐标，Y 轴向上。修改后请另存新文件。
这些版图仅供练习，局部检查无法替代晶圆厂签核。

## Rings · 微环阵列

1. Open rings. Layer 1/0 contains six devices. Each has four editable ring
   quadrants and a bus. Centers use X = 0, 20000, 40000 and Y = 0, 16000.
   The upper row is mirrored about Y = 16000. Both rows have a 200 DBU gap.
2. Marquee from (−8100, −6050) to (8100, 5350) to select the five lower-left
   shapes. Rotate 90°, then undo. Reselect and duplicate with 2 columns,
   1 row and X pitch −20000. The new ring center is (−20000, 0).

1. 打开 rings。1/0 层的六个器件各含四段可编辑的圆环和一条总线波导。
   环心 X 坐标为 0、20000、40000，Y 坐标为 0、16000。
   上排沿 Y = 16000 镜像，两排的耦合间隙均为 200 DBU。
2. 从 (−8100, −6050) 框选到 (8100, 5350)，选中左下器件的五个图形。
   旋转 90° 后撤销。重新框选，按 2 列、1 行、X 间距 −20000 复制。
   新环心位于 (−20000, 0)。

## Masks · 掩模与检查

1. Open masks and isolate 3/0 to see 1/0 minus 2/0. The six rectangles cover
   19.2 µm². Restore the layers and repeat the layer difference into unused 4/0.
2. Check 10/0 with grid 10, minimum width 100 and minimum spacing 100.
   Inspect the three markers along Y = −3000 to −1500. The left bar is 80 wide,
   the middle pair has a 60 gap, and the right bar starts at X = 7003, off by 3.

1. 打开 masks，单独显示 3/0 层。它是 1/0 减去 2/0 的结果，共六个矩形，
   总面积为 19.2 µm²。恢复图层显示，将同一图层差集写入空白的 4/0 层。
2. 检查 10/0 层，设置网格 10、最小宽度 100、最小间距 100。
   查看 Y 从 −3000 到 −1500 的三处标记。左侧条宽 80，中间两条间距 60，
   右侧条的左边界 X = 7003，偏离网格 3。
"""


def commands(stage):
    for name in ("rings", "masks"):
        yield {"op": "new", "cell": "TOP", "dbu_nm": 1.0}
        if name == "rings":
            yield dict(op="ring", cell="TOP", **RING)
            # Array positions include the original. Each device has five records.
            yield dict(op="duplicate", cell="TOP", elements=list(range(5)), **ARRAY)
            yield dict(op="transform", cell="TOP", elements=list(range(15, 30)), **FLIP)
        else:
            for layer, x0, y0, x1, y1 in (
                (MASK["left"], 0, 0, 9000, 1200),
                (MASK["left"], 0, 2400, 9000, 3600),
                (MASK["right"], 2000, -400, 2500, 4000),
                (MASK["right"], 6500, -400, 7000, 4000),
                (RULES["layer"], 0, -3000, 80, -1500),
                (RULES["layer"], 3000, -3000, 3800, -1500),
                (RULES["layer"], 3860, -3000, 4660, -1500),
                (RULES["layer"], 7003, -3000, 8000, -1500),
            ):
                yield {
                    "op": "draw",
                    "cell": "TOP",
                    "kind": "rectangle",
                    "layer": layer,
                    "points": [[x0, y0], [x1, y1]],
                }
            yield dict(op="layer_boolean", cell="TOP", **MASK)
        files = [str(stage / f"{name}.{ext}") for ext in ("gds", "oas")]
        for path in files:
            yield {"op": "save_as", "path": path}
        # Exercise the shipped files, including any format-specific reordering.
        for path in files:
            yield {"op": "open", "path": path}
            if name == "masks":
                yield dict(op="inspect_rules", cell="TOP", **RULES)
            else:
                yield {
                    "op": "frame",
                    "cell": "TOP",
                    "window": [-8100, -6050, 48100, 22050],
                    "dbu_per_pixel": 1,
                }


def generate(engine, stage):
    requests = [dict(id=i, **cmd) for i, cmd in enumerate(commands(stage))]
    run = subprocess.run(
        [engine.resolve()],
        input="".join(json.dumps(cmd) + "\n" for cmd in requests),
        stdout=subprocess.PIPE,
        encoding="utf-8",
        check=True,
        timeout=30,
    )
    for cmd, line in zip(requests, run.stdout.splitlines(), strict=True):
        response = json.loads(line)
        if response.get("id") != cmd["id"] or not response.get("ok"):
            raise ValueError(f"{cmd['op']} failed: {response}")
        report = response["report"]
        if cmd["op"] == "frame":
            items = report["items"]
            if (
                report["truncated"]
                or len(items) != 30
                or not all(i["editable"] for i in items)
            ):
                raise ValueError(
                    "Expected six independently editable five-shape devices"
                )
        if cmd["op"] == "inspect_rules":
            actual = sorted((i["rule"], i["actual"]) for i in report["issues"])
            if (
                report["truncated"]
                or report["checked"] != 4
                or report["skipped"]
                or actual != sorted(ISSUES.items())
            ):
                raise ValueError(f"Unexpected practice issues: {report}")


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
            "rings": {
                "ring": RING,
                "array": ARRAY,
                "top_row": FLIP,
                "records": 30,
                "expected_area_dbu2": 142241100,
            },
            "masks": {
                "layer_boolean": MASK,
                "expected_area_dbu2": 19200000,
                "inspect_rules": RULES,
                "expected_issue_actual_dbu": ISSUES,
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
            # The engine creates private temporary files. Samples ship in shared apps.
            source.chmod(0o644)
            source.rename(output / source.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New workbench example directory")
    parser.add_argument("--engine", type=Path, default=ENGINE / BINARY)
    args = parser.parse_args()
    create(args.engine, args.output)
