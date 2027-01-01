# SPDX-License-Identifier: GPL-3.0-or-later
"""What a bar bent from a thin sheet resists, by NBR 14762:2010: channels with
and without lips, zeds and hats, by the direct strength method (Annex C). How
the sheet buckles by itself — locally, and with its flanges turning with their
lips — is found by finite strips, the analysis of elastic stability the code
asks for (C.2). Metres, kN, kNm and kN/m²; each function names its clause.

Of a section ``x`` is the axis across its height and ``y`` the one along it."""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import cached_property, lru_cache

import numpy as np
from shapely import affinity
from shapely.geometry import LineString, Polygon

from core.i18n import tr
from core.steel_strength import E, G, MPA, Profile, Unfit, _sums, sectorial

CODE = "NBR 14762, "
#: Of what yields or bends, of what is pressed, and of a web crushed.
BENT, PRESSED, CRUSHED = 1.10, 1.20, 1.35
POISSON = .3
SHAPES = ("cold_u", "cold_lipped_u", "cold_z", "cold_hat")
#: fy and fu of thin sheets, MPa (Table 1 and 4.2).
STEELS = {"CF-26": (260, 400), "CF-28": (280, 440), "CF-30": (300, 490),
          "F-32 / Q-32": (310, 410), "F-35 / Q-35": (340, 450),
          "CFR 400": (250, 380), "CFR 500": (310, 450),
          "ZAR 250": (250, 360), "ZAR 280": (280, 380), "ZAR 320": (320, 390),
          "ZAR 345": (345, 430), "ZAR 400": (400, 450),
          "SAE 1008 / 1010": (180, 300)}


@dataclass(frozen=True)
class Cold(Profile):
    """A section bent from a sheet ``tw`` thick, with the inner radius ``r`` of
    its bends and the lips ``lip``, turned ``angle`` degrees from the
    flange."""

    lip: float = 0.0
    angle: float = 90.0

    @cached_property
    def folds(self) -> np.ndarray:
        """The corners of its middle line, from one tip to the other, without
        the roundness of the bends."""
        t, h = self.tw, self.d - self.tw
        b = self.b - t / 2
        if self.shape == "cold_hat":
            w, lip = (self.b - t) / 2, self.lip - t / 2
            return np.array([(-w - lip, -h / 2), (-w, -h / 2), (-w, h / 2),
                             (w, h / 2), (w, -h / 2), (w + lip, -h / 2)])
        if not self.lip:
            top, low = [(b, h / 2)], [(b, -h / 2)]
        else:
            b -= t / 2
            lip, a = self.lip - t / 2, math.radians(self.angle)
            go = lip * math.cos(a), lip * math.sin(a)
            top = [(b + go[0], h / 2 - go[1]), (b, h / 2)]
            low = [(b, -h / 2), (b + go[0], -h / 2 + go[1])]
        side = -1 if self.shape == "cold_z" else 1
        return np.array([*top, (0, h / 2), (0, -h / 2), *(
            (side * x, y) for x, y in low)])

    @cached_property
    def line(self) -> np.ndarray:
        """The middle line with its bends."""
        at, r = self.folds, self.r + self.tw / 2
        out = [at[0]]
        for p, q, s in zip(at, at[1:], at[2:]):
            u, v = (p - q) / math.dist(p, q), (s - q) / math.dist(s, q)
            half = math.acos(float(np.clip(u @ v, -1, 1))) / 2
            cut = r / math.tan(half)
            way = (u + v) / np.linalg.norm(u + v)
            c = q + way * r / math.sin(half)
            a, b = q + u * cut - c, q + v * cut - c
            turn = math.atan2(a[0] * b[1] - a[1] * b[0], float(a @ b))
            for k in range(9):
                w = turn * k / 8
                out.append(c + np.array((
                    a[0] * math.cos(w) - a[1] * math.sin(w),
                    a[0] * math.sin(w) + a[1] * math.cos(w))))
        return np.array([*out, at[-1]])

    @cached_property
    def outline(self) -> Polygon:
        raw = LineString(self.line).buffer(
            self.tw / 2, cap_style="flat", join_style="mitre")
        a, sx, sy = _sums(raw)[:3]
        return affinity.translate(raw, -sx / a, -sy / a)

    @cached_property
    def j(self) -> float:
        return float(LineString(self.line).length) * self.tw ** 3 / 3

    @cached_property
    def ixy(self) -> float:
        return self._all[5]

    @cached_property
    def _warps(self) -> tuple:
        """The shear centre from the centroid and the warping constant, by
        the sectorial area along the middle line."""
        at = self.line
        a, sx, sy = _sums(LineString(at).buffer(
            self.tw / 2, cap_style="flat", join_style="mitre"))[:3]
        x, y = (at - (sx / a, sy / a)).T
        ds = np.hypot(np.diff(x), np.diff(y)) * self.tw
        w = np.concatenate([[0], np.cumsum(x[:-1] * y[1:] - x[1:] * y[:-1])])

        def over(p, q=None):
            """Of the product of two that go straight along each piece."""
            if q is None:
                return float((ds * (p[:-1] + p[1:])).sum() / 2)
            return float((ds * (2 * p[:-1] * q[:-1] + 2 * p[1:] * q[1:]
                                + p[:-1] * q[1:] + p[1:] * q[:-1])).sum()
                         / 6)
        ix, iy, ixy = over(y, y), over(x, x), over(x, y)
        wx, wy = over(w, x), over(w, y)
        left = ix * iy - ixy ** 2
        x0 = (wy * iy - wx * ixy) / left
        y0 = (wy * ixy - wx * ix) / left
        w = w - x0 * y + y0 * x
        w = w - over(w) / ds.sum()
        return x0, y0, over(w, w), float(np.abs(w).max())

    @property
    def cw(self) -> float:
        return self._warps[2]

    @property
    def sector(self) -> float:
        return self._warps[3]

    @cached_property
    def slides(self) -> float:
        return sectorial(self.line, np.full(len(self.line) - 1, self.tw))

    @property
    def off(self) -> float:
        return math.hypot(*self._warps[:2])

    @property
    def web(self) -> float:
        """The flat of its web."""
        return self.d - 2 * (self.tw + self.r)

    @property
    def webs(self) -> int:
        return 2 if self.shape == "cold_hat" else 1

    def turned(self) -> Cold:
        raise Unfit(tr("a bar bent from a sheet lying on its side"))


def profile(row: dict) -> Cold:
    """The profile as the engine has it (``profile_get``)."""
    p = row["params"]
    if row["shape"] not in SHAPES:
        raise Unfit(tr("{p} is bent from a sheet, and of its shape only "
                       "channels, zeds and hats are worked out (NBR 14762)",
                       p=row["name"]))
    return _cold(row["name"], row["shape"], p["d"], p["bf"], p["t"],
                 p["ri"], p.get("lip") or 0.0, p.get("angle") or 90.0)


@lru_cache(maxsize=512)
def _cold(name, shape, d, b, t, ri, lip, angle) -> Cold:
    return Cold(name, shape, d, b, t, t, ri, True, lip, angle)


# ---- how the sheet buckles (C.2) ---------------------------------------------------------

#: Gauss, four points from 0 to 1.
_AT = (np.polynomial.legendre.leggauss(4)[0] + 1) / 2
_BY = np.polynomial.legendre.leggauss(4)[1] / 2


def _strip(b: float, t: float, s1: float, s2: float) -> np.ndarray:
    """A strip ``b`` wide: the parts of its stiffness that go with the powers
    0, 1, 2 and 4 of the wave π/L, and what the stresses ``s1`` and ``s2`` at
    its edges take off it, by the square of the wave. Of each edge, its way
    along, across it, out of it and its turn."""
    out = np.zeros((5, 8, 8))
    e = E / (1 - POISSON ** 2)
    d = e * t ** 3 / 12
    for x, by in zip(_AT, _BY * b):
        u, v, w, du, dv, dw, ddw = (np.zeros(8) for _n in range(7))
        u[[0, 4]] = v[[1, 5]] = 1 - x, x
        du[[0, 4]] = dv[[1, 5]] = -1 / b, 1 / b
        w[[2, 3, 6, 7]] = (1 - 3 * x ** 2 + 2 * x ** 3, b * (
            x - 2 * x ** 2 + x ** 3), 3 * x ** 2 - 2 * x ** 3,
            b * (x ** 3 - x ** 2))
        dw[[2, 3, 6, 7]] = ((-6 * x + 6 * x ** 2) / b, 1 - 4 * x + 3
                            * x ** 2, (6 * x - 6 * x ** 2) / b,
                            3 * x ** 2 - 2 * x)
        ddw[[2, 3, 6, 7]] = ((-6 + 12 * x) / b ** 2, (-4 + 6 * x) / b,
                             (6 - 12 * x) / b ** 2, (6 * x - 2) / b)

        def add(power, p, q, c, by=by):
            out[power] += c * by * (np.outer(p, q) + np.outer(q, p)) / 2
        # Of its own plane: it strains dv across, -k·u along, du + k·v askew.
        add(0, dv, dv, e * t)
        add(1, dv, u, -2 * POISSON * e * t)
        add(2, u, u, e * t)
        add(0, du, du, G * t)
        add(1, du, v, 2 * G * t)
        add(2, v, v, G * t)
        # Out of it.
        add(0, ddw, ddw, d)
        add(2, ddw, w, -2 * POISSON * d)
        add(2, dw, dw, 2 * (1 - POISSON) * d)
        add(3, w, w, d)
        for way in (u, v, w):
            add(4, way, way, (s1 * (1 - x) + s2 * x) * t)
    return out


def _put(at, t: float, stress) -> np.ndarray:
    """The strips between the points ``at`` joined: of each of these, its way
    along, x, y and its turn."""
    n = len(at)
    out = np.zeros((5, 4 * n, 4 * n))
    for i in range(n - 1):
        go = at[i + 1] - at[i]
        b = float(np.hypot(*go))
        c, s = go / b
        turn = np.eye(8)
        for e in (1, 5):
            turn[e:e + 2, e:e + 2] = (c, s), (-s, c)
        on = slice(4 * i, 4 * i + 8)
        out[:, on, on] += turn.T @ _strip(b, t, stress[i], stress[i + 1]) \
            @ turn
    return out


def _waves(parts, longs, tied=()) -> tuple:
    """What the section buckles with at each half wave of ``longs``, the
    nodes ``tied`` not moving: the factors, the least first, and the
    shapes."""
    k = (math.pi / np.asarray(longs))[:, None, None]
    free = np.array([j for j in range(parts.shape[1]) if not (
        j // 4 in tied and j % 4 in (1, 2))])
    some = parts[:, free[:, None], free]
    stiff = some[0] + k * some[1] + k ** 2 * some[2] + k ** 4 * some[3]
    inv = np.linalg.inv(np.linalg.cholesky(stiff))
    back = np.swapaxes(inv, 1, 2)
    values, shapes = np.linalg.eigh(inv @ (k ** 2 * some[4]) @ back)
    whole = np.zeros((len(k), parts.shape[1], len(free)))
    whole[:, free] = back @ shapes
    with np.errstate(divide="ignore"):
        values = np.where(values > 1e-14, 1 / values, np.inf)
    return values[:, ::-1], whole[:, :, ::-1]


def _turning(parts, longs, tips, tied=()) -> np.ndarray:
    """The least factor with which the corners of the lips move, at each half
    wave."""
    values, shapes = _waves(parts, longs, tied)
    moves = np.hypot(shapes[:, 1::4], shapes[:, 2::4])[:, :, :8]
    good = moves[:, tips].max(1) > .5 * moves.max(1)
    return np.where(good, values[:, :8], np.inf).min(1)


@lru_cache(maxsize=2048)
def buckles(p: Cold, what: str) -> tuple:
    """``(local, distortional)``: the force, or the moment, with which the
    sheet buckles by itself and with which its flanges turn with their lips;
    inf where there is no such way. ``what``: ``n`` pressed
    evenly; ``x+`` bent with its top pressed, ``x-`` its bottom; ``y+`` with
    its right side pressed, ``y-`` its left."""
    if what == "x-" and p.shape != "cold_hat":
        return buckles(p, "x+")           # the same upside down
    folds = p.folds - _middle(p)
    at, corner = [folds[0]], [0]
    wide = max(math.dist(a, b) for a, b in zip(folds, folds[1:]))
    for a, b in zip(folds, folds[1:]):
        many = max(2, int(math.ceil(6 * math.dist(a, b) / wide)))
        at += [a + (b - a) * k / many for k in range(1, many + 1)]
        corner.append(len(at) - 1)
    at = np.array(at)
    stress = np.ones(len(at)) if what == "n" else bending(p, at, what)
    whole = p.a if what == "n" else (p.ix if what[0] == "x" else p.iy
                                     ) / stress.max()
    stress = stress / stress.max()
    parts = _put(at, p.tw, stress)
    inner = corner[1:-1]
    # By itself the sheet bends between corners that stay where they are.
    local = whole * float(_waves(parts, wide * np.geomspace(.25, 4.0, 16), set(
        inner))[0][:, 0].min())
    tips = [c for c in (inner[0], inner[-1]) if stress[c] > 0]
    if not p.lip or not tips:             # no lip, no such way (9.3)
        return local, math.inf
    # How long its wave is, with the corners of the web where they are; then
    # the whole section, free, at that length.
    longs = max(p.b, p.d) * np.geomspace(.7, 16, 18)
    held = _turning(parts, longs, tips, {inner[1], inner[-2]})
    one = longs[held.argmin()]
    return local, whole * float(_turning(parts, [
        one * .9, one, one * 1.1], tips).min())


@lru_cache(maxsize=512)
def _middle(p: Cold) -> tuple:
    a = LineString(p.folds).centroid
    return a.x, a.y


def bending(p: Cold, at, what: str) -> np.ndarray:
    """The stress at some points of the section, on the scale of the distance,
    pressed positive. A zed is taken as held to bend about that axis."""
    x, y = np.asarray(at).T
    return {"x+": y, "x-": -y, "y+": x, "y-": -x}[what]


# ---- what it takes ------------------------------------------------------------------------------

def _global(p: Cold, lx: float, ly: float, lz: float) -> tuple:
    """Nex, Ney and Nez (9.7.2.1). A zed bends about its slant axes: about
    the weakest of them along its flanges, on the safe side."""
    iy = p.iy
    if p.shape == "cold_z":
        half = (p.ix - p.iy) / 2
        iy = (p.ix + p.iy) / 2 - math.hypot(half, p.ixy)
    x, y = (math.pi ** 2 * E * i / max(long, 1e-3) ** 2
            for i, long in ((p.ix, lx), (iy, ly)))
    z = (math.pi ** 2 * E * p.cw / max(lz, 1e-3) ** 2 + G * p.j) / p.r0 ** 2
    return x, y, z


@dataclass(frozen=True)
class Takes:
    """What a bar takes one way: ``rd`` with its coefficient, which ``way`` it
    gives in, and what it came from."""

    rd: float
    way: str
    critical: float
    slender: float
    local: float
    turning: float


def _least_of(rows, gamma: float, e: float, slender: float, local: float,
              turning: float) -> Takes:
    way, value = min(rows, key=lambda r: r[1])
    return Takes(value / gamma, way, e, slender, local, turning)


def _locally(force: float, critical: float) -> float:
    """C.3.2 and C.4.2."""
    s = math.sqrt(force / critical) if critical < math.inf else 0.0
    return force if s <= .776 else (1 - .15 / s ** .8) * force / s ** .8


def pressed_part(s: float) -> float:
    """What is left of a bar that buckles as a whole, pressed (C.3.1)."""
    return .658 ** (s * s) if s <= 1.5 else .877 / s ** 2


def bent_part(s: float) -> float:
    """The same of one bent, that goes sideways (C.4.1)."""
    return 1.0 if s <= .6 else 1.11 * (1 - .278 * s * s) if s < 1.336 \
        else 1 / s ** 2


def turned_part(whole: float, critical: float, bent: bool) -> float:
    """The same of its flanges that turn with their lips (C.3.3, C.4.3)."""
    d = math.sqrt(whole / critical) if critical < math.inf else 0.0
    if bent:
        return 1.0 if d <= .673 else (1 - .22 / d) / d
    return 1.0 if d <= .561 else (1 - .25 / d ** 1.2) / d ** 1.2


def compression(p: Cold, fy: float, lx: float, ly: float, lz: float
                ) -> Takes:
    """C.3."""
    x, y, z = _global(p, lx, ly, lz)
    if p.shape == "cold_z":
        ne = min(x, y, z)
    else:
        # It bends across its axis of symmetry, or along it as it twists.
        x0, y0 = p._warps[:2]
        alone, other, off = (x, y, y0) if abs(y0) > abs(x0) else (y, x, x0)
        k = 1 - (off / p.r0) ** 2
        both = (other + z) / (2 * k) * (1 - math.sqrt(max(
            1 - 4 * other * z * k / (other + z) ** 2, 0.0)))
        ne = min(alone, both)
    whole = p.a * fy
    s = math.sqrt(whole / ne)
    first = pressed_part(s) * whole
    local, turning = buckles(p, "n")
    third = turned_part(whole, turning, False) * whole
    return _least_of([("global", first), ("local", _locally(first, local)),
                      ("dist", third)], PRESSED, ne, s, local, turning)


def _sideways(p: Cold, what: str, ly: float, lz: float, cb: float) -> float:
    """Me, the moment it buckles sideways with (9.8.2.2, Annex E)."""
    if what[0] == "y":
        about, along, off = 1, 0, p._warps[0]
    else:
        about, along, off = 0, 1, p._warps[1]
    nx, ny, nz = _global(p, ly, ly, lz)
    if p.shape == "cold_z":
        return .5 * cb * p.r0 * math.sqrt(min(nx, ny) * nz)
    side = (ny, nx)[about]                 # square to the one it bends about
    if abs(off) < 1e-6:                    # bent about its axis of symmetry
        return cb * p.r0 * math.sqrt(side * nz)
    # Bent across it: the way of the shear centre is the negative one.
    at = (p.line[:-1] + p.line[1:]) / 2
    ds = np.hypot(*np.diff(p.line, axis=0).T) * p.tw
    at = at - (at * ds[:, None]).sum(0) / ds.sum()
    s, t = at[:, along] * -np.sign(off), at[:, 1 - along]
    inertia = (p.ix, p.iy)[about]
    j = float((ds * (s ** 3 + s * t * t)).sum()) / (2 * inertia) + abs(off)
    top = what[1] == "+"                   # the side of the positive axis
    sign = 1 if top == (off > 0) else -1
    return sign * side * (j + sign * math.sqrt(j * j + p.r0 ** 2 * nz
                                               / side))


def moment(p: Cold, fy: float, what: str, ly: float = 0.0, lz: float = 0.0,
           cb: float = 1.0, roof: float | None = None) -> Takes:
    """C.4: bent as ``what`` says (:func:`buckles`), held sideways every
    ``ly`` and against twisting every ``lz``; 0: all along. ``roof``: R of
    Annex F, of a purlin whose pulled flange holds the roof."""
    whole = (p.wx if what[0] == "x" else p.wy) * fy
    local, turning = buckles(p, what)
    first, e, s = whole, math.inf, 0.0
    if roof is None and max(ly, lz) > 0:
        e = _sideways(p, what, ly, lz, cb)
        s = math.sqrt(whole / e)
        first = bent_part(s) * whole
    rows = [("global", first), ("local", _locally(first, local)),
            ("dist", turned_part(whole, turning, True) * whole)]
    if roof is not None:
        q = math.sqrt(whole / local)       # Wef of 9.8.2.1
        rows = [("roof", roof * (whole if q <= .673 else (
            1 - .22 / q) * whole / q))]
    return _least_of(rows, BENT, e, s, local, turning)


def softer(p: Cold, what: str, m: float) -> float:
    """Ief/Ig under the moment ``m`` of service (C.5)."""
    if m <= 1e-9:
        return 1.0
    local, turning = buckles(p, what)
    return min(1.0, _locally(m, local) / m, turned_part(m, turning, True))


def shear(p: Cold, fy: float, across: bool = False) -> float:
    """9.8.3, webs without stiffeners; ``across``: along its flanges."""
    if across:
        flat, many = p.b - 2 * (p.tw + p.r), 1 if p.shape == "cold_hat" else 2
    else:
        flat, many = p.web, p.webs
    t, k = p.tw, 5.0
    ratio, root = flat / t, math.sqrt(E * k / fy)
    each = .6 * fy * flat * t if ratio <= 1.08 * root else \
        .65 * t * t * math.sqrt(k * fy * E) if ratio <= 1.4 * root else \
        .905 * E * k * t ** 3 / flat
    return many * each / BENT


def roof_factor(p: Cold, spans, fy: float) -> float:
    """R of Table F.1: how much of its moment a purlin of those ``spans``
    takes under the suction of the wind, its roof screwed to the pulled flange
    (Annex F); what it does not go to is refused, saying why."""
    t, d, flat = p.tw, p.d, p.b - 2 * (p.tw + p.r)
    wrong = (not p.lip or p.shape == "cold_hat", d > .292 + 1e-6,
             not 60 <= d / t <= 170, not 2.8 <= d / p.b <= 4.5,
             not 16 <= flat / t <= 43, max(spans) >= 10, fy > 410 * MPA)
    for no, k in zip(wrong, "abcdegm"):
        if no:
            raise Unfit(tr("the suction on a purlin held by its roof is not "
                           "worked out for it (Annex F, F.1 {k})", k=k))
    zed = p.shape == "cold_z"
    if len(spans) > 1 and all(max(a, b) <= 1.2 * min(a, b) + 1e-6
                              for a, b in zip(spans, spans[1:])):
        return .70 if zed else .60
    return .70 if d <= .165 else .65 if d <= .216 else .50 if zed else .40


def widths(p: Cold, bent: bool) -> list[tuple]:
    """How wide its plates are over their thickness and the most they may be
    (Table 4): ``(ratio, limit)``."""
    t, r = p.tw, p.tw + p.r
    flat = (p.b - 2 * r if p.lip or p.shape == "cold_hat" else p.b - r) / t
    web = p.web / t
    if p.shape == "cold_hat":
        return [(web, 200.0 if bent else 90.0), ((p.b - 2 * r) / t, 500.0),
                ((p.lip - r) / t, 60.0)]
    most = 200.0 if bent else 500.0 if p.lip else 90.0
    rows = [(web, most), (flat, 60.0)]
    return rows + ([((p.lip - r) / t, 60.0)] if p.lip else [])


#: Of a force on one flange, not fastened there: α, αr, αc, αh and the most
#: ri/t, by the shape, at an end and inside (Tables D.2 to D.4).
_CRUSH = {
    ("u", True, True): (4.3, .14, .35, .02, 5),
    ("u", True, False): (15.8, .23, .14, .01, 5),
    ("u", False, True): (4.6, .40, .60, .03, 2),
    ("u", False, False): (14.9, .32, .10, .01, 1),
    ("z", True, True): (5.7, .09, .02, .001, 5),
    ("z", True, False): (15.8, .23, .14, .01, 5),
    ("z", False, True): (4.6, .40, .60, .03, 2),
    ("z", False, False): (14.9, .32, .10, .01, 1),
    ("hat", True, True): (4.0, .25, .68, .04, 4),
    ("hat", True, False): (19.5, .13, .13, .04, 4)}


def crushed(p: Cold, fy: float, bearing: float, end: bool) -> float:
    """What its web takes of a force over ``bearing`` on one flange
    (Annex D)."""
    kind = "hat" if p.shape == "cold_hat" else "z" if p.shape == "cold_z" \
        else "u"
    a, r, c, h, most = _CRUSH[kind, kind == "hat" or p.lip > 0, end]
    t, flat, long = p.tw, p.web, max(bearing, .020)
    if p.r / t > most + 1e-6 or flat / t > 200 or long / t > (
            200 if kind == "hat" else 210) or long / flat > 2:
        raise Unfit(tr("the force on its web is out of the reach of Annex D"))
    return p.webs * a * t * t * fy * (1 - r * math.sqrt(p.r / t)) * (
        1 + c * math.sqrt(long / t)) * (1 - h * math.sqrt(flat / t)
                                        ) / CRUSHED


def bolt_hole(p: Cold, fu: float, d: float, clear: float) -> float:
    """What a hole in its sheet takes of a bolt: torn out to the edge or the
    next one, and crushed (10.3.4, 10.3.5)."""
    t = p.tw
    torn = t * (clear + d / 2) * fu / 1.45
    return min(torn, (.183 * min(t * 1000, 4.75) + 1.53) * d * t * fu / 1.55)
