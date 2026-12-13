"""Generate a line/space matrix and optional comparison samples in a new directory."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from layouttk import Layout, hierarchy, patterns


def write_pair(layout: Layout, directory: Path, stem: str) -> None:
    for suffix in ("gds", "oas"):
        layout.write(directory / f"{stem}.{suffix}")


def generate(output: Path, *, variants: bool) -> None:
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"choose a new output directory: {output}")
    layout, manifest = patterns.line_space_matrix()
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temporary:
        stage = Path(temporary) / "matrix"
        stage.mkdir()
        write_pair(layout, stage, "original")
        if variants:
            # Each counterexample starts from the same unmodified design.
            cell = "W100_S150"
            text = Layout.read(stage / "original.oas")
            (label,) = hierarchy.labels(text, cell)
            hierarchy.remove_elements(text, cell, lambda item: item["kind"] == "text")
            text.add_text(cell, label["layer"], label["origin"], "CHANGED")
            write_pair(text, stage, "text")
            hierarchy.transform_elements(layout, cell, [2], origin=(1, 0))
            write_pair(layout, stage, "shift")
        (stage / "manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
        )
        stage.rename(output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory for the layout pair and manifest")
    parser.add_argument(
        "--variants", action="store_true", help="Also change one label or move one line"
    )
    args = parser.parse_args()
    try:
        generate(args.output, variants=args.variants)
    except (OSError, ValueError, OverflowError) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")
    print(json.dumps({"manifest": str(args.output / "manifest.json")}))


if __name__ == "__main__":
    main()
