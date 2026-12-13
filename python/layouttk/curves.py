"""Versioned Bézier control nets and conservative DBU chord approximations."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass


def _mix(a, b, t):
    return (a[0] * (1 - t) + b[0] * t, a[1] * (1 - t) + b[1] * t)


def _split(control, t=0.5):
    left, right = [], []
    while control:
        left.append(control[0])
        right.append(control[-1])
        control = [_mix(p, q, t) for p, q in zip(control, control[1:])]
    return tuple(left), tuple(reversed(right))


def _derivative(control):
    n = len(control) - 1
    return tuple(
        ((b[0] - a[0]) * n, (b[1] - a[1]) * n) for a, b in zip(control, control[1:])
    )


@dataclass(frozen=True)
class CurveMask:
    """Continuous connected chain of linear, quadratic or cubic Bézier segments in DBU."""

    segments: tuple
    dbu_nm: float = 1.0

    def __post_init__(self):
        segments = tuple(tuple(tuple(p) for p in span) for span in self.segments)
        if not segments or not math.isfinite(self.dbu_nm) or self.dbu_nm <= 0:
            raise ValueError("nonempty curve and positive DBU required")
        for i, span in enumerate(segments):
            if not 2 <= len(span) <= 4 or any(
                len(p) != 2 or any(not math.isfinite(n) or abs(n) >= 2**45 for n in p)
                for p in span
            ):
                raise ValueError("invalid Bézier control points")
            if i and segments[i - 1][-1] != span[0]:
                raise ValueError("disconnected curve segments")
        object.__setattr__(self, "segments", segments)

    @classmethod
    def spline(cls, control, *, dbu_nm=1.0):
        """Uniform non-clamped cubic B-spline converted to Bézier spans."""
        p = list(control)

        def joint(a, b, c):
            return tuple((x + 4 * y + z) / 6 for x, y, z in zip(a, b, c))

        return cls(
            tuple(
                (joint(a, b, c), _mix(b, c, 1 / 3), _mix(b, c, 2 / 3), joint(b, c, d))
                for a, b, c, d in zip(p, p[1:], p[2:], p[3:])
            ),
            dbu_nm,
        )

    def curvature(self, segment, t):
        """Signed inverse DBU at parameter t. A stationary point has no tangent."""
        if not 0 <= t <= 1:
            raise ValueError("expected 0 <= t <= 1")
        first = _derivative(self.segments[segment])
        dx, dy = _split(first, t)[0][-1]
        if not dx and not dy:
            raise ValueError("undefined tangent")
        if len(first) == 1:
            return 0.0
        x, y = _split(_derivative(first), t)[0][-1]
        return (dx * y - dy * x) / math.hypot(dx, dy) ** 3

    def dumps(self):
        return json.dumps(
            dict(version=1, dbu_nm=self.dbu_nm, segments=self.segments), allow_nan=False
        )

    @classmethod
    def loads(cls, data):
        document = json.loads(data)
        if document.pop("version", None) != 1:
            raise ValueError("unsupported control net version")
        return cls(**document)

    def sample(self, *, tolerance=1.0, max_segment=None, limit=100_000):
        """Bound pointwise deviation by comparing the controls to the rounded chord."""
        if (
            not math.isfinite(tolerance)
            or tolerance <= 0
            or (
                max_segment is not None
                and (not math.isfinite(max_segment) or max_segment <= 0)
            )
        ):
            raise ValueError("positive finite tolerance and segment length required")
        stack = [(span, 0) for span in reversed(self.segments)]
        points = []
        error = 0.0
        iterations = 0
        while stack:
            span, depth = stack.pop()
            iterations += 1
            if iterations > 2 * limit or depth > 48:
                raise ValueError("curve budget exceeded or DBU tolerance unattainable")
            a, b = (tuple(map(round, p)) for p in (span[0], span[-1]))
            # A straight chord elevated to the same degree has equally spaced controls.
            bound = max(
                math.dist(p, _mix(a, b, i / (len(span) - 1)))
                for i, p in enumerate(span)
            )
            if bound > tolerance or (
                max_segment is not None and math.dist(a, b) > max_segment
            ):
                left, right = _split(span)
                stack.extend(((right, depth + 1), (left, depth + 1)))
                continue
            error = max(error, bound)
            if not points:
                points.append(a)
            if points[-1] != b:
                points.append(b)
            if len(points) > limit:
                raise ValueError("curve point budget exceeded")
        return points, error

    def add_polygon(self, cell, layer, **options):
        if self.segments[0][0] != self.segments[-1][-1]:
            raise ValueError("closed control net required")
        if not math.isclose(cell.layout.dbu_nm, self.dbu_nm, rel_tol=1e-12):
            raise ValueError("curve grid mismatch")
        points, error = self.sample(**options)
        if len(set(points)) < 3:
            raise ValueError("curve collapsed on the target grid")
        cell.add_polygon(points[:-1], layer=layer)
        return dict(vertices=len(points) - 1, bound_dbu=error)
