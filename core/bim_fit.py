# SPDX-License-Identifier: GPL-3.0-or-later
"""Where a column goes by itself when it is near a wall: on the corner, at
the end, along it — on its line or level with one of its faces — or on a grid
line. The tool that places it and the hand that drags it both ask here."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from core import bim_types
from core.bim_link import number

#: How near the cursor a corner takes the column, and a wall or a grid line
#: (metres).
POINT, LINE = 0.35, 0.30
#: Along a wall it goes by steps of this from the nearest end.
STEP = 0.05
#: Two places nearer than this are one.
SAME = 0.004
#: The line of a wall takes it before a face does, unless the cursor goes
#: clearly to that side: what a place off the line costs.
OFF = 0.9
#: How it may stand on a wall: as the cursor says, on its line, or with a
#: face level with one of the wall's.
MODES = ("auto", "line", "face")


@dataclass
class Line:
    """A wall in plan, or a grid line (``half`` 0): from ``a`` along ``d``,
    ``length`` long, its faces ``half`` off."""

    a: np.ndarray
    d: np.ndarray
    length: float
    half: float
    grid: bool = False

    @property
    def n(self) -> np.ndarray:
        return np.array((-self.d[1], self.d[0]))

    def local(self, p) -> tuple:
        r = np.asarray(p, dtype=float) - self.a
        return float(r @ self.d), float(r @ self.n)


@dataclass
class Fit:
    at: tuple
    #: Its turn (degrees), along the wall it is on.
    angle: float
    #: The wall it slides on, its place along it, and half its size along it.
    line: Line | None = None
    s: float = 0.0
    half: float = 0.0
    #: Whether a corner, an end or a crossing holds it.
    point: bool = False

    def gaps(self) -> list:
        """``(from, to, metres)``: from its faces to each end of the wall."""
        if self.line is None or self.line.grid:
            return []
        out = []
        for face, end in ((self.s - self.half, 0.0),
                          (self.s + self.half, self.line.length)):
            size = abs(end - face)
            if size > 0.02 and 0 <= face <= self.line.length:
                out.append((tuple(self.line.a + self.line.d * face),
                            tuple(self.line.a + self.line.d * end), size))
        return out


def lines(link, z: float) -> list[Line]:
    """The walls that stand at the height ``z`` or end there, under it, and
    the grid lines."""
    out = []
    rows = link.project["elements"]
    for i, shown in link.shown.items():
        row = rows.get(str(number(i)))
        if row is None or row["category"] != "wall" or shown.group.hidden:
            continue
        points = shown.points
        if not len(points) or not (
                points[:, 2].min() - 0.05 <= z <= points[:, 2].max() + 0.05):
            continue
        known = link.params(i)["params"]
        if known.get("bulge"):
            continue
        a, b = np.array(known["start"][:2]), np.array(known["end"][:2])
        length = float(np.linalg.norm(b - a))
        if length < 1e-6:
            continue
        d = (b - a) / length
        side = (points[:, :2] - a) @ np.array((-d[1], d[0]))
        low, high = float(side.min()), float(side.max())
        middle = (low + high) / 2
        thick = bim_types.thickness_of(bim_types.of(link, i)) or high - low
        out.append(Line(a + np.array((-d[1], d[0])) * middle, d, length,
                        thick / 2))
    for n, row in rows.items():
        if row["category"] == "grid":
            known = link.query("element_get", id=int(n))["params"]
            a, b = np.array(known["start"][:2]), np.array(known["end"][:2])
            length = float(np.linalg.norm(b - a))
            if length > 1e-6 and not known.get("bulge"):
                out.append(Line(a, (b - a) / length, length, 0.0, True))
    return out


def below(link, z: float) -> list[Fit]:
    """The columns that end at the height ``z``: the next one goes on over
    them."""
    out = []
    rows = link.project["elements"]
    for i, shown in link.shown.items():
        row = rows.get(str(number(i)))
        if row and row["category"] == "column" and len(
                shown.points) and not shown.group.hidden and abs(
                    float(shown.points[:, 2].max()) - z) < 0.06:
            known = link.params(i)["params"]
            out.append(Fit(tuple(known["position"][:2]),
                           float(known.get("rotation_deg") or 0.0),
                           point=True))
    return out


def _offsets(size: float, half: float, mode: str) -> list:
    """How far off the line its middle may be: on it, or with a face level
    with either face of the wall."""
    flush = abs(size / 2 - half)
    if half == 0 or flush < SAME or mode == "line":
        return [0.0]
    return [flush, -flush] if mode == "face" else [0.0, flush, -flush]


def _turn(line: Line) -> float:
    """The line's own turn, less than a quarter."""
    return float(np.degrees(np.arctan2(line.d[1], line.d[0])) % 90)


def fit(known: list[Line], at, size, angle: float = 0.0,
        square: bool = True, mode: str = "auto",
        over=()) -> Fit | None:
    """The place nearest to ``at`` for a column of that ``size`` (along x and
    y before it turns) and ``angle``, among the ``known`` lines; None far
    from all of them. ``square``: it turns with the wall. ``over``: the
    columns of :func:`below`, that take it before a wall does."""
    at = np.asarray(at, dtype=float)[:2]
    column = min(over, key=lambda f: float(np.hypot(*(at - f.at))),
                 default=None)
    if column is not None and np.hypot(*(at - column.at)) < POINT:
        return column
    near = []
    for line in known:
        s, t = line.local(at)
        beyond = max(0.0, -s, s - line.length)
        off = float(np.hypot(beyond, max(0.0, abs(t) - line.half)))
        if off < LINE + max(size) / 2:
            near.append((off, abs(t), line))
    if not near:
        return None
    near.sort(key=lambda x: (x[0], x[1]))
    main = next((x[2] for x in near if not x[2].grid), near[0][2])
    turned = _turn(main) + angle if square else angle

    def reach(way) -> float:
        """Half its size in the direction ``way``."""
        c, s = np.cos(np.radians(turned)), np.sin(np.radians(turned))
        return (abs(way @ np.array((c, s))) * size[0]
                + abs(way @ np.array((-s, c))) * size[1]) / 2

    points = []
    for k, (_o, _t, one) in enumerate(near):
        for _o2, _t2, two in near[k + 1:]:
            cross = float(one.d[0] * two.d[1] - one.d[1] * two.d[0])
            if abs(cross) < 0.17:
                continue
            r = two.a - one.a
            s = float(r[0] * two.d[1] - r[1] * two.d[0]) / cross
            t = float(r[0] * one.d[1] - r[1] * one.d[0]) / cross
            if not (-two.half - 0.05 <= s <= one.length + two.half + 0.05
                    and -one.half - 0.05 <= t <= two.length + one.half
                    + 0.05):
                continue
            meet = one.a + one.d * s
            right = abs(cross) > 0.995
            for u in _offsets(2 * reach(one.n),
                              one.half if right else 0, mode):
                for v in _offsets(2 * reach(two.n),
                                  two.half if right else 0, mode):
                    points.append((meet + one.n * u + two.n * v, one,
                                   float(np.hypot(u, v))))
    met = [p for p, _l, _off in points]
    for _o, _t, line in near:
        if line.grid:
            continue
        half = reach(line.d)
        for end, inward in ((0.0, 1), (line.length, -1)):
            tip = line.a + line.d * end
            if any(np.hypot(*(m - tip)) < line.half + max(size) + 0.05
                   for m in met):
                continue                  # a corner, not a free end
            for u in _offsets(2 * reach(line.n), line.half, mode):
                for s in (end, end + inward * half):
                    points.append((line.a + line.d * s + line.n * u, line,
                                   abs(u)))
    best = min(points, key=lambda p: float(np.hypot(*(p[0] - at)))
               + OFF * p[2], default=None)
    if best is not None and np.hypot(*(best[0] - at)) < POINT:
        place, line, _off = best
        line = line if not line.grid else main
        return Fit(tuple(place.round(5).tolist()), turned, line,
                   line.local(place)[0], reach(line.d), True)
    line = near[0][2]
    s, t = line.local(at)
    half = reach(line.d)
    if not line.grid:
        # Its face at whole steps from the nearest end of the wall.
        if s <= line.length / 2:
            s = max(round((s - half) / STEP) * STEP, 0.0) + half
        else:
            s = line.length - half - max(round(
                (line.length - s - half) / STEP) * STEP, 0.0)
    u = min(_offsets(2 * reach(line.n), line.half, mode),
            key=lambda o: abs(o - t) + OFF * abs(o))
    place = line.a + line.d * s + line.n * u
    return Fit(tuple(place.round(5).tolist()), turned, line, s, half)


def at_distance(fitted: Fit, metres: float) -> Fit | None:
    """The same with its near face ``metres`` from the end it is nearest
    to; None when it is on no wall."""
    line = fitted.line
    if line is None or line.grid:
        return None
    s = (metres + fitted.half if fitted.s <= line.length / 2
         else line.length - metres - fitted.half)
    place = np.array(fitted.at) + line.d * (s - fitted.s)
    return Fit(tuple(place.round(5).tolist()), fitted.angle, line, s,
               fitted.half, True)


def size_of(link, kind: int | None) -> tuple:
    """The sides of a column of the type ``kind``."""
    if kind is None:
        return (0.2, 0.2)
    section = bim_types.read(link, kind)["params"].get("section") or {}
    for size in section.values():
        if isinstance(size, dict):
            wide = (size.get("width") or size.get("diameter")
                    or size.get("flange_width"))
            deep = size.get("depth") or size.get("height") or wide
            if wide:
                return (float(wide), float(deep))
    return (0.2, 0.2)
