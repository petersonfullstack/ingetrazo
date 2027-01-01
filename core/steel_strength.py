# SPDX-License-Identifier: GPL-3.0-or-later
"""What a bar of structural steel resists, by NBR 8800:2024: tension,
compression with its local and its overall buckling, bending with lateral
torsional buckling, shear, torsion of tubes, and all of them together. Pure
numbers, metres, kN, kNm and kN/m²; each function names its clause.

Of a section, ``x`` is the axis across its height, the strong one of an I, and
``y`` the one along it. What the code does not say how to work out raises
:class:`Unfit`, in the user's language."""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import cached_property, lru_cache

import numpy as np
from shapely import affinity
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from core.i18n import tr

#: kN/m² (4.6.2.9).
E, G = 200e6, 77e6
MPA = 1e3
#: Of what yields or buckles, and of what breaks (4.9.2, Table 3); in an
#: exceptional combination the second of each.
GA1, GA2 = (1.10, 1.00), (1.35, 1.15)
#: What rolling and welding leave in the flanges, of fy (D.2.8 e).
RESIDUAL = .30
#: The most slender a bar may be (5.2.8.1, a recommendation; 5.3.7).
PULLED, PRESSED = 300, 200


class Unfit(ValueError):
    """Why a bar is not worked out here."""


# ---- sections ---------------------------------------------------------------------------

def _corner(x: float, y: float, r: float, sx: int, sy: int) -> Polygon:
    """What a fillet of radius ``r`` fills of the corner ``x``, ``y``, on the
    side ``sx``, ``sy`` of it."""
    cx, cy = x + sx * r, y + sy * r
    arc = [(cx - sx * r * math.cos(a), cy - sy * r * math.sin(a))
           for a in (math.pi / 2 * k / 16 for k in range(17))]
    return Polygon([(x, y), *arc])


def _round_box(b: float, h: float, r: float) -> Polygon:
    whole = box(-b / 2, -h / 2, b / 2, h / 2)
    return whole if r <= 1e-9 else box(
        -b / 2 + r, -h / 2 + r, b / 2 - r, h / 2 - r).buffer(
            r, quad_segs=16)


@lru_cache(maxsize=512)
def _outline(shape: str, d, b, tw, tf, r) -> Polygon:
    """The section, the middle of its box at the origin."""
    if shape == "i":
        parts = [box(-b / 2, d / 2 - tf, b / 2, d / 2),
                 box(-b / 2, -d / 2, b / 2, -d / 2 + tf),
                 box(-tw / 2, -d / 2, tw / 2, d / 2)]
        if r > 0:
            parts += [_corner(sx * tw / 2, sy * (d / 2 - tf), r, sx, -sy)
                      for sx in (-1, 1) for sy in (-1, 1)]
    elif shape == "channel":
        parts = [box(-b / 2, d / 2 - tf, b / 2, d / 2),
                 box(-b / 2, -d / 2, b / 2, -d / 2 + tf),
                 box(-b / 2, -d / 2, -b / 2 + tw, d / 2)]
        if r > 0:
            parts += [_corner(-b / 2 + tw, sy * (d / 2 - tf), r, 1, -sy)
                      for sy in (-1, 1)]
    elif shape == "angle":
        parts = [box(-b / 2, -d / 2, b / 2, -d / 2 + tf),
                 box(-b / 2, -d / 2, -b / 2 + tw, d / 2)]
        if r > 0:
            parts.append(_corner(-b / 2 + tw, -d / 2 + tf, r, 1, 1))
    elif shape == "rect_tube":
        return _round_box(b, d, r).difference(_round_box(
            b - 2 * tw, d - 2 * tw, max(r - tw, 0.0)))
    else:
        whole = Point(0, 0).buffer(d / 2, quad_segs=90)
        return whole if shape == "round" else whole.difference(
            Point(0, 0).buffer(d / 2 - tw, quad_segs=90))
    return unary_union([p.buffer(1e-9, join_style="mitre") for p in parts])


def _sums(shape) -> tuple:
    """Area, first and second moments about the origin of a polygon."""
    a = sx = sy = ixx = iyy = ixy = 0.0
    for p in getattr(shape, "geoms", [shape]):
        for k, ring in enumerate((p.exterior, *p.interiors)):
            at = list(ring.coords)
            row = [0.0] * 6
            for (x0, y0), (x1, y1) in zip(at, at[1:]):
                c = x0 * y1 - x1 * y0
                row[0] += c / 2
                row[1] += (x0 + x1) * c / 6
                row[2] += (y0 + y1) * c / 6
                row[3] += (y0 * y0 + y0 * y1 + y1 * y1) * c / 12
                row[4] += (x0 * x0 + x0 * x1 + x1 * x1) * c / 12
                row[5] += (x0 * y1 + 2 * x0 * y0 + 2 * x1 * y1
                           + x1 * y0) * c / 24
            k = (-1 if k else 1) * (1 if row[0] > 0 else -1)
            a, sx, sy, ixx, iyy, ixy = (v + k * w for v, w in zip(
                (a, sx, sy, ixx, iyy, ixy), row))
    return a, sx, sy, ixx, iyy, ixy


@dataclass(frozen=True)
class Profile:
    """A section of structural steel: its shape and its sizes, metres. ``tw``
    is the wall of a tube and the leg of an angle; ``r`` the fillet, and the
    outer corner of a tube."""

    name: str
    shape: str
    d: float
    b: float
    tw: float
    tf: float
    r: float = 0.0
    #: Whether of plates welded: what is not known to be rolled is taken so.
    welded: bool = True

    @cached_property
    def outline(self) -> Polygon:
        raw = _outline(self.shape, self.d, self.b, self.tw, self.tf, self.r)
        a, sx, sy = _sums(raw)[:3]
        return affinity.translate(raw, -sx / a, -sy / a)

    @cached_property
    def _all(self) -> tuple:
        return _sums(self.outline)

    @property
    def mass(self) -> float:
        """kg a metre."""
        return self.a * 7850

    @property
    def a(self) -> float:
        return self._all[0]

    @property
    def ix(self) -> float:
        return self._all[3]

    @property
    def iy(self) -> float:
        return self._all[4]

    @property
    def rx(self) -> float:
        return math.sqrt(self.ix / self.a)

    @property
    def ry(self) -> float:
        return math.sqrt(self.iy / self.a)

    @cached_property
    def least_r(self) -> float:
        """The least radius of gyration, of an angle about a slant axis."""
        half = (self.ix - self.iy) / 2
        return math.sqrt(((self.ix + self.iy) / 2 - math.hypot(
            half, self._all[5])) / self.a)

    @cached_property
    def far(self) -> tuple:
        """How far its box goes from the centroid: ``(left, below, right,
        above)``."""
        x0, y0, x1, y1 = self.outline.bounds
        return -x0, -y0, x1, y1

    @property
    def wx(self) -> float:
        return self.ix / max(self.far[1], self.far[3])

    @property
    def wy(self) -> float:
        return self.iy / max(self.far[0], self.far[2])

    @cached_property
    def zx(self) -> float:
        return _plastic(self.outline)

    @cached_property
    def zy(self) -> float:
        return _plastic(affinity.rotate(self.outline, 90, origin=(0, 0)))

    @cached_property
    def j(self) -> float:
        """The torsion constant: of an I with its fillets by El Darwish and
        Johnston (1965), the way the tables of the mills have it; of a tube
        by Bredt; of the rest plate by plate."""
        d, b, tw, tf, r = self.d, self.b, self.tw, self.tf, self.r
        if self.shape == "i":
            near = -.042 + .2204 * tw / tf + .1355 * r / tf \
                - .0865 * tw * r / tf ** 2 - .0725 * (tw / tf) ** 2
            wide = ((tf + r) ** 2 + tw * (r + tw / 4)) / (2 * r + tf)
            return 2 / 3 * b * tf ** 3 + (d - 2 * tf) * tw ** 3 / 3 \
                + 2 * max(near, 0.0) * wide ** 4 - .420 * tf ** 4
        if self.shape == "channel":
            return (2 * (b - tw / 2) * tf ** 3 + (d - tf) * tw ** 3) / 3
        if self.shape == "angle":
            return (d + b - tw) * tw ** 3 / 3
        if self.shape == "rect_tube":
            mid = max(self.r - tw / 2, 0.0)
            inside = (d - tw) * (b - tw) - (4 - math.pi) * mid ** 2
            along = 2 * (d + b - 2 * tw) - 2 * mid * (4 - math.pi)
            return 4 * inside ** 2 * tw / along
        return 2 * self.ix

    @cached_property
    def cw(self) -> float:
        """The warping constant (D.2.8 a)."""
        d, b, tw, tf = self.d, self.b, self.tw, self.tf
        if self.shape == "i":
            return self.iy * (d - tf) ** 2 / 4
        if self.shape == "channel":
            w, h = b - tw / 2, d - tf
            return tf * w ** 3 * h ** 2 / 12 * (
                3 * w * tf + 2 * h * tw) / (6 * w * tf + h * tw)
        return 0.0

    @cached_property
    def sector(self) -> float:
        """The greatest of its sectorial areas: E times it and how fast the
        twist changes is the stress of its warping."""
        if self.shape == "i":
            return (self.d - self.tf) * self.b / 4
        if self.shape == "channel":
            w, h = self.b - self.tw / 2, self.d - self.tf
            e = 3 * w * w * self.tf / (6 * w * self.tf + h * self.tw)
            return max(e, w - e) * h / 2
        return 0.0

    @cached_property
    def slides(self) -> float:
        """What the shear of its warping goes by (:func:`sectorial`)."""
        h = self.d - self.tf
        if self.shape == "i":
            return h * self.b ** 2 / 16
        if self.shape == "channel":
            w = self.b - self.tw / 2
            return sectorial([(w, h), (0, h), (0, 0), (w, 0)], (
                self.tf, self.tw, self.tf))
        return 0.0

    @cached_property
    def off(self) -> float:
        """From the centroid to the shear centre."""
        if self.shape == "channel":
            w, h = self.b - self.tw / 2, self.d - self.tf
            return self.far[0] - self.tw / 2 + 3 * w * w * self.tf / (
                6 * w * self.tf + h * self.tw)
        if self.shape == "angle":
            return math.hypot(self.far[0] - self.tw / 2,
                              self.far[1] - self.tf / 2)
        return 0.0

    @property
    def r0(self) -> float:
        return math.sqrt((self.ix + self.iy) / self.a + self.off ** 2)

    @property
    def web(self) -> float:
        """The flat of its web: between the flanges, less the fillets of what
        is rolled and the corners of a tube (D.3, 5.1.3)."""
        if self.shape == "rect_tube":
            return self.d - 2 * max(self.r, self.tw)
        return self.d - 2 * self.tf - 2 * self.r

    @property
    def kc(self) -> float:
        """Table 4, a."""
        return min(max(4 / math.sqrt(self.web / self.tw), .35), .76)

    def turned(self) -> Profile:
        """A tube on its side."""
        return Profile(self.name, self.shape, self.b, self.d, self.tw,
                       self.tf, self.r, self.welded)


def _plastic(shape: Polygon) -> float:
    """The plastic modulus about the axis of x."""
    x0, y0, x1, y1 = shape.bounds
    half, low, high = shape.area / 2, y0, y1
    for _ in range(50):
        y = (low + high) / 2
        if shape.intersection(box(x0 - 1, y, x1 + 1, y1 + 1)).area > half:
            low = y
        else:
            high = y
    over = shape.intersection(box(x0 - 1, y, x1 + 1, y1 + 1))
    a, _sx, sy = _sums(over)[:3]
    b, _sx, ty = _sums(shape)[:3]
    return (sy - a * y) - ((ty - sy) - (b - a) * y)


#: The series of the catalogue that are rolled.
ROLLED = ("W", "HP", "U-LAM", "L-LAM", "IPE", "HEA", "HEB")


@lru_cache(maxsize=512)
def _profile(name, shape, series, sizes) -> Profile:
    p = dict(sizes)
    if shape == "i" and "bf" in p:
        out = p["d"], p["bf"], p["tw"], p["tf"], p.get("r", 0.0)
    elif shape == "channel":
        out = p["d"], p["bf"], p["tw"], p["tf"], p.get("r", 0.0)
    elif shape == "angle":
        out = p["h"], p["b"], p["t"], p["t"], p.get("r", 0.0)
    elif shape == "rect_tube":
        out = p["h"], p["b"], p["t"], p["t"], p.get("ro", 0.0)
    elif shape == "round_tube":
        out = p["d"], p["d"], p["t"], p["t"], 0.0
    elif shape == "round":
        out = p["d"], p["d"], p["d"], p["d"], 0.0
    else:
        raise Unfit(tr("the code used here has no rule for the shape of {p}",
                       p=name))
    return Profile(name, shape, *out, series not in ROLLED)


def profile(row: dict) -> Profile:
    """The profile as the engine has it (``profile_get``)."""
    if row["material"] == "cold_formed":
        from core import cold_formed
        return cold_formed.profile(row)
    return _profile(row["name"], row["shape"], (row.get("catalog") or {}).get(
        "series", ""), tuple(sorted(row["params"].items())))


# ---- pulled (5.2) ------------------------------------------------------------------------

def tension(p: Profile, fy: float, ga1: float = GA1[0]) -> float:
    """The yield of the whole section (5.2.2 a)."""
    return p.a * fy / ga1


def rupture(net: float, ct: float, fu: float, ga2: float = GA2[0]) -> float:
    """The break of the net section (5.2.2 b): ``ct`` is what of it works
    (5.2.5)."""
    return ct * net * fu / ga2


def shear_lag(off: float, long: float, least: float = 0.0) -> float:
    """How much of an open section pulled by some of its plates works (5.2.5
    c): ``off`` from its centroid to the plane it is held by, ``long`` the
    connection, ``least`` the part of its area that is connected."""
    if long <= 0:
        return least
    return min(max(1 - off / long, least, 0.0), 1.0)


def slotted(off: float, long: float) -> float:
    """The same of a tube on a plate through its middle (5.2.5 e)."""
    return (1 + (off / long) ** 3.2) ** -10


# ---- pressed (5.3) ------------------------------------------------------------------------

def slender(ne: float, squash: float) -> float:
    """The reduced slenderness (5.3.3.2)."""
    return math.sqrt(squash / ne)


def reduction(slenderness: float) -> float:
    """χ (5.3.3.1)."""
    k = slenderness ** 2
    return .658 ** k if slenderness <= 1.5 else .877 / k


def buckling(p: Profile, lx: float, ly: float, lz: float,
             by_leg: bool = False) -> tuple[float, str]:
    """The force that buckles it, elastic, and how: about ``x``, ``y``, turning
    ``z`` or both ways at once (5.3.5). ``by_leg``: an angle held by one of its
    legs at both ends."""
    if p.shape == "angle":
        wide, thin = max(p.d, p.b), min(p.d, p.b)
        if not by_leg:
            raise Unfit(tr("an angle pressed other than by a leg at its two "
                           "ends"))
        if wide / thin > 1.0001:
            raise Unfit(tr("an angle of unequal legs: it hangs on which of "
                           "them is connected"))
        s = lx / p.rx
        long = 72 * p.rx + .75 * lx if s <= 80 else 32 * p.rx + 1.25 * lx
        return math.pi ** 2 * E * p.ix / long ** 2, "x"
    nx = math.pi ** 2 * E * p.ix / lx ** 2
    ny = math.pi ** 2 * E * p.iy / ly ** 2
    if p.shape in ("round", "round_tube", "rect_tube"):
        return min((nx, "x"), (ny, "y"))
    nz = (math.pi ** 2 * E * p.cw / lz ** 2 + G * p.j) / p.r0 ** 2
    if p.shape == "i":
        return min((nx, "x"), (ny, "y"), (nz, "z"))
    # A channel, the same on both sides of x.
    k = 1 - (p.off / p.r0) ** 2
    both = (nx + nz) / (2 * k) * (1 - math.sqrt(
        1 - 4 * nx * nz * k / (nx + nz) ** 2))
    return min((ny, "y"), (both, "xz"))


def _effective(width: float, t: float, limit: float, chi: float, fy: float,
               c1: float, c2: float) -> float:
    """What works of the width of a plate (5.3.4.2)."""
    if width / t <= limit / math.sqrt(chi):
        return width
    s = math.sqrt((c2 * limit / (width / t)) ** 2 / chi)
    return min(width * (1 - c1 * s) * s, width)


def plates(p: Profile, fy: float) -> list[tuple]:
    """``(name, width, thickness, limit, c1, c2, how many)`` of the plates of
    a section that is pressed (Tables 4 and 5)."""
    k = math.sqrt(E / fy)
    if p.shape in ("i", "channel"):
        half = p.b / 2 if p.shape == "i" else p.b
        limit = .64 * k * math.sqrt(p.kc) if p.welded else .56 * k
        return [("Flange", half, p.tf, limit, .22, 1.49,
                 4 if p.shape == "i" else 2),
                ("Web", p.web, p.tw, 1.49 * k, .18, 1.31, 1)]
    if p.shape == "angle":
        return [("Leg", max(p.d, p.b), p.tw, .45 * k, .22, 1.49, 2)]
    if p.shape == "rect_tube":
        return [("Wall", width - 2 * max(p.r, p.tw), p.tw, 1.40 * k, .20, 1.38,
                 2) for width in (p.d, p.b)]
    return []


def effective(p: Profile, fy: float, chi: float) -> float:
    """The area that works of a pressed section (5.3.4)."""
    if p.shape == "round_tube":
        s = p.d / p.tw
        if s > .45 * E / fy:
            raise Unfit(tr("a tube with a wall thinner than the code allows"))
        return p.a if s <= .11 * E / fy else (
            .038 / s * E / fy + 2 / 3) * p.a
    return p.a - sum(n * t * (w - _effective(w, t, limit, chi, fy, c1, c2))
                     for _name, w, t, limit, c1, c2, n in plates(p, fy))


@dataclass(frozen=True)
class Pressed:
    nrd: float
    ne: float
    way: str
    chi: float
    slenderness: float
    area: float
    #: The most slender it is, L/r.
    ratio: float


def compression(p: Profile, fy: float, lx: float, ly: float, lz: float,
                ga1: float = GA1[0], by_leg: bool = False) -> Pressed:
    """5.3.2."""
    if by_leg and p.shape == "angle" and p.d / p.tw > .71 * math.sqrt(E / fy):
        raise Unfit(tr("an angle with legs too thin for the rule of those "
                       "held by one leg"))
    ne, way = buckling(p, lx, ly, lz, by_leg)
    s = slender(ne, p.a * fy)
    chi = reduction(s)
    area = effective(p, fy, chi)
    ratio = math.pi * math.sqrt(E * p.ix / ne) / p.rx if p.shape == "angle" \
        else max(lx / p.rx, ly / p.ry)
    return Pressed(chi * area * fy / ga1, ne, way, chi, s, area, ratio)


# ---- bent (5.4.2, Annexes D and E) ----------------------------------------------------------

@dataclass(frozen=True)
class Bent:
    mrd: float
    #: Which of its limits governs: ``yield``, ``FLT``, ``FLM``, ``FLA``, or
    #: ``1.5`` for the elastic bound of 5.4.2.2.
    way: str
    #: ``{limit: (λ, λp, λr, the moment, kNm)}``.
    each: dict


def _three(plastic: float, start: float, critical, s: float, sp: float,
           sr: float) -> float:
    """The plastic moment, the line down to where it begins to yield, and the
    critical one (D.2.1)."""
    if s <= sp:
        return plastic
    if s <= sr:
        return plastic - (plastic - start) * (s - sp) / (sr - sp)
    return critical()


def uneven(m_max: float, ma: float, mb: float, mc: float) -> float:
    """Cb of a length held at its two ends (5.4.2.3 a), of a section the same
    both ways: ``ma``, ``mb`` and ``mc`` at its quarters."""
    top = abs(m_max)
    if top < 1e-9:
        return 1.0
    return 12.5 * top / (2.5 * top + 3 * abs(ma) + 4 * abs(mb) + 3 * abs(mc))


def free_flange(m1: float, m2: float, mid: float) -> float:
    """Cb where the other flange is held all along (5.4.2.4). The moments at
    the two ends and in the middle are negative where they press the free
    flange; ``m1`` is the one that presses it the most."""
    if m1 >= 0:
        return 2.0
    under = m1 + min(m2, 0.0)
    return max(3.0 - 2 / 3 * m2 / m1 - 8 / 3 * mid / under, 1.0)


#: What a load on the top flange that holds nothing takes from Cb: the code
#: asks for an accepted rule (5.4.2.3 a); this is that of Helwig, Frank and Yura
#: (1997), 1.4 to the power of 2y/h, at the flange.
ON_TOP = 1 / 1.4


def _worst(p: Profile, fy: float, w: float, each: dict, ga1: float) -> Bent:
    way = min(each, key=lambda k: each[k][3])
    plastic = max(v[3] for v in each.values())
    m = each[way][3]
    if m >= plastic - 1e-9 * plastic:
        way = "yield"
    if m > 1.5 * w * fy:                                         # 5.4.2.2
        way, m = "1.5", 1.5 * w * fy
    return Bent(m / ga1, way, each)


def sideways(p: Profile, lb: float, cb: float = 1.0) -> float:
    """The elastic moment that buckles it sideways, twisted, held every
    ``lb`` (D.2.1, D.2.8 a and g); inf of what does not go that way."""
    if p.shape == "rect_tube" and p.d > p.b + 1e-6:
        return 2 * E * cb * math.sqrt(p.j * p.a) * p.ry / lb
    if p.shape not in ("i", "channel"):
        return math.inf
    return cb * math.pi ** 2 * E * p.iy / lb ** 2 * math.sqrt(
        p.cw / p.iy * (1 + .039 * p.j * lb ** 2 / p.cw))


def strong(p: Profile, fy: float, lb: float, cb: float = 1.0,
           ga1: float = GA1[0]) -> Bent:
    """What it takes bent about ``x``, held sideways every ``lb``."""
    k = math.sqrt(E / fy)
    if p.shape in ("round", "round_tube"):
        return _round(p, fy, ga1)
    if p.shape == "rect_tube":
        return _tube(p, fy, lb, cb, ga1)
    if p.shape == "angle":
        raise Unfit(tr("a single angle in bending: the code has no rule"))
    s_web = p.web / p.tw
    if s_web > 5.70 * k:
        return _thin(p, fy, lb, cb, ga1)
    plastic, start = p.zx * fy, (1 - RESIDUAL) * fy * p.wx
    each = {}
    b1 = start / (E * p.j)
    sr = 1.38 * cb * math.sqrt(p.iy * p.j) / (p.ry * p.j * b1) * math.sqrt(
        1 + math.sqrt(1 + 27 * p.cw * b1 ** 2 / (cb ** 2 * p.iy)))
    s = lb / p.ry
    each["FLT"] = (s, 1.76 * k, sr, _three(plastic, start, lambda: sideways(
        p, lb, cb), s, 1.76 * k, sr))
    each["FLM"] = _flange(p, fy, plastic, start, p.wx)
    each["FLA"] = (s_web, 3.76 * k, 5.70 * k, _three(
        plastic, fy * p.wx, None, s_web, 3.76 * k, 5.70 * k))
    return _worst(p, fy, p.wx, each, ga1)


def _flange(p: Profile, fy: float, plastic: float, start: float,
            w: float) -> tuple:
    """The flange that buckles by itself (D.2.2, D.2.8 f)."""
    s = (p.b / 2 if p.shape == "i" else p.b) / p.tf
    sp, left = .38 * math.sqrt(E / fy), (1 - RESIDUAL) * fy
    sr = .95 * math.sqrt(E * p.kc / left) if p.welded \
        else .83 * math.sqrt(E / left)
    return s, sp, sr, _three(plastic, start, lambda: (
        .90 * p.kc if p.welded else .69) * E * w / s ** 2, s, sp, sr)


def weak(p: Profile, fy: float, ga1: float = GA1[0]) -> Bent:
    """Bent about ``y``."""
    if p.shape in ("round", "round_tube"):
        return _round(p, fy, ga1)
    if p.shape == "rect_tube":
        return _tube(p.turned(), fy, 0.0, 1.0, ga1)
    if p.shape == "angle":
        raise Unfit(tr("a single angle in bending: the code has no rule"))
    plastic, start = p.zy * fy, (1 - RESIDUAL) * fy * p.wy
    each = {"FLM": _flange(p, fy, plastic, start, p.wy)}
    if p.shape == "channel":
        k = math.sqrt(E / fy)
        s = p.web / p.tw
        held = _effective(p.web, p.tw, 1.40 * k, 1.0, fy, .18, 1.31)
        w = p.wy * held / p.web
        each["FLA"] = (s, 1.12 * k, 1.40 * k, _three(
            plastic, fy * w, lambda: w * w / p.wy * fy, s, 1.12 * k,
            1.40 * k))
    return _worst(p, fy, p.wy, each, ga1)


def _round(p: Profile, fy: float, ga1: float) -> Bent:
    """D.2.5 and D.2.6."""
    if p.shape == "round":
        return _worst(p, fy, p.wx, {"yield": (0, 0, 0, p.zx * fy)}, ga1)
    s, sp, sr = p.d / p.tw, .07 * E / fy, .31 * E / fy
    if s > .45 * E / fy:
        raise Unfit(tr("a tube with a wall thinner than the code allows"))
    m = p.zx * fy if s <= sp else (.021 * E / s + fy) * p.wx if s <= sr \
        else .33 * E / s * p.wx
    return _worst(p, fy, p.wx, {
        "yield": (0, 0, 0, p.zx * fy),
        "FLM": (s, sp, sr, min(m, p.zx * fy))}, ga1)


def _tube(p: Profile, fy: float, lb: float, cb: float, ga1: float) -> Bent:
    """D.2.7."""
    k = math.sqrt(E / fy)
    plastic, elastic = p.zx * fy, p.wx * fy
    flat = p.b - 2 * max(p.r, p.tw)
    s, sr = flat / p.tw, 1.40 * k
    if s <= 1.12 * k:
        m = plastic
    elif s <= sr:
        m = plastic - (plastic - elastic) * (3.57 * s / k - 4.0)
    else:
        # The flange pressed works on part of its width.
        less = (flat - _effective(flat, p.tw, sr, 1.0, fy, .20, 1.38)) * p.tw
        arm = p.d / 2 - p.tw / 2
        a = p.a - less
        down = less * arm / a
        i = p.ix - less * arm ** 2 - a * down ** 2
        m = i / (p.d / 2 + down) * fy
    each = {"FLM": (s, 1.12 * k, sr, min(m, plastic))}
    s = p.web / p.tw
    if s > 5.70 * k:
        raise Unfit(tr("a tube with webs too thin to be bent"))
    m = plastic if s <= 2.42 * k else plastic - (plastic - elastic) * (
        .305 * s / k - .738)
    each["FLA"] = (s, 2.42 * k, 5.70 * k, min(m, plastic))
    if p.d > p.b + 1e-6 and lb > 0:                             # D.2.8 g
        start = (1 - RESIDUAL) * elastic
        root = math.sqrt(p.j * p.a)
        s, sp, sr = lb / p.ry, .13 * E * root / plastic, \
            2 * E * cb * root / start
        each["FLT"] = (s, sp, sr, _three(
            plastic, start, lambda: sideways(p, lb, cb), s, sp, sr))
    return _worst(p, fy, p.wx, each, ga1)


def _thin(p: Profile, fy: float, lb: float, cb: float, ga1: float) -> Bent:
    """A welded I with a slender web, no stiffeners across it (Annex E)."""
    k = math.sqrt(E / fy)
    s_web = p.web / p.tw
    if p.shape != "i" or not p.welded or s_web > min(260, .42 * E / fy):
        raise Unfit(tr("a web thinner than the code allows"))
    af = p.b * p.tf
    ar = min(p.web * p.tw / af, 10.0)
    kpg = min(1 - ar / (1200 + 300 * ar) * (s_web - 5.70 * k), 1.0)
    whole = kpg * fy * p.wx
    start = (1 - RESIDUAL) * whole
    third = p.web / 6
    ryc = math.sqrt((p.tf * p.b ** 3 / 12 + third * p.tw ** 3 / 12)
                    / (af + third * p.tw))
    s, sp = lb / ryc, 1.10 * k
    sr = math.pi * math.sqrt(E * cb / ((1 - RESIDUAL) * fy))
    each = {"yield": (0, 0, 0, p.wx * fy), "FLT": (s, sp, sr, _three(
        whole, start, lambda: cb * kpg * math.pi ** 2 * E * p.wx / s ** 2,
        s, sp, sr))}
    s, sp = p.b / 2 / p.tf, .38 * k
    sr = .95 * math.sqrt(p.kc * E / ((1 - RESIDUAL) * fy))
    each["FLM"] = (s, sp, sr, _three(
        whole, start, lambda: .90 * kpg * E * p.kc * p.wx / s ** 2, s, sp,
        sr))
    return _worst(p, fy, p.wx, each, ga1)


# ---- shear and torsion (5.4.3, 5.5.2) ---------------------------------------------------------

def _sheared(s: float, kv: float, area: float, fy: float,
             ga1: float) -> float:
    sp, sr = (k * math.sqrt(kv * E / fy) for k in (1.10, 1.37))
    whole = .60 * area * fy
    if s <= sp:
        return whole / ga1
    if s <= sr:
        return sp / s * whole / ga1
    return 1.24 * (sp / s) ** 2 * whole / ga1


def walls(p: Profile, across: bool = False) -> tuple | None:
    """The plates that take the shear: how slender they are, kv and their
    area; None of what is round."""
    if p.shape in ("i", "channel"):
        if across:
            half = p.b / 2 if p.shape == "i" else p.b
            return half / p.tf, 1.2, 2 * p.b * p.tf
        return p.web / p.tw, 5.34, p.d * p.tw
    if p.shape == "rect_tube":
        q = p.turned() if across else p
        return q.web / q.tw, 5.0, 2 * q.web * q.tw
    return None if p.shape in ("round", "round_tube") else (
        p.d / p.tw, 1.2, p.d * p.tw)


def shear(p: Profile, fy: float, across: bool = False,
          long: float = 0.0, ga1: float = GA1[0]) -> float:
    """The shear it takes down its web; ``across``, along its flanges.
    ``long``: of a round tube, from the most shear to none."""
    plates_ = walls(p, across)
    if plates_ is not None:
        return _sheared(*plates_, fy, ga1)
    if p.shape == "round_tube":
        s = p.d / p.tw
        crit = max(1.60 * E / (math.sqrt(long / p.d) * s ** 1.25)
                   if long > 0 else 0.0, .78 * E / s ** 1.5)
        return .5 * min(crit, .60 * fy) * p.a / ga1
    return .60 * fy * .75 * p.a / ga1


def torsion(p: Profile, fy: float, long: float, ga1: float = GA1[0]) -> float:
    """The torsion a tube takes (5.5.2.1)."""
    if p.shape == "round_tube":
        w, s = math.pi * (p.d - p.tw) ** 2 * p.tw / 2, p.d / p.tw
        crit = max(1.23 * E / (s ** 1.25 * math.sqrt(long / p.d)),
                   .60 * E / s ** 1.5)
        return min(crit, .60 * fy) * w / ga1
    if p.shape != "rect_tube":
        raise Unfit(tr("an open section in torsion"))
    w = 2 * (p.b - p.tw) * (p.d - p.tw) * p.tw - 4.5 * (
        4 - math.pi) * p.tw ** 3
    k = math.sqrt(E / fy)
    s = (max(p.d, p.b) - 2 * max(p.r, p.tw)) / p.tw
    if s <= 2.45 * k:
        return .60 * w * fy / ga1
    if s <= 3.07 * k:
        return .60 * w * fy * 2.45 * k / s / ga1
    return .46 * math.pi ** 2 * w * E / s ** 2 / ga1


def sectorial(line, thick) -> float:
    """The greatest first moment of the sectorial area of a sheet, over its
    thickness: what the shear of its warping goes by. ``line``: its middle,
    rows of ``x, y``; ``thick``: of each of its stretches."""
    at, thick = np.asarray(line, float), np.asarray(thick, float)
    x, y = at[:, 0], at[:, 1]
    ds = np.hypot(np.diff(x), np.diff(y)) * thick

    def over(p, q) -> float:
        return float((ds * (2 * p[:-1] * q[:-1] + 2 * p[1:] * q[1:] + p[:-1]
                            * q[1:] + p[1:] * q[:-1])).sum() / 6)
    one = np.ones(len(x))
    x, y = (v - over(v, one) / ds.sum() for v in (x, y))
    w = np.concatenate([[0], np.cumsum(x[:-1] * y[1:] - x[1:] * y[:-1])])
    ix, iy, ixy = over(y, y), over(x, x), over(x, y)
    left = ix * iy - ixy ** 2
    wx, wy = over(w, x), over(w, y)
    w = w - (wy * iy - wx * ixy) / left * y + (wy * ixy - wx * ix) / left * x
    w = w - over(w, one) / ds.sum()
    most, whole = 0.0, 0.0
    for a, b, d, t in zip(w, w[1:], ds, thick):
        k = np.linspace(0, 1, 21)
        part = whole + d * (a * k + (b - a) * k * k / 2)
        most, whole = max(most, float(np.abs(part).max()) / t), float(part[
            -1])
    return most


def turning(parts, x, t, fixed=()) -> tuple:
    """How a line of bars of open section turns under the torsion ``t``, rows
    of it at the places ``x``, by the theory of elasticity (5.5.2.3):
    ``(places, normal stress, shear)``, a row each. ``parts``: ``(from, to,
    profile)``; its flanges are free to bend at the two ends, and where one is
    ``fixed`` (``0``, ``1``) the worse of that and of held."""
    low, high = float(x[0]), float(x[-1])
    many = int(min(max((high - low) / .05, 60), 400))
    at = np.linspace(low, high, many + 1)
    step = at[1] - at[0]
    mid = (at[1:] + at[:-1]) / 2

    def of(places, what) -> np.ndarray:
        return np.array([what(next((p for a, b, p in parts if a - 1e-6 <= v
                                    <= b + 1e-6), parts[-1][2]))
                         for v in places])
    warps = of(mid, lambda p: E * p.cw) / step
    stiff = of(at, lambda p: G * p.j)
    rows = np.array([np.interp(at, x, row) for row in np.atleast_2d(t)])
    share = np.full(many + 1, step)
    share[[0, -1]] /= 2
    normal = along = 0.0
    for held in {(), tuple(fixed)}:
        # -(E·Cw·φ')' + G·J·φ = T, φ being how fast it turns.
        main = stiff * share
        main[:-1] += warps
        main[1:] += warps
        side, b = -warps, rows * share
        low_, up = side.copy(), side.copy()
        for end in held:
            k = -end
            main[k] = 1.0
            b[:, k] = 0.0
            (up if end == 0 else low_)[k] = 0.0
        rate, c = b.T.copy(), np.zeros(many)
        for i in range(many + 1):         # three diagonals
            less = low_[i - 1] if i else 0.0
            one = main[i] - less * (c[i - 1] if i else 0.0)
            if i < many:
                c[i] = up[i] / one
            rate[i] = (rate[i] - less * (rate[i - 1] if i else 0.0)) / one
        for i in range(many - 1, -1, -1):
            rate[i] -= c[i] * rate[i + 1]
        bends = np.abs(np.diff(rate, axis=0) / step)
        most = np.zeros_like(rate)        # the greater of its two sides
        most[:-1] = bends
        most[1:] = np.maximum(most[1:], bends)
        pushes = np.abs(stiff[:, None] * rate - rows.T)
        normal = np.maximum(normal, E * of(at, lambda p: p.sector)[:, None]
                            * most)
        along = np.maximum(along, G * of(at, lambda p: max(p.tf, p.tw))[
            :, None] * np.abs(rate) + np.divide(
                pushes * of(at, lambda p: p.slides)[:, None], of(
                    at, lambda p: p.cw)[:, None], out=np.zeros_like(pushes),
                where=of(at, lambda p: p.cw)[:, None] > 0))
    return at, normal.T, along.T


def twisted(others, v, t):
    """All of them as parts of what a tube takes, where the torsion is over a
    fifth of its own (5.5.2.2): ``others``, the axial force and the moments
    added up."""
    return others + (v + t) ** 2


# ---- forces put on its web and flanges (5.7) -----------------------------------------------------

def web_yield(p: Profile, fy: float, bearing: float, end: bool,
              ga1: float = GA1[0]) -> float:
    """The web that yields under a force on the flange (5.7.3)."""
    k = p.tf + (p.r or .0)
    return 1.10 * ((2.5 if end else 5) * k + bearing) * fy * p.tw / ga1


def web_crush(p: Profile, fy: float, bearing: float, end: bool,
              ga1: float = GA1[0]) -> float:
    """The web that wrinkles under it (5.7.4)."""
    thin = (p.tw / p.tf) ** 1.5
    root = math.sqrt(E * fy * p.tf / p.tw)
    s = bearing / p.d
    if not end:
        return .66 * p.tw ** 2 / ga1 * (1 + 3 * s * thin) * root
    more = 3 * s if s <= .2 else 4 * s - .2
    return .33 * p.tw ** 2 / ga1 * (1 + more * thin) * root


def web_buckle(p: Profile, fy: float, end: bool,
               ga1: float = GA1[0]) -> float:
    """The web pressed from its two flanges (5.7.6)."""
    return (12 if end else 24) * p.tw ** 3 * math.sqrt(E * fy) / (
        p.web * ga1)


def web_sways(p: Profile, free: float, plastic: bool,
              ga1: float = GA1[0]) -> float:
    """The web that goes sideways under a force on the pressed flange, which
    may turn there (5.7.5.2 b): ``free`` is the length free sideways about
    it; ``plastic``: with a moment over that of the first yield."""
    k = p.web / p.tw / (free / p.b)
    if k > 1.70:
        return math.inf
    return (16 if plastic else 32) * E * p.tw ** 3 * p.tf / (
        p.web ** 2 * ga1) * .37 * k ** 3


def flange_bend(p: Profile, fy: float, end: bool, ga1: float = GA1[0]) \
        -> float:
    """The flange a force pulls off (5.7.2)."""
    return (3.125 if end else 6.25) * p.tf ** 2 * fy / ga1
