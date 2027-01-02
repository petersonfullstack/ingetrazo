# SPDX-License-Identifier: GPL-3.0-or-later
"""The stirrups and the ties of a rectangular column, in its section: one
closed stirrup round all its bars or two that lap, and what holds the bars
between the corners against buckling (NBR 6118, 18.2.4): hooked ties in S, at
135° or at 180°, closed ones, loops round a few bars and a diamond. Every
shape is a line through the middle of the bar, in metres from the middle of
the section: x across its width, y along its depth."""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

from core import nbr6118 as code

#: How a tie holds a bar at each end.
FORMS = {"hooks": "Hooks of 135° and 180°", "135": "Hooks of 135°",
         "180": "Hooks of 180°", "S": "In S", "closed": "Closed"}
#: Which of the bars between the corners are tied: every one, one in so many,
#: or those alone that the code asks for (0).
EACH = {1: "Every bar", 2: "One in 2", 3: "One in 3", 4: "One in 4",
        5: "One in 5",
        0: "Only those the code asks for"}
#: Bars nearer than this to a line of bars are in it.
LINE = .012
#: The limits of each way to tie, over which the criteria may say others.
#: Two stirrups that lap: from what ratio of the sides, for what long sides,
#: how long one may be, and how much they lap: at the least, at the most, and
#: that as a part of the one they make. A loop inside the other one: its least
#: side and the bars within its side. A diamond: the most of the ratio of the
#: sides, and the sides it is for.
LIMITS = {"over": {"ratio": 2.0, "from": .40, "to": 1.50, "long": 1.00,
                   "least": .20, "most": .50, "part": 2 / 3},
          "loops": {"side": .15, "bars": 3},
          "diamond": {"ratio": 1.25, "from": .40, "to": 1.20}}


def limits(rules: dict, kind: str) -> dict:
    return {**LIMITS[kind], **(rules.get("limits") or {}).get(kind, {})}


@dataclass(frozen=True)
class Shape:
    """One bent bar: ``main`` for what goes round the corners, ``free`` for
    one the user put besides."""

    points: tuple
    closed: bool
    main: bool = False
    free: bool = False

    @property
    def long(self) -> float:
        p = np.array([*self.points, *(self.points[:1] if self.closed
                                      else ())])
        return float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum())

    def drawn(self, t: float) -> list:
        """Its line with the hooks that close it at its first corner."""
        if not self.closed:
            return [*self.points]
        p = np.array(self.points)
        into = p.mean(0) - p[0]
        # Along it, when it is no wider than the bars it goes round.
        way = np.where(np.abs(into) < .025, 0.0, np.sign(into))
        way = way / np.linalg.norm(way)
        tip = p[0] + way * (t + code.stirrup_tail(t, 135))
        beside = np.array((-way[1], way[0])) * t
        return [tuple(tip), *self.points, self.points[0], tuple(tip + beside)]


def read(points, closed: bool) -> Shape:
    """The shape of a bar of the model, its points across the section."""
    p = [tuple(float(v) for v in q[:2]) for q in np.asarray(points, float)]
    if not closed and len(p) > 5 and math.dist(p[1], p[-2]) < .004:
        return Shape(tuple(p[1:-2]), True)
    return Shape(tuple(p), closed)


def legs(shapes, way: int) -> int:
    """How many legs take a shear along x (0) or y (1): the fewest that any
    cut across the section meets, as of two stirrups that lap one alone is in
    most of it, and the short side of a loop in none of it."""
    rows = []
    for s in shapes:
        p = np.array([*s.points, *(s.points[:1] if s.closed else ())])
        for a, b in zip(p, p[1:]):
            long = abs(b[way] - a[way])
            if long > .05 and abs(b[1 - way] - a[1 - way]) < .35 * long:
                rows.append(sorted((a[way], b[way])))
    if not rows:
        return 0
    low, high = min(r[0] for r in rows), max(r[1] for r in rows)
    a, b = np.array(rows).T[:, :, None]
    x = np.linspace(low + .1 * (high - low), high - .1 * (high - low), 33)
    return int(((a <= x) & (x <= b)).sum(0).min())


def level(spots, d: float | None = None) -> np.ndarray:
    """The bars ``spots``, rows of ``x, y`` and their area, as if all were as
    thick as ``d``, the thickest of them: those at a side touch the same
    stirrup, and stand there in one line."""
    rows = np.asarray(spots, float)
    p = rows[:, :2].copy()
    if rows.shape[1] < 3:
        return p
    own = np.sqrt(4 * rows[:, 2] / math.pi)
    d = float(own.max()) if d is None else d
    out = np.abs(p) + own[:, None] / 2
    edge = out.max(0)
    near = out > edge - .004
    return np.where(near, np.sign(p) * (edge - d / 2), p)


def holds(shapes, spots, reach: float) -> np.ndarray:
    """Which of the bars ``spots``, rows of ``x, y`` and their area, the
    ``shapes`` keep from buckling: those at the corners of what is closed and
    those near them, and those a tie goes round."""
    rows = np.asarray(spots, float)
    d = float(np.sqrt(4 * rows[:, 2].max() / math.pi))
    p = level(rows)
    out, at = np.zeros(len(p), bool), []
    for s in shapes:
        q = np.array(s.points)
        if s.closed:
            near = np.linalg.norm(p[:, None] - q[None], axis=2).min(1)
            at += [v for v, n in zip(p, near) if n < d * 1.5 + .012]
        else:
            # Its ends stand at the bars, or its hooks go round them.
            ends = q if len(q) == 2 else np.array([
                (q[1] + q[2]) / 2, (q[-2] + q[-3]) / 2])
            out |= np.linalg.norm(p[:, None] - ends[None], axis=2).min(
                1) < max(.02, d)
    return out | held(p, at, reach) if at else out


def corners(spots) -> np.ndarray:
    """Which of the bars, rows of ``x, y`` and their area, stand at a
    corner."""
    p = np.abs(level(spots))
    return (p > p.max(0) - .005).all(1)


def held(spots, at, reach: float) -> np.ndarray:
    """Which of the bars ``spots`` are held by the corners of stirrups that
    stand ``at`` some of them: those no farther than 20 times the stirrup
    along a side, when no more than two are in that stretch (18.2.4)."""
    p = np.asarray(spots, float)[:, :2]
    c = np.asarray(at, float).reshape(-1, 2)
    if not len(c):
        return np.zeros(len(p), bool)
    way = p[None] - c[:, None]
    far, side = np.hypot(way[..., 0], way[..., 1]), np.abs(way).min(2)
    here = far < LINE
    along = ~here & (far <= reach + 1e-6)
    ahead = np.einsum("cki,coi->cko", way, way) > 0
    many = (ahead & (along & (side < .01))[:, None]).sum(2)
    return (here | along & (side <= .01) & (many <= 2)).any(0)


def _sides(p) -> list[tuple]:
    """The bars between the corners of the two sides across y and of the two
    across x: ``(way, the coordinate they stand at, [(where along, where
    the one in front of it is)])``."""
    far = np.abs(p).max(0)
    out = []
    for way in (0, 1):
        low = [k for k in range(len(p)) if p[k, 1 - way] < -far[1 - way]
               + LINE and abs(p[k, way]) < far[way] - LINE]
        out.append((way, sorted(float(p[k, way]) for k in low)))
    return out


def chosen(at: list, each: int, free: float, need: list, far: float) -> list:
    """Which of the bars that stand ``at`` along a side, between corners at
    ``±far``, are tied: those of ``need``, one in ``each``, and as many more
    as leave none over ``free`` from one that is (0: any distance)."""
    if each == 1:
        return [True] * len(at)
    out = list(need)
    if each:
        for k in range(len(at)):
            last = max((i for i in range(k) if out[i]), default=-1)
            if k - last >= each:
                out[k] = True
    while free:
        loose = [(min(abs(v - w) for w, t in zip(
            [-far, far, *at], [True, True, *out]) if t), k)
            for k, v in enumerate(at) if not out[k]]
        if not loose or max(loose)[0] <= free + 1e-6:
            break
        out[max(loose)[1]] = True
    return out


def _tie(a, b, form: str, r: float, t: float) -> Shape:
    """A tie from the bar at ``a`` to the one at ``b``, its line ``r`` from
    the middle of them."""
    a, b = np.array(a, float), np.array(b, float)
    u = (b - a) / max(np.linalg.norm(b - a), 1e-9)
    n = np.array((-u[1], u[0]))
    if form == "closed":
        return Shape(tuple(map(tuple, (
            a - u * r + n * r, a - u * r - n * r, b + u * r - n * r,
            b + u * r + n * r))), True)

    def hook(at, back, leg, angle: int) -> list:
        """Its tip, over the bar, and down on the side of its ``leg``."""
        over = at - back * r
        if angle == 180:
            turn, way = over - leg * r, back
        else:
            turn, way = over - leg * r * .41, (back - leg) / math.sqrt(2)
        return [turn + way * (r + code.stirrup_tail(t, angle)), turn,
                over + leg * r]
    first, second = {"135": (135, 135), "hooks": (135, 180)}.get(
        form, (180, 180))
    return Shape(tuple(map(tuple, (
        *hook(a, u, n, first), *hook(b, -u, -n if form == "S" else n, second)[
            ::-1]))), False)


def _ring(x0, x1, y0, y1, main=False) -> Shape:
    return Shape(((x0, y0), (x1, y0), (x1, y1), (x0, y1)), True, main)


def laid(size, spots, d: float, t: float, rules: dict, free=()
         ) -> list[Shape]:
    """What goes round the bars ``spots``, rows of ``x, y`` and their area, of
    a section of ``size`` at each level, by the ``rules`` of the criteria:
    ``d`` is the thickest of them and ``t`` the stirrup. ``free``: those the
    user wants besides, each by the numbers of its bars, two for a tie."""
    p = level(spots, d)
    far = np.abs(p).max(0)
    r = (d + t) / 2
    x, y = far + r
    shapes, at = [], []
    long = int(np.argmax(size))
    short, side = min(size), max(size)
    sides = dict(_sides(p))
    lap, wide = limits(rules, "over"), limits(rules, "diamond")
    cut = _lapping(sides[long], far[long], r, lap) if rules.get("over") \
        and side >= lap["ratio"] * short - 1e-6 and lap["from"] - 1e-6 \
        <= side <= lap["to"] + 1e-6 else None
    if cut:
        # Each goes from an end to a bar past the middle.
        for a, b in cut:
            shapes.append(_ring(a - r, b + r, -y, y, True) if long == 0
                          else _ring(-x, x, a - r, b + r, True))
            at += [(v, w) if long == 0 else (w, v) for v in (a, b)
                   for w in (-far[1 - long], far[1 - long])]
    else:
        shapes.append(_ring(-x, x, -y, y, True))
        at = [(sx * far[0], sy * far[1]) for sx in (-1, 1) for sy in (-1, 1)]
    if rules.get("diamond") and side <= wide["ratio"] * short + 1e-6 \
            and short >= wide["from"] - 1e-6 and side <= wide["to"] \
            + 1e-6 and all(any(abs(v) < LINE for v in s)
                           for s in sides.values()):
        k = r * math.sqrt(2)
        shapes.append(Shape(((0, -far[1] - k), (far[0] + k, 0), (
            0, far[1] + k), (-far[0] - k, 0)), True))
        at += [(0, -far[1]), (far[0], 0), (0, far[1]), (-far[0], 0)]
    reach = code.buckling_reach(t)
    ok = held(p, at, reach)
    for way, bars in sides.items():
        def spot(v, end, way=way):
            w = end * far[1 - way]
            return (v, w) if way == 0 else (w, v)

        def fine(v, which=ok):
            return all(any(np.hypot(*(q - spot(v, e))) < LINE and f
                           for q, f in zip(p, which)) for e in (-1, 1))
        # What a corner stands at needs no tie.
        bare = [v for v in bars if not any(np.hypot(*np.subtract(
            c, spot(v, -1))) < LINE for c in at)]
        picks = chosen(bare, int(rules.get("each", 1)), float(rules.get(
            "free", 0.0)), [not fine(v) for v in bare], float(far[way]))
        tied = [v for v, on in zip(bare, picks) if on]
        if rules.get("loops"):
            tied = _loops(shapes, tied, bare, spot, r, way, reach,
                          limits(rules, "loops"))
        shapes += [_tie(spot(v, -1), spot(v, 1), rules.get("form", "hooks"),
                        r, t) for v in tied]
    for some in free:
        q = p[[k for k in some if k < len(p)]]
        if len(q) > 1:
            shapes.append(replace(_tie(q[0], q[1], rules.get(
                "form", "hooks"), r, t) if len(q) == 2 else _round(q, r),
                free=True))
    return shapes


def _round(q, r: float) -> Shape:
    """A closed stirrup round some bars, its sides as far from them as the
    others are."""
    import shapely
    ring = shapely.MultiPoint(q).convex_hull.buffer(r, join_style="mitre",
                                                    mitre_limit=2.0)
    return Shape(tuple(tuple(map(float, v)) for v in
                       ring.exterior.coords[:-1]), True)


def _lapping(at: list, far: float, r: float, lap: dict) -> tuple | None:
    """Where two stirrups that lap go from and to along the long side; None
    when no bars of it serve."""
    whole = 2 * (far + r)
    best = None
    for a in at:
        for b in at:
            over = b - a + 2 * r
            one = max(b + far, far - a) + 2 * r
            if b <= a or one > lap["long"] + 1e-6 or over < lap["least"] \
                    - 1e-6 or over > min(lap["most"], lap["part"] * whole
                                         ) + 1e-6:
                continue
            uneven = abs(a + b)
            if best is None or (uneven, over) < best[0]:
                best = (uneven, over), ((-far, b), (a, far))
    return best and best[1]


def _loops(shapes: list, tied: list, bars: list, spot, r: float, way: int,
           reach: float, of: dict) -> list:
    """Closed loops round neighbours of a side, two of the tied ones at the
    corners of each and the ones between them near enough; what is left for
    ties."""
    left, rest = list(tied), []
    while left:
        a = left.pop(0)
        b = next((v for v in reversed(left) if v - a + 2 * r >= of[
            "side"] - 1e-6 and sum(a - 1e-6 <= w <= v + 1e-6 for w in bars
                                   ) <= of["bars"] and all(
            min(w - a, v - w) <= reach for w in left if w <= v)), None)
        if b is None:
            rest.append(a)
            continue
        end = abs(spot(a, 1)[1 - way]) + r
        shapes.append(_ring(a - r, b + r, -end, end) if way == 0
                      else _ring(-end, end, a - r, b + r))
        left = [v for v in left if v > b + 1e-6]
    return rest
