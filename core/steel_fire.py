# SPDX-License-Identifier: GPL-3.0-or-later
"""What steel, and steel that works with concrete, resists as hot as a fire
makes it, by NBR 14323:2013: how hot a profile gets, bare or within what
protects it (8.5), what it takes then (8.4), composite columns (Annex B) and
slabs on a steel deck (Annex C). Pure numbers — metres, kN, kNm, kN/m², °C
and minutes —; each function names its clause.

The code sends to the annexes of NBR 8800:2008; what stands in their place in
NBR 8800:2024, in force, is used (:mod:`core.steel_strength`)."""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from core import cold_formed as cold
from core import fire_strength as fire
from core import nbr6118
from core import steel_strength as steel
from core.cold_formed import Cold
from core.fire_strength import HEAT, gas
from core.i18n import tr
from core.steel_strength import E, MPA, Profile, Unfit

#: What is left of fy and of E (Table 1), and of fy where the plates buckle
#: (Table 2), at each temperature of :data:`core.fire_strength.HEAT`.
KY = np.array([1, 1, 1, 1, 1, .78, .47, .23, .11, .06, .04, .02, 0])
KE = np.array([1, 1, .90, .80, .70, .60, .31, .13, .09, .068, .045, .023, 0])
KS = np.array([1, 1, .89, .78, .65, .53, .30, .13, .07, .05, .03, .02, 0])
#: What the limits of slenderness are multiplied by.
SLIMMER = .85
#: How thick a protection may be, m: what is looked for in them.
THICK = np.arange(1, 101) / 1000
WEIGHS = 7850.0


def left(q: float) -> tuple[float, float, float]:
    """``(ky, kE, kσ)`` at a temperature."""
    return tuple(float(np.interp(q, HEAT, k)) for k in (KY, KE, KS))


# ---- how hot it gets (8.5) --------------------------------------------------------------------

def specific(q):
    """The specific heat of the steel, J/kg°C (E.3.1)."""
    q = np.asarray(q, float)
    return np.select(
        [q <= 600, q <= 735, q <= 900],
        [425 + .773 * q - 1.69e-3 * q ** 2 + 2.22e-6 * q ** 3,
         666 + 13002 / np.maximum(738 - q, 3.0),
         545 + 17820 / np.maximum(q - 731, 4.0)], 650.0)


def around(p: Profile, three: bool, boxed: bool) -> float:
    """What of its outline the fire reaches, m: all of it, or all but the top
    of its flange under a slab (``three``); ``boxed``: of a box about it
    (Tables 5 and 6)."""
    whole = 2 * (p.d + p.b) if boxed else float(p.outline.exterior.length)
    return whole - (p.b if three else 0.0)


def shaded(p: Profile, three: bool) -> float:
    """How much the flanges of an I keep the fire from it (8.5.1.1.2)."""
    if p.shape != "i":
        return 1.0
    return min(.9 * around(p, three, True) / around(p, three, False), 1.0)


@lru_cache(maxsize=4096)
def bare(mass: float, shade: float, minutes: int) -> float:
    """How hot a profile with nothing on it gets (8.5.1.1): ``mass``, its
    u/Ag, 1/m."""
    dt, q, mass = 5.0, 20.0, max(mass, 10.0)
    for air in gas(np.arange(1, minutes * 12 + 1) * dt / 60):
        flow = 25 * (air - q) + .7 * 5.67e-8 * (
            (air + 273) ** 4 - (q + 273) ** 4)
        q += shade * mass * flow * dt / (specific(q) * WEIGHS)
    return float(q)


@lru_cache(maxsize=1024)
def wrapped(mass: float, k: float, c: float, rho: float, minutes: int
            ) -> np.ndarray:
    """The same within each thickness of :data:`THICK` of a material that
    conducts ``k`` W/m°C, holds ``c`` J/kg°C and weighs ``rho`` kg/m³
    (8.5.1.2)."""
    dt, q, air = 10.0, np.full(len(THICK), 20.0), 20.0
    for step in range(minutes * 6):
        now = float(gas((step + 1) * dt / 60))
        ca = specific(q)
        xi = c * rho / (ca * WEIGHS) * THICK * mass
        up = k * mass / (THICK * WEIGHS * ca) * (now - q) * dt / (
            1 + xi / 4) - (now - air) * xi / 4 / (1 + xi / 4)
        q, air = q + np.maximum(up, 0.0), now
    return q


def within(t: float, mass: float, k: float, c: float, rho: float,
           minutes: int) -> float:
    """How hot it gets within ``t`` of a material."""
    return float(np.interp(t, THICK, wrapped(mass, k, c, rho, minutes)))


def thick_for(heat: float, mass: float, k: float, c: float, rho: float,
              minutes: int) -> float | None:
    """The least thickness, by the millimetre, that keeps it under ``heat``;
    None when none of :data:`THICK` does."""
    ok = np.flatnonzero(wrapped(mass, k, c, rho, minutes) <= heat)
    return float(THICK[ok[0]]) if len(ok) else None


# ---- what it takes then (8.4) ------------------------------------------------------------------

def eased(s: float, fy: float) -> float:
    """χfi (8.4.2.1.5)."""
    f = .5 * (1 + .022 * math.sqrt(E / fy) * s + s * s)
    return 1 / (f + math.sqrt(max(f * f - s * s, 0.0)))


@dataclass(frozen=True)
class Pressed:
    """What a bar takes pressed, before the heat: ``force``, and whether its
    plates buckle, which is which of the factors it loses by."""

    force: float
    local: bool
    chi: float
    slender: float

    def at(self, k: tuple) -> float:
        return self.force * (k[2] if self.local else k[0])


@lru_cache(maxsize=4096)
def pressed(p: Profile, fy: float, lx: float, ly: float, lz: float,
            by_leg: bool = False) -> Pressed:
    """8.4.2."""
    if isinstance(p, Cold):
        got = cold.compression(p, fy, lx, ly, lz)
        s = got.slender / SLIMMER
        chi, one = eased(s, fy), cold.pressed_part(got.slender) * p.a * fy
        part = cold._locally(one, got.local) / one
        local = math.sqrt(one / got.local) > SLIMMER * .776
        return Pressed(min(chi * part, cold.turned_part(
            p.a * fy, got.turning, False)) * p.a * fy, local, chi, s)
    got = steel.compression(p, fy, lx, ly, lz, 1.0, by_leg)
    s = got.slenderness / SLIMMER
    chi = eased(s, fy)
    if p.shape == "round_tube":
        local = p.d / p.tw > SLIMMER * .11 * E / fy
    else:
        local = any(w / t > SLIMMER * limit for _n, w, t, limit, *_more
                    in steel.plates(p, fy))
    return Pressed(chi * (got.area if local else p.a) * fy, local, chi, s)


@dataclass(frozen=True)
class Bent:
    """What a bar takes bent, before the heat: what it loses as it yields and
    as its plates buckle, and the elastic moment that sends it sideways."""

    yields: float
    buckles: float
    plastic: float
    critical: float
    fy: float
    #: Of a web as slender as that: ``(profile, held every, Cb)``, by Annex E
    #: of NBR 8800 with fy and E as the heat leaves them (8.4.3.2.1).
    thin: tuple | None = None

    def at(self, k: tuple, even: float = 1.0) -> float:
        """``even``: κ, what it gains by not being as hot all over
        (8.4.3.2.4)."""
        ky, ke, ks = k
        if ke <= 1e-9:
            return 0.0
        if self.thin:
            p, lb, cb = self.thin
            return steel._thin(p, self.fy * ks / ke, lb, cb, 1.0).mrd * ke
        out = min(ky * self.yields, ks * self.buckles)
        if self.critical < math.inf:
            s = math.sqrt(ky * self.plastic / (ke * self.critical))
            out = min(out, eased(s, self.fy) * ky * self.plastic)
        return even * out


@lru_cache(maxsize=8192)
def bent(p: Profile, fy: float, lb: float, cb: float = 1.0,
         across: bool = False) -> Bent:
    """8.4.3.2: about its strong axis, held sideways every ``lb`` (0: all
    along), or about the weak one (``across``)."""
    if across:
        cold_, w, z = steel.weak(p, fy, 1.0), p.wy, p.zy
    else:
        slim = p.shape in ("i", "channel", "rect_tube") and p.web / p.tw \
            > SLIMMER * 5.70 * math.sqrt(E / fy)
        if slim and p.shape == "i":
            steel._thin(p, fy, max(lb, .01), cb, 1.0)    # or why not
            return Bent(0.0, 0.0, 0.0, math.inf, fy, (p, max(lb, .01), cb))
        if slim:
            raise Unfit(tr("a web too thin to be bent in a fire"))
        cold_, w, z = steel.strong(p, fy, max(lb, .01), cb, 1.0), p.wx, p.zx
    # No more than it takes elastic and a half (5.4.2.2 of NBR 8800).
    plastic, elastic = z * fy, w * fy
    yields, buckles = min(plastic, 1.5 * elastic), math.inf
    for name, (s, sp, sr, m) in cold_.each.items():
        if name not in ("FLM", "FLA") or s <= SLIMMER * sp:
            continue
        if s <= SLIMMER * sr:
            yields = min(yields, elastic)
        else:
            buckles = min(buckles, elastic if name == "FLM" else m)
    return Bent(yields, buckles, plastic, math.inf if across or lb <= 0
                else steel.sideways(p, lb, cb), fy)


def thin_tube(p: Profile, fy: float) -> bool:
    """Whether the walls of a tube buckle before they yield, twisted."""
    if p.shape == "round_tube":
        return False
    return (max(p.d, p.b) - 2 * max(p.r, p.tw)) / p.tw > SLIMMER * 3.07 \
        * math.sqrt(E / fy)


def torsion(p: Profile, fy: float, long: float) -> float:
    """What a tube takes twisted before the heat (5.5.2.1 of NBR 8800), its
    limits 0.85 of their own, as those of the shear."""
    less = SLIMMER ** 2
    return steel.torsion(p, fy / less, long, 1.0) * less


def grows(q: float) -> float:
    """How much longer the steel is for its heat (E.2.1)."""
    if q <= 750:
        return 1.2e-5 * q + .4e-8 * q * q - 2.416e-4
    return 1.1e-2 if q <= 860 else 2e-5 * q - 6.2e-3


def flanges(p: Profile) -> tuple[float, float]:
    """u/Ag of the bottom flange of a beam and of the top one, under a solid
    slab, each by itself (A.2.1.1.1)."""
    return tuple((n * p.b + 2 * p.tf) / (p.b * p.tf) for n in (2, 1))


def bows(p: Profile, low: float, top: float) -> float:
    """The moment that keeps it from bowing for the heat of its bottom and
    of its top, as soft as they are."""
    soft = (left(low)[1] + left(top)[1]) / 2
    return soft * E * p.ix * max(grows(low) - grows(top), 0.0) / (p.d - p.tf)


def held_bow(spans, first: bool, last: bool) -> list[float]:
    """The moments over the supports of spans that bow evenly, as parts of
    :func:`bows`: ``first`` and ``last``, whether its ends are fixed. By the
    three moments."""
    long = [0.0, *spans, 0.0]
    n = len(spans) + 1
    a, b = np.zeros((n, n)), np.zeros(n)
    for i in range(n):
        if i == 0 and not first or i == n - 1 and not last:
            a[i, i] = 1.0
            continue
        before, after = long[i], long[i + 1]
        a[i, i] = (before + after) / 3
        if i:
            a[i, i - 1] = before / 6
        if i < n - 1:
            a[i, i + 1] = after / 6
        b[i] = (before + after) / 2
    return np.linalg.solve(a, b).tolist()


@lru_cache(maxsize=8192)
def bent_sheet(p: Cold, fy: float, what: str, ly: float, lz: float,
               cb: float = 1.0, roof: float | None = None) -> tuple:
    """8.4.3.3, of a profile bent from a sheet, before the heat: ``(W·fy, Me,
    what its plates buckling leaves, and its flanges turning, whether its
    plates do buckle, fy)``. ``roof``: R of Annex F of NBR 14762, of a purlin
    the wind lifts, its roof on the pulled flange."""
    got = cold.moment(p, fy, what, ly, lz, cb, roof)
    whole = (p.wx if what[0] == "x" else p.wy) * fy
    if roof is not None:
        return whole, math.inf, got.rd * cold.BENT / whole, 1.0, math.sqrt(
            whole / got.local) > SLIMMER * .673, fy
    s = math.sqrt(cold.bent_part(got.slender) * whole / got.local)
    return whole, got.critical, 1.0 if s <= .673 else (1 - .22 / s) / s, \
        cold.turned_part(whole, got.turning, True), s > SLIMMER * .673, fy


def sheet_at(row: tuple, k: tuple) -> float:
    """What :func:`bent_sheet` takes as hot as that."""
    whole, critical, part, turned, local, fy = row
    f = k[2] if local else k[0]
    if k[1] <= 1e-9:
        return 0.0
    chi = eased(math.sqrt(f * whole / (k[1] * critical)), fy) \
        if critical < math.inf else 1.0
    return min(chi * part, turned) * f * whole


def sheared(p: Profile, fy: float, k: tuple, across: bool = False,
            long: float = 0.0) -> float:
    """8.4.3.4. The 0.85 of its limits is what the heat does to √(E/fy), as
    everywhere else in the code, and E is not lowered again in them; it is
    where a formula has it by itself, that of round tubes. So do the examples
    worked out by it."""
    ky, ke, ks = k
    if isinstance(p, Cold):
        flat, many = (p.web, p.webs) if not across else (
            p.b - 2 * (p.tw + p.r), 1 if p.shape == "cold_hat" else 2)
        s, kv, area = flat / p.tw, 5.0, many * flat * p.tw
        # Its own limits: 1.08 and 1.40 (9.8.3 of NBR 14762).
        low, high, last = 1.08, 1.40, .905 / .6
        sp, sr = (SLIMMER * v * math.sqrt(kv * E / fy) for v in (low, high))
        part = 1.0 if s <= sp else sp / s if s <= sr else \
            last * SLIMMER ** 2 * kv * E / fy / s ** 2
        return .6 * area * fy * part * (ks if s > sr else ky)
    plates = steel.walls(p, across)
    if plates is None:
        if p.shape == "round":
            return steel.shear(p, fy, ga1=1.0) * ky
        s = p.d / p.tw
        crit = max(1.60 * E / (math.sqrt(long / p.d) * s ** 1.25)
                   if long > 0 else 0.0, .78 * E / s ** 1.5)
        return .5 * min(crit * ke, .60 * fy * ky) * p.a
    s, kv, area = plates
    sr = SLIMMER * 1.37 * math.sqrt(kv * E / fy)
    # The limits 0.85 of their own: those of a steel that yields later.
    less = SLIMMER ** 2
    return steel._sheared(s, kv, area, fy / less, 1.0) * less * (
        ks if s > sr else ky)


# ---- composite columns (Annex B) ----------------------------------------------------------------

#: Table B.1, cased: by minutes, ``(least side, cover of the profile, axis of
#: the bars)``, either of them, mm.
CASED = {30: ((150, 40, 20),), 60: ((180, 50, 30), (200, 40, 20)),
         90: ((220, 50, 30), (250, 40, 20)),
         120: ((300, 75, 40), (350, 50, 30)),
         180: ((350, 75, 50), (400, 60, 40))}
#: Table B.2, the concrete as a protection alone: its cover of the profile.
KEPT = {30: 0, 60: 25, 90: 30, 120: 40, 180: 50}
#: Table B.3, between the flanges, and Table B.4, filled: by how much is asked
#: of the column and by minutes, ``(least side, axis of the bars, % of bars)``.
BETWEEN = {.30: {30: (160, 0, 0), 60: (200, 50, 4), 90: (300, 50, 3),
                 120: (400, 70, 4)},
           .50: {30: (160, 0, 0), 60: (300, 50, 4), 90: (400, 70, 4)},
           .70: {30: (160, 40, 1), 60: (400, 70, 4)}}
FILLED = {.30: {30: (160, 0, 0), 60: (200, 30, 1.5), 90: (220, 40, 3),
                120: (260, 50, 6), 180: (400, 60, 6)},
          .50: {30: (260, 0, 0), 60: (260, 30, 3), 90: (400, 40, 6),
                120: (450, 50, 6), 180: (500, 60, 6)},
          .70: {30: (260, 25, 3), 60: (450, 30, 6), 90: (550, 40, 6)}}
#: A filled tube no hotter than this stands (B.3.3).
COOL = 350.0
#: Tables B.5 to B.8: what the heat inside leaves of each part's stiffness
#: (flanges, web, concrete, bars); θo and kt; Ht, mm; the concrete lost.
SPOILT = {30: (1, 1, .8, 1), 60: (.9, 1, .8, .9), 90: (.8, 1, .8, .8),
          120: (1, 1, .8, 1)}
FLANGE = {30: (550, 9.65), 60: (680, 9.55), 90: (805, 6.15),
          120: (900, 4.65)}
WEB = {30: 350, 60: 770, 90: 1100, 120: 1250}
LOST = {30: (0, 4.0), 60: (0, 15.0), 90: (.5, 22.5), 120: (2, 24.0)}
#: Table B.9: the heat of the concrete by u/A.
WARM = {30: ((4, 23, 46), (136, 300, 400)),
        60: ((4, 9, 21, 50), (214, 300, 400, 600)),
        90: ((4, 6, 13, 33, 54), (256, 300, 400, 600, 800)),
        120: ((4, 5, 9, 23, 38, 41, 43), (265, 300, 400, 600, 800, 900,
                                          1000))}
#: Tables B.10 and B.11: what is left of the bars by how deep they are, mm.
DEEP = (40, 45, 50, 55, 60)
BARS_Y = {30: (1, 1, 1, 1, 1), 60: (.789, .883, .976, 1, 1),
          90: (.314, .434, .572, .696, .822),
          120: (.170, .223, .288, .367, .436)}
BARS_E = {30: (.830, .865, .888, .914, .935),
          60: (.604, .647, .689, .729, .763),
          90: (.193, .283, .406, .522, .619),
          120: (.110, .128, .173, .233, .285)}
#: The strain of the concrete at its strength, of 1 (NBR 15200:2024, Table
#: B.1), up to 1100 °C.
STRAIN = np.array([.25, .40, .55, .70, 1.0, 1.5, *(2.5,) * 7]) / 100


def asked_of(kind: str, minutes: int, level: float) -> tuple | None:
    """What Table B.3 or B.4 asks of a column used that much (ηfi); None when
    it has no answer."""
    table = BETWEEN if kind == "between" else FILLED
    row = next((table[k] for k in sorted(table) if level <= k + 1e-6), {})
    return row.get(minutes)


def between(c, minutes: int, long: float) -> float:
    """What a column with concrete between its flanges takes pressed, bent
    about its weak axis (B.3.2): ``long`` its length for buckling then."""
    p = c.p
    d, b = p.d * 1000, p.b * 1000
    least = 300 if minutes >= 90 else 230
    steel_part = c.a_s / c.ac
    most = 13.5 if not (minutes < 90 and (b <= 300 or d / b > 3)
                        or minutes >= 90 and d / b > 3) else 10
    if minutes not in WEB or not (least <= d <= 1100 and least <= b <= 500):
        raise Unfit(tr("its sides or its time are out of B.3.2.1.1"))
    if not .01 - 1e-9 <= steel_part <= .06 + 1e-9:
        raise Unfit(tr("its bars are not from 1 to 6 % (B.3.2.1.1)"))
    if long * 1000 > most * b:
        raise Unfit(tr("it is too slender for B.3.2.1.1"))
    mass = 2 * (p.d + p.b) / (p.d * p.b)
    hot, kt = FLANGE[minutes]
    ky, ke, _ks = left(hot + kt * mass)
    rest = 1 - .16 * WEB[minutes] / d
    if rest <= 0:
        raise Unfit(tr("its web is too short for B.3.2.3"))
    web = (p.d - 2 * p.tf) * math.sqrt(rest)
    a, more = LOST[minutes]
    lost = (a * mass + more) / 1000
    q = float(np.interp(mass, *WARM[minutes]))
    fc = c.fck * float(np.interp(q, HEAT, fire.KC))
    ec = fc / float(np.interp(q, HEAT, STRAIN))
    high, wide = p.d - 2 * p.tf - 2 * lost, p.b - 2 * lost
    bars = sum(s * x * x for x, _y, s in c.bars)
    # How deep the bars are, from the flange and from the concrete's face.
    u1 = min(p.d / 2 - p.tf - abs(y) for _x, y, _s in c.bars) * 1000
    u2 = min(p.b / 2 - abs(x) for x, _y, _s in c.bars) * 1000
    u = math.sqrt(u1 * u2) if abs(u1 - u2) <= 10 else math.sqrt(
        min(u1, u2) * (min(u1, u2) + 10))
    if u < DEEP[0]:
        raise Unfit(tr("its bars are under 40 mm deep (Table B.10)"))
    plastic = 2 * p.b * p.tf * c.fy * ky + p.tw * web * c.fy * math.sqrt(
        rest) + .86 * (high * (wide - p.tw) - c.a_s) * fc + c.a_s * c.fys \
        * float(np.interp(u, DEEP, BARS_Y[minutes]))
    f, w, k, s = SPOILT[minutes]
    stiff = f * E * ke * p.tf * p.b ** 3 / 6 + w * E * web * p.tw ** 3 / 12 \
        + k * ec * (high * (wide ** 3 - p.tw ** 3) / 12 - bars) \
        + s * c.es * bars * float(np.interp(u, DEEP, BARS_E[minutes]))
    slim = math.sqrt(plastic * long ** 2 / (math.pi ** 2 * stiff))
    g = .5 * (1 + .49 * (slim - .2) + slim ** 2)
    return plastic * min(1 / (g + math.sqrt(max(g * g - slim ** 2, 0.0))),
                         1.0)


# ---- a slab on a steel deck (Annex C) -----------------------------------------------------------

#: The least effective height that keeps the fire below (Table C.1), m.
KEEPS = {30: .060, 60: .080, 90: .100, 120: .120, 180: .150}
#: Tables C.3 and C.4, of a concrete of usual weight: the heat of a bar in a
#: rib, and that of the bottom, the webs and the top of the sheet.
BAR = {60: (1191, -250, -240, -5.01, 1.04, -925),
       90: (1342, -256, -235, -5.30, 1.39, -1267),
       120: (1387, -238, -227, -4.79, 1.68, -1326)}
SHEET = {60: ((951, -1197, -2.32, 86.4, -150.7),
              (661, -833, -2.96, 537.7, -351.9),
              (340, -3269, -2.62, 1148.4, -679.8)),
         90: ((1018, -839, -1.55, 65.1, -108.1),
              (816, -959, -2.21, 464.9, -340.2),
              (618, -2786, -1.79, 767.9, -472.0)),
         120: ((1063, -679, -1.13, 46.7, -82.8),
               (925, -949, -1.82, 344.2, -267.4),
               (770, -2460, -1.67, 592.6, -379.0))}
#: Table A.1: the heat of the concrete from the bottom of its effective height
#: up, by slices of 5 mm up to 60, one of 20 and what is over it.
SLICES = np.array([*np.arange(0, 65, 5), 80, 1000]) / 1000
SLICE = {30: (535, 470, 415, 350, 300, 250, 210, 180, 160, 140, 125, 110, 80,
              60),
         60: (705, 642, 581, 525, 469, 421, 374, 327, 289, 250, 200, 175, 140,
              100),
         90: (1200, 738, 681, 627, 571, 519, 473, 428, 387, 345, 294, 271, 220,
              160),
         120: (1200, 1200, 754, 697, 642, 591, 542, 493, 454, 415, 369, 342, 270,
               210)}


@lru_cache(maxsize=512)
def sheet_heat(t: float, k: float, sizes: tuple, minutes: int) -> float:
    """How hot the sheet of a deck gets, at its hottest, behind ``t`` of a
    material that conducts ``k``, its concrete taking the heat from it: by the
    flow of heat across half a rib, its webs upright (10.2, C.2.2.2).
    ``sizes``: half as wide as the rib and as the room beside it, and how high
    the rib is and the concrete over it. What the material itself keeps is
    left out, on the safe side."""
    cells = [max(int(round(v / .007)), 3) for v in sizes]
    dx = np.repeat([sizes[0] / cells[0], sizes[1] / cells[1]], cells[:2])
    dy = np.repeat([sizes[2] / cells[2], sizes[3] / cells[3]], cells[2:])
    n, m = cells[0], cells[2]
    solid = np.ones((len(dy), len(dx)), bool)
    solid[:m, n:] = False
    q = np.full(solid.shape, 20.0)
    area = dy[:, None] * dx[None]
    dt = min(8.0, .2 * min(dx.min(), dy.min()) ** 2 * 900 * 2300 / 1.36)
    many = int(math.ceil(minutes * 60 / dt))
    dt = minutes * 60 / many
    beside = solid[:, 1:] & solid[:, :-1]
    over = solid[1:] & solid[:-1]
    worst = 20.0
    for air in gas(np.arange(1, many + 1) * dt / 60):
        lets = fire._conducts(q)
        net = np.zeros_like(q)
        flow = beside * np.diff(q, axis=1) * dy[:, None] / (
            dx[1:] / 2 / lets[:, 1:] + dx[:-1] / 2 / lets[:, :-1])
        net[:, :-1] += flow
        net[:, 1:] -= flow
        flow = over * np.diff(q, axis=0) * dx / (
            dy[1:, None] / 2 / lets[1:] + dy[:-1, None] / 2 / lets[:-1])
        net[:-1] += flow
        net[1:] -= flow
        # Through the material, its face as hot as the fire.
        skin = 1 / (25 + .7 * 5.67e-8 * 4 * (air + 273) ** 3) + t / k
        worst = 0.0
        for where, half, face in (
                ((0, slice(0, n)), dy[0] / 2, dx[:n]),
                ((slice(0, m), n - 1), dx[n - 1] / 2, dy[:m]),
                ((m, slice(n, None)), dy[m] / 2, dx[n:])):
            into = half / lets[where]
            heat = (air - q[where]) / (skin + into)
            net[where] += heat * face
            worst = max(worst, float((q[where] + heat * into).max()))
        q = np.where(solid, q + net * dt / (area * fire._holds(q)), q)
    return worst


def deck_sizes(d) -> tuple:
    """Those of a deck that :func:`sheet_heat` goes by."""
    rib = (d.top + d.low) / 4
    return tuple(round(v, 4) for v in (rib, d.pitch / 2 - rib, d.rib,
                                       d.over))


@lru_cache(maxsize=256)
def sheet_thick(heat: float, k: float, sizes: tuple, minutes: int
                ) -> float | None:
    """The least thickness that keeps the sheet of a deck under ``heat``."""
    low, high = -1, len(THICK) - 1

    def cool(n: int) -> bool:
        return sheet_heat(float(THICK[n]), k, sizes, minutes) <= heat
    if not cool(high):
        return None
    while high - low > 1:
        n = (low + high) // 2
        low, high = (low, n) if cool(n) else (n, high)
    return float(THICK[high])


#: Table C.5: how hot the concrete that is left may be under bars on top.
LEFT = {60: (867, -.00019, -8.75, -123, -1378),
        90: (1055, -.00022, -9.91, -154, -1990),
        120: (1144, -.00022, -9.71, -166, -2155)}


def _ribbed(d) -> tuple:
    """Of a deck, mm: the width of its ribs at the top and at the bottom, the
    room between them, its height, A/Lr, how its room sees the fire (φ) and
    the slope of its webs, degrees."""
    h, b1, bb = (1000 * v for v in (d.rib, d.top, d.low))
    b2 = max(1000 * d.pitch - b1, 0.0)
    if b2 < 1:
        raise Unfit(tr("a deck with no room between its ribs"))
    half = (b1 - bb) / 2
    web = math.hypot(h, half)
    return b1, bb, b2, h, h * (b1 + bb) / 2 / (bb + 2 * web), (math.hypot(
        h, b2 + half) - web) / b2, math.degrees(math.atan2(h, half))


@lru_cache(maxsize=4096)
def deck_hogging(d, minutes: int, area: float, steel_: str, up: float
                 ) -> float:
    """What a metre of it takes bent over a support (C.2.1.3.3) by the bars
    on top: ``area`` of them a rib, ``up`` from its bottom. ``minutes`` 0:
    cold, with the coefficients of the materials."""
    b1, bb, b2, h, deep, view, slope = _ribbed(d)
    strong = .85 * min((40 * MPA / d.fck) ** (1 / 3), 1.0) * d.fck
    pull = area * nbr6118.YIELD[steel_]
    at, wide = [0.0, h, h], [bb, b1, b1 + b2]        # up, and how wide
    if not minutes:
        strong, pull = strong / 1.40, pull / 1.15
    else:
        if minutes not in LEFT:
            raise Unfit(tr("Table C.5 goes from 60 to 120 minutes"))
        d0, d1, d2, d3, d4 = LEFT[minutes]
        # The force of a metre of slab: it leaves less than that of a rib.
        most = d0 + d1 * 1000 * pull / d.pitch + d2 * deep + d3 * view + d4 / b2
        c0, c1, c2, c3, c4, c5 = BAR[minutes]
        z = (most - c0 - .75 * c1 - c3 * deep - c4 * slope - c5 / b2) / c2
        side = 1 / z - 4 / math.sqrt(b1 + b2) if z > 0 else -1.0
        y1 = 1 / side ** 2 if side > 0 else math.inf
        a = math.radians(slope)
        q = b1 * math.sin(a) * (1 / max(z, 1e-9) - 1 / math.sqrt(h)) ** 2
        c = (-8 if q >= 8 else 8) * (1 + math.sqrt(1 + q))
        root = q * q - 4 * q + c
        b = b1 / 2 * math.sin(a) * (1 - math.sqrt(max(root, 0.0)) / max(
            q, 1e-9))
        if y1 >= h or b <= 0:
            # Nothing of the ribs: what is over them, by its own heat.
            at, wide, y1 = [h], [b1 + b2], h
        else:
            x2 = bb / 2 + y1 * (math.cos(a) - 1) / math.sin(a)
            x3 = b1 / 2 - b / math.sin(a)
            at = [y1, h, h + b]
            wide = [max(2 * v, 0.0) for v in (x2, min(x3, b1 / 2),
                                              (b1 + b2) / 2)]
    need, moment, low = pull, 0.0, at[0]
    only = minutes and len(at) == 1
    for k in range(int(1000 * d.deep - low)):
        y = low + k + .5
        part = strong
        if only:                          # the heat of a plate that thick
            part *= float(np.interp(SLICE[minutes][int(np.searchsorted(
                SLICES, (y - h) / 1000, "right")) - 1], HEAT, fire.KC))
        f = min(part * float(np.interp(y, at, wide)) * 1e-6, need)
        moment += f * (up - y / 1000)
        need -= f
        if need <= 1e-9:
            # Cold, it is to give notice before it breaks (NBR 6118,
            # 14.6.4.3).
            if not minutes and y / 1000 / .8 > .45 * up:
                raise Unfit(tr("more bars on top than the concrete under "
                               "them stands (x/d over 0.45; NBR 6118, "
                               "14.6.4.3): fewer, or a deeper slab"))
            return max(moment, 0.0) / d.pitch
    raise Unfit(tr("the concrete at its bottom does not hold what pulls its "
                   "bars"))


def deck_height(d) -> float:
    """The effective height of a slab on a deck
    (:class:`core.composite_strength.Deck`) against the heat (C.2.1.2.2)."""
    room = max(d.pitch - d.top, 0.0)
    if room > 2 * d.top:
        return d.over
    if d.over <= .040 + 1e-9:
        raise Unfit(tr("the concrete over the sheet has to be of more than 4 "
                       "cm (C.2.1.2.2)"))
    part = (d.top + d.low) / (d.top + room) if room else 1.0
    return d.over + d.rib / 2 * part if d.rib <= 1.5 * d.over \
        else d.over * (1 + .75 * part)


@lru_cache(maxsize=4096)
def deck_moment(d, minutes: int, bars: tuple = ()) -> float:
    """What a metre of it takes bent by its bars and its sheet, with no bar
    over its supports (C.2.1.3.2). ``bars``: ``(m² a rib, steel, how high
    over the sheet, how far off the middle of the rib)``."""
    if minutes not in BAR:
        raise Unfit(tr("Table C.3 goes from 60 to 120 minutes"))
    b1, bb, b2, h, deep, view, slope = _ribbed(d)
    half = (b1 - bb) / 2
    web = math.hypot(h, half)
    t, rows = d.sheet, []
    for (g0, g1, g2, g3, g4), long, y in zip(SHEET[minutes], (
            d.low, 2 * web / 1000, b2 / 1000), (0.0, d.rib / 2, d.rib)):
        q = g0 + g1 / b2 + g2 * deep + g3 * view + g4 * view ** 2
        rows.append((long * t * d.fy * left(max(q, 20.0))[0] / d.pitch, y))
    c0, c1, c2, c3, c4, c5 = BAR[minutes]
    for area, kind, up, off in bars:
        u3 = 1000 * up
        side = bb / 2 + half * u3 / h
        u1, u2 = ((side + s * 1000 * off) * math.sin(math.radians(slope))
                  for s in (-1, 1))
        if min(u1, u2, u3) <= 0:
            continue
        z = 1 / sum(1 / math.sqrt(u) for u in (u1, u2, u3))
        q = c0 + c1 * u3 / h + c2 * z + c3 * deep + c4 * slope + c5 / b2
        rows.append((area * nbr6118.YIELD[kind] * float(np.interp(
            q, HEAT, fire.PULL.get(kind, fire.PULL["CA-60"]))) / d.pitch, up))
    pull = sum(f for f, _y in rows)
    # The concrete from the top down, until it holds what pulls.
    top, whole = d.deep, deck_height(d)
    strong = .85 * min((40 * MPA / d.fck) ** (1 / 3), 1.0) * d.fck
    need, moment = pull, -sum(f * y for f, y in rows)
    cuts = np.arange(0, d.over + 1e-9, .001)
    for a in cuts[:-1]:
        y = whole - a - .0005             # from the bottom of its height
        q = SLICE[minutes][int(np.searchsorted(SLICES, max(y, 0.0), "right"))
                           - 1]
        f = min(strong * float(np.interp(q, HEAT, fire.KC)) * .001, need)
        moment += f * (top - a - .0005)
        need -= f
        if need <= 1e-9:
            return moment
    raise Unfit(tr("the concrete over the sheet does not hold what pulls it"))
