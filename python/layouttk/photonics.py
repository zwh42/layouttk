"""Optical component cells and port-to-port placements on the layout's DBU grid.

The pin path points out of the component. Section IDs come from the caller's
process map, never from guessing a process from a numeric layer or a width.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from math import isclose, isfinite, remainder
from operator import index
from types import MappingProxyType
from typing import Literal, TypedDict

from . import _native, hierarchy, shapes
from ._native import Layout
from .cell import Cell
from .metadata import Layer
from .region import Point, Region

__all__ = [
    "Component",
    "ConnectionIssue",
    "ConnectionReport",
    "CrossSection",
    "Port",
    "Recognition",
    "audit_connections",
    "bend",
    "check_connection",
    "read_ports",
    "ring_bus",
    "straight",
    "taper",
]


def _positive(value: int, field_name: str) -> int:
    value = index(value)
    if value <= 0:
        raise ValueError(f"{field_name} must be positive in integer DBU")
    return value


def _even(value: int, field_name: str) -> None:
    if _positive(value, field_name) % 2:
        raise ValueError(f"{field_name} must be even for centered integer DBU features")


@dataclass(frozen=True, slots=True)
class CrossSection:
    """A process-specific ID, core layer and full width in DBU."""

    name: str
    layer: Layer
    width: int

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("cross-section ID must be nonempty")
        _even(self.width, "width")


@dataclass(frozen=True, slots=True)
class Recognition:
    """PinRec and DevRec layers, marker length and lateral margin in DBU."""

    pin: Layer
    device: Layer
    pin_length: int = 100
    margin: int = 0

    def __post_init__(self) -> None:
        if self.pin == self.device:
            raise ValueError("PinRec and DevRec layers must differ")
        _even(self.pin_length, "pin_length")
        if index(self.margin) < 0:
            raise ValueError("margin must be nonnegative")


@dataclass(frozen=True, slots=True)
class Port:
    """An outward optical terminal. Angles run counterclockwise from +X."""

    name: str
    center: Point
    angle_deg: float
    section: CrossSection
    dbu_nm: float
    # A rotated mask facet can snap differently at each end, even if the two
    # center points coincide. Preserve the actual pair when placing a cell.
    _facet: tuple[Point, Point] | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not self.name.strip() or not isfinite(self.angle_deg):
            raise ValueError("a port needs a name and a finite angle")
        if not isfinite(self.dbu_nm) or self.dbu_nm <= 0:
            raise ValueError("dbu_nm must be finite and positive")
        x, y = self.center
        index(x)
        index(y)

    def _placed(self, origin: Point, angle_deg: float, reflect_x: bool) -> Port:
        half = self.section.width // 2
        ends = _native.transform_points(
            [(0, -half), (0, half)], translation=self.center, angle_deg=self.angle_deg
        )
        if angle_deg % 90 == 0:
            center, a, b = _native.transform_points(
                [self.center, *ends],
                translation=origin,
                angle_deg=angle_deg,
                reflect_x=reflect_x,
            )
        else:
            # A reference snaps after translation, unlike transform_points
            # which rounds the local offset first. At a half-grid tie they
            # can differ by one DBU. Project the entire facet as a single
            # path using the hierarchy kernel, without touching the parent.
            frame = Layout(dbu_nm=self.dbu_nm)
            facet = frame.add_cell("FACET")
            frame.add_path(facet.name, (0, 0), [ends[0], self.center, ends[1]], 1)
            hierarchy.transform_elements(
                frame,
                facet.name,
                [0],
                origin=origin,
                angle_deg=angle_deg,
                reflect_x=reflect_x,
            )
            a, center, b = facet.elements()[0]["points"]
        heading = angle_deg + (-self.angle_deg if reflect_x else self.angle_deg)
        return Port(self.name, center, heading % 360, self.section, self.dbu_nm, (a, b))


def check_connection(left: Port, right: Port) -> None:
    """Raise ValueError if two terminals in the same parent frame cannot mate."""
    pair = f"{left.name} ↔ {right.name}"
    if not isclose(left.dbu_nm, right.dbu_nm, rel_tol=1e-12):
        raise ValueError(f"{pair}: incompatible DBU")
    if left.section != right.section:
        raise ValueError(f"{pair}: cross-section ID, layer or width mismatch")
    if left.center != right.center:
        raise ValueError(
            f"{pair}: disconnected centers {left.center} and {right.center}"
        )
    if abs(remainder(left.angle_deg - right.angle_deg - 180, 360)) > 1e-9:
        raise ValueError(f"{pair}: ports must face opposite directions")
    if left._facet and right._facet and set(left._facet) != set(right._facet):
        raise ValueError(f"{pair}: terminal edges differ after grid snapping")


_IssueCode = Literal[
    "missing_port",
    "open",
    "multiple",
    "external_connected",
    "incompatible",
    "missing_pair",
    "unexpected_pair",
]


class ConnectionIssue(TypedDict):
    """A circuit diagnostic with instance-qualified terminal IDs."""

    code: _IssueCode
    ports: list[str]
    message: str


class ConnectionReport(TypedDict):
    """JSON-ready result with observed compatible pairs and declared boundaries."""

    ok: bool
    connections: list[list[str]]
    external: list[str]
    issues: list[ConnectionIssue]


def audit_connections(
    ports: Mapping[str, Port],
    *,
    external: Iterable[str] = (),
    expected: Iterable[tuple[str, str]] | None = None,
) -> ConnectionReport:
    """Audit placed terminals in one parent frame on a common DBU grid.

    Use stable keys such as "input.opt2". Each external terminal must stand
    alone. Other terminals must pair at exactly the same integer center and
    pass check_connection. If supplied, expected specifies the complete set
    of intended internal pairs, independent of direction and input order.

    Results describe the supplied snapshots. Re-read edited devices before
    auditing. This check cannot infer connectivity inside a component.
    """

    def identifier(name: str) -> str:
        if not isinstance(name, str) or not name.strip():
            raise ValueError("terminal IDs must be nonempty strings")
        return name

    if not ports:
        raise ValueError("expected at least one placed terminal")
    if isinstance(external, str) or isinstance(expected, str):
        raise ValueError("provide a collection of external IDs or expected pairs")
    boundary: set[str] = set()
    for name in external:
        if identifier(name) in boundary:
            raise ValueError(f"duplicate external terminal {name!r}")
        boundary.add(name)
    declared = boundary.copy()
    intended: set[tuple[str, str]] = set()
    if expected is not None:
        for pair in expected:
            if not isinstance(pair, (tuple, list)) or len(pair) != 2:
                raise ValueError("expected a pair of terminal IDs")
            for name in pair:
                if identifier(name) in declared:
                    raise ValueError(f"terminal {name!r} declared more than once")
                declared.add(name)
            intended.add((min(pair), max(pair)))

    # Reject inconsistent grids even for isolated external terminals.
    groups: dict[Point, list[str]] = defaultdict(list)
    grids = []
    for name in sorted(identifier(key) for key in ports):
        port = ports[name]
        if not isinstance(port, Port):
            raise TypeError(f"expected a Port for {name!r}")
        grids.append(port.dbu_nm)
        x, y = port.center
        groups[x, y].append(name)
    if not isclose(min(grids), max(grids), rel_tol=1e-12):
        raise ValueError("placed terminals must use the same DBU")

    issues: list[ConnectionIssue] = []

    def issue(code: _IssueCode, ids: list[str], message: str) -> None:
        issues.append({"code": code, "ports": ids, "message": message})

    for name in sorted(declared.difference(ports)):
        issue("missing_port", [name], "Declared terminal is absent")
    connected: set[tuple[str, str]] = set()
    for center, names in groups.items():
        if len(names) == 1:
            if names[0] not in boundary:
                issue("open", names, f"No peer at {center}")
            continue
        if boundary.intersection(names):
            issue(
                "external_connected", names, f"External terminal shares center {center}"
            )
        if len(names) > 2:
            issue("multiple", names, f"Ambiguous connection at {center}")
            continue
        left, right = names
        try:
            check_connection(ports[left], ports[right])
        except ValueError as error:
            issue("incompatible", names, str(error))
        else:
            connected.add((left, right))
    if expected is not None:
        for pair in sorted(intended - connected):
            issue("missing_pair", list(pair), "Expected connection is absent")
        for pair in sorted(connected - intended):
            issue(
                "unexpected_pair",
                list(pair),
                "Connection is absent from the expected pairs",
            )
    return {
        "ok": not issues,
        "connections": [list(pair) for pair in sorted(connected)],
        "external": sorted(boundary),
        "issues": issues,
    }


@dataclass(frozen=True, slots=True)
class Component:
    """One definition and its local ports. Placements return parent-frame snapshots."""

    cell: Cell
    ports: Mapping[str, Port]

    def __post_init__(self) -> None:
        for label, terminal in self.ports.items():
            if terminal.name != label or not isclose(
                terminal.dbu_nm, self.cell.layout.dbu_nm, rel_tol=1e-12
            ):
                raise ValueError(f"{self.cell.name}.{label}: inconsistent name or DBU")
        object.__setattr__(self, "ports", MappingProxyType(dict(self.ports)))

    def place(
        self,
        parent: Cell,
        origin: Point = (0, 0),
        *,
        angle_deg: float = 0,
        reflect_x: bool = False,
    ) -> dict[str, Port]:
        """Insert one reference and return its transformed terminals."""
        if parent.name == self.cell.name or parent.name in hierarchy.dependencies(
            self.cell.layout, self.cell.name
        ):
            raise ValueError(f"placing {self.cell.name} would create a reference cycle")
        placed = {
            n: p._placed(origin, angle_deg, reflect_x) for n, p in self.ports.items()
        }
        parent.add_reference(
            self.cell, origin, angle_deg=angle_deg, reflect_x=reflect_x
        )
        return placed

    def connect(
        self,
        parent: Cell,
        target: Port,
        *,
        port: str = "opt1",
        reflect_x: bool = False,
    ) -> dict[str, Port]:
        """Align the chosen local port to target. Check the seam before insertion."""
        anchor = self.ports[port]
        heading = -anchor.angle_deg if reflect_x else anchor.angle_deg
        angle = (target.angle_deg + 180 - heading) % 360
        x, y = anchor._placed((0, 0), angle, reflect_x).center
        origin = (target.center[0] - x, target.center[1] - y)
        check_connection(target, anchor._placed(origin, angle, reflect_x))
        return self.place(parent, origin, angle_deg=angle, reflect_x=reflect_x)


def _component(
    layout: Layout,
    name: str,
    core: Region,
    source: CrossSection,
    output: CrossSection,
    end: Point,
    recognition: Recognition,
    *,
    turn: bool = False,
) -> Component:
    if source.layer != output.layer:
        raise ValueError("a taper must stay on one core layer")
    if source.layer in (recognition.pin, recognition.device):
        raise ValueError("core, PinRec and DevRec must be distinct layers")
    # Build in isolation so failed geometry, metadata or name checks never
    # leave a partial component in the caller's layout.
    stage = Layout(dbu_meters=layout.dbu_meters)
    cell = stage.add_cell(name)
    cell.add_region(core, layer=source.layer)
    bounds = core.bounds
    if bounds is None:
        raise ValueError("empty component")
    (x0, y0), (x1, y1) = bounds
    margin = recognition.margin
    if turn:
        x1 += margin
    else:
        y1 += margin
    cell.add_region(Region.box((x0, y0 - margin), (x1, y1)), layer=recognition.device)
    h = recognition.pin_length // 2
    x, y = end
    dx, dy = (0, h) if turn else (h, 0)
    for label, section, center, delta in (
        ("opt1", source, (0, 0), (-h, 0)),
        ("opt2", output, (x, y), (dx, dy)),
    ):
        cx, cy = center
        sx, sy = delta
        stage.add_path(
            name,
            recognition.pin,
            [(cx - sx, cy - sy), (cx + sx, cy + sy)],
            section.width,
        )
        stage.add_text(name, recognition.pin, center, label)
    ports = read_ports(cell, recognition, {"opt1": source, "opt2": output})
    hierarchy.import_cells(layout, stage, [name])
    return Component(layout.cell(name), ports)


def straight(
    layout: Layout,
    name: str,
    section: CrossSection,
    length: int,
    *,
    recognition: Recognition,
) -> Component:
    """Build a horizontal bus from (0, 0) to (length, 0)."""
    if index(length) <= recognition.pin_length:
        raise ValueError("length must exceed pin_length")
    half = section.width // 2
    core = Region.box((0, -half), (length, half))
    return _component(layout, name, core, section, section, (length, 0), recognition)


def taper(
    layout: Layout,
    name: str,
    source: CrossSection,
    output: CrossSection,
    length: int,
    *,
    recognition: Recognition,
) -> Component:
    """Linear transition including a straight half-pin lead at each end."""
    if index(length) <= recognition.pin_length:
        raise ValueError("length must exceed pin_length")
    h = recognition.pin_length // 2
    a, b = source.width // 2, output.width // 2
    core = Region(
        [
            [
                (0, -a),
                (h, -a),
                (length - h, -b),
                (length, -b),
                (length, b),
                (length - h, b),
                (h, a),
                (0, a),
            ]
        ]
    )
    return _component(layout, name, core, source, output, (length, 0), recognition)


def bend(
    layout: Layout,
    name: str,
    section: CrossSection,
    radius: int,
    *,
    recognition: Recognition,
    tolerance: float = 0.25,
) -> Component:
    """A left quarter turn with straight pin leads. Reflect for a right turn."""
    half = section.width // 2
    if index(radius) <= half:
        raise ValueError("bend radius must exceed half the width")
    lead = recognition.pin_length // 2
    arc = shapes.arc(
        (lead, radius),
        radius,
        width=section.width,
        start_deg=-90,
        sweep_deg=90,
        tolerance=tolerance,
    )
    end = radius + lead
    core = arc | Region.box((0, -half), (lead, half))
    core |= Region.box((end - half, radius), (end + half, end))
    return _component(
        layout, name, core, section, section, (end, end), recognition, turn=True
    )


def ring_bus(
    layout: Layout,
    name: str,
    section: CrossSection,
    radius: int,
    gap: int,
    *,
    length: int,
    recognition: Recognition,
    tolerance: float = 0.25,
) -> Component:
    """One straight bus with a side-coupled ring above it. Gap is edge-to-edge."""
    half = section.width // 2
    if index(radius) <= half:
        raise ValueError("ring radius must exceed half the width")
    gap = _positive(gap, "gap")
    if index(length) < 2 * (radius + half) + recognition.pin_length:
        raise ValueError("length must fit the ring and pin leads")
    center = (length // 2, radius + section.width + gap)
    # The native full ellipse samples all four cardinal extrema, so the
    # finished gap at the bottom of the ring is exact on this DBU grid.
    outer = _native.ellipse(center, radius + half, radius + half, tolerance=tolerance)
    inner = _native.ellipse(center, radius - half, radius - half, tolerance=tolerance)
    ring = Region([outer, inner[::-1]])
    core = Region.box((0, -half), (length, half)) | ring
    return _component(layout, name, core, section, section, (length, 0), recognition)


def _pin_interior(start: Point, center: Point, half: int) -> Region:
    x, y = start
    cx, cy = center
    if cx != x:
        return Region.box((x, y - half), (cx, cy + half))
    return Region.box((x - half, y), (cx + half, cy))


def read_ports(
    cell: Cell, recognition: Recognition, sections: Mapping[str, CrossSection]
) -> dict[str, Port]:
    """Validate local axis-aligned PinRec paths, labels and core terminal geometry.

    Supply a section for every expected label. A section's name is a process
    assertion supplied by the caller, not encoded in these recognition layers.
    """
    if not sections:
        raise ValueError("expected a nonempty port-to-section mapping")
    labels: dict[Point, str] = {}
    paths = []
    # OASIS may store identically directed pins as one repeated PATH.
    # Expand local repetitions under the hierarchy budget, leaving references intact.
    for record in hierarchy.placed_elements(cell.layout, cell.name, depth=0):
        if record.get("layer") != recognition.pin:
            continue
        if record["kind"] == "text":
            center = record["origin"]
            if center in labels:
                raise ValueError(f"{cell.name}: duplicate PinRec label at {center}")
            labels[center] = record["text"]
        elif record["kind"] == "path":
            paths.append(record)
        else:
            raise ValueError(f"{cell.name}: expected only PinRec paths and labels")
    missing = set(sections).difference(labels.values())
    if missing:
        raise ValueError(f"{cell.name}: missing PinRec label {min(missing)}")
    device = cell.region(recognition.device, depth=0)
    cores: dict[Layer, Region] = {}
    ports: dict[str, Port] = {}
    for path in paths:
        if len(path["points"]) != 2:
            raise ValueError(f"{cell.name}: expected two points per pin")
        (x, y), (x2, y2) = path["points"]
        dx, dy = x2 - x, y2 - y
        length = recognition.pin_length
        directions = {
            (length, 0): 0,
            (0, length): 90,
            (-length, 0): 180,
            (0, -length): 270,
        }
        if (dx, dy) not in directions:
            raise ValueError(f"{cell.name}: wrong pin length or non-cardinal pin path")
        center = ((x + x2) // 2, (y + y2) // 2)
        label = labels.pop(center, None)
        if label is None or label not in sections or label in ports:
            raise ValueError(f"{cell.name}: unmatched or duplicate pin at {center}")
        section = sections[label]
        error = f"{cell.name}.{label}"
        if section.layer in (recognition.pin, recognition.device):
            raise ValueError(f"{error}: invalid core layer")
        if section.width != path["width"]:
            raise ValueError(f"{error}: pin width mismatch")
        if (
            not device.contains((x, y), include_boundary=False)
            or device.contains((x2, y2))
            or not device.contains(center)
            or device.contains(center, include_boundary=False)
        ):
            raise ValueError(f"{error}: pin midpoint must face out across DevRec")
        if section.layer not in cores:
            cores[section.layer] = cell.region(section.layer, depth=0)
        half = section.width // 2
        # Probe one DBU beyond both edges to catch an unexpectedly wide
        # terminal as well as a gap or a missing core layer.
        probe = _pin_interior((x, y), center, half + 1)
        if (cores[section.layer] & probe) != _pin_interior((x, y), center, half):
            raise ValueError(f"{error}: missing core or wrong terminal width")
        ports[label] = Port(
            label, center, directions[dx, dy], section, cell.layout.dbu_nm
        )
    if labels:
        raise ValueError(f"{cell.name}: missing path for {next(iter(labels.values()))}")
    return ports
