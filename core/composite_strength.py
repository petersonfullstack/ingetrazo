# SPDX-License-Identifier: GPL-3.0-or-later
"""Steel that works with concrete, by NBR 8800:2024: composite columns (Annex
M, model I), slabs on a steel deck (Annex N) and the comfort of who walks on a
floor of steel beams (Annex I). Pure numbers — metres, kN, kNm, kN/m² —; each
function names its clause."""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import cached_property

from core import steel_strength as steel
from core.i18n import tr
from core.steel_strength import E, GA1, MPA, Profile, Unfit

GC, GS = 1.40, 1.15


# ---- columns (Annex M) ------------------------------------------------------------------

@dataclass(frozen=True)
class Mixed:
    """The section of a composite column: its steel, its concrete, ``box`` its
    width and depth when it is cased, and its bars: ``(x, y, area)`` from its
    middle."""

    p: Profile
    kind: str
    fck: float
    ec: float
    fy: float
    box: tuple = (0.0, 0.0)
    bars: tuple = ()
    fys: float = 500 * MPA
    es: float = 210e6

    @property
    def tube(self) -> bool:
        return self.kind == "filled"

    @property
    def size(self) -> tuple:
        """Its width and its depth."""
        return self.box if self.kind == "cased" else (self.p.b, self.p.d)

    @cached_property
    def a_s(self) -> float:
        return sum(a for _x, _y, a in self.bars)

    @cached_property
    def ac(self) -> float:
        w, h = self.size
        whole = math.pi * self.p.d ** 2 / 4 if self.p.shape == "round_tube" \
            else w * h
        if self.p.shape == "rect_tube":   # its corners
            whole -= (4 - math.pi) * self.p.r ** 2
        return whole - self.p.a - self.a_s

    def _i(self, across: bool) -> tuple:
        """The second moments of the steel, of the concrete and of the bars
        about ``x``, or about ``y`` when ``across``."""
        ia = self.p.iy if across else self.p.ix
        w, h = self.size if not across else self.size[::-1]
        whole = math.pi * self.p.d ** 4 / 64 if self.p.shape \
            == "round_tube" else w * h ** 3 / 12
        bars = sum(a * (x if across else y) ** 2 for x, y, a in self.bars)
        return ia, whole - ia - bars, bars

    @cached_property
    def alpha(self) -> float:
        """αc of M.3.4."""
        if self.kind == "between":
            return .60
        part = 3 * (self.p.a + self.a_s) / (self.ac + self.p.a + self.a_s)
        return min(.45 + part, .90) if self.tube else min(.25 + part, .70)

    def bends(self, across: bool = False) -> float:
        """(EI)e (M.3.4)."""
        ia, ic, bars = self._i(across)
        return E * ia + self.alpha * self.ec * ic + self.es * bars

    @cached_property
    def shortens(self) -> float:
        """(EA)e."""
        return E * self.p.a + self.ec * self.ac + self.es * self.a_s

    # ---- its section ----------------------------------------------------------------
    @property
    def k(self) -> float:
        """α·ηc of M.4."""
        if self.p.shape == "round_tube":
            return .95
        return .85 * (1.0 if self.tube else min((40 * MPA / self.fck)
                                                ** (1 / 3), 1.0))

    def squash(self, ga: float = GA1[0], gc: float = GC, gs: float = GS
               ) -> tuple:
        """What the steel, the concrete and the bars take pressed (M.4)."""
        c = self.k * self.fck / gc
        return self.p.a * self.fy / ga, self.ac * c, self.a_s * (
            c * self.es / self.ec if self.tube else self.fys / gs)

    def slim(self) -> tuple:
        """The slenderness of its walls, and up to where it is compact, half
        so, and allowed at all (M.1.4)."""
        p, k = self.p, math.sqrt(E / self.fy)
        if p.shape == "round_tube":
            q = E / self.fy
            return p.d / p.tw, .09 * q, .19 * q, .31 * q
        if p.shape == "rect_tube":
            return (max(p.b, p.d) - 2 * max(p.r, p.tw)) / p.tw, 2.26 * k, \
                3.00 * k, 5.00 * k
        return p.b / p.tf, 1.49 * k, 1.49 * k, 1.49 * k

    def refuse(self) -> None:
        """What Annex M does not serve (M.1.3)."""
        p, (w, h) = self.p, self.size
        if self.kind == "filled" and p.shape not in ("rect_tube",
                                                     "round_tube"):
            raise Unfit(tr("only a tube is filled with concrete"))
        if self.kind != "filled" and p.shape != "i":
            raise Unfit(tr("only an I or an H is cased in concrete"))
        if p.a < .01 * (self.ac + p.a + self.a_s):
            raise Unfit(tr("under 1 % of the section is of steel (M.1.3 b)"))
        if not .2 <= h / w <= 5:
            raise Unfit(tr("the section is too narrow (M.1.3 g)"))
        steel_, _c, _s = parts = self.squash()
        if not .1 <= steel_ / sum(parts) <= .9:
            raise Unfit(tr("its steel takes {n} % of what it all takes: it "
                           "goes from 10 to 90 % (M.1.3 d)", n=round(
                               100 * steel_ / sum(parts))))
        if self.kind == "cased":
            over = (h - p.d) / 2
            side = (w - p.b) / 2
            least = max(p.b / 6, .040)
            if min(over, side) < least - 5e-4:
                raise Unfit(tr("the profile has {a} cm of concrete about it "
                               "and needs {b} (M.1.3 h)", a=round(
                                   100 * min(over, side), 1), b=round(
                                       100 * least, 1)))
        elif self.slim()[0] > self.slim()[1]:
            raise Unfit(tr("its walls are too thin for the section to yield "
                           "whole (M.1.4)"))
        if self.kind != "filled" and self.a_s < .004 * self.ac - 1e-9:
            raise Unfit(tr("the concrete about it needs bars, 0.4 % at the "
                           "least (M.1.3 f)"))

    def moment(self, across: bool = False) -> float:
        """What the section takes bent (M.5.5.1), about ``x`` or ``y``."""
        p = self.p
        fyd, fsd = self.fy / GA1[0], self.fys / GS
        fc = self.k * self.fck / GC
        w, h = self.size if not across else self.size[::-1]
        arms = [(abs(x if across else y), a) for x, y, a in self.bars]
        zs = sum(e * a for e, a in arms)
        za = p.zy if across else p.zx

        def inside(hn: float) -> tuple:
            return sum(a for e, a in arms if e < hn), sum(
                a * e for e, a in arms if e < hn)
        if self.tube:
            b1, b2, t = h, w, p.tw
            r = p.d / 2 - t if p.shape == "round_tube" else max(p.r - t, 0.0)
            zc = (b2 - 2 * t) * (b1 - 2 * t) ** 2 / 4 - 2 / 3 * r ** 3 \
                - r * r * (4 - math.pi) * (b1 / 2 - t - r) - zs
            hn = asn = 0.0
            for _ in range(6):
                hn = (self.ac * fc - asn * (2 * fsd - fc)) / (
                    2 * b2 * fc + 4 * t * (2 * fyd - fc))
                asn, zsn = inside(hn)
            zcn = (b2 - 2 * t) * hn ** 2 - zsn
            zan = b2 * hn ** 2 - zcn - zsn
        else:
            zc = w * h ** 2 / 4 - za - zs
            d, bf, tw, tf = p.d, p.b, p.tw, p.tf
            more = 2 * fyd - fc
            hn = asn = zan = 0.0
            for _ in range(6):
                push = self.ac * fc - asn * (2 * fsd - fc)
                if not across:
                    hn = push / (2 * w * fc + 2 * tw * more)
                    zan = tw * hn ** 2
                    if hn > d / 2 - tf:
                        gap = (bf - tw) * (d - 2 * tf)
                        hn = (push + gap * more) / (2 * w * fc + 2 * bf
                                                    * more)
                        zan = bf * hn ** 2 - gap * (d - 2 * tf) / 4
                    if hn > d / 2:
                        hn, zan = (push - p.a * more) / (2 * w * fc), za
                else:
                    hn = push / (2 * w * fc + 2 * d * more)
                    zan = d * hn ** 2
                    if hn > tw / 2:
                        hn = (push + tw * (2 * tf - d) * more) / (
                            2 * w * fc + 4 * tf * more)
                        zan = 2 * tf * hn ** 2 + (d - 2 * tf) * tw ** 2 / 4
                    if hn > bf / 2:
                        hn, zan = (push - p.a * more) / (2 * w * fc), za
                asn, zsn = inside(hn)
            zcn = w * hn ** 2 - zan - zsn
        return fyd * (za - zan) + .5 * fc * (zc - zcn) + fsd * (
            zs - sum(a * e for e, a in arms if e < hn))

    # ---- as a column -------------------------------------------------------------------
    def pressed(self, lx: float, ly: float) -> steel.Pressed:
        """M.3."""
        whole = sum(self.squash(1.0, 1.0, 1.0))
        rows = [(math.pi ** 2 * self.bends(way) / long ** 2, name)
                for way, long, name in ((False, lx, "x"), (True, ly, "y"))]
        ne, way = min(rows)
        s = math.sqrt(whole / ne)
        if s > 2.0:
            raise Unfit(tr("too slender for the rules of a composite column: "
                           "λ0,m = {s} (M.1.3 e)", s=round(s, 2)))
        chi = steel.reduction(s)
        ga = math.sqrt(self.bends(way == "y") / self.shortens)
        return steel.Pressed(chi * sum(self.squash()), ne, way, chi, s,
                             self.ac + self.p.a, (lx if way == "x" else ly)
                             / ga)

    def creep(self, n: float, m: float, long: float, ne: float) -> float:
        """What creep adds to a moment (M.3.3): nothing in a stocky one."""
        if n <= 0:
            return 0.0
        whole = sum(self.squash(1.0, 1.0, 1.0))
        if math.sqrt(whole / ne) <= 90 / math.pi * math.sqrt(
                whole / self.shortens):
            return 0.0
        left = ne / n - .45
        if left <= 0:
            return math.inf
        power = (.27 if self.tube else 1.08) / left
        return n * (abs(m) / n + long / 300) * (math.exp(power) - 1)

    def grip(self) -> float:
        """What a square metre of the steel holds the concrete by (Table
        M.2)."""
        if self.p.shape == "round_tube":
            return min(2650 * self.p.tw / self.p.d ** 2 / 1000, .70) * MPA
        if self.p.shape == "rect_tube":
            return min(1050 * self.p.tw / max(self.p.b, self.p.d) ** 2
                       / 1000, .35) * MPA
        return 0.0


# ---- a slab on a steel deck (Annex N) -----------------------------------------------------------

@dataclass(frozen=True)
class Deck:
    """A corrugated sheet with its concrete, of a metre: the height of its
    ribs, the concrete over them, from rib to rib, their width at the bottom
    and at the top, the sheet, and what its maker gives of it."""

    rib: float
    over: float
    pitch: float
    low: float
    top: float
    sheet: float
    fck: float
    fy: float = 280 * MPA
    #: The effective area, m² a metre; from its shape when it is 0.
    area: float = 0.0
    #: The constants of the tests, kN/m², and their coefficient (N.3.1.2).
    m: float = 0.0
    k: float = 0.0
    gamma: float = 1.25

    @cached_property
    def _shape(self) -> tuple:
        """Its area and from its bottom to its centre, and to its plastic
        axis."""
        web = 2 * math.hypot(self.rib, (self.top - self.low) / 2)
        crest = max(self.pitch - self.top, 0.0)
        long = self.low + web + crest
        e = (web * self.rib / 2 + crest * self.rib) / long
        half = long / 2
        ep = 0.0 if half <= self.low else self.rib if half >= self.low + web \
            else (half - self.low) / web * self.rib
        return long * self.sheet / self.pitch, e, ep

    @property
    def a(self) -> float:
        return self.area or self._shape[0]

    @property
    def deep(self) -> float:
        return self.rib + self.over

    @property
    def df(self) -> float:
        return self.deep - self._shape[1]

    def moment(self) -> float:
        """What a metre takes bent, whole (N.3.1.1.2)."""
        fyd = self.fy / GA1[0]
        c = .85 * min((40 * MPA / self.fck) ** (1 / 3), 1.0) * self.fck / GC
        pull = self.a * fyd
        press = c * self.over
        if pull <= press:                 # the axis is in the concrete
            return pull * (self.df - .5 * pull / c)
        e, ep = self._shape[1:]
        web = math.hypot(self.rib, (self.top - self.low) / 2)
        crest = max(self.pitch - self.top, 0.0)
        # The plastic moment of the sheet, about the axis that halves it.
        z = (self.low * ep + crest * (self.rib - ep) + 2 * web / self.rib * (
            ep ** 2 + (self.rib - ep) ** 2) / 2) * self.sheet / self.pitch \
            * self.a / self._shape[0]
        own = z * fyd
        y = self.deep - .5 * self.over - ep + (ep - e) * press / pull
        return press * y + min(1.25 * own * (1 - press / pull), own)

    def slides(self, long: float) -> float:
        """The shear at which the sheet slides under the concrete, by the
        tests of its maker (N.3.1.2)."""
        return self.df / self.gamma * (self.m * self.a / (long / 4) + self.k)

    def shear(self) -> float:
        """What the concrete takes of the shear (N.3.1.3.2), with no bars along
        it and none of the sheet, which is of NBR 14762."""
        av = (self.low + self.top) / 2 * self.rib + self.over * (
            self.top + .5 * self.over * (self.top - self.low) / self.rib
            if self.top > self.low else self.top)
        av = min(av, self.pitch * self.deep)
        fck = self.fck / MPA
        fctd = .21 * fck ** (2 / 3) / GC * MPA
        got = .25 * fctd * 1.2 * av / self.pitch
        return min(got, .285 * math.sqrt(fck) * MPA * av / self.pitch)

    def hogs(self, ec: float, area: float, up: float) -> float:
        """Cracked, its ribs pressed and ``area`` of bars on top, ``up`` from
        its bottom: in concrete, of a metre."""
        b, n = self.low / self.pitch, 210e6 / ec * area
        x = (math.sqrt(n * n + 2 * b * n * up) - n) / b
        return b * x ** 3 / 3 + n * (up - x) ** 2

    def inertia(self, ec: float) -> float:
        """Half way between whole and cracked, in concrete, of a metre."""
        n = E / ec
        ac = self.over + (self.low + self.top) / 2 * self.rib / self.pitch
        arms = [(self.over, self.deep - self.over / 2, self.over ** 3 / 12),
                ((self.low + self.top) / 2 * self.rib / self.pitch,
                 self.rib / 2, (self.low + self.top) / 2 / self.pitch
                 * self.rib ** 3 / 12),
                (n * self.a, self._shape[1], 0.0)]
        whole = ac + n * self.a
        y = sum(a * c for a, c, _i in arms) / whole
        solid = sum(i + a * (c - y) ** 2 for a, c, i in arms)
        # Cracked: the concrete over its axis and the sheet.
        r = n * self.a / self.df
        x = self.df * (math.sqrt(r * r + 2 * r) - r)
        cracked = x ** 3 / 3 + n * self.a * (self.df - x) ** 2
        return (solid + cracked) / 2


# ---- who walks on it (Annex I) --------------------------------------------------------------------

#: Of the concrete that moves (I.1.7), and the weight of who walks.
E_MOVES, WALKER = 38e6, .750


@dataclass
class Floor:
    """A bay of a floor of steel beams, of a mass ``m`` t/m²: the secondary
    ones ``lb`` long and ``b`` apart, on others ``lp`` long that ``n`` of
    their gaps make (1: on columns)."""

    m: float
    lb: float
    b: float
    ib: float
    #: Of the slab, a metre, in steel.
    i_s: float
    lp: float = 0.0
    ip: float = 0.0
    n: int = 1
    #: How many of those spans there are in a row, each way.
    bays: tuple = (1, 1)
    #: Whether nothing goes on past it, and past the one that carries it;
    #: and how much of the floor that one takes, over ``lb``.
    edge: bool = False
    last: bool = False
    part: float = 1.0
    damping: float = .020

    def walked(self) -> tuple:
        """``(frequency, the greatest acceleration, m/s²)`` of the worse of
        its two ways to move (I.2, good up to 9 Hz: as fast as that over
        it)."""
        g = 9.81
        load = self.m * g * self.b / (384 * E)
        slab = self.b ** 3 / self.i_s
        out = []

        def said(sag: float, mass: float) -> None:
            f = 18 / math.sqrt(max(sag * 1000, 1e-9))
            out.append((f, .55 * WALKER * math.exp(-.35 * min(f, 9.0)) / (
                2 * mass * self.damping)))
        kb = 1.0 if self.edge else 2.0
        wide = kb * self.lb * (self.i_s * self.b / self.ib) ** .25
        np_, nb = self.bays
        wide = min(wide, 2 / 3 * np_ * self.lp if self.lp else 2 / 3 * max(
            np_, 1) * self.b)
        mass_b = .5 * self.m * self.lb * max(wide, 1e-6)
        said(load * (5 * self.lb ** 4 / self.ib + slab), mass_b)
        if self.n >= 2 and self.lp:
            n = self.n
            k = 8 * n ** 3 if n == 2 else 368 / 27 * n ** 3 if n == 3 \
                else 5 * n ** 4
            sag = load * (k * self.b ** 3 * self.lb * self.part / self.ip
                          + self.lb ** 4
                          / self.ib + slab)
            db = load * self.lb ** 4 / self.ib
            kappa = min(max(self.lp / wide, .5), 1.0)
            unit = self.m * g * self.lb * self.part
            dp = kappa * (unit * self.b * self.lp ** 3 / (48 * E * self.ip)
                          if n == 2 else 23 * unit * self.b * self.lp ** 3
                          / (648 * E * self.ip) if n == 3 else 5 * unit
                          * self.lp ** 4 / (384 * E * self.ip))
            wp = 2 / 3 * self.lb if self.last else min(1.8 * self.lp * (
                self.ib * self.lb / (self.ip * self.b)) ** .25,
                2 / 3 * nb * self.lb)
            mass_p = .5 * self.m * self.lp * wp
            said(sag, (db * mass_b + dp * mass_p) / (db + dp))
        return max(out, key=lambda r: r[1])


def with_slab(p: Profile, wide: float, thick: float, gap: float = 0.0
              ) -> float:
    """The second moment of a beam with the slab that moves with it, in steel
    (I.1.7): ``gap`` between the two, the ribs of a deck."""
    a = wide * thick * E_MOVES / E
    arm = p.d / 2 + gap + thick / 2
    return p.ix + a * thick ** 2 / 12 + p.a * a / (p.a + a) * arm ** 2
