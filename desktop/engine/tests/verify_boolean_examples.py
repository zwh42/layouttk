"""Check one or more extracted examples/booleans directories without layouttk."""

import argparse
import hashlib
import json
import math
from pathlib import Path

import klayout.db as kdb

A, B, OUT = (1, 0), (2, 0), (3, 0)
INPUTS = [
    {"layer": list(A), "points": [[0, 0], [4000, 3000]]},
    {"layer": list(B), "points": [[2000, 1000], [6000, 4000]]},
]
AREAS = {"union": 20, "intersection": 4, "difference": 8, "xor": 16}
METADATA = {
    "top": "TOP",
    "dbu_nm": 1.0,
    "inputs": INPUTS,
    "result_layer": list(OUT),
    "expected_area_um2": AREAS,
}
MAGIC = {"gds": b"\x00\x06\x00\x02", "oas": b"%SEMI-OASIS\r\n"}
FILES = sorted(f"{name}.{ext}" for name in ["inputs", *AREAS] for ext in MAGIC)


def require(condition, why):
    if not condition:
        raise ValueError(why)


def expected_layers():
    # Construct the fixture independently of the engine, package and its manifest.
    a = kdb.Region(kdb.Box(0, 0, 4000, 3000))
    b = kdb.Region(kdb.Box(2000, 1000, 6000, 4000))
    inputs = {A: a, B: b}
    ops = {"union": a | b, "intersection": a & b, "difference": a - b, "xor": a ^ b}
    expected = {"inputs": inputs}
    for name, result in ops.items():
        require(
            result.area() == AREAS[name] * 1_000_000,
            f"{name}: incorrect reference area",
        )
        expected[name] = {**inputs, OUT: result}
    return expected


def read_layers(path):
    layout = kdb.Layout()
    layout.read(str(path))
    require(
        math.isclose(layout.dbu, 0.001, abs_tol=1e-14, rel_tol=0),
        f"{path}: expected 1 nm DBU",
    )
    require(
        layout.cells() == 1 and layout.top_cell().name == "TOP",
        f"{path}: expected only TOP",
    )
    top = layout.top_cell()
    require(not any(True for _ in top.each_inst()), f"{path}: unexpected instances")
    regions = {}
    for index in layout.layer_indices():
        info = layout.get_info(index)
        tag = info.layer, info.datatype
        require(tag not in regions, f"{path}: duplicate layer {tag}")
        region = kdb.Region()
        raw_area = 0
        for shape in top.shapes(index).each():
            require(
                shape.is_box() or shape.is_polygon(),
                f"{path}: unexpected shape {shape}",
            )
            region.insert(shape.polygon)
            raw_area += shape.area()
        require(
            raw_area == region.merged().area(), f"{path}: overlapping records on {tag}"
        )
        regions[tag] = region
    return regions


def compare(actual, expected, context):
    require(
        actual.keys() == expected.keys(),
        f"{context}: layers {list(actual)} != {list(expected)}",
    )
    for tag, wanted in expected.items():
        found = actual[tag]
        delta = found ^ wanted
        require(
            found.area() == wanted.area() and delta.is_empty(),
            f"{context}: layer {tag}, area {found.area()} vs {wanted.area()}, XOR {delta.area()} DBU²",
        )


def verify(folder, expected):
    metadata = json.loads((folder / "manifest.json").read_text(encoding="utf8"))
    require(isinstance(metadata, dict), f"{folder}: invalid manifest")
    digests = metadata.pop("sha256", None)
    require(metadata == METADATA, f"{folder}: incorrect manifest metadata")
    require(
        isinstance(digests, dict) and sorted(digests) == FILES,
        f"{folder}: wrong manifest files",
    )
    require(
        {p.name for p in folder.iterdir()} == {*FILES, "manifest.json"},
        f"{folder}: expected manifest and exactly ten layout files",
    )
    layers = {}
    for name in FILES:
        path = folder / name
        data = path.read_bytes()
        require(
            hashlib.sha256(data).hexdigest() == digests[name],
            f"{path}: SHA-256 mismatch",
        )
        require(data.startswith(MAGIC[path.suffix[1:]]), f"{path}: wrong file format")
        layers[name] = read_layers(path)
        compare(layers[name], expected[path.stem], path)
    for operation in expected:
        compare(
            layers[f"{operation}.gds"],
            layers[f"{operation}.oas"],
            f"{folder}/{operation}: GDSII vs OASIS",
        )
    print(
        f"PASS {folder}: manifest and 10 digests, 28 layer areas and XORs, 5 GDSII/OASIS pairs"
    )
    return digests, layers


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directories", nargs="+", type=Path)
    args = parser.parse_args()
    folders = [p.resolve(strict=True) for p in args.directories]
    require(len(set(folders)) == len(folders), "Specify distinct delivery directories")
    expected = expected_layers()
    baseline_hashes, baseline_layers = verify(folders[0], expected)
    for folder in folders[1:]:
        digests, layers = verify(folder, expected)
        for name in FILES:
            compare(
                layers[name],
                baseline_layers[name],
                f"{folder / name} vs {folders[0] / name}",
            )
        differences = [name for name in FILES if digests[name] != baseline_hashes[name]]
        require(
            not differences,
            f"{folder} vs {folders[0]}: geometry matches but bytes differ in {differences}",
        )
    if len(folders) > 1:
        print(
            f"PASS {len(folders)} deliveries: identical geometry and SHA-256 across all 10 files"
        )
    print("Areas in µm²: inputs 12 each, union 20, intersection 4, A − B 8, XOR 16")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError) as error:
        raise SystemExit(f"FAIL {error}") from error
