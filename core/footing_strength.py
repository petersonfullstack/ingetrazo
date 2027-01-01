# SPDX-License-Identifier: GPL-3.0-or-later
"""The strength of foundations: what the ground gives back under a footing of
any outline (NBR 6122:2022, 7.6), the bending of the footing by the section of
CEB-70, caps on piles by struts and ties (Blévot, in P. S. Bastos,
*Blocos de Fundação*; NBR 6118, 22.7) and the pile
itself (NBR 6122, Table 4). A moment ``mx`` pushes the side of the greater x
down, ``my`` that of the greater y. kN and m."""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import shapely
from shapely.geometry import Point, Polygon

from core import nbr6118 as code
from core.nbr6118 import MPA, Concrete

#: How far within the column the section of the moment is, of its side.
WITHIN = .15
#: The arm of the forces in a footing, of its depth.
ARM = .85
#: The struts of a cap are between these angles, degrees; steeper ones count
#: as the steepest.
FLAT, STEEP = 40.0, 55.0
#: What the struts take, of fcd, at the column and over the pile, by how many
#: piles there are (Blévot, in Bastos, *Blocos*), and what is lost of it with time.
STRUTS = {1: (1.0, 1.0), 2: (1.4, 1.4), 3: (1.75, 1.75), 4: (2.1, 2.1),
          5: (2.6, 2.1)}
LASTS = .95
#: What Blévot's tests ask of the tie over two piles, over the theory (in
#: Bastos, *Blocos*).
TWO = 1.15
#: Piles cast in the ground (NBR 6122:2022, Table 4): the least ratio of
#: steel, the metres of it from the head (0: the whole pile) and the stress
#: under which none is needed but to tie it to the cap (0: always needed).
PILE_BARS = {
    "auger": (.004, 4.0, 6 * MPA), "bored_dry": (.004, 2.0, 5 * MPA),
    "bored_fluid": (.004, 4.0, 6 * MPA), "strauss": (.004, 2.0, 5 * MPA),
    "franki": (.004, 0.0, 0.0), "caisson": (.004, 3.0, 5 * MPA),
    "root": (.004, 0.0, 0.0), "micro": (.004, 0.0, 0.0),
    "hollow_auger": (.004, 0.0, 0.0)}
#: Of sliding, overturning and uplift (6.2.1.1.2): over the weight that
#: helps, over the strength of the ground, on what pushes.
HELPS, GROUND, PUSHES = 1.2, 1.4, 1.4


# ---- the ground --------------------------------------------------------------------------

def spread(shape) -> np.ndarray:
    """``1, x, y`` by ``1, x, y`` integrated over a polygon."""
    out = np.zeros((3, 3))
    for part in shapely.get_parts(shape):
        if part.geom_type != "Polygon" or part.is_empty:
            continue
        for ring, sign in ((part.exterior, 1), *(
                (r, -1) for r in part.interiors)):
            at = np.array(ring.coords)
            x, y = at[:-1, 0], at[:-1, 1]
            u, v = at[1:, 0], at[1:, 1]
            c = x * v - u * y
            one = np.array([
                [c.sum() / 2, (c * (x + u)).sum() / 6,
                 (c * (y + v)).sum() / 6],
                [0, (c * (x * x + x * u + u * u)).sum() / 12, (c * (
                    x * v + 2 * x * y + 2 * u * v + u * y)).sum() / 24],
                [0, 0, (c * (y * y + y * v + v * v)).sum() / 12]])
            out += sign * (1 if c.sum() > 0 else -1) * one
    return out + np.triu(out, 1).T


@dataclass(frozen=True)
class Pressure:
    """What the ground gives back under a base, a plane that never pulls."""

    base: Polygon
    #: Of the plane ``a + b·x + c·y``.
    plane: np.ndarray
    #: The part of the base that presses.
    pressed: object

    def at(self, x, y):
        return np.maximum(self.plane @ np.array(
            [np.ones_like(np.asarray(x, float)), x, y]), 0.0)

    @property
    def most(self) -> float:
        at = np.array(self.base.exterior.coords)
        return float(self.at(*at.T).max())

    @property
    def part(self) -> float:
        """How much of the base presses."""
        return self.pressed.area / self.base.area

    def over(self, region) -> np.ndarray:
        """The force on a part of the base and its moments, ``n, n·x,
        n·y``."""
        return spread(region.intersection(self.pressed)) @ self.plane


def pressure(base: Polygon, n: float, mx: float = 0.0,
             my: float = 0.0) -> Pressure | None:
    """Under a force ``n`` and the moments ``mx`` and ``my`` about the origin;
    None when it falls out of the base."""
    if n <= 0 or not base.convex_hull.contains(Point(mx / n, my / n)):
        return None
    want = np.array([n, mx, my])
    plane = np.linalg.solve(spread(base), want)
    # Newton on the plane: its slope is that of the part that presses.
    for _ in range(60):
        on = _where(base, plane)
        if on.is_empty:
            return None
        about = spread(on)
        off = want - about @ plane
        if np.abs(off).max() < 1e-7 * max(n, 1.0):
            return Pressure(base, plane, on)
        step = np.linalg.solve(about + np.eye(3) * 1e-12, off)
        size, now = 1.0, np.abs(off).max()
        while size > 1e-3:
            tried = plane + size * step
            left = want - spread(_where(base, tried)) @ tried
            if np.abs(left).max() < now:
                break
            size /= 2
        plane = plane + size * step
    return None


def _where(base: Polygon, plane) -> object:
    """The part of the base where the plane presses."""
    a, b, c = plane
    slope = math.hypot(b, c)
    # Almost even, it is nothing only far away.
    if slope < 1e-12 or abs(a) / slope > 500:
        return base if a > 0 else Polygon()
    way, far = np.array((b, c)) / slope, 1e3
    at = -a / slope * way
    side = np.array((-way[1], way[0]))
    return base.intersection(Polygon([
        at - side * far, at + side * far, at + side * far + way * far,
        at - side * far + way * far]))


def beyond(base: Polygon, way, at: float) -> object:
    """The part of a base past ``at`` along ``way``."""
    way = np.asarray(way, float)
    side, far = np.array((-way[1], way[0])), 1e3
    p = way * at
    return base.intersection(Polygon([
        p - side * far, p + side * far, p + side * far + way * far,
        p - side * far + way * far]))


@lru_cache(maxsize=8192)
def _past(pressed, u: float, v: float, at: float) -> np.ndarray:
    """:func:`spread` of what presses past a section: of a base that presses
    whole, the same under every combination."""
    return spread(beyond(pressed, (u, v), at))


def bending(under: Pressure, way, at: float) -> tuple:
    """The shear and the moment the ground gives at the section ``at`` along
    ``way``, of what is past it."""
    n, x, y = _past(under.pressed, float(way[0]), float(way[1]), float(
        at)) @ under.plane
    return n, x * way[0] + y * way[1] - n * at


def rigid(h: float, side: float, column: float) -> bool:
    """Whether a footing is stiff along one way (22.6.1)."""
    return h >= (side - column) / 3 - 1e-6


def tie(m, d, steel: str = "CA-50"):
    """The steel of a stiff footing for the moment ``m``."""
    return m / (ARM * d * code.fyd(steel))


# ---- beams of the foundation ---------------------------------------------------------------

def along(x, loads=(), points=()) -> tuple:
    """The shear and the moment (that pulls the bottom) of a beam at the
    places ``x``: ``loads`` are ``(from, to, q)`` up, ``points`` are ``(where,
    force)`` up."""
    x = np.asarray(x, float)
    v, m = np.zeros_like(x), np.zeros_like(x)
    for a, b, q in loads:
        run = np.clip(x, a, b) - a
        v += q * run
        m += q * run * (x - a - run / 2)
    for a, p in points:
        v += np.where(x > a, p, 0.0)
        m += p * np.maximum(x - a, 0.0)
    return v, m


# ---- caps on piles ---------------------------------------------------------------------------

def shared(piles, n: float, mx: float = 0.0, my: float = 0.0) -> np.ndarray:
    """What each pile takes; the moments are about the middle of them."""
    at = np.asarray(piles, float)
    at = at - at.mean(0)
    out = np.full(len(at), n / len(at))
    # Their own axes, for groups that are not square to x and y.
    about = at.T @ at
    m = np.array((mx, my))
    if np.abs(m).max() > 0:
        turn = np.linalg.pinv(about, rcond=1e-9)
        if np.abs(about @ turn @ m - m).max() > 1e-6 * np.abs(m).max():
            raise Unheld
        out = out + at @ turn @ m
    return out


class Unheld(ValueError):
    """The piles in a row, or alone, do not take a moment across them."""


@dataclass(frozen=True)
class Struts:
    """The struts and the ties of a cap."""

    #: Of each pile, degrees, None right under the column.
    angles: tuple
    #: The bands of bars: ``(pile, pile, force)``.
    ties: tuple
    #: The most pressed strut at the column and over a pile.
    column: float
    pile: float


def _from(column: Polygon, piles: np.ndarray) -> np.ndarray:
    """Where in the column the strut to each pile starts: the middle of the
    part of it that is nearest that pile."""
    x0, y0, x1, y1 = column.bounds
    k = (np.arange(60) + .5) / 60
    xs, ys = np.meshgrid(x0 + (x1 - x0) * k, y0 + (y1 - y0) * k)
    at = np.c_[xs.ravel(), ys.ravel()]
    at = at[shapely.contains_xy(column, *at.T)]
    c = np.array(column.centroid.coords[0])
    way = piles - c
    long = np.hypot(*way.T)
    out = np.tile(c, (len(piles), 1))
    around = np.flatnonzero(long > 1e-3)
    if not len(around):
        return out
    turn = np.exp(1j * np.angle((at - c) @ (1, 1j)))[:, None] / np.exp(
        1j * np.angle(way[around] @ (1, 1j)))
    off = np.abs(np.angle(turn))
    near = off.min(1)
    most = .25 * math.sqrt(column.area) if len(around) > 4 else math.inf
    for k, n in enumerate(around):
        mine = at[off[:, k] < near + 1e-6]
        if len(mine):
            go = mine.mean(0) - c
            size = np.hypot(*go)
            out[n] = c + go * min(1.0, most / max(size, 1e-9))
    return out


def struts(piles, forces, column: Polygon, d: float, wide: float,
           top: float | None = None) -> Struts:
    """Of a cap over ``piles`` ``wide`` across, ``d`` deep to its ties.
    ``top``: the force of the column, when the piles take more than it."""
    at, forces = np.asarray(piles, float), np.asarray(forces, float)
    start = _from(column, at)
    go = at - start
    run = np.hypot(*go.T)
    c = np.array(column.centroid.coords[0])
    angles = np.where(run > 1e-3, np.degrees(np.arctan2(d, run)), 90.0)
    # Steeper than the steepest: no deeper than that.
    z = np.minimum(d, np.maximum(run, 1e-9) * math.tan(math.radians(STEEP)))
    push = forces[:, None] * go / z[:, None] * (run > 1e-3)[:, None]
    sine = np.sin(np.radians(np.minimum(angles, STEEP))) ** 2
    middle = np.hypot(*(at - c).T) < 1e-3
    sine = np.where(middle, 1.0, sine)
    n = forces.sum() if top is None else top
    slant = sine[~middle].min() if (~middle).any() else 1.0
    return Struts(
        tuple(None if m else float(a) for m, a in zip(middle, angles)),
        tuple(_ties(at, push, c, middle)), n / (column.area * slant),
        float((forces / (math.pi * wide ** 2 / 4 * sine)).max()))


def _ties(at, push, c, middle) -> list:
    """The pushes of the struts held by bands from pile to pile."""
    out = [k for k in range(len(at)) if not middle[k]]
    if not out:
        return []
    hull = shapely.MultiPoint(at[out]).convex_hull
    if hull.geom_type == "LineString" or hull.area < 1e-6:
        way = at[out[-1]] - at[out[0]]
        way = way / np.hypot(*way)
        order = sorted(out, key=lambda k: float(at[k] @ way))
        return _row(order, push @ way, at @ way, float(c @ way))
    ring = np.array(hull.exterior.coords)[:-1]
    corners = [min(out, key=lambda k: float(np.hypot(*(at[k] - p))))
               for p in shapely.get_coordinates(hull.simplify(1e-6))[:-1]]
    if len(set(corners)) == len(out):
        ties: dict = {}
        for k, n in enumerate(corners):
            before, after = corners[k - 1], corners[(k + 1) % len(corners)]
            ways = np.array([at[n] - at[o] for o in (before, after)]).T
            ways = ways / np.hypot(*ways)
            # What pushes the pile out pulls the two bands it holds.
            for o, f in zip((before, after), np.linalg.solve(
                    ways, push[n])):
                key = (min(n, o), max(n, o))
                ties[key] = max(ties.get(key, 0.0), float(f))
        return [(a, b, f) for (a, b), f in ties.items()]
    # Rows and columns: each a band.
    way = ring[1] - ring[0]
    way = way / np.hypot(*way)
    ties = []
    for w in (way, np.array((-way[1], way[0]))):
        side = np.array((-w[1], w[0]))
        rows: dict = {}
        for k in range(len(at)):
            rows.setdefault(round(float(at[k] @ side), 2), []).append(k)
        for some in rows.values():
            order = sorted(some, key=lambda k: float(at[k] @ w))
            if len(order) > 1:
                ties += _row(order, push @ w, at @ w, float(c @ w))
    return ties


def _row(order, push, u, middle) -> list:
    """A band along a row of piles: the pushes add up towards the column."""
    out = []
    for a, b in zip(order, order[1:]):
        left = -sum(push[k] for k in order if u[k] <= u[a] + 1e-9
                    and u[k] < middle)
        right = sum(push[k] for k in order if u[k] >= u[b] - 1e-9
                    and u[k] > middle)
        out.append((a, b, float(max(left, right, 0.0))))
    return out


def strut_most(concrete: Concrete, piles: int) -> tuple:
    """What the struts take at the column and over a pile."""
    top, foot = STRUTS[min(piles, 5)]
    return LASTS * top * concrete.fcd, LASTS * foot * concrete.fcd


# ---- the pile -----------------------------------------------------------------------------------

def pile_takes(wide: float, grade: float, gamma: float, steel: float = 0.0,
               round_: bool = True) -> float:
    """What a pile takes pressed, worked out as a column without
    eccentricity (NBR 6122, 8.6.3), kN."""
    area = math.pi * wide ** 2 / 4 if round_ else wide ** 2
    return .85 * grade * MPA / gamma * (area - steel) + min(
        code.fyd("CA-50"), .002 * code.E_S) * steel


def pile_steel(kind: str, wide: float, force: float, grade: float,
               gamma: float) -> tuple:
    """``(steel, metres from the head)`` a pile cast in the ground asks for
    under the design ``force``; the whole pile when it is 0."""
    ratio, long, bare = PILE_BARS[kind]
    area = math.pi * wide ** 2 / 4
    plain = pile_takes(wide, grade, gamma)
    if force <= plain:
        return ratio * area, long if not bare or \
            force / 1.4 / area <= bare else 0.0
    per = min(code.fyd("CA-50"), .002 * code.E_S) \
        - .85 * grade * MPA / gamma
    return max((force - plain) / per, ratio * area), 0.0
