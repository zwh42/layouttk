"""Generate three side-coupled rings, connected access paths and a pin manifest."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from layouttk import Layer, Layout
from layouttk import photonics as pic


def build() -> tuple[Layout, dict]:
    """Build a synthetic teaching layout. All lengths are DBU on a 1 nm grid."""
    layout = Layout("RINGS", dbu_nm=1)
    top = layout.add_cell("RING_SWEEP")
    marks = pic.Recognition(Layer(1, 10), Layer(68), pin_length=100, margin=500)
    strip = pic.CrossSection("strip", Layer(1), 450)
    wide = pic.CrossSection("wide", Layer(1), 900)
    transition = pic.taper(layout, "TAPER", wide, strip, 10_000, recognition=marks)
    lead = pic.straight(layout, "LEAD", strip, 5_000, recognition=marks)
    turn = pic.bend(layout, "TURN", strip, 5_000, recognition=marks)

    instances = []
    for row, gap in enumerate((150, 200, 250)):
        ring = pic.ring_bus(
            layout, f"RING_{gap}", strip, 5_000, gap, length=20_000, recognition=marks
        )
        origin = (0, row * 16_000)
        layout.add_text(top.name, Layer(10), (0, origin[1] + 3000), f"GAP_{gap}")
        incoming = transition.place(top, origin)
        access = lead.connect(top, incoming["opt2"])
        resonator = ring.connect(top, access["opt2"])
        rising = turn.connect(top, resonator["opt2"])
        outgoing = turn.connect(top, rising["opt2"], reflect_x=True)
        terminal = transition.connect(top, outgoing["opt2"], port="opt2")
        for device, pins in (
            (transition, incoming),
            (lead, access),
            (ring, resonator),
            (turn, rising),
            (turn, outgoing),
            (transition, terminal),
        ):
            instances.append(
                {
                    "gap": gap,
                    "cell": device.cell.name,
                    "ports": [
                        {
                            "name": p.name,
                            "center": p.center,
                            "angle_deg": p.angle_deg,
                            "section": p.section.name,
                            "layer": p.section.layer,
                            "width": p.section.width,
                        }
                        for p in pins.values()
                    ],
                }
            )
    return layout, {
        "schema_version": 1,
        "top": top.name,
        "dbu_nm": layout.dbu_nm,
        "pin_layer": marks.pin,
        "device_layer": marks.device,
        "instances": instances,
    }


def generate(output: Path) -> None:
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"choose a new output directory: {output}")
    layout, manifest = build()
    output.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=output.parent) as temporary:
        stage = Path(temporary) / "rings"
        stage.mkdir()
        for extension in ("gds", "oas"):
            layout.write(stage / f"ring-sweep.{extension}")
        (stage / "pins.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
        stage.rename(output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    output = parser.parse_args().directory
    try:
        generate(output)
    except (ValueError, OSError, OverflowError) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")
    print(json.dumps({"manifest": str(output / "pins.json")}))


if __name__ == "__main__":
    main()
