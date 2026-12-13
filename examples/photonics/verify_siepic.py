"""Optional independent check for the demonstration files created by ring_sweep.py."""

import argparse
import json
from collections import Counter
from pathlib import Path

import pya
import SiEPIC  # noqa: F401 -- registers Cell.find_pins on KLayout objects


def verify(directory: Path) -> None:
    data = json.loads((directory / "pins.json").read_text(encoding="utf-8"))
    expected = Counter(
        (pin["name"], *pin["center"], pin["angle_deg"], pin["width"])
        for device in data["instances"]
        for pin in device["ports"]
    )
    for ext in ("gds", "oas"):
        path = directory / f"ring-sweep.{ext}"
        layout = pya.Layout()
        layout.read(str(path))
        layout.TECHNOLOGY = {
            "PinRec": pya.LayerInfo(*data["pin_layer"]),
            "DevRec": pya.LayerInfo(*data["device_layer"]),
            "PinRecM": pya.LayerInfo(1, 11),
            "FbrTgt": pya.LayerInfo(81, 0),
        }
        top = layout.top_cell()
        if top.name != data["top"] or abs(layout.dbu * 1000 - data["dbu_nm"]) > 1e-9:
            raise ValueError(f"{path} has a different top or DBU")
        pins, errors = top.find_pins()
        actual = Counter(
            (p.pin_name, p.center.x, p.center.y, p.rotation % 360, p.path.width)
            for p in pins
        )
        if errors or actual != expected:
            raise ValueError(
                f"{path} errors {errors}, missing {expected - actual}, extra {actual - expected}"
            )
        print(f"{path} matched {len(pins)} placed pins")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    verify(parser.parse_args().directory)
