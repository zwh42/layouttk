"""Write one filled bounding rectangle per placed contour to a new OASIS layer."""

import argparse
import json
from pathlib import Path

from layouttk import Layer, Layout, hierarchy


def parse_layer(value):
    parts = value.split("/")
    if len(parts) == 2 and all(part.isascii() and part.isdecimal() for part in parts):
        return Layer(*(int(part) for part in parts))
    raise argparse.ArgumentTypeError("expected a layer/datatype pair, for example 1/0")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cell", required=True)
    parser.add_argument("--source-layer", type=parse_layer, required=True)
    parser.add_argument("--target-layer", type=parse_layer, required=True)
    args = parser.parse_args()
    if args.output.suffix.lower() != ".oas" or args.output.resolve() == args.input.resolve():
        parser.error("output must be a separate .oas file")

    layout = Layout.read(args.input)
    if args.target_layer in layout.layers:
        parser.error("target layer already exists in the input")
    cell = layout.cell(args.cell)
    contours = hierarchy.polygons(layout, cell.name, layer=args.source_layer)
    if not contours:
        parser.error("the source layer contains no geometry in the selected cell")

    for _, points in contours:
        xs, ys = zip(*points)
        x0, x1 = min(xs), max(xs)
        y0, y1 = min(ys), max(ys)
        cell.add_polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], layer=args.target_layer)

    layout.write(args.output)
    print(json.dumps({"file": str(args.output), "box_count": len(contours)}))


if __name__ == "__main__":
    main()
