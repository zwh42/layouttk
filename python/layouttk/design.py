"""Explicit PCell libraries and obstacle-aware Manhattan routing in integer DBU."""

from __future__ import annotations

import hashlib
import inspect
import json
import math
from heapq import heappop, heappush

from . import hierarchy
from ._native import Layout
from .analysis import _box
from .photonics import Component, Port


class Library:
    """Cache parametrized definitions in one layout. Treat generated cells as immutable."""

    def __init__(self, layout: Layout):
        self.layout = layout
        self._cache = {}
        self._names = set()

    def manifest(self):
        return [
            json.loads(key) | {"cell": value.cell.name}
            for key, value in self._cache.items()
        ]

    def component(self, *, revision="1"):
        """Decorate a function accepting a new Cell followed by JSON parameters."""

        def register(draw):
            name = draw.__name__
            if name in self._names:
                raise ValueError("duplicate component factory name")
            signature = inspect.signature(draw)
            self._names.add(name)

            def build(*args, **kwargs):
                bound = signature.bind(None, *args, **kwargs)
                bound.apply_defaults()
                params = dict(list(bound.arguments.items())[1:])
                key = json.dumps(
                    dict(
                        factory=name,
                        revision=revision,
                        parameters=params,
                        dbu_nm=self.layout.dbu_nm,
                    ),
                    sort_keys=True,
                    allow_nan=False,
                )
                if key in self._cache:
                    return self._cache[key]
                digest = hashlib.sha256(key.encode()).hexdigest()[:20]
                cell_name = "PC_" + digest
                temp = Layout(dbu_meters=self.layout.dbu_meters)
                cell = temp.add_cell(cell_name)
                ports = draw(cell, *args, **kwargs)
                component = Component(cell, {} if ports is None else ports)
                hierarchy.import_cells(self.layout, temp, [cell_name])
                result = Component(self.layout.cell(cell_name), component.ports)
                self._cache[key] = result
                return result

            return build

        return register


def manhattan(
    start,
    end,
    *,
    width,
    obstacles=(),
    clearance=0,
    bend_cost=0,
    limit=100_000,
    start_direction=None,
    end_direction=None,
):
    """Shortest rectilinear route plus a cost per bend. Obstacles are closed rectangles."""
    if (
        any(type(v) is not int or v < 0 for v in (width, clearance, bend_cost))
        or width == 0
    ):
        raise ValueError(
            "positive width and nonnegative integer clearance and bend cost required"
        )
    start, end = tuple(start), tuple(end)
    if (
        start == end
        or len(start) != 2
        or len(end) != 2
        or any(type(v) is not int for v in (*start, *end))
    ):
        raise ValueError("two distinct integer points required")
    margin = (width + 1) // 2 + clearance
    blocked = []
    xs, ys = {start[0], end[0]}, {start[1], end[1]}
    # Extra tracks let facing ports escape even without nearby obstacles.
    if start_direction is not None or end_direction is not None:
        for x, y in (start, end):
            xs.update((x - margin - 1, x + margin + 1))
            ys.update((y - margin - 1, y + margin + 1))
        xs.add((start[0] + end[0]) // 2)
        ys.add((start[1] + end[1]) // 2)
    for window in obstacles:
        x, y, u, v = _box(window)
        x, y, u, v = x - margin, y - margin, u + margin, v + margin
        blocked.append((x, y, u, v))
        xs.update((x - 1, u + 1))
        ys.update((y - 1, v + 1))
    if len(xs) * len(ys) > limit or len(blocked) > 1000:
        raise ValueError("routing grid budget exceeded")
    xs, ys = sorted(xs), sorted(ys)
    initial = (xs.index(start[0]), ys.index(start[1]), -1)
    queue = [(0, initial)]
    costs, parents = {initial: 0}, {}
    directions = ((1, 0), (0, 1), (-1, 0), (0, -1))
    while queue:
        cost, state = heappop(queue)
        if costs[state] != cost:
            continue
        i, j, prev = state
        p = xs[i], ys[j]
        if p == end:
            if end_direction is not None and prev != end_direction:
                continue
            path = [p]
            while state in parents:
                state = parents[state]
                i, j, _ = state
                p = xs[i], ys[j]
                if len(path) > 1 and (path[-2][0] == p[0] or path[-2][1] == p[1]):
                    path.pop()
                path.append(p)
            return path[::-1]
        for direction, (di, dj) in enumerate(directions):
            if (
                prev == -1
                and start_direction is not None
                and direction != start_direction
            ):
                continue
            if prev >= 0 and (prev + 2) % 4 == direction:
                continue
            a, b = i + di, j + dj
            if not (0 <= a < len(xs) and 0 <= b < len(ys)):
                continue
            x, u = sorted((xs[i], xs[a]))
            y, v = sorted((ys[j], ys[b]))
            if any(
                x <= r and u >= left and y <= t and v >= bottom
                for left, bottom, r, t in blocked
            ):
                continue
            new = (
                cost + u - x + v - y + (bend_cost if prev not in (-1, direction) else 0)
            )
            node = a, b, direction
            if (xs[a], ys[b]) == start:
                continue
            if new < costs.get(node, math.inf):
                costs[node] = new
                parents[node] = state
                heappush(queue, (new, node))
    raise ValueError("no route on the visibility grid")


def connect(cell, left: Port, right: Port, **options):
    """Insert a flush-ended orthogonal PATH between compatible cardinal terminals."""
    if left.section != right.section or any(
        not math.isclose(p.dbu_nm, cell.layout.dbu_nm, rel_tol=1e-12)
        or p.angle_deg % 90
        for p in (left, right)
    ):
        raise ValueError("matching sections, DBU and cardinal ports required")
    points = manhattan(
        left.center,
        right.center,
        width=left.section.width,
        start_direction=int(left.angle_deg // 90) % 4,
        end_direction=(int(right.angle_deg // 90) + 2) % 4,
        **options,
    )
    cell.layout.add_path(cell.name, left.section.layer, points, left.section.width)
    return points
