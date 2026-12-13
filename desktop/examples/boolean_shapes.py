"""Create the desktop Boolean exercise with the same commands as the native apps."""

import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

ENGINE = Path(__file__).resolve().parents[1] / "engine" / "target" / "release"
BINARY = "layouttk-engine.exe" if os.name == "nt" else "layouttk-engine"
AREAS = {"union": 20, "intersection": 4, "difference": 8, "xor": 16}
RECTANGLES = [
    {"layer": [1, 0], "points": [[0, 0], [4000, 3000]]},
    {"layer": [2, 0], "points": [[2000, 1000], [6000, 4000]]},
]


def create(engine: Path, output: Path) -> None:
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Choose a new directory: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp).resolve()
        commands = [{"op": "new", "cell": "TOP", "dbu_nm": 1.0}]
        for rectangle in RECTANGLES:
            commands.append(dict(op="draw", cell="TOP", kind="rectangle", **rectangle))
        for name in ["inputs", *AREAS]:
            if name != "inputs":
                commands.append(
                    {
                        "op": "boolean",
                        "cell": "TOP",
                        "elements": [0, 1],
                        "operation": name,
                        "layer": [3, 0],
                        "keep_originals": True,
                    }
                )
            for suffix in ("gds", "oas"):
                commands.append(
                    {"op": "save_as", "path": str(stage / f"{name}.{suffix}")}
                )
            if name != "inputs":
                commands.append({"op": "undo"})

        requests = "".join(
            json.dumps(dict(id=i, **args)) + "\n" for i, args in enumerate(commands)
        )
        run = subprocess.run(
            [engine.resolve()],
            input=requests,
            stdout=subprocess.PIPE,
            encoding="utf-8",
            check=True,
            timeout=30,
        )
        for i, (args, line) in enumerate(
            zip(commands, run.stdout.splitlines(), strict=True)
        ):
            response = json.loads(line)
            if response.get("id") != i or not response.get("ok"):
                raise ValueError(f"{args['op']} failed: {response}")
        manifest = {
            "top": "TOP",
            "dbu_nm": 1.0,
            "inputs": RECTANGLES,
            "result_layer": [3, 0],
            "expected_area_um2": AREAS,
            "sha256": {
                p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(stage.iterdir())
            },
        }
        (stage / "manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
        # Reserve the name exclusively, even if a second run just finished.
        output.mkdir()
        for source in stage.iterdir():
            source.rename(output / source.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "output", type=Path, help="New directory for both file formats and the manifest"
    )
    parser.add_argument("--engine", type=Path, default=ENGINE / BINARY)
    args = parser.parse_args()
    create(args.engine, args.output)
