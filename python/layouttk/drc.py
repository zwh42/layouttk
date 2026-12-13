"""Declarative geometric checks in DBU using optional KLayout edge operations."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

from .spatial import pair

SINGLE = {"width", "space", "notch", "area", "hole_area", "grid"}
DOUBLE = {"enclosure", "separation", "overlap"}


def validate(rules):
    if not isinstance(rules, list) or not 1 <= len(rules) <= 100:
        raise ValueError("supply 1 to 100 rules")
    for rule in rules:
        if not isinstance(rule, dict):
            raise ValueError("expected a rule object")
        op = rule.get("op")
        if op not in SINGLE | DOUBLE:
            raise ValueError(f"unknown rule {op!r}")
        fields = {"op", "layer", "minimum"}
        if op in DOUBLE:
            fields.add("other")
        if set(rule) != fields:
            raise ValueError(f"{op} requires {sorted(fields)}")
        pair(rule["layer"])
        if op in DOUBLE:
            pair(rule["other"])
        if type(rule["minimum"]) is not int or not 0 < rule["minimum"] < 2**31:
            raise ValueError("minimum must be a positive 31-bit integer in DBU or DBU²")


def _violations(op, a, b, minimum):
    if op in ("area", "hole_area"):
        polygons = a.holes() if op == "hole_area" else a
        for poly in polygons.each():
            if poly.area2() < 2 * minimum:
                yield poly.bbox(), None
        return
    if op == "enclosure":
        # Edge distance alone cannot detect a via wholly outside its conductor.
        for poly in (b - a).each():
            yield poly.bbox(), None
        checks = a.enclosing_check(b, minimum)
    elif op == "grid":
        checks = a.grid_check(minimum, minimum)
    elif op in DOUBLE:
        checks = getattr(a, op + "_check")(b, minimum)
    else:
        checks = getattr(a, op + "_check")(minimum)
    for hit in checks.each():
        edges = [[[e.p1.x, e.p1.y], [e.p2.x, e.p2.y]] for e in (hit.first, hit.second)]
        yield hit.bbox(), edges


def run(layout, cell, rules, *, limit=100_000, max_results=100):
    """Check merged placed material. Empty layers have no intrinsic width violation."""
    validate(rules)
    if type(max_results) is not int or not 0 <= max_results <= 1000:
        raise ValueError("max_results must be in 0..1000")
    try:
        import klayout.db as db
    except ImportError as exc:
        raise RuntimeError("install layouttk[drc] to run geometric rules") from exc

    cache, markers, counts = {}, [], []
    layout._check_outline_budget(cell, 1_000_000)
    target = layout.cell(cell)
    remaining = 1_000_000

    def region(tag):
        nonlocal remaining
        tag = pair(tag)
        if tag not in cache:
            material = target.region(tag, limit=limit)
            if material.bounds and any(
                abs(n) >= 2**30 for p in material.bounds for n in p
            ):
                raise ValueError("DRC coordinates must be within ±2^30 DBU")
            merged = db.Region()
            for ring in material.polygons():
                remaining -= len(ring)
                if remaining < 0:
                    raise ValueError("DRC vertex limit exceeded")
                merged.insert(db.Polygon([db.Point(*p) for p in ring]))
            cache[tag] = merged.merged()
        return cache[tag]

    for i, rule in enumerate(rules):
        a = region(rule["layer"])
        b = region(rule["other"]) if "other" in rule else None
        count = 0
        for box, edges in _violations(rule["op"], a, b, rule["minimum"]):
            count += 1
            if len(markers) < max_results:
                markers.append(
                    dict(
                        rule=i,
                        bounds=[box.left, box.bottom, box.right, box.top],
                        edges=edges,
                    )
                )
        counts.append(count)
    return dict(
        cell=cell,
        dbu_nm=layout.dbu_nm,
        rules=rules,
        counts=counts,
        passes=not any(counts),
        truncated=sum(counts) > len(markers),
        markers=markers,
    )


def write_markers(report, path):
    """Write sampled markers by rule, in physical micrometres, atomically."""
    import klayout.db as db
    import klayout.rdb as rdb

    path = Path(path)
    if path.suffix.lower() != ".lyrdb":
        raise ValueError("expected a .lyrdb target")
    database = rdb.ReportDatabase("layouttk rules")
    database.top_cell_name = report["cell"]
    root = database.create_cell(report["cell"])
    categories = [
        database.create_category(f"{i} {rule['op']} {rule['layer']}")
        for i, rule in enumerate(report["rules"])
    ]
    markers = report["markers"]
    database.description = f"Showing {len(markers)} of {sum(report['counts'])} findings"
    scale = report["dbu_nm"] / 1000
    for row in markers:
        item = database.create_item(root.rdb_id(), categories[row["rule"]].rdb_id())
        if row["edges"]:
            for p, q in row["edges"]:
                item.add_value(db.DEdge(*(v * scale for v in p + q)))
        else:
            item.add_value(db.DBox(*(v * scale for v in row["bounds"])))
    with TemporaryDirectory(dir=path.parent) as folder:
        tmp = Path(folder) / "report.lyrdb"
        database.save(str(tmp))
        tmp.replace(path)
    return len(markers)
