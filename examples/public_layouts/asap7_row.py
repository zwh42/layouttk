"""Generate a four-instance OASIS row from the public ASAP7 inverter."""

import argparse
from pathlib import Path

from layouttk import Layer, Layout, hierarchy


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="decompressed ASAP7 GDSII library")
    parser.add_argument("output", type=Path, help="output .oas file")
    args = parser.parse_args()
    if args.output.suffix.lower() != ".oas":
        parser.error("output must end in .oas")

    inverter = "INVx1_ASAP7_75t_R"
    metal = Layer(10, 0)
    layout = Layout.read(args.input, top=inverter, layers=[metal])
    bounds = hierarchy.bounds(layout, inverter)
    if bounds is None:
        parser.error("the inverter has no geometry on layer 10/0")
    (xmin, _), (xmax, _) = bounds
    pitch = xmax - xmin + 80  # Leave 20 nm between neighbors on the 0.25 nm grid.

    row = layout.add_cell("INV_ROW")
    row.add_reference(inverter, columns=4, rows=1, column_step=(pitch, 0))
    layout.write(args.output)


if __name__ == "__main__":
    main()
