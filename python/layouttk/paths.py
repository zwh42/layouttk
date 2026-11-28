"""Curve and multitrack construction in DBU. Angles are in radians.

Construction coordinates are continuous. Polygon emission snaps once to the
nearest DBU (halves away from zero). Tolerance controls curve sampling *before*
that snap. Paths can be added to a Layout with add_to(layout, cell).
"""

from bisect import bisect_left, bisect_right
from itertools import pairwise
from math import atan2, cos, dist, hypot, isfinite, pi, sin
from numbers import Real

from . import _native


def _point(v):
    if isinstance(v, complex):
        v = v.real, v.imag
    x, y = v
    result = float(x), float(y)
    if not all(isfinite(c) and abs(c) < 2**53 for c in result):
        raise ValueError("construction coordinates must be finite and below 2**53 DBU")
    return result


def _points(v):
    if isinstance(v, complex):
        return [_point(v)]
    seq = list(v)
    if len(seq) == 2 and all(isinstance(c, Real) for c in seq):
        return [_point(seq)]
    return [_point(p) for p in seq]


def _boundary_callback(function):
    if callable(function):
        return lambda *args: _points(function(*args))
    return None


def _plus(p, q):
    return p[0] + q[0], p[1] + q[1]


def _lerp(a, b, t):
    return a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])


def _angle(a, b):
    return atan2(b[1] - a[1], b[0] - a[0])


def _vector(v, n):
    if isinstance(v, Real):
        return [float(v)] * n
    result = list(v)
    if len(result) != n:
        raise ValueError(f"expected {n} values")
    return result


def _sample_function(fn, tolerance, divisions=8, budget=100_000):
    """Black-box sampler; seed intervals capture oscillations at a user-selected scale."""
    if not isinstance(divisions, int) or divisions < 1 or divisions > budget // 4:
        raise ValueError("invalid number of sampling intervals")
    count = 0
    cache = {}

    def evaluate(t):
        nonlocal count
        if t not in cache:
            count += 1
            if count > budget:
                raise ValueError("parametric sampling budget exceeded")
            value = tuple(float(c) for c in fn(t))
            if not all(isfinite(c) for c in value):
                raise ValueError("parametric function returned non-finite values")
            cache[t] = value
        return cache[t]

    result = [(0.0, evaluate(0.0))]
    stack = [
        (i / divisions, (i + 1) / divisions, 0) for i in reversed(range(divisions))
    ]
    while stack:
        a, b, depth = stack.pop()
        left, right = evaluate(a), evaluate(b)
        for u in (0.25, 0.5, 0.75):
            actual = evaluate(a + (b - a) * u)
            expected = [x + u * (y - x) for x, y in zip(left, right)]
            if dist(expected, actual) > tolerance:
                if depth >= 40:
                    raise ValueError("parametric curve exceeded numerical resolution")
                mid = (a + b) * 0.5
                stack.extend(((mid, b, depth + 1), (a, mid, depth + 1)))
                break
        else:
            result.append((b, right))
    return result


def _bezier_functions(hull):
    def evaluate(points, t):
        work = points
        while len(work) > 1:
            work = [_lerp(a, b, t) for a, b in pairwise(work)]
        return work[0]

    degree = len(hull) - 1
    differences = [
        ((b[0] - a[0]) * degree, (b[1] - a[1]) * degree) for a, b in pairwise(hull)
    ]
    return lambda t: evaluate(hull, t), lambda t: evaluate(differences, t)


class Curve:
    """Piecewise centerline with lines, elliptical arcs, Béziers and Hobby splines."""

    def __init__(self, xy, y=None, tolerance=0.25):
        if isinstance(xy, Real):
            xy = xy, 0 if y is None else y
        elif y is not None:
            raise TypeError("use tolerance= when supplying a coordinate pair")
        self.tolerance = float(tolerance)
        if not isfinite(self.tolerance) or self.tolerance <= 0:
            raise ValueError("tolerance must be positive and finite")
        self._points = [_point(xy)]
        self._control = None
        self._heading = 0.0

    @property
    def end(self):
        return self._points[-1]

    def points(self):
        """Return independent continuous-coordinate centerline samples."""
        return list(self._points)

    get_points = points

    def grid_points(self):
        return _native._path_grid(self._points)

    def _abs(self, xy, relative):
        pts = _points(xy)
        return [_plus(self.end, p) for p in pts] if relative else pts

    def _append(self, samples, *, control=None, heading=None, **profiles):
        if profiles:
            raise TypeError("width and offset profiles require a path builder")
        if not samples or samples[0][1] != self.end:
            raise ValueError("curve section does not start at the previous endpoint")
        self._points.extend(
            p for (_, p), (_, prev) in zip(samples[1:], samples) if p != prev
        )
        self._control = control
        if heading is not None:
            self._heading = heading
        elif len(self._points) > 1:
            self._heading = _angle(*self._points[-2:])
        return self

    def segment(self, xy, relative=False, **profiles):
        pts = _points(xy)
        vertices = [self.end]
        for p in pts:
            v = _plus(vertices[-1], p) if relative else p
            if v != vertices[-1]:
                vertices.append(v)
        if len(vertices) == 1:
            raise ValueError("segment needs a distinct endpoint")
        lengths = [0.0]
        for p, q in pairwise(vertices):
            lengths.append(lengths[-1] + dist(p, q))
        return self._append(
            [(s / lengths[-1], p) for s, p in zip(lengths, vertices)], **profiles
        )

    def horizontal(self, x, relative=False, **profiles):
        xs = [x] if isinstance(x, Real) else list(x)
        return Curve.segment(
            self,
            [(t, 0 if relative else self.end[1]) for t in xs],
            relative,
            **profiles,
        )

    def vertical(self, y, relative=False, **profiles):
        ys = [y] if isinstance(y, Real) else list(y)
        return Curve.segment(
            self,
            [(0 if relative else self.end[0], t) for t in ys],
            relative,
            **profiles,
        )

    def bezier(self, xy, relative=False, **profiles):
        pts = [self.end, *self._abs(xy, relative)]
        samples = _native._path_bezier(pts, self.tolerance)
        control = pts[-2]
        heading = next(
            (_angle(p, pts[-1]) for p in reversed(pts[:-1]) if p != pts[-1]),
            self._heading,
        )
        result = self._append(samples, control=control, heading=heading, **profiles)
        if isinstance(self, RobustPath):
            self._evaluators[-1], self._derivatives[-1] = _bezier_functions(pts)
        return result

    def _beziers(self, xy, degree, smooth, relative, profiles):
        pts = _points(xy)
        stride = degree - int(smooth)
        if not pts or len(pts) % stride:
            raise ValueError(f"expected groups of {stride} control points")
        if profiles and len(pts) > stride:
            raise ValueError("attach width/offset to each Bezier span separately")
        for i in range(0, len(pts), stride):
            group = self._abs(pts[i : i + stride], relative)
            if smooth:
                last = self._control or self.end
                group.insert(0, (2 * self.end[0] - last[0], 2 * self.end[1] - last[1]))
            Curve.bezier(self, group, **profiles)
        return self

    def cubic(self, xy, relative=False, **profiles):
        return self._beziers(xy, 3, False, relative, profiles)

    def quadratic(self, xy, relative=False, **profiles):
        return self._beziers(xy, 2, False, relative, profiles)

    def cubic_smooth(self, xy, relative=False, **profiles):
        return self._beziers(xy, 3, True, relative, profiles)

    def quadratic_smooth(self, xy, relative=False, **profiles):
        return self._beziers(xy, 2, True, relative, profiles)

    def arc(self, radius, initial_angle, final_angle, rotation=0, **profiles):
        radii = tuple(_vector(radius, 2))
        samples = _native._path_arc(
            self.end, radii, initial_angle, final_angle, rotation, self.tolerance
        )
        a = final_angle - rotation
        t = atan2(radii[0] * sin(a), radii[1] * cos(a))
        heading = rotation + atan2(radii[1] * cos(t), -radii[0] * sin(t))
        if final_angle < initial_angle:
            heading += pi
        start = self.end
        result = self._append(samples, heading=heading, **profiles)
        if isinstance(self, RobustPath):

            def parameter(angle):
                angle -= rotation
                a = atan2(sin(angle), cos(angle))
                return angle + (atan2(radii[0] * sin(a), radii[1] * cos(a)) - a)

            p0 = parameter(initial_angle)
            delta = parameter(final_angle) - p0
            c, s = cos(rotation), sin(rotation)

            def rotate(x, y):
                return (c * x - s * y, s * x + c * y)

            def position(u):
                t = p0 + delta * u
                return _plus(
                    start,
                    rotate(
                        radii[0] * (cos(t) - cos(p0)), radii[1] * (sin(t) - sin(p0))
                    ),
                )

            def gradient(u):
                t = p0 + delta * u
                return rotate(-delta * radii[0] * sin(t), delta * radii[1] * cos(t))

            self._evaluators[-1], self._derivatives[-1] = position, gradient
        return result

    def turn(self, radius, angle, **profiles):
        angle = {"l": pi / 2, "r": -pi / 2, "ll": pi, "rr": -pi}.get(angle, angle)
        start = self._heading - (pi / 2 if angle >= 0 else -pi / 2)
        return self.arc(radius, start, start + angle, **profiles)

    def interpolation(
        self,
        points,
        angles=None,
        tension_in=1,
        tension_out=1,
        initial_curl=1,
        final_curl=1,
        cycle=False,
        relative=False,
        **profiles,
    ):
        knots = [self.end, *self._abs(points, relative)]
        n = len(knots)
        controls = _native._path_hobby(
            knots,
            [None] * n if angles is None else angles,
            _vector(tension_in, n),
            _vector(tension_out, n),
            (initial_curl, final_curl),
            cycle,
        )
        combined = [(0.0, self.end)]
        for i, (c1, c2) in enumerate(controls):
            end = knots[(i + 1) % n]
            samples = _native._path_bezier([knots[i], c1, c2, end], self.tolerance)
            combined.extend(((i + t) / len(controls), p) for t, p in samples[1:])
        result = self._append(combined, control=c2, heading=_angle(c2, end), **profiles)
        if isinstance(self, RobustPath):
            pieces = [
                _bezier_functions([knots[i], a, b, knots[(i + 1) % n]])
                for i, (a, b) in enumerate(controls)
            ]

            def evaluate(t, kind):
                u = t * len(pieces)
                j = min(int(u), len(pieces) - 1)
                v = pieces[j][kind](u - j)
                return tuple(x * len(pieces) for x in v) if kind else v

            self._evaluators[-1] = lambda t: evaluate(t, 0)
            self._derivatives[-1] = lambda t: evaluate(t, 1)
        return result

    def smooth(
        self,
        points,
        angles=None,
        curl_start=1,
        curl_end=1,
        t_in=1,
        t_out=1,
        cycle=False,
        relative=False,
        **profiles,
    ):
        """Interpolate with Hobby cubics, using explicit curl and knot tensions."""
        return self.interpolation(
            points,
            angles,
            t_in,
            t_out,
            curl_start,
            curl_end,
            cycle,
            relative,
            **profiles,
        )

    def parametric(
        self,
        function,
        relative=True,
        *,
        derivative=None,
        initial_samples=8,
        max_evals=None,
        tolerance=None,
        **profiles,
    ):
        """Sample a function of t. A derivative supplies analytic tangent direction.

        For oscillatory functions, initial_samples sets the number of seed
        intervals. The evaluation budget applies to the adaptive subdivision.
        """
        origin = self.end
        tol = self.tolerance if tolerance is None else float(tolerance)
        if not isfinite(tol) or tol <= 0:
            raise ValueError("tolerance must be positive and finite")
        budget = getattr(self, "max_evals", 100_000) if max_evals is None else max_evals
        radius = max(
            (
                abs(o) + w / 2
                for w, o in zip(
                    getattr(self, "widths", ()), getattr(self, "offsets", ())
                )
            ),
            default=1.0,
        )

        def evaluate(t):
            p = _point(function(t))
            p = _plus(origin, p) if relative else p
            if derivative is None:
                return p
            dx, dy = _point(derivative(t))
            length = hypot(dx, dy)
            if not length:
                raise ValueError("parametric derivative must have a defined tangent")
            return (*p, -radius * dy / length, radius * dx / length)

        samples = _sample_function(evaluate, tol, initial_samples, budget)
        points = [(t, v[:2]) for t, v in samples]
        if derivative is None:
            result = self._append(points, **profiles)
            if isinstance(self, RobustPath):
                self._evaluators[-1] = evaluate
            return result
        # Use real neighboring samples until the terminal normals agree within
        # the boundary tolerance. Artificial tangent segments can reverse an
        # offset track when they are shorter than its local miter extension.
        if len(points) >= 2:
            for i, t, sign in [(0, 0.0, 1.0), (-1, 1.0, -1.0)]:
                dx, dy = _point(derivative(t))
                tangent = (dx / hypot(dx, dy), dy / hypot(dx, dy))
                for _ in range(40):
                    u, q = points[1 if i == 0 else -2]
                    _, p = points[i]
                    length = dist(p, q)
                    if not length:
                        break
                    chord = (
                        sign * (q[0] - p[0]) / length,
                        sign * (q[1] - p[1]) / length,
                    )
                    if radius * dist(tangent, chord) <= tol:
                        break
                    mid = 0.5 * (u + t)
                    if mid in (t, u) or len(points) >= budget:
                        raise ValueError(
                            "parametric sampling budget or resolution exceeded"
                        )
                    neighbor = evaluate(mid)[:2]
                    if neighbor == p:
                        break
                    points.insert(1 if i == 0 else -1, (mid, neighbor))
        dx, dy = _point(derivative(1.0))
        result = self._append(points, heading=atan2(dy, dx), **profiles)
        if hasattr(self, "_derivatives"):
            self._derivatives[-1] = derivative
            if isinstance(self, RobustPath):
                self._evaluators[-1] = lambda t: evaluate(t)[:2]
        return result

    def _transform(self, fn, angle, reflect, factor):
        self._points = [_point(fn(p)) for p in self._points]
        if self._control is not None:
            self._control = _point(fn(self._control))
        self._heading = angle + (-self._heading if reflect else self._heading)
        return self

    def translate(self, dx, dy=None):
        v = _point(dx if dy is None else (dx, dy))
        return self._transform(lambda p: _plus(p, v), 0.0, False, 1.0)

    def rotate(self, angle, center=(0, 0)):
        cx, cy = _point(center)
        a, b = cos(angle), sin(angle)
        return self._transform(
            lambda p: (
                cx + a * (p[0] - cx) - b * (p[1] - cy),
                cy + b * (p[0] - cx) + a * (p[1] - cy),
            ),
            angle,
            False,
            1.0,
        )

    def scale(self, factor, center=(0, 0)):
        if not isfinite(factor) or factor == 0:
            raise ValueError("scale factor must be finite and nonzero")
        cx, cy = _point(center)
        return self._transform(
            lambda p: (cx + factor * (p[0] - cx), cy + factor * (p[1] - cy)),
            pi if factor < 0 else 0.0,
            False,
            abs(factor),
        )

    def mirror(self, p1, p2=(0, 0)):
        a, b = _point(p1), _point(p2)
        if a == b:
            raise ValueError("mirror axis requires distinct points")
        angle = 2 * _angle(a, b)
        c, s = cos(angle), sin(angle)
        return self._transform(
            lambda p: (
                a[0] + c * (p[0] - a[0]) + s * (p[1] - a[1]),
                a[1] + s * (p[0] - a[0]) - c * (p[1] - a[1]),
            ),
            angle,
            True,
            1.0,
        )

    def commands(self, *commands):
        """Apply L/H/V/C/S/Q/T, a (turn), A (arc), or E (rotated ellipse)."""
        sizes = {
            "L": 2,
            "H": 1,
            "V": 1,
            "C": 6,
            "S": 4,
            "Q": 4,
            "T": 2,
            "a": 2,
            "A": 3,
            "E": 5,
        }
        i = 0
        while i < len(commands):
            op = commands[i]
            if not isinstance(op, str) or len(op) != 1:
                raise ValueError("expected a one-character path command")
            key = op if op == "a" else op.upper()
            n = sizes.get(key)
            if n is None or i + n >= len(commands):
                raise ValueError(f"unknown or incomplete path command {op!r}")
            args = commands[i + 1 : i + n + 1]
            if key == "a":
                self.turn(*args)
            elif key == "A":
                self.arc(*args)
            elif key == "E":
                self.arc(args[:2], *args[2:])
            elif key == "H":
                self.horizontal(args[0], op.islower())
            elif key == "V":
                self.vertical(args[0], op.islower())
            else:
                method = {
                    "L": Curve.segment,
                    "C": Curve.cubic,
                    "S": Curve.cubic_smooth,
                    "Q": Curve.quadratic,
                    "T": Curve.quadratic_smooth,
                }[key]
                method(self, list(zip(args[::2], args[1::2])), op.islower())
            i += n + 1
        return self


def _styles(value, n, cap=False):
    if (
        cap
        and isinstance(value, tuple)
        and len(value) == 2
        and all(isinstance(x, Real) for x in value)
    ):
        return [value] * n
    if isinstance(value, (str, Real)) or callable(value):
        return [value] * n
    values = list(value)
    if not values:
        raise ValueError("empty track style")
    return [values[i % len(values)] for i in range(n)]


def _offsets(v, n):
    if isinstance(v, Real):
        return [(i - (n - 1) / 2) * v for i in range(n)]
    return _vector(v, n)


def _is_profile(v):
    return isinstance(v, tuple) and len(v) == 2 and isinstance(v[1], str)


def _profiles(value, start, offset=False):
    if value is None:
        values = list(start)
    elif _is_profile(value) or callable(value):
        values = [value] * len(start)
    elif offset:
        values = _offsets(value, len(start))
    else:
        values = _vector(value, len(start))
    functions = []
    for initial, spec in zip(start, values):
        if callable(spec):
            functions.append(spec)
            continue
        target, kind = spec if _is_profile(spec) else (spec, "linear")
        target = float(target)
        if kind == "constant":
            functions.append(lambda t, b=target: b)
        elif kind == "linear":
            functions.append(lambda t, a=initial, b=target: a + (b - a) * t)
        elif kind == "smooth":
            functions.append(
                lambda t, a=initial, b=target: a + (b - a) * t * t * (3 - 2 * t)
            )
        else:
            raise ValueError("profile must be linear, smooth, constant, or callable")
    return functions


class PathBuilder(Curve):
    """Construct one or more tracks around a shared spine, in DBU.

    A scalar offset denotes adjacent track spacing. A sequence specifies each
    track's absolute signed offset. Each section accepts ending width/offset,
    (value, "smooth" | "linear" | "constant") or a function of t in [0, 1].
    """

    def __init__(
        self,
        points,
        width,
        offset=0,
        *,
        joins="natural",
        ends="flush",
        tolerance=0.25,
        layer=0,
        datatype=0,
        bend_radius=0,
        bend_function=None,
        miter_limit=1.0,
        simple_path=False,
        max_evals=100_000,
        max_points=0,
        scale_width=True,
    ):
        pts = _points(points)
        if not pts:
            raise ValueError("a path needs a starting point")
        super().__init__(pts[0], tolerance=tolerance)
        sizes = [len(s) for s in (width, offset) if not isinstance(s, Real)]
        n = max(sizes, default=1)
        if n < 1:
            raise ValueError("a path needs at least one track")
        self.widths = tuple(_vector(width, n))
        self.offsets = tuple(_offsets(offset, n))
        if not all(isfinite(w) and w >= 0 for w in self.widths) or not all(
            isfinite(v) for v in self.offsets
        ):
            raise ValueError(
                "widths must be finite and nonnegative; offsets must be finite"
            )
        self._width_edges = [[] for _ in range(n)]
        self._offset_edges = [[] for _ in range(n)]
        self.joins = _styles(joins, n)
        self.ends = _styles(ends, n, cap=True)
        self.bend_radius = _vector(bend_radius, n)
        self.bend_functions = (
            [None] * n if bend_function is None else _styles(bend_function, n)
        )
        self.layers = _styles(layer, n)
        self.datatypes = _styles(datatype, n)
        if not all(
            isinstance(v, int) and 0 <= v <= 0xFFFFFFFF
            for v in self.layers + self.datatypes
        ):
            raise ValueError("layer and datatype must be unsigned 32-bit integers")
        self.miter_limit = float(miter_limit)
        if not isfinite(self.miter_limit) or self.miter_limit < 1:
            raise ValueError("miter_limit must be finite and at least one")
        self.simple_path = simple_path
        if max_points and (not isinstance(max_points, int) or max_points < 3):
            raise ValueError("max_points must be zero or at least three")
        self.max_points = max_points
        self.scale_width = scale_width
        if not isinstance(max_evals, int) or max_evals < 5:
            raise ValueError("max_evals must permit at least five evaluations")
        self.max_evals = max_evals
        self._sections = []
        self._derivatives = []
        self._evaluators = []
        self._width_functions = []
        self._offset_functions = []
        if len(pts) > 1:
            Curve.segment(self, pts[1:])

    @property
    def num_paths(self):
        return len(self.widths)

    def _append(self, samples, *, control=None, heading=None, width=None, offset=None):
        fw = _profiles(width, self.widths)
        fo = _profiles(offset, self.offsets, offset=True)
        variable = any(
            callable(v) or (_is_profile(v) and v[1] == "smooth")
            for spec in (width, offset)
            if spec is not None
            for v in (
                [spec]
                if callable(spec) or _is_profile(spec) or isinstance(spec, Real)
                else spec
            )
        )
        if variable:
            # A straight spine can still have a curved boundary. Add samples
            # using width/offset curvature in addition to centerline curvature.
            times = [s[0] for s in samples]

            def interp(t):
                j = min(len(samples) - 2, max(0, bisect_right(times, t) - 1))
                a, p = samples[j]
                b, q = samples[j + 1]
                if t == a:
                    return p
                if t == b:
                    return q
                return _lerp(p, q, (t - a) / (b - a))

            profile_samples = _sample_function(
                lambda t: tuple(f(t) for f in fw + fo),
                self.tolerance / 2,
                budget=self.max_evals,
            )
            samples = [
                (t, interp(t))
                for t in sorted(set(times) | {t for t, _ in profile_samples})
            ]
        if samples[0][1] != self.end:
            raise ValueError("path section must start at the previous endpoint")
        rows = [
            (t, p, tuple(float(f(t)) for f in fw), tuple(float(f(t)) for f in fo))
            for t, p in samples
        ]
        result = self._store_rows(rows, control, heading)
        if isinstance(self, RobustPath):
            self._width_functions.append(fw)
            self._offset_functions.append(fo)
        return result

    def _store_rows(self, rows, control=None, heading=None):
        samples = [(t, p) for t, p, _, _ in rows]
        if any(
            not all(isfinite(v) and v >= 0 for v in w)
            or not all(isfinite(v) for v in o)
            for _, _, w, o in rows
        ):
            raise ValueError("invalid width or offset profile")
        for (_, p, w0, o0), (_, q, w1, o1) in pairwise(rows):
            if p != q:
                for i in range(self.num_paths):
                    self._width_edges[i].extend((w0[i], w1[i]))
                    self._offset_edges[i].extend((o0[i], o1[i]))
        super()._append(samples, control=control, heading=heading)
        self.widths, self.offsets = rows[-1][2:]
        self._sections.append(rows)
        self._derivatives.append(None)
        self._evaluators.append(None)
        return self

    def _transform(self, fn, angle, reflect, factor):
        def transform_derivative(f):
            def transformed(t):
                x, y = _point(f(t))
                if reflect:
                    y = -y
                return (
                    factor * (cos(angle) * x - sin(angle) * y),
                    factor * (sin(angle) * x + cos(angle) * y),
                )

            return transformed

        def transformed_position(f):
            return lambda t: fn(f(t))

        self._evaluators = [
            transformed_position(f) if f else None for f in self._evaluators
        ]
        self._derivatives = [
            transform_derivative(f) if f is not None else None
            for f in self._derivatives
        ]
        w = factor if self.scale_width else 1.0
        o = -factor if reflect else factor

        def scale_profiles(sets, ratio):
            return [[lambda t, f=f: f(t) * ratio for f in group] for group in sets]

        self._width_functions = scale_profiles(self._width_functions, w)
        self._offset_functions = scale_profiles(self._offset_functions, o)
        super()._transform(fn, angle, reflect, factor)
        self.widths = tuple(v * w for v in self.widths)
        self.offsets = tuple(v * o for v in self.offsets)
        self._width_edges = [[v * w for v in track] for track in self._width_edges]
        self._offset_edges = [[v * o for v in track] for track in self._offset_edges]
        self._sections = [
            [
                (t, fn(p), tuple(v * w for v in ws), tuple(v * o for v in os))
                for t, p, ws, os in section
            ]
            for section in self._sections
        ]
        self.bend_radius = [v * factor for v in self.bend_radius]
        self.ends = [
            tuple(v * factor for v in cap) if isinstance(cap, tuple) else cap
            for cap in self.ends
        ]
        return self

    def _track(self, i):
        pts = self._points
        widths = self._width_edges[i]
        offsets = self._offset_edges[i]
        if len(pts) < 2:
            raise ValueError("an empty path has no stroke")
        r = self.bend_radius[i]
        if not isfinite(r) or r < 0:
            raise ValueError("bend radius must be finite and nonnegative")
        if r == 0 or len(pts) == 2:
            return pts, widths, offsets
        # Interpolate both profiles at each tangent point. Detect overlapping
        # neighboring bends before flattening them into a common spine.
        expanded = [pts[0]]
        ws = []
        os = []
        last_w = widths[0]
        last_o = offsets[0]
        consumed = 0.0
        for j in range(1, len(pts) - 1):
            bend = _native._path_fillet(
                pts[j - 1], pts[j], pts[j + 1], r, self.tolerance
            )
            fn = self.bend_functions[i]
            if fn is not None and len(bend) > 1:
                heading = _angle(pts[j - 1], pts[j])
                next_heading = _angle(pts[j], pts[j + 1])
                sweep = atan2(sin(next_heading - heading), cos(next_heading - heading))
                side = 1 if sweep > 0 else -1
                center = _plus(
                    bend[0], (-side * r * sin(heading), side * r * cos(heading))
                )
                initial = _angle(center, bend[0])
                supplied = _points(fn(r, initial, initial + sweep, center))
                if (
                    len(supplied) < 2
                    or len(supplied) > 1_000_000
                    or dist(supplied[0], bend[0]) > self.tolerance
                    or dist(supplied[-1], bend[-1]) > self.tolerance
                ):
                    raise ValueError(
                        "bend callback must connect the two tangency points"
                    )
                bend = [bend[0], *supplied[1:-1], bend[-1]]
            back = dist(pts[j], bend[0])
            front = dist(pts[j], bend[-1])
            prev_len = dist(pts[j - 1], pts[j])
            next_len = dist(pts[j], pts[j + 1])
            if back + consumed > prev_len + 1e-9:
                raise ValueError("adjacent bends overlap")
            iw = widths[2 * j - 1] + back / prev_len * (
                widths[2 * j - 2] - widths[2 * j - 1]
            )
            io = offsets[2 * j - 1] + back / prev_len * (
                offsets[2 * j - 2] - offsets[2 * j - 1]
            )
            ow = widths[2 * j] + front / next_len * (widths[2 * j + 1] - widths[2 * j])
            oo = offsets[2 * j] + front / next_len * (
                offsets[2 * j + 1] - offsets[2 * j]
            )
            for k, p in enumerate(bend):
                f = k / max(1, len(bend) - 1)
                w = iw + f * (ow - iw)
                o = io + f * (oo - io)
                if dist(p, expanded[-1]) > 1e-9:
                    expanded.append(p)
                    ws.extend((last_w, w))
                    os.extend((last_o, o))
                last_w, last_o = w, o
            last_w, last_o = ow, oo
            consumed = front
        if dist(expanded[-1], pts[-1]) > 1e-9:
            expanded.append(pts[-1])
            ws.extend((last_w, widths[-1]))
            os.extend((last_o, offsets[-1]))
        return expanded, ws, os

    def path_spines(self):
        """Continuous per-track spines including lateral offsets and circular bends."""
        result = []
        for i in range(self.num_paths):
            pts, _, offset = self._track(i)
            result.append(_native._path_spine(pts, offset))
        return result

    def _outlines(self):
        for i in range(self.num_paths):
            pts, width, offset = self._track(i)
            if not any(width):
                continue
            end = self.ends[i]
            join = self.joins[i]
            if callable(end):
                kind, ext = "callback", (0.0, 0.0)
            else:
                kind, ext = (
                    (end, (0.0, 0.0)) if isinstance(end, str) else ("custom", end)
                )
            sections = self._stroke_sections(i)
            polygon = _native._path_stroke(
                pts,
                width,
                offset,
                "callback" if callable(join) else join,
                kind,
                ext,
                self.tolerance,
                self.miter_limit,
                self.max_evals,
                _boundary_callback(join),
                _boundary_callback(end),
                sections,
            )
            yield (self.layers[i], self.datatypes[i]), polygon

    def _tagged(self):
        return [
            (tag, part)
            for tag, ring in self._outlines()
            for part in _native.fracture(
                [_native._path_polygon(ring)], self.max_points or 2**31 - 1
            )
        ]

    def _stroke_sections(self, i):
        return None

    def to_polygons(self):
        return [p for _, p in self._tagged()]

    def get_polygons(self, by_spec=False):
        if not by_spec:
            return self.to_polygons()
        result = {}
        for tag, poly in self._tagged():
            result.setdefault(tag, []).append(poly)
        return result

    def area(self, by_spec=False):
        result = {}
        for tag, poly in self._tagged():
            twice = sum(
                x * v - y * u for (x, y), (u, v) in zip(poly, [*poly[1:], poly[0]])
            )
            result[tag] = result.get(tag, 0) + abs(twice) / 2
        return result if by_spec else sum(result.values())

    def _native_records(self):
        paths = []
        for i, spine in enumerate(self.path_spines()):
            widths = self._width_edges[i]
            if (
                min(widths) != max(widths)
                or not float(widths[0]).is_integer()
                or self.joins[i] not in ("natural", "miter")
            ):
                raise ValueError(
                    "native PATH needs constant integer width and native joins"
                )
            if self.joins[i] == "natural":
                # GDSII PATH has an unbounded miter. A truncated join can only
                # be represented by an explicit outline.
                limit = self.miter_limit
                segments = [(q[0] - p[0], q[1] - p[1]) for p, q in pairwise(spine)]
                for (ax, ay), (bx, by) in pairwise(segments):
                    product = hypot(ax, ay) * hypot(bx, by)
                    if (
                        abs(ax * by - ay * bx)
                        > limit * (product + ax * bx + ay * by) + 1e-12 * product
                    ):
                        raise ValueError(
                            "truncated natural joins require polygon output"
                        )
            end = self.ends[i]
            if (
                isinstance(end, tuple)
                and len(end) == 2
                and all(float(v).is_integer() for v in end)
            ):
                ends = tuple(int(v) for v in end)
            elif isinstance(end, str) and end in ("flush", "round", "extended"):
                ends = "half_width" if end == "extended" else end
            else:
                raise ValueError("unsupported native PATH cap")
            pts = _native._path_grid(spine)
            if len(pts) < 2:
                raise ValueError("native PATH collapsed on the DBU grid")
            paths.append(
                ((self.layers[i], self.datatypes[i]), pts, int(widths[0]), ends)
            )
        return paths

    def add_to(self, layout, cell, *, simple_path=None):
        """Add DBU polygons or fixed-width native PATH records to an existing cell."""
        native = self.simple_path if simple_path is None else simple_path
        if native:
            for tag, pts, width, ends in self._native_records():
                layout.add_path(
                    cell,
                    tag,
                    pts,
                    width,
                    ends=ends,
                    absolute_width=not self.scale_width,
                )
        else:
            for tag, poly in self._tagged():
                layout.add_polygon(cell, tag, poly)
        return self


class FlexPath(PathBuilder):
    """Parallel tracks, tapered sections, configurable caps/joins and circular bends."""


class RobustPath(PathBuilder):
    """Parameter-profile path. Section queries use one parameter unit per appended section."""

    def __init__(self, initial_point, width, offset=0, **kwargs):
        super().__init__(initial_point, width, offset, **kwargs)

    def _stroke_sections(self, i):
        if self.bend_radius[i]:
            raise ValueError(
                "RobustPath joins explicit curved sections; use FlexPath for automatic bends"
            )
        sections = []
        for rows in self._sections:
            points = []
            widths = []
            offsets = []
            for _, p, ws, os in rows:
                if not points or p != points[-1]:
                    points.append(p)
                    widths.append(ws[i])
                    offsets.append(os[i])
            if len(points) > 1:
                sections.append((points, widths, offsets))
        return sections

    def __len__(self):
        return len(self._sections)

    def _section_at(self, u, from_below):
        if not self._sections or not isfinite(u) or not 0 <= u <= len(self._sections):
            raise ValueError("parameter outside the path")
        i = min(int(u), len(self._sections) - 1)
        if from_below and i == u and i > 0:
            i -= 1
        return i, u - i

    def _at(self, i, t, part, from_below):
        if part == "gradient":
            if self._derivatives[i] is not None:
                return _point(self._derivatives[i](t))
            if self._evaluators[i] is not None:
                return self._difference(self._evaluators[i], t)
        elif part == 1 and self._evaluators[i] is not None:
            return _point(self._evaluators[i](t))
        elif part in (2, 3):
            functions = self._width_functions if part == 2 else self._offset_functions
            return tuple(f(t) for f in functions[i])
        rows = self._sections[i]
        search = bisect_left if from_below else bisect_right
        j = min(len(rows) - 2, max(0, search([row[0] for row in rows], t) - 1))
        a, b = rows[j], rows[j + 1]
        if part == "gradient":
            return tuple((y - x) / (b[0] - a[0]) for x, y in zip(a[1], b[1]))
        f = (t - a[0]) / (b[0] - a[0])
        return tuple(x + (y - x) * f for x, y in zip(a[part], b[part]))

    def _evaluate(self, u, part, from_below):
        i, t = self._section_at(u, from_below)
        return self._at(i, t, part, from_below)

    def _difference(self, f, t):
        h = 0.5 / self.max_evals
        a, b = max(0.0, t - h), min(1.0, t + h)
        return tuple((y - x) / (b - a) for x, y in zip(f(a), f(b)))

    def _track_at(self, i, t, arm, track, from_below):
        def normal(vector):
            dx, dy = vector
            length = hypot(dx, dy)
            if not length:
                raise ValueError("undefined tangent on stationary track")
            return -dy / length, dx / length

        def center(t):
            x, y = self._at(i, t, 1, from_below)
            nx, ny = normal(self._at(i, t, "gradient", from_below))
            d = self._at(i, t, 3, from_below)[track]
            return x + nx * d, y + ny * d

        x, y = center(t)
        if arm:
            nx, ny = normal(self._difference(center, t))
            w = 0.5 * arm * self._at(i, t, 2, from_below)[track]
            return x + nx * w, y + ny * w
        return x, y

    def track_positions(self, u, arm=0, *, from_below=False):
        """Evaluate all offset tracks: center (0), left (+1), or right (-1) rail."""
        if arm not in (-1, 0, 1):
            raise ValueError("arm must be -1, 0 or 1")
        i, t = self._section_at(u, from_below)
        return [self._track_at(i, t, arm, j, from_below) for j in range(self.num_paths)]

    def track_gradients(self, u, arm=0, *, from_below=True):
        """One-sided per-track parameter derivatives at section boundaries."""
        if arm not in (-1, 0, 1):
            raise ValueError("arm must be -1, 0 or 1")
        i, t = self._section_at(u, from_below)
        return [
            self._difference(lambda v, j=j: self._track_at(i, v, arm, j, from_below), t)
            for j in range(self.num_paths)
        ]

    def position(self, u, from_below=True):
        return self._evaluate(u, 1, from_below)

    def gradient(self, u, from_below=True):
        return self._evaluate(u, "gradient", from_below)

    def widths_at(self, u, from_below=True):
        return self._evaluate(u, 2, from_below)

    def offsets_at(self, u, from_below=True):
        return self._evaluate(u, 3, from_below)


class Path(PathBuilder):
    """Length-and-heading path, with independent open-ended sections as in gdspy."""

    def __init__(
        self, width, initial_point=(0, 0), number_of_paths=1, distance=0, **kwargs
    ):
        self._section_tags = []
        self._fixed_geometry = []
        self.length = 0.0
        super().__init__(
            _point(initial_point), [width] * number_of_paths, distance, **kwargs
        )

    @property
    def x(self):
        return self.end[0]

    @property
    def y(self):
        return self.end[1]

    @property
    def direction(self):
        return self._heading

    def _groups(self):
        for tags, rows in zip(self._section_tags, self._sections):
            _, first, widths, offsets = rows[0]
            layers, types = zip(*tags)
            builder = PathBuilder(
                first,
                widths,
                offsets,
                layer=layers,
                datatype=types,
                joins=self.joins,
                ends=self.ends,
                bend_radius=self.bend_radius,
                bend_function=self.bend_functions,
                tolerance=self.tolerance,
                max_points=self.max_points,
                miter_limit=self.miter_limit,
                scale_width=self.scale_width,
                max_evals=self.max_evals,
            )
            builder._store_rows(rows)
            yield builder

    def _outlines(self):
        for fixed, group in zip(self._fixed_geometry, self._groups()):
            yield from group._outlines() if fixed is None else fixed[0]

    def path_spines(self):
        result = [[] for _ in range(self.num_paths)]
        for fixed, group in zip(self._fixed_geometry, self._groups()):
            spines = group.path_spines() if fixed is None else fixed[1]
            for total, span in zip(result, spines):
                total.extend(span[1:] if total and total[-1] == span[0] else span)
        return result

    @staticmethod
    def _map_geometry(fixed, fn):
        outlines, spines = fixed
        return (
            [(tag, [_point(fn(p)) for p in ring]) for tag, ring in outlines],
            [[_point(fn(p)) for p in spine] for spine in spines],
        )

    def _transform(self, fn, angle, reflect, factor):
        fixed = [
            self._map_geometry(part, fn) if part is not None else None
            for part in self._fixed_geometry
        ]
        super()._transform(fn, angle, reflect, factor)
        self._fixed_geometry = fixed
        return self

    def scale(self, scalex, scaley=None, center=(0, 0)):
        """Scale drawn contours. Further sections keep their heading and spacing.

        The x factor sets the continuing width. Unequally scaled sections are
        output as polygons, preserving oblique faces and elliptical end caps.
        """
        if scaley is not None and not isinstance(scaley, Real):
            center, scaley = scaley, None
        sy = scalex if scaley is None else scaley
        if not all(isfinite(v) and v != 0 for v in (scalex, sy)):
            raise ValueError("path scale factors must be finite and nonzero")
        offsets, heading = self.offsets, self._heading
        if scalex == sy:
            super().scale(scalex, center)
            self.offsets, self._heading = offsets, heading
            return self
        cx, cy = _point(center)

        def transform(p):
            return cx + scalex * (p[0] - cx), cy + sy * (p[1] - cy)

        fixed = [
            self._map_geometry(
                (list(group._outlines()), group.path_spines())
                if part is None
                else part,
                transform,
            )
            for part, group in zip(self._fixed_geometry, self._groups())
        ]
        Curve._transform(self, transform, 0.0, False, 1.0)
        self.widths = tuple(
            abs(scalex) * w if self.scale_width else w for w in self.widths
        )
        self._fixed_geometry = fixed
        return self

    def _native_records(self):
        if any(part is not None for part in self._fixed_geometry):
            raise ValueError(
                "affinely scaled or skewed sections require polygon output"
            )
        return [
            item
            for group in self._groups()
            for item in PathBuilder._native_records(group)
        ]

    def _append(
        self,
        samples,
        *,
        final_width=None,
        final_distance=None,
        layer=None,
        datatype=None,
        **options,
    ):
        def track_tags(value, default):
            if value is None:
                return default
            if isinstance(value, int):
                return [value] * self.num_paths
            seq = list(value)
            if not seq:
                raise ValueError("a section needs at least one layer and datatype")
            return [seq[i % len(seq)] for i in range(self.num_paths)]

        layers = track_tags(layer, self.layers)
        types = track_tags(datatype, self.datatypes)
        if not all(isinstance(v, int) and 0 <= v <= 0xFFFFFFFF for v in layers + types):
            raise ValueError("section layer and datatype must be unsigned integers")

        if final_width is not None:
            if options.get("width") is not None:
                raise ValueError("duplicate width profile")
            options["width"] = final_width
        if final_distance is not None:
            if options.get("offset") is not None:
                raise ValueError("duplicate offset profile")
            if callable(final_distance):
                options["offset"] = [
                    lambda t, k=i - (self.num_paths - 1) / 2: k * final_distance(t)
                    for i in range(self.num_paths)
                ]
            else:
                options["offset"] = final_distance
        result = super()._append(samples, **options)
        self._section_tags.append(tuple(zip(layers, types)))
        self._fixed_geometry.append(None)
        if any(any(w) for _, _, w, _ in self._sections[-1]):
            self.length += sum(dist(a[1], b[1]) for a, b in pairwise(samples))
        return result

    def arc(self, radius, initial_angle, final_angle, rotation=0, **profiles):
        start_length = self.length
        result = super().arc(radius, initial_angle, final_angle, rotation, **profiles)
        if isinstance(radius, Real) and any(
            any(w) for _, _, w, _ in self._sections[-1]
        ):
            self.length = start_length + radius * abs(final_angle - initial_angle)
        return result

    def bezier(self, xy, relative=True, **profiles):
        """Append a Bezier span from absolute or current-end-relative controls."""
        return Curve.bezier(self, xy, relative, **profiles)

    def parametric(
        self,
        curve_function,
        curve_derivative=None,
        *,
        relative=True,
        number_of_evaluations=None,
        initial_samples=8,
        **options,
    ):
        if number_of_evaluations is not None:
            if not isinstance(number_of_evaluations, int) or number_of_evaluations < 2:
                raise ValueError("number_of_evaluations must be at least two")
            initial_samples = number_of_evaluations - 1
        return super().parametric(
            curve_function,
            relative,
            derivative=curve_derivative,
            initial_samples=initial_samples,
            **options,
        )

    def smooth(
        self,
        points,
        angles=None,
        curl_start=1,
        curl_end=1,
        t_in=1,
        t_out=1,
        cycle=False,
        *,
        final_widths=None,
        final_distances=None,
        layer=None,
        datatype=None,
        relative=True,
    ):
        """Interpolate knots with Hobby cubics and independent span-end profiles."""
        knots = [self.end, *self._abs(points, relative)]
        n = len(knots)
        controls = _native._path_hobby(
            knots,
            [None] * n if angles is None else angles,
            _vector(t_in, n),
            _vector(t_out, n),
            (curl_start, curl_end),
            cycle,
        )

        def span_values(values):
            if values is None or isinstance(values, Real) or callable(values):
                return [values] * len(controls)
            out = list(values)
            if len(out) != len(controls):
                raise ValueError("supply one ending profile per interpolated span")
            return out

        for i, ((a, b), width, distance) in enumerate(
            zip(controls, span_values(final_widths), span_values(final_distances))
        ):
            Curve.bezier(
                self,
                [a, b, knots[(i + 1) % n]],
                final_width=width,
                final_distance=distance,
                layer=layer,
                datatype=datatype,
            )
        return self

    def segment(
        self,
        length,
        direction=None,
        *,
        final_width=None,
        final_distance=None,
        axis_offset=0,
        layer=None,
        datatype=None,
    ):
        if direction is None:
            angle = self._heading
        else:
            angle = {"+x": 0, "+y": pi / 2, "-x": pi, "-y": -pi / 2}.get(
                direction, direction
            )
        c, s = cos(angle), sin(angle)
        if (axis_offset or final_distance is not None) and any(
            end != "flush" for end in self.ends
        ):
            raise ValueError("skewed Path.segment end faces require flush ends")
        p = (length * c + axis_offset * s, length * s - axis_offset * c)
        offsets = self.offsets
        Curve.segment(
            self,
            p,
            True,
            final_width=final_width,
            final_distance=final_distance,
            layer=layer,
            datatype=datatype,
        )
        self._heading = angle
        if (
            axis_offset
            or callable(final_distance)
            or (final_distance is not None and self.offsets != offsets)
        ):
            rings, spines = [], []

            def face(point, offset, width):
                mid = (point[0] - s * offset, point[1] + c * offset)
                return (
                    mid,
                    (mid[0] - s * width / 2, mid[1] + c * width / 2),
                    (mid[0] + s * width / 2, mid[1] - c * width / 2),
                )

            for i, tag in enumerate(self._section_tags[-1]):
                centers, left, right = zip(
                    *(face(p, o[i], w[i]) for _, p, w, o in self._sections[-1])
                )
                if left != right:
                    rings.append((tag, [*left, *reversed(right)]))
                spines.append(list(centers))
            self._fixed_geometry[-1] = (rings, spines)
        return self


class PolyPath(PathBuilder):
    """Polygonal centerline with a width and intertrack spacing at each vertex."""

    def __init__(
        self,
        points,
        width,
        number_of_paths=1,
        distance=0,
        *,
        corners="miter",
        ends="flush",
        **kwargs,
    ):
        pts = _points(points)
        ws = _vector(width, len(pts))
        ds = _vector(distance, len(pts))
        super().__init__(
            pts[0], [ws[0]] * number_of_paths, ds[0], joins=corners, ends=ends, **kwargs
        )
        for p, w, d in zip(pts[1:], ws[1:], ds[1:]):
            self.segment(p, width=w, offset=d)


class L1Path(PathBuilder):
    """Manhattan route specified by lengths and signed 90-degree turns.

    A turn's magnitude sets the next section's width multiplier.
    """

    def __init__(
        self,
        initial_point,
        direction,
        width,
        length,
        turn,
        number_of_paths=1,
        distance=0,
        **kwargs,
    ):
        lengths = list(length)
        turns = list(turn)
        if (
            not lengths
            or len(turns) != len(lengths) - 1
            or any(t == 0 or not isfinite(t) for t in turns)
        ):
            raise ValueError(
                "provide one nonzero signed turn between consecutive lengths"
            )
        d = {"+x": 0, "+y": 1, "-x": 2, "-y": 3}[direction]
        super().__init__(
            initial_point, [width] * number_of_paths, distance, joins="miter", **kwargs
        )
        scale = 1.0
        for i, segment_length in enumerate(lengths):
            ux, uy = ((1, 0), (0, 1), (-1, 0), (0, -1))[d]
            self.segment(
                (ux * segment_length, uy * segment_length),
                True,
                width=(width * scale, "constant"),
                offset=[
                    (o, "constant") for o in _offsets(distance * scale, number_of_paths)
                ],
            )
            if i < len(turns):
                d = (d + (1 if turns[i] > 0 else -1)) % 4
                scale = abs(turns[i])
