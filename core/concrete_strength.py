# SPDX-License-Identifier: GPL-3.0-or-later
"""What a section of reinforced concrete resists, by NBR 6118:2023 with its
Amendment 1 of 2026: bending, axial force with bending both ways, shear and
torsion, and how it cracks and sags in service. Pure numbers, metres, kN,
kNm and kN/m²; each function names its clause. The tests hold them against the
worked examples of P. S. Bastos (Unesp Bauru, 2023 and 2024).

A moment is taken by its size here: which face it pulls is the caller's."""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import cached_property, lru_cache

import numpy as np

from core import nbr6118 as code
from core.nbr6118 import E_S, MPA, Concrete

#: Strains of the concrete and the most of the steel (8.2.10.1, 17.2.2).
PEAK, CRUSHED, PULLED = .002, .0035, .010
#: The block of stresses: its depth over that of the neutral axis and its
#: stress over fcd (17.2.2 e).
BLOCK, STRESS = .8, .85
#: The deepest neutral axis of a beam or a slab, x/d (14.6.4.3).
DEEPEST = .45
#: The most a stirrup is counted on, kN/m² (17.4.2.2 b).
MOST_STIRRUP = 435 * MPA


def neutral_most(kept: float = 1.0) -> float:
    """The deepest neutral axis where the moment was brought down to the
    part ``kept`` of it (14.6.4.3)."""
    return DEEPEST if kept >= 1 - 1e-9 else min((kept - .44) / 1.25, DEEPEST)


def flexure(concrete: Concrete, fy: float, m, width, d, *, d2=.04,
            flange: tuple | None = None, most=DEEPEST, n=0.0,
            arm=0.0) -> tuple:
    """The steel a moment asks for: ``(pulled, pressed, x/d)`` (17.2.2,
    14.6.4.3). Everything may be an array. ``flange`` is the width and the
    depth of a pressed flange; ``n`` an axial force that pulls, ``arm`` from
    the middle of the section to the pulled steel. Past ``most`` pressed
    steel ``d2`` deep takes the rest."""
    wide, thick = flange if flange else (width, 0.0)
    m, n, width, d, d2, wide, thick, most, arm = np.broadcast_arrays(*(
        np.asarray(v, float) for v in (m, n, width, d, d2, wide, thick, most,
                                       arm)))
    thick = np.where(wide > width, thick, 0.0)
    wide = np.where(thick > 0, wide, width)
    stress = STRESS * concrete.eta * concrete.fcd
    about = m - n * arm

    def depth(moment, b):
        return d - np.sqrt(np.maximum(d * d - 2 * np.maximum(moment, 0)
                                      / (stress * b), 0.0))
    wings = stress * (wide - width) * thick
    lift = wings * (d - thick / 2)
    y = depth(about, wide)
    web = (y > thick) & (thick > 0)
    y = np.where(web, depth(about - lift, width), y)
    # What the concrete cannot take at all: as deep as it gets.
    y = np.where(about - np.where(web, lift, 0.0) > stress * np.where(
        web, width, wide) * d * d / 2, d, y)
    limit = BLOCK * most * d
    over = y > limit + 1e-12
    y = np.minimum(y, limit)
    web = web & (y > thick)
    push = np.where(web, wings, 0.0) + stress * np.where(
        web, width, wide) * y
    takes = np.where(web, lift, 0.0) + stress * np.where(
        web, width, wide) * y * (d - y / 2)
    rest = np.where(over, np.maximum(about - takes, 0.0), 0.0)
    x = y / BLOCK
    strain = CRUSHED * np.maximum(x - d2, 1e-9) / np.maximum(x, 1e-9)
    pressed = rest / (np.minimum(E_S * strain, fy) * (d - d2))
    pulled = (push + rest / (d - d2) + n) / fy
    # Pulled all over: each face takes its part.
    whole = about < 0
    if whole.any():
        near = np.maximum((m + n * (d - arm - d2)) / (d - d2) / fy, 0.0)
        pulled = np.where(whole, near, pulled)
        pressed = np.where(whole, np.maximum(n / fy - near, 0.0), pressed)
        x = np.where(whole, 0.0, x)
    return np.maximum(pulled, 0.0), pressed, x / d


def least_moment(concrete: Concrete, modulus: float) -> float:
    """The least moment the pulled steel is worked out for (17.3.5.2.1);
    ``modulus`` is that of the gross section at the pulled face."""
    return .8 * modulus * concrete.fctk_high


# ---- a section, fibre by fibre ---------------------------------------------------------

@dataclass(frozen=True)
class Cut:
    """A section with its bars, about the middle of it: ``fibres`` rows of
    ``x, y, area`` of concrete, ``bars`` of ``x, y, area`` of steel."""

    concrete: Concrete
    fy: float
    fibres: np.ndarray
    bars: np.ndarray
    corners: np.ndarray

    #: Ways the neutral axis is turned.
    TURNS = 72

    @classmethod
    def rectangle(cls, concrete, fy, w: float, h: float, bars,
                  cells: int = 12) -> Cut:
        a = (np.arange(cells) + .5) / cells - .5
        x, y = np.meshgrid(a * w, a * h)
        fibres = np.column_stack([x.ravel(), y.ravel(), np.full(
            cells * cells, w * h / cells ** 2)])
        corners = np.array([(sx * w / 2, sy * h / 2) for sx in (-1, 1)
                            for sy in (-1, 1)])
        return cls(concrete, fy, fibres, np.reshape(bars, (-1, 3)), corners)

    @classmethod
    def circle(cls, concrete, fy, diameter: float, bars) -> Cut:
        rings, r, rows = 12, diameter / 2, []
        for k in range(rings):
            a, b = r * k / rings, r * (k + 1) / rings
            many = max(6 * (2 * k + 1), 6)
            turn = (np.arange(many) + .5) * math.tau / many
            mean = 2 / 3 * (b ** 3 - a ** 3) / (b * b - a * a)
            rows.append(np.column_stack([
                mean * np.cos(turn), mean * np.sin(turn), np.full(
                    many, math.pi * (b * b - a * a) / many)]))
        turn = np.arange(72) * math.tau / 72
        return cls(concrete, fy, np.concatenate(rows), np.reshape(
            bars, (-1, 3)), r * np.column_stack([np.cos(turn),
                                                 np.sin(turn)]))

    @property
    def area(self) -> float:
        return float(self.fibres[:, 2].sum())

    @property
    def steel(self) -> float:
        return float(self.bars[:, 2].sum())

    @cached_property
    def presses(self) -> float:
        """What it takes pressed evenly."""
        stress = STRESS * self.concrete.eta * self.concrete.fcd
        return stress * (self.area - self.steel) + self.steel * min(
            self.fy, E_S * PEAK)

    @property
    def pulls(self) -> float:
        return self.steel * self.fy

    @cached_property
    def even(self) -> bool:
        """Whether it is the same on both sides of both axes: then a quarter
        of the way round tells it all."""
        def rows(sx, sy):
            return sorted(map(tuple, np.round(self.bars * (sx, sy, 1e4), 5)
                              + 0.0))
        return rows(1, 1) == rows(-1, 1) == rows(1, -1)

    @cached_property
    def surface(self) -> tuple:
        """``N`` (pressing), ``Mx`` and ``My`` for each turn of the neutral
        axis (rows) and each depth of it, from pulled to pressed all over.
        ``Mx`` presses the side of the positive x, ``My`` that of y."""
        turn = np.arange(self.TURNS // 4 + 1 if self.even else self.TURNS
                         ) * math.tau / self.TURNS
        way = np.stack([np.cos(turn), np.sin(turn)])
        top = (self.corners @ way).max(0)
        deep = top[:, None] - (self.bars[:, :2] @ way).T
        # The concrete hangs on the bars by the depth of the farthest alone.
        x, slope, n, mx, my = _pressed(
            self.concrete, self.fibres.tobytes(), self.corners.tobytes(),
            way.tobytes(), deep.max(1).round(6).tobytes())
        e = slope[:, :, None] * (x[:, :, None] - deep[:, None, :])
        s = (np.clip(E_S * e, -self.fy, self.fy) - _stress(self.concrete, e)
             ) * self.bars[:, 2]
        return n + s.sum(2), mx + s @ self.bars[:, 0], my + s @ self.bars[
            :, 1]

    def contour(self, n: float) -> np.ndarray:
        """The moments it resists with ``n`` pressing, all round: rows of
        ``Mx, My``; none when it does not take the force alone."""
        if not -self.pulls < n < self.presses:
            return np.zeros((0, 2))
        ns, mx, my = self.surface
        ns = np.maximum.accumulate(ns, 1)
        j = np.clip((ns < n).sum(1), 1, ns.shape[1] - 1)
        rows = np.arange(len(ns))
        low, high = ns[rows, j - 1], ns[rows, j]
        t = np.clip((n - low) / np.maximum(high - low, 1e-9), 0, 1)
        return np.column_stack([m[rows, j - 1] * (1 - t) + m[rows, j] * t
                                for m in (mx, my)])

    def used(self, n: float, mx: float, my: float) -> float:
        """How much of it the forces take: the moment over the one it resists
        that way with the same axial force, or the force alone over the most
        of it, whichever is more; over 1.0 it does not pass."""
        alone = n / self.presses if n >= 0 else -n / max(self.pulls, 1e-9)
        size = math.hypot(mx, my)
        if alone >= 1:
            return alone
        if size < 1e-9:
            return alone
        ring = self.contour(n)
        far = self._far(ring, mx, my)
        return max(size / far if far > 1e-9 else math.inf, alone)

    def used_all(self, n, mx, my) -> np.ndarray:
        """:meth:`used` of many forces at once."""
        n, mx, my = (np.asarray(v, float) for v in (n, mx, my))
        alone = np.where(n >= 0, n / self.presses, -n / max(self.pulls,
                                                            1e-9))
        size = np.hypot(mx, my)
        ns, ax, ay = self.surface
        ns = np.maximum.accumulate(ns, 1) + np.arange(ns.shape[1]) * 1e-9
        rings = np.stack([[np.interp(n, k, a) for k, a in zip(ns, m)]
                          for m in (ax, ay)])            # xy, turn, force
        if self.even:
            mx, my = np.abs(mx), np.abs(my)
        x, y = (np.where(size > 1e-9, v / np.maximum(size, 1e-9), u)
                for v, u in ((mx, 1.0), (my, 0.0)))
        along = rings[0] * x + rings[1] * y
        beside = rings[1] * x - rings[0] * y
        beside[np.abs(beside) < 1e-9 * (np.abs(rings).max() + 1)] = 0.0
        b, q = np.roll(beside, -1, 0), np.roll(along, -1, 0)
        with np.errstate(divide="ignore", invalid="ignore"):
            t = np.where(np.abs(beside - b) > 1e-12, beside / (beside - b),
                         0.0)
        at = np.where(beside * b <= 0, along + (q - along) * t, 0.0)
        far = np.maximum(at.max(0), 0.0)
        with np.errstate(divide="ignore", invalid="ignore"):
            bent = np.where(size > 1e-9, np.where(
                far > 1e-9, size / far, 10.0), 0.0)
        return np.where(alone >= 1, alone, np.maximum(np.minimum(
            bent, 10.0), alone))

    def pulled_with(self, n, mx, my) -> np.ndarray:
        """How much of its strength the bar pulled the most has, 0 to 1, by
        the equilibrium of the section with the bars there are."""
        n, mx, my = (np.atleast_1d(np.asarray(v, float)) for v in (n, mx,
                                                                   my))
        x, y, a = self.fibres.T
        u, v, b = self.bars.T
        # The strain and its two slopes, thousandths; a little stiffness
        # left keeps the step from running away.
        p = np.column_stack([n / (self.presses or 1.0), np.sign(mx) * 2.0,
                             np.sign(my) * 2.0])
        want = np.column_stack([n, mx, my])
        size = np.maximum(np.abs(want).max(1), 1.0)

        def forces(p):
            e = (p[:, :1] + p[:, 1:2] * x + p[:, 2:] * y) * 1e-3
            s = _stress(self.concrete, e)
            k = np.clip(e / PEAK, 0, 1)
            soft = STRESS * self.concrete.eta * self.concrete.fcd * 2 * (
                1 - k) / PEAK * (e > 0) + 1e3
            g = (p[:, :1] + p[:, 1:2] * u + p[:, 2:] * v) * 1e-3
            t = np.clip(E_S * g, -self.fy, self.fy)
            hard = np.where(np.abs(E_S * g) < self.fy, E_S, E_S * 1e-3)
            arms, bars = np.stack([np.ones_like(x), x, y]), np.stack(
                [np.ones_like(u), u, v])
            got = (s * a) @ arms.T + (t * b) @ bars.T
            slope = 1e-3 * (np.einsum("ck,ik,jk->cij", soft * a, arms, arms)
                            + np.einsum("ck,ik,jk->cij", hard * b, bars,
                                        bars))
            return got, slope, g
        got, slope, g = forces(p)
        off = np.abs(want - got).max(1)
        for _turn in range(80):
            if (off < 1e-3 * size).all():
                break
            step = np.linalg.solve(slope, (want - got)[..., None])[..., 0]
            part = np.ones(len(p))
            for _half in range(7):
                now = p + step * part[:, None]
                tried = forces(now)
                worse = np.abs(want - tried[0]).max(1) > off
                if not worse.any():
                    break
                part[worse] /= 2
            p = now
            got, slope, g = tried
            off = np.abs(want - got).max(1)
        out = np.clip(-E_S * g.min(1) / self.fy, 0, 1)
        # One that does not balance is past what it takes: all of it.
        return np.where(off < .01 * size, out, 1.0)

    def takes(self, n: float, way: tuple) -> float:
        """The moment it resists that way (a pair, along x and y)."""
        return self._far(self.contour(n), *way)

    def _far(self, ring, x: float, y: float) -> float:
        size = math.hypot(x, y)
        if self.even:
            x, y = abs(x), abs(y)
        return _reach(ring, x / size, y / size)


def _stress(concrete: Concrete, strain) -> np.ndarray:
    """Of the concrete, by the parabola and the straight line."""
    k = np.clip(strain / PEAK, 0.0, 1.0)
    return STRESS * concrete.eta * concrete.fcd * (1 - (1 - k) ** 2)


#: Depths of the neutral axis over the height: with all of it pulled, across
#: it, and beyond, to all of it pressed evenly.
_DEPTHS = np.concatenate([-1 / np.linspace(.02, 1.5, 10), np.linspace(
    -.6, 0, 6)[:-1], np.linspace(0, 1, 55), 1 / np.linspace(1, 0, 21)[1:-1],
    [1e6]])


def strains(h: np.ndarray, d: np.ndarray) -> tuple:
    """Of sections ``h`` high whose farthest bar is ``d`` deep, the depths of
    the neutral axis and the slopes of the strain (domains 1 to 5, Figure
    17.1): ``slope * (x - depth)``."""
    x = _DEPTHS[None, :] * h[:, None]
    with np.errstate(divide="ignore", invalid="ignore"):
        slope = np.where(
            x < CRUSHED / (CRUSHED + PULLED) * d[:, None],
            PULLED / (d[:, None] - x), np.where(
                x > h[:, None], PEAK / (x - 3 / 7 * h[:, None]),
                CRUSHED / x))
    return x, slope


@lru_cache(maxsize=512)
def _pressed(concrete, fibres: bytes, corners: bytes, way: bytes,
             far: bytes) -> tuple:
    """What the concrete of a section takes at each turn of the neutral axis
    and each depth of it, with the depths and the slopes of the strain
    (domains 1 to 5, Figure 17.1): ``slope * (x - depth)``."""
    fibres = np.frombuffer(fibres).reshape(-1, 3)
    way = np.frombuffer(way).reshape(2, -1)
    corners = np.frombuffer(corners).reshape(-1, 2)
    d = np.frombuffer(far)
    top = (corners @ way).max(0)
    h = top - (corners @ way).min(0)
    deep = top[:, None] - (fibres[:, :2] @ way).T
    x, slope = strains(h, d)
    c = _stress(concrete, slope[:, :, None] * (
        x[:, :, None] - deep[:, None, :])) * fibres[:, 2]
    return (x, slope, c.sum(2), c @ fibres[:, 0], c @ fibres[:, 1])


def _reach(ring: np.ndarray, x: float, y: float) -> float:
    """How far the ``ring`` round the origin, or a quarter of it, is the way
    ``(x, y)``; the farthest of its crossings, 0 when there is none."""
    if not len(ring):
        return 0.0
    along = ring @ (x, y)
    beside = ring @ (-y, x)
    beside[np.abs(beside) < 1e-9 * np.abs(ring).max()] = 0.0
    a, b = beside, np.roll(beside, -1)
    p, q = along, np.roll(along, -1)
    cross = a * b <= 0
    with np.errstate(divide="ignore", invalid="ignore"):
        t = np.where(np.abs(a - b) > 1e-12, a / (a - b), 0.0)
    at = p + (q - p) * t
    at = at[cross & (at > 0)]
    return float(at.max()) if len(at) else 0.0


# ---- shear --------------------------------------------------------------------------------

@dataclass(frozen=True)
class Shear:
    """How a beam ``width`` wide and ``d`` deep takes shear by the model I
    (17.4.2.2), or the model II with its struts turned ``angle`` degrees
    (17.4.2.3)."""

    concrete: Concrete
    width: float
    d: float
    angle: float = 45.0
    #: Whether it is by the model II.
    second: bool = False
    #: What axial compression adds to what the concrete takes, 1 to 2; 0 when
    #: it is pulled all over.
    boost: float = 1.0

    @property
    def cot(self) -> float:
        return 1 / math.tan(math.radians(self.angle if self.second else 45))

    @property
    def strut(self) -> float:
        """VRd2, what the pressed struts take."""
        v2 = 1 - self.concrete.grade / 250
        turn = math.radians(self.angle if self.second else 45)
        return .54 * v2 * self.concrete.fcd * self.width * self.d * math.sin(
            turn) ** 2 * self.cot

    @property
    def alone(self) -> float:
        """Vc0."""
        return .6 * self.concrete.fctd * self.width * self.d

    def concrete_takes(self, v):
        """Vc under the shear ``v``."""
        v = np.abs(np.asarray(v, float))
        first = np.full_like(v, self.alone)
        if self.second:
            first = np.where(v <= self.alone, self.alone, self.alone * np.clip(
                (self.strut - v) / (self.strut - self.alone), 0, 1))
        return first * self.boost

    def stirrups(self, v, steel: str):
        """Asw/s, m² on a metre with all the legs, for the shear ``v``."""
        v = np.abs(np.asarray(v, float))
        rest = np.maximum(v - self.concrete_takes(v), 0.0)
        return rest / (.9 * self.d * stirrup_stress(steel) * self.cot)

    def least(self, steel: str) -> float:
        """The least of them (17.4.1.1.1)."""
        return code.least_stirrups(self.concrete, steel) * self.width

    def takes(self, stirrups: float, steel: str) -> float:
        """The most shear with those stirrups, VRd3 or VRd2."""
        by_steel = stirrups * .9 * self.d * stirrup_stress(steel) * self.cot
        if not self.second:
            return min(self.alone * self.boost + by_steel, self.strut)
        # Vc falls as the shear grows: where the two meet.
        a, b = self.alone, self.strut
        fall = a * self.boost / (b - a)
        v = (by_steel + fall * b) / (1 + fall)
        return min(max(v, min(a * self.boost + by_steel, a)), b)

    def shift(self, v: float) -> float:
        """How far the diagram of moments goes along (17.4.2.2 c,
        17.4.2.3 c), for the most shear ``v`` of the span."""
        v, vc = abs(v), float(self.concrete_takes(v))
        if v <= vc:
            return self.d
        return min(max(self.d * v / (2 * (v - vc)) * self.cot, .5 * self.d),
                   self.d)


def stirrup_stress(steel: str) -> float:
    """fywd (17.4.2.2 b)."""
    return min(code.fyd(steel), MOST_STIRRUP)


def boost(n, m, area: float, modulus: float):
    """What the axial force does to Vc (17.4.2.2 b): ``n`` presses, worked
    out with the permanent loads at 1.0, and ``m`` is the most moment there;
    ``modulus`` is that of the section."""
    return np.minimum(1 + np.maximum(n, 0) / area * modulus / np.maximum(
        np.abs(m), 1e-9), 2.0)


# ---- torsion --------------------------------------------------------------------------------

@dataclass(frozen=True)
class Torsion:
    """The hollow section a rectangle takes torsion as (17.5.1.4)."""

    concrete: Concrete
    #: Its thickness, the area within the middle of its wall and the length
    #: around it; its sides.
    wall: float
    inside: float
    around: float
    sides: tuple
    angle: float = 45.0

    @classmethod
    def of(cls, concrete, width: float, height: float, corner: float,
           angle: float = 45.0, wall: float | None = None) -> Torsion:
        """``corner``: from the middle of the corner bar to the side."""
        thin = width * height / (2 * (width + height))
        if thin >= 2 * corner - 1e-9:
            t = thin if wall is None else min(max(wall, 2 * corner), thin)
            sides = (width - t, height - t)
        else:
            t = min(thin, width - 2 * corner)
            sides = (width - 2 * corner, height - 2 * corner)
        return cls(concrete, t, sides[0] * sides[1], 2 * sum(sides), sides,
                   angle)

    @property
    def tan(self) -> float:
        return math.tan(math.radians(self.angle))

    @property
    def strut(self) -> float:
        """TRd2 (17.5.1.5)."""
        v2 = 1 - self.concrete.grade / 250
        return .5 * v2 * self.concrete.fcd * self.inside * self.wall \
            * math.sin(2 * math.radians(self.angle))

    def leg(self, t, steel: str):
        """A90/s: of one leg of the stirrup, m² on a metre (17.5.1.6)."""
        return np.abs(t) * self.tan / (2 * self.inside * stirrup_stress(
            steel))

    def along(self, t, steel: str):
        """Asl/ue: of the bars along it, m² on a metre of the way round."""
        return np.abs(t) / (2 * self.inside * stirrup_stress(steel)
                            * self.tan)

    def least_along(self, steel: str) -> float:
        """The least of them (17.5.1.2)."""
        return .2 * self.concrete.fctm * self.wall / min(
            code.YIELD[steel], 500 * MPA)


# ---- in service --------------------------------------------------------------------------------

def cracking(concrete: Concrete, inertia: float, reach: float, form: str,
             *, for_sag: bool) -> float:
    """The moment that cracks a section (17.3.1): ``reach`` from its middle
    to the pulled face; ``form`` ``rect``, ``tee`` or ``foot`` (its flange
    pulled)."""
    alpha = {"rect": 1.5, "tee": 1.2, "foot": 1.3}[form]
    pulled = concrete.fctm if for_sag else concrete.fctk_low
    return alpha * pulled * inertia / reach


def cracked(width: float, d: float, pulled: float, ratio: float, *,
            pressed: float = 0.0, d2: float = .04,
            flange: tuple | None = None) -> tuple:
    """Its neutral axis and its inertia once cracked (stage II);
    ``ratio`` is that of the moduli of the steel and the concrete."""
    wide, thick = flange if flange and flange[0] > width else (width, 0.0)

    def solve(b, wings):
        k = ratio * (pulled + pressed) + wings * thick
        c = ratio * (pulled * d + pressed * d2) + wings * thick ** 2 / 2
        return (-k + math.sqrt(k * k + 2 * b * c)) / b
    x = solve(wide, 0.0)
    if thick and x > thick:
        x = solve(width, wide - width)
        i = width * x ** 3 / 3 + (wide - width) * (
            thick ** 3 / 12 + thick * (x - thick / 2) ** 2)
    else:
        i = wide * x ** 3 / 3
    return x, i + ratio * (pulled * (d - x) ** 2 + pressed * (x - d2) ** 2)


def stiffness(concrete: Concrete, m: float, cracks: float, gross: float,
              second: float) -> float:
    """The equivalent stiffness under the moment ``m`` (17.3.2.1.1)."""
    if abs(m) <= cracks:
        return concrete.ecs * gross
    k = (cracks / abs(m)) ** 3
    return min(concrete.ecs * (k * gross + (1 - k) * second),
               concrete.ecs * gross)


def creep(months: float) -> float:
    """ξ of Table 17.1."""
    return 2.0 if months >= 70 else .68 * .996 ** months * months ** .32


def grows(loaded: float, pressed: float = 0.0,
          months: float = 70.0) -> float:
    """αf, the part of the sag that comes with time (17.3.2.1.2): ``loaded``
    is the age at loading, months, ``pressed`` the ratio of the pressed
    steel."""
    return (creep(months) - creep(loaded)) / (1 + 50 * pressed)


def crack(diameter: float, steel: str, stress: float, around: float,
          concrete: Concrete) -> float:
    """wk, m (17.3.3.2): ``stress`` of the bar in service, ``around`` the
    ratio of the steel to the concrete it holds (Acri)."""
    bond = code.BOND[steel]
    k = diameter / (12.5 * bond) * stress / E_S
    return k * min(3 * stress / concrete.fctm, 4 / around + 45)


#: The widest crack by the class of aggressiveness, m (Table 13.4).
WIDEST = {1: .4e-3, 2: .3e-3, 3: .3e-3, 4: .2e-3}


# ---- columns ----------------------------------------------------------------------------------

def least_first(n: float, h: float) -> float:
    """The least first-order moment (11.3.3.4.3)."""
    return n * (.015 + .03 * h)


def end_factor(a: float, b: float, least: float,
               free: bool = False) -> float:
    """αb (15.8.2): ``a`` the larger end moment, ``b`` the other, of the same
    sign when both pull the same face."""
    if free or abs(a) <= least + 1e-12:
        return 1.0
    return min(max(.6 + .4 * b / a, .4), 1.0)


def slender_from(eccentricity: float, h: float, factor: float) -> float:
    """λ1 (15.8.2)."""
    return min(max((25 + 12.5 * eccentricity / h) / factor, 35.0), 90.0)


def curvature(n: float, h: float, area: float, concrete: Concrete) -> float:
    """1/r at the critical section (15.8.3.3.2)."""
    v = n / (area * concrete.fcd)
    return min(.005 / (h * (v + .5)), .005 / h)


def second_order(n: float, first: float, h: float, area: float,
                 length: float, slender: float, concrete: Concrete, *,
                 by: str = "curvature") -> float:
    """The whole moment of a slender column whose first-order one is
    ``first`` (αb·M1d,A, its least at least): by the approximate curvature
    (15.8.3.3.2) or, of a rectangle, the approximate ``stiffness`` κ
    (15.8.3.3.3)."""
    if by == "curvature":
        return first + n * length ** 2 / 10 * curvature(
            n, h, area, concrete)
    a = 5 * h
    b = h * h * n - n * length ** 2 / 320 - 5 * h * first
    c = -n * h * h * first
    return (-b + math.sqrt(b * b - 4 * a * c)) / (2 * a)
