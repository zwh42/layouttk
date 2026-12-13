"""Generate three side-coupled rings, connected access paths and a pin manifest."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from layouttk import Layer, Layout
from layouttk import photonics as pic


def build(*, audit: bool = False) -> tuple[Layout, dict]:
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
    terminals = {}
    external = []
    expected = []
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
        for role, device, pins in (
            ("input", transition, incoming),
            ("lead", lead, access),
            ("ring", ring, resonator),
            ("rise", turn, rising),
            ("exit", turn, outgoing),
            ("output", transition, terminal),
        ):
            key = f"g{gap}.{role}"
            if audit:
                terminals.update({f"{key}.{name}": pin for name, pin in pins.items()})
            instances.append(
                {
                    **({"id": key} if audit else {}),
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
        if audit:
            external.extend((f"g{gap}.input.opt1", f"g{gap}.output.opt1"))
            # The output taper is reversed. Its narrow opt2 faces the exit bend.
            for a, b in (
                ("input.opt2", "lead.opt1"),
                ("lead.opt2", "ring.opt1"),
                ("ring.opt2", "rise.opt1"),
                ("rise.opt2", "exit.opt1"),
                ("exit.opt2", "output.opt2"),
            ):
                expected.append((f"g{gap}.{a}", f"g{gap}.{b}"))
    manifest = {
        "schema_version": 1,
        "top": top.name,
        "dbu_nm": layout.dbu_nm,
        "pin_layer": marks.pin,
        "device_layer": marks.device,
        "instances": instances,
    }
    if audit:
        report = pic.audit_connections(terminals, external=external, expected=expected)
        if not report["ok"]:
            raise ValueError(f"terminal audit failed: {report['issues']}")
        manifest["connectivity"] = report
    return layout, manifest


def generate(output: Path, *, audit: bool = False) -> None:
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"choose a new output directory: {output}")
    layout, manifest = build(audit=audit)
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
    parser.add_argument(
        "--audit",
        action="store_true",
        help="Check all 15 connections and six external ports (development build)",
    )
    args = parser.parse_args()
    output = args.directory
    try:
        generate(output, audit=args.audit)
    except (ValueError, OSError, OverflowError) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")
    print(json.dumps({"manifest": str(output / "pins.json")}))


if __name__ == "__main__":
    main()
